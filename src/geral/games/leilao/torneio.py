"""Who plays whom: the Figurinha's draw, except that an odd one out rests instead of facing a
ghost, and never twice in a row. Lives and the champion are the Figurinha's (`torneio.py`)."""

from random import Random

from geral.games.figurinha.torneio import parear


def confrontos(
    vivos: list[int], anterior: dict[int, int], folgou: int | None, rng: Random
) -> tuple[list[tuple[int, int]], int | None]:
    folga = None
    if len(vivos) % 2:
        folga = rng.choice([j for j in vivos if j != folgou])
    jogos = parear([j for j in vivos if j != folga], anterior, rng)
    return [(a, b) for a, b in jogos if b is not None], folga
