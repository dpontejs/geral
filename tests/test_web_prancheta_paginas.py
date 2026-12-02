"""Prancheta pages: create a room, the live room, the súmula and the notice for a gone room."""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from geral.web.app import templates
from geral.web.prancheta_paginas import paginas_prancheta

SUMULA = {
    "id": "k7m2qx",
    "jogadores": [
        {"apelido": "Marquinho", "pontos": 31, "gols": 4, "assist": 3},
        {"apelido": "Zé da Geral", "pontos": 24, "gols": 3, "assist": 2},
    ],
    "lances": [
        {"desenhista": "Marquinho", "palavra": "Gol olímpico", "acertaram": ["Zé da Geral"]},
        {"desenhista": "Zé da Geral", "palavra": "Frasqueira", "acertaram": []},
    ],
}


class PranchetaFalsa:
    """Only what the pages ask of slice D's `Prancheta`."""

    def __init__(self, vivas=(), sumulas=None, publicas=()) -> None:
        self.vivas = set(vivas)
        self.sumulas = sumulas or {}
        self.publicas = set(publicas)

    def viva(self, sala_id: str) -> bool:
        return sala_id in self.vivas

    def publica(self, sala_id: str) -> bool:
        return sala_id in self.publicas

    def sumula(self, sala_id: str) -> dict | None:
        return self.sumulas.get(sala_id)


def render(request: Request, name: str, status: int = 200, **context):
    context.setdefault("public_url", "https://geral.test")
    context.setdefault("tabs", [])
    return templates.TemplateResponse(request, name, context, status_code=status)


@pytest.fixture
def cliente():
    def fazer(prancheta: PranchetaFalsa) -> TestClient:
        app = FastAPI()
        app.include_router(paginas_prancheta(prancheta, render))
        return TestClient(app, base_url="https://geral.test")

    return fazer


def test_pagina_de_criar(cliente):
    resposta = cliente(PranchetaFalsa()).get("/jogos/prancheta")
    assert resposta.status_code == 200
    html = resposta.text
    assert "<h1>Prancheta</h1>" in html
    assert 'data-sala=""' in html
    assert "prancheta.js" in html and "prancheta.css" in html


def test_sala_viva_abre_o_jogo(cliente):
    resposta = cliente(PranchetaFalsa(vivas={"k7m2qx"})).get("/jogos/prancheta/s/k7m2qx")
    assert resposta.status_code == 200
    assert 'data-sala="k7m2qx"' in resposta.text
    assert "prancheta.js" in resposta.text


def test_sala_encerrada_mostra_sumula(cliente):
    prancheta = PranchetaFalsa(sumulas={"k7m2qx": SUMULA})
    resposta = cliente(prancheta).get("/jogos/prancheta/s/k7m2qx")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="pr-sumula"' in html
    for nome in ("Marquinho", "Zé da Geral", "Gol olímpico", "Frasqueira"):
        assert nome in html
    assert "ninguém acertou" in html
    assert "<canvas" not in html  # the súmula never has a drawing
    assert "prancheta.js" not in html  # nothing live on the súmula


def test_sala_viva_vale_mais_que_sumula(cliente):
    """At the end the room stays open for another game (2026-11-25): its link is the live room."""
    prancheta = PranchetaFalsa(vivas={"k7m2qx"}, sumulas={"k7m2qx": SUMULA})
    html = cliente(prancheta).get("/jogos/prancheta/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="pr-sumula"' not in html


def test_sumula_de_cada_partida_no_seu_link(cliente):
    sumula = SUMULA | {"id": "k7m2qx-2", "sala": "k7m2qx", "partida": 2}
    prancheta = PranchetaFalsa(vivas={"k7m2qx"}, sumulas={"k7m2qx-2": sumula})
    html = cliente(prancheta).get("/jogos/prancheta/s/k7m2qx-2").text
    assert 'id="pr-sumula"' in html
    assert "Sala k7m2qx · partida 2" in html
    assert "https://geral.test/jogos/prancheta/s/k7m2qx-2" in html


def test_sala_inexistente_mostra_aviso(cliente):
    resposta = cliente(PranchetaFalsa()).get("/jogos/prancheta/s/ZZZZZZ")
    assert resposta.status_code == 404
    assert "essa sala já fechou" in resposta.text.lower()
    assert "servidor" not in resposta.text  # no ops talk to fans
    assert "Nova sala" in resposta.text
    assert 'href="/jogos/prancheta"' in resposta.text


def test_apelidos_da_sumula_escapados(cliente):
    sumula = SUMULA | {
        "jogadores": [{"apelido": "<b>x</b>", "pontos": 1, "gols": 1, "assist": 0}],
        "lances": [],
    }
    html = cliente(PranchetaFalsa(sumulas={"aaaaaa": sumula})).get("/jogos/prancheta/s/aaaaaa")
    assert "<b>x</b>" not in html.text
    assert "&lt;b&gt;x&lt;/b&gt;" in html.text


def test_app_liga_as_paginas_ao_servidor(store, mailer, clock):
    """In the real app: a room created by the API opens the game at its short link."""
    from webkit import make_client

    app = make_client(store, mailer, clock)
    sala = app.post("/api/jogos/prancheta/salas", json={"apelido": "Marquinho", "rodadas": 1})
    assert sala.status_code == 201
    pagina = app.get(f"/jogos/prancheta/s/{sala.json()['id']}")
    assert pagina.status_code == 200
    assert f'data-sala="{sala.json()["id"]}"' in pagina.text
    assert app.get("/jogos/prancheta").status_code == 200
    assert app.get("/jogos/prancheta/s/zzzzzz").status_code == 404


def test_prancheta_aparece_em_jogos_e_nas_abas(store, mailer, clock):
    """The hub lists the Prancheta as free play and every game's tabs link to it."""
    from webkit import make_client

    app = make_client(store, mailer, clock)
    jogos = app.get("/jogos").text
    assert "Prancheta" in jogos and 'href="/jogos/prancheta"' in jogos
    assert "#None" not in jogos
    aba = app.get("/jogos/velha").text
    assert 'href="/jogos/prancheta"' in aba
    propria = app.get("/jogos/prancheta").text
    assert 'href="/jogos/prancheta" aria-current="page">Prancheta' in propria


def test_quadro_sem_marcacoes_do_campo():
    """The board is plain: pitch lines would hand out words like "meia-lua" or "escanteio"."""
    from pathlib import Path

    import geral

    js = (Path(geral.__file__).parent / "static/geral/prancheta.js").read_text()
    assert 'class="campo"' not in js


def test_entrar_com_codigo_leva_a_sala(cliente):
    """Like the Gartic: the room's 6-character code typed on the create page (dev, 2026-11-26)."""
    c = cliente(PranchetaFalsa(vivas={"k7m2qx"}))
    for digitado in ("k7m2qx", " K7M2QX ", "k7m-2qx", "K7M 2QX"):
        resposta = c.get(
            "/jogos/prancheta/entrar", params={"codigo": digitado}, follow_redirects=False
        )
        assert resposta.status_code == 303, digitado
        assert resposta.headers["location"] == "/jogos/prancheta/s/k7m2qx"


def test_codigo_invalido_avisa_e_volta(cliente):
    for digitado in ("", "abc", "k7m2q1", "k7m2qxx"):
        resposta = cliente(PranchetaFalsa()).get(
            "/jogos/prancheta/entrar", params={"codigo": digitado}
        )
        assert resposta.status_code == 404, digitado
        assert "código" in resposta.text.lower()
        assert 'href="/jogos/prancheta"' in resposta.text


def test_link_com_codigo_em_maiusculas_funciona(cliente):
    resposta = cliente(PranchetaFalsa(vivas={"k7m2qx"})).get(
        "/jogos/prancheta/s/K7M2QX", follow_redirects=False
    )
    assert resposta.status_code == 301
    assert resposta.headers["location"] == "/jogos/prancheta/s/k7m2qx"


def test_texto_da_sala_segue_o_tipo_e_a_lista_so_na_de_criar(cliente):
    prancheta = PranchetaFalsa(vivas={"k7m2qx", "abc234"}, publicas={"abc234"})
    criar = cliente(prancheta).get("/jogos/prancheta").text
    assert "Sala privada por padrão" in criar
    assert 'data-salas-abertas data-jogo="prancheta"' in criar and "salas-abertas.js" in criar
    privada = cliente(prancheta).get("/jogos/prancheta/s/k7m2qx").text
    assert "Sala privada: só entra quem tem o link ou o código, e o anfitrião aprova." in privada
    assert "data-salas-abertas" not in privada
    publica = cliente(prancheta).get("/jogos/prancheta/s/abc234").text
    assert "Sala pública: aparece nas salas abertas e qualquer um entra." in publica
    assert 'data-publica="1"' in publica
