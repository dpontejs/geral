"""The shop: boxes of historical kits, paid in ingressos (docs/features/loja.md).

The draw is the server's, in the transaction that charges for the box; the page only animates a
result already written. `conta_caixas` is the record of every box opened: the collection and the
count towards the guaranteed legendary come from it.
"""

import json
import random
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from geral.games.mano.times import TIMES
from geral.web import ingressos
from geral.web.contas_store import ESPERA_DB

CATALOGO: list[dict[str, str]] = json.loads(
    (Path(__file__).parent / "uniformes.json").read_text(encoding="utf-8")
)
RARIDADE = {p["id"]: p["raridade"] for p in CATALOGO}
CLUBES = tuple(dict.fromkeys(p["clube"] for p in CATALOGO))
GERAL = "geral"
PRECOS = {"geral": ingressos.CAIXA, "clube": 2 * ingressos.CAIXA}
CHANCES = {"comum": 65, "rara": 27, "lendaria": 8}  # per cent
VOLTA = {"comum": 2, "rara": 4, "lendaria": 10}  # a repeated piece; twice that in a club's box
GARANTIA = 15  # boxes in a row without a legendary: the next one brings it

SCHEMA = """
CREATE TABLE IF NOT EXISTS conta_caixas (
    id INTEGER PRIMARY KEY,
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    pedido TEXT NOT NULL,
    caixa TEXT NOT NULL,
    peca TEXT NOT NULL,
    repetida INTEGER NOT NULL,
    quando TEXT NOT NULL,
    UNIQUE (conta_id, pedido)
);
"""

_sorte = random.SystemRandom()


class Fechada(Exception):
    """Why the box does not open, in words for the page."""


def sortear(pote: list[dict[str, str]], garantida: bool) -> dict[str, str]:
    raridade = "lendaria" if garantida else _sorte.choices(*zip(*CHANCES.items(), strict=True))[0]
    return _sorte.choice([p for p in pote if p["raridade"] == raridade])


class LojaStore:
    """Needs the accounts' and the ledger's tables (ContaStore, PartidaStore) in the same SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=ESPERA_DB)
        db.row_factory = sqlite3.Row
        return db

    def colecao(self, conta_id: int) -> set[str]:
        with closing(self._connect()) as db:
            return _colecao(db, conta_id)

    def seca(self, conta_id: int) -> int:
        """Boxes in a row without a legendary."""
        with closing(self._connect()) as db:
            return _seca(db, conta_id)

    def abrir(self, conta_id: int, caixa: str, pedido: str, now: datetime) -> dict:
        """Opens a box (`geral` or a club). The same `pedido` again gives the same piece and
        charges nothing: the page repeats it when the answer got lost."""
        dobro = 1 if caixa == GERAL else 2
        preco = PRECOS["geral" if caixa == GERAL else "clube"]
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")  # one box at a time: the balance read is the one spent
            aberta = db.execute(
                "SELECT caixa, peca, repetida FROM conta_caixas WHERE conta_id = ? AND pedido = ?",
                (conta_id, pedido),
            ).fetchone()
            if aberta is None:
                minhas = _colecao(db, conta_id)
                pote = [p for p in CATALOGO if caixa in (GERAL, p["clube"])]
                if all(p["id"] in minhas for p in pote):
                    raise Fechada("Você já tem todas as camisas dessa caixa.")
                if (falta := preco - ingressos.saldo(db, conta_id)) > 0:
                    raise Fechada(f"Faltam {falta} ingressos para abrir essa caixa.")
                peca = sortear(pote, _seca(db, conta_id) >= GARANTIA)["id"]
                repetida = peca in minhas
                db.execute(
                    "INSERT INTO conta_caixas (conta_id, pedido, caixa, peca, repetida, quando)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (conta_id, pedido, caixa, peca, repetida, now.isoformat()),
                )
                ref = f"{caixa}/{pedido}"
                ingressos.lancar(db, conta_id, "caixa", ref, -preco, now)
                if repetida:
                    volta = VOLTA[RARIDADE[peca]] * dobro
                    ingressos.lancar(db, conta_id, "repetida", ref, volta, now)
            else:
                peca, repetida = aberta["peca"], bool(aberta["repetida"])
                dobro = 1 if aberta["caixa"] == GERAL else 2
            return {
                "peca": peca,
                "repetida": repetida,
                "volta": VOLTA[RARIDADE[peca]] * dobro if repetida else 0,
                "saldo": ingressos.saldo(db, conta_id),
                "seca": _seca(db, conta_id),
            }


def nome_da_caixa(ref: str) -> str:
    """How the ledger's row of a box reads."""
    caixa = ref.partition("/")[0]
    return "Caixa geral" if caixa == GERAL else f"Caixa do {TIMES.get(caixa, 'clube')}"


def _colecao(db: sqlite3.Connection, conta_id: int) -> set[str]:
    linhas = db.execute("SELECT DISTINCT peca FROM conta_caixas WHERE conta_id = ?", (conta_id,))
    return {linha["peca"] for linha in linhas}


def _seca(db: sqlite3.Connection, conta_id: int) -> int:
    ultimas = db.execute(
        "SELECT peca FROM conta_caixas WHERE conta_id = ? ORDER BY id DESC LIMIT ?",
        (conta_id, GARANTIA),
    ).fetchall()
    for n, linha in enumerate(ultimas):
        if RARIDADE.get(linha["peca"]) == "lendaria":
            return n
    return len(ultimas)
