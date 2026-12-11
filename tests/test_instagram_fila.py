"""The generator's side of the queue: sent editions in, posts out (the site's API, mocked)."""

import json
from datetime import UTC, date, datetime

import httpx
import pytest
import respx
from test_renderer import full_newsletter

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
)


def rascunho(sent: bool, tirados=()) -> dict:
    return {
        "label": "Notícias",
        "newsletter": full_newsletter().model_dump(mode="json"),
        "held": False,
        "removed_topics": list(tirados),
        "sent_at": datetime(2026, 12, 14, 16, tzinfo=UTC).isoformat() if sent else None,
    }


@respx.mock
def test_edicoes_so_enviadas() -> None:
    respx.get(f"{SITE}/api/teams/vasco/drafts/news/2026-12-14").respond(json=rascunho(True, [0]))
    respx.get(f"{SITE}/api/teams/vasco/drafts/news/2026-12-15").respond(json=rascunho(False))
    respx.get(url__regex=r".*/drafts/news/.*").respond(404)

    with httpx.Client() as client:
        edicoes = fila.edicoes_enviadas(CFG, ["vasco", "abc"], date(2026, 12, 16), 3, client)

    assert [(e.team, e.dia, e.tirados) for e in edicoes] == [("vasco", date(2026, 12, 14), [0])]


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
