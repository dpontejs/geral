"""The Linha de Passe's room: 25 s an answer, three lives, six helps and the VAR, on a clock."""

import json
import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.estilos import POR_ID, da_semana
from geral.games.linha import bot, dados, elos
from geral.games.linha.dados import Dados
from geral.games.linha.elos import Elo, Linha
from geral.games.linha.sala import QUEDA, TEMPO, TEMPO_MATADOR, VAR, SalaLinha
from geral.games.sala_de_dois import AUSENCIA, PRAZO_SELECAO
from geral.games.salas import ErroSala

T0 = datetime(2026, 12, 28, 21, 0, tzinfo=UTC)
S = timedelta(seconds=1)
FLA, VAS, FLU = "Q1", "Q2", "Q3"
TODOS = ["maestro", "cobrador", "matador", "driblador", "paredao", "folclorico"]
DA_SEMANA = dict(zip(TODOS, da_semana(T0), strict=True))


@pytest.fixture(autouse=True)
def poucos(monkeypatch):
    """Nine players, the best known first; every line starts from Romário, and Ana starts."""
    jogadores = {
        "romario": ("Romário", [(VAS, 1985, 1988), (FLA, 1995, 1999), (VAS, 2000, 2002)]),
        "edmundo": ("Edmundo", [(VAS, 1992, 1992), (FLA, 1995, 1995), (VAS, 1999, 2000)]),
        "savio": ("Sávio", [(FLA, 1992, 1997), (FLU, 2006, 2006)]),
        "geovani": ("Geovani", [(VAS, 1983, 1989)]),
        "iranildo": ("Iranildo", [(FLA, 1996, 2000)]),
        "fred": ("Fred", [(FLU, 2009, 2016)]),
        "conca": ("Conca", [(FLU, 2008, 2011)]),
        "ze": ("Zé", [(FLA, 1997, 1997)]),
        "jorginho": ("Jorginho", [(VAS, 1992, 2000)]),
    }
    d = Dados(
        clubes={FLA: "Flamengo", VAS: "Vasco", FLU: "Fluminense"},
        jogadores={k: {"nome": n, "passagens": p} for k, (n, p) in jogadores.items()},
    )
    monkeypatch.setattr(dados, "carregar", lambda: d)
    monkeypatch.setattr(elos, "nova_linha", lambda rng: Linha(jogadores=["romario"]))
    monkeypatch.setattr(SalaLinha, "_sortear_primeiro", lambda self: 0)


class Jogo:
    def __init__(self, nivel=None, ana=TODOS[:3], bia=TODOS[3:], comecar=True) -> None:
        self.agora = T0
        self.sala = SalaLinha("sala01", nivel, T0, random.Random(1))
        self.eventos: list = []
        self.sala.entrar("Ana", T0)
        if nivel is None:
            self.sala.entrar("Bia", T0)
        for jogador in (0, 1):
            self.sala.conectou(jogador, T0)
        if comecar:
            self.estilos(0, ana)
            if nivel is None:
                self.estilos(1, bia)

    def estilos(self, jogador, estilos):
        self.agir(jogador, "estilos", idolos=[{"id": DA_SEMANA[e], "estilo": e} for e in estilos])

    def andar(self, delta: timedelta) -> list:
        self.agora += delta
        self.eventos = self.sala.avancar(self.agora)
        return self.eventos

    def agir(self, quem: int, tipo: str, passou: timedelta = S, **dados) -> list:
        self.agora += passou
        self.eventos = self.sala.agir(quem, {"tipo": tipo, **dados}, self.agora)
        return self.eventos

    def responder(self, quem: int, jogador: str, **extra) -> list:
        return self.agir(quem, "resposta", vez=self.foto(quem)["vez"], jogador=jogador, **extra)

    def ajuda(self, quem: int, estilo: str) -> list:
        return self.agir(quem, "ajuda", vez=self.foto(quem)["vez"], idolo=DA_SEMANA[estilo])

    def var(self, quem: int, jogador: str, clube: str) -> list:
        return self.agir(quem, "var", vez=self.foto(quem)["vez"], jogador=jogador, clube=clube)

    def votar(self, quem: int, aceita: bool) -> list:
        return self.agir(quem, "var_voto", vez=self.foto(quem)["vez"], aceita=aceita)

    def foto(self, jogador: int = 0) -> dict:
        return self.sala.foto(jogador, self.agora)

    def restam(self) -> float:
        return (datetime.fromisoformat(self.foto()["prazo"]) - self.agora).total_seconds()

    def erro(self, chamada, *args, **kw) -> int:
        with pytest.raises(ErroSala) as erro:
            chamada(*args, **kw)
        return erro.value.status


def nomes(foto: dict) -> list[str]:
    return [passo["jogador"]["nome"] for passo in foto["linha"]]


# --- before the match ---


def test_escolha_dos_idolos_e_secreta_e_comeca_a_partida() -> None:
    j = Jogo(comecar=False)
    assert (j.foto(0)["fase"], j.foto(0)["selecao"]["semana"]) == ("selecao", da_semana(T0))
    j.estilos(0, TODOS[:3])
    assert [i["estilo"] for i in j.foto(0)["selecao"]["escolha"]] == TODOS[:3]
    outra = j.foto(1)["selecao"]
    assert outra["escolha"] is None and [x["pronto"] for x in outra["lados"]] == [True, False]
    assert j.erro(j.estilos, 0, TODOS[:3]) == 409  # locked
    j.estilos(1, TODOS[3:])
    foto = j.foto(1)
    assert (foto["fase"], foto["da_vez"], foto["vidas"]) == ("vez", 0, [3, 3])
    assert foto["atual"] == {"id": "romario", "nome": "Romário", "anos": [1985, 2002]}
    assert [a["estilo"] for a in foto["ajudas"]] == TODOS[3:]


@pytest.mark.parametrize("trio", [TODOS[:2], ["maestro"] * 3, TODOS[:4], []])
def test_um_de_cada_estilo(trio) -> None:
    j = Jogo(comecar=False)
    assert j.erro(j.estilos, 0, trio) == 422


def test_quem_nao_escolhe_leva_os_da_semana() -> None:
    j = Jogo(comecar=False)
    j.andar(PRAZO_SELECAO)
    foto = j.foto(1)
    assert foto["fase"] == "vez"
    assert [a["id"] for a in foto["ajudas"]] == da_semana(T0)[:3]


def test_sem_clube_nem_camisa() -> None:
    j = Jogo()
    j.sala.encerrar(j.agora)
    texto = json.dumps([j.foto(0), j.sala.sumula()])
    for chave in ("time", "time_nome", "uniforme", "serie"):
        assert f'"{chave}"' not in texto


# --- the answers ---


def test_resposta_certa_passa_a_vez() -> None:
    j = Jogo()
    vez = j.foto()["vez"]
    j.responder(0, "edmundo")
    foto = j.foto(1)
    assert (foto["da_vez"], foto["papel"], foto["vez"]) == (1, "responde", vez + 1)
    assert foto["linha"][-1] == {
        "jogador": {"id": "edmundo", "nome": "Edmundo", "anos": [1992, 2000]},
        "por": 0,
        "como": "passe",
        "clube": "Flamengo",
        "ano": 1995,
    }
    assert foto["clubes"] == [{"nome": "Flamengo", "vezes": 1}]
    assert j.restam() == TEMPO.total_seconds()


def test_resposta_repetida_409() -> None:
    j = Jogo()
    vez = j.foto()["vez"]
    j.responder(0, "edmundo")
    assert j.erro(j.agir, 0, "resposta", vez=vez, jogador="edmundo") == 409  # the double tap
    assert j.erro(j.agir, 1, "resposta", vez=vez, jogador="savio") == 409  # an old turn
    assert j.erro(j.agir, 0, "resposta", vez=vez + 1, jogador="savio") == 409  # not hers
    j.responder(1, "savio")
    j.responder(0, "conca")  # refused
    antes = j.restam()
    assert j.erro(j.responder, 0, "conca") == 409  # refused already: it does not cost again
    assert j.restam() == antes - 1


def test_nome_sem_elo_custa_5s_e_so_ele() -> None:
    j = Jogo()
    j.responder(0, "fred")
    assert j.restam() == 25 - 1 - 5
    recusa = j.foto(0)["recusa"]
    assert (recusa["motivo"], recusa["jogador"]["nome"], recusa["custo"]) == ("sem_elo", "Fred", 5)
    assert j.foto(1)["recusa"] is None
    j.responder(0, "romario")
    assert (j.foto()["recusa"]["motivo"], j.foto()["recusa"]["custo"]) == ("repetido", 0)
    j.sala._linha.elos = [Elo(clube=FLA, ano=1996)] * 3
    j.responder(0, "savio")
    recusa = j.foto()["recusa"]
    assert (recusa["motivo"], recusa["clube"]) == ("esgotado", "Flamengo")
    assert j.restam() == 25 - 3 - 5
    assert j.erro(j.responder, 0, "Q0") == 422
    assert j.foto()["da_vez"] == 0


def test_tempo_acaba_perde_uma_vida_e_mostra_tres_nomes() -> None:
    j = Jogo()
    j.andar(TEMPO)
    foto = j.foto(1)
    assert (foto["fase"], foto["vidas"], foto["da_vez"]) == ("travou", [2, 3], 0)
    assert [(s["nome"], s["clube"]) for s in foto["queda"]["serviam"]] == [
        ("Edmundo", "Flamengo"),
        ("Sávio", "Flamengo"),
        ("Geovani", "Vasco"),
    ]
    assert (foto["queda"]["jogador"], foto["queda"]["passes"]) == (0, 0)
    j.andar(QUEDA)
    foto = j.foto()
    assert (foto["fase"], foto["da_vez"], foto["comecou_por"]) == ("vez", 0, "travou")


def test_pronto_dos_dois_adianta_a_linha_nova() -> None:
    j = Jogo()
    assert j.erro(j.agir, 0, "pronto") == 409
    j.andar(TEMPO)
    j.agir(0, "pronto")
    assert j.foto()["fase"] == "travou"
    j.agir(1, "pronto")
    assert j.foto()["fase"] == "vez"


@pytest.mark.parametrize(
    ("restam", "custo"), [(10.5, 5), (10, 5), (8, 3), (5.1, 0.1), (5, 0), (4, 0), (0.5, 0)]
)
def test_multa_nunca_deixa_menos_de_5s_nem_aumenta_o_relogio(restam, custo) -> None:
    j = Jogo()
    j.responder(0, "fred", passou=TEMPO - restam * S)
    assert (j.foto()["fase"], j.foto()["vidas"]) == ("vez", [3, 3])
    assert j.foto()["recusa"]["custo"] == custo
    assert j.restam() == pytest.approx(restam - custo)
    j.agir(0, "var", passou=0.4 * S, vez=j.foto()["vez"], jogador="fred", clube=FLU)
    assert j.foto()["fase"] == "var"


def test_resposta_e_tempo_acabando_juntos() -> None:
    j = Jogo()
    assert j.erro(j.responder, 0, "edmundo", passou=TEMPO) == 409  # the loop had not run yet
    j.andar(timedelta(0))
    assert j.foto()["vidas"] == [2, 3]
    j = Jogo()
    j.responder(0, "edmundo", passou=TEMPO - timedelta(milliseconds=1))
    j.andar(timedelta(milliseconds=1))
    assert (j.foto()["vidas"], j.foto()["da_vez"]) == ([3, 3], 1)


def test_ninguem_mais_serve_linha_nova_sem_perda() -> None:
    j = Jogo()
    j.responder(0, "geovani")  # only Romário was with him
    foto = j.foto()
    assert (foto["fase"], foto["da_vez"], foto["vidas"]) == ("vez", 1, [3, 3])
    assert nomes(foto) == ["Romário"] and foto["comecou_por"] == "sem_resposta"
    assert foto["clubes"] == []


def test_terceira_vida_acaba_a_partida() -> None:
    j = Jogo()
    for _ in range(2):
        j.andar(TEMPO)
        j.andar(QUEDA)
    eventos = j.andar(TEMPO)
    sumula = next(e for e in eventos if e.tipo == "fim").dados["sumula"]
    assert (sumula["vencedor"], sumula["placar"], sumula["wo"]) == (1, [0, 3], False)
    assert len(sumula["linhas"]) == 3 and sumula["passes"] == 0
    assert j.foto()["queda"]["serviam"]
    j.agir(0, "revanche")
    j.agir(1, "revanche")
    assert (j.foto()["fase"], j.foto()["vidas"], j.foto()["ajudas"]) == ("selecao", [3, 3], [])


# --- the helps ---


def test_ajuda_so_uma_vez() -> None:
    j = Jogo(ana=["cobrador", "maestro", "matador"])
    j.ajuda(0, "cobrador")
    assert j.erro(j.ajuda, 0, "cobrador") == 409
    assert [a["gasta"] for a in j.foto(0)["ajudas"]] == [True, False, False]
    assert j.erro(j.ajuda, 0, "paredao") == 422  # not one of hers
    assert j.erro(j.ajuda, 1, "paredao") == 409  # not his turn
    j.andar(TEMPO + 15 * S)
    j.andar(QUEDA)
    assert j.erro(j.ajuda, 0, "cobrador") == 409  # once a match, not a line


def test_maestro_pula_a_vez() -> None:
    j = Jogo()
    j.ajuda(0, "maestro")
    foto = j.foto()
    assert (foto["da_vez"], foto["atual"]["id"]) == (1, "romario")
    assert (foto["linha"][-1]["como"], foto["linha"][-1]["por"]) == ("maestro", 0)
    assert j.restam() == 25
    j.responder(1, "edmundo")


def test_cobrador_ganha_15s() -> None:
    j = Jogo()
    j.ajuda(0, "cobrador")
    assert (j.restam(), j.foto()["total"]) == (25 - 1 + 15, 39)


def test_matador_deixa_8s_ao_rival_nas_duas_proximas() -> None:
    j = Jogo()
    j.ajuda(0, "matador")
    j.responder(0, "edmundo")
    assert (j.restam(), j.foto()["total"]) == (TEMPO_MATADOR.total_seconds(), 8)
    j.responder(1, "savio")
    assert j.restam() == 25  # who called him has the whole time
    j.responder(0, "iranildo")
    assert j.restam() == 8
    j.andar(8 * S)
    assert j.foto()["fase"] == "travou"
    j.agir(0, "pronto")
    j.agir(1, "pronto")
    assert (j.foto()["da_vez"], j.restam()) == (1, 25)  # the third is a common one


def test_driblador_troca_o_jogador_da_vez() -> None:
    j = Jogo(ana=["driblador", "maestro", "matador"])
    j.responder(0, "fred")
    antes, vez = j.restam(), j.foto()["vez"]
    j.ajuda(0, "driblador")
    foto = j.foto()
    assert foto["atual"]["id"] in (
        "edmundo",
        "savio",
        "iranildo",
        "ze",
        "jorginho",
    )  # Geovani has no answer
    assert (foto["da_vez"], foto["linha"][-1]["como"], foto["recusa"]) == (0, "driblador", None)
    assert foto["clubes"] == [] and j.restam() == antes - 1
    assert j.erro(j.agir, 0, "resposta", vez=vez, jogador="savio") == 409  # for the one before


def test_driblador_sem_por_quem_trocar_nao_gasta() -> None:
    j = Jogo(ana=["driblador", "maestro", "matador"])
    j.sala._linha = Linha(jogadores=["romario", "edmundo", "savio", "iranildo", "ze", "geovani"])
    assert j.erro(j.ajuda, 0, "driblador") == 409
    assert not j.foto()["ajudas"][0]["gasta"]


def test_paredao_segura_uma_queda_so_naquela_vez() -> None:
    j = Jogo(ana=["paredao", "maestro", "matador"])
    j.ajuda(0, "paredao")
    j.andar(TEMPO)
    foto = j.foto(1)
    assert (foto["fase"], foto["vidas"], foto["queda"]["segurou"]) == ("travou", [3, 3], True)
    assert foto["queda"]["jogador"] == 0 and foto["queda"]["serviam"]
    j.andar(QUEDA)
    assert (j.foto()["fase"], j.foto()["da_vez"], len(j.foto()["linha"])) == ("vez", 0, 1)
    j.andar(TEMPO)  # spent: this one costs
    assert (j.foto()["vidas"], j.foto()["queda"]["segurou"]) == ([2, 3], False)


def test_paredao_se_gasta_ao_responder_e_nao_cobre_o_rival() -> None:
    j = Jogo(ana=["paredao", "maestro", "matador"])
    j.ajuda(0, "paredao")
    j.responder(0, "edmundo")
    j.andar(TEMPO)  # Bia's
    assert (j.foto()["vidas"], j.foto()["queda"]["segurou"]) == ([3, 2], False)
    j.andar(QUEDA)
    j.responder(1, "edmundo")
    j.andar(TEMPO)
    assert j.foto()["vidas"] == [2, 2]


def test_paredao_segura_a_ultima_vida() -> None:
    j = Jogo(ana=["paredao", "maestro", "matador"])
    j.sala._vidas = [1, 1]
    j.ajuda(0, "paredao")
    j.andar(TEMPO)
    assert (j.foto()["fase"], j.foto()["vidas"], j.sala.sumula()) == ("travou", [1, 1], None)


def test_folclorico_mostra_tres_nomes_so_para_quem_usou() -> None:
    j = Jogo(ana=["folclorico", "maestro", "matador"])
    j.sala.assistir("Caio", j.agora)
    eventos = j.ajuda(0, "folclorico")
    dica = [n["id"] for n in j.foto(0)["dica"]]
    assert len(set(dica)) == 3
    assert [bool(elos.elos("romario", n)) for n in dica].count(True) == 1
    for evento in eventos:
        assert (evento.dados.get("dica") is not None) == (evento.para == 0), evento.para
    j.responder(0, "savio")
    assert j.foto(0)["dica"] is None


# --- the VAR ---


def pedido() -> Jogo:
    """Ana says that Fred was with Romário at Fluminense, with 19 s on her clock."""
    j = Jogo()
    j.responder(0, "fred")
    j.var(0, "fred", FLU)
    return j


def test_var_so_depois_da_recusa() -> None:
    j = Jogo()
    assert j.erro(j.var, 0, "fred", FLU) == 409
    j.responder(0, "romario")  # refused, but not for a missing link
    assert j.erro(j.var, 0, "romario", FLU) == 409
    j.responder(0, "fred")
    assert j.erro(j.var, 0, "conca", FLU) == 409  # another name
    assert j.erro(j.var, 0, "fred", "Q9") == 422
    assert j.erro(j.var, 1, "fred", FLU) == 409


def test_var_para_o_relogio() -> None:
    j = pedido()
    foto = j.foto(1)
    assert (foto["fase"], foto["papel"], foto["restante"]) == ("var", "julga", 25 - 2 - 5)
    assert j.restam() == VAR.total_seconds()
    assert {k: foto["var"][k] for k in ("por", "clube")} == {"por": 0, "clube": "Fluminense"}
    assert (foto["var"]["jogador"]["nome"], foto["var"]["contra"]["nome"]) == ("Fred", "Romário")
    for tentar in (j.responder, j.var):
        assert j.erro(tentar, 0, *(("savio",) if tentar == j.responder else ("fred", FLU))) == 409
    assert j.erro(j.ajuda, 0, "cobrador") == 409


def test_var_aceito_vale_e_negado_custa() -> None:
    j = pedido()
    eventos = j.votar(1, True)
    foto = j.foto()
    assert (foto["da_vez"], foto["atual"]["id"], foto["linha"][-1]["como"]) == (1, "fred", "var")
    assert foto["clubes"] == [{"nome": "Fluminense", "vezes": 1}]  # it counts for the limit
    [decidido] = [e.dados for e in eventos if e.tipo == "var"]
    assert (decidido["resultado"], decidido["contra"]["id"]) == ("aceito", "romario")
    assert (decidido["jogador"]["id"], decidido["clube_id"]) == ("fred", FLU)

    j = pedido()
    j.andar(3 * S)
    eventos = j.votar(1, False)
    assert (j.foto()["fase"], j.restam()) == ("vez", 18 - 5)  # the 4 s of the vote cost nothing
    assert (j.foto()["recusa"]["motivo"], j.foto()["recusa"]["custo"]) == ("var_negado", 5)
    assert [e.dados["resultado"] for e in eventos if e.tipo == "var"] == ["negado"]
    assert j.erro(j.votar, 1, True) == 409
    j.responder(0, "conca")
    assert j.erro(j.var, 0, "conca", FLU) == 409  # one request a turn


def test_var_sem_voto_vale_o_que_esta_nos_dados() -> None:
    j = pedido()
    assert j.erro(j.agir, 1, "var_voto", passou=VAR, vez=j.foto()["vez"], aceita=True) == 409
    eventos = j.andar(timedelta(0))
    assert [e.dados["resultado"] for e in eventos if e.tipo == "var"] == ["sem_voto"]
    assert (j.foto()["fase"], j.restam()) == ("vez", 18 - 5)


@pytest.mark.parametrize("como", ["voto", "sem_voto"])
def test_var_negado_segue_a_mesma_regra(como) -> None:
    j = Jogo()
    j.responder(0, "fred", passou=13 * S)  # 12 s left, 7 after the refusal
    j.var(0, "fred", FLU)  # 6
    if como == "voto":
        j.votar(1, False)
    else:
        j.andar(VAR)
    assert (j.foto()["fase"], j.foto()["vidas"], j.restam()) == ("vez", [3, 3], 5)
    recusa = j.foto()["recusa"]
    assert (recusa["motivo"], recusa["custo"]) == ("var_negado", 1)
    j.andar(5 * S)
    assert (j.foto()["fase"], j.foto()["vidas"]) == ("travou", [2, 3])


def test_nao_vota_no_proprio_var() -> None:
    j = pedido()
    assert j.erro(j.votar, 0, True) == 409
    id_, _, _ = j.sala.assistir("Caio", j.agora)
    assert j.erro(j.votar, id_, True) == 403
    assert j.foto()["fase"] == "var"


def test_var_de_clube_esgotado_nao_vale() -> None:
    j = Jogo()
    j.sala._linha.elos = [Elo(clube=FLU, ano=2009)] * 3
    j.responder(0, "fred")
    assert j.erro(j.var, 0, "fred", FLU) == 409
    j.var(0, "fred", VAS)  # the refusal did not spend the request


def test_aviso_contra_o_robo_so_registra() -> None:
    """Nobody there to judge: one tap tells the refusal is wrong, and the match goes on."""
    j = Jogo("facil")

    def avisar(nome: str) -> list:
        return j.agir(0, "avisar", vez=j.foto()["vez"], jogador=nome)

    assert j.erro(avisar, "fred") == 409  # nothing refused yet
    j.responder(0, "fred")
    assert (j.foto()["pode_avisar"], j.foto()["pode_var"]) == (True, False)
    assert j.erro(j.var, 0, "fred", FLU) == 409  # no VAR without a rival
    caio, _, _ = j.sala.assistir("Caio", j.agora)
    assert not j.foto(caio)["pode_avisar"]
    antes, foto = j.restam(), j.foto()
    [aviso] = [e for e in avisar("fred") if e.tipo == "var"]
    assert (aviso.dados["resultado"], aviso.dados["clube_id"], aviso.para) == ("aviso", "", 0)
    assert (aviso.dados["jogador"]["id"], aviso.dados["contra"]["id"]) == ("fred", "romario")
    assert j.restam() == antes - 1  # only the second of the tap
    muda = {"seq", "agora", "pode_avisar"}
    assert {c for c, v in j.foto().items() if v != foto[c]} == muda
    assert j.erro(avisar, "fred") == 409  # once a name
    j.responder(0, "conca")
    assert j.foto()["pode_avisar"]  # another name, another warning
    avisar("conca")


def test_aviso_nao_existe_contra_pessoa() -> None:
    j = Jogo()
    j.responder(0, "fred")
    assert (j.foto()["pode_avisar"], j.foto()["pode_var"]) == (False, True)
    assert j.erro(j.agir, 0, "avisar", vez=j.foto()["vez"], jogador="fred") == 409


def test_var_e_wo_juntos() -> None:
    j = pedido()
    eventos = j.agir(1, "sair")
    assert [e.dados["resultado"] for e in eventos if e.tipo == "var"] == ["interrompido"]
    sumula = next(e for e in eventos if e.tipo == "fim").dados["sumula"]
    assert (sumula["vencedor"], sumula["wo"], sumula["placar"]) == (0, True, [3, 3])
    assert j.erro(j.votar, 1, True) == 403
    assert j.foto()["var"] is None

    j = pedido()
    j.sala.desconectou(1, j.agora - AUSENCIA)
    tipos = [e.tipo for e in j.andar(VAR)]  # the W.O. and the vote's deadline in the same step
    assert (tipos.count("var"), tipos.count("fim"), j.foto()["vencedor"]) == (1, 1, 0)


# --- the bot, the secret ---


def test_robo_responde_depois_de_alguns_segundos(monkeypatch) -> None:
    monkeypatch.setattr(bot, "decidir", lambda nivel, linha, rng: (4.0, "savio"))
    j = Jogo("medio")
    assert [x["bot"] for x in j.foto()["jogadores"]] == [False, True]
    j.responder(0, "edmundo")
    j.andar(3.9 * S)
    assert j.foto()["da_vez"] == 1
    j.andar(0.1 * S)
    assert (j.foto()["da_vez"], j.foto()["atual"]["id"]) == (0, "savio")
    monkeypatch.setattr(bot, "decidir", lambda nivel, linha, rng: (4.0, None))
    j.responder(0, "iranildo")
    j.andar(24 * S)
    assert j.foto()["da_vez"] == 1
    j.andar(S)
    assert (j.foto()["fase"], j.foto()["vidas"]) == ("travou", [3, 2])


def test_nada_revela_resposta_clube_ou_ajuda_antes_da_hora() -> None:
    """Every photo of the other, the stands and a request: no idol, name or club before its use."""
    j = Jogo(ana=["folclorico", "paredao", "cobrador"], comecar=False)
    caio, _, _ = j.sala.assistir("Caio", j.agora)
    segredos = ["folclorico", "paredao", *(DA_SEMANA[e] for e in ("folclorico", "paredao"))]

    def espiar() -> str:
        return json.dumps(
            [j.foto(1), j.foto(caio), [e.dados for e in j.eventos if e.para != 0]],
            ensure_ascii=False,
        )

    j.estilos(0, ["folclorico", "paredao", "cobrador"])
    visto = json.loads(espiar())
    assert visto[0]["selecao"]["escolha"] is None and visto[1]["selecao"]["escolha"] is None
    assert not any(f'"estilo": "{s}"' in espiar() for s in segredos)
    j.estilos(1, ["maestro", "matador", "driblador"])
    assert not any(s in espiar() for s in segredos)
    for outro in ("Edmundo", "Sávio", "Iranildo", "Flamengo", "Vasco", "Fluminense"):
        assert outro not in espiar() and outro not in json.dumps(j.foto(0), ensure_ascii=False)
    assert j.foto(caio)["ajudas"] is None
    j.responder(0, "fred")
    assert "Fred" not in espiar() and "sem_elo" not in espiar()
    j.ajuda(0, "folclorico")
    dica = [n["nome"] for n in j.foto(0)["dica"]]
    assert not any(n in espiar() for n in dica)
    assert j.foto(1)["usadas"] == [
        {"jogador": 0, "id": DA_SEMANA["folclorico"], "estilo": "folclorico"}
    ]
    assert DA_SEMANA["paredao"] not in espiar()


def test_lendario_joga_no_estilo_escolhido() -> None:
    zico = next(p for p in POR_ID.values() if len(p["estilos"]) == 2)
    j = Jogo(comecar=False)
    outros = [e for e in TODOS if e != zico["estilos"][1]][:2]
    j.agir(
        0,
        "estilos",
        idolos=[
            {"id": zico["id"], "estilo": zico["estilos"][1]},
            *({"id": DA_SEMANA[e], "estilo": e} for e in outros),
        ],
    )
    assert j.foto()["selecao"]["escolha"][0]["estilo"] == zico["estilos"][1]
