"""The Linha de Passe server: its request bodies and its rooms on the shared hub.

The rules are the `SalaLinha` (`geral.games.linha.sala`); the hub holds the rooms in memory, runs
the loop, the API routes and the live events (SSE). Here too: what the page searches in (names and
years, clubs, never who was where) and the VAR's requests, kept to correct the data. Wired in the
app only with `LINHA`.
"""

import asyncio
import gzip
import json
import logging
import random
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from fastapi import Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, StrictBool, StrictInt

from geral.games.linha import dados
from geral.games.linha.sala import SalaLinha
from geral.games.mano.tipos import Nivel
from geral.games.salas import Evento
from geral.web.salas import (
    ESPERA_DB,
    AcaoAceitar,
    AcaoAceitarEspectador,
    AcaoChat,
    AcaoEstilos,
    AcaoPronto,
    AcaoRecusar,
    AcaoRecusarEspectador,
    Entrada,
    Hub,
    _SalaViva,
    listar,
)

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

logger = logging.getLogger(__name__)

PAGINA = "linha-de-passe"  # the page's slug; the API, the tables and the accounts say `linha`
SCHEMA_VAR = """
CREATE TABLE IF NOT EXISTS linha_var (
    id INTEGER PRIMARY KEY,
    sala TEXT NOT NULL,
    partida INTEGER NOT NULL,
    quando TEXT NOT NULL,
    de TEXT NOT NULL,
    jogador TEXT NOT NULL,
    clube TEXT NOT NULL,
    resultado TEXT NOT NULL
);
"""


class NovaSala(Entrada):
    bot: Nivel | None = None
    publica: StrictBool = False  # listed among the open rooms; private: the host approves


class _ComToken(BaseModel):
    token: str = Field(max_length=64)


class _NaVez(_ComToken):
    vez: StrictInt  # the turn on the screen: a late action never falls on the next one


Id = Annotated[str, Field(max_length=16)]


class AcaoResposta(_NaVez):
    tipo: Literal["resposta"]
    jogador: Id


class AcaoAjuda(_NaVez):
    tipo: Literal["ajuda"]
    idolo: str = Field(max_length=40)


class AcaoVar(_NaVez):
    tipo: Literal["var"]
    jogador: Id
    clube: Id


class AcaoAvisar(_NaVez):
    """Against the bot: the name just refused was right."""

    tipo: Literal["avisar"]
    jogador: Id


class AcaoVoto(_NaVez):
    tipo: Literal["var_voto"]
    aceita: StrictBool


class AcaoSimples(_ComToken):
    tipo: Literal["revanche", "sair"]


Acao = Annotated[
    AcaoResposta
    | AcaoAjuda
    | AcaoVar
    | AcaoVoto
    | AcaoAvisar
    | AcaoSimples
    | AcaoEstilos
    | AcaoPronto
    | AcaoAceitar
    | AcaoRecusar
    | AcaoChat
    | AcaoAceitarEspectador
    | AcaoRecusarEspectador,
    Field(discriminator="tipo"),
]


class LinhaDePasse(Hub):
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
            nome="Linha de Passe",
            prefixo="/api/jogos/linha",
            tabela="linha_sumulas",
            nova=NovaSala,
            acao=Acao,
        )
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.executescript(SCHEMA_VAR)
        # read now, not in the first room: it would stop every live game
        d = dados.carregar()
        _ = d.por_ano
        self._estatico("/jogadores", [[id_, j.nome, *j.anos] for id_, j in d.jogadores.items()])
        self._estatico("/clubes", sorted(d.clubes.items(), key=lambda c: c[1]))

    def _estatico(self, caminho: str, conteudo: list) -> None:
        """Data the browser keeps for a day; zipped once, for a phone's sake."""
        corpo = json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")).encode()
        zipado = gzip.compress(corpo, 6)
        cabecalhos = {"Cache-Control": "public, max-age=86400", "Vary": "Accept-Encoding"}

        @self.router.get(caminho)
        async def ler(request: Request):
            if "gzip" not in request.headers.get("accept-encoding", ""):
                return Response(corpo, media_type="application/json", headers=cabecalhos)
            return Response(
                zipado,
                media_type="application/json",
                headers={**cabecalhos, "Content-Encoding": "gzip"},
            )

    def abertas(self, agora: datetime) -> list[dict]:
        return listar(PAGINA, self.titulo, (v.sala for v in self._salas.values()), agora)

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> SalaLinha:
        assert isinstance(corpo, NovaSala)
        sala = SalaLinha(sala_id, corpo.bot, agora, self._rng)
        sala.publica = corpo.publica
        return sala

    def _entregar(self, viva: _SalaViva, eventos: list[Evento]) -> None:
        for evento in eventos:
            if evento.tipo == "var":
                try:
                    self._guardar_var(viva.sala.id, evento.dados)
                except sqlite3.Error:  # the match matters more than the record
                    logger.exception("Linha de Passe room %s: saving a VAR failed", viva.sala.id)
        super()._entregar(viva, eventos)

    def _guardar_var(self, sala: str, var: dict) -> None:
        """Who was said to be with whom, where, and what became of it; nobody's nickname. The
        warning against the bot (`aviso`) has no club."""
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.execute(
                "INSERT INTO linha_var (sala, partida, quando, de, jogador, clube, resultado)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    sala,
                    var["partida"],
                    self._now().isoformat(),
                    var["contra"]["id"],
                    var["jogador"]["id"],
                    var["clube_id"],
                    var["resultado"],
                ),
            )


def criar_linha(
    db_path: str | Path,
    now: Callable[[], datetime],
    limite_salas: "RateLimiter",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
) -> LinhaDePasse:
    """The hub with its router; `rodar()` is the loop the app's lifespan runs."""
    return LinhaDePasse(db_path, now, limite_salas, sleep, rng or random.SystemRandom())
