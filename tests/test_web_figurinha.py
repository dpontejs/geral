"""The Figurinha's API on the rooms hub, its ghosts in SQLite and the flag that keeps it off."""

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

from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.sala import PRAZO_LOJA
from geral.web.app import RateLimiter
from geral.web.figurinha import criar_figurinha

API = "/api/jogos/figurinha"
T0 = datetime(2026, 12, 3, 22, 0, tzinfo=UTC)


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        self.db = tmp_path / "geral.db"
        self.hub = criar_figurinha(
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


@assincrono
async def test_sozinho_ate_o_campeao_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.post("/salas", apelido="Ana", bot="facil")
        assert criada.status_code == 201, criada.text
        sala, token = criada.json()["id"], criada.json()["token"]
        await m.ouvir(sala, token)
        for _ in range(60):  # Ana never shops: the bots beat her empty team
            if m.hub.sumula(sala):
                break
            m.andar(PRAZO_LOJA.total_seconds())
        sumula = m.hub.sumula(sala)
        assert sumula is not None and sumula["campeao"] in (1, 2, 3)
        with closing(sqlite3.connect(m.db)) as db:
            assert db.execute("SELECT sala FROM figurinha_sumulas").fetchall() == [(sala,)]


@assincrono
async def test_tres_jogadores_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana")).json()
        sala = criada["id"]
        tokens = [criada["token"]]
        for nome in ("Bia", "Caio"):
            entrou = await m.post(f"/salas/{sala}/entrar", apelido=nome)
            assert entrou.json()["pendente"] is False  # the link lets you in (dev, 2026-12-03)
            tokens.append(entrou.json()["token"])
        ouvinte = await m.ouvir(sala, tokens[1])
        assert (
            await m.post(f"/salas/{sala}/acao", token=tokens[0], tipo="comecar")
        ).status_code == 204
        comprou = await m.post(f"/salas/{sala}/acao", token=tokens[1], tipo="comprar", i=0)
        assert comprou.status_code == 204
        lidos = await ouvinte.ate(
            lambda tipo, d: tipo == "estado" and d["mesa"]["moedas"] < 10
        )  # paid its price
        assert lidos[-1][1]["voce"] == 1
        m.andar(1)
        for token in tokens:
            r = await m.post(f"/salas/{sala}/acao", token=token, tipo="pronto")
            assert r.status_code == 204
        lidos = await ouvinte.ate(lambda tipo, d: tipo == "estado" and d["fase"] == "partida")
        assert len(lidos[-1][1]["resultados"]) == 2  # three: one plays a ghost


@assincrono
async def test_fantasma_guardado_e_reusado(tmp_path):
    async with mesa(tmp_path) as m:
        time = [Escalado(carta="Q47526")] + [None] * 4  # Zico, alone
        m.hub.guardar_fantasma(1, time)
        assert m.hub.buscar_fantasma(1) == time
        assert m.hub.buscar_fantasma(2) is None


@assincrono
async def test_corpo_invalido_422(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        sala, token = criada["id"], criada["token"]
        vaga = await m.post(f"/salas/{sala}/acao", token=token, tipo="vender", vaga=["sofa", 0])
        assert vaga.status_code == 422
        sem_tipo = await m.post(f"/salas/{sala}/acao", token=token, tipo="voar")
        assert sem_tipo.status_code == 422
        bot = await m.post("/salas", apelido="Bia", bot="medio")
        assert bot.status_code == 422


def test_flag_desligada_esconde(store, mailer, clock):
    corpo = {"apelido": "Ana", "bot": "facil"}
    desligada = make_client(store, mailer, clock, FIGURINHA=False)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    ligada = make_client(store, mailer, clock, FIGURINHA=True)
    assert ligada.post(f"{API}/salas", json=corpo).status_code == 201


@assincrono
async def test_publica_aparece_nas_abertas(tmp_path):
    async with mesa(tmp_path) as m:
        await m.post("/salas", apelido="Ana")
        publica = (await m.post("/salas", apelido="Cris", publica=True)).json()
        abertas = m.hub.abertas(m.relogio())
        assert [(s["jogo"], s["id"], s["anfitriao"], s["jogadores"]) for s in abertas] == [
            ("figurinha", publica["id"], "Cris", 1)
        ]


@assincrono
async def test_assistir_ainda_nao_existe_409(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", publica=True)).json()
        resposta = await m.post(f"/salas/{criada['id']}/assistir", apelido="Zé")
        assert resposta.status_code == 409


@assincrono
async def test_comprar_arrastando_para_uma_vaga_pela_api(tmp_path):
    """The page drags a shop card onto a slot: the API must keep the slot (it went to the bench)."""
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        sala, token = criada["id"], criada["token"]
        ouvinte = await m.ouvir(sala, token)
        comprou = await m.post(
            f"/salas/{sala}/acao", token=token, tipo="comprar", i=0, vaga=["time", 2]
        )
        assert comprou.status_code == 204, comprou.text
        lidos = await ouvinte.ate(lambda tipo, d: tipo == "estado" and d["mesa"]["moedas"] < 15)
        mesa_ = lidos[-1][1]["mesa"]
        assert mesa_["time"][2] is not None and mesa_["banco"] == [None, None, None]


@assincrono
async def test_anfitriao_fecha_a_aba_e_a_vez_passa_pela_api(tmp_path):
    from geral.games.figurinha.sala import AUSENCIA

    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana")).json()
        sala = criada["id"]
        bia = (await m.post(f"/salas/{sala}/entrar", apelido="Bia")).json()["token"]
        caio = (await m.post(f"/salas/{sala}/entrar", apelido="Caio")).json()["token"]
        ana_aba = await m.ouvir(sala, criada["token"])
        ouvinte = await m.ouvir(sala, bia)
        await m.ouvir(sala, caio)
        await ana_aba.fechar()  # Ana closes the tab
        m.andar(AUSENCIA.total_seconds() + 1)
        lidos = await ouvinte.ate(lambda tipo, d: tipo == "estado" and d["anfitriao"] == 1)
        assert lidos[-1][1]["voce"] == 1


@assincrono
async def test_visto_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        sala, token = criada["id"], criada["token"]
        ouvinte = await m.ouvir(sala, token)
        await m.post(f"/salas/{sala}/acao", token=token, tipo="pronto")
        await ouvinte.ate(lambda tipo, d: tipo == "estado" and d["fase"] == "partida")
        m.andar(1)
        r = await m.post(f"/salas/{sala}/acao", token=token, tipo="visto", rodada=1)
        assert r.status_code == 204, r.text
        await ouvinte.ate(lambda tipo, d: tipo == "estado" and d["fase"] in ("loja", "fim"))


@assincrono
async def test_cancelar_o_pronto_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana")).json()
        sala = criada["id"]
        bia = (await m.post(f"/salas/{sala}/entrar", apelido="Bia")).json()["token"]
        ouvinte = await m.ouvir(sala, bia)
        for tipo in ("comecar", "pronto", "cancelar_pronto"):
            r = await m.post(f"/salas/{sala}/acao", token=criada["token"], tipo=tipo)
            assert r.status_code == 204, r.text
            m.relogio.andar(1)
            pronto = tipo == "pronto"
            await ouvinte.ate(
                lambda t, d, pronto=pronto: (
                    t == "estado" and d["fase"] == "loja" and d["jogadores"][0]["pronto"] is pronto
                )
            )


def _partida_acabou(db, id_: str, campeao: int | None, *jogadores: tuple[str, bool]) -> None:
    dados = {"campeao": campeao, "jogadores": [{"apelido": a, "bot": b} for a, b in jogadores]}
    db.execute(
        "INSERT INTO figurinha_sumulas (id, sala, criada_em, encerrada_em, dados)"
        " VALUES (?, ?, ?, ?, ?)",
        (id_, id_, id_, id_, json.dumps(dados)),
    )


@assincrono
async def test_campeoes_so_de_salas_com_gente(tmp_path):
    async with mesa(tmp_path) as m:
        assert m.hub.campeoes() == {"apelidos": [], "times": []}
        ana, bia, bot = ("Ana", False), ("Bia", False), ("Bot Zezé", True)
        with closing(sqlite3.connect(m.db)) as db, db:
            _partida_acabou(db, "a", 0, ana, bia)
            _partida_acabou(db, "b", 1, ana, bia)
            _partida_acabou(db, "c", 1, bia, ("ANA", False))
            _partida_acabou(db, "d", 0, bia, bot)  # alone against bots: does not count
            _partida_acabou(db, "e", None, ana, bia)  # closed unfinished
        assert m.hub.campeoes()["apelidos"] == [
            {"apelido": "ANA", "titulos": 2},
            {"apelido": "Bia", "titulos": 1},
        ]


@assincrono
async def test_fantasma_antigo_perde_as_estrelas(tmp_path):
    """Teams stored before 2026-12-09 may hold fused cards: they play with the plain strength."""
    async with mesa(tmp_path) as m:
        velho = json.dumps([{"carta": "Q47526", "estrelas": 3}, None, None, None, None])
        with closing(sqlite3.connect(m.db)) as db, db:
            db.execute(
                "INSERT INTO figurinha_fantasmas (rodada, time, criado_em) VALUES (1, ?, 'x')",
                (velho,),
            )
        assert m.hub.buscar_fantasma(1) == [Escalado(carta="Q47526"), *[None] * 4]
