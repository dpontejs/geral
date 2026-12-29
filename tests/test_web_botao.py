"""The Futebol de Botão's API on the rooms hub: a duel by HTTP, the live play, the bot's thread."""

import asyncio
import json
import math
import random
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import FastAPI
from sse_kit import Ouvinte, Relogio, assincrono
from webkit import make_client

from geral.games.botao import bot
from geral.games.botao.mesa import Chute
from geral.games.botao.sala import TEMPO
from geral.games.estilos import POR_ID, da_semana
from geral.web import botao as modulo
from geral.web.app import RateLimiter
from geral.web.botao import criar_botao
from geral.web.partidas import participacoes

API = "/api/jogos/botao"
T0 = datetime(2026, 12, 28, 22, 0, tzinfo=UTC)
SEMANA = [{"id": i, "estilo": POR_ID[i]["estilos"][0]} for i in da_semana(T0)]
FRACO = {"botao": 3, "angulo": math.pi, "forca": 0.1}  # the defender, away from the ball


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        self.db = tmp_path / "geral.db"
        self.hub = criar_botao(
            self.db, self.relogio, RateLimiter(20, timedelta(hours=1)), rng=random.Random(9)
        )
        self.app = FastAPI()
        self.app.include_router(self.hub.router)
        self.ouvintes: list[Ouvinte] = []

    async def post(self, caminho: str, **corpo) -> httpx.Response:
        transporte = httpx.ASGITransport(
            self.app, client=("10.0.0.1", 1234), raise_app_exceptions=False
        )
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            return await c.post(  # as a hand-made client would: httpx refuses to write a NaN
                f"{API}{caminho}",
                content=json.dumps(corpo),
                headers={"content-type": "application/json"},
            )

    async def ouvir(self, sala: str, token: str) -> Ouvinte:
        ouvinte = Ouvinte(self.app, f"{API}/salas/{sala}/eventos", token)
        self.ouvintes.append(ouvinte)
        return await ouvinte.abrir()

    def andar(self, segundos: float) -> None:
        self.relogio.andar(segundos)
        self.hub.passo()

    def sumulas(self) -> list[tuple]:
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute("SELECT id FROM botao_sumulas").fetchall()


@asynccontextmanager
async def mesa(tmp_path):
    m = Mesa(tmp_path)
    try:
        yield m
    finally:
        for ouvinte in m.ouvintes:
            ouvinte._fechou.set()
        await asyncio.gather(*(o._tarefa for o in m.ouvintes), return_exceptions=True)


class Duelo:
    """Ana and Bia in a public room, by HTTP, with teams and trios chosen."""

    def __init__(self, m: Mesa) -> None:
        self.m = m

    async def comecar(self, escolher: bool = True) -> "Duelo":
        criada = (await self.m.post("/salas", apelido="Ana", time="vasco", publica=True)).json()
        self.sala = criada["id"]
        outra = (await self.m.post(f"/salas/{self.sala}/entrar", apelido="Bia")).json()
        self.tokens = [criada["token"], outra["token"]]
        self.ouvintes = [await self.m.ouvir(self.sala, t) for t in self.tokens]
        if escolher:
            assert (await self.agir(0, "estilos", idolos=SEMANA[:3])).status_code == 204
            assert (await self.agir(1, "time", time="bahia")).status_code == 204
            assert (await self.agir(1, "estilos", idolos=SEMANA[3:])).status_code == 204
        return self

    async def agir(self, quem: int, tipo: str, **corpo) -> httpx.Response:
        self.m.relogio.andar(0.5)
        return await self.na_hora(quem, tipo, **corpo)

    async def na_hora(self, quem: int, tipo: str, **corpo) -> httpx.Response:
        return await self.m.post(
            f"/salas/{self.sala}/acao", token=self.tokens[quem], tipo=tipo, **corpo
        )

    async def chutar(self, quem: int, **corpo) -> httpx.Response:
        return await self.agir(quem, "chute", **{"vez": self.foto()["vez"], **FRACO, **corpo})

    def foto(self, quem: int = 0) -> dict:
        return self.m.hub._salas[self.sala].sala.foto(quem, self.m.relogio())


@assincrono
async def test_duelo_inteiro_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        rng = random.Random(3)
        for _ in range(200):
            foto = d.foto()
            if foto["fase"] == "fim":
                break
            sala = m.hub._salas[d.sala].sala
            chute = bot.escolher(sala._jogo.mesa, foto["da_vez"], "dificil", rng)
            assert (await d.chutar(foto["da_vez"], **chute.model_dump())).status_code == 204
            m.andar(9)
        for ouvinte in d.ouvintes:  # both saw every play, and the same end
            lidos = await ouvinte.ate(lambda t, _: t == "fim")
            fim = lidos[-1][1]["sumula"]
            assert sum(t == "lance" for t, _ in lidos) == fim["chutes"] == fim["jogadas"]
            gols = [e["gol"] for t, e in lidos if t == "lance" and e["gol"] is not None]
            assert [gols.count(0), gols.count(1)] == fim["placar"]
        for _ in range(3):
            m.andar(1)
        assert m.sumulas() == [(f"{d.sala}-1",)]  # written once
        assert m.hub.sumula(d.sala) == fim
        assert max(fim["placar"]) == fim["placar"][fim["vencedor"]]
        assert participacoes(fim)[0].lugar == fim["vencedor"]


@assincrono
async def test_chute_repetido_409(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        foto = d.foto()
        quem, corpo = foto["da_vez"], {"vez": foto["vez"], **FRACO}
        m.relogio.andar(1)
        dois = await asyncio.gather(*(d.na_hora(quem, "chute", **corpo) for _ in range(2)))
        assert sorted(r.status_code for r in dois) in ([204, 409], [204, 429])
        assert (await d.agir(quem, "chute", **corpo)).status_code == 409  # the play is passing
        m.andar(9)
        assert (d.foto()["vez"], d.foto()["jogadas"]) == (foto["vez"] + 1, 1)
        assert (await d.agir(quem, "chute", **corpo)).status_code == 409


@assincrono
async def test_nao_chuta_na_vez_do_outro(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        assert (await d.chutar(1 - d.foto()["da_vez"])).status_code == 409
        assert d.foto()["jogadas"] == 0 and d.foto()["fase"] == "vez"


@assincrono
async def test_trio_com_estilo_repetido_ou_de_outro_e_recusado(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar(escolher=False)
        ids = [p for p, i in POR_ID.items() if i["estilos"][0] == "matador" and not i.get("fora")][
            :3
        ]
        m.hub.colecao = lambda _request: set(ids)  # all hers, and still one of each style
        matadores = [{"id": i, "estilo": "matador"} for i in ids]
        r = await d.agir(0, "estilos", idolos=matadores)
        assert (r.status_code, r.json()["erro"]) == (422, "three idols, one of each style")
        dela = next(p for p in POR_ID if p not in da_semana(T0) and p not in ids)
        ruim = [*SEMANA[:2], {"id": dela, "estilo": POR_ID[dela]["estilos"][0]}]
        r = await d.agir(0, "estilos", idolos=ruim)
        assert (r.status_code, r.json()["erro"]) == (422, "not your idol")
        assert (await d.agir(0, "estilos", idolos=SEMANA[:3])).status_code == 204


@assincrono
async def test_corpo_invalido_422(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        vez, quem = d.foto()["vez"], d.foto()["da_vez"]
        for ruim in (
            {"botao": 4},
            {"botao": 1.5},
            {"botao": math.nan},
            {"angulo": 4},
            {"angulo": math.nan},
            {"angulo": -math.inf},
            {"forca": 0},
            {"forca": 1.1},
            {"forca": math.nan},
            {"forca": math.inf},
            {"forca": "muita"},
            {"vez": str(vez)},
        ):
            assert (await d.chutar(quem, **ruim)).status_code == 422, ruim
        for corpo in ({"tipo": "voar"}, {"tipo": "chute", "vez": vez}, {"tipo": "pronto"}):
            assert (await d.agir(quem, **corpo)).status_code == 422, corpo
        r = await m.post(f"/salas/{d.sala}/acao", token="x", tipo="chute", vez=vez, **FRACO)
        assert r.status_code == 403
        assert d.foto()["jogadas"] == 0


@assincrono
async def test_reconexao_no_meio_do_lance(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        quem = d.foto()["da_vez"]
        await d.chutar(quem, botao=0, forca=1, angulo=0 if quem == 0 else math.pi)
        lance = (await d.ouvintes[0].ate(lambda t, _: t == "lance"))[-1][1]
        await d.ouvintes[0].fechar()
        m.relogio.andar(0.2)
        de_novo = await m.ouvir(d.sala, d.tokens[0])
        tipo, estado = await de_novo.proximo()
        assert (tipo, estado["fase"], estado["prazo"]) == ("estado", "lance", lance["prazo"])
        assert estado["lance"] == {k: v for k, v in lance.items() if k not in ("seq", "agora")}
        m.andar(9)
        tipo, estado = await de_novo.proximo()
        assert (tipo, estado["fase"], estado["jogadas"]) == ("estado", "vez", 1)


@assincrono
async def test_robo_pensa_fora_do_laco(tmp_path, monkeypatch):
    """While the bot thinks the loop goes on, and an answer past its turn is dropped."""
    solta, onde = threading.Event(), []

    def devagar(mesa_, lado, nivel, rng):
        onde.append(threading.current_thread())
        solta.wait(5)
        return Chute(**FRACO)

    monkeypatch.setattr(modulo, "escolher", devagar)
    async with mesa(tmp_path) as m:
        try:
            criada = (await m.post("/salas", apelido="Ana", bot="medio")).json()
            sala = m.hub._salas[criada["id"]].sala
            await m.ouvir(criada["id"], criada["token"])
            m.andar(60)  # nobody chose
            while sala._jogo.vez == 0:
                m.andar(TEMPO.total_seconds())
            antes = time.monotonic()
            m.hub.passo()
            await asyncio.sleep(0.01)
            assert time.monotonic() - antes < 1
            assert [t is threading.main_thread() for t in onde] == [False]
            tarefas = list(m.hub._pensando)
            m.andar(TEMPO.total_seconds())  # its turn runs out while it still thinks
            assert sala._jogo.vez == 0
        finally:
            solta.set()
        await asyncio.gather(*tarefas)
        assert sala._robo_chute is None and sala._chutes == 0


@assincrono
async def test_contra_o_robo_ate_o_fim(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="dificil")).json()
        await m.ouvir(criada["id"], criada["token"])
        for _ in range(4000):  # Ana never plays: the bot wins alone
            if m.hub.sumula(criada["id"]):
                break
            m.andar(1)
            await asyncio.gather(*m.hub._pensando)
        sumula = m.hub.sumula(criada["id"])
        assert sumula is not None and (sumula["vencedor"], sumula["interrompida"]) == (1, False)
        assert [p.online for p in participacoes(sumula)] == [False]


@assincrono
async def test_robo_que_falha_so_perde_a_vez(tmp_path, monkeypatch):
    def quebrar(*_a):
        raise RuntimeError("boom")

    monkeypatch.setattr(modulo, "escolher", quebrar)
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        await m.ouvir(criada["id"], criada["token"])
        m.andar(60)
        for _ in range(3):
            m.andar(TEMPO.total_seconds())
            await asyncio.gather(*m.hub._pensando)
        assert m.hub._salas[criada["id"]].sala._fase == "vez"


@assincrono
async def test_privada_o_dono_aprova_e_publica_aparece_nas_abertas(tmp_path):
    async with mesa(tmp_path) as m:
        privada = (await m.post("/salas", apelido="Ana")).json()
        bia = (await m.post(f"/salas/{privada['id']}/entrar", apelido="Bia")).json()
        assert bia["pendente"]
        caminho = f"/salas/{privada['id']}/acao"
        assert (await m.post(caminho, token=privada["token"], tipo="aceitar")).status_code == 204
        publica = (await m.post("/salas", apelido="Cris", publica=True)).json()
        [aberta] = m.hub.abertas(m.relogio())
        assert (aberta["id"], aberta["titulo"]) == (publica["id"], "Futebol de Botão")
        assert aberta["link"] == f"/jogos/botao/s/{publica['id']}"


def test_flag_desligada_esconde(store, mailer, clock):
    corpo = {"apelido": "Ana", "bot": "facil"}
    desligada = make_client(store, mailer, clock, CONTAS=True)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    ligada = make_client(store, mailer, clock, CONTAS=True, BOTAO=True)
    assert ligada.post(f"{API}/salas", json=corpo).status_code == 201
    abertas = ligada.get("/api/jogos/salas-abertas", params={"jogo": "botao"})
    assert abertas.json() == {"salas": []}
