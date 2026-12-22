"""The Garrincha's tournament server: the Mano's tournament hub with Garrincha matches.

The rules are the `Torneio` (`geral.games.mano.torneio`) with the Garrincha's `JOGO`; the
súmulas (each match's and the tournament's, `{id}-t`) go to the Garrincha's table. Wired in the
app only with `GARRINCHA_TORNEIO`.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, Field

from geral.games.garrincha.torneio import JOGO
from geral.games.mano.torneio import Torneio
from geral.web.garrincha import AcaoBote, AcaoChute, AcaoDefesa, AcaoDrible, AcaoRevanche, AcaoSair
from geral.web.mano_torneio import (
    AcaoAceitar,
    AcaoAssistir,
    AcaoComecar,
    AcaoNovo,
    AcaoRecusar,
    AcaoTrocarTime,
    NovoTorneio,
)
from geral.web.salas import AcaoChat, AcaoIdolos, Hub

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

Acao = Annotated[
    AcaoComecar
    | AcaoTrocarTime
    | AcaoIdolos
    | AcaoNovo
    | AcaoAceitar
    | AcaoRecusar
    | AcaoSair
    | AcaoRevanche
    | AcaoDrible
    | AcaoBote
    | AcaoChute
    | AcaoDefesa
    | AcaoChat
    | AcaoAssistir,
    Field(discriminator="tipo"),
]


class TorneioGarrincha(Hub):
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
            nome="Torneio do Garrincha",
            titulo="Torneio do Garrincha",
            prefixo="/api/jogos/garrincha/torneios",
            tabela="garrincha_sumulas",
            nova=NovoTorneio,
            acao=Acao,
            jogo="garrincha",
            pagina="t",
        )

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Torneio:
        assert isinstance(corpo, NovoTorneio)
        torneio = Torneio(sala_id, agora, self._rng, JOGO)
        torneio.publica = corpo.publica
        return torneio


def criar_torneio_garrincha(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> TorneioGarrincha:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return TorneioGarrincha(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
