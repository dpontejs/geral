"""The Figurinha server: its request bodies, its rooms on the shared hub and the ghosts table.

The rules are the `Sala` (`geral.games.figurinha.sala`); the hub holds the rooms in memory, runs
the loop, the API routes and the live events (SSE). Every human team of every round is stored in
`figurinha_fantasmas`, and an odd player out faces one of them. Wired in the app only with
`FIGURINHA`.
"""

import asyncio
import json
import random
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field, StrictBool, StrictInt

from geral.games.figurinha import dados
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.sala import Nivel, Sala
from geral.web.salas import ESPERA_DB, AcaoChat, AcaoUniforme, Entrada, Hub

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

FANTASMAS_RECENTES = 200  # a ghost is drawn among this round's latest teams

ESQUEMA_FANTASMAS = """
CREATE TABLE IF NOT EXISTS figurinha_fantasmas (
    id INTEGER PRIMARY KEY,
    rodada INTEGER NOT NULL,
    time TEXT NOT NULL,
    criado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS figurinha_fantasmas_rodada ON figurinha_fantasmas (rodada, id);
"""


class NovaSala(Entrada):
    bot: Nivel | None = None  # alone against three bots
    publica: StrictBool = False  # listed among the open rooms; private: whoever has the link


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


type Vaga = tuple[Literal["time", "banco"], StrictInt]


class AcaoComprar(_ComToken):
    tipo: Literal["comprar"]
    i: StrictInt
    vaga: Vaga | None = None  # dragged onto a slot of the pitch or the bench


class AcaoVender(_ComToken):
    tipo: Literal["vender"]
    vaga: Vaga


class AcaoMover(_ComToken):
    tipo: Literal["mover"]
    de: Vaga
    para: Vaga


class AcaoVisto(_ComToken):
    tipo: Literal["visto"]
    rodada: StrictInt  # the page saw this round's match to the end


class AcaoSimples(_ComToken):
    tipo: Literal["trocar_loja", "pronto", "cancelar_pronto", "comecar", "revanche", "sair"]


Acao = Annotated[
    AcaoComprar | AcaoVender | AcaoMover | AcaoVisto | AcaoSimples | AcaoUniforme | AcaoChat,
    Field(discriminator="tipo"),
]


def titulos_da_sala(db: sqlite3.Connection, tabela: str) -> list[tuple]:
    """The games won, (súmula, nickname) and no club: rooms with two people or more. `tabela`:
    the Figurinha's or the Leilão's, whose súmulas have the same `jogadores` and `campeao`."""
    return db.execute(
        "WITH s AS (SELECT id, encerrada_em, dados, json_extract(dados, '$.jogadores['"
        f" || json_extract(dados, '$.campeao') || ']') AS campeao FROM {tabela})"  # noqa: S608 (our own name)
        " SELECT id, json_extract(campeao, '$.apelido'), NULL, NULL FROM s"
        " WHERE json_extract(campeao, '$.bot') = 0 AND (SELECT count(*)"
        " FROM json_each(dados, '$.jogadores') WHERE json_extract(value, '$.bot') = 0) >= 2"
        " ORDER BY encerrada_em"
    ).fetchall()


class Figurinha(Hub):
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
            nome="Figurinha",
            prefixo="/api/jogos/figurinha",
            tabela="figurinha_sumulas",
            nova=NovaSala,
            acao=Acao,
            titulo="Figurinha",
        )
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.executescript(ESQUEMA_FANTASMAS)

    def guardar_fantasma(self, rodada: int, time: list[Escalado | None]) -> None:
        cru = json.dumps([e.model_dump() if e else None for e in time])
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.execute(
                "INSERT INTO figurinha_fantasmas (rodada, time, criado_em) VALUES (?, ?, ?)",
                (rodada, cru, self._now().isoformat()),
            )

    def buscar_fantasma(self, rodada: int) -> list[Escalado | None] | None:
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db:
            linhas = db.execute(
                "SELECT time FROM figurinha_fantasmas WHERE rodada = ? ORDER BY id DESC LIMIT ?",
                (rodada, FANTASMAS_RECENTES),
            ).fetchall()
        if not linhas:
            return None
        cartas = {c.id for c in dados.carregar().cartas}
        time = [Escalado(**e) if e else None for e in json.loads(self._rng.choice(linhas)[0])]
        if any(e is not None and e.carta not in cartas for e in time):
            return None  # a deck import dropped one of its cards: a bot plays instead
        return time

    def _titulos(self, db: sqlite3.Connection) -> list[tuple]:
        return titulos_da_sala(db, "figurinha_sumulas")

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Sala:
        assert isinstance(corpo, NovaSala)
        sala = Sala(
            sala_id,
            corpo.bot,
            agora,
            random.Random(self._rng.getrandbits(64)),
            dados.carregar(),
            self.buscar_fantasma,
            self.guardar_fantasma,
        )
        sala.publica = corpo.publica
        return sala


def criar_figurinha(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> Figurinha:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return Figurinha(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
