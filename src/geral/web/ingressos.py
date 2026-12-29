"""Ingressos, the games' currency: only earned by playing (docs/features/ingressos.md).

An append-only ledger: a row per gain or expense, the balance is their sum. A match is paid in the
transaction that records it (`PartidaStore`), so these functions take its connection.
"""

import sqlite3
from datetime import date, datetime
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")
# a box in the shop (loja.py). The measure (dono, 22/12): who plays little, ~20 ingressos a day,
# gets a club's kits in 3 to 5 days
CAIXA = 3
BOAS_VINDAS = 50
DO_DIA = 2  # a daily game solved, once per challenge and edition (each edition draws its own)
JOGOS_DO_DIA = ("craque-do-dia", "onde-jogou", "quem-e", "velha-do-dia")
LONGO = 3  # a career, a 7a0 campaign
# an online match: (taking part, winning more), ~1.6 a minute of its median length in production
# (dono, 21/12: Mano 1.9 min, Garrincha 2.5, Prancheta 7.4, Figurinha 7.7); against bots, a third
PAGA = {
    "mano": (3, 2),
    "velha": (3, 2),
    "garrincha": (4, 2),
    "prancheta": (8, 4),
    "figurinha": (12, 4),
    "linha": (9, 3),  # 5 to 7 min by simulation, plus the choice of the idols
    "botao": (8, 3),  # proposed with the room: measure it in production
    "leilao": (12, 4),  # as long as the Figurinha by simulation: measure it in production
}
TITULO = 10
# a workout in the Hachibu, and the most one training day pays (dono, 23/12)
TREINO, TREINO_TETO = 15, 30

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
    """A solo game: a career or campaign, or a daily challenge in one edition (`edição/número`)."""
    _pagar_partida(db, conta_id, f"{jogo}/{partida}", LONGO if longo else DO_DIA, quando)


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
        lancar(db, conta_id, "titulo", ref, TITULO, quando)


def _pagar_partida(
    db: sqlite3.Connection, conta_id: int, ref: str, valor: int, quando: datetime
) -> None:
    if valor > 0:
        lancar(db, conta_id, "partida", ref, valor, quando)


def lancar(
    db: sqlite3.Connection, conta_id: int, motivo: str, ref: str, valor: int, quando: datetime
) -> None:
    db.execute(
        "INSERT OR IGNORE INTO conta_ingressos (conta_id, motivo, ref, valor, dia, quando)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (conta_id, motivo, ref, valor, dia(quando), quando.isoformat()),
    )


def pagar_treino(
    db: sqlite3.Connection, conta_id: int, sessao: int, data: date, quando: datetime
) -> None:
    """A workout in the Hachibu (`data/sessão`), up to the cap of the day it was done. The cap is
    checked in the insert itself: two workouts at once cannot both see room for one."""
    db.execute(
        "INSERT OR IGNORE INTO conta_ingressos (conta_id, motivo, ref, valor, dia, quando)"
        " SELECT ?, 'hachibu', ?, ?, ?, ? WHERE ? > (SELECT coalesce(sum(valor), 0)"
        " FROM conta_ingressos WHERE conta_id = ? AND motivo = 'hachibu' AND ref LIKE ?)",
        (
            conta_id,
            f"{data.isoformat()}/{sessao}",
            TREINO,
            dia(quando),
            quando.isoformat(),
            TREINO_TETO,
            conta_id,
            f"{data.isoformat()}/%",
        ),
    )


def ganho_no_dia(db: sqlite3.Connection, conta_id: int, quando: datetime) -> int:
    """What the matches of that day paid, without the titles."""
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


def saldo(db: sqlite3.Connection, conta_id: int) -> int:
    return db.execute(
        "SELECT coalesce(sum(valor), 0) FROM conta_ingressos WHERE conta_id = ?", (conta_id,)
    ).fetchone()[0]


def dia(quando: datetime) -> str:
    return quando.astimezone(BRASILIA).date().isoformat()
