"""The rooms hub of the Geral's online games: rooms in memory, the API routes, the live events.

Born as the Mano a Mano's hub (and the same design as the Prancheta's, `geral.web.prancheta`): one
process holds every open room in a dict; the routes are `async def` and every touch of a room is
synchronous, so actions, connections and the loop never interleave on the same room. Each events
connection has its own queue; the hub only routes `para`, the privacy is decided in the room. A
game subclasses `Hub` with its own room (`SalaDeJogo`), creation body, actions and súmulas table.
"""

import asyncio
import json
import logging
import random
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, Protocol

from fastapi import APIRouter, Body, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from geral.games.estilos import Escolha, pode_usar
from geral.games.idolos import VAGAS
from geral.games.salas import ErroSala, Evento, espectador
from geral.games.uniformes import DE_HOJE
from geral.web.partidas import lugares
from geral.web.sse import SEM_TOKEN, Fluxo, sse
from geral.web.team_requests import network

if TYPE_CHECKING:
    from geral.web.app import RateLimiter
    from geral.web.partidas import PartidaStore

logger = logging.getLogger(__name__)

ALFABETO = "abcdefghijklmnopqrstuvwxyz234567"  # base32, lowercase: the room's short link
TAMANHO_ID = 6
FILA_MAX = 500  # events waiting for one connection; past that the client is gone: drop it
PING = 15.0  # seconds between keep-alive comments on an idle events stream
INTERVALO = 0.25  # seconds between two steps of the loop: the exit window is 600 ms
# a room with no events connection for this long is closed: time for a reload to come back,
# and past the 30 s W.O. of a match in progress
ABANDONO = timedelta(seconds=45)
DURACAO_MAX = timedelta(hours=3)  # and any room this old
ESPERA_DB = 1.0  # seconds to wait for a locked SQLite: these calls run on the event loop


def _schema(tabela: str) -> str:
    return f"""
CREATE TABLE IF NOT EXISTS {tabela} (
    id TEXT PRIMARY KEY,
    sala TEXT NOT NULL,
    criada_em TEXT NOT NULL,
    encerrada_em TEXT NOT NULL,
    dados TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS {tabela}_sala ON {tabela} (sala);
"""


class Entrada(BaseModel):
    """Joining a room, in any game: a nickname and a club (with the team selection, only where
    its cursor starts: optional)."""

    apelido: str = Field(max_length=64)
    time: str | None = Field(default=None, max_length=16)


class Assistir(BaseModel):
    """A seat in the stands (docs/features/espectador.md): only a nickname."""

    apelido: str = Field(max_length=64)


class AcaoAceitarEspectador(BaseModel):
    """Either player of a public room lets a spectator in."""

    token: str = Field(max_length=64)
    tipo: Literal["aceitar_espectador"]
    espectador: int


class AcaoRecusarEspectador(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["recusar_espectador"]
    espectador: int


class AcaoAceitar(BaseModel):
    """The host of a private room lets the request waiting in (`SalaDeDois`)."""

    token: str = Field(max_length=64)
    tipo: Literal["aceitar"]


class AcaoRecusar(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["recusar"]


class AcaoCursor(BaseModel):
    """The team selection (`SalaDeDois`): the cursor moves, live for the other."""

    token: str = Field(max_length=64)
    tipo: Literal["cursor"]
    time: str = Field(max_length=16)


class AcaoTime(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["time"]
    time: str | None = Field(max_length=16)  # None unlocks


class AcaoUniforme(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["uniforme"]
    uniforme: str = Field(max_length=40)  # a historical one only by who has it (`Hub.colecao`)
    do_bot: bool = False  # the bot's kit, picked by who plays against it


class AcaoIdolos(BaseModel):
    """Who takes the player's turns, in order (only the look), by who has them (`Hub.colecao`)."""

    token: str = Field(max_length=64)
    tipo: Literal["idolos"]
    ordem: list[Annotated[str, Field(max_length=40)]] = Field(max_length=VAGAS)


class AcaoEstilos(BaseModel):
    """The idols who play, each in a style: the account's or the week's (games/estilos.py)."""

    token: str = Field(max_length=64)
    tipo: Literal["estilos"]
    idolos: list[Escolha] = Field(max_length=VAGAS)


class AcaoPronto(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["pronto"]


class AcaoChat(BaseModel):
    """The room's chat, in every online game: the room trims it and allows 200 characters."""

    token: str = Field(max_length=64)
    tipo: Literal["chat"]
    texto: str = Field(max_length=1000)


class SalaDeJogo(Protocol):
    """What a game's room offers the hub (the Mano a Mano's `Sala` is the reference)."""

    id: str
    criada_em: datetime
    partida_desde: datetime  # the current match's start, for its súmula
    encerrada: bool
    publica: bool  # joined at once (`entrar`); a private room's link asks the host (`pedir`)

    def entrar(
        self, apelido: str, agora: datetime, time: str | None
    ) -> tuple[int, str, list[Evento]]: ...
    def pedir(
        self, apelido: str, agora: datetime, time: str | None
    ) -> tuple[int, str, list[Evento]]: ...
    def assistir(self, apelido: str, agora: datetime) -> tuple[int, str, list[Evento]]: ...
    def na_lista(self) -> dict | None: ...  # {"anfitriao", "time", ...} while open to anyone
    def jogador(self, token: str) -> int: ...  # ErroSala for a bad token
    def cheia(self) -> bool: ...
    def esta(self, jogador: int) -> bool: ...
    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]: ...
    def conectou(self, jogador: int, agora: datetime) -> list[Evento]: ...
    def desconectou(self, jogador: int, agora: datetime) -> list[Evento]: ...
    def avancar(self, agora: datetime) -> list[Evento]: ...
    def encerrar(self, agora: datetime) -> list[Evento]: ...
    def foto(self, jogador: int, agora: datetime) -> dict: ...


def contar(
    partidas: "PartidaStore | None",
    jogo: str,
    sumula: dict,
    contas: dict[Any, int],
    campo: str,
    agora: datetime,
) -> None:
    """A finished match in the numbers of the accounts that played it; never breaks the room.

    `campo` is what `contas` knows people by, in each of the súmula's players."""
    if partidas is None or not contas:
        return
    try:
        de_quem = {
            i: contas[j[campo]]
            for i, j in enumerate(lugares(sumula))
            if j[campo] in contas and not j.get("bot")
        }
        partidas.registrar(jogo, sumula, de_quem, agora)
    except Exception:
        logger.exception("%s %s: counting the match failed", jogo, sumula["id"])


# --- hub ---


@dataclass(eq=False)
class _Conexao:
    jogador: int
    fila: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=FILA_MAX))
    fechada: bool = False  # no longer counts as a connection of the room
    derrubada: bool = False  # its client stopped reading: send it nothing more


@dataclass(eq=False)
class _SalaViva:
    sala: "SalaDeJogo"
    vazia_desde: datetime  # since when no player is connected (counts only while that is so)
    conexoes: list[_Conexao] = field(default_factory=list)
    contas: dict[str, int] = field(default_factory=dict)  # nickname -> account, who is signed in


def anotar_conta[C](contas: dict[C, int], request: Request, quem: C) -> None:
    """Someone took a place: their account, if signed in (`Contas.apelido_livre` found it out)."""
    conta = getattr(request.state, "conta", None)
    if conta is None:
        contas.pop(quem, None)  # it may have been someone's who left
    else:
        contas[quem] = conta.id


def _erro(status: int, motivo: str) -> JSONResponse:
    return JSONResponse({"erro": motivo}, status_code=status)


class Hub:
    """One game's rooms: in memory, its API under `prefixo`, its súmulas in `tabela`.

    A game subclasses it and builds its room in `_nova_sala` from the creation body (`nova`);
    `acao` is the union of the actions its room takes (a Pydantic discriminated union).
    """

    def __init__(
        self,
        db_path: str | Path,
        now: Callable[[], datetime],
        limite_salas: "RateLimiter",
        sleep: Callable[[float], Awaitable[None]],
        rng: random.Random,
        *,
        nome: str,
        prefixo: str,
        tabela: str,
        nova: type[BaseModel],
        acao: Any,
        titulo: str = "",
        jogo: str = "",
        pagina: str = "s",
    ) -> None:
        self.nome = nome  # in the logs
        self.titulo = titulo or nome  # in the open rooms list
        # the game's slug (/jogos/<jogo>) and its rooms' page (/jogos/<jogo>/<pagina>/<id>)
        self.jogo = jogo or prefixo.rstrip("/").rsplit("/", 1)[-1]
        self.pagina = pagina
        self.db_path = Path(db_path)
        self._tabela = tabela
        self._nova = nova
        self._acao = acao
        self._now = now
        self._limite = limite_salas
        self._sleep = sleep
        self._rng = rng
        self._salas: dict[str, _SalaViva] = {}
        self.partidas: PartidaStore | None = None  # the accounts' matches, set by the app
        # the historical kits and idols of who asks, set by the app too; without accounts, none
        self.colecao: Callable[[Request], set[str]] = lambda _request: set()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.executescript(_schema(tabela))
        logging.getLogger("uvicorn.access").addFilter(SEM_TOKEN)  # the same one: added once
        self.router = APIRouter(prefix=prefixo)
        self._rotas()

    # --- leitura ---

    def viva(self, sala_id: str) -> bool:
        viva = self._salas.get(sala_id)
        return viva is not None and not viva.sala.encerrada

    def publica(self, sala_id: str) -> bool:
        """A live room listed among the open rooms (its page says so)."""
        viva = self._salas.get(sala_id)
        return viva is not None and viva.sala.publica

    def cheia(self, sala_id: str) -> bool:
        """A live room with no seat left (two players, or one and the bot)."""
        viva = self._salas.get(sala_id)
        return viva is not None and viva.sala.cheia()

    def abertas(self, agora: datetime) -> list[dict]:
        """The public rooms waiting for someone, newest first (`listar`)."""
        salas = (v.sala for v in self._salas.values())
        return listar(self.jogo, self.titulo, salas, agora, self.pagina)

    def sumula(self, id_: str) -> dict | None:
        """A match's súmula by its own id, or a room's last one by the room's id; else None."""
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db:
            linha = db.execute(
                f"SELECT dados FROM {self._tabela} WHERE id = ? OR sala = ?"  # noqa: S608 (our own name)
                " ORDER BY encerrada_em DESC, rowid DESC LIMIT 1",
                (id_, id_),
            ).fetchone()
        return json.loads(linha[0]) if linha else None

    def campeoes(self, limite: int = 10) -> dict[str, list[dict]]:
        """The titles (`_titulos`) by nickname (case ignored, shown as last written) and by club,
        most first (the latest breaks ties); from the súmulas, bots left out."""
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db:
            linhas = self._titulos(db)
        donos = self.partidas.donos_dos_titulos(self.jogo) if self.partidas else {}
        apelidos: dict[str, dict] = {}
        times: dict[str, dict] = {}
        for ordem, (partida, apelido, time, time_nome) in enumerate(linhas):
            conta = {"conta": True} if partida in donos else {}  # it has a page (/jogador/...)
            apelido = donos.get(partida, apelido)  # an account's title follows its nickname
            if apelido is None:
                continue
            for chave, mostra, placar in (
                (apelido.casefold(), {"apelido": apelido, **conta}, apelidos),
                (time, {"time": time, "nome": time_nome}, times),
            ):
                if chave is None:  # a game without a club to count
                    continue
                antes = placar.get(chave, {"titulos": 0})
                placar[chave] = {**mostra, "titulos": antes["titulos"] + 1, "ultimo": ordem}

        def ranking(placar: dict[str, dict]) -> list[dict]:
            itens = sorted(placar.values(), key=lambda c: (-c["titulos"], -c["ultimo"]))
            return [{k: v for k, v in c.items() if k != "ultimo"} for c in itens[:limite]]

        return {"apelidos": ranking(apelidos), "times": ranking(times)}

    def _titulos(self, db: sqlite3.Connection) -> list[tuple]:
        """(súmula, nickname, club, its name) of each tournament won by a person, oldest first."""
        return db.execute(
            "SELECT id, json_extract(dados, '$.campeao.apelido'),"
            " json_extract(dados, '$.campeao.time'), json_extract(dados, '$.campeao.time_nome')"
            f" FROM {self._tabela}"  # noqa: S608 (our own name)
            " WHERE json_extract(dados, '$.tipo') = 'torneio'"
            " AND json_extract(dados, '$.campeao.bot') = 0 ORDER BY encerrada_em",
        ).fetchall()

    def _gravar(self, sala: SalaDeJogo, encerrada_em: datetime, dados: dict) -> None:
        """Keeps a súmula; the first copy stays (the end is written once, whatever calls it)."""
        with closing(sqlite3.connect(self.db_path, timeout=ESPERA_DB)) as db, db:
            db.execute(
                f"INSERT OR IGNORE INTO {self._tabela} (id, sala, criada_em, encerrada_em, dados)"  # noqa: S608
                " VALUES (?, ?, ?, ?, ?)",
                (
                    dados["id"],
                    sala.id,
                    sala.partida_desde.isoformat(),
                    encerrada_em.isoformat(),
                    json.dumps(dados, ensure_ascii=False),
                ),
            )

    # --- laço ---

    async def rodar(self) -> None:
        """The lifespan's task: one step every quarter of a second, until cancelled."""
        while True:
            self.passo()
            await self._sleep(INTERVALO)

    def passo(self) -> None:
        """Moves every room's clock (deadlines, the kick, absences) and delivers what changed.

        A room nobody has been connected to for 45 seconds, or 3 hours old, is closed (a match
        in progress keeps its súmula) and leaves the memory. A room whose step fails is logged
        and leaves the memory too; the others go on.
        """
        agora = self._now()
        for viva in list(self._salas.values()):
            try:
                sem_jogador = not any(not espectador(c.jogador) for c in viva.conexoes)
                abandonada = sem_jogador and agora - viva.vazia_desde >= ABANDONO
                if abandonada or agora - viva.sala.criada_em >= DURACAO_MAX:
                    self._entregar(viva, viva.sala.encerrar(agora))
                    self._retirar(viva)
                else:
                    self._entregar(viva, viva.sala.avancar(agora))
            except Exception:
                logger.exception("%s room failed in the loop: %s", self.nome, viva.sala.id)
                try:
                    self._retirar(viva)  # out of memory first, then its streams end
                except Exception:
                    logger.exception(
                        "%s room %s: closing its streams failed", self.nome, viva.sala.id
                    )

    def _retirar(self, viva: _SalaViva) -> None:
        """Out of memory; its events streams end after what is already queued."""
        if self._salas.pop(viva.sala.id, None) is None:
            return  # already out
        for conexao in list(viva.conexoes):
            self._encerrar_fluxo(viva, conexao)

    def _encerrar_fluxo(self, viva: _SalaViva, conexao: _Conexao) -> None:
        try:
            conexao.fila.put_nowait(None)
        except asyncio.QueueFull:
            conexao.derrubada = True  # a stalled client: nothing more reaches it anyway
        self._desligar(viva, conexao)

    # --- entrega ---

    def _entregar(self, viva: _SalaViva, eventos: list[Evento]) -> None:
        caidas = []
        for evento in eventos:
            for conexao in viva.conexoes:
                if conexao in caidas:
                    continue
                if evento.para is not None and conexao.jogador != evento.para:
                    continue
                try:
                    conexao.fila.put_nowait((evento.tipo, evento.dados))
                except asyncio.QueueFull:  # a client that vanished without closing
                    conexao.derrubada = True
                    caidas.append(conexao)
        for conexao in caidas:
            logger.info("%s %s: dropping a stalled events connection", self.nome, viva.sala.id)
            self._desligar(viva, conexao)
        for conexao in [c for c in viva.conexoes if not viva.sala.esta(c.jogador)]:
            self._encerrar_fluxo(viva, conexao)  # left: the last word was sent
        sala = viva.sala
        for evento in eventos:
            if evento.tipo == "fim":
                try:
                    self._gravar(sala, self._now(), evento.dados["sumula"])
                except Exception:
                    logger.exception("%s room %s: saving the súmula failed", self.nome, sala.id)
                    self._retirar(viva)  # nowhere to show it: the room ends here
                    continue
                # a nickname is one person's in the súmula: seats are fixed once a match starts
                sumula = evento.dados["sumula"]
                contar(self.partidas, self.jogo, sumula, viva.contas, "apelido", self._now())
        if sala.encerrada:
            self._retirar(viva)

    def _desligar(self, viva: _SalaViva, conexao: _Conexao) -> None:
        """Takes a connection out of the room once (closed, or dropped for a full queue)."""
        if conexao.fechada:
            return
        conexao.fechada = True
        viva.conexoes.remove(conexao)
        # the stands keep no room open: only a player's last tab starts the count
        if not espectador(conexao.jogador) and all(espectador(c.jogador) for c in viva.conexoes):
            viva.vazia_desde = self._now()
        self._entregar(viva, viva.sala.desconectou(conexao.jogador, self._now()))

    def _ligar(self, viva: _SalaViva, jogador: int) -> _Conexao:
        """A new events connection: its queue starts with the photo, then what the room sends."""
        conexao = _Conexao(jogador)
        agora = self._now()
        eventos = viva.sala.conectou(jogador, agora)
        conexao.fila.put_nowait(("estado", viva.sala.foto(jogador, agora)))
        self._entregar(viva, eventos)
        viva.conexoes.append(conexao)
        return conexao

    async def _fluxo(self, conexao: _Conexao) -> AsyncIterator[str]:
        while not conexao.derrubada:
            try:
                item = await asyncio.wait_for(conexao.fila.get(), PING)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            if item is None:
                return
            yield sse(*item)

    # --- rotas ---

    def _novo_id(self) -> str:
        while True:
            sala_id = "".join(self._rng.choice(ALFABETO) for _ in range(TAMANHO_ID))
            if sala_id not in self._salas and self.sumula(sala_id) is None:
                return sala_id

    def _nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> "SalaDeJogo":
        """The game's room for a creation body; an `ErroSala` refuses it (nothing is created)."""
        raise NotImplementedError

    def _rotas(self) -> None:
        router = self.router
        Nova = self._nova  # noqa: N806 (types FastAPI reads from the signatures)
        Acao = self._acao  # noqa: N806

        @router.post("/salas", status_code=201)
        async def criar_sala(request: Request, corpo: Nova):  # type: ignore[valid-type]
            ip = request.client.host if request.client else ""
            if not self._limite.allow(network(ip), self._now()):
                return _erro(429, "too many rooms, try later")
            agora = self._now()
            try:
                sala = self._nova_sala(self._novo_id(), corpo, agora)
                jogador, token, _ = sala.entrar(corpo.apelido, agora, corpo.time)
            except ErroSala as erro:
                return _erro(erro.status, erro.motivo)
            viva = self._salas[sala.id] = _SalaViva(sala, vazia_desde=agora)
            anotar_conta(viva.contas, request, corpo.apelido.strip())
            return {"id": sala.id, "jogador": jogador, "token": token}

        @router.post("/salas/{sala_id}/entrar")
        async def entrar(request: Request, sala_id: str, corpo: Entrada):
            viva = self._salas.get(sala_id)
            if viva is None:
                return _erro(404, "room not found")
            sala = viva.sala
            chegar = sala.entrar if sala.publica else sala.pedir  # private: the host approves
            try:
                jogador, token, eventos = chegar(corpo.apelido, self._now(), corpo.time)
            except ErroSala as erro:
                return _erro(erro.status, erro.motivo)
            anotar_conta(viva.contas, request, corpo.apelido.strip())
            self._entregar(viva, eventos)
            # a room whose private link lets anyone in (`aprova_entrada = False`) has no request
            pendente = not sala.publica and getattr(sala, "aprova_entrada", True)
            return {"jogador": jogador, "token": token, "pendente": pendente}

        @router.post("/salas/{sala_id}/assistir")
        async def assistir(sala_id: str, corpo: Assistir):
            viva = self._salas.get(sala_id)
            if viva is None:
                return _erro(404, "room not found")
            try:
                espectador_, token, eventos = viva.sala.assistir(corpo.apelido, self._now())
            except ErroSala as erro:
                return _erro(erro.status, erro.motivo)
            self._entregar(viva, eventos)
            return {"espectador": espectador_, "token": token, "pendente": viva.sala.publica}

        @router.post("/salas/{sala_id}/acao", status_code=204)
        async def agir(request: Request, sala_id: str, corpo: Annotated[Acao, Body()]):  # type: ignore[valid-type]
            viva = self._salas.get(sala_id)
            if viva is None:
                return _erro(404, "room not found")
            if (
                isinstance(corpo, AcaoUniforme)
                and corpo.uniforme not in DE_HOJE
                # in a thread: a slow database must not stop the live rooms' loop
                and corpo.uniforme not in await run_in_threadpool(self.colecao, request)
            ):
                return _erro(422, "not your kit")
            if (
                isinstance(corpo, AcaoIdolos)
                and corpo.ordem
                and not set(corpo.ordem) <= await run_in_threadpool(self.colecao, request)
            ):
                return _erro(422, "not your idol")
            if isinstance(corpo, AcaoEstilos):
                minha = await run_in_threadpool(self.colecao, request)
                ids = {i.id for i in corpo.idolos}
                if len(ids) < len(corpo.idolos) or not all(
                    pode_usar(i.id, i.estilo, minha, self._now()) for i in corpo.idolos
                ):
                    return _erro(422, "not your idol")
            try:
                jogador = viva.sala.jogador(corpo.token)
                eventos = viva.sala.agir(jogador, corpo.model_dump(exclude={"token"}), self._now())
            except ErroSala as erro:
                return _erro(erro.status, erro.motivo)
            self._entregar(viva, eventos)
            return Response(status_code=204)

        @router.get("/salas/{sala_id}/eventos")
        async def eventos(sala_id: str, token: str = ""):
            viva = self._salas.get(sala_id)
            if viva is None:
                return _erro(404, "room not found")
            try:
                jogador = viva.sala.jogador(token)
            except ErroSala as erro:
                return _erro(erro.status, erro.motivo)
            conexao = self._ligar(viva, jogador)
            return Fluxo(
                self._fluxo(conexao),
                ao_fechar=lambda: self._desligar(viva, conexao),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )


# --- salas abertas ---

ABERTAS_MAX = 30  # per game: the list is a doorway, not a directory


class TemSalasAbertas(Protocol):
    """Any hub whose public rooms show in the open rooms list (Prancheta, Mano, Garrincha...)."""

    def abertas(self, agora: datetime) -> list[dict]: ...


def listar(
    jogo: str, titulo: str, salas: Iterable[Any], agora: datetime, pagina: str = "s"
) -> list[dict]:
    """The open rooms list's items for one game's rooms (each one's `na_lista()`, whose extra
    keys, such as the tournament's `tipo` and `inscritos`, go along)."""
    itens = []
    for sala in salas:
        mostra = sala.na_lista()
        if mostra is not None:
            itens.append(
                {
                    "jogo": jogo,
                    "titulo": titulo,
                    "id": sala.id,
                    "link": f"/jogos/{jogo}/{pagina}/{sala.id}"
                    + ("?assistir" if mostra.get("assistir") else ""),
                    "time": None,
                    **mostra,
                    "aberta_ha": int((agora - sala.criada_em).total_seconds()),
                }
            )
    return sorted(itens, key=lambda i: i["aberta_ha"])[:ABERTAS_MAX]


def rota_abertas(hubs: Iterable[TemSalasAbertas], now: Callable[[], datetime]) -> APIRouter:
    """`GET /api/jogos/salas-abertas[?jogo=]`: every game's public rooms waiting for someone.

    The pages poll it (no SSE): a new game, or the Mano's tournament, shows by joining `hubs`.
    """
    router = APIRouter()
    hubs = list(hubs)

    @router.get("/api/jogos/salas-abertas")
    async def salas_abertas(jogo: str = ""):
        agora = now()
        salas = [s for h in hubs for s in h.abertas(agora) if not jogo or s["jogo"] == jogo]
        return JSONResponse(
            {"salas": sorted(salas, key=lambda s: s["aberta_ha"])},
            headers={"Cache-Control": "no-store"},
        )

    return router
