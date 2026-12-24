"""Leilão pages: create, the live room, the súmula, the code, the flag and the import map."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from webkit import make_client

from geral.web.app import templates
from geral.web.leilao_paginas import paginas_leilao

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"

SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "rodadas": [
        [{"a": 0, "b": 1, "fantasma": False, "placar": [2, 1], "penaltis": None, "vencedor": 0}],
        [{"a": 1, "b": 0, "fantasma": False, "placar": [1, 1], "penaltis": [4, 3], "vencedor": 0}],
    ],
    "jogadores": [
        {
            "apelido": "Ana",
            "bot": False,
            "vidas": 4,
            "saldo": 3,
            "colocacao": 1,
            "time": [{"nome": "Zico (Arthur)", "clube": "flamengo", "posicao": "MEI", "forca": 95}],
        },
        {"apelido": "<Bia>", "bot": False, "vidas": 0, "saldo": -3, "colocacao": 2, "time": []},
    ],
    "destaques": {
        "china": {"lider": 0, "nome": "Zico (Arthur)", "forca": 95, "valor": 20},
        "caro": None,
    },
    "campeao": 0,
}


class LeilaoFalso:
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
    def fazer(hub: LeilaoFalso) -> TestClient:
        app = FastAPI()
        app.include_router(paginas_leilao(hub, render))
        return TestClient(app, base_url="https://geral.test")

    return fazer


def test_pagina_criar(cliente):
    html = cliente(LeilaoFalso()).get("/jogos/leilao").text
    assert "<h1>Leilão</h1>" in html and 'data-sala=""' in html
    assert "leilao.js" in html and "leilao.css" in html and 'type="module"' in html
    assert "Quem conhece futebol" in html  # the rules, behind the "?"


def test_sala_viva_abre_o_jogo(cliente):
    html = cliente(LeilaoFalso(vivas={"k7m2qx"}, publicas={"k7m2qx"})).get("/jogos/leilao/s/k7m2qx")
    assert 'data-sala="k7m2qx"' in html.text and 'data-publica="1"' in html.text


def test_sala_viva_vale_mais_que_a_sumula(cliente):
    hub = LeilaoFalso(vivas={"k7m2qx"}, sumulas={"k7m2qx-1": SUMULA})
    html = cliente(hub).get("/jogos/leilao/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="le-sumula"' not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_sala_encerrada_mostra_a_sumula(cliente, caminho):
    resposta = cliente(LeilaoFalso(sumulas={"k7m2qx-1": SUMULA})).get(f"/jogos/leilao/s/{caminho}")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="le-sumula"' in html and "leilao.js" not in html
    assert "Ana levou a sala" in html
    assert "&lt;Bia&gt;" in html and "<Bia>" not in html
    assert "Sala K7M2QX · partida 1" in html
    assert "pênaltis 4 × 3" in html
    assert "levou Zico (força 95) por 20." in html and "Pagou caro!" not in html
    assert "Zico 95" in html
    assert 'href="/jogos/leilao"' in html


def test_sala_inexistente_fechou(cliente):
    resposta = cliente(LeilaoFalso()).get("/jogos/leilao/s/zzzzzz")
    assert resposta.status_code == 404 and "essa sala já fechou" in resposta.text.lower()


def test_codigo_leva_a_sala(cliente):
    c = cliente(LeilaoFalso(vivas={"k7m2qx"}))
    entrar = c.get("/jogos/leilao/entrar", params={"codigo": "K7M-2QX"}, follow_redirects=False)
    assert entrar.status_code == 303
    assert entrar.headers["location"] == "/jogos/leilao/s/k7m2qx"
    maiusc = c.get("/jogos/leilao/s/K7M2QX", follow_redirects=False)
    assert maiusc.status_code == 301


def test_flag_desligada_404(store, mailer, clock):
    app = make_client(store, mailer, clock, LEILAO=False)
    for caminho in ("/jogos/leilao", "/jogos/leilao/entrar", "/jogos/leilao/s/k7m2qx"):
        assert app.get(caminho).status_code == 404, caminho


def test_flag_ligada_abre_a_sala_criada(store, mailer, clock):
    app = make_client(store, mailer, clock, LEILAO=True)
    sala = app.post("/api/jogos/leilao/salas", json={"apelido": "Ana"}).json()["id"]
    pagina = app.get(f"/jogos/leilao/s/{sala}")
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
    html = make_client(store, mailer, clock, LEILAO=True).get("/jogos/leilao").text
    assert '<script type="importmap">' in html
    modulos = _modulos_de("leilao.js")
    assert {"figurinha-ui.js", "retrato-3d.js", "boneco-3d.js"} <= modulos
    for nome in modulos:
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome


def test_cartao_e_aba_so_com_a_flag(store, mailer, clock):
    desligada = make_client(store, mailer, clock, LEILAO=False)
    assert 'href="/jogos/leilao"' not in desligada.get("/jogos").text
    assert 'href="/jogos/leilao"' not in desligada.get("/jogos/mano").text
    ligada = make_client(store, mailer, clock, LEILAO=True)
    jogos = ligada.get("/jogos").text
    assert "Leilão" in jogos and 'href="/jogos/leilao"' in jogos
    assert 'href="/jogos/leilao"' in ligada.get("/jogos/mano").text  # in every game's tabs
    propria = ligada.get("/jogos/leilao").text
    assert 'href="/jogos/leilao" aria-current="page">Leilão' in propria


def test_campeoes_na_pagina_do_jogo(cliente):
    hub = LeilaoFalso(vivas={"k7m2qx"}, campeoes=[{"apelido": "<Ana>", "titulos": 2}])
    html = cliente(hub).get("/jogos/leilao").text
    assert "Campeões do Leilão" in html and "&lt;Ana&gt;" in html and "2 títulos" in html
    assert "Por time" not in html
    assert "Campeões do" not in cliente(hub).get("/jogos/leilao/s/k7m2qx").text
    assert "Campeões do" not in cliente(LeilaoFalso()).get("/jogos/leilao").text


def test_erros_de_criar_e_entrar_em_portugues():
    """What the API refuses a form with is shown on the page: never the raw English reason."""
    js = (ESTATICO / "leilao.js").read_text(encoding="utf-8")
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


def test_a_venda_nao_troca_os_botoes_e_o_lance_e_o_que_se_viu():
    """A bid arriving between a tap's down and up must neither swallow the tap nor raise it."""
    js = (ESTATICO / "leilao.js").read_text(encoding="utf-8")
    venda = js[js.index("function telaVenda()") : js.index("/** The clock's bar")]
    assert venda.count("palco.innerHTML") == 1  # built once a game, then only patched
    assert 'addEventListener("pointerdown"' in js and "valor: visto_.valor" in js


def test_o_jogo_escolhido_para_assistir_vale_so_na_rodada():
    """Kept as "a:b", it came back rounds later over my own match, and the room waited for my
    "visto" until the deadline."""
    js = (ESTATICO / "leilao.js").read_text(encoding="utf-8")
    assert "chaveDoJogo(r) === assistindo" in js
    assert "assistindo = `${SALA}:${est.partida}:${est.rodada}:" in js


def test_a_partida_mostra_os_lances_do_figurinha():
    """Dono, 24/12: every goal on screen (it was two lances at most, and the score jumped)."""
    js = (ESTATICO / "leilao-partida.js").read_text(encoding="utf-8")
    assert "...lancesNaTela(r.lances), ...cobrancasDe(" in js
