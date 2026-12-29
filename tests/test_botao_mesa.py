"""The table's physics, the styles and the end of a Futebol de Botão match."""

import math
from itertools import combinations
from random import Random

import pytest
from pydantic import ValidationError

from geral.games.botao.mesa import (
    ALTURA,
    BOCA,
    BOLA,
    FORCA,
    FORCA_MATADOR,
    GOLEIRO,
    LARGURA,
    LIMITE,
    RAIO_BOLA,
    RAIO_BOTAO,
    Chute,
    Mesa,
    TrioInvalido,
    chutar,
    formar,
    indice,
    jogar,
    nova_partida,
    passar_a_vez,
    vencedor,
)

MEIO = ALTURA / 2
COMUNS = ("zagueiro",) * 3
PAR_DE_FORCAS = (("matador", 0.5), ("zagueiro", 0.5 * FORCA_MATADOR / FORCA))  # the same speed


def mesa(primeiro="zagueiro", rival="zagueiro", **posicoes) -> Mesa:
    """The kick-off with side 0's first button in a style, and some pieces moved (p0=ball)."""
    m = formar(((primeiro, *COMUNS[1:]), (rival, *COMUNS[1:])))
    pos = list(m.posicoes)
    for nome, xy in posicoes.items():
        pos[int(nome[1:])] = xy
    return m.model_copy(update={"posicoes": tuple(pos)})


def reto(m: Mesa, forca=1.0, semente=0, angulo=0.0):
    return chutar(m, 0, Chute(botao=0, angulo=angulo, forca=forca), Random(semente))


def velocidade_inicial(lance, peca):
    (x0, y0), (x1, y1) = lance.quadros[0][peca], lance.quadros[1][peca]
    return math.hypot(x1 - x0, y1 - y0)


def test_formacao_e_espelhada():
    pos = formar((COMUNS, COMUNS)).posicoes
    assert pos[BOLA] == (LARGURA / 2, MEIO)
    for a, b in zip(pos[1:6], pos[6:], strict=True):
        assert a[0] + b[0] == LARGURA and a[1] == b[1]


def test_trio_com_estilo_repetido_e_recusado():
    bom = ("matador", "maestro", "paredao")
    for times in ((bom, ("matador", "maestro", "matador")), (("paredao",) * 3, bom)):
        with pytest.raises(TrioInvalido):
            nova_partida(times, vez=0)
    assert nova_partida((bom, bom), vez=0).mesa.estilos == (bom, bom)  # the rival may repeat ours


@pytest.mark.parametrize("ruim", [{"botao": 5}, {"forca": 0}, {"forca": 1.1}, {"angulo": 4}])
def test_chute_fora_dos_limites(ruim):
    with pytest.raises(ValidationError):
        Chute(**{"botao": 0, "angulo": 0, "forca": 1} | ruim)


def test_gol_quando_o_centro_passa_a_linha():
    # the rival's keeper stands low, the ball goes straight in above him
    m = mesa(p0=(700, MEIO - 80), p1=(600, MEIO - 80))
    lance = reto(m)
    assert lance.gol == 0
    assert lance.quadros[-1][BOLA][0] > LARGURA
    assert lance.mesa == formar(m.estilos)  # whoever conceded restarts from the kick-off


def test_gol_tambem_atras_do_goleiro():
    # resting past the keeper, over the line but with its centre still in: a nudge is a goal
    m = mesa(p0=(LARGURA - 4, MEIO + 70), p1=(LARGURA - 60, MEIO + 85))
    assert reto(m, 0.3).gol == 0


def test_bola_parada_na_boca_do_gol_sempre_tem_botao_que_alcanca():
    # a big button may not fit between the keeper and the wall, and the ball would rest there
    # for good: every place it can rest in must have a legal place for a button touching it
    folga = 1  # px of real push, not a graze
    for x in range(RAIO_BOLA + 1):
        for dy in range(BOCA - RAIO_BOLA + 1):
            quadro = list(formar((COMUNS, COMUNS)).posicoes)
            quadro[BOLA] = (x, MEIO + dy)
            gx, gy = quadro[indice(0, GOLEIRO)]
            if math.dist((x, MEIO + dy), (gx, gy)) < RAIO_BOLA + RAIO_BOTAO:
                continue
            perto = RAIO_BOLA + RAIO_BOTAO - folga
            voltas = (math.radians(g) for g in range(-90, 91))
            lugares = ((x + perto * math.cos(a), MEIO + dy + perto * math.sin(a)) for a in voltas)
            if any(
                bx >= RAIO_BOTAO and math.dist((bx, by), (gx, gy)) >= 2 * RAIO_BOTAO
                for bx, by in lugares
            ):
                continue
            # beside the keeper, too tight for the others: he takes it out himself
            m = formar((COMUNS, COMUNS)).model_copy(update={"posicoes": tuple(quadro)})
            reto_nela = Chute(botao=GOLEIRO, angulo=math.atan2(MEIO + dy - gy, x - gx), forca=0.5)
            assert chutar(m, 0, reto_nela, Random(0)).mesa.posicoes[BOLA] != quadro[BOLA], (x, dy)


def test_formacao_sem_botao_sobreposto():
    pos = formar((COMUNS, COMUNS)).posicoes
    raios = [RAIO_BOLA] + 2 * 5 * [RAIO_BOTAO]
    for i, j in combinations(range(11), 2):
        assert math.dist(pos[i], pos[j]) > raios[i] + raios[j]


def test_bola_sobre_a_linha_nao_e_gol():
    m = mesa(p0=(LARGURA - 4, MEIO + 70))
    assert reto(m, 0.05).gol is None


def test_gol_contra_conta_para_o_outro():
    m = mesa(p0=(100, MEIO - 80), p1=(200, MEIO - 80))
    assert reto(m, angulo=math.pi).gol == 1


@pytest.mark.parametrize("estilo", ["matador", "folclorico", "cobrador"])
def test_mesmo_chute_mesmo_lance(estilo):
    assert reto(mesa(estilo), 0.9, semente=7) == reto(mesa(estilo), 0.9, semente=7)


def test_nada_sai_da_mesa():
    rng = Random(1)
    estilos = ["maestro", "cobrador", "matador", "driblador", "paredao", "folclorico"]
    m = formar((COMUNS, COMUNS))
    for n in range(500):
        if n % 25 == 0:
            m = formar(tuple(tuple(rng.sample(estilos, 3)) for _ in range(2)))
        chute = Chute(
            botao=rng.randrange(5),
            angulo=rng.uniform(-math.pi, math.pi),
            forca=rng.uniform(0.3, 1),
        )
        lance = chutar(m, n % 2, chute, rng)
        for quadro in lance.quadros:
            for i, (x, y) in enumerate(quadro):
                assert math.isfinite(x) and math.isfinite(y)
                if i == BOLA:
                    na_boca = abs(y - MEIO) < BOCA
                    assert na_boca or RAIO_BOLA <= x <= LARGURA - RAIO_BOLA
                    assert RAIO_BOLA <= y <= ALTURA - RAIO_BOLA
                else:
                    assert RAIO_BOTAO <= x <= LARGURA - RAIO_BOTAO
                    assert RAIO_BOTAO <= y <= ALTURA - RAIO_BOTAO
        m = lance.mesa


def test_quadros_a_trinta_por_segundo_do_inicio_ao_fim():
    m = mesa()
    lance = reto(m, 0.5)
    assert lance.quadros[0] == m.posicoes
    assert lance.quadros[-1] == lance.mesa.posicoes
    # friction alone says when the button would stop: about 2.5 s
    livre = reto(mesa(p1=(330, 40), p2=(250, 200)), 0.5)
    assert 65 <= len(livre.quadros) <= 85


def test_goleiro_e_um_botao_que_fica_onde_parar():
    m = mesa(p0=(450, 60), p2=(120, 480), p3=(250, 520))
    lance = chutar(m, 0, Chute(botao=GOLEIRO, angulo=math.pi / 2, forca=0.3), Random(0))
    x, y = lance.mesa.posicoes[indice(0, GOLEIRO)]
    assert y > MEIO + 60 and lance.mesa.posicoes == lance.quadros[-1]
    # and the next play, somewhere else, leaves him there
    depois = chutar(lance.mesa, 1, Chute(botao=3, angulo=0, forca=0.1), Random(0))
    assert depois.mesa.posicoes[indice(0, GOLEIRO)] == (x, y)


def test_goleiro_sai_do_lugar_menos_que_um_botao_comum():
    def empurrao(peca):
        m = mesa(p0=(450, 500), p1=(300, 60))
        pos = list(m.posicoes)
        pos[indice(1, peca)] = (420, 60)
        m = m.model_copy(update={"posicoes": tuple(pos)})
        return reto(m, 0.5).mesa.posicoes[indice(1, peca)][0] - 420

    assert 0 < empurrao(GOLEIRO) < 0.9 * empurrao(3)


# each style against the plain defender


def test_maestro_toca_igual_ao_zagueiro():
    # his gift is seeing the path (the screen, and the bot's aim): the kick itself is the same
    assert reto(mesa("maestro")).quadros == reto(mesa()).quadros


def test_cobrador_faz_curva_para_o_gol():
    longe = {"p0": (400, 120), "p1": (330, 120), "p7": (650, 500), "p8": (650, 520)}
    comum, curva = reto(mesa(**longe), 0.8), reto(mesa("cobrador", **longe), 0.8)
    assert comum.quadros[12][BOLA][1] == pytest.approx(120, abs=1)
    assert curva.quadros[12][BOLA][1] > 150  # a curve anyone sees


def test_matador_chuta_mais_forte_e_erra_a_mira():
    i = indice(0, 0)
    comum, forte = reto(mesa()), reto(mesa("matador"))
    assert velocidade_inicial(forte, i) > 1.1 * velocidade_inicial(comum, i)
    angulos = []
    for s in range(200):
        (x0, y0), (x1, y1) = (q[i] for q in reto(mesa("matador"), semente=s).quadros[:2])
        angulos.append(math.degrees(math.atan2(y1 - y0, x1 - x0)))
    assert min(angulos) < -3 and max(angulos) > 3
    assert max(map(abs, angulos)) <= 3.6


def empurrado(estilo="matador", rival="zagueiro", peca=1, botao=1):
    """How far a rival's piece goes, short of the wall, when our button is kicked at it."""
    i, meu = indice(1, peca), indice(0, botao)
    m = formar((("zagueiro", estilo, "zagueiro"), (COMUNS[0], rival, COMUNS[0])))
    pos = list(m.posicoes)
    pos[meu], pos[i] = (200, 60), (300, 60)
    m = m.model_copy(update={"posicoes": tuple(pos)})
    fim = chutar(m, 0, Chute(botao=botao, angulo=0, forca=0.3), Random(0)).mesa.posicoes[i]
    return math.dist(fim, (300, 60))


def test_matador_afasta_o_rival_pelo_menos_o_dobro():
    assert empurrado() >= 2 * empurrado("zagueiro")
    assert empurrado(rival="paredao") >= 2 * empurrado("zagueiro", rival="paredao")


def test_empurrao_e_so_do_matador_no_chute_dele():
    # another button's kick with him on the team
    assert empurrado(botao=2) == empurrado("zagueiro", botao=2)
    # his team-mate goes as far as a kick that strong sends him, and no more
    m = {"p0": (450, 500), "p1": (200, 60), "p2": (300, 60)}
    forte, comum = (reto(mesa(e, **m), f).mesa.posicoes[2] for e, f in PAR_DE_FORCAS)
    assert forte[0] == pytest.approx(comum[0], abs=8)


def test_driblador_atravessa_os_rivais_menos_o_goleiro():
    rival = indice(1, 0)
    m = {"p0": (450, 60), "p1": (400, MEIO), f"p{rival}": (520, MEIO)}
    assert reto(mesa(**m), 0.6).mesa.posicoes[rival] != (520, MEIO)
    passou = reto(mesa("driblador", **m), 0.6)
    assert passou.mesa.posicoes[rival] == (520, MEIO)
    assert passou.mesa.posicoes[indice(0, 0)][0] > 520 + 2 * RAIO_BOTAO
    goleiro = reto(
        mesa("driblador", p0=(450, 60), p1=(700, MEIO), p9=(600, 60), p10=(800, MEIO)), 1
    )
    assert all(q[indice(0, 0)][0] < q[indice(1, GOLEIRO)][0] for q in goleiro.quadros)


def test_paredao_quase_nao_sai_do_lugar():
    rival = indice(1, 0)
    m = {"p0": (450, 60), "p1": (400, MEIO), f"p{rival}": (520, MEIO)}

    def empurrao(estilo):
        return reto(mesa(rival=estilo, **m), 0.4).mesa.posicoes[rival][0] - 520

    assert 0 < empurrao("paredao") < 0.7 * empurrao("zagueiro")


def test_folclorico_as_vezes_joga_de_novo_se_tocar_na_bola():
    vezes = sum(reto(mesa("folclorico"), 0.5, s).de_novo for s in range(300))
    assert 0.18 < vezes / 300 < 0.32
    longe = mesa("folclorico", p0=(450, 60))
    assert not any(reto(longe, 0.1, s).de_novo for s in range(30))
    assert not any(reto(mesa(), 0.5, s).de_novo for s in range(30))


# (ball, his button, the rival's) at the end of the same kick: any change in the physics shows here,
# and then the balance has to be measured again (test_botao_calibragem.py)
REFERENCIA = {
    "maestro": ((721.5, 142.1), (546.5, 247.0), (740.0, 212.7)),
    "cobrador": ((824.9, 124.6), (546.5, 247.0), (704.6, 201.2)),
    "matador": ((857.4, 13.7), (542.8, 251.8), (740.4, 200.9)),
    "driblador": ((754.7, 198.2), (689.0, 242.3), (600.0, 190.0)),
    "paredao": ((754.7, 282.2), (641.4, 183.1), (852.8, 180.7)),
    "folclorico": ((721.5, 142.1), (546.5, 247.0), (740.0, 212.7)),
}


@pytest.mark.parametrize("estilo", REFERENCIA)
def test_lance_de_referencia(estilo):
    m = mesa(estilo, p0=(500, 150), p1=(400, 170), p6=(600, 190), p7=(700, 120))
    lance = reto(m, 0.7, semente=1)
    pos = lance.mesa.posicoes
    for peca, onde in zip((BOLA, indice(0, 0), indice(1, 0)), REFERENCIA[estilo], strict=True):
        assert pos[peca] == pytest.approx(onde, abs=0.5)
    assert lance.de_novo == (estilo == "folclorico")


# the match


@pytest.mark.parametrize(
    ("gols", "jogadas", "quem"),
    [
        ((3, 0), 9, 0),
        ((2, 1), LIMITE - 1, None),
        ((2, 1), LIMITE, 0),
        ((0, 1), LIMITE, 1),
        ((1, 1), LIMITE, None),
        ((1, 1), LIMITE + 9, None),
        ((1, 2), LIMITE + 10, 1),  # golden goal
    ],
)
def test_vencedor(gols, jogadas, quem):
    assert vencedor(gols, jogadas) == quem


def test_partida_troca_a_vez_e_conta_o_gol():
    p = nova_partida((COMUNS, COMUNS), vez=0)
    toque = Chute(botao=3, angulo=math.pi, forca=0.1)
    p, _ = jogar(p, toque, Random(0))
    assert (p.vez, p.jogadas, p.gols) == (1, 1, (0, 0))
    p = passar_a_vez(p)
    assert (p.vez, p.jogadas) == (0, 2)
    na_cara = mesa(p0=(700, MEIO - 80), p1=(600, MEIO - 80))
    p, lance = jogar(
        p.model_copy(update={"mesa": na_cara}), Chute(botao=0, angulo=0, forca=1), Random(0)
    )
    assert (p.vez, p.gols) == (1, (1, 0)) and lance.gol == 0


def test_quem_faz_contra_sofreu_e_recomeca():
    # who conceded restarts, even when the goal came from the other side's own kick
    contra = mesa(p0=(100, MEIO - 80), p1=(200, MEIO - 80))
    p = nova_partida(contra.estilos, vez=0).model_copy(update={"mesa": contra})
    p, _ = jogar(p, Chute(botao=0, angulo=math.pi, forca=1), Random(0))
    assert (p.gols, p.vez) == ((0, 1), 0)


def test_partida_acabada_nao_aceita_jogada():
    p = nova_partida((COMUNS, COMUNS), vez=0).model_copy(update={"gols": (3, 0)})
    with pytest.raises(ValueError):
        jogar(p, Chute(botao=0, angulo=0, forca=1), Random(0))
    with pytest.raises(ValueError):
        passar_a_vez(p)
