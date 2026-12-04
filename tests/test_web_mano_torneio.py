"""The Mano a Mano tournament's server: its rooms on the shared hub, behind `MANO_TORNEIO`.

Nothing waits on the real clock: `now` is a fake clock and the loop is driven by `passo()`.
"""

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

from geral.games.mano.times import ESCUDOS
from geral.games.mano.torneio import PROXIMA_FASE
from geral.games.sala_de_dois import AUSENCIA
from geral.web.app import RateLimiter
from geral.web.mano_torneio import criar_torneio_mano
from geral.web.salas import rota_abertas

API = "/api/jogos/mano/torneios"
T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        self.hub = criar_torneio_mano(
            tmp_path / "geral.db",
            self.relogio,
            RateLimiter(20, timedelta(hours=1)),
            rng=random.Random(3),
        )
        self.app = FastAPI()
        self.app.include_router(self.hub.router)
        self.app.include_router(rota_abertas([self.hub], self.relogio))
        self.ouvintes: list[Ouvinte] = []

    async def post(self, caminho: str, **corpo) -> httpx.Response:
        transporte = httpx.ASGITransport(self.app, client=("10.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            return await c.post(f"{API}{caminho}", json=corpo)

    async def criar(self, publica: bool = True) -> dict:
        criado = await self.post("/salas", apelido="Ana", time="flamengo", publica=publica)
        assert criado.status_code == 201, criado.text
        return criado.json()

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


async def tres(m: Mesa) -> tuple[str, list[str]]:
    criado = await m.criar()
    tokens = [criado["token"]]
    for apelido in ("Bia", "Cris"):
        entrou = await m.post(f"/salas/{criado['id']}/entrar", apelido=apelido, time="abc")
        assert entrou.status_code == 200 and entrou.json()["pendente"] is False
        tokens.append(entrou.json()["token"])
    return criado["id"], tokens


@assincrono
async def test_criar_entrar_comecar_e_ver_a_chave(tmp_path):
    async with mesa(tmp_path) as m:
        torneio, tokens = await tres(m)
        bia = await m.ouvir(torneio, tokens[1])
        tipo, foto = await bia.proximo()
        assert tipo == "estado" and foto["fase"] == "torneio" and foto["dono"] is False
        assert [i["apelido"] for i in foto["torneio"]["inscritos"]] == ["Ana", "Bia", "Cris"]
        so_o_dono = await m.post(f"/salas/{torneio}/acao", token=tokens[1], tipo="comecar")
        assert so_o_dono.status_code == 403
        comecou = await m.post(f"/salas/{torneio}/acao", token=tokens[0], tipo="comecar")
        assert comecou.status_code == 204
        eventos = await bia.ate(lambda t, d: t == "chave")
        assert eventos[-1][1]["fase"] == "semi"
        atrasada = await m.post(f"/salas/{torneio}/entrar", apelido="Dani", time="abc")
        assert atrasada.status_code == 409
        revanche = await m.post(f"/salas/{torneio}/acao", token=tokens[1], tipo="revanche")
        assert revanche.status_code == 409


@assincrono
async def test_final_grava_sumula_do_torneio_e_dos_confrontos(tmp_path):
    async with mesa(tmp_path) as m:
        torneio, tokens = await tres(m)
        await m.post(f"/salas/{torneio}/acao", token=tokens[0], tipo="comecar")
        # nobody has a tab open: every match ends by W.O.
        m.andar(AUSENCIA.total_seconds())
        await (await m.ouvir(torneio, tokens[2])).fechar()  # a glance: an empty one closes
        m.andar(PROXIMA_FASE.total_seconds())
        m.andar(AUSENCIA.total_seconds())
        sumula = m.hub.sumula(f"{torneio}-t")
        assert sumula["tipo"] == "torneio" and sumula["campeao"] is not None
        with closing(sqlite3.connect(tmp_path / "geral.db")) as db:
            ids = {
                i for (i,) in db.execute("SELECT id FROM mano_sumulas WHERE sala = ?", (torneio,))
            }
        assert ids == {f"{torneio}-t", f"{torneio}-s1-1", f"{torneio}-s2-1", f"{torneio}-f1-1"}
        assert m.hub.sumula(torneio)["id"] == f"{torneio}-t"


@assincrono
async def test_privado_pede_ao_dono(tmp_path):
    async with mesa(tmp_path) as m:
        criado = await m.criar(publica=False)
        torneio = criado["id"]
        pediu = (await m.post(f"/salas/{torneio}/entrar", apelido="Bia", time="abc")).json()
        assert pediu["pendente"] is True
        aceitou = await m.post(
            f"/salas/{torneio}/acao",
            token=criado["token"],
            tipo="aceitar",
            jogador=pediu["jogador"],
        )
        assert aceitou.status_code == 204
        assert m.hub.abertas(m.relogio()) == []


@assincrono
async def test_torneio_publico_na_lista_de_salas_abertas(tmp_path):
    async with mesa(tmp_path) as m:
        criado = await m.criar()
        transporte = httpx.ASGITransport(m.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            salas = (await c.get("/api/jogos/salas-abertas?jogo=mano")).json()["salas"]
        assert salas == [
            {
                "jogo": "mano",
                "titulo": "Torneio do Mano a Mano",
                "id": criado["id"],
                "link": f"/jogos/mano/t/{criado['id']}",
                "anfitriao": "Ana",
                "time": "Flamengo",
                "tipo": "torneio",
                "inscritos": 1,
                "times": ["flamengo"],
                "escudos": [ESCUDOS["flamengo"]],  # the real crests (Team.logo), for the list
                "aberta_ha": 0,
            }
        ]


def test_flag_desligada_404(store, mailer, clock):
    corpo = {"apelido": "Ana", "time": "flamengo"}
    desligada = make_client(store, mailer, clock)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    ligada = make_client(store, mailer, clock, MANO_TORNEIO=True)
    criado = ligada.post(f"{API}/salas", json=corpo)
    assert criado.status_code == 201
    assert ligada.get("/api/jogos/salas-abertas").json()["salas"] == []  # private by default


@assincrono
async def test_chat_chega_a_todo_o_torneio(tmp_path):
    async with mesa(tmp_path) as m:
        torneio, tokens = await tres(m)
        cris = await m.ouvir(torneio, tokens[2])
        falou = await m.post(f"/salas/{torneio}/acao", token=tokens[0], tipo="chat", texto="boa")
        assert falou.status_code == 204, falou.text
        lidos = await cris.ate(lambda tipo, _: tipo == "chat")
        assert lidos[-1][1]["apelido"] == "Ana" and lidos[-1][1]["texto"] == "boa"
        acao = f"/salas/{torneio}/acao"
        longo = await m.post(acao, token=tokens[0], tipo="chat", texto="x" * 201)
        assert longo.status_code == 422


def _torneio_acabou(db, id_: str, quando: str, campeao: dict | None) -> None:
    dados = {"id": f"{id_}-t", "sala": id_, "tipo": "torneio", "campeao": campeao}
    db.execute(
        "INSERT INTO mano_sumulas VALUES (?, ?, ?, ?, ?)",
        (f"{id_}-t", id_, quando, quando, json.dumps(dados)),
    )


def _campeao(apelido: str, time: str, nome: str, bot: bool = False) -> dict:
    return {"apelido": apelido, "bot": bot, "time": time, "time_nome": nome}


@assincrono
async def test_campeoes_por_apelido_e_por_time_sem_bots(tmp_path):
    async with mesa(tmp_path) as m:
        assert m.hub.campeoes() == {"apelidos": [], "times": []}
        with closing(sqlite3.connect(tmp_path / "geral.db")) as db, db:
            _torneio_acabou(db, "a", "2026-12-01T20:00:00+00:00", _campeao("Ana", "abc", "ABC"))
            _torneio_acabou(db, "b", "2026-12-02T20:00:00+00:00", _campeao("Bia", "csa", "CSA"))
            _torneio_acabou(db, "c", "2026-12-03T20:00:00+00:00", _campeao("ANA", "csa", "CSA"))
            bot = _campeao("Bot 1", "abc", "ABC", bot=True)
            _torneio_acabou(db, "d", "2026-12-03T21:00:00+00:00", bot)
            _torneio_acabou(db, "e", "2026-12-03T22:00:00+00:00", None)  # closed unfinished
            _torneio_acabou(db, "g", "2026-12-04T20:00:00+00:00", _campeao("Éder", "abc", "ABC"))
            _torneio_acabou(db, "h", "2026-12-04T21:00:00+00:00", _campeao("éder", "abc", "ABC"))
            db.execute(  # a 1x1 match's súmula: not a tournament
                "INSERT INTO mano_sumulas VALUES ('f-1', 'f', 'x', 'x', '{\"id\": \"f-1\"}')"
            )
        assert m.hub.campeoes() == {
            # case ignored, accents too; shown as last written; a tie goes to the latest
            "apelidos": [
                {"apelido": "éder", "titulos": 2},
                {"apelido": "ANA", "titulos": 2},
                {"apelido": "Bia", "titulos": 1},
            ],
            "times": [
                {"time": "abc", "nome": "ABC", "titulos": 3},
                {"time": "csa", "nome": "CSA", "titulos": 2},
            ],
        }


@assincrono
async def test_assistir_pela_api_so_quem_nao_joga(tmp_path):
    async with mesa(tmp_path) as m:
        torneio, tokens = await tres(m)
        await m.post(f"/salas/{torneio}/acao", token=tokens[0], tipo="comecar")
        acao = f"/salas/{torneio}/acao"
        m.relogio.andar(0.5)  # past the rate limit
        jogando = await m.post(acao, token=tokens[0], tipo="assistir", confronto=f"{torneio}-s1")
        assert jogando.status_code == 409  # everyone plays a semi
        m.relogio.andar(0.5)
        voltar = await m.post(acao, token=tokens[0], tipo="assistir", confronto=None)
        assert voltar.status_code == 204
