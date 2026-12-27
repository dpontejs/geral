"""The Altinha's bot: how far from the ball it taps, whom it sends it to and when it uses the
special. It knows no more than a person's screen shows."""

from collections.abc import Collection
from random import Random

from geral.games.altinha.roda import CARGA, CEDO_DEMAIS_MS, Nivel, Roda, vivos
from geral.games.estilos import Estilo

ESPERA_MS = (350, 700)  # before its pass
PONTARIA_MS: dict[Nivel, int] = {"facil": 136, "normal": 108, "dificil": 55}
MIRA: dict[Nivel, float] = {"facil": 0.3, "normal": 0.36, "dificil": 0.5}  # sends it to a person
P_ESPECIAL = 0.45  # at each control with the charge full
VOO_COMUM_MS, PRESSA = 1250, 1.6  # a shorter flight than this is harder to time
# The specials that fool the eye do nothing to the ball's numbers: this is how much they fool it.
ENGANO: dict[Estilo, float] = {"cobrador": 1.35, "folclorico": 1.35, "driblador": 1.35}


def errar(roda: Roda, rng: Random) -> int:
    """The `erro_ms` of its tap on the ball in the air; beyond the margin, it drops it."""
    bola = roda.bola
    desvio = PONTARIA_MS[roda.nivel] * (VOO_COMUM_MS / bola.duracao_ms) ** PRESSA
    return max(-CEDO_DEMAIS_MS, round(rng.gauss(0, desvio * ENGANO.get(bola.especial, 1))))


def escolher(roda: Roda, pessoas: Collection[int], rng: Random) -> int:
    """Who gets its pass; `pessoas` are the seats that are not bots."""
    outros = [j for j in vivos(roda) if j != roda.posse]
    gente = [j for j in outros if j in pessoas]
    return rng.choice(gente if gente and rng.random() < MIRA[roda.nivel] else outros)


def quer_especial(roda: Roda, rng: Random) -> bool:
    eu = roda.jogadores[roda.posse]
    pronto = eu.carga == CARGA and not (eu.manso or eu.escudo)
    return roda.fase == "passe" and pronto and rng.random() < P_ESPECIAL
