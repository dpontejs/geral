"""Types of the Garrincha: the dribble duel and the possession. Sides as the attacker sees them."""

from typing import Literal

from pydantic import BaseModel

from geral.games.mano.tipos import Lance

Drible = Literal["esquerda", "direita", "caneta"]
Bote = Literal["esquerda", "direita", "de_pe"]  # a tackle on a side, or staying on his feet
Passagem = Literal["rouba", "apertado", "limpo", "estilo"]


class Duelo(BaseModel):
    drible: Drible
    bote: Bote
    passagem: Passagem


class Posse(BaseModel):
    atacante: int  # the room's player 0 or 1
    duelos: list[Duelo]
    chute: Lance | None = None  # the finish, when the attacker got past both


class Zagueiro(BaseModel):
    """A man in front of the finish: ``x`` of the goal his stretch is centred on, ``d`` metres
    off the goal line (the ball is 16 m out)."""

    x: int
    d: int
