"""The Hachibu's workouts pay ingressos (docs/features/ingressos-hachibu.md).

The Hachibu (the owner's training app) signs a link that ties one of its students to an account
here, and tells of each workout, once. The tie lives only here: the Hachibu asks for it.
"""

import base64
import hashlib
import hmac
import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from geral.web import ingressos
from geral.web.contas import LIGAR, SEM_INTERROMPER, Contas, do_proprio_site, ir
from geral.web.contas_store import ESPERA_DB

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS conta_hachibu (
    conta_id INTEGER PRIMARY KEY REFERENCES contas (id) ON DELETE CASCADE,
    aluno INTEGER NOT NULL UNIQUE,
    ligada_em TEXT NOT NULL
);
"""
# the credits not told yet; each one told is a `conta_avisos` row, `hachibu/<ref>`
NOVOS = (
    " FROM conta_ingressos i WHERE conta_id = ? AND motivo = 'hachibu'"
    " AND NOT EXISTS (SELECT 1 FROM conta_avisos a WHERE a.conta_id = i.conta_id"
    " AND a.aviso = 'hachibu/' || i.ref)"
)


@dataclass(frozen=True)
class Ticket:
    aluno: int
    email: str  # masked by the Hachibu: only to recognise the account


@dataclass(frozen=True)
class Aviso:
    treinos: int
    valor: int
    ate: int  # the last credit in the sum: what arrives later is told next time


def ler_ticket(ticket: str, segredo: str, agora: datetime) -> Ticket | None:
    """What the Hachibu signed, or None if forged or expired."""
    corpo, _, assinatura = ticket.partition(".")
    certa = hmac.new(segredo.encode(), corpo.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(assinatura.encode(), certa.encode()):
        return None
    dados = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
    if dados["vence"] <= agora.timestamp():
        return None
    return Ticket(dados["aluno"], dados["email"])


class HachibuStore:
    """Needs the accounts' and the ledger's tables (ContaStore, PartidaStore) in the same SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=ESPERA_DB)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def ligar(self, conta_id: int, aluno: int, agora: datetime) -> None:
        """One student per account and one account per student: a new tie replaces both old ones."""
        with closing(self._connect()) as db, db:
            db.execute(  # the same pair again changes nothing: the day it started stays
                "INSERT OR REPLACE INTO conta_hachibu SELECT ?1, ?2, ?3 WHERE NOT EXISTS"
                " (SELECT 1 FROM conta_hachibu WHERE conta_id = ?1 AND aluno = ?2)",
                (conta_id, aluno, agora.isoformat()),
            )

    def desligar(self, aluno: int) -> None:
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM conta_hachibu WHERE aluno = ?", (aluno,))

    def apelido(self, aluno: int) -> str | None:
        with closing(self._connect()) as db:
            linha = db.execute(
                "SELECT apelido FROM contas JOIN conta_hachibu ON conta_id = id WHERE aluno = ?",
                (aluno,),
            ).fetchone()
        return linha["apelido"] if linha else None

    def treino(self, aluno: int, sessao: int, data: date, agora: datetime) -> None:
        """A workout done on `data`: it pays from the day of the tie on."""
        with closing(self._connect()) as db, db:
            linha = db.execute(
                "SELECT conta_id, ligada_em FROM conta_hachibu WHERE aluno = ?", (aluno,)
            ).fetchone()
            if linha is None:
                return
            if data.isoformat() >= ingressos.dia(datetime.fromisoformat(linha["ligada_em"])):
                ingressos.pagar_treino(db, linha["conta_id"], sessao, data, agora)

    def aviso(self, conta_id: int) -> Aviso | None:
        with closing(self._connect()) as db:
            treinos, valor, ate = db.execute(
                "SELECT count(*), sum(valor), max(id)" + NOVOS, (conta_id,)
            ).fetchone()
        return Aviso(treinos, valor, ate) if treinos else None

    def visto(self, conta_id: int, ate: int, agora: datetime) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO conta_avisos SELECT conta_id, 'hachibu/' || ref, ?"
                + NOVOS
                + " AND id <= ?",
                (agora.isoformat(), conta_id, ate),
            )


class TreinoIn(BaseModel):
    aluno: int
    sessao: int
    data: date


class VistoIn(BaseModel):
    ate: int = Field(ge=1, lt=2**53)


class Hachibu:
    """`router`: the pages, for the person. `api`: for the Hachibu itself, with the secret."""

    def __init__(self, contas: Contas, segredo: str, url: str, now: Callable[[], datetime]) -> None:
        self.store = HachibuStore(contas.store.path)
        self._contas = contas
        self._segredo = segredo
        self._perfil = f"{url.rstrip('/')}/perfil"
        self._now = now
        self.router = APIRouter(dependencies=[Depends(do_proprio_site)])
        self.api = APIRouter(prefix="/api/hachibu", dependencies=[Depends(self._so_o_hachibu)])
        self._paginas()
        self._api()

    def aviso(self, request: Request) -> Aviso | None:
        """The workouts paid and not told yet, on the pages where it interrupts nothing."""
        if request.url.path not in SEM_INTERROMPER:
            return None
        conta = self._contas.conta_da(request)
        try:
            return self.store.aviso(conta.id) if conta else None
        except sqlite3.OperationalError:
            logger.exception("hachibu: could not read the notice")
            return None

    def _so_o_hachibu(self, request: Request) -> None:
        dado = request.headers.get("authorization", "")
        if not hmac.compare_digest(dado.encode(), f"Bearer {self._segredo}".encode()):
            raise HTTPException(401, "unauthorized")

    def _ticket(self, request: Request) -> Ticket | None:
        return ler_ticket(request.cookies.get(LIGAR, ""), self._segredo, self._now())

    def _venceu(self, request: Request) -> Response:
        resposta = self._contas.tela(request, "ligar-ruim", 400, hachibu_perfil=self._perfil)
        resposta.delete_cookie(LIGAR)
        return resposta

    def _paginas(self) -> None:
        router = self.router

        @router.get("/conta/hachibu", response_class=HTMLResponse)
        def confirmar(request: Request, t: str | None = None):
            """The link from the Hachibu: kept in a cookie, it survives signing in or up."""
            if t is not None:
                if ler_ticket(t, self._segredo, self._now()) is None:
                    return self._venceu(request)
                resposta = ir("/conta/hachibu")
                resposta.set_cookie(
                    LIGAR,
                    t,
                    max_age=600,
                    httponly=True,
                    samesite="lax",
                    secure=self._contas.seguro,
                )
                return resposta
            ticket = self._ticket(request)
            if ticket is None:
                return self._venceu(request)
            conta = self._contas.conta_da(request)
            return self._contas.tela(
                request,
                "ligar" if conta else "entrar",
                par=f"{conta.id}/{ticket.aluno}" if conta else None,
                hachibu_email=ticket.email,
                treino_vale=ingressos.TREINO,
                treino_teto=ingressos.TREINO_TETO,
            )

        @router.post("/conta/hachibu", response_class=HTMLResponse)
        def ligar(
            request: Request, acao: Annotated[str, Form()] = "", par: Annotated[str, Form()] = ""
        ):
            ticket, conta = self._ticket(request), self._contas.conta_da(request)
            destino = self._perfil
            if acao == "ligar":
                if ticket is None:
                    return self._venceu(request)
                # signed out, or another account or link in a second tab: ask again
                if conta is None or par != f"{conta.id}/{ticket.aluno}":
                    return ir("/conta/hachibu")
                self.store.ligar(conta.id, ticket.aluno, self._now())
                destino += "?geral=ligada"
            resposta = ir(destino)
            resposta.delete_cookie(LIGAR)
            return resposta

        @router.post("/conta/hachibu/visto", status_code=204)
        def visto(request: Request, dados: VistoIn):
            if conta := self._contas.conta_da(request):
                self.store.visto(conta.id, dados.ate, self._now())
            return Response(status_code=204)

    def _api(self) -> None:
        api = self.api

        @api.post("/treinos", status_code=204)
        def treino(dados: TreinoIn) -> None:
            self.store.treino(dados.aluno, dados.sessao, dados.data, self._now())

        @api.get("/vinculo/{aluno}")
        def vinculo(aluno: int) -> dict:
            return {"apelido": self.store.apelido(aluno)}

        @api.delete("/vinculo/{aluno}", status_code=204)
        def desligar(aluno: int) -> None:
            self.store.desligar(aluno)
