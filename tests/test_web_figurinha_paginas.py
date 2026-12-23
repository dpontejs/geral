"""Figurinha pages: create, the live room, the súmula, the code, the flag and the import map."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from webkit import make_client

from geral.web.app import templates
from geral.web.figurinha_paginas import paginas_figurinha

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"

SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "rodadas": [
        [{"a": 0, "b": 1, "fantasma": False, "placar": [2, 1], "penaltis": None, "vencedor": 0}],
        [{"a": 1, "b": 0, "fantasma": False, "placar": [1, 1], "penaltis": [4, 3], "vencedor": 0}],
        [{"a": 0, "b": None, "fantasma": True, "placar": [0, 2], "penaltis": None, "vencedor": 1}],
    ],
    "jogadores": [
        {"apelido": "Ana", "bot": False, "vidas": 4, "saldo": 3, "colocacao": 1},
        {"apelido": "<Bia>", "bot": False, "vidas": 0, "saldo": -3, "colocacao": 2},
    ],
    "campeao": 0,
}


class FigurinhaFalso:
    """Only what the pages ask of the server's hub."""

    def __init__(self, vivas=(), sumulas=None, publicas=(), campeoes=()) -> None:
        self.vivas = set(vivas)
        self.publicas = set(publicas)
        self.sumulas = sumulas or {}
        self._campeoes = list(campeoes)

    def campeoes(self) -> dict[str, list[dict]]:
        return {"apelidos": self._campeoes, "times": []}

    def viva(self, sala_id: str) -> bool:
        return sala_id in self.vivas

    def publica(self, sala_id: str) -> bool:
        return sala_id in self.publicas

    def sumula(self, id_: str) -> dict | None:
        if id_ in self.sumulas:
            return self.sumulas[id_]
        da_sala = [s for s in self.sumulas.values() if s.get("sala") == id_]
        return da_sala[-1] if da_sala else None


def render(request: Request, name: str, status: int = 200, **context):
    context.setdefault("public_url", "https://geral.test")
    context.setdefault("tabs", [])
    return templates.TemplateResponse(request, name, context, status_code=status)


@pytest.fixture
def cliente():
    def fazer(hub: FigurinhaFalso) -> TestClient:
        app = FastAPI()
        app.include_router(paginas_figurinha(hub, render))
        return TestClient(app, base_url="https://geral.test")

    return fazer


def test_pagina_criar(cliente):
    html = cliente(FigurinhaFalso()).get("/jogos/figurinha").text
    assert "<h1>Figurinha</h1>" in html and 'data-sala=""' in html
    assert "figurinha.js" in html and "figurinha.css" in html and 'type="module"' in html
    assert "pacotinho" in html  # the rules, behind the "?"


def test_sala_viva_abre_o_jogo(cliente):
    html = cliente(FigurinhaFalso(vivas={"k7m2qx"}, publicas={"k7m2qx"})).get(
        "/jogos/figurinha/s/k7m2qx"
    )
    assert 'data-sala="k7m2qx"' in html.text and 'data-publica="1"' in html.text


def test_sala_viva_vale_mais_que_a_sumula(cliente):
    hub = FigurinhaFalso(vivas={"k7m2qx"}, sumulas={"k7m2qx-1": SUMULA})
    html = cliente(hub).get("/jogos/figurinha/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="fg-sumula"' not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_sala_encerrada_mostra_a_sumula(cliente, caminho):
    resposta = cliente(FigurinhaFalso(sumulas={"k7m2qx-1": SUMULA})).get(
        f"/jogos/figurinha/s/{caminho}"
    )
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="fg-sumula"' in html and "figurinha.js" not in html
    assert "Ana levou a sala" in html
    assert "&lt;Bia&gt;" in html and "<Bia>" not in html
    assert "Sala K7M2QX · partida 1" in html
    assert "pênaltis 4 × 3" in html and "Fantasma" in html
    assert 'href="/jogos/figurinha"' in html


def test_sala_inexistente_fechou(cliente):
    resposta = cliente(FigurinhaFalso()).get("/jogos/figurinha/s/zzzzzz")
    assert resposta.status_code == 404 and "essa sala já fechou" in resposta.text.lower()


def test_codigo_leva_a_sala(cliente):
    c = cliente(FigurinhaFalso(vivas={"k7m2qx"}))
    entrar = c.get("/jogos/figurinha/entrar", params={"codigo": "K7M-2QX"}, follow_redirects=False)
    assert entrar.status_code == 303
    assert entrar.headers["location"] == "/jogos/figurinha/s/k7m2qx"
    maiusc = c.get("/jogos/figurinha/s/K7M2QX", follow_redirects=False)
    assert maiusc.status_code == 301


def test_flag_desligada_404(store, mailer, clock):
    app = make_client(store, mailer, clock, FIGURINHA=False)
    for caminho in ("/jogos/figurinha", "/jogos/figurinha/entrar", "/jogos/figurinha/s/k7m2qx"):
        assert app.get(caminho).status_code == 404, caminho


def test_flag_ligada_abre_a_sala_criada(store, mailer, clock):
    app = make_client(store, mailer, clock, FIGURINHA=True)
    sala = app.post("/api/jogos/figurinha/salas", json={"apelido": "Ana"}).json()["id"]
    pagina = app.get(f"/jogos/figurinha/s/{sala}")
    assert pagina.status_code == 200 and f'data-sala="{sala}"' in pagina.text


def _modulos_de(inicio: str) -> set[str]:
    vistos: set[str] = set()
    fila = [inicio]
    while fila:
        texto = (ESTATICO / fila.pop()).read_text(encoding="utf-8")
        for nome in re.findall(r'(?:from |import\()"(?:\./|/static/geral/)([\w-]+\.js)"', texto):
            if nome not in vistos:
                vistos.add(nome)
                fila.append(nome)
    return vistos


def test_cena_importada_com_a_versao_dos_arquivos(store, mailer, clock):
    html = make_client(store, mailer, clock, FIGURINHA=True).get("/jogos/figurinha").text
    assert '<script type="importmap">' in html
    modulos = _modulos_de("figurinha.js")
    assert {"figurinha-ui.js", "retrato-3d.js", "boneco-3d.js"} <= modulos
    for nome in modulos:
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome


def test_cartao_e_aba_so_com_a_flag(store, mailer, clock):
    desligada = make_client(store, mailer, clock, FIGURINHA=False)
    assert 'href="/jogos/figurinha"' not in desligada.get("/jogos").text
    assert 'href="/jogos/figurinha"' not in desligada.get("/jogos/mano").text
    ligada = make_client(store, mailer, clock, FIGURINHA=True)
    jogos = ligada.get("/jogos").text
    assert "Figurinha" in jogos and 'href="/jogos/figurinha"' in jogos
    assert 'href="/jogos/figurinha"' in ligada.get("/jogos/mano").text  # in every game's tabs
    propria = ligada.get("/jogos/figurinha").text
    assert 'href="/jogos/figurinha" aria-current="page">Figurinha' in propria


def test_campeoes_na_pagina_do_jogo(cliente):
    hub = FigurinhaFalso(vivas={"k7m2qx"}, campeoes=[{"apelido": "<Ana>", "titulos": 2}])
    html = cliente(hub).get("/jogos/figurinha").text
    assert "Campeões do Figurinha" in html and "&lt;Ana&gt;" in html and "2 títulos" in html
    assert "Por time" not in html
    assert "Campeões do" not in cliente(hub).get("/jogos/figurinha/s/k7m2qx").text
    assert "Campeões do" not in cliente(FigurinhaFalso()).get("/jogos/figurinha").text


def test_erros_de_criar_e_entrar_em_portugues():
    """What the API refuses a form with is shown on the page: never the raw English reason."""
    js = (ESTATICO / "figurinha.js").read_text(encoding="utf-8")
    for motivo in (
        "too many rooms, try later",
        "room not found",
        "room is full",
        "the game already started",
        "nickname already in the room",
        "nickname must have 2 to 16 characters",
        "nickname not allowed",
    ):
        assert f'"{motivo}": "' in js, motivo
    assert "?? r.json?.erro ??" not in js  # an unknown reason falls to the generic message


def test_fim_do_jogo_nao_compara_o_resultado_por_identidade():
    """Every `estado` brings new objects: compared by identity, a player whose rival finished first
    never said "visto", and the whole room waited for the deadline (dev, 2026-12-23)."""
    js = (ESTATICO / "figurinha.js").read_text(encoding="utf-8")
    assert "=== meuJogo()" not in js
    assert "if (meu) avisarVisto(LEITURA_MS);" in js
