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
    "FORCA": 1120,
    "FORCA_MATADOR": 1500,
    "ERRO_MATADOR": 0.028,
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
        "maestro": 50.6,
        "cobrador": 50.5,
        "matador": 46.4,
        "driblador": 49.9,
        "paredao": 48.2,
        "folclorico": 54.3,
    },
    "medio": {
        "maestro": 50.3,
        "cobrador": 52.7,
        "matador": 47.7,
        "driblador": 48.2,
        "paredao": 48.8,
        "folclorico": 52.3,
    },
    "facil": {
        "maestro": 52.5,
        "cobrador": 51.7,
        "matador": 47.0,
        "driblador": 49.4,
        "paredao": 47.7,
        "folclorico": 51.8,
    },
}
# (winner, plays) of the matches in test_duracao
PARTIDAS = [(0, 12), (0, 29), (0, 16), (0, 17), (0, 11), (0, 40), (0, 26), (1, 23)]


def test_estilos_equilibrados():
    assert {k: getattr(mesa, k) for k in CALIBRADO} == CALIBRADO, "measure the balance again"
    assert bot.ERRO == {"facil": 0.12, "medio": 0.05, "dificil": 0.025}
    assert bot.ERRO_MAESTRO == 0.75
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
