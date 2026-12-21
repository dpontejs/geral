"""Matches and titles tied to an account (docs/features/partidas-da-conta.md).

A read model next to the súmulas: one row per account and match, written when the súmula is. The
súmulas know only nicknames; who was signed in is known by the room while it lives.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from geral.web.contas_store import ESPERA_DB, Conta, chave_apelido

JOGOS = {  # each game's súmulas are in `<jogo>_sumulas`
    "mano": "Mano a Mano",
    "garrincha": "Garrincha",
    "figurinha": "Figurinha",
    "prancheta": "Prancheta",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS conta_partidas (
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    jogo TEXT NOT NULL,
    partida TEXT NOT NULL,
    apelido TEXT NOT NULL,
    quando TEXT NOT NULL,
    venceu INTEGER NOT NULL,
    online INTEGER NOT NULL,
    titulo INTEGER NOT NULL,
    torneio INTEGER NOT NULL,
    PRIMARY KEY (jogo, partida, conta_id),
    UNIQUE (jogo, partida, apelido)
);
CREATE INDEX IF NOT EXISTS conta_partidas_conta ON conta_partidas (conta_id);
"""


@dataclass(frozen=True)
class Participacao:
    """A person's part in a finished match (or a tournament won)."""

    apelido: str
    venceu: bool
    online: bool  # two people or more; the rest is practice against the bots
    titulo: bool
    torneio: bool = False


def participacoes(sumula: dict, contas: dict[str, int] | None = None) -> list[Participacao]:
    """Every person in a súmula of any online game. `contas` (nickname -> account) tells when two
    seats are the same person: beating yourself is no online match."""
    if sumula.get("tipo") == "torneio":  # it only starts with three people or more
        campeao = sumula["campeao"]
        if campeao is None or campeao["bot"]:
            return []
        return [Participacao(campeao["apelido"], True, True, True, torneio=True)]
    jogadores = sumula["jogadores"]
    pessoas = [i for i, j in enumerate(jogadores) if not j.get("bot")]
    quem = contas or {}
    online = len({quem.get(jogadores[i]["apelido"], jogadores[i]["apelido"]) for i in pessoas}) >= 2
    vale_titulo = "campeao" in sumula  # the Figurinha: winning the room is a title
    if vale_titulo:
        vencedor = sumula["campeao"]
    elif "vencedor" in sumula:
        vencedor = sumula["vencedor"]
    else:  # the Prancheta: the most points, alone at the top
        pontos = [j["pontos"] for j in jogadores]
        topo = max(pontos, default=0)
        vencedor = pontos.index(topo) if topo and pontos.count(topo) == 1 else None
    return [
        Participacao(
            jogadores[i]["apelido"], i == vencedor, online, vale_titulo and online and i == vencedor
        )
        for i in pessoas
    ]


class PartidaStore:
    """Needs the accounts' tables (ContaStore) in the same SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=ESPERA_DB)
        db.row_factory = sqlite3.Row
        return db

    def registrar(self, jogo: str, sumula: dict, contas: dict[str, int], quando: datetime) -> None:
        """A match just ended: a row for each account in it. Repeating it changes nothing."""
        with closing(self._connect()) as db, db:
            # the winner first: an account in two seats keeps one row, its best
            for p in sorted(participacoes(sumula, contas), key=lambda p: not p.venceu):
                if p.apelido in contas:
                    self._somar(db, contas[p.apelido], jogo, sumula["id"], p, quando.isoformat())

    def _somar(
        self,
        db: sqlite3.Connection,
        conta_id: int,
        jogo: str,
        partida: str,
        p: Participacao,
        quando: str,
    ) -> bool:
        feito = db.execute(  # nothing for an account deleted during the match
            "INSERT OR IGNORE INTO conta_partidas"
            " SELECT id, ?, ?, ?, ?, ?, ?, ?, ? FROM contas WHERE id = ?",
            (jogo, partida, p.apelido, quando, p.venceu, p.online, p.titulo, p.torneio, conta_id),
        )
        return bool(feito.rowcount)

    def numeros(self, conta_id: int) -> list[dict]:
        """Each game's numbers: matches and wins only online, the ones against bots apart."""
        with closing(self._connect()) as db:
            linhas = db.execute(
                "SELECT jogo, sum(online AND NOT torneio) AS partidas,"
                " sum(venceu AND online AND NOT torneio) AS vitorias, sum(titulo) AS titulos,"
                " sum(NOT online) AS bots FROM conta_partidas WHERE conta_id = ? GROUP BY jogo",
                (conta_id,),
            ).fetchall()
        feitos = {linha["jogo"]: dict(linha) for linha in linhas}
        zero = {"partidas": 0, "vitorias": 0, "titulos": 0, "bots": 0}
        return [{**zero, "nome": n, **feitos.get(j, {}), "jogo": j} for j, n in JOGOS.items()]

    def donos_dos_titulos(self, jogo: str) -> dict[str, str | None]:
        """Match -> its winner's current nickname; None when that win is no title after all."""
        with closing(self._connect()) as db:
            linhas = db.execute(
                "SELECT partida, contas.apelido, titulo FROM conta_partidas"
                " JOIN contas ON contas.id = conta_id WHERE jogo = ? AND venceu",
                (jogo,),
            ).fetchall()
        return {linha["partida"]: linha["apelido"] if linha["titulo"] else None for linha in linhas}

    def herdar(self, conta: Conta, antigos: list[str], *, gravar: bool) -> dict[str, int]:
        """Ties the matches played before the accounts, by nickname: how many, per game.

        An old nickname counts until the account was made (anyone may use it after); the account's
        own one counts always, for nobody else can. A match another account has stays with it.
        """
        proprio = chave_apelido(conta.apelido)
        chaves = {chave_apelido(a) for a in antigos} | {proprio}
        contagem: dict[str, int] = {}
        with closing(self._connect()) as db:
            criada_em = db.execute(
                "SELECT criada_em FROM contas WHERE id = ?", (conta.id,)
            ).fetchone()[0]
            tabelas = {r[0] for r in db.execute("SELECT name FROM sqlite_master")}
            for jogo in JOGOS:
                if f"{jogo}_sumulas" not in tabelas:
                    continue
                for id_, quando, dados in db.execute(
                    f"SELECT id, encerrada_em, dados FROM {jogo}_sumulas"  # noqa: S608 (our own name)
                ).fetchall():
                    for p in participacoes(json.loads(dados)):
                        chave = chave_apelido(p.apelido)
                        if chave not in chaves or (chave != proprio and quando >= criada_em):
                            continue
                        if self._somar(db, conta.id, jogo, id_, p, quando):
                            contagem[jogo] = contagem.get(jogo, 0) + 1
            if gravar:
                db.commit()
            else:
                db.rollback()
        return contagem
