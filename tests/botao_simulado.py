"""A whole Futebol de Botão match between two bots, for the calibration tests."""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from random import Random
from statistics import mean, median, quantiles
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


def _par(args: tuple[Trio, Trio, int, Nivel]) -> tuple[Trio, Trio, Resultado]:
    a, b, semente, nivel = args
    rng = Random(semente)  # who starts in the middle and who on the wings is drawn
    ordem = tuple(rng.sample(a, 3)), tuple(rng.sample(b, 3))
    lado = semente // 2 % 2  # the seed's parity gives the kick-off, the next bit the side
    r = disputar(ordem[::-1] if lado else ordem, semente, (nivel, nivel))
    return (a, b, r) if r.vencedor == lado else (b, a, r)


def torneio(por_par: int, nivel: Nivel, processos: int = 3) -> None:
    """The 20 trios of three different styles, each against every other.

    A style's number: how often the trios with it beat the trios without it.
    """
    pares = combinations(combinations(get_args(Estilo), 3), 2)
    jogos = [
        (a, b, i * por_par + s, nivel) for i, (a, b) in enumerate(pares) for s in range(por_par)
    ]
    with ProcessPoolExecutor(processos) as pool:
        feitos = list(pool.map(_par, jogos, chunksize=4))
    print(f"{nivel}: {por_par} matches a pair, {len(feitos)} in all")
    for e in get_args(Estilo):
        venceu = [e in v for v, p, _ in feitos if (e in v) != (e in p)]
        n, taxa = len(venceu), mean(venceu)
        margem = 1.96 * (taxa * (1 - taxa) / n) ** 0.5
        print(f"{e:<11} n={n} {taxa:.1%} +-{margem:.1%}")
    for (v, p), vezes in Counter((v, p) for v, p, _ in feitos).most_common(5):
        print(f"{vezes / por_par:.0%} {'+'.join(v)} x {'+'.join(p)}")
    jogadas = [r.jogadas for *_, r in feitos]
    print("plays: median", median(jogadas), "quartiles", quantiles(jogadas), "max", max(jogadas))
    print("seconds of play: median", round(median(r.segundos for *_, r in feitos)))


if __name__ == "__main__":  # uv run python tests/botao_simulado.py 40 dificil
    torneio(int(sys.argv[1]), sys.argv[2])
