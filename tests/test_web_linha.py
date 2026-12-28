"""The Linha de Passe's API on the rooms hub: a duel by HTTP, the VAR kept, the search data."""

import asyncio
import json
import random
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sse_kit import Ouvinte, Relogio, assincrono
from webkit import make_client

from geral.games.estilos import POR_ID, da_semana
from geral.games.linha import dados, elos
from geral.games.linha.elos import Linha
from geral.games.linha.sala import QUEDA, TEMPO
from geral.web.app import RateLimiter
from geral.web.linha import criar_linha
from geral.web.partidas import _paga, participacoes

API = "/api/jogos/linha"
T0 = datetime(2026, 12, 28, 22, 0, tzinfo=UTC)
ESTILOS = ("maestro", "cobrador", "matador", "driblador", "paredao", "folclorico")
TRIO = [{"id": i, "estilo": e} for i, e in zip(da_semana(T0), ESTILOS, strict=True)][:3]


class Mesa:
    def __init__(self, tmp_path) -> None:
        self.relogio = Relogio(T0)
        self.db = tmp_path / "geral.db"
        self.hub = criar_linha(
            self.db, self.relogio, RateLimiter(20, timedelta(hours=1)), rng=random.Random(9)
        )
        self.app = FastAPI()
        self.app.include_router(self.hub.router)
        self.ouvintes: list[Ouvinte] = []

    async def pedir(self, metodo: str, caminho: str, **corpo) -> httpx.Response:
        transporte = httpx.ASGITransport(self.app, client=("10.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
            return await c.request(metodo, f"{API}{caminho}", json=corpo or None)

    async def post(self, caminho: str, **corpo) -> httpx.Response:
        return await self.pedir("POST", caminho, **corpo)

    async def ouvir(self, sala: str, token: str) -> Ouvinte:
        ouvinte = Ouvinte(self.app, f"{API}/salas/{sala}/eventos", token)
        self.ouvintes.append(ouvinte)
        return await ouvinte.abrir()

    def andar(self, segundos: float) -> None:
        self.relogio.andar(segundos)
        self.hub.passo()

    def vars(self) -> list[tuple]:
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute(
                "SELECT sala, partida, de, jogador, clube, resultado FROM linha_var"
            ).fetchall()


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
    """Ana and Bia in a public room, by HTTP, with their idols chosen."""

    def __init__(self, m: Mesa) -> None:
        self.m = m

    async def comecar(self) -> "Duelo":
        criada = (await self.m.post("/salas", apelido="Ana", publica=True)).json()
        self.sala = criada["id"]
        outra = (await self.m.post(f"/salas/{self.sala}/entrar", apelido="Bia")).json()
        self.tokens = [criada["token"], outra["token"]]
        self.ouvintes = [await self.m.ouvir(self.sala, t) for t in self.tokens]
        for quem in (0, 1):
            assert (await self.agir(quem, "estilos", idolos=TRIO)).status_code == 204
        return self

    async def agir(self, quem: int, tipo: str, **corpo) -> httpx.Response:
        self.m.relogio.andar(0.5)
        return await self.na_hora(quem, tipo, **corpo)

    async def na_hora(self, quem: int, tipo: str, **corpo) -> httpx.Response:
        return await self.m.post(
            f"/salas/{self.sala}/acao", token=self.tokens[quem], tipo=tipo, **corpo
        )

    def foto(self, quem: int = 0) -> dict:
        return self.m.hub._salas[self.sala].sala.foto(quem, self.m.relogio())

    def serve(self) -> str:
        return elos.respostas(self.m.hub._salas[self.sala].sala._linha)[0]

    def sem_elo(self) -> str:
        usados = [p["jogador"]["id"] for p in self.foto()["linha"]]
        atual = usados[-1]
        return next(
            j
            for j in dados.carregar().jogadores
            if j not in usados and not elos.elos(atual, j) and elos.respostas(Linha(jogadores=[j]))
        )


@assincrono
async def test_duelo_inteiro_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        for _ in range(4):
            foto = d.foto()
            r = await d.agir(foto["da_vez"], "resposta", vez=foto["vez"], jogador=d.serve())
            assert r.status_code == 204, r.text
        lidos = await d.ouvintes[1].ate(lambda t, f: t == "estado" and len(f.get("linha", [])) == 5)
        assert [p["como"] for p in lidos[-1][1]["linha"]] == ["comeco"] + ["passe"] * 4
        for _ in range(20):  # from here on nobody answers
            m.andar(TEMPO.total_seconds())
            m.andar(QUEDA.total_seconds())
            if d.foto()["fase"] == "fim":
                break
        fim = (await d.ouvintes[0].ate(lambda t, _: t == "fim"))[-1][1]["sumula"]
        assert m.hub.sumula(d.sala) == fim
        assert (fim["passes"], sorted(fim["placar"])[0]) == (4, 0)
        assert [p.online for p in participacoes(fim)] == [True, True]
        assert participacoes(fim)[0].lugar == fim["vencedor"]


@assincrono
async def test_contra_o_robo_ate_o_fim(tmp_path):
    async with mesa(tmp_path) as m:
        criada = (await m.post("/salas", apelido="Ana", bot="medio")).json()
        await m.ouvir(criada["id"], criada["token"])
        for _ in range(4000):  # Ana never answers: the bot wins on her three lives
            if m.hub.sumula(criada["id"]):
                break
            m.andar(1)
        sumula = m.hub.sumula(criada["id"])
        assert sumula is not None and (sumula["vencedor"], sumula["placar"][0]) == (1, 0)
        assert [p.online for p in participacoes(sumula)] == [False]


@assincrono
async def test_respostas_simultaneas_e_vez_antiga(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        foto = d.foto()
        quem, corpo = foto["da_vez"], {"vez": foto["vez"], "jogador": d.serve()}
        m.relogio.andar(1)
        respostas = await asyncio.gather(
            *(d.na_hora(q, "resposta", **corpo) for q in (quem, quem, 1 - quem))
        )
        assert sorted(r.status_code for r in respostas)[0] == 204
        assert [r.status_code for r in respostas].count(204) == 1
        assert len(d.foto()["linha"]) == 2
        assert (await d.agir(quem, "resposta", **corpo)).status_code == 409


@assincrono
async def test_ajuda_e_estilos_pela_api(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        foto = d.foto()
        corpo = {"vez": foto["vez"], "idolo": TRIO[1]["id"]}  # the cobrador
        assert (await d.agir(foto["da_vez"], "ajuda", **corpo)).status_code == 204
        assert (await d.agir(foto["da_vez"], "ajuda", **corpo)).status_code == 409
        corpo["idolo"] = "ninguem"
        assert (await d.agir(foto["da_vez"], "ajuda", **corpo)).status_code == 422

        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        sala = criada["id"]
        emprestado = next(p for p in POR_ID if p not in da_semana(T0))
        ruim = [{"id": emprestado, "estilo": POR_ID[emprestado]["estilos"][0]}]
        r = await m.post(f"/salas/{sala}/acao", token=criada["token"], tipo="estilos", idolos=ruim)
        assert (r.status_code, r.json()) == (422, {"erro": "not your idol"})


@assincrono
async def test_var_guardado_para_corrigir_os_dados(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        clube = next(iter(dados.carregar().clubes))
        quem, de = d.foto()["da_vez"], d.foto()["atual"]["id"]
        nome, vez = d.sem_elo(), d.foto()["vez"]
        pedido = {"vez": vez, "jogador": nome, "clube": clube}
        assert (await d.agir(quem, "var", **pedido)).status_code == 409  # nothing refused yet
        assert (await d.agir(quem, "resposta", vez=vez, jogador=nome)).status_code == 204
        assert (await d.agir(quem, "var", **pedido | {"clube": "Q0"})).status_code == 422
        assert (await d.agir(quem, "var", **pedido)).status_code == 204
        assert (await d.agir(quem, "var_voto", vez=vez, aceita=True)).status_code == 409
        assert m.vars() == []
        m.relogio.andar(1)
        votos = await asyncio.gather(
            *(d.na_hora(1 - quem, "var_voto", vez=vez, aceita=a) for a in (True, False))
        )
        assert sorted(v.status_code for v in votos)[0] == 204
        assert [v.status_code for v in votos].count(204) == 1
        resultado = "aceito" if votos[0].status_code == 204 else "negado"
        assert m.vars() == [(d.sala, 1, de, nome, clube, resultado)]
        with closing(sqlite3.connect(m.db)) as db:
            guardado = json.dumps(db.execute("SELECT * FROM linha_var").fetchall())
        assert "Ana" not in guardado and "Bia" not in guardado


@assincrono
async def test_aviso_contra_o_robo_guardado_sem_clube(tmp_path):
    async with mesa(tmp_path) as m:
        with closing(sqlite3.connect(m.db)) as db, db:  # as kept before the warning existed
            db.execute(
                "INSERT INTO linha_var (sala, partida, quando, de, jogador, clube, resultado)"
                " VALUES ('antiga', 1, 'x', 'Q1', 'Q2', 'Q3', 'robo')"
            )
        criada = (await m.post("/salas", apelido="Ana", bot="facil")).json()
        sala = m.hub._salas[criada["id"]].sala
        acao = f"/salas/{criada['id']}/acao"
        await m.ouvir(criada["id"], criada["token"])
        await m.post(acao, token=criada["token"], tipo="estilos", idolos=TRIO)
        for _ in range(200):
            m.andar(1)
            if sala._fase == "vez" and sala._vez == 0:
                break
        foto = sala.foto(0, m.relogio())
        de, vez = foto["atual"]["id"], foto["vez"]
        ditos = {p["jogador"]["id"] for p in foto["linha"]}
        nome = next(
            j for j in dados.carregar().jogadores if j not in ditos and not elos.elos(de, j)
        )
        corpo = {"token": criada["token"], "vez": vez, "jogador": nome}
        assert (await m.post(acao, tipo="avisar", **corpo)).status_code == 409
        assert (await m.post(acao, tipo="resposta", **corpo)).status_code == 204
        m.relogio.andar(0.5)
        dois = await asyncio.gather(*(m.post(acao, tipo="avisar", **corpo) for _ in range(2)))
        assert sorted(r.status_code for r in dois) in ([204, 409], [204, 429])
        m.relogio.andar(0.5)
        assert (await m.post(acao, tipo="avisar", **corpo)).status_code == 409
        velho = ("antiga", 1, "Q1", "Q2", "Q3", "robo")
        assert m.vars() == [velho, (criada["id"], 1, de, nome, "", "aviso")]


@assincrono
async def test_banco_travado_no_var_nao_derruba_a_sala(tmp_path, monkeypatch):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        quem, vez, nome = d.foto()["da_vez"], d.foto()["vez"], d.sem_elo()

        def quebrar(*_a, **_k):
            raise sqlite3.OperationalError("database is locked")

        await d.agir(quem, "resposta", vez=vez, jogador=nome)
        clube = next(iter(dados.carregar().clubes))
        await d.agir(quem, "var", vez=vez, jogador=nome, clube=clube)
        monkeypatch.setattr(m.hub, "_guardar_var", quebrar)
        assert (await d.agir(1 - quem, "var_voto", vez=vez, aceita=True)).status_code == 204
        assert d.foto()["linha"][-1]["como"] == "var"


@assincrono
async def test_corpo_invalido_422(tmp_path):
    async with mesa(tmp_path) as m:
        d = await Duelo(m).comecar()
        vez, quem = d.foto()["vez"], d.foto()["da_vez"]
        for corpo in (
            {"tipo": "voar"},
            {"tipo": "time", "time": "vasco"},  # no clubs here
            {"tipo": "resposta", "vez": vez},
            {"tipo": "resposta", "vez": str(vez), "jogador": "Q1"},
            {"tipo": "resposta", "vez": vez, "jogador": "Q0"},  # nobody
            {"tipo": "resposta", "vez": vez, "jogador": "Q" * 100},
            {"tipo": "var", "vez": vez, "jogador": "Q1"},
            {"tipo": "var_voto", "vez": vez, "aceita": "sim"},
        ):
            assert (await d.agir(quem, **corpo)).status_code == 422, corpo
        r = await m.post(f"/salas/{d.sala}/acao", token="x", tipo="resposta", vez=vez, jogador="Q1")
        assert r.status_code == 403
        assert (await m.post("/salas", apelido="Ana", bot="craque")).status_code == 422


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
        assert (aberta["id"], aberta["titulo"]) == (publica["id"], "Linha de Passe")
        assert aberta["link"] == f"/jogos/linha-de-passe/s/{publica['id']}"


@assincrono
async def test_busca_nao_entrega_o_clube(tmp_path):
    """Nothing sent before an answer ties a name to a club."""
    async with mesa(tmp_path) as m:
        jogadores = await m.pedir("GET", "/jogadores")
        clubes = await m.pedir("GET", "/clubes")
        d = dados.carregar()
        for r in (jogadores, clubes):
            assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
        assert jogadores.json() == [[i, j.nome, *j.anos] for i, j in d.jogadores.items()]
        assert dict(clubes.json()) == d.clubes
        nomes = [n for _, n in clubes.json()]
        assert nomes == sorted(nomes)  # the order tells nothing about who was there

        duelo = await Duelo(m).comecar()
        atual = duelo.foto()["atual"]["id"]
        dele = {c for c, _, _ in d.jogadores[atual].passagens}
        nome = duelo.sem_elo()
        await duelo.agir(duelo.foto()["da_vez"], "resposta", vez=duelo.foto()["vez"], jogador=nome)
        dele |= {c for c, _, _ in d.jogadores[nome].passagens}
        for ouvinte in duelo.ouvintes:
            while not ouvinte.eventos.empty():
                texto = json.dumps((await ouvinte.proximo())[1], ensure_ascii=False)
                assert not any(f'"{c}"' in texto or f'"{d.clubes[c]}"' in texto for c in dele)


def test_flag_desligada_esconde(store, mailer, clock):
    corpo = {"apelido": "Ana", "bot": "facil"}
    desligada = make_client(store, mailer, clock, CONTAS=True)
    assert desligada.post(f"{API}/salas", json=corpo).status_code == 404
    assert desligada.get(f"{API}/jogadores").status_code == 404
    ligada = make_client(store, mailer, clock, CONTAS=True, LINHA=True)
    assert ligada.post(f"{API}/salas", json=corpo).status_code == 201
    assert ligada.get(f"{API}/jogadores", headers={"accept-encoding": "gzip"}).json()
    abertas = ligada.get("/api/jogos/salas-abertas", params={"jogo": "linha-de-passe"})
    assert abertas.json() == {"salas": []}


@pytest.mark.parametrize(("passes", "paga"), [(0, False), (1, True)])
def test_wo_so_paga_se_houve_passe(passes, paga) -> None:
    sumula = {
        "vencedor": 0,
        "wo": True,
        "passes": passes,
        "jogadores": [{"apelido": "Ana", "bot": False}, {"apelido": "Bia", "bot": False}],
    }
    assert [_paga(sumula, p) for p in participacoes(sumula)] == [paga, False]
