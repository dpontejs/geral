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
    "RAIO_GOLEIRO": 31,
    "FORMACAO": ((330, 280), (250, 125), (250, 435), (140, 280), (28, 280)),
    "FORCA": 1120,
    "FORCA_MATADOR": 1800,
    "EMPURRAO": 1.6,
    "ERRO_MATADOR": 0.06,
    "MASSA_PAREDAO": 3,
    "CURVA_TEMPO": 0.28,
    "CURVA_GIRO": 1.1,
    "CURVA_CANTO": 52,
    "CHANCE_FOLCLORICO": 1 / 4,
    "FURA_ATE": 60,
    "ATRITO_BOLA": 1.05,
    "ATRITO_BOTAO": 1.8,
}
# % of wins of the trios with the style against those without it: 200 matches a pair of trios,
# 20000 a style (+-0.7); 2026-12-28
MEDIDO = {
    "dificil": {
        "maestro": 49.3,
        "cobrador": 49.2,
        "matador": 45.9,
        "driblador": 49.7,
        "paredao": 53.5,
        "folclorico": 52.3,
    },
    "medio": {
        "maestro": 49.5,
        "cobrador": 50.8,
        "matador": 48.2,
        "driblador": 49.3,
        "paredao": 51.4,
        "folclorico": 50.7,
    },
    "facil": {
        "maestro": 49.6,
        "cobrador": 49.8,
        "matador": 52.7,
        "driblador": 48.0,
        "paredao": 50.3,
        "folclorico": 49.6,
    },
}
# (winner, plays) of the matches in test_duracao
PARTIDAS = [(0, 15), (0, 24), (0, 13), (0, 16), (1, 22), (1, 21), (1, 24), (1, 25)]


def test_estilos_equilibrados():
    assert {k: getattr(mesa, k) for k in CALIBRADO} == CALIBRADO, "measure the balance again"
    assert bot.ERRO == {"facil": 0.12, "medio": 0.05, "dificil": 0.025}
    assert (bot.ERRO_MAESTRO, bot.TREMOR) == (0.75, 0.6)
    assert set(MEDIDO) == set(bot.ERRO)
    for nivel, taxas in MEDIDO.items():
        assert set(taxas) == set(get_args(Estilo))
        assert all(45 <= t <= 55 for t in taxas.values()), nivel


def test_duracao():
    # a few whole matches with drawn styles; the big run gives the real median
    feitas = []
    for s in range(8):
        rng = Random(s)
        times = tuple(tuple(rng.sample(get_args(Estilo), 3)) for _ in range(2))
        feitas.append(disputar(times, s)[:2])
    assert feitas == PARTIDAS, "the table or the bot changed: measure the balance again"
    assert 15 <= median(jogadas for _, jogadas in feitas) <= 35
