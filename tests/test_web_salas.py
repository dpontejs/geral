"""The rooms hub (web/salas.py) runs any game's rooms: here a toy coin toss next to the Mano a Mano.

The toy room keeps only what a game's room must offer the hub; both hubs share the app and the
SQLite file, as the Mano a Mano and the Garrincha will.
"""

import asyncio
import random
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, Field
from sse_kit import Ouvinte, Relogio, assincrono

from geral.games.salas import ErroSala, Evento
from geral.web.app import RateLimiter
from geral.web.mano import criar_mano
from geral.web.salas import Hub, rota_abertas

API = "/api/jogos/moeda"
T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)


class Moeda:
    """Player 0 hides a side, player 1 guesses it; a right guess ends the match."""

    publica = True  # joined at once: this toy has no approval (`pedir`) nor list (`na_lista`)

    def pedir(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        raise ErroSala(409, "no requests here")

    def na_lista(self) -> dict | None:
        return None

    def __init__(self, sala_id: str, agora: datetime) -> None:
        self.id = sala_id
        self.criada_em = self.partida_desde = agora
        self.encerrada = False
        self._tokens: list[str] = []
        self._escondido: str | None = None
        self._seq = 0

    def _evento(self, tipo: str, dados: dict, para: int | None = None) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq}, para)

    def entrar(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        if self.cheia():
            raise ErroSala(409, "room is full")
        self._tokens.append(secrets.token_urlsafe(8))
        return len(self._tokens) - 1, self._tokens[-1], []

    def jogador(self, token: str) -> int:
        if token not in self._tokens:
            raise ErroSala(403, "bad token")
        return self._tokens.index(token)

    def cheia(self) -> bool:
        return len(self._tokens) == 2

    def esta(self, jogador: int) -> bool:
        return jogador < len(self._tokens)

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]:
        if self._escondido is None:
            if jogador != 0:
                raise ErroSala(409, "not your turn")
            self._escondido = acao["lado"]
            return [self._evento("escondeu", {})]
        if jogador != 1:
            raise ErroSala(409, "not your turn")
        if acao["lado"] != self._escondido:
            return [self._evento("errou", {"lado": acao["lado"]})]
        self.encerrada = True
        return [self._evento("fim", {"sumula": {"id": f"{self.id}-1", "vencedor": 1}})]

    def conectou(self, jogador: int, agora: datetime) -> list[Evento]:
        return []

    def desconectou(self, jogador: int, agora: datetime) -> list[Evento]:
        return []

    def avancar(self, agora: datetime) -> list[Evento]:
        return []

    def encerrar(self, agora: datetime) -> list[Evento]:
        self.encerrada = True
        return []

    def foto(self, jogador: int, agora: datetime) -> dict:
        return {"seq": self._seq, "jogador": jogador}


class NovaMoeda(BaseModel):
    apelido: str = Field(max_length=64)
    time: str = Field(max_length=16)


class AcaoLado(BaseModel):
    token: str = Field(max_length=64)
    tipo: Literal["lado"]
    lado: Literal["cara", "coroa"]


class HubMoeda(Hub):
    def _nova_sala(self, sala_id: str, corpo: NovaMoeda, agora: datetime) -> Moeda:
        return Moeda(sala_id, agora)


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        db = tmp_path / "geral.db"
        limite = RateLimiter(20, timedelta(hours=1))
        self.moeda = HubMoeda(
            db,
            self.relogio,
            limite,
            asyncio.sleep,
            random.Random(3),
            nome="Moeda",
            prefixo=API,
            tabela="moeda_sumulas",
            nova=NovaMoeda,
            acao=Annotated[AcaoLado, Field(discriminator="tipo")],
        )
        self.mano = criar_mano(db, self.relogio, limite, rng=random.Random(7))
        self.app = FastAPI()
        self.app.include_router(self.moeda.router)
        self.app.include_router(self.mano.router)
        self.db = db
        self.ouvintes: list[Ouvinte] = []

    async def post(self, caminho: str, **corpo) -> httpx.Response:
        transporte = httpx.ASGITransport(self.app, client=("10.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            return await c.post(caminho, json=corpo)

    async def dupla(self) -> tuple[str, dict[int, str]]:
        criada = await self.post(f"{API}/salas", apelido="Ana", time="flamengo")
        assert criada.status_code == 201, criada.text
        sala = criada.json()["id"]
        entrou = await self.post(f"{API}/salas/{sala}/entrar", apelido="Bia", time="abc")
        assert entrou.status_code == 200, entrou.text
        return sala, {0: criada.json()["token"], 1: entrou.json()["token"]}

    async def ouvir(self, sala: str, token: str) -> Ouvinte:
        ouvinte = Ouvinte(self.app, f"{API}/salas/{sala}/eventos", token)
        self.ouvintes.append(ouvinte)
        return await ouvinte.abrir()

    async def lado(self, sala: str, token: str, lado: str) -> httpx.Response:
        return await self.post(f"{API}/salas/{sala}/acao", token=token, tipo="lado", lado=lado)

    def tabela(self, nome: str) -> list[tuple]:
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute(f"SELECT id, sala FROM {nome}").fetchall()  # noqa: S608


@asynccontextmanager
async def mesa(tmp_path):
    m = Mesa(tmp_path)
    try:
        yield m
    finally:
        for ouvinte in m.ouvintes:
            ouvinte._fechou.set()
        await asyncio.gather(*(o._tarefa for o in m.ouvintes), return_exceptions=True)


@assincrono
async def test_sala_de_outro_jogo_cria_entra_e_age(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        ouvinte = await m.ouvir(sala, tokens[1])
        assert (await ouvinte.proximo())[0] == "estado"
        assert (await m.lado(sala, tokens[0], "cara")).status_code == 204
        assert (await m.lado(sala, tokens[1], "coroa")).status_code == 204
        assert [t for t, _ in [await ouvinte.proximo(), await ouvinte.proximo()]] == [
            "escondeu",
            "errou",
        ]


@assincrono
async def test_sumula_na_tabela_do_jogo(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        await m.lado(sala, tokens[0], "cara")
        await m.lado(sala, tokens[1], "cara")
        assert m.moeda.sumula(sala) == {"id": f"{sala}-1", "vencedor": 1}
        assert m.tabela("moeda_sumulas") == [(f"{sala}-1", sala)]
        assert m.tabela("mano_sumulas") == []
        assert not m.moeda.viva(sala)  # the match ended: out of memory


@assincrono
async def test_salas_de_um_hub_nao_aparecem_no_outro(tmp_path):
    async with mesa(tmp_path) as m:
        sala, _ = await m.dupla()
        outro = await m.post(f"/api/jogos/mano/salas/{sala}/entrar", apelido="Cris", time="abc")
        assert outro.status_code == 404
        assert m.moeda.viva(sala) and not m.mano.viva(sala)


@assincrono
async def test_erro_da_sala_vira_resposta(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        fora_da_vez = await m.lado(sala, tokens[1], "cara")
        assert fora_da_vez.status_code == 409
        assert fora_da_vez.json() == {"erro": "not your turn"}
        assert (await m.lado(sala, tokens[0], "lado-nenhum")).status_code == 422


@assincrono
async def test_rota_das_salas_abertas_junta_os_jogos(tmp_path):
    async with mesa(tmp_path) as m:

        class Torneio:  # anything with `abertas()` joins the list, unchanged
            def abertas(self, agora: datetime) -> list[dict]:
                return [{"jogo": "torneio", "id": "t", "aberta_ha": 999}]

        m.app.include_router(rota_abertas([m.moeda, m.mano, Torneio()], m.relogio))
        criada = await m.post(
            "/api/jogos/mano/salas", apelido="Ana", time="vasco", modo="penaltis", publica=True
        )
        await m.post("/api/jogos/mano/salas", apelido="Bia", time="abc", modo="penaltis")
        m.relogio.andar(5)
        transporte = httpx.ASGITransport(m.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            todas = (await c.get("/api/jogos/salas-abertas")).json()["salas"]
            so_mano = (await c.get("/api/jogos/salas-abertas?jogo=mano")).json()["salas"]
        assert [(s["jogo"], s["id"]) for s in todas] == [
            ("mano", criada.json()["id"]),
            ("torneio", "t"),
        ]
        assert so_mano == [
            {
                "jogo": "mano",
                "titulo": "Mano a Mano",
                "id": criada.json()["id"],
                "link": f"/jogos/mano/s/{criada.json()['id']}",
                "anfitriao": "Ana",
                "time": None,  # picked later, in the selection
                "aberta_ha": 5,
            }
        ]
