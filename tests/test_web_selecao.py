"""The team selection over the API (docs/features/mano-selecao.md), in both games' hubs."""

import asyncio
import random
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sse_kit import Ouvinte, Relogio, assincrono

from geral.web.app import RateLimiter
from geral.web.garrincha import criar_garrincha
from geral.web.mano import criar_mano

T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)
JOGOS = {
    "mano": (criar_mano, {"modo": "penaltis"}),
    "garrincha": (criar_garrincha, {}),
}


@pytest.mark.parametrize("jogo", JOGOS)
@assincrono
async def test_selecao_pela_api(jogo, tmp_path):
    criar, extra = JOGOS[jogo]
    relogio = Relogio(T0)
    hub = criar(
        tmp_path / "geral.db", relogio, RateLimiter(20, timedelta(hours=1)), rng=random.Random(5)
    )
    app = FastAPI()
    app.include_router(hub.router)
    api = f"/api/jogos/{jogo}"
    transporte = httpx.ASGITransport(app, client=("10.0.0.1", 1234))
    ouvintes: list[Ouvinte] = []
    async with httpx.AsyncClient(transport=transporte, base_url="http://geral.test") as c:
        try:
            # no team asked when creating or joining
            criada = await c.post(f"{api}/salas", json={"apelido": "Ana", "publica": True, **extra})
            assert criada.status_code == 201, criada.text
            sala, ana = criada.json()["id"], criada.json()["token"]
            entrou = await c.post(f"{api}/salas/{sala}/entrar", json={"apelido": "Bia"})
            assert entrou.status_code == 200, entrou.text
            bia = entrou.json()["token"]
            ouvinte = Ouvinte(app, f"{api}/salas/{sala}/eventos", ana)
            ouvintes.append(ouvinte)
            await ouvinte.abrir()
            _, foto = await ouvinte.proximo()
            assert foto["fase"] == "selecao" and foto["selecao"]["etapa"] == "time"

            async def agir(token, **acao):
                return await c.post(f"{api}/salas/{sala}/acao", json={"token": token, **acao})

            assert (await agir(bia, tipo="cursor", time="vasco")).status_code == 204
            _, foto = await ouvinte.proximo()  # Ana sees Bia's cursor
            assert foto["selecao"]["lados"][1]["cursor"] == "vasco"
            assert (await agir(bia, tipo="uniforme", uniforme="listrado")).status_code == 422
            assert (await agir(ana, tipo="pronto")).status_code == 409
            assert (await agir(ana, tipo="time", time="flamengo")).status_code == 204
            assert (await agir(bia, tipo="time", time="vasco")).status_code == 204
            relogio.andar(1)
            assert (await agir(ana, tipo="pronto")).status_code == 204
            assert (await agir(bia, tipo="pronto")).status_code == 204
            fotos = await ouvinte.ate(lambda t, d: t == "estado" and d["fase"] != "selecao")
            jogadores = fotos[-1][1]["jogadores"]
            assert [(j["time"], j["uniforme"]) for j in jogadores] == [
                ("flamengo", "casa"),
                ("vasco", "casa"),
            ]
        finally:
            for o in ouvintes:
                o._fechou.set()
            await asyncio.gather(*(o._tarefa for o in ouvintes), return_exceptions=True)
