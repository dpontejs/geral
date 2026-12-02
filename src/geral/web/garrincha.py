"""The Garrincha server: its request bodies and its rooms on the shared hub (`geral.web.salas`).

The rules are the `Sala` (`geral.games.garrincha.sala`); the hub holds the rooms in memory, runs
the loop, the API routes and the live events (SSE). Wired in the app only with `GARRINCHA`.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field

from geral.games.garrincha.sala import Sala
from geral.games.mano.tipos import Nivel
from geral.web.salas import Entrada, Hub

if TYPE_CHECKING:
    from geral.web.app import RateLimiter


class NovaSala(Entrada):
    bot: Nivel | None = None


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class AcaoDrible(_ComToken):
    tipo: Literal["drible"]
    drible: str = Field(max_length=16)


class AcaoBote(_ComToken):
    tipo: Literal["bote"]
    bote: str = Field(max_length=16)


class AcaoChute(_ComToken):
    tipo: Literal["chute"]
    alvo: list[int] = Field(min_length=2, max_length=2)
    barra: int


class AcaoDefesa(_ComToken):
    tipo: Literal["defesa"]
    lado: str = Field(max_length=16)


class AcaoRevanche(_ComToken):
    tipo: Literal["revanche"]


class AcaoSair(_ComToken):
    tipo: Literal["sair"]


Acao = Annotated[
    AcaoDrible | AcaoBote | AcaoChute | AcaoDefesa | AcaoRevanche | AcaoSair,
    Field(discriminator="tipo"),
]


class Garrincha(Hub):
    def __init__(
        self,
        db_path: str | Path,
        now: Callable[[], datetime],
        limite_salas: "RateLimiter",
        sleep: Callable[[float], Awaitable[None]],
        rng: random.Random,
    ) -> None:
        super().__init__(
            db_path,
            now,
            limite_salas,
            sleep,
            rng,
            nome="Garrincha",
            prefixo="/api/jogos/garrincha",
            tabela="garrincha_sumulas",
            nova=NovaSala,
            acao=Acao,
        )

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Sala:
        assert isinstance(corpo, NovaSala)
        return Sala(sala_id, corpo.bot, agora, self._rng)


def criar_garrincha(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> Garrincha:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return Garrincha(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
