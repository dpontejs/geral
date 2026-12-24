"""The Leilão's API on the rooms hub: live bids, the secret strength, the súmula and the flag."""

import asyncio
import json
import random
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import FastAPI
from sse_kit import Ouvinte, Relogio, assincrono
from webkit import make_client

from geral.web.app import RateLimiter
from geral.web.leilao import criar_leilao

API = "/api/jogos/leilao"
T0 = datetime(2026, 12, 23, 22, 0, tzinfo=UTC)


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        self.db = tmp_path / "geral.db"
        self.hub = criar_leilao(
            self.db, self.relogio, RateLimiter(20, timedelta(hours=1)), rng=random.Random(9)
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


async def sala_com(m: Mesa, *nomes: str) -> tuple[str, list[str], list[Ouvinte]]:
    criada = (await m.post("/salas", apelido=nomes[0])).json()
    sala, tokens = criada["id"], [criada["token"]]
    for nome in nomes[1:]:
        tokens.append((await m.post(f"/salas/{sala}/entrar", apelido=nome)).json()["token"])
    ouvintes = [await m.ouvir(sala, t) for t in tokens]
    comecou = await m.post(f"/salas/{sala}/acao", token=tokens[0], tipo="comecar")
    assert comecou.status_code == 204, comecou.text
    m.andar(1)
    return sala, tokens, ouvintes


def venda(tipo: str, dados: dict) -> bool:
    return tipo == "estado" and dados["fase"] == "venda"


@assincrono
async def test_lances_simultaneos_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens, ouvintes = await sala_com(m, "Ana", "Bia", "Caio")
        lote = (await ouvintes[2].ate(venda))[-1][1]["lote"]["id"]
        respostas = await asyncio.gather(
            *(
                m.post(f"/salas/{sala}/acao", token=t, tipo="lance", lote=lote, valor=5)
                for t in tokens
            )
        )
        assert sorted(r.status_code for r in respostas) == [204, 409, 409]
        dono = next(i for i, r in enumerate(respostas) if r.status_code == 204)
        lidos = await ouvintes[2].ate(lambda t, d: venda(t, d) and d["lote"]["valor"] == 5)
        assert lidos[-1][1]["lote"]["lider"] == dono


@assincrono
async def test_a_forca_so_chega_depois_da_venda(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens, ouvintes = await sala_com(m, "Ana", "Bia")
        foto = (await ouvintes[1].ate(venda))[-1][1]
        carta = foto["lote"]["carta"]
        assert "forca" not in foto["cartas"][carta]
        lote = foto["lote"]["id"]
        await m.post(f"/salas/{sala}/acao", token=tokens[0], tipo="lance", lote=lote, valor=10)
        await m.post(f"/salas/{sala}/acao", token=tokens[1], tipo="fora", lote=lote)
        lidos = await ouvintes[1].ate(lambda t, d: t == "estado" and d["fase"] == "vendido")
        for tipo, dados in lidos[:-1]:
            if tipo == "estado" and carta in dados["cartas"]:
                assert "forca" not in dados["cartas"][carta]
        fim = lidos[-1][1]
        assert fim["cartas"][carta]["forca"] == fim["venda"]["forca"]
        assert (fim["venda"]["lider"], fim["jogadores"][0]["moedas"]) == (0, 70)


@assincrono
async def test_sozinho_ate_o_campeao_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.post("/salas", apelido="Ana", bot=True)
        assert criada.status_code == 201, criada.text
        sala, token = criada.json()["id"], criada.json()["token"]
        await m.ouvir(sala, token)
        for _ in range(4000):  # Ana never bids: the bots beat her reserves
            if m.hub.sumula(sala):
                break
            m.andar(1)
        sumula = m.hub.sumula(sala)
        assert sumula is not None and sumula["campeao"] in (1, 2, 3)
        with closing(sqlite3.connect(m.db)) as db:
            assert db.execute("SELECT sala FROM leilao_sumulas").fetchall() == [(sala,)]


@assincrono
async def test_corpo_invalido_422(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot=True)).json()
        caminho, token = f"/salas/{criada['id']}/acao", criada["token"]
        for corpo in (
            {"tipo": "voar"},
            {"tipo": "lance", "lote": 1},
            {"tipo": "lance", "lote": 1, "valor": "5"},
            {"tipo": "lance", "lote": 1, "valor": 5.5},
            {"tipo": "fora"},
        ):
            assert (await m.post(caminho, token=token, **corpo)).status_code == 422
        outro = await m.post(caminho, token="x", tipo="lance", lote=1, valor=5)
        assert outro.status_code == 403
        assert (await m.post("/salas", apelido="Bia", bot="dificil")).status_code == 422


@assincrono
async def test_publica_aparece_nas_abertas(tmp_path):
    async with mesa(tmp_path) as m:
        await m.post("/salas", apelido="Ana")
        publica = (await m.post("/salas", apelido="Cris", publica=True)).json()
        abertas = m.hub.abertas(m.relogio())
        assert [(s["jogo"], s["titulo"], s["id"], s["jogadores"]) for s in abertas] == [
            ("leilao", "Leilão", publica["id"], 1)
        ]


@assincrono
async def test_campeoes_so_de_salas_com_gente(tmp_path):
    async with mesa(tmp_path) as m:
        assert m.hub.campeoes() == {"apelidos": [], "times": []}
        with closing(sqlite3.connect(m.db)) as db, db:
            for id_, bot in (("a", False), ("b", True)):
                dados = {
                    "campeao": 0,
                    "jogadores": [{"apelido": "Ana", "bot": False}, {"apelido": "X", "bot": bot}],
                }
                db.execute(
                    "INSERT INTO leilao_sumulas (id, sala, criada_em, encerrada_em, dados)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (id_, id_, id_, id_, json.dumps(dados)),
                )
        assert m.hub.campeoes()["apelidos"] == [{"apelido": "Ana", "titulos": 1}]


def test_flag_desligada_esconde(store, mailer, clock):
    corpo = {"apelido": "Ana", "bot": True}
    desligada = make_client(store, mailer, clock, LEILAO=False)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    ligada = make_client(store, mailer, clock, LEILAO=True)
    assert ligada.post(f"{API}/salas", json=corpo).status_code == 201
