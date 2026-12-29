"""The Futebol de Botão's room: the team, the trio, a kick, the play passing, on a fake clock."""

import json
import math
import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.botao import sala as modulo
from geral.games.botao.mesa import LIMITE, Chute, Lance, formar, passar_a_vez
from geral.games.botao.sala import (
    APRESENTACAO,
    ESPERA_ROBO,
    FESTA,
    PARADAS,
    TEMPO,
    SalaBotao,
    trilhas,
)
from geral.games.estilos import POR_ID, da_semana
from geral.games.sala_de_dois import AUSENCIA, PRAZO_SELECAO
from geral.games.salas import ErroSala
from geral.web.partidas import _paga, participacoes

T0 = datetime(2026, 12, 28, 21, 0, tzinfo=UTC)
S = timedelta(seconds=1)
TODOS = ["maestro", "cobrador", "matador", "driblador", "paredao", "folclorico"]
DA_SEMANA = dict(zip(TODOS, da_semana(T0), strict=True))
FRACO = {"botao": 3, "angulo": math.pi, "forca": 0.1}  # the defender, away from the ball


@pytest.fixture(autouse=True)
def ana_comeca(monkeypatch):
    monkeypatch.setattr(SalaBotao, "_sortear_primeiro", lambda self: 0)


def trio(estilos: list[str]) -> list[dict]:
    return [{"id": DA_SEMANA[e], "estilo": e} for e in estilos]


@pytest.mark.apresentacao
def test_apresentacao_curta_antes_da_primeira_vez():
    jogo = Jogo()
    assert jogo.foto()["fase"] == "apresentacao"
    jogo.andar(APRESENTACAO - S / 10)
    assert jogo.foto()["fase"] == "apresentacao"
    jogo.andar(S / 5)
    assert jogo.foto()["fase"] == "vez"
    assert APRESENTACAO <= 2 * S  # five was too long (dev, 2026-12-29)


class Jogo:
    """Ana (0) and Bia (1), or Ana and the bot, with the clock in hand."""

    def __init__(self, nivel=None, comecar=True) -> None:
        self.agora = T0
        self.sala = SalaBotao("sala01", nivel, T0, random.Random(1))
        self.eventos: list = []
        self.sala.entrar("Ana", T0, "vasco")
        if nivel is None:
            self.sala.entrar("Bia", T0)
        for jogador in (0, 1) if nivel is None else (0,):
            self.sala.conectou(jogador, T0)
        if comecar:
            self.agir(0, "estilos", idolos=trio(TODOS[:3]))
            if nivel is None:
                self.agir(1, "time", time="bahia")
                self.agir(1, "estilos", idolos=trio(TODOS[3:]))

    def andar(self, delta: timedelta) -> list:
        self.agora += delta
        self.eventos = self.sala.avancar(self.agora)
        return self.eventos

    def agir(self, quem: int, tipo: str, passou: timedelta = S, **dados) -> list:
        self.agora += passou
        self.eventos = self.sala.agir(quem, {"tipo": tipo, **dados}, self.agora)
        return self.eventos

    def chutar(self, quem: int, **corpo) -> dict:
        """The `lance` event's data."""
        [evento] = self.agir(quem, "chute", **{"vez": self.foto()["vez"], **FRACO, **corpo})
        assert (evento.tipo, evento.para) == ("lance", None)
        return evento.dados

    def passar_lance(self) -> list:
        return self.andar(datetime.fromisoformat(self.foto()["prazo"]) - self.agora)

    def foto(self, jogador: int = 0) -> dict:
        return self.sala.foto(jogador, self.agora)

    def placar(self, a: int, b: int, jogadas: int = 10, vez: int = 0) -> None:
        self.sala._jogo = self.sala._jogo.model_copy(
            update={"gols": (a, b), "jogadas": jogadas, "vez": vez}
        )

    def erro(self, chamada, *args, **kw) -> int:
        with pytest.raises(ErroSala) as erro:
            chamada(*args, **kw)
        return erro.value.status


@pytest.fixture
def gol(monkeypatch):
    """Every kick is a goal of who kicks (or of `gol.lado`), in a 2 s play."""

    class Gol:
        lado = None

    def chutar(mesa, lado, chute, rng):
        quadros = [mesa.posicoes] * 60 + [((950.0, 280.0), *mesa.posicoes[1:])]
        de = lado if Gol.lado is None else Gol.lado
        return Lance(quadros=quadros, mesa=formar(mesa.estilos), gol=de, de_novo=False)

    monkeypatch.setattr("geral.games.botao.mesa.chutar", chutar)
    return Gol


def sumula(eventos: list) -> dict:
    [fim] = [e for e in eventos if e.tipo == "fim"]
    return fim.dados["sumula"]


# --- the team and the trio ---


def test_time_depois_trio_em_segredo_e_comeca() -> None:
    j = Jogo(comecar=False)
    selecao = j.foto(0)["selecao"]
    assert (j.foto()["fase"], selecao["semana"]) == ("selecao", da_semana(T0))
    assert [x["time"] for x in selecao["lados"]] == ["vasco", None]  # the creator brought hers
    assert j.erro(j.agir, 1, "estilos", idolos=trio(TODOS[:3])) == 409  # the team comes first
    assert j.erro(j.agir, 1, "time", time="real-madrid") == 422
    j.agir(1, "cursor", time="bahia")
    assert j.foto(0)["selecao"]["lados"][1]["cursor"] == "bahia"
    j.agir(0, "estilos", idolos=trio(TODOS[:3]))
    assert j.foto(0)["selecao"]["escolha"] == trio(TODOS[:3])
    caio, _, _ = j.sala.assistir("Caio", j.agora)
    for outro in (1, caio):
        foto = j.foto(outro)
        assert foto["selecao"]["escolha"] is None and foto["trios"] is None
    j.agir(1, "time", time="vasco")  # the same club: the screen tells them apart by the edge
    j.agir(1, "time", time=None)  # back to the grid: Ana stays ready
    assert [x["pronto"] for x in j.foto()["selecao"]["lados"]] == [True, False]
    j.agir(1, "time", time="bahia")
    assert j.erro(j.agir, 0, "time", time=None) == 409
    assert j.erro(j.agir, 0, "estilos", idolos=trio(TODOS[:3])) == 409
    j.agir(1, "estilos", idolos=trio(TODOS[3:]))
    foto = j.foto(1)
    assert (foto["fase"], foto["da_vez"], foto["papel"]) == ("vez", 0, "espera")
    assert foto["trios"] == [trio(TODOS[:3]), trio(TODOS[3:])]
    assert [x["time"] for x in foto["jogadores"]] == ["vasco", "bahia"]
    assert len(foto["mesa"]) == 11 and "serie" not in foto


@pytest.mark.parametrize("estilos", [TODOS[:2], ["maestro"] * 3, TODOS[:4], []])
def test_trio_repetido_ou_incompleto_422(estilos) -> None:
    j = Jogo(comecar=False)
    assert j.erro(j.agir, 0, "estilos", idolos=trio(estilos)) == 422


def test_quem_nao_escolhe_leva_o_cursor_e_os_da_semana() -> None:
    j = Jogo(comecar=False)
    j.agir(1, "cursor", time="csa")
    j.andar(PRAZO_SELECAO)
    foto = j.foto(1)
    assert (foto["fase"], foto["jogadores"][1]["time"]) == ("vez", "csa")
    assert foto["trios"] == [trio(TODOS[:3])] * 2


# --- the turn ---


def test_vez_so_abre_depois_do_lance() -> None:
    j = Jogo()
    lance = j.chutar(0)
    foto = j.foto(1)
    assert (foto["fase"], foto["papel"], foto["vez"]) == ("lance", None, lance["vez"])
    dura = datetime.fromisoformat(foto["prazo"]) - j.agora
    assert dura == timedelta(seconds=(lance["quadros"] - 1) / 30) > 0.1 * S
    assert j.erro(j.agir, 1, "chute", vez=lance["vez"] + 1, passou=0.01 * S, **FRACO) == 409
    assert j.andar(dura - 0.02 * S) == []
    j.andar(0.01 * S)
    foto = j.foto(1)
    assert (foto["fase"], foto["papel"], foto["vez"]) == ("vez", "chuta", lance["vez"] + 1)
    assert datetime.fromisoformat(foto["prazo"]) - j.agora == TEMPO  # the whole 20 s
    assert (foto["jogadas"], foto["lance"]) == (1, None)


def test_chute_antigo_repetido_ou_do_outro_409() -> None:
    j = Jogo()
    vez = j.foto()["vez"]
    assert j.erro(j.agir, 1, "chute", vez=vez, **FRACO) == 409
    assert j.erro(j.agir, 0, "chute", vez=vez - 1, **FRACO) == 409
    j.chutar(0)
    assert j.erro(j.agir, 0, "chute", vez=vez, **FRACO) == 409
    j.passar_lance()
    assert j.erro(j.agir, 0, "chute", vez=vez, **FRACO) == 409
    assert j.erro(j.agir, 1, "chute", vez=vez, **FRACO) == 409
    assert j.sala._jogo.jogadas == 1


@pytest.mark.parametrize(
    "ruim",
    [
        *({"botao": b} for b in (-1, 5, 0.5, math.nan)),
        *({"angulo": a} for a in (3.2, -3.2, math.nan, math.inf)),
        *({"forca": f} for f in (0, -1, 1.01, math.nan, math.inf)),
    ],
)
def test_chute_fora_dos_limites_422(ruim) -> None:
    j = Jogo()
    assert j.erro(j.agir, 0, "chute", vez=j.foto()["vez"], **FRACO | ruim) == 422
    assert j.foto()["fase"] == "vez"


def test_tempo_esgotado_passa_a_vez() -> None:
    j = Jogo()
    vez = j.foto()["vez"]
    assert j.erro(j.agir, 0, "chute", passou=TEMPO, vez=vez, **FRACO) == 409  # before the loop
    j.andar(timedelta(0))
    foto = j.foto(1)
    assert (foto["da_vez"], foto["vez"], foto["jogadas"]) == (1, vez + 1, 1)


def test_folclorico_joga_de_novo(monkeypatch) -> None:
    original = modulo.jogar

    def jogar(p, chute, rng):
        depois, lance = original(p, chute, rng)
        novo = depois.model_copy(update={"vez": p.vez})
        return novo, lance.model_copy(update={"de_novo": True})

    monkeypatch.setattr(modulo, "jogar", jogar)
    j = Jogo()
    assert j.chutar(0)["de_novo"]
    j.passar_lance()
    assert j.foto()["da_vez"] == 0


def test_trilhas_reconstroem_o_lance() -> None:
    j = Jogo()
    mesa = j.foto()["mesa"]
    chute = Chute(botao=0, angulo=0, forca=1)
    esperado = modulo.jogar(j.sala._jogo, chute, random.Random(0))[1].quadros
    t = trilhas(esperado)
    assert 0 in t and len(t) < 11  # who does not move is left out
    for q, quadro in enumerate(esperado):
        for peca in range(11):
            trilha = t.get(peca, mesa[peca])
            i = min(2 * q, len(trilha) - 2)
            assert tuple(trilha[i : i + 2]) == tuple(quadro[peca])
    json.dumps(j.chutar(0), allow_nan=False)


# --- the score, a goal at a time ---


def test_gol_so_no_placar_quando_o_lance_passa(gol) -> None:
    j = Jogo()
    caio, _, _ = j.sala.assistir("Caio", j.agora)
    lance = j.chutar(0, botao=1)
    assert lance["gol"] == 0
    j.agora += S  # someone reloads in the middle of it
    for quem in (0, 1, caio):
        foto = j.foto(quem)
        assert (foto["fase"], foto["placar"], foto["gols"]) == ("lance", [0, 0], [])
        assert foto["lance"]["trilhas"] == lance["trilhas"]
        inicio = datetime.fromisoformat(foto["lance"]["inicio"])
        assert datetime.fromisoformat(foto["agora"]) - inicio == S  # where to pick it up
    j.passar_lance()
    foto = j.foto(caio)
    assert (foto["placar"], foto["da_vez"], foto["lance"]) == ([1, 0], 1, None)
    assert foto["gols"] == [{"lado": 0, "por": 0, "botao": 1, "jogada": 1}]


def test_pausa_depois_do_gol_nao_come_o_relogio(gol) -> None:
    """The play lasts FESTA longer when there is a goal; the next turn still has its 20 s."""
    j = Jogo()
    lance = j.chutar(0)
    passa = timedelta(seconds=(lance["quadros"] - 1) / 30)
    assert datetime.fromisoformat(lance["prazo"]) - j.agora == passa + FESTA
    assert j.andar(passa + FESTA / 2) == []
    foto = j.foto(1)
    assert (foto["fase"], foto["placar"]) == ("lance", [0, 0])
    j.andar(FESTA / 2)
    foto = j.foto(1)
    assert (foto["fase"], foto["placar"], foto["papel"]) == ("vez", [1, 0], "chuta")
    assert datetime.fromisoformat(foto["prazo"]) - j.agora == TEMPO


def test_gol_decisivo_tambem_tem_festa_antes_do_fim(gol) -> None:
    j = Jogo()
    j.placar(2, 0)
    lance = j.chutar(0)
    j.andar(timedelta(seconds=(lance["quadros"] - 1) / 30))
    assert j.foto()["fase"] == "lance"
    assert sumula(j.andar(FESTA))["placar"] == [3, 0]


def test_robo_so_pensa_depois_da_festa(gol) -> None:
    j = Jogo("medio")
    j.chutar(0)
    j.passar_lance()
    assert j.sala._robo_em - j.agora >= ESPERA_ROBO[0] * S and j.sala.pensar()


def test_ausente_na_festa_perde_mas_o_gol_fica(gol) -> None:
    j = Jogo()
    j.sala.desconectou(1, j.agora - AUSENCIA + 4 * S)
    lance = j.chutar(0)
    j.andar(timedelta(seconds=(lance["quadros"] - 1) / 30) + FESTA / 2)  # past the ball, 30 s away
    s = sumula(j.eventos)
    assert (s["vencedor"], s["wo"], s["placar"]) == (0, True, [1, 0])


def test_tres_gols_acabam_e_revanche_escolhe_de_novo(gol) -> None:
    j = Jogo()
    j.placar(2, 1)
    j.chutar(0)
    s = sumula(j.passar_lance())
    assert (s["placar"], s["vencedor"], s["wo"], s["chutes"]) == ([3, 1], 0, False, 1)
    assert [_paga(s, p) for p in participacoes(s)] == [True, True]
    assert j.erro(j.agir, 1, "chute", vez=j.foto()["vez"], **FRACO) == 409
    j.agir(0, "revanche")
    j.agir(1, "revanche")
    foto = j.foto()
    assert (foto["fase"], foto["placar"], foto["trios"], foto["gols"]) == (
        "selecao",
        [0, 0],
        None,
        [],
    )
    assert foto["selecao"]["lados"][0]["time"] is None  # only the first match brings the team


def test_limite_de_jogadas_e_gol_de_ouro(gol) -> None:
    j = Jogo()
    j.placar(1, 0, LIMITE - 1)
    s = sumula(j.andar(TEMPO))  # the 40th turn runs out: who leads wins
    assert (s["vencedor"], s["interrompida"]) == (0, False)
    j = Jogo()
    j.placar(1, 1, LIMITE - 1)
    j.andar(TEMPO)
    assert (j.foto()["fase"], j.foto()["gol_de_ouro"]) == ("vez", True)
    gol.lado = 0  # Bia's own goal
    j.chutar(1)
    s = sumula(j.passar_lance())
    assert (s["vencedor"], s["placar"]) == (0, [2, 1])
    assert (s["gols"][-1]["lado"], s["gols"][-1]["por"]) == (0, 1)


# --- leaving, being away ---


def test_dois_parados_no_gol_de_ouro_acaba_sem_vencedor() -> None:
    j = Jogo()
    j.placar(1, 1, LIMITE)
    for _ in range(PARADAS - 1):
        j.andar(TEMPO)
        assert j.foto()["fase"] == "vez"
    s = sumula(j.andar(TEMPO))
    assert (s["vencedor"], s["wo"], s["interrompida"]) == (None, False, True)
    assert not any(_paga(s, p) for p in participacoes(s))
    j.agir(0, "revanche")
    j.agir(1, "revanche")
    j.andar(PRAZO_SELECAO)
    j.agir(1, "sair")
    assert not j.sala.sumula()["interrompida"]  # the rematch is another match


def test_um_chute_zera_a_conta_dos_parados() -> None:
    j = Jogo()
    for _ in range(PARADAS - 1):
        j.andar(TEMPO)
    j.chutar(j.foto()["da_vez"])
    j.passar_lance()
    j.andar(TEMPO)
    assert j.foto()["fase"] == "vez"


@pytest.mark.parametrize(("chutou", "paga"), [(False, []), (True, [0])])
def test_sair_da_wo_e_so_paga_se_houve_chute(chutou, paga) -> None:
    j = Jogo()
    if chutou:
        j.chutar(0)
        j.passar_lance()
    s = sumula(j.agir(1, "sair"))
    assert (s["vencedor"], s["wo"]) == (0, True)
    assert [p.lugar for p in participacoes(s) if _paga(s, p)] == paga


@pytest.mark.parametrize("quem_sai", [0, 1])
def test_sair_no_meio_do_ultimo_gol_nao_muda_o_resultado(gol, quem_sai) -> None:
    j = Jogo()
    j.placar(2, 2)
    j.chutar(0)
    s = sumula(j.agir(quem_sai, "sair"))
    assert (s["vencedor"], s["placar"], s["wo"]) == (0, [3, 2], False)


def test_ausente_perde_para_quem_ficou() -> None:
    j = Jogo()
    j.sala.desconectou(1, j.agora)
    j.andar(TEMPO)
    s = sumula(j.andar(AUSENCIA - TEMPO))
    assert (s["vencedor"], s["wo"]) == (0, True)


def test_dois_ausentes_sem_vencedor_e_quem_volta_a_tempo_vence() -> None:
    for volta in (False, True):
        j = Jogo()
        j.chutar(0)
        j.passar_lance()
        j.sala.desconectou(0, j.agora)
        j.sala.desconectou(1, j.agora + 10 * S)
        assert j.andar(AUSENCIA) == []  # Ana lost, but Bia is not there to win
        if volta:
            j.sala.conectou(1, j.agora)
            s = sumula(j.andar(S))
            assert (s["vencedor"], s["wo"]) == (1, True)
        else:
            s = sumula(j.andar(10 * S))
            assert (s["vencedor"], s["interrompida"]) == (None, True)
            assert not any(_paga(s, p) for p in participacoes(s))


# --- the bot ---


def test_robo_leva_time_trio_e_espera_antes_de_chutar() -> None:
    j = Jogo("medio")
    foto = j.foto()
    do_robo = foto["trios"][1]
    assert len({i["estilo"] for i in do_robo}) == 3 and foto["jogadores"][1]["time"]
    assert all(i["id"] in da_semana(T0) for i in do_robo)
    assert all(i["estilo"] == POR_ID[i["id"]]["estilos"][0] for i in do_robo)
    assert j.sala.pensar() is None  # Ana's turn
    j.andar(TEMPO)
    vez, mesa, _ = j.sala.pensar()
    assert (vez, mesa) == (j.foto()["vez"], j.sala._jogo.mesa)
    assert j.sala.pensar() is None  # asked once
    j.sala.robo(vez, Chute(**FRACO))
    assert j.andar((ESPERA_ROBO[0] - 0.1) * S) == []
    [lance] = j.andar((ESPERA_ROBO[1] - ESPERA_ROBO[0] + 0.1) * S)
    assert (lance.tipo, lance.dados["jogador"]) == ("lance", 1)


def test_resposta_atrasada_do_robo_e_descartada() -> None:
    j = Jogo("medio")
    j.andar(TEMPO)
    vez, _, _ = j.sala.pensar()
    j.andar(TEMPO)  # it took the whole turn
    j.sala.robo(vez, Chute(**FRACO))
    j.andar(TEMPO)  # its next turn, and the old answer is not used
    assert j.andar(5 * S) == [] and j.foto()["da_vez"] == 1
    j.agir(0, "sair")
    j.sala.robo(j.foto()["vez"], Chute(**FRACO))
    assert j.andar(5 * S) == [] and j.foto()["fase"] == "fim"


def test_vez_passa_igual_no_motor() -> None:
    """The room's turn that runs out is the table's own."""
    j = Jogo()
    antes = j.sala._jogo
    j.andar(TEMPO)
    assert j.sala._jogo == passar_a_vez(antes)
