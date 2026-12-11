"""Instagram posts: a queue with states; nothing goes public or out without the owner's approval."""

from datetime import timedelta

import pytest
from webkit import NOW

from geral.web.instagram import InstagramStore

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
