"""A whole Altinha of bots without waiting, for the calibration tests.

The big measure, out of the suite: `uv run python tests/altinha_simulada.py 4000` (games a pair).
"""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from random import Random
from statistics import median
from typing import NamedTuple, get_args

from geral.games.altinha.bot import ESPERA_MS, errar, escolher, quer_especial
from geral.games.altinha.roda import NIVEIS, QUEDA_MS, comecar, passar, retomar, tocar, usar, vivos
from geral.games.estilos import Estilo

ESTILOS: tuple[Estilo, ...] = get_args(Estilo)


class Resultado(NamedTuple):
    vencedor: int
    ms: int
    toques: int


def jogar(estilos: list[Estilo], nivel: str, semente: int) -> Resultado:
    rng = Random(semente)
    roda = comecar(estilos, nivel, rng)
    ms = toques = 0
    while True:
        erro = errar(roda, rng)
        # one who misses is only out when the margin is over
        ms += roda.bola.duracao_ms + min(max(erro, 0), NIVEIS[nivel].folga_ms)
        roda = tocar(roda, erro)
        if roda.fase == "fim":
            return Resultado(vivos(roda)[0], ms + QUEDA_MS, toques)
        if roda.fase == "queda":
            ms += QUEDA_MS
            roda = retomar(roda, rng)
            continue
        toques += 1
        ms += rng.randint(*ESPERA_MS)
        if quer_especial(roda, rng):
            roda = usar(roda, roda.posse)
        roda = passar(roda, escolher(roda, set(), rng), rng)


def confronto(a: Estilo, b: Estilo, nivel: str, n: int) -> int:
    """The wins of `a` in `n` games against `b`, each one in each seat."""
    base = (ESTILOS.index(a) * 6 + ESTILOS.index(b)) * 1_000_000
    return sum(
        jogar([a, b], nivel, base + s).vencedor == 0
        if s % 2
        else jogar([b, a], nivel, base + s).vencedor == 1
        for s in range(n)
    )


def equilibrio(nivel: str, n: int, mapa=map) -> tuple[dict[Estilo, float], dict]:
    """The rate of each style against the other five, and of each pair."""
    pares = list(combinations(ESTILOS, 2))
    ganhas = list(mapa(confronto, *zip(*pares, strict=True), [nivel] * 15, [n] * 15))
    total: Counter[Estilo] = Counter()
    for (a, b), g in zip(pares, ganhas, strict=True):
        total[a] += g
        total[b] += n - g
    taxas = dict(zip(pares, (g / n for g in ganhas), strict=True))
    return {e: total[e] / (5 * n) for e in ESTILOS}, taxas


def minutos(jogadores: int, nivel: str, n: int) -> float:
    return (
        median(jogar(Random(s).choices(ESTILOS, k=jogadores), nivel, s).ms for s in range(n))
        / 60_000
    )


if __name__ == "__main__":
    n = int(sys.argv[1])
    with ProcessPoolExecutor(3) as ex:
        for nivel in NIVEIS:
            taxas, pares = equilibrio(nivel, n, ex.map)
            meia = 1.96 * (0.25 / (5 * n)) ** 0.5
            print(f"{nivel}: n={5 * n} por estilo, IC 95% ±{100 * meia:.2f}")
            print("  " + "  ".join(f"{e} {100 * t:.1f}" for e, t in taxas.items()))
            print("  " + "  ".join(f"{a[:4]}x{b[:4]} {100 * t:.1f}" for (a, b), t in pares.items()))
        for nivel in NIVEIS:
            tamanhos = range(2, 9)
            tempos = ex.map(minutos, tamanhos, [nivel] * 7, [max(n // 4, 200)] * 7)
            print(nivel, " ".join(f"{k}: {t:.2f}" for k, t in zip(tamanhos, tempos, strict=True)))
