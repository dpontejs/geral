"""The site's numbers for the owner (/metricas): visits, matches and subscribers, by day.

Visits and the games that leave nothing behind are added up by day as they happen (never one row
per visit). The rest is read from the tables the games and the sign-up already keep. A visitor is
a keyed hash of network and browser that changes every day and is deleted the day after: no
cookie, no address stored, and so no unique visitors across days.
"""

import asyncio
import hashlib
import hmac
import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from geral.web.team_requests import network

logger = logging.getLogger(__name__)

BRASILIA = timezone(timedelta(hours=-3))
SCHEMA = """
CREATE TABLE IF NOT EXISTS metricas_dia (
    dia TEXT NOT NULL,
    nome TEXT NOT NULL,
    total INTEGER NOT NULL,
    PRIMARY KEY (dia, nome)
);
-- Today's visitors and finished games, so each counts once; emptied when the day turns.
CREATE TABLE IF NOT EXISTS metricas_vistos (
    dia TEXT NOT NULL,
    chave TEXT NOT NULL,
    PRIMARY KEY (dia, chave)
);
"""
# Games that keep each finished match: (game, table, when). A tournament also saves a súmula of
# its own besides its matches': that one is not a match.
GUARDADAS = (
    ("mano", "mano_sumulas", "encerrada_em"),
    ("garrincha", "garrincha_sumulas", "encerrada_em"),
    ("figurinha", "figurinha_sumulas", "encerrada_em"),
    ("leilao", "leilao_sumulas", "encerrada_em"),
    ("prancheta", "prancheta_sumulas", "encerrada_em"),
    ("carreira", "carreira_placar", "criada_em"),
    ("7a0", "setea0_guardado", "criada_em"),
)
# Confirmed and left, of who is in the list and of who was deleted from it (store.purge).
PASSAGENS = """
SELECT date(confirmed_at, '-3 hours'),
       CASE WHEN unsubscribed_at >= confirmed_at THEN date(unsubscribed_at, '-3 hours') END
FROM (SELECT confirmed_at, unsubscribed_at FROM subscribers
      UNION ALL SELECT confirmed_at, unsubscribed_at FROM ex_inscritos)
WHERE confirmed_at IS NOT NULL
"""
ROBOS = re.compile(r"bot|crawl|spider|slurp|preview|headless|facebookexternalhit|monitor", re.I)
SECOES = {"central", "bolao", "palpite", "pedir", "jogador"}


def secao(path: str) -> str | None:
    """The part of the site a page belongs to; None for what is not a visit."""
    partes = path.strip("/").split("/")
    if partes == [""]:
        return "inicio"
    if partes[0] in ("jogos", "t"):
        return "/".join(partes[:2])
    return partes[0] if partes[0] in SECOES else None


def teto(maior: int) -> int:
    """The top of a chart's axis: round, and even so that its middle is a whole number."""
    escala = 1
    while maior > 10 * escala:
        escala *= 10
    return next(n * escala for n in (2, 4, 6, 8, 10) if n * escala >= maior)


@dataclass(frozen=True)
class Painel:
    """One number per day in each list, the oldest first; today is the last."""

    dias: list[date]
    visitantes: list[int]
    visitas: list[int]
    partidas: list[int]
    ativos: list[int]
    novos: list[int]
    saidas: list[int]
    por_secao: list[tuple[str, int]]
    por_jogo: list[tuple[str, int]]
    por_torcida: list[tuple[str, int]]
    desde: date | None  # the first day with a counter
    # Totals of the period before; None when the counter did not cover all of it.
    visitantes_antes: int | None
    visitas_antes: int | None
    partidas_antes: int | None

    @property
    def dias_contados(self) -> int:
        """Days of the period with a counter (the average must not include the ones before)."""
        return sum(self.desde is not None and d >= self.desde for d in self.dias)


class MetricasStore:
    def __init__(self, path: str | Path, secret: str) -> None:
        self.path = Path(path)
        self._secret = secret.encode()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA)

    def visita(self, nome: str, quem: str, agora: datetime) -> None:
        self._contar(agora, f"visita:{nome}", uma_vez=("visitantes", quem))

    def partida(self, jogo: str, chave: str, agora: datetime) -> None:
        """A match of a game that keeps none; the same `chave` counts once a day."""
        self._contar(agora, uma_vez=(f"partida:{jogo}", chave))

    def _contar(self, agora: datetime, *nomes: str, uma_vez: tuple[str, str]) -> None:
        """Never raises for the database: a lost count must not break a page or a game."""
        dia = agora.astimezone(BRASILIA).date().isoformat()
        nome, chave = uma_vez
        visto = hmac.new(self._secret, f"{dia}|{nome}|{chave}".encode(), hashlib.sha256)
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                novo = db.execute(
                    "INSERT OR IGNORE INTO metricas_vistos VALUES (?, ?)", (dia, visto.hexdigest())
                ).rowcount
                if novo:
                    db.execute("DELETE FROM metricas_vistos WHERE dia < ?", (dia,))
                    nomes = (*nomes, nome)
                db.executemany(
                    "INSERT INTO metricas_dia VALUES (?, ?, 1)"
                    " ON CONFLICT (dia, nome) DO UPDATE SET total = total + 1",
                    [(dia, n) for n in nomes],
                )
        except sqlite3.Error:
            logger.exception("metricas: could not count %s", nome)

    def painel(self, quantos: int, agora: datetime) -> Painel:
        hoje = agora.astimezone(BRASILIA).date()
        dias = [hoje - timedelta(days=n) for n in reversed(range(quantos))]
        antes = {(dias[0] - timedelta(days=n)).isoformat() for n in range(1, quantos + 1)}
        textos = [d.isoformat() for d in dias]
        with closing(sqlite3.connect(self.path)) as db:
            contagens = db.execute("SELECT dia, nome, total FROM metricas_dia").fetchall()
            tabelas = {n for (n,) in db.execute("SELECT name FROM sqlite_master")}
            for jogo, tabela, quando in GUARDADAS:
                if tabela not in tabelas:
                    continue  # a game behind its flag
                filtro = (
                    " WHERE json_extract(dados, '$.tipo') IS NOT 'torneio'"
                    if tabela.endswith("_sumulas")
                    else ""
                )
                contagens += [
                    (dia, f"partida:{jogo}", total)
                    for dia, total in db.execute(
                        f"SELECT date({quando}, '-3 hours'), COUNT(*)"  # noqa: S608 (our own names)
                        f" FROM {tabela}{filtro} GROUP BY 1"
                    )
                ]
            passagens = db.execute(PASSAGENS).fetchall()
            por_torcida = db.execute(
                "SELECT s.team, COUNT(*) FROM subscriptions s JOIN subscribers u USING (email)"
                " WHERE s.status = 'active' AND u.status = 'active'"
                " GROUP BY s.team ORDER BY 2 DESC, 1"
            ).fetchall()
            primeiro = db.execute("SELECT MIN(dia) FROM metricas_dia").fetchone()[0]

        por_dia: Counter[tuple[str, str]] = Counter()  # (day, kind)
        por_nome: dict[str, Counter[str]] = {"visita": Counter(), "partida": Counter()}
        for dia, nome, total in contagens:
            tipo, _, qual = nome.partition(":")
            por_dia[dia, tipo] += total
            if qual and textos[0] <= dia <= textos[-1]:
                por_nome[tipo][qual] += total
        entradas = Counter(entrou for entrou, _ in passagens)
        saidas = Counter(saiu for _, saiu in passagens if saiu)
        cobre = primeiro is not None and primeiro <= min(antes)

        def serie(tipo: str) -> list[int]:
            return [por_dia[dia, tipo] for dia in textos]

        def anterior(tipo: str) -> int | None:
            return sum(por_dia[dia, tipo] for dia in antes) if cobre else None

        return Painel(
            dias=dias,
            visitantes=serie("visitantes"),
            visitas=serie("visita"),
            partidas=serie("partida"),
            ativos=[
                sum(entrou <= dia and (saiu is None or saiu > dia) for entrou, saiu in passagens)
                for dia in textos
            ],
            novos=[entradas[dia] for dia in textos],
            saidas=[saidas[dia] for dia in textos],
            por_secao=por_nome["visita"].most_common(),
            por_jogo=por_nome["partida"].most_common(),
            por_torcida=por_torcida,
            desde=date.fromisoformat(primeiro) if primeiro else None,
            visitantes_antes=anterior("visitantes"),
            visitas_antes=anterior("visita"),
            partidas_antes=anterior("partida"),
        )


def quem(scope: Scope) -> str:
    """Who is asking, as far as a day's count needs: the network and the browser."""
    ip = scope["client"][0] if scope.get("client") else ""
    return f"{network(ip)}|{Headers(scope=scope).get('user-agent', '')}"


class ContaVisitas:
    """Counts each page a browser opened, after it was answered."""

    def __init__(self, app: ASGIApp, store: MetricasStore, now: Callable[[], datetime]) -> None:
        self.app = app
        self.store = store
        self.now = now

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        nome = (
            secao(scope["path"]) if scope["type"] == "http" and scope["method"] == "GET" else None
        )
        if nome is None or not self._pessoa(Headers(scope=scope)):
            await self.app(scope, receive, send)
            return
        status = 0

        async def anotar(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        await self.app(scope, receive, anotar)
        if status == 200:
            await asyncio.to_thread(self.store.visita, nome, quem(scope), self.now())

    @staticmethod
    def _pessoa(headers: Headers) -> bool:
        # shortcut: Safari before 16.4 sends no Sec-Fetch-Dest and is left out; count it by a
        # script on the page if old iPhones ever matter.
        return (
            headers.get("sec-fetch-dest") == "document"
            and "prefetch" not in headers.get("sec-purpose", "")
            and not ROBOS.search(headers.get("user-agent", ""))
        )
