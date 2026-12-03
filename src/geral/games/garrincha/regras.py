"""The Garrincha's rules: two dribble duels, then the Mano a Mano's penalty as the finish.

Both choose in secret. A tackle on the dribble's side wins the ball; on the other side the
attacker goes through clean; a defender on his feet squeezes a dribble to a side but wins the
nutmeg, and any tackle against the nutmeg is beaten in style. Arriving clean (no squeeze) widens
the finish's good band by FAIXA_LIMPO everywhere (dev, 2026-12-02: it must be felt).
At the finish defenders stand between the ball and the goal, at random: one after a clean run,
two after a squeezed one, 5 m off the line; a ball in the stretch one hides hits him unless it
goes up by the crossbar (dev, 2026-12-03).
"""

from collections.abc import Sequence
from random import Random
from typing import Literal

from geral.games.garrincha.tipos import Bote, Drible, Duelo, Passagem
from geral.games.mano.regras import resolver
from geral.games.mano.tipos import Chute, Defesa, Lado, Lance

DUELOS = 2
FAIXA_LIMPO = 60
ALTURA_BLOQUEIO = 850  # a man 5 m off the line hides the goal up to here, from the ball 16 m out
MEIA_COBERTURA = 70  # half the stretch of x each one hides (his shoulders, from the ball)


def duelar(drible: Drible, bote: Bote) -> Passagem:
    if drible == "caneta":
        return "rouba" if bote == "de_pe" else "estilo"
    if bote == "de_pe":
        return "apertado"
    return "rouba" if bote == drible else "limpo"


def fase_da_posse(duelos: list[Duelo]) -> Literal["duelo", "chute", "fim"]:
    """What comes next in a possession: another duel, the finish, or its end (ball lost)."""
    if len(duelos) > DUELOS:
        raise ValueError(f"a posse has at most {DUELOS} duels")
    if any(d.passagem == "rouba" for d in duelos):
        return "fim"
    return "duelo" if len(duelos) < DUELOS else "chute"


def chegou_limpo(duelos: list[Duelo]) -> bool:
    return all(d.passagem in ("limpo", "estilo") for d in duelos)


def zagueiros_no_chute(duelos: list[Duelo], rng: Random) -> list[int]:
    """Centres (x of the goal) of the defenders standing in front of the finish."""
    return [rng.randint(100, 900) for _ in range(1 if chegou_limpo(duelos) else 2)]


def finalizar(
    chute: Chute, lado: Lado, duelos: list[Duelo], rng: Random, bloqueio: Sequence[int] = ()
) -> Lance:
    """The finish: an aimed penalty against the keeper's side, no chip and no exit."""
    if chute.cavadinha:
        raise ValueError("no cavadinha in the Garrincha's finish")
    if len(duelos) > DUELOS or fase_da_posse(duelos) != "chute":
        raise ValueError("the posse has not reached the finish")
    extra = FAIXA_LIMPO if chegou_limpo(duelos) else 0
    lance = resolver(chute, Defesa(lado=lado), rng, faixa_extra=extra)
    x, y = lance.onde
    if y <= ALTURA_BLOQUEIO and any(abs(x - c) <= MEIA_COBERTURA for c in bloqueio):
        return lance.model_copy(update={"resultado": "barreira"})
    return lance
