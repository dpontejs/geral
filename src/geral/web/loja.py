"""The shop: boxes of historical kits and of idols, paid in ingressos (docs/features/loja.md and
idolos.md).

The draw is the server's, in the transaction that charges for the box; the page only animates a
result already written. `conta_caixas` is the record of every box opened: the collection and the
count towards the guaranteed legendary come from it.
"""

import random
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from geral.games.idolos import CATALOGO as IDOLOS
from geral.games.mano.times import TIMES
from geral.games.uniformes import CATALOGO
from geral.web import ingressos
from geral.web.contas_store import ESPERA_DB

CLUBES = tuple(dict.fromkeys(p["clube"] for p in CATALOGO))
GERAL = "geral"
CHANCES = {"comum": 65, "rara": 27, "lendaria": 8}  # per cent
GARANTIA = 10  # boxes in a row without a legendary: the next one brings it


@dataclass(frozen=True)
class Linha:
    """What the shop sells: each line has its own boxes, prices, guarantee and collection."""

    catalogo: list[dict]
    precos: dict[str, int]
    volta: dict[str, int]  # a repeated piece; twice that in a club's box
    completa: str
    repetida: str

    @property
    def pecas(self) -> list[dict]:
        return [p for p in self.catalogo if not p.get("fora")]


LINHAS = {
    "camisas": Linha(
        CATALOGO,
        {"geral": ingressos.CAIXA, "clube": 2 * ingressos.CAIXA},
        {"comum": 1, "rara": 2, "lendaria": 3},
        "Você já tem todas as camisas dessa caixa.",
        "Camisa repetida",
    ),
    "idolos": Linha(
        IDOLOS,
        {"geral": 5, "clube": 10},
        {"comum": 1, "rara": 2, "lendaria": 5},
        "Você já tem todos os ídolos dessa caixa.",
        "Ídolo repetido",
    ),
}
CAIXAS = {GERAL, *CLUBES, "idolos", *(f"idolos-{p['clube']}" for p in IDOLOS)}
RARIDADE = {p["id"]: p["raridade"] for linha in LINHAS.values() for p in linha.catalogo}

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
-- The idol who is the account's portrait; no row, none.
CREATE TABLE IF NOT EXISTS conta_retratos (
    conta_id INTEGER PRIMARY KEY REFERENCES contas (id) ON DELETE CASCADE,
    idolo TEXT NOT NULL
);
"""

_sorte = random.SystemRandom()


class Fechada(Exception):
    """Why the box does not open, in words for the page."""


def sortear(pote: list[dict[str, str]], garantida: bool) -> dict[str, str]:
    """The rarity first, among those the box has (an idol off the air may leave a club without)."""
    ha = {p["raridade"]: CHANCES[p["raridade"]] for p in pote}
    if garantida and "lendaria" in ha:
        raridade = "lendaria"
    else:
        raridade = _sorte.choices(list(ha), list(ha.values()))[0]
    return _sorte.choice([p for p in pote if p["raridade"] == raridade])


def ler_caixa(caixa: str) -> tuple[str, str | None]:
    """A box's line and club (None: the general one). `geral` and `<club>` are of kits, `idolos`
    and `idolos-<club>` of idols."""
    nome, _, clube = caixa.partition("-")
    if nome == "idolos":
        return nome, clube or None
    return "camisas", None if caixa == GERAL else caixa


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

    def colecao(self, conta_id: int, linha: str = "camisas") -> set[str]:
        with closing(self._connect()) as db:
            return _colecao(db, conta_id, linha)

    def seca(self, conta_id: int, linha: str = "camisas") -> int:
        """Boxes of that line in a row without a legendary."""
        with closing(self._connect()) as db:
            return _seca(db, conta_id, linha)

    def retrato(self, conta_id: int) -> dict | None:
        """The idol of the account's portrait, if he is still on the air."""
        with closing(self._connect()) as db:
            linha = db.execute(
                "SELECT idolo FROM conta_retratos WHERE conta_id = ?", (conta_id,)
            ).fetchone()
        return next((p for p in LINHAS["idolos"].pecas if linha and p["id"] == linha[0]), None)

    def escolher_retrato(self, conta_id: int, idolo: str) -> bool:
        """`idolo`, one of the account's (else False), or empty for none."""
        with closing(self._connect()) as db, db:
            if not idolo:
                db.execute("DELETE FROM conta_retratos WHERE conta_id = ?", (conta_id,))
            elif idolo in _colecao(db, conta_id, "idolos"):
                db.execute("REPLACE INTO conta_retratos VALUES (?, ?)", (conta_id, idolo))
            else:
                return False
        return True

    def devolver_fora(self, now: datetime) -> None:
        """Pays back, once, what was paid for the box each idol now off the air came in."""
        with closing(self._connect()) as db, db:
            for id_ in [p["id"] for p in IDOLOS if p.get("fora")]:
                donos = db.execute(
                    "SELECT c.conta_id, -i.valor AS pago FROM conta_caixas c JOIN conta_ingressos i"
                    " ON i.conta_id = c.conta_id AND i.motivo = 'caixa'"
                    " AND i.ref = c.caixa || '/' || c.pedido WHERE c.peca = ? AND NOT c.repetida",
                    (id_,),
                ).fetchall()
                for dono in donos:
                    ingressos.lancar(db, dono["conta_id"], "idolo-fora", id_, dono["pago"], now)

    def abrir(self, conta_id: int, caixa: str, pedido: str, now: datetime) -> dict:
        """Opens a box (`ler_caixa`). The same `pedido` again gives the same piece and
        charges nothing: the page repeats it when the answer got lost."""
        linha, clube = ler_caixa(caixa)
        preco = _preco(caixa)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")  # one box at a time: the balance read is the one spent
            aberta = db.execute(
                "SELECT caixa, peca, repetida FROM conta_caixas WHERE conta_id = ? AND pedido = ?",
                (conta_id, pedido),
            ).fetchone()
            if aberta is None:
                minhas = _colecao(db, conta_id, linha)
                pote = [p for p in LINHAS[linha].pecas if clube in (None, p["clube"])]
                novas = [p for p in pote if p["id"] not in minhas]
                if not novas:
                    raise Fechada(LINHAS[linha].completa)
                # a rarity repeats only once complete (duplicate protection, dono, 22/12)
                faltam = {p["raridade"] for p in novas}
                pote = novas + [p for p in pote if p["raridade"] not in faltam]
                if (falta := preco - ingressos.saldo(db, conta_id)) > 0:
                    raise Fechada(f"Faltam {falta} ingressos para abrir essa caixa.")
                peca = sortear(pote, _seca(db, conta_id, linha) >= GARANTIA)["id"]
                repetida = peca in minhas
                db.execute(
                    "INSERT INTO conta_caixas (conta_id, pedido, caixa, peca, repetida, quando)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (conta_id, pedido, caixa, peca, repetida, now.isoformat()),
                )
                ref = f"{caixa}/{pedido}"
                ingressos.lancar(db, conta_id, "caixa", ref, -preco, now)
                if repetida:
                    ingressos.lancar(db, conta_id, "repetida", ref, _volta(caixa, peca), now)
            else:
                caixa, peca, repetida = aberta["caixa"], aberta["peca"], bool(aberta["repetida"])
                linha, _ = ler_caixa(caixa)
            return {
                "peca": peca,
                "repetida": repetida,
                "volta": _volta(caixa, peca) if repetida else 0,
                "saldo": ingressos.saldo(db, conta_id),
                "seca": _seca(db, conta_id, linha),
            }


def nome_da_caixa(ref: str) -> str:
    """How the ledger's row of a box reads."""
    linha, clube = ler_caixa(ref.partition("/")[0])
    if linha == "idolos":
        return f"Caixa de ídolos do {TIMES.get(clube, 'clube')}" if clube else "Caixa de ídolos"
    return f"Caixa do {TIMES.get(clube, 'clube')}" if clube else "Caixa geral"


def nome_da_repetida(ref: str) -> str:
    return LINHAS[ler_caixa(ref.partition("/")[0])[0]].repetida


def _preco(caixa: str) -> int:
    linha, clube = ler_caixa(caixa)
    return LINHAS[linha].precos["clube" if clube else "geral"]


def _volta(caixa: str, peca: str) -> int:
    linha, clube = ler_caixa(caixa)
    return LINHAS[linha].volta[RARIDADE[peca]] * (2 if clube else 1)


def _colecao(db: sqlite3.Connection, conta_id: int, linha: str) -> set[str]:
    linhas = db.execute("SELECT DISTINCT peca FROM conta_caixas WHERE conta_id = ?", (conta_id,))
    return {p["id"] for p in LINHAS[linha].pecas} & {row["peca"] for row in linhas}


def _seca(db: sqlite3.Connection, conta_id: int, linha: str) -> int:
    ultimas = db.execute(
        "SELECT peca FROM conta_caixas WHERE conta_id = ? AND (caixa LIKE 'idolos%') = ?"
        " ORDER BY id DESC LIMIT ?",
        (conta_id, linha == "idolos", GARANTIA),
    ).fetchall()
    for n, row in enumerate(ultimas):
        if RARIDADE.get(row["peca"]) == "lendaria":
            return n
    return len(ultimas)
