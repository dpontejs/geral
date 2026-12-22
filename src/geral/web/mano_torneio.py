"""The Mano a Mano tournament's server: its rooms on the shared hub (`geral.web.salas`).

The rules are the `Torneio` (`geral.games.mano.torneio`); the súmulas (each match's and the
tournament's, `{id}-t`) go to the Mano's table. Wired in the app only with `MANO_TORNEIO`.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field, StrictBool

from geral.games.mano.torneio import Torneio
from geral.web.mano import AcaoChute, AcaoDefesa, AcaoRevanche, AcaoSair
from geral.web.salas import AcaoChat, AcaoIdolos, Entrada, Hub

if TYPE_CHECKING:
    from geral.web.app import RateLimiter


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class NovoTorneio(Entrada):
    time: str = Field(max_length=16)  # the sign-up's team (no selection screen yet)
    publica: StrictBool = False  # listed among the open rooms; private: the owner approves


class AcaoComecar(_ComToken):
    tipo: Literal["comecar"]


class AcaoTrocarTime(_ComToken):
    tipo: Literal["trocar_time"]
    time: str = Field(max_length=16)


class AcaoNovo(_ComToken):
    tipo: Literal["novo"]
    id: str = Field(max_length=16)


class AcaoAceitar(_ComToken):
    tipo: Literal["aceitar"]
    jogador: int  # the request's id, from the owner's `estado.pedidos`


class AcaoRecusar(_ComToken):
    tipo: Literal["recusar"]
    jogador: int


class AcaoAssistir(_ComToken):
    """A match on, from the stands (docs/features/espectador.md); None: back to the bracket."""

    tipo: Literal["assistir"]
    confronto: str | None = Field(default=None, max_length=32)


Acao = Annotated[
    AcaoComecar
    | AcaoTrocarTime
    | AcaoIdolos
    | AcaoNovo
    | AcaoAceitar
    | AcaoRecusar
    | AcaoSair
    | AcaoRevanche
    | AcaoChute
    | AcaoDefesa
    | AcaoChat
    | AcaoAssistir,
    Field(discriminator="tipo"),
]


class TorneioMano(Hub):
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
            nome="Torneio do Mano",
            titulo="Torneio do Mano a Mano",
            prefixo="/api/jogos/mano/torneios",
            tabela="mano_sumulas",
            nova=NovoTorneio,
            acao=Acao,
            jogo="mano",
            pagina="t",
        )

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Torneio:
        assert isinstance(corpo, NovoTorneio)
        torneio = Torneio(sala_id, agora, self._rng)
        torneio.publica = corpo.publica
        return torneio


def criar_torneio_mano(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> TorneioMano:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return TorneioMano(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
