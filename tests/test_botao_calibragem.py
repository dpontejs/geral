"""The goals of docs/features/futebol-de-botao.md. Tune our constants, never these goals.

A share of 45% to 55% takes thousands of matches to tell from chance, which is minutes, not a
test. So the big run is `uv run python tests/botao_simulado.py 600 dificil` (then `medio`), and
here the numbers it measured are pinned: whoever changes one runs it again and updates MEDIDO.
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
    "ERRO_MATADOR": 0.036,
    "MASSA_PAREDAO": 3,
    "CURVA_TEMPO": 1.4,
    "CURVA_GIRO": 0.17,
    "CURVA_CANTO": 52,
    "CHANCE_FOLCLORICO": 1 / 7,
    "ATRITO_DRIBLADOR": 1.475,
    "FURA_ATE": 60,
    "ATRITO_BOLA": 1.05,
    "ATRITO_BOTAO": 1.8,
}
# % of wins, 3000 matches a style (+-1.8), three of a style a side; 2026-12-27
MEDIDO = {
    "dificil": {
        "maestro": 48.4,
        "cobrador": 51.5,
        "matador": 46.9,
        "driblador": 54.1,
        "paredao": 47.2,
        "folclorico": 52.0,
    },
    "medio": {
        "maestro": 50.3,
        "cobrador": 52.5,
        "matador": 53.2,
        "driblador": 49.3,
        "paredao": 46.0,
        "folclorico": 48.7,
    },
}


def test_estilos_equilibrados():
    assert {k: getattr(mesa, k) for k in CALIBRADO} == CALIBRADO, "measure the balance again"
    assert (bot.ERRO["medio"], bot.ERRO["dificil"], bot.ERRO_MAESTRO) == (0.05, 0.025, 0.75)
    for nivel, taxas in MEDIDO.items():
        assert set(taxas) == set(get_args(Estilo))
        assert all(45 <= t <= 55 for t in taxas.values()), nivel


def test_duracao():
    # a few whole matches with drawn styles; the big run gives the real median
    jogadas = []
    for s in range(8):
        rng = Random(s)
        times = tuple(tuple(rng.sample(get_args(Estilo), 3)) for _ in range(2))
        jogadas.append(disputar(times, s).jogadas)
    assert 15 <= median(jogadas) <= 35
