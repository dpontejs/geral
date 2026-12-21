"""Mano a Mano pages: create a room, the live room, the súmula and the notice for a gone room."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from geral.web.app import templates
from geral.web.mano_paginas import paginas_mano

SUMULA = {
    "id": "k7m2qx-1",
    "sala": "k7m2qx",
    "partida": 1,
    "modo": "penaltis",
    "jogadores": [
        {"apelido": "Marquinho", "bot": False},
        {"apelido": "Zé da Geral", "bot": False},
    ],
    "placar": [3, 2],
    "vencedor": 0,
    "wo": False,
    "cobrancas": [
        {"batedor": 0, "resultado": "gol", "onde": [120, 300]},
        {"batedor": 1, "resultado": "defesa", "onde": [800, 200]},
        {"batedor": 0, "resultado": "trave", "onde": [0, 500]},
        {"batedor": 1, "resultado": "gol", "onde": [500, 900]},
    ],
}


class ManoFalso:
    """Only what the pages ask of the server's `Mano`."""

    def __init__(self, vivas=(), sumulas=None, cheias=(), faltas=True, publicas=()) -> None:
        self.faltas = faltas
        self.publicas = set(publicas)
        self.vivas = set(vivas)
        self.sumulas = sumulas or {}
        self.cheias = set(cheias)

    def cheia(self, sala_id: str) -> bool:
        return sala_id in self.cheias

    def publica(self, sala_id: str) -> bool:
        return sala_id in self.publicas

    def viva(self, sala_id: str) -> bool:
        return sala_id in self.vivas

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
    def fazer(mano: ManoFalso) -> TestClient:
        app = FastAPI()
        app.include_router(paginas_mano(mano, render))
        return TestClient(app, base_url="https://geral.test")

    return fazer


def test_pagina_de_criar_abre(cliente):
    resposta = cliente(ManoFalso()).get("/jogos/mano")
    assert resposta.status_code == 200
    html = resposta.text
    assert "<h1>Mano a Mano</h1>" in html
    assert 'data-sala=""' in html
    assert "mano.js" in html and "mano.css" in html
    assert 'type="module"' in html  # the scene is an ES module
    assert "Como jogar" in html


def test_link_de_sala_viva_abre_o_jogo(cliente):
    resposta = cliente(ManoFalso(vivas={"k7m2qx"})).get("/jogos/mano/s/k7m2qx")
    assert resposta.status_code == 200
    assert 'data-sala="k7m2qx"' in resposta.text
    assert "mano.js" in resposta.text


def test_link_de_sala_cheia_avisa_sem_pedir_apelido(cliente):
    """A full room (or a match against the bot): the page knows before the join form."""
    cheia = cliente(ManoFalso(vivas={"k7m2qx"}, cheias={"k7m2qx"})).get("/jogos/mano/s/k7m2qx")
    assert 'data-cheia="1"' in cheia.text
    livre = cliente(ManoFalso(vivas={"k7m2qx"})).get("/jogos/mano/s/k7m2qx")
    assert 'data-cheia=""' in livre.text


def test_sala_viva_vale_mais_que_sumula(cliente):
    """A finished match waits for the rematch: the room's link is still the live room."""
    mano = ManoFalso(vivas={"k7m2qx"}, sumulas={"k7m2qx-1": SUMULA})
    html = cliente(mano).get("/jogos/mano/s/k7m2qx").text
    assert 'data-sala="k7m2qx"' in html and 'id="mn-sumula"' not in html


@pytest.mark.parametrize("caminho", ["k7m2qx-1", "k7m2qx"])
def test_link_de_sala_encerrada_mostra_a_sumula(cliente, caminho):
    resposta = cliente(ManoFalso(sumulas={"k7m2qx-1": SUMULA})).get(f"/jogos/mano/s/{caminho}")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="mn-sumula"' in html
    for texto in (
        "Marquinho",
        "Zé da Geral",
        "Pênaltis",
        "Sala K7M2QX · partida 1",
    ):  # the code as the waiting screen shows it
        assert texto in html
    assert "Marquinho venceu" in html
    # no kick-by-kick log, only the score (dev, 2026-11-26); old súmulas keep their kicks
    assert "Cobranças" not in html and "Defendeu" not in html and "bateu" not in html
    assert "https://geral.test/jogos/mano/s/k7m2qx-1" in html  # each match's own link
    assert "mano.js" not in html  # nothing live on the súmula
    assert 'href="/jogos/mano"' in html


def test_sumula_por_wo_e_contra_o_bot(cliente):
    sumula = SUMULA | {
        "modo": "faltas",
        "jogadores": [
            {"apelido": "Marquinho", "bot": False},
            {"apelido": "Bot difícil", "bot": True},
        ],
        "placar": [0, 1],
        "vencedor": 1,
        "wo": True,
        "cobrancas": [{"batedor": 1, "resultado": "gol", "onde": [100, 100]}],
    }
    html = cliente(ManoFalso(sumulas={"k7m2qx-1": sumula})).get("/jogos/mano/s/k7m2qx-1").text
    assert "Faltas" in html
    assert "W.O." in html
    assert "Bot difícil venceu" in html


def test_sumula_empatada_sem_vencedor(cliente):
    sumula = SUMULA | {"placar": [0, 0], "vencedor": None, "cobrancas": []}
    html = cliente(ManoFalso(sumulas={"k7m2qx-1": sumula})).get("/jogos/mano/s/k7m2qx-1").text
    assert "Sem vencedor" in html
    assert "0×0" in html


def test_apelidos_da_sumula_escapados(cliente):
    sumula = SUMULA | {"jogadores": [{"apelido": "<b>x</b>", "bot": False}, SUMULA["jogadores"][1]]}
    html = cliente(ManoFalso(sumulas={"k7m2qx-1": sumula})).get("/jogos/mano/s/k7m2qx-1").text
    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


def test_sala_inexistente_mostra_aviso(cliente):
    resposta = cliente(ManoFalso()).get("/jogos/mano/s/zzzzzz")
    assert resposta.status_code == 404  # as the Prancheta's: the notice page, not a broken game
    assert "essa sala já fechou" in resposta.text.lower()
    assert "servidor" not in resposta.text  # no ops talk to fans
    assert "Nova sala" in resposta.text
    assert 'href="/jogos/mano"' in resposta.text


def test_app_liga_as_paginas_ao_servidor(store, mailer, clock):
    """In the real app: a room created by the API opens the game at its short link."""
    from webkit import make_client

    app = make_client(store, mailer, clock)
    sala = app.post(
        "/api/jogos/mano/salas", json={"apelido": "Marquinho", "time": "abc", "modo": "penaltis"}
    )
    assert sala.status_code == 201
    pagina = app.get(f"/jogos/mano/s/{sala.json()['id']}")
    assert pagina.status_code == 200
    assert f'data-sala="{sala.json()["id"]}"' in pagina.text
    assert app.get("/jogos/mano").status_code == 200
    assert app.get("/jogos/mano/s/zzzzzz").status_code == 404


def test_jogos_tem_o_cartao_do_mano_a_mano(store, mailer, clock):
    from webkit import make_client

    app = make_client(store, mailer, clock)
    jogos = app.get("/jogos").text
    assert "Mano a Mano" in jogos and 'href="/jogos/mano"' in jogos
    assert 'href="/jogos/mano"' in app.get("/jogos/velha").text  # in every game's tabs
    propria = app.get("/jogos/mano").text
    assert 'href="/jogos/mano" aria-current="page">Mano a Mano' in propria


def test_vendor_com_cache_longo_e_gzip(store, mailer, clock):
    from webkit import make_client

    app = make_client(store, mailer, clock)
    resposta = app.get("/static/vendor/three/three.core.js", headers={"Accept-Encoding": "gzip"})
    assert resposta.status_code == 200
    assert resposta.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert resposta.headers["content-encoding"] == "gzip"
    assert "REVISION = '187'" in resposta.text  # the client unzipped it: the file itself


def test_estaticos_da_geral_com_cache_pela_versao(store, mailer, clock, monkeypatch):
    from webkit import make_client

    monkeypatch.setenv("GIT_SHA", "abc123")  # the image's; without it nothing is kept

    app = make_client(store, mailer, clock)
    css = re.search(r"/static/geral/mano\.css\?v=\w+", app.get("/jogos/mano").text)[0]

    def pedir(url):
        resposta = app.get(url, headers={"Accept-Encoding": "gzip"})
        assert resposta.status_code == 200
        return resposta.headers["cache-control"], resposta.headers.get("content-encoding")

    versao = css.partition("?")[2]
    ano = "public, max-age=31536000, immutable"
    assert pedir(css) == (ano, "gzip")
    assert pedir(f"/static/geral/modelos/boneco.glb?{versao}") == (ano, "gzip")
    # another deploy's link, or none: never kept, or the page would mix two versions
    assert pedir("/static/geral/mano.css?v=velha") == ("no-cache", "gzip")
    assert pedir("/static/geral/mano.css") == ("no-cache", "gzip")
    escudo = "/static/geral/escudos-16bit/abc.png"
    assert pedir(escudo) == ("public, max-age=86400", None)  # already compressed
    monkeypatch.delenv("GIT_SHA")
    app = make_client(store, mailer, clock)  # a developer edits under the same version
    assert pedir(css) == ("no-cache", "gzip")


@pytest.mark.parametrize("jogo", ["mano", "garrincha", "figurinha"])
def test_primeira_tela_pede_tudo_junto(store, mailer, clock, jogo):
    """The script's own imports and the grid's crests come with the page, after the import map."""
    from webkit import make_client

    app = make_client(store, mailer, clock, FIGURINHA=True)
    cabeca, _, _ = app.get(f"/jogos/{jogo}").text.partition("</head>")
    _, _, depois = cabeca.partition('type="importmap"')
    pedidos = set(re.findall(r'"modulepreload" href="/static/geral/([\w-]+)\.js\?v=\w+"', depois))
    estatico = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
    precisa, fila = set(), [jogo]
    while fila:
        js = (estatico / f"{fila.pop()}.js").read_text(encoding="utf-8")
        novos = set(re.findall(r'from "(?:\./|/static/geral/)([\w-]+)\.js"', js)) - precisa
        precisa |= novos
        fila += novos
    assert pedidos == precisa
    assert cabeca.count('rel="preload" as="image"') == 7


def test_cena_importada_com_a_versao_dos_arquivos(store, mailer, clock):
    """mano.js imports mano-cena.js: an import map pins it to the deploy's version."""
    from webkit import make_client

    html = make_client(store, mailer, clock).get("/jogos/mano").text
    assert '<script type="importmap">' in html
    # every module mano.js pulls in, however deep (the scene, the shared 3D set and players,
    # the look both browsers derive the kicker from...): a stale one would mix two deploys
    for nome in _modulos_de("mano.js"):
        assert f'"/static/geral/{nome}": "/static/geral/{nome}?v=' in html, nome


def _modulos_de(inicio: str) -> set[str]:
    """The Geral modules `inicio` imports, directly or through others (not the vendored ones)."""
    import re
    from pathlib import Path

    estatico = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
    vistos: set[str] = set()
    fila = [inicio]
    while fila:
        texto = (estatico / fila.pop()).read_text(encoding="utf-8")
        for nome in re.findall(r'(?:from |import\()"(?:\./|/static/geral/)([\w-]+\.js)"', texto):
            if nome not in vistos:
                vistos.add(nome)
                fila.append(nome)
    assert {"mano-cena.js", "campo-3d.js", "boneco-3d.js", "animacao-3d.js"} <= vistos
    return vistos


def test_sem_faltas_a_pagina_nem_oferece_nem_explica(cliente):
    ligada = cliente(ManoFalso()).get("/jogos/mano").text
    assert 'data-faltas="1"' in ligada and "barreira" in ligada
    desligada = cliente(ManoFalso(faltas=False)).get("/jogos/mano").text
    assert 'data-faltas=""' in desligada
    assert "barreira" not in desligada and "pênaltis ou faltas" not in desligada


def test_sumula_com_os_times(cliente):
    sumula = SUMULA | {
        "jogadores": [
            {"apelido": "Marquinho", "bot": False, "time": "flamengo", "time_nome": "Flamengo"},
            {"apelido": "Zé da Geral", "bot": False, "time": "abc", "time_nome": "ABC"},
        ]
    }
    html = cliente(ManoFalso(sumulas={"k7m2qx-1": sumula})).get("/jogos/mano/s/k7m2qx-1").text
    assert "FLAMENGO × ABC" in html
    assert "<td>Flamengo · Marquinho</td>" in html
    assert "Marquinho (Flamengo) venceu" in html


def test_sumula_antiga_sem_times(cliente):
    html = cliente(ManoFalso(sumulas={"k7m2qx-1": SUMULA})).get("/jogos/mano/s/k7m2qx-1").text
    assert "mn-confronto" not in html and "None" not in html
    assert "<td>Marquinho</td>" in html
    assert "Marquinho venceu" in html


def test_entrar_com_codigo_leva_a_sala(cliente):
    """Like the Gartic: the room's 6-character code typed on the create page (dev, 2026-11-26)."""
    c = cliente(ManoFalso(vivas={"k7m2qx"}))
    for digitado in ("k7m2qx", " K7M2QX ", "k7m-2qx"):
        resposta = c.get("/jogos/mano/entrar", params={"codigo": digitado}, follow_redirects=False)
        assert resposta.status_code == 303, digitado
        assert resposta.headers["location"] == "/jogos/mano/s/k7m2qx"


def test_codigo_invalido_avisa_e_volta(cliente):
    resposta = cliente(ManoFalso()).get("/jogos/mano/entrar", params={"codigo": "abc"})
    assert resposta.status_code == 404
    assert "código" in resposta.text.lower() and 'href="/jogos/mano"' in resposta.text


def test_link_com_codigo_em_maiusculas_funciona(cliente):
    resposta = cliente(ManoFalso(vivas={"k7m2qx"})).get(
        "/jogos/mano/s/K7M2QX", follow_redirects=False
    )
    assert resposta.status_code == 301
    assert resposta.headers["location"] == "/jogos/mano/s/k7m2qx"


def test_mano_ensina_jogando_e_nao_abre_as_regras_sozinho(cliente):
    html = cliente(ManoFalso()).get("/jogos/mano").text

    assert 'data-game="mano" data-sozinho="nao"' in html
    assert 'class="rules-open"' in html  # the "?" still opens them
    assert "servidor" not in html


def test_texto_da_sala_segue_o_tipo_e_a_lista_so_na_de_criar(cliente):
    mano = ManoFalso(vivas={"k7m2qx", "abc234"}, publicas={"abc234"})
    criar = cliente(mano).get("/jogos/mano").text
    assert "Sala privada por padrão" in criar and 'data-salas-abertas data-jogo="mano"' in criar
    privada = cliente(mano).get("/jogos/mano/s/k7m2qx").text
    assert "e o anfitrião aprova." in privada and "data-salas-abertas" not in privada
    assert 'data-publica=""' in privada
    publica = cliente(mano).get("/jogos/mano/s/abc234").text
    assert "Sala pública: aparece nas salas abertas" in publica and 'data-publica="1"' in publica


def test_jogos_tem_as_salas_abertas(store, mailer, clock):
    from webkit import make_client

    app = make_client(store, mailer, clock)
    jogos = app.get("/jogos").text
    assert 'data-salas-abertas data-jogo=""' in jogos and "Nenhuma sala pública" in jogos
    assert app.get("/api/jogos/salas-abertas").json() == {"salas": []}


def test_selecao_vem_com_os_escudos(cliente):
    html = cliente(ManoFalso(vivas={"k7m2qx"})).get("/jogos/mano/s/k7m2qx").text
    assert 'id="mn-times"' in html and "/static/geral/escudos-16bit/" in html
    assert "/static/geral/selecao.css" in html and "selecao.js" in _modulos_de("mano.js")


# ---- the tournament (docs/features/mano-torneio.md, slices 3 and 4) ---------------------------

LADO = {"apelido": "Ana", "bot": False, "time": "flamengo", "time_nome": "Flamengo"}
CHAVE_FIM = {
    "fase": "fim",
    "proxima_em": None,
    "dono": 0,
    "inscritos": [],
    "jogos": [
        {
            "id": "k3x9q2-s1",
            "fase": "semi",
            "a": LADO | {"jogador": 0},
            "b": LADO | {"jogador": 3, "apelido": "Bot 1", "bot": True, "time": "csa"},
            "placar": [4, 2],
            "serie": [[True, True, False, True, True], [False, True, False, True]],
            "situacao": "fim",
            "vencedor": 0,
            "sumula": "k3x9q2-s1-1",
        },
    ],
    "campeao": LADO | {"jogador": 0},
}
SUMULA_TORNEIO = {
    "id": "k3x9q2-t",
    "sala": "k3x9q2",
    "tipo": "torneio",
    "chave": CHAVE_FIM,
    "campeao": CHAVE_FIM["campeao"],
}


def _com_torneio(mano: ManoFalso, torneio: ManoFalso | None) -> TestClient:
    app = FastAPI()
    app.include_router(paginas_mano(mano, render, torneio))
    return TestClient(app, base_url="https://geral.test")


def test_torneio_sem_a_flag_nao_existe():
    resposta = _com_torneio(ManoFalso(), None).get("/jogos/mano/t/k3x9q2")
    assert resposta.status_code == 404
    criar = _com_torneio(ManoFalso(), None).get("/jogos/mano").text
    assert 'data-torneio=""' in criar  # no "Torneio" choice on the form


def test_torneio_vivo_abre_o_jogo_lendo_a_api_do_torneio():
    cliente = _com_torneio(ManoFalso(), ManoFalso(vivas={"k3x9q2"}))
    resposta = cliente.get("/jogos/mano/t/k3x9q2")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'data-sala="k3x9q2"' in html
    assert 'data-api="/api/jogos/mano/torneios"' in html and 'data-pagina="t"' in html
    assert "mano.js" in html
    assert 'data-torneio="1"' in cliente.get("/jogos/mano").text  # the form offers it
    assert 'data-api="/api/jogos/mano"' in cliente.get("/jogos/mano").text


def test_codigo_de_torneio_vai_para_a_pagina_do_torneio():
    """The code typed on /jogos/mano/entrar lands on /s/: a live tournament is at /t/."""
    cliente = _com_torneio(ManoFalso(), ManoFalso(vivas={"k3x9q2"}))
    resposta = cliente.get("/jogos/mano/s/k3x9q2", follow_redirects=False)
    assert resposta.status_code == 303
    assert resposta.headers["location"] == "/jogos/mano/t/k3x9q2"


def test_torneio_encerrado_mostra_a_sumula_com_a_chave_e_os_jogos():
    torneio = ManoFalso(sumulas={"k3x9q2-t": SUMULA_TORNEIO})
    resposta = _com_torneio(ManoFalso(), torneio).get("/jogos/mano/t/k3x9q2")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="mn-sumula"' in html
    assert "Ana" in html and "Flamengo campeão" in html
    assert 'href="/jogos/mano/s/k3x9q2-s1-1"' in html  # each match's own súmula
    assert "mano-torneio.js" in html  # the bracket, drawn by the live page's own module
    assert "mano.js" not in html


def test_torneio_que_nao_existe_404():
    resposta = _com_torneio(ManoFalso(), ManoFalso()).get("/jogos/mano/t/zzzzzz")
    assert resposta.status_code == 404


class TorneioFalso(ManoFalso):
    def __init__(self, campeoes) -> None:
        super().__init__()
        self._campeoes = campeoes

    def campeoes(self) -> dict[str, list[dict]]:
        return self._campeoes


def test_campeoes_dos_torneios_na_pagina_do_jogo():
    apelidos = [{"apelido": "<Ana>", "titulos": 2}, {"apelido": "Bia", "titulos": 1}]
    times = [{"time": "abc", "nome": "ABC", "titulos": 3}]
    torneio = TorneioFalso({"apelidos": apelidos, "times": times})
    app = FastAPI()
    app.include_router(paginas_mano(ManoFalso(vivas={"k7m2qx"}), render, torneio))
    cliente = TestClient(app, base_url="https://geral.test")
    html = cliente.get("/jogos/mano").text
    assert "Campeões dos torneios" in html
    assert "&lt;Ana&gt;" in html and "2 títulos" in html and "1 título<" in html
    assert "escudos-16bit/abc.png" in html and "3 títulos" in html  # by club
    assert "Campeões dos torneios" not in cliente.get("/jogos/mano/s/k7m2qx").text  # in a room
    vazio = FastAPI()
    nada = TorneioFalso({"apelidos": [], "times": []})
    vazio.include_router(paginas_mano(ManoFalso(), render, nada))
    assert "Campeões" not in TestClient(vazio).get("/jogos/mano").text  # nobody won yet


def test_corpo_novo_atras_da_chave(store, mailer, clock):
    """CORPO_NOVO: the scene asks for the modelled body; its loader imports the bare "three"."""
    from webkit import make_client

    desligada = make_client(store, mailer, clock).get("/jogos/mano").text
    assert 'data-corpo=""' in desligada
    ligada = make_client(store, mailer, clock, CORPO_NOVO=True).get("/jogos/mano").text
    assert 'data-corpo="1"' in ligada
    assert '"three": "/static/vendor/three/three.module.js"' in ligada
    modelo = make_client(store, mailer, clock).get("/static/geral/modelos/boneco.glb")
    assert modelo.status_code == 200 and modelo.content[:4] == b"glTF"
