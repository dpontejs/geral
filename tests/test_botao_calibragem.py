"""The goals of docs/features/futebol-de-botao.md. Tune our constants, never these goals.

A share of 45% to 55% takes thousands of matches to tell from chance, which is minutes, not a
test. So the big run is `uv run python tests/botao_simulado.py 40 dificil` (then `medio` and
`facil`), and here the numbers it measured are pinned: whoever changes one runs it again and
updates MEDIDO. The same goes for PARTIDAS, which change with any rule of the table or the bot.
"""

from random import Random
from statistics import median
from typing import get_args

from botao_simulado import disputar

from geral.games.botao import bot, mesa
from geral.games.estilos import Estilo

CALIBRADO = {
    "BOCA": 118,
    "RAIO_BOTAO": 34,
    "FORMACAO": ((330, 280), (250, 125), (250, 435), (140, 280), (34, 280)),
    "FORCA": 1120,
    "FORCA_MATADOR": 1800,
    "EMPURRAO": 1.6,
    "ERRO_MATADOR": 0.06,
    "MASSA_PAREDAO": 2.5,
    "MASSA_GOLEIRO": 1.5,
    "CURVA_TEMPO": 0.28,
    "CURVA_GIRO": 1.1,
    "CURVA_CANTO": 52,
    "CHANCE_FOLCLORICO": 1 / 4,
    "FURA_ATE": 60,
    "ATRITO_BOLA": 1.05,
    "ATRITO_BOTAO": 1.8,
}
# % of wins of the trios with the style against those without it: 200 matches a pair of trios,
# 20000 a style (+-0.7); 2026-12-29
MEDIDO = {
    "dificil": {
        "maestro": 50.0,
        "cobrador": 51.1,
        "matador": 45.1,
        "driblador": 49.8,
        "paredao": 52.2,
        "folclorico": 51.7,
    },
    "medio": {
        "maestro": 49.2,
        "cobrador": 53.8,
        "matador": 46.8,
        "driblador": 48.6,
        "paredao": 51.2,
        "folclorico": 50.3,
    },
    "facil": {
        "maestro": 49.2,
        "cobrador": 52.4,
        "matador": 50.7,
        "driblador": 48.2,
        "paredao": 50.4,
        "folclorico": 49.1,
    },
}
JOGADAS = {"dificil": 16, "medio": 20, "facil": 25}  # the median match of the same run
# (winner, plays) of the matches in test_duracao
PARTIDAS = [
    (1, 26),
    (0, 20),
    (1, 14),
    (0, 40),
    (0, 15),
    (1, 16),
    (0, 35),
    (0, 16),
    (1, 16),
    (1, 20),
    (0, 20),
    (1, 11),
    (1, 10),
    (1, 32),
    (0, 7),
    (1, 28),
    (0, 31),
    (1, 14),
    (0, 25),
    (1, 36),
    (1, 6),
    (0, 34),
    (0, 26),
    (1, 17),
]


def test_estilos_equilibrados():
    assert {k: getattr(mesa, k) for k in CALIBRADO} == CALIBRADO, "measure the balance again"
    assert bot.ERRO == {"facil": 0.12, "medio": 0.05, "dificil": 0.025}
    assert (bot.ERRO_MAESTRO, bot.TREMOR, bot.GOL_ABERTO) == (0.75, 0.6, 150)
    assert set(MEDIDO) == set(bot.ERRO)
    for nivel, taxas in MEDIDO.items():
        assert set(taxas) == set(get_args(Estilo))
        assert all(45 <= t <= 55 for t in taxas.values()), nivel


def test_duracao():
    # whole matches with drawn styles, in the three levels
    feitas = []
    for s in range(24):
        rng = Random(s)
        times = tuple(tuple(rng.sample(get_args(Estilo), 3)) for _ in range(2))
        nivel = ("facil", "medio", "dificil")[s % 3]
        feitas.append(disputar(times, s, (nivel, nivel))[:2])
    assert feitas == PARTIDAS, "the table or the bot changed: measure the balance again"
    assert 15 <= median(jogadas for _, jogadas in feitas) <= 35
    assert all(15 <= jogadas <= 35 for jogadas in JOGADAS.values())
