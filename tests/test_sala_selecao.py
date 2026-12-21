"""The team selection, PES style (docs/features/mano-selecao.md), in both games' rooms.

The two get in without a team; then each moves a cursor on its grid (the other sees it live),
locks a team, picks the kit, and both ready start the match. A deadline locks what is on the
cursor; 30 s away is a W.O.; the bot picks at once; the rematch goes back to the selection.
"""

import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.garrincha.sala import Sala as Garrincha
from geral.games.mano.sala import Sala as Mano
from geral.games.sala_de_dois import (
    AUSENCIA,
    INTERVALO_ACAO,
    INTERVALO_CURSOR,
    PRAZO_ESCOLHA,
    PRAZO_SELECAO,
)
from geral.games.salas import ErroSala
from geral.games.uniformes import CATALOGO

T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)
PASSO = INTERVALO_ACAO


def _mano(bot=None):
    return Mano("k7m2qx", "penaltis", bot, T0, random.Random(3), selecao=True)


def _garrincha(bot=None):
    return Garrincha("k7m2qx", bot, T0, random.Random(3), selecao=True)


@pytest.fixture(params=[_mano, _garrincha], ids=["mano", "garrincha"])
def nova(request):
    return request.param


def _dupla(nova, publica=True):
    sala = nova()
    sala.publica = publica
    sala.entrar("Ana", T0)
    if publica:
        sala.entrar("Bia", T0)
    return sala


def _sel(sala, jogador=0, agora=T0):
    return sala.foto(jogador, agora)["selecao"]


def _erro(sala, jogador, acao, agora):
    with pytest.raises(ErroSala) as erro:
        sala.agir(jogador, acao, agora)
    return erro.value.status


def test_selecao_abre_so_com_os_dois_dentro(nova):
    sala = nova()
    sala.publica = True
    sala.entrar("Ana", T0)
    assert sala.foto(0, T0)["fase"] == "espera"
    assert sala.na_lista() == {"anfitriao": "Ana", "time": None}  # no team yet
    eventos = sala.entrar("Bia", T0)[2]
    assert {e.para for e in eventos} == {0, 1}
    foto = sala.foto(1, T0)
    assert foto["fase"] == "selecao" and foto["papel"] is None
    assert foto["prazo"] == (T0 + PRAZO_SELECAO).isoformat()
    sel = foto["selecao"]
    assert sel["etapa"] == "time" and sel["bloqueado"] is None
    for lado in sel["lados"]:
        assert lado["cursor"] and lado["time"] is None and lado["uniforme"] is None
        assert not lado["pronto"] and not lado["bot"]


def test_sala_privada_aprova_antes_da_selecao(nova):
    sala = _dupla(nova, publica=False)
    sala.pedir("Bia", T0)
    assert sala.foto(0, T0)["fase"] == "espera"
    assert sala.foto(0, T0)["pedido"]["apelido"] == "Bia"
    assert sala.foto(1, T0)["fase"] == "pedido"
    eventos = sala.agir(0, {"tipo": "aceitar"}, T0)
    assert {e.para for e in eventos} == {0, 1}
    assert sala.foto(0, T0)["fase"] == sala.foto(1, T0)["fase"] == "selecao"


def test_cursor_aparece_para_o_outro(nova):
    sala = _dupla(nova)
    eventos = sala.agir(1, {"tipo": "cursor", "time": "vasco"}, T0)
    assert {e.para for e in eventos} == {0, 1}
    assert _sel(sala, 0)["lados"][1]["cursor"] == "vasco"
    agora = T0 + INTERVALO_CURSOR
    assert sala.agir(1, {"tipo": "cursor", "time": "vasco"}, agora) == []  # no change, no event
    # the cursor has its own, shorter, rate limit
    assert _erro(sala, 1, {"tipo": "cursor", "time": "abc"}, agora) == 429
    sala.agir(1, {"tipo": "cursor", "time": "abc"}, agora + INTERVALO_CURSOR)
    sala.agir(1, {"tipo": "time", "time": "abc"}, agora + INTERVALO_CURSOR)  # its own slot too
    assert _erro(sala, 0, {"tipo": "cursor", "time": "nada"}, T0) == 422


def test_entram_time_uniforme_confirmam_partida(nova):
    sala = _dupla(nova)
    sala.agir(0, {"tipo": "time", "time": "vasco"}, T0)
    assert _sel(sala)["etapa"] == "time"
    assert _sel(sala, 1)["lados"][0]["time"] == "vasco"
    sala.agir(1, {"tipo": "time", "time": "palmeiras"}, T0)
    sel = _sel(sala)
    assert sel["etapa"] == "uniforme"
    assert [lado["uniforme"] for lado in sel["lados"]] == ["casa", "casa"]
    sala.agir(1, {"tipo": "uniforme", "uniforme": "fora"}, T0 + PASSO)
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO)
    assert sala.foto(0, T0)["fase"] == "selecao"
    assert _erro(sala, 0, {"tipo": "uniforme", "uniforme": "fora"}, T0 + PASSO * 2) == 409
    sala.agir(1, {"tipo": "pronto"}, T0 + PASSO * 2)
    foto = sala.foto(0, T0 + PASSO * 2)
    assert foto["fase"] in sala.EM_JOGO and foto["selecao"] is None
    assert [(j["time"], j["uniforme"]) for j in foto["jogadores"]] == [
        ("vasco", "casa"),
        ("palmeiras", "fora"),
    ]


def test_voltar_ao_time_desfaz_o_uniforme(nova):
    sala = _dupla(nova)
    sala.agir(0, {"tipo": "time", "time": "vasco"}, T0)
    sala.agir(1, {"tipo": "time", "time": "abc"}, T0)
    sala.agir(1, {"tipo": "pronto"}, T0 + PASSO)
    sala.agir(0, {"tipo": "time", "time": None}, T0 + PASSO)  # "◄ Time"
    sel = _sel(sala)
    assert sel["etapa"] == "time"
    assert sel["lados"][0]["time"] is None and sel["lados"][1]["time"] == "abc"
    assert [(lado["uniforme"], lado["pronto"]) for lado in sel["lados"]] == [(None, False)] * 2


def test_mesmo_time_bloqueia_o_uniforme_ja_escolhido(nova):
    sala = _dupla(nova)
    sala.agir(0, {"tipo": "time", "time": "flamengo"}, T0)
    sala.agir(1, {"tipo": "time", "time": "flamengo"}, T0)
    assert [lado["uniforme"] for lado in _sel(sala)["lados"]] == ["casa", "fora"]
    assert _sel(sala, 1)["bloqueado"] == "casa"
    assert _sel(sala, 0)["bloqueado"] == "fora"
    assert _erro(sala, 1, {"tipo": "uniforme", "uniforme": "casa"}, T0 + PASSO) == 409


def test_prazo_trava_o_cursor(nova):
    sala = _dupla(nova)
    for j in (0, 1):
        sala.conectou(j, T0)
    sala.agir(0, {"tipo": "cursor", "time": "palmeiras"}, T0)
    sala.agir(1, {"tipo": "cursor", "time": "palmeiras"}, T0)
    assert sala.avancar(T0 + PRAZO_SELECAO - timedelta(seconds=1)) == []
    sala.avancar(T0 + PRAZO_SELECAO)
    foto = sala.foto(0, T0 + PRAZO_SELECAO)
    assert foto["fase"] in sala.EM_JOGO
    assert [(j["time"], j["uniforme"]) for j in foto["jogadores"]] == [
        ("palmeiras", "casa"),
        ("palmeiras", "fora"),
    ]


def test_wo_na_selecao(nova):
    sala = _dupla(nova)
    sala.conectou(0, T0)  # Bia never opens the events
    eventos = sala.avancar(T0 + AUSENCIA)
    fim = next(e for e in eventos if e.tipo == "fim")
    assert fim.dados["sumula"]["wo"] and fim.dados["sumula"]["vencedor"] == 0


def test_sair_na_selecao_e_wo(nova):
    sala = _dupla(nova)
    eventos = sala.agir(1, {"tipo": "sair"}, T0)
    fim = next(e for e in eventos if e.tipo == "fim")
    assert fim.dados["sumula"]["wo"] and fim.dados["sumula"]["vencedor"] == 0


def test_bot_escolhe_sozinho(nova):
    sala = nova("facil")
    eventos = sala.entrar("Ana", T0)[2]
    assert {e.para for e in eventos} == {0}
    sel = _sel(sala)
    assert sel["etapa"] == "time"
    bot = sel["lados"][1]
    assert bot["bot"] and bot["time"] and bot["pronto"]
    assert bot["time"] != sel["lados"][0]["cursor"]
    sala.agir(0, {"tipo": "time", "time": bot["time"]}, T0)  # the bot's own team: it changes kit
    assert [lado["uniforme"] for lado in _sel(sala)["lados"]] == ["casa", "fora"]
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO)
    assert sala.foto(0, T0 + PASSO)["fase"] in sala.EM_JOGO


def test_revanche_volta_a_selecao_com_as_escolhas(nova):
    sala = nova("facil")
    sala.entrar("Ana", T0)
    sala.conectou(0, T0)
    sala.agir(0, {"tipo": "time", "time": "csa"}, T0)
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO)
    agora = T0 + PASSO
    while sala.sumula() is None:  # nobody plays: every deadline runs out
        agora += PRAZO_ESCOLHA
        sala.avancar(agora)
    agora += PASSO
    sala.agir(0, {"tipo": "revanche"}, agora)
    foto = sala.foto(0, agora)
    assert foto["fase"] == "selecao" and foto["partida"] == 2
    ana, bot = foto["selecao"]["lados"]
    assert ana["cursor"] == "csa" and ana["time"] is None and not ana["pronto"]
    assert bot["time"] == foto["jogadores"][1]["time"] and bot["pronto"]


def test_acao_fora_da_fase_da_409(nova):
    sala = _dupla(nova)
    assert _erro(sala, 0, {"tipo": "pronto"}, T0) == 409  # still picking teams
    assert _erro(sala, 0, {"tipo": "uniforme", "uniforme": "casa"}, T0) == 409
    assert _erro(sala, 0, {"tipo": "time", "time": "nada"}, T0) == 422
    sala.agir(0, {"tipo": "time", "time": "abc"}, T0)
    assert _erro(sala, 0, {"tipo": "cursor", "time": "csa"}, T0 + PASSO) == 409  # locked
    sala.agir(1, {"tipo": "time", "time": "csa"}, T0)
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO)
    sala.agir(1, {"tipo": "pronto"}, T0 + PASSO)
    assert _erro(sala, 0, {"tipo": "cursor", "time": "csa"}, T0 + PASSO * 2) == 409  # in play
    assert _erro(sala, 0, {"tipo": "pronto"}, T0 + PASSO * 2) == 409


def test_sem_selecao_entra_direto_como_antes():
    """The tournament's rooms: the team comes from the sign-up, the match starts at once."""
    sala = Mano("t1", "penaltis", None, T0, random.Random(3))
    sala.entrar("Ana", T0, "flamengo")
    sala.entrar("Bia", T0, "flamengo")
    foto = sala.foto(0, T0)
    assert foto["fase"] in sala.EM_JOGO and foto["selecao"] is None
    assert [j["uniforme"] for j in foto["jogadores"]] == ["casa", "fora"]
    with pytest.raises(ErroSala) as erro:
        Mano("t2", "penaltis", None, T0, random.Random(3)).entrar("Ana", T0)
    assert erro.value.status == 422  # no selection: the team is required


def test_quem_cria_com_time_chega_com_ele_travado(nova):
    """Selection first, room after: the creator already confirmed a team on the create screen."""
    sala = nova()
    sala.publica = True
    sala.entrar("Ana", T0, "vasco")
    sala.entrar("Bia", T0, "abc")
    ana, bia = _sel(sala)["lados"]
    assert ana["time"] == ana["cursor"] == "vasco"
    assert bia["time"] is None and bia["cursor"] == "abc"  # who joins picks live
    assert _sel(sala)["etapa"] == "time"
    sala.agir(0, {"tipo": "time", "time": None}, T0)  # "Trocar" inside the 60 s
    assert _sel(sala)["lados"][0]["time"] is None


def test_quem_cria_com_time_contra_o_bot_vai_direto_ao_uniforme(nova):
    sala = nova("facil")
    sala.entrar("Ana", T0, "flamengo")
    sel = _sel(sala)
    assert sel["etapa"] == "uniforme"
    assert sel["lados"][0]["time"] == "flamengo" and sel["lados"][0]["uniforme"] == "casa"
    assert sel["lados"][1]["uniforme"] in ("casa", "fora")


def test_revanche_nao_trava_o_time_de_quem_criou(nova):
    sala = nova("facil")
    sala.entrar("Ana", T0, "csa")
    sala.conectou(0, T0)
    sala.agir(0, {"tipo": "pronto"}, T0)
    agora = T0
    while sala.sumula() is None:
        agora += PRAZO_ESCOLHA
        sala.avancar(agora)
    agora += PASSO
    sala.agir(0, {"tipo": "revanche"}, agora)
    ana = sala.foto(0, agora)["selecao"]["lados"][0]
    assert ana["cursor"] == "csa" and ana["time"] is None


def test_quem_joga_contra_o_bot_escolhe_a_camisa_dele(nova):
    sala = nova("facil")
    sala.entrar("Ana", T0)
    bot = _sel(sala)["lados"][1]["time"]
    sala.agir(0, {"tipo": "time", "time": "csa" if bot != "csa" else "abc"}, T0)
    assert _sel(sala)["lados"][1]["uniforme"] == "casa"
    sala.agir(0, {"tipo": "uniforme", "uniforme": "fora", "do_bot": True}, T0 + PASSO)
    assert [lado["uniforme"] for lado in _sel(sala)["lados"]] == ["casa", "fora"]
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO * 2)  # ready: the kits are set
    assert sala.foto(0, T0 + PASSO * 2)["fase"] in sala.EM_JOGO


def test_camisa_do_bot_respeita_o_mesmo_clube(nova):
    sala = nova("facil")
    sala.entrar("Ana", T0)
    sala.agir(0, {"tipo": "time", "time": _sel(sala)["lados"][1]["time"]}, T0)  # same club
    acao = {"tipo": "uniforme", "uniforme": "casa", "do_bot": True}
    assert _erro(sala, 0, acao, T0 + PASSO) == 409  # Ana wears it


def test_camisa_do_outro_so_contra_o_bot(nova):
    sala = _dupla(nova)
    for jogador in (0, 1):
        sala.agir(jogador, {"tipo": "time", "time": ("abc", "csa")[jogador]}, T0)
    acao = {"tipo": "uniforme", "uniforme": "fora", "do_bot": True}
    assert _erro(sala, 0, acao, T0 + PASSO) == 409


def test_camisa_historica_so_do_proprio_clube(nova):
    sala = nova("medio")
    sala.entrar("Ana", T0, "flamengo")
    assert _erro(sala, 0, {"tipo": "uniforme", "uniforme": "vasco-1923"}, T0 + PASSO) == 422
    sala.agir(0, {"tipo": "uniforme", "uniforme": "flamengo-1981"}, T0 + PASSO)
    lado = _sel(sala)["lados"][0]
    assert lado["uniforme"] == "flamengo-1981"
    assert lado["peca"] == {"nome": "Mundial de 81", "ano": "1981"}  # the other has no catalogue
    sala.agir(0, {"tipo": "pronto"}, T0 + PASSO * 2)
    assert sala.foto(0, T0 + PASSO * 2)["jogadores"][0]["uniforme"] == "flamengo-1981"


def test_mesma_camisa_historica_nao_entra_dos_dois_lados(nova):
    sala = _dupla(nova)
    for jogador in (0, 1):
        sala.agir(jogador, {"tipo": "time", "time": "abc"}, T0)
    sala.agir(0, {"tipo": "uniforme", "uniforme": "abc-1915"}, T0 + PASSO)
    assert _erro(sala, 1, {"tipo": "uniforme", "uniforme": "abc-1915"}, T0 + PASSO) == 409
    sala.agir(1, {"tipo": "uniforme", "uniforme": "abc-2001"}, T0 + PASSO * 2)
    assert [lado["uniforme"] for lado in _sel(sala)["lados"]] == ["abc-1915", "abc-2001"]


def test_bot_veste_uma_historica_do_clube_dele(nova):
    """Whose it is, the hub checked: it is mine, worn by the bot."""
    sala = nova("medio")
    sala.entrar("Ana", T0, "flamengo")
    bot = _sel(sala)["lados"][1]["time"]
    dele = next(p["id"] for p in CATALOGO if p["clube"] == bot)
    de_outro = next(p["id"] for p in CATALOGO if p["clube"] not in (bot, "flamengo"))
    acao = {"tipo": "uniforme", "do_bot": True}
    assert _erro(sala, 0, {**acao, "uniforme": de_outro}, T0 + PASSO) == 422
    sala.agir(0, {**acao, "uniforme": dele}, T0 + PASSO)
    lados = _sel(sala)["lados"]
    assert (lados[0]["uniforme"], lados[1]["uniforme"]) == ("casa", dele)
