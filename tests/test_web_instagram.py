"""Instagram posts: a queue with states; nothing goes public or out without the owner's approval."""

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from webkit import AUTH, NOW, SECRET, make_client

from geral.teams import load_teams
from geral.web.instagram import InstagramStore
from geral.web.tokens import make_token

BRASILIA = ZoneInfo("America/Sao_Paulo")

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
LATER = NOW + timedelta(days=2)


@pytest.fixture
def posts(tmp_path) -> InstagramStore:
    return InstagramStore(tmp_path / "subscribers.db")


def add(posts, slug="2026-12-22-giro", when=LATER, images=(JPEG, JPEG)) -> None:
    assert posts.add(slug, "giro", "Giro da Geral", "Legenda.", when, list(images), NOW)


def test_add_repetido_nao_sobrescreve(posts) -> None:
    add(posts)

    assert not posts.add(
        "2026-12-22-giro", "giro", "Outro", "Outra.", LATER, [b"\xff\xd8\xffx"], NOW
    )
    post = posts.get("2026-12-22-giro")
    assert (post.title, post.caption, post.status, post.n_images) == (
        "Giro da Geral",
        "Legenda.",
        "rascunho",
        2,
    )
    assert posts.image("2026-12-22-giro", 1).read_bytes() == JPEG
    assert posts.image("2026-12-22-giro", 3) is None


def test_rascunho_nao_e_publicado(posts) -> None:
    add(posts, when=NOW - timedelta(hours=1))

    assert posts.due(NOW) == []


def test_aprovado_vencido_vem_no_due(posts) -> None:
    add(posts, "ja", when=NOW - timedelta(hours=1))
    add(posts, "depois", when=LATER)
    for slug in ("ja", "depois"):
        assert posts.move(posts.get(slug).id, "aprovar", NOW)

    assert [p.slug for p in posts.due(NOW)] == ["ja"]
    assert posts.get("ja").approved_at == NOW


def test_publicando_nao_volta_ao_due(posts) -> None:
    add(posts, when=NOW)
    post = posts.get("2026-12-22-giro")
    posts.move(post.id, "aprovar", NOW)

    assert posts.move(post.id, "publicando", NOW, creation_id="c1")

    assert posts.due(NOW) == []
    assert not posts.move(post.id, "publicando", NOW)  # a second cron run cannot take it again
    assert posts.get(post.slug).creation_id == "c1"


def test_transicao_invalida(posts) -> None:
    add(posts)
    post = posts.get("2026-12-22-giro")

    assert not posts.move(post.id, "publicando", NOW)  # a draft is never published
    assert posts.move(post.id, "rejeitar", NOW)
    assert not posts.move(post.id, "publicado", NOW)
    assert posts.move(post.id, "aprovar", NOW)  # the owner changes their mind
    assert posts.move(post.id, "publicando", NOW)
    assert posts.move(post.id, "publicado", NOW, media_id="m1")
    assert not posts.move(post.id, "rejeitar", NOW)
    with pytest.raises(ValueError):
        posts.move(post.id, "sumir", NOW)


def test_falhou_guarda_erro_e_pode_ser_reaprovado(posts) -> None:
    add(posts, when=NOW)
    post = posts.get("2026-12-22-giro")
    posts.move(post.id, "aprovar", NOW)
    posts.move(post.id, "publicando", NOW)

    assert posts.move(post.id, "falhou", NOW, error="token expirado")

    assert posts.get(post.slug).error == "token expirado"
    assert posts.move(post.id, "aprovar", NOW)
    assert posts.get(post.slug).error is None


def test_edit_bloqueado_depois_de_publicando(posts) -> None:
    add(posts)
    post = posts.get("2026-12-22-giro")

    assert posts.edit(post.id, caption="Nova.", publish_at=NOW)
    assert (posts.get(post.slug).caption, posts.get(post.slug).publish_at) == ("Nova.", NOW)
    posts.move(post.id, "aprovar", NOW)
    posts.move(post.id, "publicando", NOW)
    assert not posts.edit(post.id, caption="Tarde demais.")


def test_pending_tira_os_publicados(posts) -> None:
    add(posts, "a", when=LATER)
    add(posts, "b", when=NOW)
    b = posts.get("b")
    posts.move(b.id, "aprovar", NOW)
    posts.move(b.id, "publicado", NOW)  # published by hand

    assert [p.slug for p in posts.pending()] == ["a"]


# --- API: the generator puts posts in, the publisher takes the due ones ----------------------

URL = "/api/instagram/posts/2026-12-22-giro"


def meta(**changes) -> dict:
    body = {
        "kind": "giro",
        "title": "Giro da Geral",
        "caption": "Legenda.",
        "publish_at": LATER.isoformat(),
    }
    return {"meta": json.dumps(body | changes)}


def files(*images: bytes) -> list:
    return [("imagens", (f"{n}.jpg", data, "image/jpeg")) for n, data in enumerate(images, 1)]


@pytest.fixture
def owner_client(store, mailer, clock):
    return make_client(store, mailer, clock, NOTIFY_EMAIL="dono@example.com")


def put(client, url=URL, images=(JPEG, JPEG), **changes):
    return client.put(url, data=meta(**changes), files=files(*images), headers=AUTH)


def test_api_sem_token_401(client) -> None:
    assert client.put(URL, data=meta(), files=files(JPEG)).status_code == 401
    assert client.get("/api/instagram/posts/due").status_code == 401
    assert client.post(f"{URL}/publicando").status_code == 401


def test_put_nao_manda_email_um_por_post(owner_client, mailer) -> None:
    assert put(owner_client).status_code == 204

    assert mailer.notifications == []  # one summary a day instead (POST .../resumo)


def test_resumo_avisa_uma_vez_com_os_rascunhos(owner_client, mailer, store) -> None:
    put(owner_client)
    put(
        owner_client,
        url="/api/instagram/posts/2026-12-18-historia",
        title="Como o Náutico virou Timbu",
    )
    posts = InstagramStore(store.path)
    posts.move(posts.get("2026-12-18-historia").id, "aprovar", NOW)  # already approved: not listed
    put(owner_client, url="/api/instagram/posts/2026-12-20-joguinho", title="Quem é?")

    assert owner_client.post("/api/instagram/resumo", headers=AUTH).status_code == 204

    ((to, subject, text),) = mailer.notifications
    assert to == "dono@example.com"
    assert subject == "Instagram: 2 posts esperando aprovação"
    assert "Giro da Geral" in text and "Quem é?" in text and "Timbu" not in text
    assert "https://geral.test/revisao?t=" in text and "#instagram" in text


def test_resumo_sem_rascunho_nao_manda_nada(owner_client, mailer) -> None:
    assert owner_client.post("/api/instagram/resumo", headers=AUTH).status_code == 204
    assert owner_client.post("/api/instagram/resumo").status_code == 401

    assert mailer.notifications == []


def test_put_repetido_409(client) -> None:
    assert put(client).status_code == 204
    assert put(client, caption="Outra.").status_code == 409


@pytest.mark.parametrize("slug", ["..", "a", "A-maiuscula", "com_sublinhado", "x" * 61])
def test_slug_invalido_422(client, slug) -> None:
    assert put(client, url=f"/api/instagram/posts/{slug}").status_code in (404, 422)


def test_imagem_nao_jpeg_422(client, store) -> None:
    assert put(client, images=(JPEG, b"\x89PNG\r\n")).status_code == 422
    assert put(client, images=()).status_code == 422
    assert not (store.path.parent / "instagram" / "2026-12-22-giro").exists()


def test_onze_imagens_422(client) -> None:
    assert put(client, images=(JPEG,) * 11).status_code == 422


def test_meta_invalida_422(client) -> None:
    assert put(client, publish_at="2026-12-22T10:00").status_code == 422  # no time zone
    assert put(client, caption="").status_code == 422


def test_due_lista_urls_publicas(client, store, clock) -> None:
    put(client, publish_at=NOW.isoformat())
    posts = InstagramStore(store.path)
    assert client.get("/api/instagram/posts/due", headers=AUTH).json() == []
    posts.move(posts.get("2026-12-22-giro").id, "aprovar", NOW)

    due = client.get("/api/instagram/posts/due", headers=AUTH).json()

    assert due == [
        {
            "slug": "2026-12-22-giro",
            "caption": "Legenda.",
            "publish_at": NOW.isoformat(),
            "creation_id": None,
            "images": [
                "https://geral.test/i/2026-12-22-giro/1.jpg",
                "https://geral.test/i/2026-12-22-giro/2.jpg",
            ],
        }
    ]


def test_imagem_de_rascunho_404(client, store) -> None:
    put(client)
    posts = InstagramStore(store.path)

    assert client.get("/i/2026-12-22-giro/1.jpg").status_code == 404
    posts.move(posts.get("2026-12-22-giro").id, "aprovar", NOW)
    image = client.get("/i/2026-12-22-giro/1.jpg")
    assert (image.status_code, image.headers["content-type"], image.content) == (
        200,
        "image/jpeg",
        JPEG,
    )
    assert client.get("/i/2026-12-22-giro/3.jpg").status_code == 404
    posts.move(posts.get("2026-12-22-giro").id, "rejeitar", NOW)
    assert client.get("/i/2026-12-22-giro/1.jpg").status_code == 404


def test_publicado_duas_vezes_409(client, store) -> None:
    put(client, publish_at=NOW.isoformat())
    posts = InstagramStore(store.path)
    posts.move(posts.get("2026-12-22-giro").id, "aprovar", NOW)

    assert (
        client.post(f"{URL}/publicando", json={"creation_id": "c1"}, headers=AUTH).status_code
        == 204
    )
    assert client.post(f"{URL}/publicando", headers=AUTH).status_code == 409
    assert client.post(f"{URL}/publicado", json={"media_id": "m1"}, headers=AUTH).status_code == 204
    assert client.post(f"{URL}/publicado", headers=AUTH).status_code == 409
    assert client.post("/api/instagram/posts/nao-existe/publicado", headers=AUTH).status_code == 404
    post = posts.get("2026-12-22-giro")
    assert (post.status, post.creation_id, post.media_id) == ("publicado", "c1", "m1")


# --- /revisao: the owner approves, rejects, edits or marks a post as posted by hand ---------


def link(purpose: str = "review") -> str:
    return make_token(SECRET, purpose, "dono@example.com", NOW)


def review(client, path: str, token: str | None = None, **form):
    return client.post(path, data={"t": token or link(), **form}, follow_redirects=False)


@pytest.fixture
def queued(owner_client, store) -> InstagramStore:
    assert put(owner_client).status_code == 204
    return InstagramStore(store.path)


def test_revisao_mostra_post_do_instagram(owner_client, queued) -> None:
    post = queued.get("2026-12-22-giro")

    page = owner_client.get(f"/revisao?t={link()}")

    assert page.status_code == 200
    assert "Giro da Geral" in page.text and "Legenda." in page.text
    assert f"/revisao/instagram/{post.id}/1.jpg?t=" in page.text
    private = owner_client.get(f"/revisao/instagram/{post.id}/1.jpg?t={link()}")
    assert (private.status_code, private.content) == (200, JPEG)
    assert owner_client.get(f"/revisao/instagram/{post.id}/1.jpg").status_code == 404


def test_aprovar_torna_imagem_publica(owner_client, queued) -> None:
    post = queued.get("2026-12-22-giro")

    answer = review(owner_client, f"/revisao/instagram/{post.id}/aprovar")

    assert answer.status_code == 303 and answer.headers["location"].startswith("/revisao?t=")
    assert queued.get(post.slug).status == "aprovado"
    assert owner_client.get("/i/2026-12-22-giro/1.jpg").status_code == 200
    assert review(owner_client, f"/revisao/instagram/{post.id}/rejeitar").status_code == 303
    assert owner_client.get("/i/2026-12-22-giro/1.jpg").status_code == 404


def test_legenda_e_horario_editados_sobrevivem_ao_put(owner_client, queued) -> None:
    post = queued.get("2026-12-22-giro")

    review(owner_client, f"/revisao/instagram/{post.id}/legenda", caption="Minha legenda.")
    review(owner_client, f"/revisao/instagram/{post.id}/horario", publish_at="2026-12-23T18:30")
    put(owner_client, caption="Do gerador.")

    edited = queued.get(post.slug)
    assert edited.caption == "Minha legenda."
    assert edited.publish_at == datetime(2026, 12, 23, 18, 30, tzinfo=BRASILIA)


def test_acao_sem_link_404(owner_client, queued) -> None:
    post = queued.get("2026-12-22-giro")

    for token in (link("team-requests"), "lixo"):
        assert (
            review(owner_client, f"/revisao/instagram/{post.id}/aprovar", token).status_code == 404
        )
    assert review(owner_client, "/revisao/instagram/999/aprovar").status_code == 404
    assert queued.get(post.slug).status == "rascunho"


def test_publicado_a_mao_sai_do_due(owner_client, queued, clock) -> None:
    post = queued.get("2026-12-22-giro")
    review(owner_client, f"/revisao/instagram/{post.id}/aprovar")

    assert review(owner_client, f"/revisao/instagram/{post.id}/publicado-a-mao").status_code == 303

    assert queued.due(LATER) == []
    assert "Giro da Geral" not in owner_client.get(f"/revisao?t={link()}").text


def test_editar_depois_de_publicado_409(owner_client, queued) -> None:
    post = queued.get("2026-12-22-giro")
    queued.move(post.id, "aprovar", NOW)
    queued.move(post.id, "publicando", NOW)

    assert (
        review(owner_client, f"/revisao/instagram/{post.id}/legenda", caption="x").status_code
        == 409
    )
    assert review(owner_client, f"/revisao/instagram/{post.id}/rejeitar").status_code == 409


def test_aprovar_todos_so_os_rascunhos(owner_client, queued) -> None:
    put(owner_client, url="/api/instagram/posts/2026-12-20-joguinho", title="Quem é?")
    rejeitado = queued.get("2026-12-20-joguinho")
    queued.move(rejeitado.id, "rejeitar", NOW)
    put(owner_client, url="/api/instagram/posts/2026-12-21-giro", title="Giro")

    answer = review(owner_client, "/revisao/instagram/aprovar-todos")

    assert answer.status_code == 303
    status = {p.slug: p.status for p in queued.pending()}
    assert status == {
        "2026-12-22-giro": "aprovado",
        "2026-12-21-giro": "aprovado",
        "2026-12-20-joguinho": "rejeitado",  # a rejected one stays rejected
    }
    assert (
        review(owner_client, "/revisao/instagram/aprovar-todos", link("team-requests")).status_code
        == 404
    )


# --- what the generator reads: the Central's news, the stories, what already went ------------


def test_put_guarda_ref_e_refs_lista(client) -> None:
    put(client, ref="story:9")
    put(client, url="/api/instagram/posts/2026-12-23-joguinho")

    assert client.get("/api/instagram/refs", headers=AUTH).json() == ["story:9"]
    assert client.get("/api/instagram/refs").status_code == 401


def test_historias_aceitas_dos_clubes_com_secoes(client, store) -> None:
    def historia(chave: str, **mudancas) -> dict:
        return {
            "kind": "clube",
            "title": "O Timbu",
            "body": "Em 1934, o apelido.",
            "summary": "O apelido nasceu num jornal.",
            "fact_date": "1934-08-19",
            "source_key": chave,
            "source_url": "https://pt.wikipedia.org/wiki/x",
            "source_title": "Náutico",
            "rejected_reason": None,
        } | mudancas

    store.add_story("nautico", historia("a"), NOW)
    store.add_story("nautico", historia("b", rejected_reason="ano 1935 fora da fonte"), NOW)

    acervo = client.get("/api/instagram/historias", headers=AUTH).json()

    assert [h["title"] for h in acervo["nautico"]] == ["O Timbu"]
    assert set(acervo) == {slug for slug, t in load_teams().items() if t.specials}
    assert client.get("/api/instagram/historias").status_code == 401


def test_noticias_da_central(store, mailer, clock, tmp_path) -> None:
    from geral.central.models import CentralSnapshot, NewsItem
    from geral.central.store import save_snapshot

    path = tmp_path / "central.json"
    item = NewsItem(
        id="abc123def456",
        serie_slug="a",
        serie_name="Série A",
        title="Vasco acerta renovação",
        url="https://ge.globo.com/x",
        published_at=NOW,
    )
    save_snapshot(path, CentralSnapshot(updated_at=NOW, series=[], news=[item]))
    client = make_client(store, mailer, clock, CENTRAL_SNAPSHOT=str(path))

    noticias = client.get("/api/central/noticias", headers=AUTH).json()

    assert [(n["title"], n["published_at"]) for n in noticias] == [
        ("Vasco acerta renovação", NOW.isoformat().replace("+00:00", "Z"))
    ]
    assert client.get("/api/central/noticias").status_code == 401


def test_refs_ignora_os_rejeitados(client, store) -> None:
    put(client, ref="story:9")
    put(client, url="/api/instagram/posts/2026-12-23-historia", ref="story:10")
    posts = InstagramStore(store.path)
    posts.move(posts.get("2026-12-23-historia").id, "rejeitar", NOW)

    assert client.get("/api/instagram/refs", headers=AUTH).json() == ["story:9"]
