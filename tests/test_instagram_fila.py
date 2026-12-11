"""The generator's side of the queue: sent editions in, posts out (the site's API, mocked)."""

import json
from datetime import date

import httpx
import pytest
import respx

from geral.config import Settings
from geral.instagram import fila
from geral.instagram.pauta import Post

SITE = "https://geral.test"
CFG = Settings(PUBLIC_URL=SITE, SUBSCRIBERS_API_TOKEN="api-token")
POST = Post(
    "2026-12-16-giro",
    "giro",
    "Giro da Geral",
    "Legenda. Link na bio.",
    ("<p>a</p>",),
    date(2026, 12, 16),
    ref="story:9",
)


@respx.mock
def test_leituras_do_site_com_token() -> None:
    respx.get(f"{SITE}/api/central/noticias").respond(json=[{"title": "x"}])
    respx.get(f"{SITE}/api/instagram/historias").respond(json={"abc": []})
    respx.get(f"{SITE}/api/instagram/refs").respond(json=["story:1"])
    dia = respx.get(f"{SITE}/api/teams/abc/stories/on-this-day").respond(json=[])

    with httpx.Client() as client:
        assert fila.noticias(CFG, client) == [{"title": "x"}]
        assert fila.historias(CFG, client) == {"abc": []}
        assert fila.usadas(CFG, client) == {"story:1"}
        assert fila.fatos(CFG, client, ["abc"], date(2026, 12, 13)) == {"abc": []}

    assert dia.calls[0].request.url.params["day"] == "2026-12-13"
    assert all(c.request.headers["authorization"] == "Bearer api-token" for c in respx.calls)


@respx.mock
def test_enviar_manda_meta_e_jpegs_e_ignora_409() -> None:
    rota = respx.put(f"{SITE}/api/instagram/posts/2026-12-16-giro").mock(
        side_effect=[httpx.Response(204), httpx.Response(409)]
    )

    with httpx.Client() as client:
        assert fila.enviar(CFG, POST, [b"\xff\xd8\xff1", b"\xff\xd8\xff2"], client)
        assert not fila.enviar(CFG, POST, [b"\xff\xd8\xff1"], client)

    pedido = rota.calls[0].request
    assert pedido.headers["authorization"] == "Bearer api-token"
    corpo = pedido.content
    assert b'name="imagens"; filename="01.jpg"' in corpo and b'filename="02.jpg"' in corpo
    meta = corpo.split(b'name="meta"\r\n\r\n')[1].split(b"\r\n--")[0]
    assert json.loads(meta) == {
        "kind": "giro",
        "title": "Giro da Geral",
        "caption": "Legenda. Link na bio.",
        "publish_at": "2026-12-16T12:00:00-03:00",
        "ref": "story:9",
    }


@respx.mock
def test_enviar_erro_do_site_levanta() -> None:
    respx.put(f"{SITE}/api/instagram/posts/2026-12-16-giro").respond(500)

    with httpx.Client() as client, pytest.raises(httpx.HTTPStatusError):
        fila.enviar(CFG, POST, [b"\xff\xd8\xff"], client)


def test_gerar_sem_token_falha_cedo() -> None:
    with pytest.raises(fila.SemToken):
        fila.exigir_token(Settings(PUBLIC_URL=SITE, SUBSCRIBERS_API_TOKEN=None))


@respx.mock
def test_resumo_chama_o_site_com_token() -> None:
    rota = respx.post(f"{SITE}/api/instagram/resumo").respond(204)

    with httpx.Client() as client:
        fila.resumo(CFG, client)

    assert rota.calls[0].request.headers["authorization"] == "Bearer api-token"
