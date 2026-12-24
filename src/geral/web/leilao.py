"""The Leilão server: its request bodies and its rooms on the shared hub.

The rules are the `Sala` (`geral.games.leilao.sala`); the hub holds the rooms in memory, runs the
loop, the API routes and the live events (SSE). Wired in the app only with `LEILAO`.
"""

import asyncio
import random
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field, StrictBool, StrictInt

from geral.games.figurinha import dados
from geral.games.leilao.sala import Sala
from geral.web.figurinha import titulos_da_sala
from geral.web.salas import AcaoChat, AcaoUniforme, Entrada, Hub

if TYPE_CHECKING:
    from geral.web.app import RateLimiter


class NovaSala(Entrada):
    bot: StrictBool = False  # alone against three bots
    publica: StrictBool = False  # listed among the open rooms; private: whoever has the link


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class AcaoLance(_ComToken):
    tipo: Literal["lance"]
    lote: StrictInt  # the sale on the screen: a late bid never falls on the next one
    valor: StrictInt  # what the button said


class AcaoFora(_ComToken):
    tipo: Literal["fora"]
    lote: StrictInt


class AcaoVisto(_ComToken):
    tipo: Literal["visto"]
    rodada: StrictInt  # the page saw this round's match to the end


class AcaoSimples(_ComToken):
    tipo: Literal["comecar", "revanche", "sair"]


Acao = Annotated[
    AcaoLance | AcaoFora | AcaoVisto | AcaoSimples | AcaoUniforme | AcaoChat,
    Field(discriminator="tipo"),
]


class Leilao(Hub):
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
            nome="Leilão",
            prefixo="/api/jogos/leilao",
            tabela="leilao_sumulas",
            nova=NovaSala,
            acao=Acao,
        )

    def _titulos(self, db: sqlite3.Connection) -> list[tuple]:
        return titulos_da_sala(db, "leilao_sumulas")

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Sala:
        assert isinstance(corpo, NovaSala)
        rng = random.Random(self._rng.getrandbits(64))
        sala = Sala(sala_id, corpo.bot, agora, rng, dados.carregar())
        sala.publica = corpo.publica
        return sala


def criar_leilao(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> Leilao:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return Leilao(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
