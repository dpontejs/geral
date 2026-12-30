"""The Altinha's circle: the tap, the pass, the specials and why a ball fell."""

from random import Random
from typing import get_args

import pytest

from geral.games.altinha.roda import (
    APERTO,
    CARGA,
    CARREGA,
    FINTA_REVELA,
    NIVEIS,
    PISO_MS,
    RESPOSTA_MS,
    RITMO_MAX,
    Implausivel,
    Roda,
    comecar,
    conferir_toque,
    folga,
    foto,
    lancar,
    limite,
    passar,
    prazo_ms,
    retomar,
    ritmo,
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


@pytest.mark.parametrize("limite", [280, 100])
@pytest.mark.parametrize(
    ("parte", "qualidade"),
    [
        (0, "perfeito"),
        (-0.13, "perfeito"),
        (0.14, "bom"),
        (-0.44, "bom"),
        (0.45, "facil"),
        (1, "facil"),
    ],
)
def test_qualidade_e_uma_parte_da_folga(limite, parte, qualidade):
    roda = roda_de(QUATRO)
    roda = roda.model_copy(update={"bola": roda.bola.model_copy(update={"folga_ms": limite})})
    roda = tocar(roda, int(parte * limite))
    assert (roda.fase, roda.qualidade, roda.toques) == ("passe", qualidade, 1)


@pytest.mark.parametrize("nivel", NIVEIS)
@pytest.mark.parametrize("calor", [0, 18, 40])
def test_a_folga_e_a_da_bola(nivel, calor):
    roda = com_a_bola(QUATRO, 0, 100).model_copy(update={"nivel": nivel, "calor": calor})
    roda = passar(roda, 1, Random(1))
    limite = roda.bola.folga_ms
    assert limite == folga(nivel, calor, "bom")
    for erro in (-limite, limite):
        assert tocar(roda, erro).fase == "passe"
        caiu = tocar(roda, erro + (1 if erro > 0 else -1))
        assert (caiu.fase, caiu.queda.folga_ms) == ("queda", limite)


@pytest.mark.parametrize("nivel", NIVEIS)
def test_a_folga_encolhe_a_cada_toque_ate_o_minimo(nivel):
    r = NIVEIS[nivel]
    folgas = [folga(nivel, c, "bom") for c in range(200)]
    assert (folgas[0], folgas[-1]) == (r.folga_ms, r.folga_minima_ms)
    assert folgas == sorted(folgas, reverse=True)
    assert len(set(folgas[:25])) == 25  # each touch counts while the game is on
    # at first there is time to see the green and tap; later only by the closing ring
    assert 2 * folgas[0] > 400 and (nivel == "facil" or 2 * folgas[25] < 250)


def test_nivel_mais_dificil_nunca_da_mais_folga():
    for c in range(200):
        f = [folga(n, c, "bom") for n in ("facil", "normal", "dificil")]
        assert f == sorted(f, reverse=True), c


def test_bola_venenosa_aperta_quem_recebe():
    limites = [passar(com_a_bola(QUATRO, 0, e), 1, Random(1)).bola.folga_ms for e in (0, 100, 200)]
    assert limites == sorted(limites) and len(set(limites)) == 3
    assert APERTO["perfeito"] < APERTO["bom"] < APERTO["facil"]


# --- the ways to control it


@pytest.mark.parametrize(
    ("dominio", "qualidades"),
    [
        ("simples", ["perfeito", "bom", "facil"]),
        ("peito", ["perfeito", "perfeito", "bom"]),
        ("efeito", ["perfeito", "perfeito", "perfeito"]),
    ],
)
def test_dominio_mais_dificil_manda_bola_melhor_e_carrega_mais(dominio, qualidades):
    roda = roda_de(QUATRO)
    dono, margem = roda.bola.para, limite(roda.bola, dominio)
    for parte, qualidade in zip((0, 0.4, 1), qualidades, strict=True):
        dominou = tocar(roda, int(parte * margem), dominio)
        assert dominou.qualidade == qualidade
        assert dominou.jogadores[dono].carga == CARREGA[dominio]
    quase = com(roda, dono, carga=CARGA - 1)
    assert tocar(quase, 0, dominio).jogadores[dono].carga == CARGA  # the rest is lost


def test_errar_a_janela_do_dominio_derruba_mesmo_no_verde():
    roda = roda_de(QUATRO)
    margens = [limite(roda.bola, d) for d in ("simples", "peito", "efeito")]
    assert margens == sorted(margens, reverse=True) and margens[0] == roda.bola.folga_ms
    for dominio, margem in zip(("peito", "efeito"), margens[1:], strict=True):
        assert tocar(roda, margem, dominio).fase == "passe"
        for erro in (margem + 1, -margem - 1):
            assert tocar(roda, erro).fase == "passe"
            q = tocar(roda, erro, dominio).queda
            assert (q.dominio, q.folga_ms, q.erro_ms) == (dominio, margem, erro)


def test_nenhuma_bola_voa_menos_que_o_piso():
    roda = com_a_bola(["matador"] * 3, 0, 0, armado=True)
    roda = roda.model_copy(update={"calor": 90, "nivel": "dificil"})
    assert min(lancar(roda, 1, Random(s)).duracao_ms for s in range(30)) == PISO_MS


def test_ritmo_do_placar():
    ritmos = [ritmo(c) for c in range(100)]
    assert ritmos == sorted(ritmos) and set(ritmos) == set(range(1, RITMO_MAX + 1))


def test_toque_melhor_manda_bola_mais_rapida():
    voo = {}
    for erro in (0, 100, 200):
        voo[erro] = passar(com_a_bola(QUATRO, 0, erro), 1, Random(1)).bola.duracao_ms
    assert voo[0] < voo[100] < voo[200]


def test_a_bola_acelera_ate_o_minimo():
    roda = com_a_bola(QUATRO, 0, 100)
    voos = [
        lancar(roda.model_copy(update={"calor": t, "nivel": "facil"}), 1, Random(1)).duracao_ms
        for t in (0, 10, 500, 900)
    ]
    assert voos[0] > voos[1] > voos[2] == voos[3] == NIVEIS["facil"].minimo_ms


@pytest.mark.parametrize(("nivel", "desde"), [("facil", None), ("normal", 8), ("dificil", 3)])
def test_vento_por_nivel(nivel, desde):
    roda = com_a_bola(QUATRO, 0, 100).model_copy(update={"nivel": nivel})

    def ventos(calor):
        r = roda.model_copy(update={"calor": calor})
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


@pytest.mark.parametrize("parte", [-1, 0, 1])
def test_rede_lenta_nao_derruba(parte):
    roda = roda_de(QUATRO)
    erro = parte * roda.bola.folga_ms
    toque(roda, erro, atraso=800)
    assert tocar(roda, erro).fase == "passe"


def test_hora_implausivel_422():
    roda = roda_de(QUATRO)
    for erro, atraso in [
        (0, -400),  # a "perfect" before the ball could have arrived
        (-551, 50),  # so early that no screen sends it
        (0, roda.bola.folga_ms + RESPOSTA_MS + 1),  # the ball is already on the sand
    ]:
        with pytest.raises(Implausivel):
            toque(roda, erro, atraso)


def test_prazo():
    roda = roda_de(QUATRO)
    assert prazo_ms(roda) == roda.bola.duracao_ms + roda.bola.folga_ms + 1500


# --- the fall


@pytest.mark.parametrize(
    ("erro", "motivo"), [(-400, "cedo"), (-550, "cedo"), (400, "tarde"), (None, "sem_toque")]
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
    caiu = tocar(roda_de(QUATRO).model_copy(update={"toques": 9, "calor": 17}), None)
    roda = retomar(caiu, Random(1))
    # the board starts over, the difficulty from half of what they had reached
    assert (roda.fase, roda.toques, roda.calor, roda.queda) == ("voo", 0, 8, None)
    assert roda.bola.folga_ms == folga("normal", 8, "bom")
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
    assert usar(roda, pronto).jogadores[pronto].armado


@pytest.mark.parametrize("estilo", get_args(Estilo))
@pytest.mark.parametrize("fase", ["voo", "passe", "queda"])
def test_arma_e_desarma_a_qualquer_hora_sem_gastar(estilo, fase):
    voo = roda_de([estilo] * 3)
    roda = {"voo": voo, "passe": tocar(voo, 0), "queda": tocar(voo, None)}[fase]
    for j in range(3):  # with the ball or without it
        r = com(roda, j, carga=CARGA)
        armada = usar(r, j)
        assert (armada.jogadores[j].armado, armada.jogadores[j].carga) == (True, CARGA)
        assert usar(armada, j) == r


def test_quem_saiu_ou_a_partida_que_acabou_nao_arma():
    roda = com(roda_de(["maestro"] * 3), 0, carga=CARGA, vidas=0)
    with pytest.raises(JogadaInvalida):
        usar(roda, 0)
    dupla = roda_de(["maestro"] * 2)
    fim = tocar(com(dupla, dupla.bola.para, vidas=1), None)
    with pytest.raises(JogadaInvalida):
        usar(com(fim, dupla.bola.de, carga=CARGA), dupla.bola.de)


@pytest.mark.parametrize("estilo", ["cobrador", "matador", "driblador", "folclorico"])
def test_armado_com_a_bola_nos_outros_vale_no_proximo_passe(estilo):
    roda = com_a_bola([estilo] * 3, 1)
    roda = usar(com(roda, 0, carga=CARGA), 0)
    # the others' balls go by and it waits
    roda = passar(roda, 0, Random(1))
    assert (roda.bola.especial, roda.jogadores[0].armado) == (None, True)
    roda = tocar(roda, 0)
    # who runs out of time to choose still sends the armed ball
    solta = passar(roda, None, Random(1))
    eu = solta.jogadores[0]
    assert (solta.bola.especial, eu.carga, eu.armado) == (estilo, 0, False)


def test_maestro_amacia_so_a_proxima():
    base = com_a_bola(["matador", "maestro", "maestro"], 0, 100)
    base = usar(com(base, 1, carga=CARGA), 1)
    roda = passar(base, 1, Random(1))
    normal = passar(base, 2, Random(1))
    assert roda.bola.duracao_ms > normal.bola.duracao_ms
    assert roda.bola.mansa and not normal.bola.mansa
    assert (roda.jogadores[1].armado, roda.jogadores[1].carga) == (False, 0)
    assert (normal.jogadores[1].armado, normal.jogadores[1].carga) == (True, CARGA)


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
    assert (caiu.jogadores[dono].armado, caiu.jogadores[dono].carga) == (False, 0)


def test_o_escudo_vale_so_na_proxima_bola():
    roda = roda_de(["paredao"] * 3)
    dono = roda.bola.para
    dominou = tocar(usar(com(roda, dono, carga=CARGA), dono), 0)
    # needed or not, it is spent, and the touch starts the next charge
    assert (dominou.jogadores[dono].armado, dominou.jogadores[dono].carga) == (False, 1)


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
        # spending it would tell the others too; he knows, and his button must not say it is ready
        assert antes.jogadores[0].carga == (CARGA if j else 0)
        assert foto(roda, j, meio).bola == bola


def test_finta_voa_no_tempo_da_bola_comum():
    base = com_a_bola(["driblador", "maestro", "maestro"], 0, 0, carga=CARGA)
    for armado in (False, True):
        r = com(com(base, 1, armado=armado), 2, armado=armado)
        comum, finta = (passar(x, 1, Random(1)).bola for x in (r, usar(r, 0)))
        assert comum.duracao_ms == finta.duracao_ms


def test_a_finta_dribla_a_bola_mansa():
    # a soft flight for a man who is not on the screen would give the feint away
    base = com(com_a_bola(["driblador", "maestro", "maestro"], 0, carga=CARGA), 1, armado=True)
    roda = passar(usar(base, 0), 1, Random(1))
    assert roda.bola.duracao_ms == passar(base, 2, Random(1)).bola.duracao_ms
    assert roda.jogadores[1].armado


def test_nao_toca_a_finta_antes_de_ver():
    roda = especial_para("driblador")
    lenta = roda.model_copy(update={"bola": roda.bola.model_copy(update={"duracao_ms": 800})})
    with pytest.raises(Implausivel):
        toque(lenta, -401)
    toque(lenta, -399)


@pytest.mark.parametrize("estilo", get_args(Estilo))
def test_so_o_dono_ve_o_especial_armado(estilo):
    pronta = com(com_a_bola([estilo] * 3, 1), 0, carga=CARGA)
    armada = usar(pronta, 0)
    assert foto(armada, 0, 0).jogadores[0].armado
    for j in (1, 2):
        assert foto(armada, j, 0) == foto(pronta, j, 0)  # not even by the charge
