"""The Garrincha's API on the rooms hub, and the flag that keeps it off until the game is ready."""

import asyncio
import random
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import FastAPI
from sse_kit import Ouvinte, Relogio, assincrono
from webkit import make_client

from geral.games.sala_de_dois import PRAZO_ESCOLHA
from geral.web.app import RateLimiter
from geral.web.garrincha import criar_garrincha

API = "/api/jogos/garrincha"
T0 = datetime(2026, 12, 2, 22, 0, tzinfo=UTC)


class Mesa:
    def __init__(self, tmp_path, selecao: bool = False) -> None:
        self.relogio = Relogio(T0)
        self.db = tmp_path / "geral.db"
        self.hub = criar_garrincha(
            self.db,
            self.relogio,
            RateLimiter(20, timedelta(hours=1)),
            rng=random.Random(9),
            selecao=selecao,  # the turn's tests skip it: test_web_selecao walks it
        )
        self.app = FastAPI()
        self.app.include_router(self.hub.router)
        self.ouvintes: list[Ouvinte] = []

    async def post(self, caminho: str, **corpo) -> httpx.Response:
        transporte = httpx.ASGITransport(self.app, client=("10.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            return await c.post(f"{API}{caminho}", json=corpo)

    async def ouvir(self, sala: str, token: str) -> Ouvinte:
        ouvinte = Ouvinte(self.app, f"{API}/salas/{sala}/eventos", token)
        self.ouvintes.append(ouvinte)
        return await ouvinte.abrir()

    def andar(self, segundos: float) -> None:
        self.relogio.andar(segundos)
        self.hub.passo()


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
async def test_partida_contra_o_bot_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.post("/salas", apelido="Ana", time="flamengo", bot="facil")
        assert criada.status_code == 201, criada.text
        sala, token = criada.json()["id"], criada.json()["token"]
        await m.ouvir(sala, token)
        for _ in range(400):  # Ana never chooses: every deadline picks for her
            if m.hub.sumula(sala):
                break
            m.andar(PRAZO_ESCOLHA.total_seconds())
        sumula = m.hub.sumula(sala)
        assert sumula is not None and sumula["vencedor"] in (0, 1)
        assert all(p["resultado"] for p in sumula["posses"])
        with closing(sqlite3.connect(m.db)) as db:
            assert db.execute("SELECT sala FROM garrincha_sumulas").fetchall() == [(sala,)]


@assincrono
async def test_dois_jogadores_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", time="flamengo", publica=True)).json()
        sala = criada["id"]
        entrou = await m.post(f"/salas/{sala}/entrar", apelido="Bia", time="flamengo")
        tokens = [criada["token"], entrou.json()["token"]]
        ouvintes = [await m.ouvir(sala, t) for t in tokens]
        estado = (await ouvintes[0].proximo())[1]
        atacante = estado["voce"] if estado["papel"] == "atacante" else 1 - estado["voce"]
        r1 = await m.post(
            f"/salas/{sala}/acao", token=tokens[atacante], tipo="drible", drible="caneta"
        )
        r2 = await m.post(
            f"/salas/{sala}/acao", token=tokens[1 - atacante], tipo="bote", bote="esquerda"
        )
        assert r1.status_code == r2.status_code == 204
        for ouvinte in ouvintes:
            lidos = await ouvinte.ate(lambda tipo, _: tipo == "duelo")
            assert lidos[-1][1]["duelo"]["passagem"] == "estilo"


@assincrono
async def test_corpo_invalido_422(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", time="flamengo", bot="medio")).json()
        resposta = await m.post(
            f"/salas/{criada['id']}/acao", token=criada["token"], tipo="drible", drible="pedalada"
        )
        assert resposta.status_code in (409, 422)  # 409 if Ana is defending this possession
        sem_tipo = await m.post(f"/salas/{criada['id']}/acao", token=criada["token"], tipo="voar")
        assert sem_tipo.status_code == 422


def test_flag_desligada_esconde(store, mailer, clock):
    corpo = {"apelido": "Ana", "time": "flamengo", "bot": "facil"}
    desligada = make_client(store, mailer, clock, GARRINCHA=False)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    ligada = make_client(store, mailer, clock, GARRINCHA=True)
    assert ligada.post(f"{API}/salas", json=corpo).status_code == 201


@assincrono
async def test_privada_pede_ao_anfitriao_e_publica_aparece_nas_abertas(tmp_path):
    async with mesa(tmp_path) as m:
        privada = (await m.post("/salas", apelido="Ana", time="flamengo")).json()
        pediu = await m.post(f"/salas/{privada['id']}/entrar", apelido="Bia", time="abc")
        assert pediu.json()["pendente"] is True
        aceitou = await m.post(
            f"/salas/{privada['id']}/acao", token=privada["token"], tipo="aceitar"
        )
        assert aceitou.status_code == 204 and m.hub.cheia(privada["id"])
        publica = (await m.post("/salas", apelido="Cris", time="abc", publica=True)).json()
        abertas = m.hub.abertas(m.relogio())
        assert [(s["jogo"], s["id"], s["anfitriao"]) for s in abertas] == [
            ("garrincha", publica["id"], "Cris")
        ]


@assincrono
async def test_chat_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", time="flamengo", bot="facil")).json()
        ouvinte = await m.ouvir(criada["id"], criada["token"])
        sala, token = criada["id"], criada["token"]
        r = await m.post(f"/salas/{sala}/acao", token=token, tipo="chat", texto="vai")
        assert r.status_code == 204
        lidos = await ouvinte.ate(lambda tipo, _: tipo == "chat")
        assert lidos[-1][1]["texto"] == "vai"
