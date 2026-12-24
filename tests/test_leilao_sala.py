"""The Leilão's room: sales against the clock, who may bid, what stays secret, the rounds."""

import json
import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.figurinha.dados import carregar
from geral.games.figurinha.sala import POR_COBRANCA, PRAZO_PARTIDA
from geral.games.leilao.elenco import FASE
from geral.games.leilao.pregao import INICIO, RELOGIO, RELOGIO_LANCE, RENDA, VEREDITO
from geral.games.leilao.sala import AUSENCIA, Sala
from geral.games.salas import ErroSala

T0 = datetime(2026, 12, 23, 22, 0, tzinfo=UTC)
BASE = {c.id: c for c in carregar().cartas}


class Jogo:
    def __init__(self, gente: int = 3, bots: bool = False, semente: int = 5) -> None:
        self.agora = T0
        self.sala = Sala("abc", bots, T0, random.Random(semente), carregar())
        self.eventos = []
        for i in range(gente):
            jogador, _, eventos = self.sala.entrar(f"P{i}", T0)
            self.eventos += eventos
            self.sala.conectou(jogador, T0)
        if gente > 1:
            self.agir(0, "comecar")

    def agir(self, jogador: int, tipo: str, **dados):
        self.agora += timedelta(seconds=0.25)
        eventos = self.sala.agir(jogador, {"tipo": tipo, **dados}, self.agora)
        self.eventos += eventos
        return eventos

    def lance(self, jogador: int, valor: int):
        return self.agir(jogador, "lance", lote=self.foto()["lote"]["id"], valor=valor)

    def fora(self, jogador: int):
        return self.agir(jogador, "fora", lote=self.foto()["lote"]["id"])

    def andar(self, quanto: timedelta):
        self.agora += quanto
        eventos = self.sala.avancar(self.agora)
        self.eventos += eventos
        return eventos

    def foto(self, jogador: int = 0) -> dict:
        return self.sala.foto(jogador, self.agora)

    def ate(self, *fases: str) -> dict:
        for _ in range(4000):
            if self.foto()["fase"] in fases:
                return self.foto()
            self.andar(timedelta(seconds=0.25))
        raise AssertionError(f"never got to {fases}")


def recusa(status: int, fazer, *args):
    with pytest.raises(ErroSala) as erro:
        fazer(*args)
    assert erro.value.status == status


def test_comeca_com_a_primeira_venda():
    foto = Jogo().foto()
    assert foto["fase"] == "venda"
    assert foto["rodada"] == 1
    assert [j["moedas"] for j in foto["jogadores"]] == [INICIO] * 3
    assert [j["vidas"] for j in foto["jogadores"]] == [3] * 3
    assert all(len(j["time"]) == 5 for j in foto["jogadores"])
    assert foto["prazo"] == (T0 + timedelta(seconds=0.25) + RELOGIO).isoformat()
    donos = [c for j in foto["jogadores"] for c in j["time"]]
    assert len(set(donos)) == 15  # nobody shares a player


def test_so_o_anfitriao_comeca_e_com_dois():
    j = Jogo(gente=1)
    recusa(409, j.agir, 0, "comecar")
    j.sala.entrar("P1", T0)
    recusa(409, j.agir, 1, "comecar")


def test_dois_lances_iguais():
    j = Jogo()
    j.lance(0, 5)
    recusa(409, j.lance, 1, 5)
    foto = j.foto()
    assert (foto["lote"]["valor"], foto["lote"]["lider"]) == (5, 0)
    assert [p["moedas"] for p in foto["jogadores"]] == [INICIO] * 3


def test_lance_da_venda_anterior():
    j = Jogo()
    antigo = j.foto()["lote"]["id"]
    j.ate("vendido")
    j.ate("venda")
    recusa(409, j.sala.agir, 0, {"tipo": "lance", "lote": antigo, "valor": 5}, j.agora)
    assert j.foto()["lote"]["valor"] == 0


def test_lance_depois_do_prazo():
    j = Jogo()
    lote = j.foto()["lote"]["id"]
    tarde = j.agora + RELOGIO  # the loop has not run yet
    recusa(409, j.sala.agir, 0, {"tipo": "lance", "lote": lote, "valor": 5}, tarde)


def test_lance_devolve_o_relogio():
    j = Jogo()
    j.andar(timedelta(seconds=8))
    j.lance(1, 10)
    assert j.foto()["prazo"] == (j.agora + RELOGIO_LANCE).isoformat()
    j.andar(RELOGIO_LANCE - timedelta(seconds=0.1))
    assert j.foto()["fase"] == "venda"
    j.andar(timedelta(seconds=0.1))
    assert j.foto()["fase"] == "vendido"


def test_vende_quando_so_resta_o_lider():
    j = Jogo()
    j.lance(0, 5)
    j.fora(1)
    assert j.foto()["fase"] == "venda"
    j.fora(2)
    assert j.foto()["fase"] == "vendido"


def test_quem_nao_pode_cobrir_sai_sozinho():
    j = Jogo(gente=2)
    v = 0
    while v < INICIO:  # they outbid each other up to all the money
        v += 10
        j.lance((v // 10) % 2, v)
    foto = j.foto()  # the other has nothing left to answer with
    assert foto["fase"] == "vendido"
    assert sorted(p["moedas"] for p in foto["jogadores"]) == [0, INICIO]


def test_moeda_so_sai_de_quem_comprou():
    j = Jogo()
    j.lance(2, 10)
    j.ate("vendido")
    assert [p["moedas"] for p in j.foto()["jogadores"]] == [INICIO, INICIO, INICIO - 10]
    for _ in range(5):
        j.andar(timedelta(seconds=0.25))
    assert j.foto()["jogadores"][2]["moedas"] == INICIO - 10


def test_sem_moeda_409():
    j = Jogo()
    j.sala._jogadores[1].moedas = 4
    recusa(409, j.lance, 1, 5)


def test_encalha_sem_lance():
    j = Jogo()
    foto = j.ate("vendido")
    assert foto["venda"]["lider"] is None
    assert [p["moedas"] for p in foto["jogadores"]] == [INICIO] * 3


def test_comprado_entra_no_time():
    for semente in range(12):
        j = Jogo(semente=semente)
        carta = j.foto()["lote"]["carta"]
        antes = j.foto()["jogadores"][1]["time"]
        j.lance(1, 5)
        venda = j.ate("vendido")["venda"]
        depois = j.foto()["jogadores"][1]["time"]
        assert venda["carta"] == carta
        assert venda["entrou"] == (carta in depois)
        assert (venda["saiu"] is None) == (depois == antes)
        if venda["entrou"]:
            assert venda["saiu"] in antes and venda["saiu"] not in depois


def test_forca_nao_vaza_antes_da_venda():
    for semente in range(10):
        j = Jogo(semente=semente)
        for _ in range(3):
            j.ate("venda")
            id_ = j.foto()["lote"]["carta"]
            j.eventos.clear()
            j.lance(1, 5)
            j.agir(2, "chat", texto="oi")
            for foto in [e.dados for e in j.eventos if e.tipo == "estado"] + [
                j.foto(i) for i in range(3)
            ]:
                carta = foto["cartas"][id_]
                assert set(carta) == {"id", "nome", "clube", "posicao", "epoca", "habilidade"}
                assert id_ not in json.dumps({k: v for k, v in foto.items() if k not in (
                    "cartas", "lote")})  # fmt: skip
            j.ate("vendido")
            assert abs(j.foto()["cartas"][id_]["forca"] - BASE[id_].forca) <= FASE


def test_limite_dos_robos_nao_vaza():
    j = Jogo(gente=1, bots=True)
    assert "limite" not in json.dumps(j.foto())


def test_robos_disputam_sozinhos():
    j = Jogo(gente=1, bots=True)
    j.fora(0)
    comeco = j.agora
    foto = j.ate("vendido")
    assert j.agora - comeco < RELOGIO + timedelta(seconds=10)  # nobody waits for the bots
    lances = 0
    for _ in range(8):
        if foto["venda"]["lider"] is not None:
            lances += 1
            assert foto["jogadores"][foto["venda"]["lider"]]["bot"]
        j.ate("venda")
        j.fora(0)
        foto = j.ate("vendido")
    assert lances >= 4


def test_robo_cobre_o_lance_de_uma_pessoa():
    cobriu = 0
    for semente in range(20):
        j = Jogo(gente=1, bots=True, semente=semente)
        j.lance(0, 5)
        foto = j.ate("vendido")
        cobriu += foto["venda"]["lider"] != 0
    assert cobriu >= 8


def test_rodada_completa():
    j = Jogo()
    for _ in range(4):
        j.ate("vendido")
        j.andar(VEREDITO)
    foto = j.foto()
    assert foto["fase"] == "partida"
    assert len(foto["resultados"]) == 1  # three alive: one match, one rests
    r = foto["resultados"][0]
    assert foto["folga"] not in (r["a"], r["b"])
    assert {r["a"], r["b"], foto["folga"]} == {0, 1, 2}
    perdedor = r["b"] if r["vencedor"] == 0 else r["a"]
    assert foto["jogadores"][perdedor]["vidas"] == 2
    assert foto["jogadores"][perdedor]["vidas_antes"] == 3
    for escalado in (e for t in r["times"] for e in t):
        assert "forca" in foto["cartas"][escalado["carta"]]
    for i in range(3):  # who rests watches the others' match
        assert j.foto()["fase"] == "partida"
        j.agir(i, "visto", rodada=1)
    foto = j.foto()
    assert (foto["fase"], foto["rodada"]) == ("venda", 2)
    assert [p["moedas"] for p in foto["jogadores"]] == [INICIO + RENDA] * 3


def test_prazo_cabe_todos_os_gols_e_os_penaltis():
    """The deadline holds what the page shows: every goal and every kick (the Figurinha's)."""
    for semente in range(60):
        j = Jogo(gente=2, semente=semente)
        r = j.ate("partida")["resultados"][0]
        if r["cobrancas"]:
            break
    assert r["cobrancas"]
    prazo = datetime.fromisoformat(j.foto()["prazo"])
    assert prazo - j.agora >= PRAZO_PARTIDA + len(r["cobrancas"]) * POR_COBRANCA


def test_partida_nao_espera_para_sempre():
    j = Jogo()
    j.ate("partida")
    prazo = datetime.fromisoformat(j.foto()["prazo"])
    assert prazo - j.agora >= PRAZO_PARTIDA - timedelta(seconds=1)
    j.andar(prazo - j.agora)
    assert j.foto()["fase"] == "venda"


def test_nao_age_por_outro_jogador():
    j = Jogo()
    recusa(403, j.sala.jogador, "nao-e-um-token")
    recusa(403, j.agir, 7, "lance")
    eliminado = j.sala._jogadores[2]
    eliminado.vidas = 0
    recusa(409, j.lance, 2, 5)
    recusa(409, j.fora, 2)


@pytest.mark.parametrize(
    "acao",
    [
        {"tipo": "comprar"},
        {"tipo": "lance", "lote": True, "valor": 5},
        {"tipo": "lance", "lote": "1", "valor": 5},
        {"tipo": "fora"},
        {"tipo": "visto", "rodada": "1"},
    ],
)
def test_acao_invalida(acao):
    j = Jogo()
    recusa(422, j.sala.agir, 0, acao, j.agora + timedelta(seconds=1))


def test_quem_cai_fica_fora_da_venda():
    j = Jogo()
    j.sala.desconectou(2, j.agora)
    j.lance(0, 5)
    j.fora(1)
    assert j.foto()["fase"] == "venda"  # 2 may still be reloading
    j.andar(AUSENCIA - timedelta(seconds=4))
    j.andar(timedelta(seconds=4))
    assert j.foto()["fase"] == "vendido"
    j.sala.conectou(2, j.agora)  # back: in the next sale again
    j.ate("venda")
    assert 2 not in j.foto()["lote"]["fora"]


def test_quem_sai_segue_com_o_time():
    j = Jogo()
    j.agir(2, "sair")
    foto = j.ate("partida")
    assert foto["jogadores"][2]["saiu"]
    assert foto["jogadores"][2]["vidas_antes"] == 3
    assert foto["anfitriao"] == 0
    j.ate("venda")
    assert 2 in j.foto()["lote"]["fora"]


def test_ultima_pessoa_sai_encerra():
    j = Jogo(gente=1, bots=True)
    eventos = j.agir(0, "sair")
    assert j.sala.encerrada
    assert [e.tipo for e in eventos if e.tipo == "fim"] == ["fim"]


def test_ate_o_campeao_e_revanche():
    j = Jogo(gente=2)
    foto = j.ate("fim")
    fim = [e for e in j.eventos if e.tipo == "fim"]
    assert len(fim) == 1
    sumula = fim[0].dados["sumula"]
    assert sumula["id"] == "abc-1"
    assert sumula["campeao"] == foto["campeao"]
    assert sumula["jogadores"][foto["campeao"]]["colocacao"] == 1
    assert len(sumula["rodadas"]) == foto["rodada"] <= 8
    assert not sumula["interrompida"]
    j.agir(0, "revanche")
    assert j.foto()["fase"] == "fim"
    j.agir(1, "revanche")
    nova = j.foto()
    assert (nova["fase"], nova["rodada"], nova["partida"]) == ("venda", 1, 2)
    assert [p["moedas"] for p in nova["jogadores"]] == [INICIO] * 2
    assert sum(p["vitorias"] for p in nova["jogadores"]) == 1


def test_oito_na_mesa_ate_o_fim():
    j = Jogo(gente=8)
    recusa(409, j.sala.entrar, "P9", T0)
    foto = j.ate("fim")
    assert foto["rodada"] <= 8
    usadas = [v["carta"] for v in foto["vendas"]]
    assert len(usadas) == len(set(usadas))


def test_sumula_guarda_as_compras():
    j = Jogo(gente=2)
    j.lance(1, 10)
    venda = j.ate("vendido")["venda"]
    j.ate("fim")
    sumula = next(e for e in j.eventos if e.tipo == "fim").dados["sumula"]
    compra = sumula["vendas"][0]
    assert compra["lider"] == 1 and compra["valor"] == 10
    assert compra["nome"] == BASE[venda["carta"]].nome
    assert compra["veredito"] in ("china", "justo", "caro")
    assert all(len(p["time"]) == 5 for p in sumula["jogadores"])
    foto = j.foto()
    for veredito, venda in foto["destaques"].items():
        iguais = [v for v in foto["vendas"] if v["veredito"] == veredito]
        assert (venda in iguais) if iguais else venda is None
        assert (sumula["destaques"][veredito] or {}).get("carta") == (venda or {}).get("carta")


def test_servidor_fecha_no_meio():
    j = Jogo()
    fim = [e for e in j.sala.encerrar(j.agora) if e.tipo == "fim"]
    assert fim[0].dados["sumula"]["interrompida"]
    assert j.sala.encerrar(j.agora) == []


def test_palavrao_so_volta_para_quem_mandou():
    j = Jogo()
    assert [e.para for e in j.agir(1, "chat", texto="porra")] == [1]


def test_revanche_nao_mostra_o_time_de_quem_saiu():
    """The old team's cards have a new form, and may be on sale: their strength is a secret."""
    j = Jogo(gente=3)
    j.ate("fim")
    j.agir(2, "sair")
    j.agir(0, "revanche")
    j.agir(1, "revanche")
    fora = j.foto()["jogadores"][2]
    assert (fora["time"], fora["moedas"], fora["forca"]) == ([], 0, 0)


def test_sozinho_na_folga_ve_os_outros():
    """Resting is no reason to skip the round for the only person in the room."""
    for semente in range(40):
        j = Jogo(gente=1, bots=True, semente=semente)
        j.sala._jogadores[3].vidas = 0
        if j.ate("partida")["folga"] == 0:
            break
    assert j.foto()["folga"] == 0
    j.andar(timedelta(seconds=5))
    assert j.foto()["fase"] == "partida"
    j.agir(0, "visto", rodada=1)
    assert j.foto()["fase"] == "venda"


def test_anfitriao_com_a_conexao_caida_nao_se_expulsa():
    j = Jogo(gente=1)
    for nome in ("Bia", "Caio"):
        i, _, _ = j.sala.entrar(nome, T0)
        j.sala.conectou(i, T0)
    j.sala.desconectou(0, T0)
    j.agora = T0 + AUSENCIA + timedelta(seconds=1)  # the loop has not passed the host on yet
    j.agir(0, "comecar")
    assert j.sala.esta(0) and j.foto()["jogadores"][0]["vidas"] == 3
