"""Ingressos, the games' currency: only earned by playing (docs/features/ingressos.md).

An append-only ledger: a row per gain or expense, the balance is their sum. A match is paid in the
transaction that records it (`PartidaStore`), so these functions take its connection.
"""

import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")
CAIXA = 10  # a box in the shop (loja.py)
BOAS_VINDAS = 50  # five boxes
DO_DIA = 2  # a daily game, once per challenge and edition (each edition draws its own)
JOGOS_DO_DIA = ("craque-do-dia", "onde-jogou", "quem-e", "velha-do-dia")
TETO_JOGOS_DO_DIA = 12  # their part of TETO_DO_DIA, the rest is the matches' (dono, 21/12)
LONGO = 3  # a career, a 7a0 campaign
# an online match: (taking part, winning more), ~1.6 a minute of its median length in production
# (dono, 21/12: Mano 1.9 min, Garrincha 2.5, Prancheta 7.4, Figurinha 7.7); against bots, a third
PAGA = {
    "mano": (3, 2),
    "velha": (3, 2),
    "garrincha": (4, 2),
    "prancheta": (8, 4),
    "figurinha": (12, 4),
}
TITULO = 10
TETO_DO_DIA = 200  # what the matches pay in a day, 20 boxes; the titles are apart (dono, 21/12)
TITULOS_POR_DIA = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS conta_ingressos (
    id INTEGER PRIMARY KEY,
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    motivo TEXT NOT NULL,
    ref TEXT NOT NULL,
    valor INTEGER NOT NULL,
    dia TEXT NOT NULL,
    quando TEXT NOT NULL,
    UNIQUE (conta_id, motivo, ref)
);
-- What the account was already told (the welcome gift), so it is told once.
CREATE TABLE IF NOT EXISTS conta_avisos (
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    aviso TEXT NOT NULL,
    visto_em TEXT NOT NULL,
    PRIMARY KEY (conta_id, aviso)
);
"""


def boas_vindas(db: sqlite3.Connection, now: datetime) -> None:
    """The welcome gift for every account still without it."""
    db.execute(
        "INSERT OR IGNORE INTO conta_ingressos (conta_id, motivo, ref, valor, dia, quando)"
        " SELECT id, 'boas-vindas', '', ?, ?, ? FROM contas",
        (BOAS_VINDAS, dia(now), now.isoformat()),
    )


def pagar_solo(
    db: sqlite3.Connection, conta_id: int, jogo: str, partida: str, longo: bool, quando: datetime
) -> None:
    """A solo game: a career or campaign, or a daily challenge in one edition (`edição/número`),
    these up to TETO_JOGOS_DO_DIA a day all together."""
    valor = (
        LONGO
        if longo
        else min(DO_DIA, TETO_JOGOS_DO_DIA - ganho_jogos_do_dia(db, conta_id, quando))
    )
    _pagar_partida(db, conta_id, f"{jogo}/{partida}", valor, quando)


def pagar_partida(
    db: sqlite3.Connection,
    conta_id: int,
    jogo: str,
    partida: str,
    quando: datetime,
    *,
    online: bool,
    venceu: bool,
    titulo: bool,
    torneio: bool,
) -> None:
    ref = f"{jogo}/{partida}"
    if not torneio:  # its matches were already paid, one by one
        participar, vencer = PAGA[jogo]
        valor = (participar + vencer * venceu) if online else max(1, participar // 3)
        _pagar_partida(db, conta_id, ref, valor, quando)
    if titulo:
        pagos = db.execute(
            "SELECT count(*) FROM conta_ingressos WHERE conta_id = ? AND motivo = 'titulo'"
            " AND dia = ?",
            (conta_id, dia(quando)),
        ).fetchone()[0]
        if pagos < TITULOS_POR_DIA:
            lancar(db, conta_id, "titulo", ref, TITULO, quando)


def _pagar_partida(
    db: sqlite3.Connection, conta_id: int, ref: str, valor: int, quando: datetime
) -> None:
    if (valor := min(valor, TETO_DO_DIA - ganho_no_dia(db, conta_id, quando))) > 0:
        lancar(db, conta_id, "partida", ref, valor, quando)


def lancar(
    db: sqlite3.Connection, conta_id: int, motivo: str, ref: str, valor: int, quando: datetime
) -> None:
    db.execute(
        "INSERT OR IGNORE INTO conta_ingressos (conta_id, motivo, ref, valor, dia, quando)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (conta_id, motivo, ref, valor, dia(quando), quando.isoformat()),
    )


def ganho_no_dia(db: sqlite3.Connection, conta_id: int, quando: datetime) -> int:
    """What the matches of that day paid: the part under `TETO_DO_DIA`."""
    return db.execute(
        "SELECT coalesce(sum(valor), 0) FROM conta_ingressos WHERE conta_id = ?"
        " AND motivo = 'partida' AND dia = ?",
        (conta_id, dia(quando)),
    ).fetchone()[0]


def vale_do_jogo(jogo: str) -> int | None:
    """What a game pays for taking part (online), for a visitor's notice; None if unknown."""
    if jogo in JOGOS_DO_DIA:
        return DO_DIA
    if jogo in PAGA:
        return PAGA[jogo][0]
    return LONGO if jogo in ("carreira", "7a0") else None


def ganho_jogos_do_dia(db: sqlite3.Connection, conta_id: int, quando: datetime) -> int:
    """What the daily games paid that day, of their TETO_JOGOS_DO_DIA."""
    return db.execute(
        "SELECT coalesce(sum(valor), 0) FROM conta_ingressos WHERE conta_id = ?"
        " AND motivo = 'partida' AND dia = ? AND substr(ref, 1, instr(ref, '/') - 1) IN"
        f" ({', '.join('?' * len(JOGOS_DO_DIA))})",  # noqa: S608 (placeholders only)
        (conta_id, dia(quando), *JOGOS_DO_DIA),
    ).fetchone()[0]


def saldo(db: sqlite3.Connection, conta_id: int) -> int:
    return db.execute(
        "SELECT coalesce(sum(valor), 0) FROM conta_ingressos WHERE conta_id = ?", (conta_id,)
    ).fetchone()[0]


def dia(quando: datetime) -> str:
    return quando.astimezone(BRASILIA).date().isoformat()
