"""The games' accounts (docs/features/contas.md): accounts, e-mailed codes and sessions, in the
site's SQLite.

Nothing secret is kept in the clear: scrypt for the password, sha256 for the codes and the session
tokens. A code belongs to the request (`pedido`, a random id in the person's own form) that asked
for it, so asking in someone else's name never touches their request.
"""

import hashlib
import hmac
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from geral.games.prancheta.tipos import normalizar
from geral.games.sala_de_dois import validar_apelido
from geral.games.salas import ErroSala
from geral.web.store import normalize

SENHA_MIN, SENHA_MAX = 8, 128
SCRYPT = {"n": 2**14, "r": 8, "p": 5}  # OWASP's 16 MB setting
CODIGO_VALE = timedelta(minutes=15)
TENTATIVAS = 5
SESSAO_VALE = timedelta(days=90)
RENOVA = timedelta(days=1)  # a session in use is pushed forward at most this often
GUARDA_PEDIDO = timedelta(days=1)  # the daily cap counts them; then they are deleted
# Codes e-mailed per day: the Resend quota is the newsletters' too. The last ones are kept for who
# forgot the password: a busy day of sign-ups must not lock anyone out.
CODIGOS_POR_DIA, CADASTROS_POR_DIA = 30, 20
ESPERA_DB = 1.0  # seconds to wait for a locked SQLite, as in the rooms (salas.py)
# Letters that look like Latin ones: "Ana" with a Cyrillic "A" would pass for the real one.
PARECIDAS = str.maketrans("авекмнорстухіјѕαβεζηικμνορτυχı", "abekmhopctyxijsabezhikmnoptyxi")

CODIGO_RUIM = "Código errado ou vencido. Confira o e-mail ou peça outro."
MOTIVOS = {
    "nickname must have 2 to 16 characters": "O apelido precisa ter de 2 a 16 letras.",
    "nickname not allowed": "Esse apelido não pode. Escolha outro.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS contas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    apelido TEXT NOT NULL,
    apelido_chave TEXT NOT NULL UNIQUE,
    criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conta_codigos (
    pedido TEXT PRIMARY KEY,
    finalidade TEXT NOT NULL CHECK (finalidade IN ('criar', 'senha', 'ja_tem')),
    email TEXT NOT NULL,
    codigo_hash TEXT NOT NULL,
    senha_hash TEXT,
    apelido TEXT,
    criado_em TEXT NOT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0,
    usado INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS conta_sessoes (
    token_hash TEXT PRIMARY KEY,
    conta_id INTEGER NOT NULL REFERENCES contas (id) ON DELETE CASCADE,
    renovada_em TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Conta:
    id: int
    email: str
    apelido: str


class ErroConta(Exception):
    """A refused form: the field to blame and what to tell the person."""

    def __init__(self, campo: str, texto: str) -> None:
        super().__init__(texto)
        self.campo = campo
        self.texto = texto


class TetoDoDia(Exception):
    """No more codes go out today."""


def chave_apelido(apelido: str) -> str:
    """What makes two nicknames the same: no case, accents, punctuation, spaces or look-alikes."""
    return normalizar(apelido.lower().translate(PARECIDAS)).replace(" ", "")


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def _hash_senha(senha: str, sal: bytes | None = None) -> str:
    sal = sal or secrets.token_bytes(16)
    return f"{sal.hex()}${hashlib.scrypt(senha.encode(), salt=sal, **SCRYPT).hex()}"


def _confere(senha: str, guardado: str) -> bool:
    sal = bytes.fromhex(guardado.partition("$")[0])
    return hmac.compare_digest(_hash_senha(senha, sal), guardado)


def _validar_senha(senha: str) -> None:
    if not SENHA_MIN <= len(senha) <= SENHA_MAX:
        raise ErroConta("senha", f"A senha precisa ter de {SENHA_MIN} a {SENHA_MAX} caracteres.")


def _validar_apelido(apelido: str) -> str:
    try:
        apelido = validar_apelido(apelido, [])
    except ErroSala as erro:
        raise ErroConta("apelido", MOTIVOS[erro.motivo]) from erro
    if not chave_apelido(apelido):  # its key would be the same for every emoji nickname
        raise ErroConta("apelido", "O apelido precisa ter pelo menos uma letra ou número.")
    return apelido


def _apelido_ocupado() -> ErroConta:
    return ErroConta("apelido", "Esse apelido já é de outra conta. Escolha outro.")


class ContaStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """One write transaction: two sign-ups at once take turns."""
        with closing(sqlite3.connect(self.path, timeout=ESPERA_DB, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")

    def _um(self, sql: str, *args: object) -> sqlite3.Row | None:
        with closing(sqlite3.connect(self.path, timeout=ESPERA_DB)) as db:
            db.row_factory = sqlite3.Row
            return db.execute(sql, args).fetchone()

    # --- contas ---

    def autenticar(self, email: str, senha: str) -> Conta | None:
        if len(senha) > SENHA_MAX:  # nobody's: do not hash a book
            return None
        linha = self._um("SELECT * FROM contas WHERE email = ?", normalize(email))
        if linha is None:
            _hash_senha(senha)  # the same time as a wrong password: no hint of who has an account
            return None
        return _conta(linha) if _confere(senha, linha["senha_hash"]) else None

    def dono_do_apelido(self, apelido: str) -> int | None:
        chave = chave_apelido(apelido)
        linha = self._um("SELECT id FROM contas WHERE apelido_chave = ?", chave) if chave else None
        return linha["id"] if linha else None

    def do_apelido(self, apelido: str) -> Conta | None:
        linha = self._um("SELECT * FROM contas WHERE apelido_chave = ?", chave_apelido(apelido))
        return _conta(linha) if linha else None

    def _senha_certa(self, conta_id: int, senha: str) -> bool:
        if len(senha) > SENHA_MAX:
            return False
        linha = self._um("SELECT senha_hash FROM contas WHERE id = ?", conta_id)
        return linha is not None and _confere(senha, linha["senha_hash"])

    def trocar_senha(self, conta_id: int, atual: str, nova: str) -> bool:
        """False for a wrong current password; else every session is closed."""
        _validar_senha(nova)
        if not self._senha_certa(conta_id, atual):
            return False
        novo_hash = _hash_senha(nova)
        with self._db() as db:
            db.execute("UPDATE contas SET senha_hash = ? WHERE id = ?", (novo_hash, conta_id))
            db.execute("DELETE FROM conta_sessoes WHERE conta_id = ?", (conta_id,))
        return True

    def trocar_apelido(self, conta_id: int, apelido: str) -> None:
        apelido = _validar_apelido(apelido)
        try:
            with self._db() as db:
                db.execute(
                    "UPDATE contas SET apelido = ?, apelido_chave = ? WHERE id = ?",
                    (apelido, chave_apelido(apelido), conta_id),
                )
        except sqlite3.IntegrityError as erro:
            raise _apelido_ocupado() from erro

    def apagar(self, conta_id: int, senha: str) -> bool:
        if not self._senha_certa(conta_id, senha):
            return False
        with self._db() as db:
            db.execute(
                # the row stays, empty, for the day's count
                "UPDATE conta_codigos SET email = '', senha_hash = NULL, apelido = NULL, usado = 1"
                " WHERE email = (SELECT email FROM contas WHERE id = ?)",
                (conta_id,),
            )
            db.execute("DELETE FROM contas WHERE id = ?", (conta_id,))  # and its sessions
        return True

    # --- códigos ---

    def validar(self, senha: str, apelido: str) -> str:
        """The nickname as it will be kept, or ErroConta: checked before an e-mail is spent."""
        _validar_senha(senha)
        apelido = _validar_apelido(apelido)
        if self.dono_do_apelido(apelido) is not None:
            raise _apelido_ocupado()
        return apelido

    def pedir_conta(
        self, email: str, senha: str, apelido: str, now: datetime
    ) -> tuple[str, str | None]:
        """(request, code to e-mail); no code when the e-mail has an account: tell its owner."""
        apelido = self.validar(senha, apelido)
        email = normalize(email)
        senha_hash = _hash_senha(senha)
        if self._um("SELECT 1 FROM contas WHERE email = ?", email):
            return self._pedido("ja_tem", email, now)[0], None
        return self._pedido("criar", email, now, senha_hash, apelido)

    def pedir_senha(self, email: str, now: datetime) -> tuple[str, str | None]:
        """(request, code to e-mail); without an account, a request no code will ever open."""
        email = normalize(email)
        if self._um("SELECT 1 FROM contas WHERE email = ?", email) is None:
            return secrets.token_urlsafe(16), None
        return self._pedido("senha", email, now)

    def _pedido(
        self,
        finalidade: str,
        email: str,
        now: datetime,
        senha_hash: str | None = None,
        apelido: str | None = None,
    ) -> tuple[str, str]:
        pedido, codigo = secrets.token_urlsafe(16), f"{secrets.randbelow(1_000_000):06d}"
        self.limpar(now)
        with self._db() as db:
            if not self._cabe(db, finalidade, now):  # counted in the transaction that adds one
                raise TetoDoDia
            db.execute(
                "INSERT INTO conta_codigos (pedido, finalidade, email, codigo_hash, senha_hash,"
                " apelido, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    pedido,
                    finalidade,
                    email,
                    _resumo(f"{pedido}|{codigo}"),
                    senha_hash,
                    apelido,
                    now.isoformat(),
                ),
            )
        return pedido, codigo

    def esquecer_pedido(self, pedido: str) -> None:
        """Its e-mail did not go out: it does not count for the day."""
        with self._db() as db:
            db.execute("DELETE FROM conta_codigos WHERE pedido = ?", (pedido,))

    def limpar(self, now: datetime) -> None:
        """Old requests carry an e-mail and a password's hash: they do not outlive the day."""
        with self._db() as db:
            db.execute(
                "DELETE FROM conta_codigos WHERE criado_em < ?",
                ((now - GUARDA_PEDIDO).isoformat(),),
            )

    def pedidos_do_dia(self, now: datetime) -> int:
        with closing(sqlite3.connect(self.path, timeout=ESPERA_DB)) as db:
            return self._contar(db, now)

    def cabe(self, finalidade: str, now: datetime) -> bool:
        """Room for one more code today (`_pedido` has the last word)."""
        with closing(sqlite3.connect(self.path, timeout=ESPERA_DB)) as db:
            return self._cabe(db, finalidade, now)

    def _cabe(self, db: sqlite3.Connection, finalidade: str, now: datetime) -> bool:
        teto = CODIGOS_POR_DIA if finalidade == "senha" else CADASTROS_POR_DIA
        return self._contar(db, now) < teto

    def _contar(self, db: sqlite3.Connection, now: datetime) -> int:
        return db.execute(
            "SELECT count(*) FROM conta_codigos WHERE criado_em >= ?",
            ((now - GUARDA_PEDIDO).isoformat(),),
        ).fetchone()[0]

    def do_pedido(self, pedido: str) -> tuple[str, str]:
        """The (e-mail, nickname) typed in a sign-up, for its own screens."""
        linha = self._um(
            "SELECT email, apelido FROM conta_codigos WHERE pedido = ? AND finalidade != 'senha'",
            pedido,
        )
        return (linha["email"], linha["apelido"] or "") if linha else ("", "")

    def _conferir(self, pedido: str, codigo: str, finalidade: str, now: datetime) -> sqlite3.Row:
        """The request a right code opens (not spent yet); each try counts, right or wrong."""
        with self._db() as db:
            linha = db.execute(
                "UPDATE conta_codigos SET tentativas = tentativas + 1 WHERE pedido = ?"
                " AND finalidade = ? AND usado = 0 AND tentativas < ? AND criado_em > ?"
                " RETURNING *",
                (pedido, finalidade, TENTATIVAS, (now - CODIGO_VALE).isoformat()),
            ).fetchone()
        certo = linha and hmac.compare_digest(
            linha["codigo_hash"], _resumo(f"{pedido}|{codigo.strip()}")
        )
        if not certo:
            raise ErroConta("codigo", CODIGO_RUIM)
        return linha

    def _gastar(self, db: sqlite3.Connection, pedido: str) -> None:
        gasto = db.execute(
            "UPDATE conta_codigos SET usado = 1, senha_hash = NULL WHERE pedido = ? AND usado = 0",
            (pedido,),
        )
        if not gasto.rowcount:  # the same form sent twice at once
            raise ErroConta("codigo", CODIGO_RUIM)

    def confirmar_conta(self, pedido: str, codigo: str, now: datetime) -> Conta:
        linha = self._conferir(pedido, codigo, "criar", now)
        email, apelido = linha["email"], linha["apelido"]
        with self._db() as db:
            if db.execute("SELECT 1 FROM contas WHERE email = ?", (email,)).fetchone():
                raise ErroConta("email", "Esse e-mail já tem conta. É só entrar.")
            chave = chave_apelido(apelido)
            if db.execute("SELECT 1 FROM contas WHERE apelido_chave = ?", (chave,)).fetchone():
                raise _apelido_ocupado()
            self._gastar(db, pedido)
            nova = db.execute(
                "INSERT INTO contas (email, senha_hash, apelido, apelido_chave, criada_em)"
                " VALUES (?, ?, ?, ?, ?)",
                (email, linha["senha_hash"], apelido, chave, now.isoformat()),
            )
        return Conta(nova.lastrowid, email, apelido)

    def trocar_com_codigo(self, pedido: str, codigo: str, nova: str, now: datetime) -> Conta:
        """The forgotten password: the new one, and every session closed."""
        _validar_senha(nova)
        linha = self._conferir(pedido, codigo, "senha", now)
        novo_hash = _hash_senha(nova)
        with self._db() as db:
            self._gastar(db, pedido)
            conta = db.execute(
                "UPDATE contas SET senha_hash = ? WHERE email = ? RETURNING *",
                (novo_hash, linha["email"]),
            ).fetchone()
            if conta is None:  # deleted in the meantime
                raise ErroConta("codigo", CODIGO_RUIM)
            db.execute("DELETE FROM conta_sessoes WHERE conta_id = ?", (conta["id"],))
        return _conta(conta)

    # --- sessões ---

    def abrir_sessao(self, conta_id: int, now: datetime) -> str:
        token = secrets.token_urlsafe(32)
        with self._db() as db:
            db.execute(
                "DELETE FROM conta_sessoes WHERE renovada_em <= ?",
                ((now - SESSAO_VALE).isoformat(),),
            )
            db.execute(
                "INSERT INTO conta_sessoes VALUES (?, ?, ?)",
                (_resumo(token), conta_id, now.isoformat()),
            )
        return token

    def sessao(self, token: str, now: datetime) -> tuple[Conta, bool] | None:
        """The signed-in account, and whether it is time to renew the session."""
        linha = self._um(
            "SELECT contas.*, renovada_em FROM conta_sessoes JOIN contas ON contas.id = conta_id"
            " WHERE token_hash = ? AND renovada_em > ?",
            _resumo(token),
            (now - SESSAO_VALE).isoformat(),
        )
        if linha is None:
            return None
        return _conta(linha), now - datetime.fromisoformat(linha["renovada_em"]) >= RENOVA

    def renovar_sessao(self, token: str, now: datetime) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE conta_sessoes SET renovada_em = ? WHERE token_hash = ?",
                (now.isoformat(), _resumo(token)),
            )

    def fechar_sessao(self, token: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM conta_sessoes WHERE token_hash = ?", (_resumo(token),))


def _conta(linha: sqlite3.Row) -> Conta:
    return Conta(linha["id"], linha["email"], linha["apelido"])
