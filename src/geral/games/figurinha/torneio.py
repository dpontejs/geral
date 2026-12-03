"""The room's championship: lives, who plays whom each round and the champion."""

from random import Random

from geral.games.figurinha.partida import Partida

VIDAS = 5
RODADAS = 8
TENTATIVAS = 50  # shuffles looking for a draw without last round's rematches

type Jogo = tuple[int, int | None]  # None: a ghost (a stored team) or a bot plays the odd one


def parear(vivos: list[int], anterior: dict[int, int], rng: Random) -> list[Jogo]:
    """Random pairs, avoiding last round's opponent when the draw allows; an odd one out
    faces None. Nobody plays twice."""
    melhor: list[Jogo] = []
    for _ in range(TENTATIVAS):
        ordem = list(vivos)
        rng.shuffle(ordem)
        jogos: list[Jogo] = [(ordem[i], ordem[i + 1]) for i in range(0, len(ordem) - 1, 2)]
        if len(ordem) % 2:
            jogos.append((ordem[-1], None))
        melhor = jogos
        if all(b is None or (anterior.get(a) != b and anterior.get(b) != a) for a, b in jogos):
            break
    return melhor


def aplicar(vidas: list[int], jogos: list[Jogo], partidas: list[Partida]) -> list[int]:
    """The loser of each match loses a life (also against a ghost); never below zero."""
    novas = list(vidas)
    for (a, b), partida in zip(jogos, partidas, strict=True):
        perdedor = b if partida.vencedor == 0 else a
        if perdedor is not None:
            novas[perdedor] = max(0, novas[perdedor] - 1)
    return novas


def campeao(vidas: list[int], rodada: int, saldos: list[int]) -> int | None:
    """The last one standing; after RODADAS (or if everyone fell together) the most lives,
    then goal difference, then the first to join."""
    vivos = [i for i, v in enumerate(vidas) if v > 0]
    if len(vivos) == 1:
        return vivos[0]
    if rodada < RODADAS and vivos:
        return None
    candidatos = vivos or list(range(len(vidas)))
    return max(candidatos, key=lambda i: (vidas[i], saldos[i], -i))
