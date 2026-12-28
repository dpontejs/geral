"""The Linha de Passe's bot: it knows football up to a point, and nothing the screen hides."""

import random

from geral.games.linha import dados
from geral.games.mano.tipos import Nivel

CONHECE: dict[Nivel, int] = {"facil": 700, "medio": 1800, "dificil": 4500}  # by fame, the first
TRAVA: dict[Nivel, float] = {"facil": 0.16, "medio": 0.11, "dificil": 0.07}  # nothing comes to mind
PENSA: dict[Nivel, tuple[float, float]] = {  # seconds
    "facil": (4, 13),
    "medio": (3, 11),
    "dificil": (2.5, 9),
}


def decidir(nivel: Nivel, servem: list[str], rng: random.Random) -> tuple[float, str | None]:
    """After how many seconds it answers, and with whom of those who serve now; None: it does
    not find anyone, and lets the clock run out."""
    segundos = rng.uniform(*PENSA[nivel])
    conhecidos = set(dados.carregar().ordem[: CONHECE[nivel]])
    sabe = [j for j in servem if j in conhecidos]
    if not sabe or rng.random() < TRAVA[nivel]:
        return segundos, None
    return segundos, rng.choice(sabe)
