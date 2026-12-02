"""The Mano a Mano server: its request bodies and its rooms on the shared hub (`geral.web.salas`).

The hub holds the rooms in memory, runs the loop, the API routes and the live events (SSE); the
rules are the `Sala` (`geral.games.mano.sala`). The keeper's exit (`saida`) is stamped with the
hub's clock when it arrives.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field, StrictBool

from geral.games.mano.sala import ErroSala, Sala
from geral.games.mano.tipos import Modo, Nivel
from geral.web.salas import (
    AcaoAceitar,
    AcaoCursor,
    AcaoPronto,
    AcaoRecusar,
    AcaoTime,
    AcaoUniforme,
    Hub,
)

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

# --- corpos ---


class NovaSala(BaseModel):
    apelido: str = Field(max_length=64)
    time: str | None = Field(default=None, max_length=16)  # where the selection's cursor starts
    modo: Modo
    bot: Nivel | None = None
    publica: StrictBool = False  # listed among the open rooms; private: the host approves


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class AcaoBarreira(_ComToken):
    tipo: Literal["barreira"]
    n: int
    x: int


class AcaoChute(_ComToken):
    tipo: Literal["chute"]
    alvo: list[int] = Field(min_length=2, max_length=2)
    barra: int
    trajetoria: str | None = Field(default=None, max_length=16)
    curva: float = 0
    cavadinha: StrictBool = False


class AcaoDefesa(_ComToken):
    tipo: Literal["defesa"]
    lado: str = Field(max_length=16)


class AcaoSaida(_ComToken):
    tipo: Literal["saida"]  # anything else the client sends (its own clock) is ignored


class AcaoRevanche(_ComToken):
    tipo: Literal["revanche"]


class AcaoSair(_ComToken):
    tipo: Literal["sair"]


Acao = Annotated[
    AcaoBarreira
    | AcaoChute
    | AcaoDefesa
    | AcaoSaida
    | AcaoRevanche
    | AcaoSair
    | AcaoAceitar
    | AcaoRecusar
    | AcaoCursor
    | AcaoTime
    | AcaoUniforme
    | AcaoPronto,
    Field(discriminator="tipo"),
]


# --- hub ---


class Mano(Hub):
    """The Mano a Mano's rooms on the shared hub (`geral.web.salas`)."""

    def __init__(
        self,
        db_path: str | Path,
        now: Callable[[], datetime],
        limite_salas: "RateLimiter",
        sleep: Callable[[float], Awaitable[None]],
        rng: random.Random,
        faltas: bool = True,
        selecao: bool = True,
    ) -> None:
        self.faltas = faltas  # the free-kick mode is offered (MANO_FALTAS)
        self.selecao = selecao  # each match starts with the team selection (off: tests of the turn)
        super().__init__(
            db_path,
            now,
            limite_salas,
            sleep,
            rng,
            nome="Mano",
            titulo="Mano a Mano",
            prefixo="/api/jogos/mano",
            tabela="mano_sumulas",
            nova=NovaSala,
            acao=Acao,
        )

    def _nova_sala(self, sala_id: str, corpo: NovaSala, agora: datetime) -> Sala:
        if corpo.modo == "faltas" and not self.faltas:
            raise ErroSala(422, "free kicks are off")
        sala = Sala(sala_id, corpo.modo, corpo.bot, agora, self._rng, selecao=self.selecao)
        sala.publica = corpo.publica
        return sala


def criar_mano(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
    faltas: bool = True,
    selecao: bool = True,
) -> Mano:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return Mano(db_path, now, limite_salas, sleep, rng or random.SystemRandom(), faltas, selecao)
