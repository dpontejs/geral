"""A whole Futebol de Botão match between two bots, for the calibration tests."""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from random import Random
from statistics import median, quantiles
from typing import NamedTuple, get_args

from geral.games.botao.bot import escolher
from geral.games.botao.mesa import Trio, jogar, nova_partida, vencedor
from geral.games.estilos import Estilo
from geral.games.mano.tipos import Nivel


class Resultado(NamedTuple):
    vencedor: int
    jogadas: int
    segundos: float  # of play on screen, without the aiming


def disputar(
    estilos: tuple[Trio, Trio], semente: int, niveis: tuple[Nivel, Nivel] = ("dificil", "dificil")
) -> Resultado:
    rng = Random(semente)
    p, segundos = nova_partida(estilos, vez=semente % 2), 0.0
    while (quem := vencedor(p.gols, p.jogadas)) is None:
        p, lance = jogar(p, escolher(p.mesa, p.vez, niveis[p.vez], rng), rng)
        segundos += len(lance.quadros) / 30
    return Resultado(quem, p.jogadas, segundos)


def _par(args: tuple[str, str, int, Nivel]) -> tuple[str, str, Resultado]:
    a, b, semente, nivel = args
    # the seed's parity gives the kick-off, the next bit the side
    times = ((a,) * 3, (b,) * 3) if semente // 2 % 2 else ((b,) * 3, (a,) * 3)
    r = disputar(times, semente, (nivel, nivel))
    return times[r.vencedor][0], times[1 - r.vencedor][0], r


def torneio(por_par: int, nivel: Nivel, processos: int = 3, de: int = 0) -> None:
    """Every style against every other, three of the same a side: the most a style can weigh."""
    jogos = [
        (a, b, s, nivel)
        for a, b in combinations(get_args(Estilo), 2)
        for s in range(de, de + por_par)
    ]
    with ProcessPoolExecutor(processos) as pool:
        feitos = list(pool.map(_par, jogos, chunksize=4))
    venceu = Counter((v, p) for v, p, _ in feitos)
    print(f"{nivel}: {por_par} matches a pair, {len(feitos)} in all")
    for e in get_args(Estilo):
        n = por_par * 5
        taxa = sum(venceu[e, r] for r in get_args(Estilo)) / n
        margem = 1.96 * (taxa * (1 - taxa) / n) ** 0.5
        pares = " ".join(
            f"{r[:4]} {venceu[e, r] / por_par:.0%}" for r in get_args(Estilo) if r != e
        )
        print(f"{e:<11} n={n} {taxa:.1%} +-{margem:.1%} | {pares}")
    jogadas = [r.jogadas for *_, r in feitos]
    print("plays: median", median(jogadas), "quartiles", quantiles(jogadas), "max", max(jogadas))
    print("seconds of play: median", round(median(r.segundos for *_, r in feitos)))


if __name__ == "__main__":  # uv run python tests/botao_simulado.py 300 dificil
    torneio(int(sys.argv[1]), sys.argv[2])
