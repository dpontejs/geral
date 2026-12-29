"""Futebol de Botão pages: create, the live room, the súmula, the code and the flag."""

import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_web_linha_paginas import LinhaFalsa as BotaoFalso
from test_web_linha_paginas import render
from webkit import make_client

from geral.config import Settings
from geral.games.botao import mesa
from geral.games.mano.times import TIMES
from geral.web.botao_paginas import paginas_botao

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
PAGINA = "/jogos/botao"
TRIO = [
    {"id": "flamengo-zico", "estilo": "maestro"},
    {"id": "vasco-romario", "estilo": "matador"},
    {"id": "csa-jacozinho", "estilo": "folclorico"},
]
SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "trios": [TRIO, TRIO],
    "gols": [
        {"lado": 0, "por": 0, "botao": 0, "jogada": 3},
        {"lado": 0, "por": 1, "botao": 3, "jogada": 8},
    ],
    "jogadas": 12,
    "chutes": 11,
    "jogadores": [
        {"apelido": "Ana", "bot": False, "time": "vasco", "time_nome": "Vasco"},
        {"apelido": "<Bia>", "bot": False, "time": "bahia", "time_nome": "Bahia"},
    ],
    "placar": [2, 0],
    "vencedor": 0,
    "wo": False,
    "interrompida": False,
}


def cliente(hub: BotaoFalso) -> TestClient:
    app = FastAPI()
    app.include_router(paginas_botao(hub, render))
    return TestClient(app, base_url="https://geral.test")


def test_pagina_criar_leva_os_numeros_da_mesa():
    html = cliente(BotaoFalso()).get(PAGINA).text
    assert "<h1>Futebol de Botão</h1>" in html and 'data-sala=""' in html
    assert "botao.js" in html and "botao.css" in html
    assert 'data-jogo="botao"' in html  # its open rooms
    numeros = json.loads(re.search(r'id="bt-mesa">(.*?)</script>', html)[1])
    assert (numeros["LARGURA"], numeros["BOCA"], numeros["TEMPO"]) == (mesa.LARGURA, mesa.BOCA, 20)
    times = json.loads(re.search(r'id="bt-times">(.*?)</script>', html)[1])
    assert {t["slug"] for t in times} == set(TIMES)
    assert '"flamengo-zico"' in html and "flamengo-gabigol" not in html  # off the air


def test_a_pagina_nao_repete_os_numeros_da_mesa():
    js = "".join((ESTATICO / f).read_text(encoding="utf-8") for f in ("botao.js", "botao-ui.js"))
    for numero in (mesa.LARGURA, mesa.ALTURA, mesa.BOCA, mesa.FORCA, mesa.CHOQUE):
        assert not re.search(rf"(?<![\d.]){numero}(?![\d.])", js), numero


def test_sala_viva_vale_mais_que_a_sumula():
    hub = BotaoFalso({"k7m2qx"}, {"k7m2qx-1": SUMULA}, publicas={"k7m2qx"}, cheias={"k7m2qx"})
    html = cliente(hub).get(f"{PAGINA}/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="lp-sumula"' not in html
    assert 'data-publica="1"' in html and 'data-cheia="1"' in html
    assert "data-salas-abertas" not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_sala_encerrada_mostra_a_sumula(caminho):
    resposta = cliente(BotaoFalso(sumulas={"k7m2qx-1": SUMULA})).get(f"{PAGINA}/s/{caminho}")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="lp-sumula"' in html and "botao.js" not in html
    assert "Ana venceu" in html and "12 jogadas" in html
    assert "<b>Zico</b> · Ana, na jogada 3" in html
    assert "<b>Zagueiro</b>, contra · &lt;Bia&gt;, na jogada 8" in html and "<Bia>" not in html
    assert "<b>Jacozinho</b> (folclórico)" in html


def test_sumula_de_wo_e_de_partida_anulada():
    def titulo(**muda):
        hub = BotaoFalso(sumulas={"x": SUMULA | muda})
        return cliente(hub).get(f"{PAGINA}/s/k7m2qx").text

    assert "Ana venceu por W.O." in titulo(wo=True)
    # closed while they still chose: no trio, no goal
    assert "Partida anulada" in titulo(vencedor=None, interrompida=True, trios=[[], []], gols=[])


def test_sala_inexistente_e_codigo():
    c = cliente(BotaoFalso(vivas={"k7m2qx"}))
    fechou = c.get(f"{PAGINA}/s/zzzzzz")
    assert fechou.status_code == 404 and "essa sala já fechou" in fechou.text.lower()
    entrar = c.get(f"{PAGINA}/entrar", params={"codigo": "K7M-2QX"}, follow_redirects=False)
    assert entrar.status_code == 303 and entrar.headers["location"] == f"{PAGINA}/s/k7m2qx"
    assert c.get(f"{PAGINA}/s/K7M2QX", follow_redirects=False).status_code == 301


def test_desligada_por_padrao_nao_aparece(store, mailer, clock):
    assert Settings.model_fields["BOTAO"].default is False
    app = make_client(store, mailer, clock)
    for caminho in (PAGINA, f"{PAGINA}/entrar", f"{PAGINA}/s/k7m2qx"):
        assert app.get(caminho).status_code == 404, caminho
    for pagina in ("/", "/jogos", "/jogos/mano"):
        assert "Futebol de Botão" not in app.get(pagina).text, pagina


def test_ligada_tem_cartao_aba_e_sala(store, mailer, clock):
    app = make_client(store, mailer, clock, BOTAO=True)
    assert f'href="{PAGINA}"' in app.get("/jogos").text
    assert f'href="{PAGINA}" aria-current="page">Futebol de Botão' in app.get(PAGINA).text
    corpo = {"apelido": "Ana", "time": "vasco", "publica": True}
    sala = app.post("/api/jogos/botao/salas", json=corpo).json()["id"]
    pagina = app.get(f"{PAGINA}/s/{sala}")
    assert pagina.status_code == 200 and f'data-sala="{sala}"' in pagina.text


def test_modulos_com_a_versao_dos_arquivos(store, mailer, clock):
    html = make_client(store, mailer, clock, BOTAO=True).get(PAGINA).text
    vistos, fila = set(), ["botao.js"]
    while fila:
        js = (ESTATICO / fila.pop()).read_text(encoding="utf-8")
        for nome in re.findall(r'(?:from |import\()"(?:\./|/static/geral/)([\w-]+\.js)"', js):
            if nome not in vistos:
                vistos.add(nome)
                fila.append(nome)
    assert {"botao-ui.js", "sala-de-dois.js", "trio-tela.js", "ganho.js"} <= vistos
    for nome in vistos:
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome
