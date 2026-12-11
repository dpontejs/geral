"""/revisao/times: o dono vê, por time, em que jogos ele está e como ficou."""

import pytest
from test_web_revisao import link
from webkit import NOW, make_client

from geral import presenca

OWNER = "dono@example.com"


@pytest.fixture
def owner(store, mailer, clock):
    return make_client(store, mailer, clock, NOTIFY_EMAIL=OWNER)


def test_revisao_times_so_dono(owner) -> None:
    assert owner.get("/revisao/times").status_code == 404
    assert owner.get(f"/revisao/times?t={link(purpose='outro')}").status_code == 404

    page = owner.get(f"/revisao/times?t={link()}")

    assert page.status_code == 200
    assert "Náutico" in page.text and "ABC" in page.text
    assert "/static/nautico/logo-email.png" in page.text  # the newsletter's brand
    assert "Geral" not in [h.strip() for h in page.text.split("<h2>")[1:]]
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["referrer-policy"] == "no-referrer"


def test_revisao_times_mostra_falta_e_dispensa(owner, monkeypatch) -> None:
    item = presenca.ITENS[-1]
    monkeypatch.setattr(
        presenca,
        "estado",
        lambda slug, *a, **k: [
            (item, "falta", []),
            (presenca.ITENS[0], "dispensado: sem logo", []),
        ],
    )

    page = owner.get(f"/revisao/times?t={link()}")

    assert "❌ falta" in page.text and "Prancheta: palavra" in page.text
    assert "sem logo" in page.text


def test_revisao_times_lista_lendas(owner) -> None:
    page = owner.get(f"/revisao/times?t={link()}")
    assert "Bita" in page.text  # lenda do Náutico no Figurinha


def test_revisao_times_sem_edicao_e_com_edicao(owner, store) -> None:
    assert "nunca saiu" in owner.get(f"/revisao/times?t={link()}").text

    store.set_latest_edition("nautico", "Assunto", "<p>x</p>", "x", NOW)

    page = owner.get(f"/revisao/times?t={link()}")
    assert "/t/nautico/edicao" in page.text


def test_revisao_linka_revisao_times(owner) -> None:
    assert "/revisao/times?t=" in owner.get(f"/revisao?t={link()}").text
