"""The idols' styles, one rule for every game they change (docs/features/estilos-dos-idolos.md).

Each game says what a style does in it. An idol's styles are in idolos.json: one, or two for a
legendary, who plays each match with one of them. The week's idols, one of each style, are
everybody's, with or without an account.
"""

from datetime import datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field

from geral.games.idolos import CATALOGO
from geral.schedule import TZ

Estilo = Literal["maestro", "cobrador", "matador", "driblador", "paredao", "folclorico"]
POR_ID: dict[str, dict] = {p["id"]: p for p in CATALOGO}


class Escolha(BaseModel):
    """An idol and the style he plays this match with."""

    id: str = Field(max_length=40)
    estilo: Estilo


def da_semana(agora: datetime) -> list[str]:
    """The week's six idols, in the order of `Estilo`; they change on Monday, 0h in Brasília."""
    semana = (agora.astimezone(TZ).toordinal() - 1) // 7
    no_ar = [p for p in CATALOGO if not p.get("fora")]
    por_estilo = ([p["id"] for p in no_ar if p["estilos"][0] == e] for e in get_args(Estilo))
    return [ids[semana % len(ids)] for ids in por_estilo]


def pode_usar(idolo: str, estilo: str, colecao: set[str], agora: datetime) -> bool:
    """Whether who has `colecao` may play him in that style; borrowed, only in his first."""
    p = POR_ID.get(idolo)
    if p is None or p.get("fora"):
        return False
    if idolo in colecao:
        return estilo in p["estilos"]
    return idolo in da_semana(agora) and estilo == p["estilos"][0]
