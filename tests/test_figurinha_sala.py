import random
from datetime import UTC, datetime, timedelta

import pytest
from figurinha_fake import baralho

from geral.games.figurinha.forca import BASE_DO_CLUBE
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.sala import MAX_JOGADORES, PRAZO_LOJA, PRAZO_PARTIDA, Sala
from geral.games.salas import ErroSala

T0 = datetime(2026, 12, 3, 20, 0, tzinfo=UTC)
B = baralho()
TIME = [Escalado(carta=c) for c in ("bGOL0", "bZAG0", "bLAT0", "bMEI0", "bATA0")]


class Fantasmas:
    def __init__(self, guardados: dict[int, list[Escalado]] | None = None) -> None:
        self.guardados = dict(guardados or {})
        self.novos: list[tuple[int, list[Escalado]]] = []

    def buscar(self, rodada: int) -> list[Escalado] | None:
        return self.guardados.get(rodada)

    def guardar(self, rodada: int, time: list[Escalado]) -> None:
        self.novos.append((rodada, time))


def nova(bot=None, fantasmas: Fantasmas | None = None) -> tuple[Sala, Fantasmas]:
    f = fantasmas or Fantasmas()
    return Sala("abc123", bot, T0, random.Random(5), B, f.buscar, f.guardar), f


def com(n: int, fantasmas: Fantasmas | None = None) -> tuple[Sala, list[str], Fantasmas]:
    s, f = nova(fantasmas=fantasmas)
    tokens = [s.entrar(f"Jog{i}", T0, None)[1] for i in range(n)]
    return s, tokens, f


def comecar(s: Sala) -> list:
    return s.agir(0, {"tipo": "comecar"}, T0)


def acao(s: Sala, j: int, segundos: float = 1, **dados) -> list:
    return s.agir(j, dados, T0 + timedelta(seconds=segundos))


def test_anfitriao_comeca_com_dois():
    s, _ = nova()
    s.entrar("Ana", T0, None)
    with pytest.raises(ErroSala) as erro:
        comecar(s)
    assert erro.value.status == 409
    s.entrar("Bia", T0, None)
    with pytest.raises(ErroSala):
        s.agir(1, {"tipo": "comecar"}, T0)
    comecar(s)
    foto = s.foto(0, T0)
    assert (foto["fase"], foto["rodada"], foto["mesa"]["moedas"]) == ("loja", 1, 10)


def test_sozinho_tres_bots_e_loja():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    foto = s.foto(0, T0)
    assert foto["fase"] == "loja"
    assert [j["bot"] for j in foto["jogadores"]] == [False, True, True, True]
    assert s.cheia()


def test_entrar_depois_de_comecar_409():
    s, _, _ = com(2)
    comecar(s)
    with pytest.raises(ErroSala) as erro:
        s.entrar("Caio", T0, None)
    assert erro.value.status == 409


def test_nove_nao_entram():
    s, _, _ = com(MAX_JOGADORES)
    assert s.cheia()
    with pytest.raises(ErroSala):
        s.entrar("Nono", T0, None)


def test_loja_da_foto_e_a_mesma_ao_reconectar():
    s, _, _ = com(2)
    comecar(s)
    antes = s.foto(0, T0)["mesa"]
    s.desconectou(0, T0)
    s.conectou(0, T0)
    assert s.foto(0, T0)["mesa"] == antes
    acao(s, 0, tipo="comprar", i=0)
    assert s.foto(0, T0)["mesa"]["moedas"] == 7


def test_compra_sem_moeda_409():
    s, _, _ = com(2)
    comecar(s)
    for n, i in enumerate((0, 1, 2)):
        acao(s, 0, n + 1, tipo="comprar", i=i)
    with pytest.raises(ErroSala) as erro:
        acao(s, 0, 9, tipo="comprar", i=3)
    assert erro.value.status == 409


def test_acao_invalida_422():
    s, _, _ = com(2)
    comecar(s)
    with pytest.raises(ErroSala) as erro:
        acao(s, 0, tipo="vender", vaga="time")
    assert erro.value.status == 422


def test_loja_dos_outros_e_secreta():
    s, _, _ = com(3)
    eventos = comecar(s) + acao(s, 1, tipo="comprar", i=0) + acao(s, 2, 2, tipo="pronto")
    for evento in eventos:
        if evento.tipo == "estado":
            assert evento.para == evento.dados["voce"]
            for jogador in evento.dados["jogadores"]:
                assert not {"mesa", "loja", "banco", "moedas", "time"} & set(jogador)


def test_todos_prontos_encerram_a_loja():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="pronto")
    assert s.foto(0, T0)["fase"] == "loja"
    acao(s, 1, tipo="pronto")
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida" and len(foto["resultados"]) == 1


def test_prazo_encerra_a_loja():
    s, _, _ = com(2)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    assert s.foto(0, T0)["fase"] == "partida"


def test_impar_ganha_fantasma_guardado():
    s, _, _ = com(3, Fantasmas({1: TIME}))
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = [r for r in s.foto(0, T0)["resultados"] if r["fantasma"]]
    assert len(contra) == 1 and contra[0]["times"][1] == [e.model_dump() for e in TIME]


def test_sem_fantasma_vira_bot():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = [r for r in s.foto(0, T0)["resultados"] if r["fantasma"]]
    assert len(contra) == 1 and sum(e is not None for e in contra[0]["times"][1]) >= 1


def test_guarda_o_time_de_cada_humano():
    s, _, f = com(2)
    comecar(s)
    for j in (0, 1):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    s.avancar(T0 + PRAZO_LOJA)
    assert [r for r, _ in f.novos] == [1, 1]


def test_quem_saiu_segue_jogando():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 1, tipo="sair")
    acao(s, 0, tipo="pronto")
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida"
    assert foto["jogadores"][1]["saiu"] and foto["resultados"][0]["b"] in (0, 1)


def test_eliminado_nao_compra_mas_conversa():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    s._jogadores[2].vidas = 0
    s.avancar(T0 + PRAZO_LOJA + PRAZO_PARTIDA)
    with pytest.raises(ErroSala) as erro:
        acao(s, 2, 100, tipo="comprar", i=0)
    assert erro.value.status == 409
    assert acao(s, 2, 101, tipo="chat", texto="boa sorte")[0].tipo == "chat"


def jogar_ate_o_fim(s: Sala) -> list:
    eventos, agora = [], T0
    for _ in range(40):
        agora += max(PRAZO_LOJA, PRAZO_PARTIDA)
        eventos += s.avancar(agora)
        if s.foto(0, agora)["fase"] == "fim":
            break
    return eventos


def test_ultimo_de_pe_vai_ao_fim_com_sumula():
    s, _, _ = com(2)
    comecar(s)
    fim = [e for e in jogar_ate_o_fim(s) if e.tipo == "fim"]
    sumula = fim[0].dados["sumula"]
    assert sumula["id"] == "abc123-1" and sumula["campeao"] in (0, 1)
    assert sorted(j["colocacao"] for j in sumula["jogadores"]) == [1, 2]


def test_sem_humano_encerra():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="sair")
    assert not s.encerrada
    acao(s, 1, tipo="sair")
    assert s.encerrada


def test_revanche_recomeca():
    s, _, _ = com(2)
    comecar(s)
    jogar_ate_o_fim(s)
    acao(s, 0, 10_000, tipo="revanche")
    foto = s.foto(0, T0)
    assert (foto["fase"], foto["rodada"], foto["partida"]) == ("loja", 1, 2)
    assert {j["vidas"] for j in foto["jogadores"]} == {5}


def test_publica_na_lista_so_na_espera():
    s, _, _ = com(2)
    assert s.na_lista() is None
    s.publica = True
    assert s.na_lista() == {"anfitriao": "Jog0", "time": None, "jogadores": 2}
    comecar(s)
    assert s.na_lista() is None


class Quebrado(Fantasmas):
    def buscar(self, rodada):
        raise RuntimeError("database is locked")

    def guardar(self, rodada, time):
        raise RuntimeError("database is locked")


def test_fantasmas_com_erro_nao_aplicam_a_rodada_duas_vezes():
    s, _, _ = com(3, Quebrado())
    comecar(s)
    for j in range(3):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    s.avancar(T0 + PRAZO_LOJA)
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida"

    assert sum(5 - j["vidas"] for j in foto["jogadores"]) == 2  # two matches, one loser each


def test_anfitriao_sai_na_espera_e_passa_a_vez():
    s, _, _ = com(3)
    s.publica = True
    acao(s, 0, tipo="sair")
    assert s.na_lista() == {"anfitriao": "Jog1", "time": None, "jogadores": 2}
    s.agir(1, {"tipo": "comecar"}, T0)
    foto = s.foto(1, T0)
    assert foto["fase"] == "loja" and foto["jogadores"][0]["vidas"] == 0


def test_quem_saiu_na_espera_nao_conta_para_comecar():
    s, _, _ = com(2)
    acao(s, 1, tipo="sair")
    with pytest.raises(ErroSala):
        comecar(s)


def test_quem_saiu_nao_vira_fantasma_de_novo():
    s, _, f = com(2)
    comecar(s)
    for j in (0, 1):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    acao(s, 1, 3, tipo="sair")
    s.avancar(T0 + PRAZO_LOJA)
    assert len(f.novos) == 1


def test_foto_diz_quem_e_o_anfitriao():
    s, _, _ = com(3)
    assert s.foto(2, T0)["anfitriao"] == 0
    acao(s, 0, tipo="sair")
    assert s.foto(2, T0)["anfitriao"] == 1


def test_camisas_diferentes_ate_acabar():
    s, _, _ = com(8)
    camisas = [j["camisa"] for j in s.foto(0, T0)["jogadores"]]
    assert len(set(camisas[:6])) == 6  # the six clubs first
    assert set(camisas) <= set(BASE_DO_CLUBE)


def test_bots_tem_camisa():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    camisas = [j["camisa"] for j in s.foto(0, T0)["jogadores"]]
    assert len(set(camisas)) == 4


def test_resultado_traz_as_camisas():
    s, _, _ = com(2)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    foto = s.foto(0, T0)
    r = foto["resultados"][0]
    camisa = {i: j["camisa"] for i, j in enumerate(foto["jogadores"])}
    assert r["camisas"] == [[camisa[r["a"]], "casa"], [camisa[r["b"]], "casa"]]


def test_mesma_camisa_no_jogo_vira_fora():
    s, _, _ = com(2)
    s._jogadores[1].camisa = s._jogadores[0].camisa
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    r = s.foto(0, T0)["resultados"][0]
    assert r["camisas"][0][0] == r["camisas"][1][0] and r["camisas"][1][1] == "fora"


def test_fantasma_tem_camisa():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = next(r for r in s.foto(0, T0)["resultados"] if r["fantasma"])
    assert contra["camisas"][1][0] in BASE_DO_CLUBE
    assert contra["camisas"][1][0] != contra["camisas"][0][0]
