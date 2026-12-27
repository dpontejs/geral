"""The bot of a solo match: it sees goals, each level aims better, and it answers fast."""

import math
from random import Random
from statistics import pstdev
from time import process_time

from geral.games.botao.bot import escolher
from geral.games.botao.mesa import Mesa, chutar, formar

COMUNS = ("zagueiro",) * 3


def na_cara(estilo="zagueiro") -> Mesa:
    """Side 1's first button behind the ball, with half of side 0's goal open."""
    m = formar((COMUNS, (estilo, *COMUNS[1:])))
    pos = list(m.posicoes)
    pos[0], pos[6], pos[4] = (400, 180), (490, 170), (140, 480)
    return m.model_copy(update={"posicoes": tuple(pos)})


def test_mesma_semente_mesma_escolha():
    m = formar((COMUNS, COMUNS))
    assert escolher(m, 1, "dificil", Random(3)) == escolher(m, 1, "dificil", Random(3))


def test_cada_nivel_acerta_mais_que_o_anterior():
    m = na_cara()

    def gols(nivel):
        rngs = map(Random, range(16))
        return sum(chutar(m, 1, escolher(m, 1, nivel, rng), rng).gol == 1 for rng in rngs)

    facil, medio, dificil = map(gols, ("facil", "medio", "dificil"))
    assert facil < medio < dificil
    assert dificil >= 14


def test_maestro_erra_menos_a_mira():
    # the page's screen shows him the ball's path; the bot gets the same gift in its hand
    def espalhou(estilo):
        angulos = [escolher(na_cara(estilo), 1, "facil", Random(s)).angulo for s in range(12)]
        return pstdev(a % math.tau for a in angulos)

    assert espalhou("maestro") < espalhou("zagueiro")


def test_nao_mexe_na_mesa_de_verdade():
    m = na_cara()
    antes = m.model_copy(deep=True)
    escolher(m, 1, "dificil", Random(0))
    assert m == antes


def test_robo_dificil_responde_logo():
    m = formar((("driblador", "matador", "cobrador"), ("driblador", "matador", "cobrador")))
    tempos = []
    for s in range(5):
        antes = process_time()  # this process's own time: the suite shares the machine
        escolher(m, s % 2, "dificil", Random(s))
        tempos.append(process_time() - antes)
    assert min(tempos) < 0.3


def test_angulo_sempre_valido():
    m = na_cara()
    for s in range(6):
        c = escolher(m, s % 2, "facil", Random(s))
        assert -math.pi <= c.angulo <= math.pi and 0 < c.forca <= 1
