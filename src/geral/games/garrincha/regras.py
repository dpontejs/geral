"""The Garrincha's rules: two dribble duels, then the Mano a Mano's penalty as the finish.

Both choose in secret. A tackle on the dribble's side wins the ball; on the other side the
attacker goes through clean; a defender on his feet squeezes a dribble to a side but wins the
nutmeg, and any tackle against the nutmeg is beaten in style. Arriving clean (no squeeze) widens
the finish's good band by FAIXA_LIMPO everywhere (dev, 2026-12-02: it must be felt).
"""

from random import Random
from typing import Literal

from geral.games.garrincha.tipos import Bote, Drible, Duelo, Passagem
from geral.games.mano.regras import resolver
from geral.games.mano.tipos import Chute, Defesa, Lado, Lance

DUELOS = 2
FAIXA_LIMPO = 60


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


def finalizar(chute: Chute, lado: Lado, duelos: list[Duelo], rng: Random) -> Lance:
    """The finish: an aimed penalty against the keeper's side, no chip and no exit."""
    if chute.cavadinha:
        raise ValueError("no cavadinha in the Garrincha's finish")
    if len(duelos) > DUELOS or fase_da_posse(duelos) != "chute":
        raise ValueError("the posse has not reached the finish")
    extra = FAIXA_LIMPO if chegou_limpo(duelos) else 0
    return resolver(chute, Defesa(lado=lado, saida=False), rng, faixa_extra=extra)
