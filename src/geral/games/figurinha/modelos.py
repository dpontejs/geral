"""The Figurinha deck: the stickers (cards), their abilities and the whole deck.

An ability is data, not code: a trigger and an effect from a closed vocabulary; what each one
does in a match is the engine's (`motor.py`).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from geral.games.setea0.modelos import Posicao

type Epoca = Literal["lenda", "atual"]
# entrosado: 3+ cards of the same club on the pitch.
type Gatilho = Literal["sempre", "perdendo", "segundo_tempo", "penalti", "falta", "entrosado"]
# valor: strength points, except lance_extra/defende_penalti (how many) and contagia (+valor to
# the cards of the same club).
type Efeito = Literal[
    "ataque", "meio", "defesa", "lance_extra", "defende_penalti", "anula_atacante", "contagia"
]


class Habilidade(BaseModel):
    model_config = ConfigDict(frozen=True)

    gatilho: Gatilho
    efeito: Efeito
    valor: int = Field(1, ge=1, le=20)
    texto: str = Field(min_length=1, max_length=60)


class Carta(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    nome: str
    clube: str
    posicao: Posicao
    epoca: Epoca
    forca: int = Field(ge=1, le=99)
    peso: int = Field(1, ge=1, le=3)  # how often the shop offers it
    habilidade: Habilidade | None = None


class Baralho(BaseModel):
    versao: str
    cartas: list[Carta]

    @model_validator(mode="after")
    def _coerente(self) -> "Baralho":
        vistos: set[str] = set()
        for carta in self.cartas:
            if carta.id in vistos:
                raise ValueError(f"carta repetida: {carta.id}")
            vistos.add(carta.id)
            if carta.epoca == "lenda" and carta.habilidade is None:
                raise ValueError(f"lenda sem habilidade: {carta.id}")
        return self
