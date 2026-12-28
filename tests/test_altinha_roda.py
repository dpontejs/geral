"""The Altinha's circle: the tap, the pass, the specials and why a ball fell."""

from random import Random
from typing import get_args

import pytest

from geral.games.altinha.roda import (
    CARGA,
    FINTA_REVELA,
    NIVEIS,
    RESPOSTA_MS,
    Implausivel,
    Roda,
    comecar,
    conferir_toque,
    foto,
    lancar,
    passar,
    prazo_ms,
    retomar,
    tocar,
    usar,
    vivos,
)
from geral.games.estilos import Estilo
from geral.games.setea0.modelos import JogadaInvalida

QUATRO: list[Estilo] = ["maestro", "cobrador", "matador", "driblador"]


def roda_de(estilos: list[Estilo], nivel="normal", semente=1) -> Roda:
    return comecar(estilos, nivel, Random(semente))


def com(roda: Roda, jogador: int, **mudou) -> Roda:
    js = list(roda.jogadores)
    js[jogador] = js[jogador].model_copy(update=mudou)
    return roda.model_copy(update={"jogadores": tuple(js)})


def com_a_bola(estilos: list[Estilo], jogador: int, erro_ms=0, **mudou) -> Roda:
    """`jogador` has just controlled the ball and is about to pass it."""
    roda = next(r for s in range(99) if (r := roda_de(estilos, semente=s)).bola.para == jogador)
    return com(tocar(roda, erro_ms), jogador, **mudou)


def especial_para(estilo: Estilo, para=1, n=3) -> Roda:
    """Player 0 sends his armed special to `para`."""
    roda = com_a_bola([estilo] + ["maestro"] * (n - 1), 0, carga=CARGA)
    return passar(usar(roda, 0), para, Random(1))


def test_comeca():
    roda = roda_de(QUATRO)
    assert (roda.fase, roda.toques, roda.bola.numero, roda.bola.especial) == ("voo", 0, 1, None)
    assert roda.bola.de != roda.bola.para


@pytest.mark.parametrize(("n", "vidas"), [(2, 3), (5, 3), (6, 2), (8, 2)])
def test_vidas(n, vidas):
    assert {j.vidas for j in roda_de(["maestro"] * n).jogadores} == {vidas}


@pytest.mark.parametrize("n", [1, 9])
def test_tamanho_da_roda(n):
    with pytest.raises(ValueError):
        roda_de(["maestro"] * n)


@pytest.mark.parametrize(
    ("erro", "qualidade"),
    [
        (0, "perfeito"),
        (-60, "perfeito"),
        (61, "bom"),
        (-135, "bom"),
        (136, "facil"),
        (280, "facil"),
    ],
)
def test_qualidade_do_toque(erro, qualidade):
    roda = tocar(roda_de(QUATRO), erro)
    assert (roda.fase, roda.qualidade, roda.toques) == ("passe", qualidade, 1)


@pytest.mark.parametrize(("nivel", "folga"), [("facil", 300), ("normal", 280), ("dificil", 200)])
def test_folga_por_nivel(nivel, folga):
    roda = roda_de(QUATRO, nivel)
    for erro in (-folga, folga):
        assert tocar(roda, erro).fase == "passe"
        assert tocar(roda, erro + (1 if erro > 0 else -1)).fase == "queda"


def test_toque_melhor_manda_bola_mais_rapida():
    voo = {}
    for erro in (0, 100, 200):
        voo[erro] = passar(com_a_bola(QUATRO, 0, erro), 1, Random(1)).bola.duracao_ms
    assert voo[0] < voo[100] < voo[200]


def test_a_bola_acelera_ate_o_minimo():
    roda = com_a_bola(QUATRO, 0, 100)
    voos = [
        lancar(roda.model_copy(update={"toques": t, "nivel": "facil"}), 1, Random(1)).duracao_ms
        for t in (0, 10, 500, 900)
    ]
    assert voos[0] > voos[1] > voos[2] == voos[3] == NIVEIS["facil"].minimo_ms


@pytest.mark.parametrize(("nivel", "desde"), [("facil", None), ("normal", 8), ("dificil", 3)])
def test_vento_por_nivel(nivel, desde):
    roda = com_a_bola(QUATRO, 0, 100).model_copy(update={"nivel": nivel})

    def ventos(toques):
        r = roda.model_copy(update={"toques": toques})
        return {lancar(r, 1, Random(s)).vento for s in range(50)}

    if desde is None:
        assert ventos(500) == {0}
    else:
        assert ventos(desde - 1) == {0}
        assert ventos(desde) == {-1, 0, 1}


def test_passe():
    roda = passar(com_a_bola(QUATRO, 0), 2, Random(1))
    assert (roda.fase, roda.bola.de, roda.bola.para, roda.bola.numero) == ("voo", 0, 2, 2)
    with pytest.raises(JogadaInvalida):
        passar(roda, 1, Random(1))


@pytest.mark.parametrize("para", [0, 3, 4, -1])
def test_destino_fora_da_roda(para):
    # himself, a man already out, and two seats that do not exist
    roda = com(com_a_bola(QUATRO, 0), 3, vidas=0)
    with pytest.raises(Implausivel):
        passar(roda, para, Random(1))


def test_quem_nao_escolhe_manda_bola_facil_para_alguem():
    roda = com_a_bola(QUATRO, 0)
    soltas = [passar(roda, None, Random(s)).bola for s in range(40)]
    assert {b.para for b in soltas} == {1, 2, 3}
    assert {b.qualidade for b in soltas} == {"facil"}


# --- who may tap, and when


def toque(roda: Roda, erro_ms=0, atraso=50, **mudou) -> None:
    pedido = {"jogador": roda.bola.para, "numero": roda.bola.numero} | mudou
    chegada = roda.bola.duracao_ms + erro_ms + atraso
    conferir_toque(roda, erro_ms=erro_ms, chegada_ms=chegada, **pedido)


def test_toque_repetido_nao_conta_duas_vezes():
    roda = roda_de(QUATRO)
    toque(roda)
    depois = tocar(roda, 0)
    with pytest.raises(JogadaInvalida):
        toque(depois)
    with pytest.raises(JogadaInvalida):
        tocar(depois, 0)
    # and once the next ball is up, the old number does not touch it
    voando = passar(depois, roda.bola.de, Random(1))
    with pytest.raises(JogadaInvalida):
        toque(voando, numero=roda.bola.numero)


def test_nao_toca_a_bola_do_outro():
    roda = roda_de(QUATRO)
    for j in {0, 1, 2, 3} - {roda.bola.para}:
        with pytest.raises(JogadaInvalida):
            toque(roda, jogador=j)


@pytest.mark.parametrize("erro", [-280, 0, 280])
def test_rede_lenta_nao_derruba(erro):
    roda = roda_de(QUATRO)
    toque(roda, erro, atraso=800)
    assert tocar(roda, erro).fase == "passe"


def test_hora_implausivel_422():
    roda = roda_de(QUATRO)
    for erro, atraso in [
        (0, -400),  # a "perfect" before the ball could have arrived
        (-551, 50),  # so early that no screen sends it
        (0, NIVEIS["normal"].folga_ms + RESPOSTA_MS + 1),  # the ball is already on the sand
    ]:
        with pytest.raises(Implausivel):
            toque(roda, erro, atraso)


def test_prazo():
    roda = roda_de(QUATRO)
    assert prazo_ms(roda) == roda.bola.duracao_ms + 280 + 1500


# --- the fall


@pytest.mark.parametrize(
    ("erro", "motivo"), [(-281, "cedo"), (-550, "cedo"), (281, "tarde"), (None, "sem_toque")]
)
def test_queda_diz_o_motivo(erro, motivo):
    roda = roda_de(QUATRO)
    caiu = tocar(roda, erro)
    q = caiu.queda
    assert (q.jogador, q.de) == (roda.bola.para, roda.bola.de)
    assert (q.motivo, q.erro_ms, q.especial, q.segurou) == (motivo, erro, None, False)
    assert caiu.jogadores[q.jogador].vidas == 2


@pytest.mark.parametrize("estilo", ["cobrador", "matador", "driblador", "folclorico"])
@pytest.mark.parametrize("n", [2, 3])
def test_queda_diz_o_especial(estilo, n):
    q = tocar(especial_para(estilo, n=n), None).queda
    assert (q.especial, q.de, q.jogador) == (estilo, 0, 1)


def test_queda_diz_a_bola_venenosa():
    assert tocar(passar(com_a_bola(QUATRO, 0, 0), 1, Random(1)), None).queda.qualidade == "perfeito"


def test_retoma_com_quem_deixou_cair():
    caiu = tocar(roda_de(QUATRO), None)
    roda = retomar(caiu, Random(1))
    assert (roda.fase, roda.toques, roda.queda) == ("voo", 0, None)
    assert roda.bola.de == caiu.queda.jogador
    assert roda.bola.numero == caiu.bola.numero + 1
    with pytest.raises(JogadaInvalida):
        retomar(roda, Random(1))


def test_quem_sai_nao_recebe_nem_lanca_mais():
    roda = roda_de(QUATRO)
    fora = roda.bola.para
    caiu = tocar(com(roda, fora, vidas=1), None)
    assert fora not in vivos(caiu)
    for s in range(30):
        bola = retomar(caiu, Random(s)).bola
        assert fora not in (bola.de, bola.para)


def test_vence_quem_sobra():
    roda = roda_de(["maestro", "matador"])
    fim = tocar(com(roda, roda.bola.para, vidas=1), None)
    assert (fim.fase, vivos(fim)) == ("fim", [roda.bola.de])
    with pytest.raises(JogadaInvalida):
        retomar(fim, Random(1))


# --- the specials


def test_especial_a_cada_tres_dominios():
    roda = roda_de(["paredao", "paredao"])
    for _ in range(4):
        with pytest.raises(JogadaInvalida):
            usar(roda, 0)
        roda = passar(tocar(roda, 0), None, Random(1))
    roda = passar(tocar(roda, 0), None, Random(1))
    assert max(j.carga for j in roda.jogadores) == CARGA
    pronto = next(i for i, j in enumerate(roda.jogadores) if j.carga == CARGA)
    assert usar(roda, pronto).jogadores[pronto].carga == 0


def test_especial_da_bola_so_com_a_bola_no_pe():
    roda = com(roda_de(["matador"] * 3), 0, carga=CARGA)
    with pytest.raises(JogadaInvalida):
        usar(roda, 0)
    minha = com_a_bola(["matador"] * 3, 0, carga=CARGA)
    armada = usar(minha, 0)
    with pytest.raises(JogadaInvalida):
        usar(armada, 0)
    # who runs out of time to choose still sends the armed ball
    solta = passar(armada, None, Random(1))
    assert (solta.bola.especial, solta.jogadores[0].carga, solta.armado) == ("matador", 0, False)


def test_maestro_amacia_so_a_proxima():
    base = com_a_bola(["matador", "maestro", "maestro"], 0, 100)
    base = usar(com(base, 1, carga=CARGA), 1)
    roda = passar(base, 1, Random(1))
    normal = passar(base, 2, Random(1))
    assert roda.bola.duracao_ms > normal.bola.duracao_ms
    assert not roda.jogadores[1].manso
    assert normal.jogadores[1].manso


def test_matador_manda_bomba():
    for erro in (0, 100, 200):  # faster than the ball he would send, however he controlled it
        base = com_a_bola(["matador"] * 3, 0, erro, carga=CARGA)
        bomba, comum = (passar(r, 1, Random(1)).bola.duracao_ms for r in (usar(base, 0), base))
        assert bomba < 0.85 * comum


def test_paredao_segura_um_erro():
    roda = roda_de(["paredao"] * 3)
    dono = roda.bola.para
    caiu = tocar(usar(com(roda, dono, carga=CARGA), dono), 400)
    assert caiu.jogadores[dono].vidas == 3
    assert (caiu.queda.segurou, caiu.queda.motivo, caiu.queda.erro_ms) == (True, "tarde", 400)
    assert not caiu.jogadores[dono].escudo


def test_o_escudo_vale_so_na_proxima_bola():
    roda = roda_de(["paredao"] * 3)
    dono = roda.bola.para
    dominou = tocar(usar(com(roda, dono, carga=CARGA), dono), 0)
    assert not dominou.jogadores[dono].escudo


# --- the feint


@pytest.mark.parametrize("n", [2, 3, 8])
def test_finta_so_revela_no_meio(n):
    roda = especial_para("driblador", n=n)
    bola = roda.bola
    assert bola.para == 1
    # with only two in the circle, he pretends to keep it
    assert bola.falso == 0 if n == 2 else bola.falso not in (0, 1)
    meio = bola.duracao_ms * FINTA_REVELA
    for j in range(n):
        antes = foto(roda, j, meio - 1)
        assert antes.bola == bola.model_copy(
            update={"para": bola.falso, "falso": None, "especial": None}
        )
        assert antes.jogadores[0].carga == CARGA  # spending it would tell too
        assert foto(roda, j, meio).bola == bola


def test_finta_voa_no_tempo_da_bola_comum():
    base = com_a_bola(["driblador", "maestro", "maestro"], 0, 0, carga=CARGA)
    for manso in (False, True):
        r = com(com(base, 1, manso=manso), 2, manso=manso)
        comum, finta = (passar(x, 1, Random(1)).bola for x in (r, usar(r, 0)))
        assert comum.duracao_ms == finta.duracao_ms


def test_a_finta_dribla_a_bola_mansa():
    # a soft flight for a man who is not on the screen would give the feint away
    base = com(com_a_bola(["driblador", "maestro", "maestro"], 0, carga=CARGA), 1, manso=True)
    roda = passar(usar(base, 0), 1, Random(1))
    assert roda.bola.duracao_ms == passar(base, 2, Random(1)).bola.duracao_ms
    assert roda.jogadores[1].manso


def test_nao_toca_a_finta_antes_de_ver():
    roda = especial_para("driblador")
    lenta = roda.model_copy(update={"bola": roda.bola.model_copy(update={"duracao_ms": 800})})
    with pytest.raises(Implausivel):
        toque(lenta, -401)
    toque(lenta, -399)


def test_so_o_dono_ve_o_especial_armado():
    armada = usar(com_a_bola(["driblador"] * 3, 0, carga=CARGA), 0)
    assert foto(armada, 0, 0).armado
    assert not foto(armada, 1, 0).armado


def test_todo_estilo_tem_especial():
    for estilo in get_args(Estilo):
        roda = usar(com_a_bola([estilo] * 2, 0, carga=CARGA), 0)
        assert roda.armado or roda.jogadores[0].manso or roda.jogadores[0].escudo
