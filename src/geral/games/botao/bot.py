"""The bot: tries a few kicks with each button on a copy of the table and keeps the best one.

The levels think alike and differ in the hand: how far the kick leaves from what was planned.
"""

import math
from random import Random

from geral.games.botao.mesa import (
    BOLA,
    ERRO_MATADOR,
    GOLEIRO,
    HZ,
    LARGURA,
    MEIO,
    RAIO_BOLA,
    RAIO_BOTAO,
    Chute,
    Mesa,
    corpos,
    impulsionar,
    indice,
    passo,
)
from geral.games.mano.tipos import Nivel

PASSOS = 240  # a shorter play than the real one, and coarser once its fast start is over:
FINOS = 60  # a coarse step from the start puts the kick on another side of the ball
FORCAS = (0.55, 0.8, 1.0)
ERRO: dict[Nivel, float] = {"facil": 0.12, "medio": 0.05, "dificil": 0.025}
TREMOR = 0.6  # where in a style's own aiming error a kick is tried, to each side
GOL_ABERTO = 150  # what a kick with the keeper loses for leaving the goal open
ERRO_MAESTRO = 0.75  # he sees the ball's path, so his hand misses less


def _mirar(mesa: Mesa, lado: int, botao: int) -> list[tuple[float, float]]:
    """Kicks worth trying: the ball towards six points of the goal, then straight at the ball."""
    (bx, by), (x, y) = mesa.posicoes[BOLA], mesa.posicoes[indice(lado, botao)]
    miras = []
    for k in range(18):
        if k < 12:
            a = math.atan2(MEIO + (k % 6 - 2.5) * 30 - by, (0 if lado else LARGURA) - bx)
            atras = RAIO_BOLA + RAIO_BOTAO - 2
            angulo = math.atan2(by - math.sin(a) * atras - y, bx - math.cos(a) * atras - x)
        else:
            angulo = math.atan2(by - y, bx - x) + (k - 14.5) * 0.05
        miras.append((angulo, FORCAS[(k + k // 6) % 3]))  # each point with two strengths
    return miras


def _nota(mesa: Mesa, lado: int, botao: int, angulo: float, forca: float) -> float:
    todos = corpos(mesa)
    bola, meu = todos[BOLA], todos[indice(lado, botao)]
    impulsionar(meu, angulo, forca)
    gol = None
    for n in range(PASSOS):
        gol = passo(todos, 1 / HZ if n < FINOS else 2 / HZ)
        # a ball at rest with the button at rest too: what the others still do hardly matters
        if gol is not None or not (bola.ativo or meu.ativo):
            break
    avanco = LARGURA - bola.x if lado else bola.x
    nota = avanco - abs(bola.y - MEIO) * 0.2 + 250 * bola.tocou
    return nota if gol is None else nota + (2000 if gol == lado else -2000)


def _nota_com_tremor(mesa: Mesa, lado: int, botao: int, angulo: float, forca: float) -> float:
    """The matador is judged by both sides of his shake: a kick only good dead on is bad."""
    if botao >= 3 or mesa.estilos[lado][botao] != "matador":
        return _nota(mesa, lado, botao, angulo, forca)
    z = TREMOR * ERRO_MATADOR
    return sum(_nota(mesa, lado, botao, angulo + d, forca) for d in (-z, z)) / 2


def escolher(mesa: Mesa, lado: int, nivel: Nivel, rng: Random) -> Chute:
    _, botao, angulo, forca = max(
        (
            _nota_com_tremor(mesa, lado, b, angulo, forca)
            + rng.uniform(0, 30)
            - GOL_ABERTO * (b == GOLEIRO),
            b,
            angulo,
            forca,
        )
        for b in range(GOLEIRO + 1)
        for angulo, forca in _mirar(mesa, lado, b)
    )
    erro = ERRO[nivel]
    if botao < 3 and mesa.estilos[lado][botao] == "maestro":
        erro *= ERRO_MAESTRO
    angulo = math.remainder(angulo + rng.uniform(-erro, erro), 2 * math.pi)
    return Chute(botao=botao, angulo=angulo, forca=min(1, forca * (1 + rng.uniform(-erro, erro))))
