"""Linha de Passe pages: create, the live room, the súmula, the code and the flag."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from webkit import make_client

from geral.config import Settings
from geral.web.app import templates
from geral.web.linha_paginas import paginas_linha

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
PAGINA = "/jogos/linha-de-passe"


def _passo(nome: str, por: int | None, como: str, clube=None, ano=None) -> dict:
    jogador = {"id": "Q1", "nome": nome, "anos": [1990, 2000]}
    return {"jogador": jogador, "por": por, "como": como, "clube": clube, "ano": ano}


SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "linhas": [
        [
            _passo("Figo", None, "comeco"),
            _passo("Zidane", 0, "passe", "Real Madrid", 2001),
            _passo("Zidane", 1, "maestro"),
            _passo("Helguera", 0, "var", "Real Madrid"),
        ],
        [_passo("Romário", None, "comeco"), _passo("Bebeto", 1, "driblador")],
    ],
    "passes": 2,
    "ajudas": [{"jogador": 1, "id": "palmeiras-ademir", "estilo": "maestro"}],
    "jogadores": [{"apelido": "Ana", "bot": False}, {"apelido": "<Bia>", "bot": False}],
    "placar": [2, 0],
    "vencedor": 0,
    "wo": False,
    "interrompida": False,
}


class LinhaFalsa:
    """Only what the pages ask of the server's hub."""

    def __init__(self, vivas=(), sumulas=None, publicas=(), cheias=()) -> None:
        self.vivas, self.publicas, self.cheias = set(vivas), set(publicas), set(cheias)
        self.sumulas = sumulas or {}

    def viva(self, sala_id: str) -> bool:
        return sala_id in self.vivas

    def publica(self, sala_id: str) -> bool:
        return sala_id in self.publicas

    def cheia(self, sala_id: str) -> bool:
        return sala_id in self.cheias

    def sumula(self, id_: str) -> dict | None:
        return next((s for s in self.sumulas.values() if id_ in (s["id"], s["sala"])), None)


def render(request: Request, name: str, status: int = 200, **context):
    context.setdefault("public_url", "https://geral.test")
    context.setdefault("tabs", [])
    return templates.TemplateResponse(request, name, context, status_code=status)


def cliente(hub: LinhaFalsa) -> TestClient:
    app = FastAPI()
    app.include_router(paginas_linha(hub, render))
    return TestClient(app, base_url="https://geral.test")


def test_pagina_criar():
    html = cliente(LinhaFalsa()).get(PAGINA).text
    assert "<h1>Linha de Passe</h1>" in html and 'data-sala=""' in html
    assert "linha.js" in html and "linha.css" in html
    assert "mesmo clube no mesmo ano" in html  # the rules, behind the "?"
    assert "CC BY-SA" in html and "CC0" in html
    assert 'data-jogo="linha-de-passe"' in html  # its open rooms
    assert '"flamengo-zico"' in html and "flamengo-gabigol" not in html  # off the air


def test_sala_viva_vale_mais_que_a_sumula():
    hub = LinhaFalsa({"k7m2qx"}, {"k7m2qx-1": SUMULA}, publicas={"k7m2qx"}, cheias={"k7m2qx"})
    html = cliente(hub).get(f"{PAGINA}/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="lp-sumula"' not in html
    assert 'data-publica="1"' in html and 'data-cheia="1"' in html
    assert "data-salas-abertas" not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_sala_encerrada_mostra_a_sumula(caminho):
    resposta = cliente(LinhaFalsa(sumulas={"k7m2qx-1": SUMULA})).get(f"{PAGINA}/s/{caminho}")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="lp-sumula"' in html and "linha.js" not in html
    assert "Ana venceu" in html and "2 passes em 2 linhas" in html
    assert "&lt;Bia&gt; pulou a vez" in html and "<Bia>" not in html
    assert "Real Madrid, 2001" in html and "Real Madrid, pelo VAR" in html
    assert "Ademir da Guia (maestro)" in html
    assert 'aria-label="0 de 3 vidas"' in html


def test_sumula_de_wo_e_de_partida_interrompida():
    wo = SUMULA | {"wo": True, "placar": [3, 3]}
    assert (
        "Ana venceu por W.O."
        in cliente(LinhaFalsa(sumulas={"x": wo})).get(f"{PAGINA}/s/k7m2qx").text
    )
    parada = SUMULA | {"vencedor": None, "interrompida": True}
    assert (
        "Partida interrompida"
        in cliente(LinhaFalsa(sumulas={"x": parada})).get(f"{PAGINA}/s/k7m2qx").text
    )


def test_sala_inexistente_e_codigo():
    c = cliente(LinhaFalsa(vivas={"k7m2qx"}))
    fechou = c.get(f"{PAGINA}/s/zzzzzz")
    assert fechou.status_code == 404 and "essa sala já fechou" in fechou.text.lower()
    entrar = c.get(f"{PAGINA}/entrar", params={"codigo": "K7M-2QX"}, follow_redirects=False)
    assert entrar.status_code == 303 and entrar.headers["location"] == f"{PAGINA}/s/k7m2qx"
    assert c.get(f"{PAGINA}/entrar", params={"codigo": "x"}).status_code == 404
    assert c.get(f"{PAGINA}/s/K7M2QX", follow_redirects=False).status_code == 301


def test_desligada_por_padrao_nao_aparece(store, mailer, clock):
    assert Settings.model_fields["LINHA"].default is False
    app = make_client(store, mailer, clock)
    for caminho in (PAGINA, f"{PAGINA}/entrar", f"{PAGINA}/s/k7m2qx", "/api/jogos/linha/clubes"):
        assert app.get(caminho).status_code == 404, caminho
    for pagina in ("/", "/jogos", "/jogos/mano", "/jogos/craque-do-dia"):
        html = app.get(pagina).text
        assert "Linha de Passe" not in html and "linha-de-passe" not in html, pagina


def test_ligada_tem_cartao_aba_e_sala(store, mailer, clock):
    app = make_client(store, mailer, clock, LINHA=True)
    assert f'href="{PAGINA}"' in app.get("/jogos").text
    assert f'href="{PAGINA}"' in app.get("/jogos/mano").text
    assert f'href="{PAGINA}" aria-current="page">Linha de Passe' in app.get(PAGINA).text
    sala = app.post("/api/jogos/linha/salas", json={"apelido": "Ana", "publica": True}).json()["id"]
    pagina = app.get(f"{PAGINA}/s/{sala}")
    assert pagina.status_code == 200 and f'data-sala="{sala}"' in pagina.text
    aberta = app.get("/api/jogos/salas-abertas", params={"jogo": "linha-de-passe"}).json()
    assert aberta["salas"][0]["link"] == f"{PAGINA}/s/{sala}"


def test_modulos_com_a_versao_dos_arquivos(store, mailer, clock):
    html = make_client(store, mailer, clock, LINHA=True).get(PAGINA).text
    vistos, fila = set(), ["linha.js"]
    while fila:
        js = (ESTATICO / fila.pop()).read_text(encoding="utf-8")
        for nome in re.findall(r'(?:from |import\()"(?:\./|/static/geral/)([\w-]+\.js)"', js):
            if nome not in vistos:
                vistos.add(nome)
                fila.append(nome)
    assert "linha-ui.js" in vistos and "ganho.js" in vistos
    for nome in vistos:
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome


def test_contra_o_bot_avisa_com_um_toque_e_sem_clube():
    js = (ESTATICO / "linha.js").read_text(encoding="utf-8")
    aviso = js[js.index("async function avisar(") : js.index("async function sair(")]
    assert '"avisar"' in aviso and "clube" not in aviso
    assert "Avisar que está errado" in js and "Anotado, obrigado" in js
    regras = cliente(LinhaFalsa()).get(PAGINA).text
    assert "avise com um toque" in regras


def test_a_partida_e_montada_uma_vez_e_so_remendada():
    """An `estado` arriving while someone types must not touch the field."""
    js = (ESTATICO / "linha.js").read_text(encoding="utf-8")
    jogo = js[js.index("function telaJogo()") : js.index("function alerta(")]
    assert "innerHTML" not in jogo and "mostrar(" not in jogo and "montarJogo()" in jogo
