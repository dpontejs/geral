"""The publisher: approved posts that are due go to Instagram, once; the token renews itself."""

import asyncio
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
import respx
from webkit import NOW

from geral.web.instagram import InstagramStore
from geral.web.instagram_publicar import GRAPH, INFO, Publicador

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32
IG = "1789"
SITE = "https://geral.test"


class Relogio:
    def __init__(self) -> None:
        self.agora = NOW

    def __call__(self):
        return self.agora


@pytest.fixture
def posts(tmp_path) -> InstagramStore:
    return InstagramStore(tmp_path / "subscribers.db")


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


@pytest.fixture
def avisos() -> list[tuple[str, str]]:
    return []


@pytest.fixture
def novo(posts, relogio, avisos) -> Publicador:
    """A publisher that has not checked its token yet (its first round asks Meta)."""

    async def sem_espera(_segundos: float) -> None:
        return None

    return Publicador(
        posts,
        user_id=IG,
        token="tok-1",
        public_url=SITE,
        now=relogio,
        avisar=lambda assunto, texto: avisos.append((assunto, texto)),
        sleep=sem_espera,
    )


@pytest.fixture
def pub(novo) -> Publicador:
    """The publisher with today's token check done: the tests below are about posting."""
    novo.token_conferido_em = NOW
    return novo


def aprovado(posts, slug="2026-12-16-giro", imagens=2, quando=NOW, creation_id=None) -> int:
    posts.add(slug, "giro", "Giro", "Legenda.", quando, [JPEG] * imagens, NOW)
    post = posts.get(slug)
    posts.move(post.id, "aprovar", NOW)
    if creation_id:  # a failed try that left Meta's container behind
        posts.move(post.id, "publicando", NOW, creation_id=creation_id)
        posts.move(post.id, "falhou", NOW, error="caiu")
        posts.move(post.id, "aprovar", NOW)
    return post.id


def form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


def meta(status="FINISHED") -> dict[str, respx.Route]:
    """Meta's API as the happy path: children c1.., carousel car1, published as m1."""
    filhos = iter(["c1", "c2", "c3"])

    def criar(request: httpx.Request) -> httpx.Response:
        dados = form(request)
        return httpx.Response(200, json={"id": "car1" if dados.get("media_type") else next(filhos)})

    return {
        "media": respx.post(f"{GRAPH}/{IG}/media").mock(side_effect=criar),
        "status": respx.get(url__regex=rf"{GRAPH}/(car1|antigo)\?fields=status_code").respond(
            json={"status_code": status, "id": "car1"}
        ),
        "publish": respx.post(f"{GRAPH}/{IG}/media_publish").respond(json={"id": "m1"}),
    }


@respx.mock
def test_publica_carrossel(posts, pub) -> None:
    post_id = aprovado(posts)
    rotas = meta()

    asyncio.run(pub.rodada())

    filhos = [form(c.request) for c in rotas["media"].calls[:2]]
    assert filhos == [
        {"image_url": f"{SITE}/i/2026-12-16-giro/{n}.jpg", "is_carousel_item": "true"}
        for n in (1, 2)
    ]
    assert form(rotas["media"].calls[2].request) == {
        "media_type": "CAROUSEL",
        "children": "c1,c2",
        "caption": "Legenda.",
    }
    assert form(rotas["publish"].calls[0].request) == {"creation_id": "car1"}
    assert rotas["publish"].calls[0].request.headers["authorization"] == "Bearer tok-1"
    post = posts.by_id(post_id)
    assert (post.status, post.creation_id, post.media_id) == ("publicado", "car1", "m1")


@respx.mock
def test_imagem_unica_sem_carrossel(posts, pub) -> None:
    aprovado(posts, imagens=1)
    respx.post(f"{GRAPH}/{IG}/media").respond(json={"id": "car1"})
    respx.get(url__regex=r".*car1\?fields=status_code").respond(json={"status_code": "FINISHED"})
    respx.post(f"{GRAPH}/{IG}/media_publish").respond(json={"id": "m1"})

    asyncio.run(pub.rodada())

    pedido = form(respx.calls[0].request)
    assert pedido == {"image_url": f"{SITE}/i/2026-12-16-giro/1.jpg", "caption": "Legenda."}


@respx.mock
def test_rascunho_e_futuro_nao_publicam(posts, pub) -> None:
    posts.add("rascunho", "giro", "G", "L.", NOW, [JPEG], NOW)
    aprovado(posts, "futuro", quando=NOW + timedelta(hours=1))

    asyncio.run(pub.rodada())

    assert respx.calls.call_count == 0


@respx.mock
def test_falha_marca_falhou_e_avisa(posts, pub, avisos) -> None:
    post_id = aprovado(posts)
    erro = {"error": {"message": "Only photo or video can be accepted as media type."}}
    respx.post(f"{GRAPH}/{IG}/media").respond(400, json=erro)

    asyncio.run(pub.rodada())

    post = posts.by_id(post_id)
    assert post.status == "falhou" and "Only photo or video" in post.error
    assert len(avisos) == 1 and "Giro" in avisos[0][0]
    assert posts.due(NOW) == []  # a failed post waits for the owner to approve it again


@respx.mock
def test_retentativa_reaproveita_creation_id(posts, pub) -> None:
    post_id = aprovado(posts, creation_id="antigo")
    rotas = meta()
    respx.post(f"{GRAPH}/{IG}/media_publish").respond(json={"id": "m9"})

    asyncio.run(pub.rodada())

    assert rotas["media"].call_count == 0  # no new containers
    assert form(rotas["publish"].calls[0].request) == {"creation_id": "antigo"}
    assert posts.by_id(post_id).status == "publicado"


@respx.mock
def test_container_ja_publicado_nao_publica_de_novo(posts, pub) -> None:
    post_id = aprovado(posts, creation_id="antigo")
    rotas = meta(status="PUBLISHED")  # the job died after Meta published it

    asyncio.run(pub.rodada())

    assert rotas["publish"].call_count == 0
    assert posts.by_id(post_id).status == "publicado"


@respx.mock
def test_container_expirado_e_recriado(posts, pub) -> None:
    post_id = aprovado(posts, creation_id="antigo")
    respx.get(url__regex=r".*antigo\?fields=status_code").respond(json={"status_code": "EXPIRED"})
    rotas = meta()

    asyncio.run(pub.rodada())

    assert rotas["media"].call_count == 3
    assert posts.by_id(post_id).status == "publicado"


@respx.mock
def test_container_que_nao_fica_pronto_falha(posts, pub) -> None:
    post_id = aprovado(posts)
    meta(status="IN_PROGRESS")

    asyncio.run(pub.rodada())

    post = posts.by_id(post_id)
    assert post.status == "falhou" and "IN_PROGRESS" in post.error
    assert post.creation_id == "car1"  # kept: the owner's retry checks it again


def info(**campos):
    return respx.get(INFO).respond(json={"token_type": "bearer", **campos})


@respx.mock
def test_token_sem_validade_nao_avisa_e_confere_uma_vez_por_dia(novo, relogio, avisos) -> None:
    rota = info()  # Meta's answer for this app's token: no expires_in

    asyncio.run(novo.rodada())
    asyncio.run(novo.rodada())
    relogio.agora = NOW + timedelta(days=1, minutes=1)
    asyncio.run(novo.rodada())

    assert rota.call_count == 2
    assert rota.calls[0].request.url.params["access_token"] == "tok-1"
    assert avisos == []


@respx.mock
def test_token_perto_de_vencer_avisa(novo, avisos) -> None:
    info(expires_in=5 * 86400)

    asyncio.run(novo.rodada())

    assert avisos[0][0] == "Instagram: o token precisa de atenção"
    assert "5 dias" in avisos[0][1]


@respx.mock
def test_token_invalido_avisa_uma_vez_por_dia(novo, relogio, avisos) -> None:
    respx.get(INFO).respond(400, json={"error": {"message": "Error validating access token"}})

    asyncio.run(novo.rodada())
    asyncio.run(novo.rodada())
    relogio.agora = NOW + timedelta(days=1, minutes=1)
    asyncio.run(novo.rodada())

    assert [a for a, _ in avisos].count("Instagram: o token precisa de atenção") == 2
    assert "Error validating" in avisos[0][1]


def test_travado_em_publicando_avisa_uma_vez(posts, pub, relogio, avisos) -> None:
    post_id = aprovado(posts)
    posts.move(post_id, "publicando", NOW)  # a deploy killed the job mid-way
    relogio.agora = NOW + timedelta(minutes=20)

    with respx.mock:
        asyncio.run(pub.rodada())
        asyncio.run(pub.rodada())

    assert len(avisos) == 1 and "parado" in avisos[0][0]
    assert posts.by_id(post_id).status == "publicando"  # left alone: no double post


def test_tabela_antiga_ganha_as_colunas_novas(tmp_path) -> None:
    import sqlite3

    db = tmp_path / "subscribers.db"
    with sqlite3.connect(db) as velho:  # the table as PR 1 made it, with a post in it
        velho.execute(
            "CREATE TABLE instagram_posts (id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE,"
            " kind TEXT NOT NULL, title TEXT NOT NULL, caption TEXT NOT NULL,"
            " n_images INTEGER NOT NULL, publish_at TEXT NOT NULL,"
            " status TEXT NOT NULL DEFAULT 'rascunho', approved_at TEXT, creation_id TEXT,"
            " media_id TEXT, error TEXT, created_at TEXT NOT NULL)"
        )
        velho.execute(
            "INSERT INTO instagram_posts (slug, kind, title, caption, n_images, publish_at,"
            " status, created_at) VALUES ('a-1', 'giro', 'G', 'L.', 1, ?, 'aprovado', ?)",
            (NOW.isoformat(), NOW.isoformat()),
        )

    posts = InstagramStore(db)

    post = posts.get("a-1")
    assert posts.move(post.id, "publicando", NOW)
    assert posts.travados(NOW + timedelta(minutes=16))[0].slug == "a-1"


def test_app_liga_o_publicador_so_com_flag_e_credenciais(store, mailer, clock, caplog) -> None:
    from webkit import make_client

    with make_client(store, mailer, clock, INSTAGRAM_PUBLICAR=True) as client:
        assert client.get("/health").status_code == 200
    assert "INSTAGRAM_USER_ID" in caplog.text
