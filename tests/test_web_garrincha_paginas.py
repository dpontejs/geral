"""Garrincha pages: create a room, the live room, the súmula, the flag and the import map."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from webkit import make_client

from geral.web.app import templates
from geral.web.garrincha_paginas import paginas_garrincha, resenha

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"

SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "jogadores": [
        {"apelido": "Mané", "bot": False, "time": "flamengo", "time_nome": "Flamengo"},
        {"apelido": "Nilton", "bot": False, "time": "vasco", "time_nome": "Vasco"},
    ],
    "posses": [
        {
            "atacante": 0,
            "duelos": [
                {"drible": "caneta", "bote": "esquerda", "passagem": "estilo"},
                {"drible": "direita", "bote": "esquerda", "passagem": "limpo"},
            ],
            "resultado": "gol",
        },
        {
            "atacante": 1,
            "duelos": [{"drible": "esquerda", "bote": "esquerda", "passagem": "rouba"}],
            "resultado": "roubada",
        },
        {
            "atacante": 0,
            "duelos": [
                {"drible": "esquerda", "bote": "de_pe", "passagem": "apertado"},
                {"drible": "direita", "bote": "esquerda", "passagem": "limpo"},
            ],
            "resultado": "defesa",
        },
    ],
    "placar": [1, 0],
    "vencedor": 0,
    "wo": False,
}


class GarrinchaFalso:
    """Only what the pages ask of the server's hub."""

    def __init__(self, vivas=(), sumulas=None, cheias=(), publicas=()) -> None:
        self.vivas = set(vivas)
        self.publicas = set(publicas)
        self.sumulas = sumulas or {}
        self.cheias = set(cheias)

    def cheia(self, sala_id: str) -> bool:
        return sala_id in self.cheias

    def viva(self, sala_id: str) -> bool:
        return sala_id in self.vivas

    def publica(self, sala_id: str) -> bool:
        return sala_id in self.publicas

    def campeoes(self) -> dict[str, list[dict]]:
        return {"apelidos": [], "times": []}  # no tournament won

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
    def fazer(garrincha: GarrinchaFalso) -> TestClient:
        app = FastAPI()
        app.include_router(paginas_garrincha(garrincha, render))
        return TestClient(app, base_url="https://geral.test")

    return fazer


def test_pagina_de_criar_abre(cliente):
    html = cliente(GarrinchaFalso()).get("/jogos/garrincha").text
    assert "<h1>Garrincha</h1>" in html
    assert 'data-sala=""' in html
    assert "garrincha.js" in html and "garrincha.css" in html and "mano.css" in html
    assert 'type="module"' in html
    assert 'data-game="garrincha" data-sozinho="nao"' in html  # taught while played
    assert "caneta" in html  # the rules, behind the "?"


def test_link_de_sala_viva_abre_o_jogo(cliente):
    c = cliente(GarrinchaFalso(vivas={"k7m2qx"}, cheias={"k7m2qx"}))
    html = c.get("/jogos/garrincha/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'data-cheia="1"' in html


def test_sala_viva_vale_mais_que_sumula(cliente):
    g = GarrinchaFalso(vivas={"k7m2qx"}, sumulas={"k7m2qx-1": SUMULA})
    html = cliente(g).get("/jogos/garrincha/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="gr-sumula"' not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_link_de_sala_encerrada_mostra_a_sumula(cliente, caminho):
    resposta = cliente(GarrinchaFalso(sumulas={"k7m2qx-1": SUMULA})).get(
        f"/jogos/garrincha/s/{caminho}"
    )
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="gr-sumula"' in html
    assert "Mané (Flamengo) venceu" in html
    assert "FLAMENGO × VASCO" in html
    assert "Sala K7M2QX · partida 1" in html
    assert "https://geral.test/jogos/garrincha/s/k7m2qx-1" in html
    assert "garrincha.js" not in html
    assert 'href="/jogos/garrincha"' in html
    # Mané: 2 possessions, 2 shots, 4 dribbles, 1 nutmeg, 1 goal
    assert "<td>2</td><td>2</td><td>4</td><td>1</td>" in html


def test_resenha_conta_cada_posse():
    assert resenha(SUMULA) == [
        {"posses": 2, "chutes": 2, "gols": 1, "dribles": 4, "canetas": 1},
        {"posses": 1, "chutes": 0, "gols": 0, "dribles": 0, "canetas": 0},
    ]
    assert resenha({}) == [{"posses": 0, "chutes": 0, "gols": 0, "dribles": 0, "canetas": 0}] * 2


def test_sumula_por_wo_contra_o_bot_e_escapada(cliente):
    sumula = SUMULA | {
        "jogadores": [
            {"apelido": "<b>x</b>", "bot": False},
            {"apelido": "Bot difícil", "bot": True},
        ],
        "placar": [0, 0],
        "vencedor": 1,
        "wo": True,
        "posses": [],
    }
    html = cliente(GarrinchaFalso(sumulas={"k7m2qx-1": sumula})).get("/jogos/garrincha/s/k7m2qx-1")
    assert "Bot difícil venceu por W.O." in html.text
    assert "<b>x</b>" not in html.text and "&lt;b&gt;x&lt;/b&gt;" in html.text


def test_sala_inexistente_mostra_aviso(cliente):
    resposta = cliente(GarrinchaFalso()).get("/jogos/garrincha/s/zzzzzz")
    assert resposta.status_code == 404
    assert "essa sala já fechou" in resposta.text.lower()
    assert 'href="/jogos/garrincha"' in resposta.text


def test_codigo_leva_a_sala_e_maiusculas_redirecionam(cliente):
    c = cliente(GarrinchaFalso(vivas={"k7m2qx"}))
    entrar = c.get(
        "/jogos/garrincha/entrar", params={"codigo": " K7M-2QX "}, follow_redirects=False
    )
    assert entrar.status_code == 303 and entrar.headers["location"] == "/jogos/garrincha/s/k7m2qx"
    assert c.get("/jogos/garrincha/entrar", params={"codigo": "abc"}).status_code == 404
    maiusc = c.get("/jogos/garrincha/s/K7M2QX", follow_redirects=False)
    assert maiusc.status_code == 301 and maiusc.headers["location"] == "/jogos/garrincha/s/k7m2qx"


def test_flag_desligada_esconde_paginas_e_cartao(store, mailer, clock):
    app = make_client(store, mailer, clock, GARRINCHA=False)
    for caminho in ("/jogos/garrincha", "/jogos/garrincha/entrar", "/jogos/garrincha/s/k7m2qx"):
        assert app.get(caminho).status_code == 404, caminho
    assert 'href="/jogos/garrincha"' not in app.get("/jogos").text
    assert 'href="/jogos/garrincha"' not in app.get("/jogos/mano").text


def test_flag_ligada_liga_paginas_api_e_cartao(store, mailer, clock):
    app = make_client(store, mailer, clock, GARRINCHA=True)
    sala = app.post("/api/jogos/garrincha/salas", json={"apelido": "Mané", "time": "flamengo"})
    assert sala.status_code == 201
    pagina = app.get(f"/jogos/garrincha/s/{sala.json()['id']}")
    assert pagina.status_code == 200 and f'data-sala="{sala.json()["id"]}"' in pagina.text
    jogos = app.get("/jogos").text
    assert "Garrincha" in jogos and 'href="/jogos/garrincha"' in jogos
    assert 'href="/jogos/garrincha"' in app.get("/jogos/mano").text  # in every game's tabs
    propria = app.get("/jogos/garrincha").text
    assert 'href="/jogos/garrincha" aria-current="page">Garrincha' in propria


def test_cena_importada_com_a_versao_dos_arquivos(store, mailer, clock):
    """Every module garrincha.js pulls in, however deep, is pinned to the deploy's version."""
    html = make_client(store, mailer, clock, GARRINCHA=True).get("/jogos/garrincha").text
    assert '<script type="importmap">' in html
    modulos = _modulos_de("garrincha.js")
    assert {"garrincha-cena.js", "animacao-drible-3d.js", "bola-3d.js", "campo-3d.js"} <= modulos
    for nome in modulos:
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome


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


def test_texto_da_sala_segue_o_tipo_e_a_lista_so_na_de_criar(cliente):
    garrincha = GarrinchaFalso(vivas={"k7m2qx", "abc234"}, publicas={"abc234"})
    criar = cliente(garrincha).get("/jogos/garrincha").text
    assert (
        "Sala privada por padrão" in criar and 'data-salas-abertas data-jogo="garrincha"' in criar
    )
    privada = cliente(garrincha).get("/jogos/garrincha/s/k7m2qx").text
    assert "e o anfitrião aprova." in privada and "data-salas-abertas" not in privada
    assert 'data-publica=""' in privada
    publica = cliente(garrincha).get("/jogos/garrincha/s/abc234").text
    assert "Sala pública: aparece nas salas abertas" in publica and 'data-publica="1"' in publica


def test_pagina_trata_o_pedido_de_entrada():
    js = (ESTATICO / "garrincha.js").read_text()
    for trecho in (
        "publica })",
        'data-resposta="aceitar"',
        'data-resposta="recusar"',
        '"recusado"',
        'est.fase === "pedido"',
        "est.pedido",
    ):
        assert trecho in js


def test_selecao_vem_com_os_escudos_e_importa_so_o_boneco(cliente):
    """The selection's grid comes from the template (the 16-bit crests); selecao.js only imports the
    player from boneco-3d.js, never the scene's own modules (docs/features/mano-selecao.md)."""
    html = cliente(GarrinchaFalso(vivas={"k7m2qx"})).get("/jogos/garrincha/s/k7m2qx").text
    grade = re.search(r'<script type="application/json" id="mn-times">(.*?)</script>', html)
    assert grade is not None
    assert "/static/geral/escudos-16bit/flamengo.png" in grade.group(1)
    assert "/static/geral/selecao.css" in html and "selecao.js" in _modulos_de("garrincha.js")
    texto = (ESTATICO / "selecao.js").read_text(encoding="utf-8")
    do_boneco = re.search(r'import \{([^}]*)\} from "\./boneco-3d\.js"', texto)
    assert do_boneco is not None
    assert {n.strip() for n in do_boneco.group(1).split(",")} == {
        "aplicarVisual",
        "descansar",
        "largarJogador",
        "montarJogador",
        "uniforme",
        "vestirJogador",
    }
    assert not re.search(r'from "\./(animacao-3d|campo-3d)\.js"', texto)


# ---- the tournament (docs/features/mano-torneio.md, "Também do Garrincha") ---------------------

LADO = {"apelido": "Mané", "bot": False, "time": "flamengo", "time_nome": "Flamengo"}
CHAVE_FIM = {
    "fase": "fim",
    "proxima_em": None,
    "dono": 0,
    "inscritos": [],
    "jogos": [
        {
            "id": "k3x9q2-f1",
            "fase": "final",
            "a": LADO | {"jogador": 0},
            "b": LADO | {"jogador": 3, "apelido": "Bot 1", "bot": True, "time": "csa"},
            "placar": [3, 1],
            "serie": [[True, True, False, True], [False, True, False]],
            "situacao": "fim",
            "vencedor": 0,
            "sumula": "k3x9q2-f1-1",
        },
    ],
    "campeao": LADO | {"jogador": 0},
}
SUMULA_TORNEIO = {"id": "k3x9q2-t", "sala": "k3x9q2", "tipo": "torneio", "chave": CHAVE_FIM,
                  "campeao": CHAVE_FIM["campeao"]}  # fmt: skip


def _com_torneio(torneio: GarrinchaFalso | None) -> TestClient:
    app = FastAPI()
    app.include_router(paginas_garrincha(GarrinchaFalso(), render, torneio))
    return TestClient(app, base_url="https://geral.test")


def test_torneio_sem_a_flag_nao_existe():
    assert _com_torneio(None).get("/jogos/garrincha/t/k3x9q2").status_code == 404
    assert 'data-torneio=""' in _com_torneio(None).get("/jogos/garrincha").text


def test_torneio_vivo_abre_o_jogo_lendo_a_api_do_torneio():
    cliente = _com_torneio(GarrinchaFalso(vivas={"k3x9q2"}))
    html = cliente.get("/jogos/garrincha/t/k3x9q2").text
    assert 'data-sala="k3x9q2"' in html and "garrincha.js" in html
    assert 'data-api="/api/jogos/garrincha/torneios"' in html and 'data-pagina="t"' in html
    assert 'id="mn-torneio"' in html
    criar = cliente.get("/jogos/garrincha").text
    assert 'data-torneio="1"' in criar and 'data-api="/api/jogos/garrincha"' in criar


def test_codigo_de_torneio_vai_para_a_pagina_do_torneio():
    cliente = _com_torneio(GarrinchaFalso(vivas={"k3x9q2"}))
    resposta = cliente.get("/jogos/garrincha/s/k3x9q2", follow_redirects=False)
    assert resposta.status_code == 303
    assert resposta.headers["location"] == "/jogos/garrincha/t/k3x9q2"


def test_torneio_encerrado_mostra_a_sumula_com_a_chave_e_os_jogos():
    cliente = _com_torneio(GarrinchaFalso(sumulas={"k3x9q2-t": SUMULA_TORNEIO}))
    resposta = cliente.get("/jogos/garrincha/t/k3x9q2")
    assert resposta.status_code == 200
    html = resposta.text
    assert "Torneio do Garrincha" in html and "Flamengo campeão" in html
    assert 'href="/jogos/garrincha/s/k3x9q2-f1-1"' in html  # each match's own súmula
    assert "mano-torneio.js" in html and "garrincha.js" not in html
    assert "/jogos/mano" not in html


def test_torneio_que_nao_existe_404():
    assert _com_torneio(GarrinchaFalso()).get("/jogos/garrincha/t/zzzzzz").status_code == 404


def test_flag_do_torneio_liga_a_pagina(store, mailer, clock):
    app = make_client(store, mailer, clock, GARRINCHA=True, GARRINCHA_TORNEIO=True)
    criado = app.post(
        "/api/jogos/garrincha/torneios/salas", json={"apelido": "Mané", "time": "flamengo"}
    ).json()
    pagina = app.get(f"/jogos/garrincha/t/{criado['id']}")
    assert pagina.status_code == 200 and 'data-pagina="t"' in pagina.text
    desligada = make_client(store, mailer, clock, GARRINCHA=True)
    assert desligada.get(f"/jogos/garrincha/t/{criado['id']}").status_code == 404


def test_pagina_joga_o_torneio_com_as_telas_do_mano():
    js = (ESTATICO / "garrincha.js").read_text()
    assert "mano-torneio.js" in _modulos_de("garrincha.js")
    for trecho in ('jogo: "garrincha"', '"chave"', '"novo_torneio"', 'torneio: "Torneio"',
                   '"/torneios/salas"', 'est.fase === "torneio"'):  # fmt: skip
        assert trecho in js, trecho
