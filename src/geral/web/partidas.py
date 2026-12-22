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

from geral.web import ingressos
from geral.web.contas_store import ESPERA_DB, Conta, chave_apelido
from geral.web.loja import nome_da_caixa, nome_da_repetida

JOGOS = {  # against people; each room game's súmulas are in `<jogo>_sumulas`
    "mano": "Mano a Mano",
    "garrincha": "Garrincha",
    "figurinha": "Figurinha",
    "prancheta": "Prancheta",
    "velha": "Jogo da velha",
}
SOLO = {  # alone: the name and what a win is called (one, many)
    "craque-do-dia": ("Craque do dia", "acerto", "acertos"),
    "onde-jogou": ("Onde jogou?", "acerto", "acertos"),
    "quem-e": ("Quem é?", "acerto", "acertos"),
    "velha-do-dia": ("Velha do dia", "completa", "completas"),
    "carreira": ("Carreira", "lenda", "lendas"),
    "7a0": ("7a0", "taça", "taças"),
}

DO_DIA = {  # the daily games -> their pages
    "craque-do-dia": "craque-do-dia",
    "onde-jogou": "onde-jogou",
    "quem-e": "quem-e",
    "velha-do-dia": "velha",
}
DAO_TITULO = ("figurinha", "garrincha", "mano")  # the trophy room's shelves, in order

SCHEMA = """
CREATE TABLE IF NOT EXISTS conta_partidas (
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    jogo TEXT NOT NULL,
    partida TEXT NOT NULL,
    lugar INTEGER NOT NULL,
    quando TEXT NOT NULL,
    venceu INTEGER NOT NULL,
    online INTEGER NOT NULL,
    titulo INTEGER NOT NULL,
    torneio INTEGER NOT NULL,
    PRIMARY KEY (jogo, partida, conta_id),
    UNIQUE (jogo, partida, lugar)
);
CREATE INDEX IF NOT EXISTS conta_partidas_conta ON conta_partidas (conta_id);
"""


@dataclass(frozen=True)
class Participacao:
    """A person's part in a finished match (or a tournament won)."""

    lugar: int  # the seat: its place in `lugares(sumula)`
    venceu: bool
    online: bool  # two people or more; the rest is practice against the bots
    titulo: bool
    torneio: bool = False


def lugares(sumula: dict) -> list[dict]:
    """Who is in a súmula, in order; a tournament's own has only its champion."""
    if sumula.get("tipo") == "torneio":
        return [sumula["campeao"]] if sumula["campeao"] else []
    return sumula["jogadores"]


def participacoes(sumula: dict, contas: dict[int, int] | None = None) -> list[Participacao]:
    """Every person who played a match of any online game, the winner first. `contas` (seat ->
    account) tells when two seats are the same person: beating yourself is no online match."""
    jogadores = lugares(sumula)
    pessoas = [i for i, j in enumerate(jogadores) if not j.get("bot")]
    if sumula.get("tipo") == "torneio":  # it only starts with three people or more
        return [Participacao(i, True, True, True, torneio=True) for i in pessoas]
    if "rodadas" in sumula:  # the Figurinha lists who left the room before the match too
        jogaram = {r[lado] for rodada in sumula["rodadas"] for r in rodada for lado in ("a", "b")}
        pessoas = [i for i in pessoas if i in jogaram]
    quem = contas or {}
    online = len({("conta", quem[i]) if i in quem else ("lugar", i) for i in pessoas}) >= 2
    vale_titulo = "campeao" in sumula  # the Figurinha: winning the room is a title
    if vale_titulo:
        vencedor = sumula["campeao"]
    elif "vencedor" in sumula:
        vencedor = sumula["vencedor"]
    else:  # the Prancheta: the most points, alone at the top
        pontos = [j["pontos"] for j in jogadores]
        topo = max(pontos, default=0)
        vencedor = pontos.index(topo) if online and topo and pontos.count(topo) == 1 else None
        # no bots there: alone in the súmula, the others were sent off
        online = online or len(pessoas) == 1
    todas = [
        Participacao(i, i == vencedor, online, vale_titulo and online and i == vencedor)
        for i in pessoas
    ]
    return sorted(todas, key=lambda p: not p.venceu)  # an account in two seats keeps its best


def _paga(sumula: dict, p: Participacao) -> bool:
    """An abandoned match stays in the numbers, but pays only who stayed (docs/features/
    ingressos.md): a W.O. pays the one left there, once a kick or a possession was played (the
    winner's bonus is left out by the caller); a room the server closed mid-match pays no one."""
    if sumula.get("interrompida") or lugares(sumula)[p.lugar].get("saiu"):
        return False
    if sumula.get("wo"):
        return p.venceu and bool(sumula.get("cobrancas") or sumula.get("posses"))
    return True


class PartidaStore:
    """Needs the accounts' tables (ContaStore) in the same SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)
            db.executescript(ingressos.SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=ESPERA_DB)
        db.row_factory = sqlite3.Row
        return db

    def registrar(self, jogo: str, sumula: dict, contas: dict[int, int], quando: datetime) -> None:
        """A match just ended: a row for each account in it, by seat (`lugares`). Repeating it
        changes nothing."""
        with closing(self._connect()) as db, db:
            self._somar(db, jogo, sumula, contas, quando.isoformat(), pagar=quando)

    def solo(
        self,
        conta_id: int,
        jogo: str,
        partida: str,
        venceu: bool,
        quando: datetime,
        dono: bool,
        desistiu: bool = False,
    ) -> None:
        """A game of `SOLO` just ended; the first result stays. `dono`: the match is one person's
        (a career, a campaign: its first account keeps it), not a challenge everyone plays.
        `desistiu`: it counts, but pays nothing."""
        lugar = 0 if dono else conta_id  # everyone has their own place in the day's challenge
        with closing(self._connect()) as db, db:
            nova = db.execute(
                "INSERT OR IGNORE INTO conta_partidas"
                " SELECT id, ?, ?, ?, ?, ?, 0, 0, 0 FROM contas WHERE id = ?",
                (jogo, partida, lugar, quando.isoformat(), venceu, conta_id),
            ).rowcount
            if nova and not desistiu:
                ingressos.pagar_solo(db, conta_id, jogo, partida, dono, quando)

    # --- ingressos ---

    def boas_vindas(self, now: datetime) -> None:
        with closing(self._connect()) as db, db:
            ingressos.boas_vindas(db, now)

    def presente(self, conta_id: int) -> int | None:
        """The welcome gift, while its message was not closed."""
        with closing(self._connect()) as db:
            linha = db.execute(
                "SELECT valor FROM conta_ingressos WHERE conta_id = ? AND motivo = 'boas-vindas'"
                " AND NOT EXISTS (SELECT 1 FROM conta_avisos WHERE aviso = 'boas-vindas'"
                " AND conta_avisos.conta_id = conta_ingressos.conta_id)",
                (conta_id,),
            ).fetchone()
        return linha["valor"] if linha else None

    def avisar(self, conta_id: int, aviso: str, now: datetime) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO conta_avisos VALUES (?, ?, ?)",
                (conta_id, aviso, now.isoformat()),
            )

    def saldo(self, conta_id: int) -> int:
        with closing(self._connect()) as db:
            return ingressos.saldo(db, conta_id)

    def hoje(self, conta_id: int, now: datetime) -> dict:
        """What was won today, and the daily games still to play."""
        dia = ingressos.dia(now)
        with closing(self._connect()) as db:
            ganho = ingressos.ganho_no_dia(db, conta_id, now)
            do_dia = ingressos.ganho_jogos_do_dia(db, conta_id, now)
            jogados = {
                linha["jogo"]
                for linha in db.execute(
                    "SELECT jogo, quando FROM conta_partidas WHERE conta_id = ?"
                    " ORDER BY quando DESC LIMIT 200",
                    (conta_id,),
                )
                if ingressos.dia(datetime.fromisoformat(linha["quando"])) == dia
            }
        return {
            "ganho": ganho,
            "vale": ingressos.DO_DIA,
            "do_dia_aberto": do_dia < ingressos.TETO_JOGOS_DO_DIA,
            "valores": ", ".join(  # the online matches' table, the best first
                f"{JOGOS[j]} {p} (+{v} se vencer)"
                for j, (p, v) in sorted(ingressos.PAGA.items(), key=lambda x: -x[1][0])
            ),
            "jogos": [
                {"nome": SOLO[j][0], "feito": j in jogados, "link": f"/jogos/{pagina}"}
                for j, pagina in DO_DIA.items()
            ],
        }

    def ganho(self, conta_id: int, ref: str, now: datetime) -> dict:
        """What a match (`jogo/partida`, the ledger's ref) paid, for the end screen's notice,
        and why when nothing: `treino` (it never counted), `do_dia`, `desistiu` or `nada`."""
        jogo, _, partida = ref.partition("/")
        with closing(self._connect()) as db:
            pagos = dict(
                db.execute(
                    "SELECT motivo, sum(valor) FROM conta_ingressos WHERE conta_id = ? AND ref = ?"
                    " GROUP BY motivo",
                    (conta_id, ref),
                ).fetchall()
            )
            linha = db.execute(
                "SELECT max(venceu) AS venceu, max(online) AS online, quando FROM conta_partidas"
                " WHERE conta_id = ? AND jogo = ? AND partida = ?",
                (conta_id, jogo, partida),
            ).fetchone()
            hoje = ingressos.ganho_no_dia(db, conta_id, now)
            do_dia = ingressos.ganho_jogos_do_dia(db, conta_id, now)
            saldo = ingressos.saldo(db, conta_id)
            # a daily game is unpaid for two reasons: that day was full, or the player gave up
            desistiu = (
                jogo in ingressos.JOGOS_DO_DIA
                and linha["quando"] is not None
                and ingressos.ganho_jogos_do_dia(
                    db, conta_id, datetime.fromisoformat(linha["quando"])
                )
                < ingressos.TETO_JOGOS_DO_DIA
            )
        valor = pagos.get("partida", 0) + pagos.get("titulo", 0)
        if valor:
            motivo = "ganhou"
        elif linha["venceu"] is None:
            motivo = "treino"
        elif jogo in ingressos.JOGOS_DO_DIA and do_dia >= ingressos.TETO_JOGOS_DO_DIA:
            motivo = "do_dia"
        elif desistiu:
            motivo = "desistiu"
        else:
            motivo = "nada"  # an abandoned match: the notice shows nothing
        return {
            "conta": True,
            "valor": valor,
            "partida": pagos.get("partida", 0),
            "titulo": pagos.get("titulo", 0),
            "motivo": motivo,
            "venceu": bool(linha["venceu"]),
            "online": bool(linha["online"]),
            "paga": list(ingressos.PAGA.get(jogo, ())),
            "hoje": hoje,
            "do_dia": do_dia,
            "teto_do_dia": ingressos.TETO_JOGOS_DO_DIA,
            "saldo": saldo,
        }

    def extrato(self, conta_id: int, limite: int = 5) -> list[dict]:
        """The last gains and expenses, the latest first, in words."""
        with closing(self._connect()) as db:
            linhas = db.execute(
                "SELECT motivo, ref, valor, quando FROM conta_ingressos WHERE conta_id = ?"
                " ORDER BY id DESC LIMIT ?",
                (conta_id, limite),
            ).fetchall()
        nomes = JOGOS | {jogo: solo[0] for jogo, solo in SOLO.items()}
        itens = []
        for linha in linhas:
            nome = nomes.get(linha["ref"].partition("/")[0], "")
            texto = {
                "boas-vindas": "Boas-vindas",
                "titulo": f"Título no {nome}",
                "caixa": nome_da_caixa(linha["ref"]),
                "repetida": nome_da_repetida(linha["ref"]),
                "idolo-fora": "Ídolo que saiu da loja",
            }
            itens.append(
                {
                    "texto": texto.get(linha["motivo"], nome),
                    "valor": linha["valor"],
                    "quando": datetime.fromisoformat(linha["quando"]),
                }
            )
        return itens

    def solos(self, conta_id: int) -> list[dict]:
        """The solo games played: how many, and the wins by their name."""
        with closing(self._connect()) as db:
            linhas = db.execute(
                "SELECT jogo, count(*) AS jogados, sum(venceu) AS feitos FROM conta_partidas"
                " WHERE conta_id = ? GROUP BY jogo",
                (conta_id,),
            ).fetchall()
        feitos = {linha["jogo"]: (linha["jogados"], linha["feitos"]) for linha in linhas}
        solos = []
        for jogo, (nome, um, varios) in SOLO.items():
            if jogo in feitos:
                jogados, n = feitos[jogo]
                resultado = f"{n} {um if n == 1 else varios}"
                solos.append({"nome": nome, "jogados": jogados, "feitos": resultado})
        return solos

    def _somar(
        self,
        db: sqlite3.Connection,
        jogo: str,
        sumula: dict,
        contas: dict[int, int],
        quando: str,
        pagar: datetime | None = None,  # the inherited history pays nothing
    ) -> int:
        novas = 0
        for p in participacoes(sumula, contas):
            if p.lugar not in contas:
                continue
            nova = db.execute(  # nothing for an account deleted during the match
                "INSERT OR IGNORE INTO conta_partidas"
                " SELECT id, ?, ?, ?, ?, ?, ?, ?, ? FROM contas WHERE id = ?",
                (
                    jogo,
                    sumula["id"],
                    p.lugar,
                    quando,
                    p.venceu,
                    p.online,
                    p.titulo,
                    p.torneio,
                    contas[p.lugar],
                ),
            ).rowcount
            if nova and pagar and _paga(sumula, p):
                ingressos.pagar_partida(
                    db,
                    contas[p.lugar],
                    jogo,
                    sumula["id"],
                    pagar,
                    online=p.online,
                    venceu=p.venceu and not sumula.get("wo"),
                    titulo=p.titulo,
                    torneio=p.torneio,
                )
            novas += nova
        return novas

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

    def titulos(self, conta_id: int) -> dict[str, list[dict]]:
        """The titles by game, the latest first: the súmula's id and when."""
        with closing(self._connect()) as db:
            linhas = db.execute(
                "SELECT jogo, partida, quando, torneio FROM conta_partidas"
                " WHERE conta_id = ? AND titulo ORDER BY quando DESC, rowid DESC",
                (conta_id,),
            ).fetchall()
        por_jogo: dict[str, list[dict]] = {jogo: [] for jogo in DAO_TITULO}
        for linha in linhas:
            pagina, id_ = ("t", linha["partida"].removesuffix("-t"))
            if not linha["torneio"]:
                pagina, id_ = "s", linha["partida"]
            por_jogo[linha["jogo"]].append(
                {
                    "link": f"/jogos/{linha['jogo']}/{pagina}/{id_}",
                    "quando": datetime.fromisoformat(linha["quando"]),
                }
            )
        return por_jogo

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
        own one counts always, for nobody else could use it since. (After a rename that is not so:
        run this before one.) A match another account has stays with it.
        """
        proprio = chave_apelido(conta.apelido)
        # an emoji nickname has an empty key, everyone's: it is nobody's to inherit
        chaves = {chave_apelido(a) for a in antigos} - {""} | {proprio}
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
                    sumula = {**json.loads(dados), "id": id_}
                    dela = {
                        i: conta.id
                        for i, j in enumerate(lugares(sumula))
                        if (chave := chave_apelido(j["apelido"])) in chaves
                        and not j.get("bot")
                        and (chave == proprio or quando < criada_em)
                    }
                    if novas := self._somar(db, jogo, sumula, dela, quando):
                        contagem[jogo] = contagem.get(jogo, 0) + novas
            if gravar:
                db.commit()
            else:
                db.rollback()
        return contagem
