"""The Futebol de Botão server: its request bodies and its rooms on the shared hub.

The rules are the `SalaBotao` (`geral.games.botao.sala`); the hub holds the rooms in memory, runs
the loop, the API routes and the live events (SSE). Here too: the bot's thinking, in a thread.
Wired in the app only with `BOTAO`.
"""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field, StrictBool, StrictInt

from geral.games.botao.bot import escolher
from geral.games.botao.mesa import Mesa
from geral.games.botao.sala import SalaBotao
from geral.games.mano.tipos import Nivel
from geral.web.salas import (
    AcaoAceitar,
    AcaoAceitarEspectador,
    AcaoChat,
    AcaoCursor,
    AcaoEstilos,
    AcaoRecusar,
    AcaoRecusarEspectador,
    AcaoTime,
    Entrada,
    Hub,
)

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

logger = logging.getLogger(__name__)


class NovaSala(Entrada):
    bot: Nivel | None = None
    publica: StrictBool = False  # listed among the open rooms; private: the host approves


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class AcaoChute(_ComToken):
    """The room checks the bounds (`Chute`): refused here, a NaN would break the 422's own JSON."""

    tipo: Literal["chute"]
    vez: StrictInt  # the turn on the screen: a late kick never falls on the next one
    botao: float
    angulo: float
    forca: float


class AcaoSimples(_ComToken):
    tipo: Literal["revanche", "sair"]


Acao = Annotated[
    AcaoChute
    | AcaoSimples
    | AcaoCursor
    | AcaoTime
    | AcaoEstilos
    | AcaoAceitar
    | AcaoRecusar
    | AcaoChat
    | AcaoAceitarEspectador
    | AcaoRecusarEspectador,
    Field(discriminator="tipo"),
]


class FutebolDeBotao(Hub):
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
            nome="Futebol de Botão",
            prefixo="/api/jogos/botao",
            tabela="botao_sumulas",
            nova=NovaSala,
            acao=Acao,
        )
        # one thread for every bot: pure Python, so more of them would only starve the loop
        self._cabeca = ThreadPoolExecutor(1, thread_name_prefix="botao-robo")
        self._pensando: set[asyncio.Task] = set()

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> SalaBotao:
        assert isinstance(corpo, NovaSala)
        sala = SalaBotao(sala_id, corpo.bot, agora, self._rng)
        sala.publica = corpo.publica
        return sala

    def passo(self) -> None:
        super().passo()
        for viva in self._salas.values():
            assert isinstance(viva.sala, SalaBotao)
            if (pedido := viva.sala.pensar()) is not None:
                tarefa = asyncio.create_task(self._pensar(viva.sala, *pedido))
                self._pensando.add(tarefa)  # the loop itself keeps only a weak reference
                tarefa.add_done_callback(self._pensando.discard)

    async def _pensar(self, sala: SalaBotao, vez: int, mesa: Mesa, rng: random.Random) -> None:
        """The bot's kick, off the loop; the room drops it if the turn is over by then."""
        assert sala.nivel is not None
        laco = asyncio.get_running_loop()
        try:
            chute = await laco.run_in_executor(self._cabeca, escolher, mesa, 1, sala.nivel, rng)
        except Exception:  # its clock runs out and the turn passes
            logger.exception("Futebol de Botão room %s: the bot failed", sala.id)
            return
        sala.robo(vez, chute)


def criar_botao(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> FutebolDeBotao:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return FutebolDeBotao(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
