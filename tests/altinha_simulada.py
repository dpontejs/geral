"""A whole Altinha without waiting, of bots or with a person against them, for the calibration.

The person is a model (`Pessoa`), fixed before the engine was tuned: nobody measured real people.

The big measure, out of the suite: `uv run python tests/altinha_simulada.py 4000` (games a pair).
"""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from random import Random
from statistics import median
from typing import NamedTuple, get_args

from geral.games.altinha.bot import ENGANO, ESPERA_MS, dominar, errar, escolher, quer_especial
from geral.games.altinha.roda import (
    CARGA,
    CEDO_DEMAIS_MS,
    NIVEIS,
    QUEDA_MS,
    Dominio,
    Roda,
    comecar,
    limite,
    passar,
    retomar,
    tocar,
    usar,
    vivos,
)
from geral.games.estilos import Estilo

ESTILOS: tuple[Estilo, ...] = get_args(Estilo)


class Pessoa(NamedTuple):
    """Somebody at the screen: reacts to the green while it lasts long enough, else goes by the
    closing ring; a short ball, the wind and the specials that fool the eye spread her taps.

    With the chest or the trick she waits for that ring to light up, so what counts is its window.
    `estrategia`: always the same control, or "mistura": the boldest one whose margin is `certeza`
    deviations of her aim, else the simple one."""

    reage: bool  # to the green, when there is time
    desvio_ms: float  # going by the ring
    reacao_ms: tuple[float, float] = (250, 45)
    distrai: float = 0.02
    pressa: float = 0.7  # how much a ball shorter than 1250 ms spreads the taps
    vento: float = 1.15
    estrategia: str = "simples"
    certeza: tuple[float, float] = (3, 2.2)  # for the trick, for the chest

    def desvio(self, roda: Roda) -> float:
        bola = roda.bola
        desvio = self.desvio_ms * max(1, 1250 / bola.duracao_ms) ** self.pressa
        return desvio * ENGANO.get(bola.especial, 1) * (self.vento if bola.vento else 1)

    def dominar(self, roda: Roda) -> Dominio:
        if self.estrategia != "mistura":
            return self.estrategia
        for dominio, certeza in zip(("efeito", "peito"), self.certeza, strict=True):
            if limite(roda.bola, dominio) >= certeza * self.desvio(roda):
                return dominio
        return "simples"

    def errar(self, roda: Roda, dominio: Dominio, rng: Random) -> int | None:
        if rng.random() < self.distrai:
            return None
        media, espalha = self.reacao_ms
        margem = limite(roda.bola, dominio)
        # (the folclórico hides the ring, green and all)
        da_tempo = 2 * margem >= media + 2 * espalha
        if self.reage and da_tempo and roda.bola.especial != "folclorico":
            return round(rng.gauss(media, espalha)) - margem
        return max(-CEDO_DEMAIS_MS, round(rng.gauss(0, self.desvio(roda))))


CASUAL, BOA = Pessoa(True, 75), Pessoa(False, 40)


class Resultado(NamedTuple):
    vencedor: int
    ms: int
    toques: int
    sequencias: list[int]  # the touches before each fall
    primeira: int | None  # the person's touches before she first dropped it
    meus: int  # and in the whole game


def jogar(
    estilos: list[Estilo], nivel: str, semente: int, pessoa: Pessoa | None = None
) -> Resultado:
    """`pessoa` plays seat 0."""
    rng = Random(semente)
    roda = comecar(estilos, nivel, rng)
    ms = toques = meus = 0
    sequencias: list[int] = []
    primeira = None
    while True:
        minha = pessoa is not None and roda.bola.para == 0
        dominio = pessoa.dominar(roda) if minha else dominar(roda, rng)
        erro = pessoa.errar(roda, dominio, rng) if minha else errar(roda, rng)
        # one who misses is only out when the margin is over
        margem = roda.bola.folga_ms
        ms += roda.bola.duracao_ms + (margem if erro is None else min(max(erro, 0), margem))
        antes = roda.toques
        roda = tocar(roda, erro, dominio)
        if roda.queda:
            sequencias.append(antes)
            if minha and primeira is None:
                primeira = meus
        if roda.fase == "fim":
            return Resultado(vivos(roda)[0], ms + QUEDA_MS, toques, sequencias, primeira, meus)
        if roda.fase == "queda":
            ms += QUEDA_MS
            roda = retomar(roda, rng)
            continue
        toques += 1
        meus += minha
        ms += rng.randint(*ESPERA_MS)
        eu = roda.jogadores[roda.posse]
        # she arms it as soon as it is ready
        if (eu.carga == CARGA and not eu.armado) if minha else quer_especial(roda, rng):
            roda = usar(roda, roda.posse)
        gente = {0} if pessoa and not minha else set()
        roda = passar(roda, escolher(roda, gente, rng), rng)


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


class Placar(NamedTuple):
    vence: float
    primeira: float  # median
    sequencia_p95: int
    sequencia_max: int
    passam_de_25: float  # of the runs
    minutos: float  # median


def contra_robos(pessoa: Pessoa, nivel: str, n: int, robos: int = 3) -> Placar:
    jogos = [jogar(Random(s).choices(ESTILOS, k=robos + 1), nivel, s, pessoa) for s in range(n)]
    corridas = sorted(t for j in jogos for t in j.sequencias)
    return Placar(
        sum(j.vencedor == 0 for j in jogos) / n,
        median(j.meus if j.primeira is None else j.primeira for j in jogos),
        corridas[int(0.95 * len(corridas))],
        corridas[-1],
        sum(t > 25 for t in corridas) / len(corridas),
        median(j.ms for j in jogos) / 60_000,
    )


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
            for nome, pessoa in (("casual", CASUAL), ("boa", BOA)):
                print(nivel, nome, contra_robos(pessoa, nivel, n))
            tamanhos = range(2, 9)
            tempos = ex.map(minutos, tamanhos, [nivel] * 7, [max(n // 4, 200)] * 7)
            print(nivel, " ".join(f"{k}: {t:.2f}" for k, t in zip(tamanhos, tempos, strict=True)))
