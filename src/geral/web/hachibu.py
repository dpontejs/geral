"""The Hachibu's workouts pay ingressos (docs/features/ingressos-hachibu.md).

The Hachibu (the owner's training app) signs a link that ties one of its students to an account
here, and tells of each workout, once. The tie lives only here: the Hachibu asks for it.
"""

import base64
import hashlib
import hmac
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from geral.web import ingressos
from geral.web.contas_store import ESPERA_DB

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
            db.execute(
                "INSERT OR REPLACE INTO conta_hachibu VALUES (?, ?, ?)",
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
