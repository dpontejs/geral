"""`geral especial-natal`: the Christmas edition, one e-mail per club for each of its followers."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

import geral.__main__ as cli
from geral.config import get_settings
from geral.send.resend_sender import RESEND_BATCH_URL
from geral.teams import load_teams
from geral.web import natal
from geral.web.store import SubscriberStore

WHEN = datetime(2026, 12, 20, 12, tzinfo=UTC)
STATIC = Path(cli.__file__).parent / "static" / "geral"


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "geral.db"
    for name, value in {
        "SUBSCRIBERS_DB": str(path),
        "RESEND_API_KEY": "re_test",
        "NEWSLETTER_FROM": "Geral <geral@geral.test>",
        "PUBLIC_URL": "https://geral.test",
        "SUBSCRIBE_SECRET": "s3cret",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    monkeypatch.chdir(tmp_path)
    store = SubscriberStore(path)
    for email, teams in {
        "vasco@x.com": ["vasco"],
        "two@x.com": ["vasco", "palmeiras"],
        "geral@x.com": ["geral"],
    }.items():
        store.request(email, teams, WHEN)
        store.confirm(email, WHEN)
    store.request("pending@x.com", ["vasco"], WHEN)  # never confirmed
    return store


def run(*args: str):
    return CliRunner().invoke(cli.app, ["especial-natal", *args])


def emails(route) -> list[dict]:
    return [e for call in route.calls for e in json.loads(call.request.content)]


def ok(request: httpx.Request) -> httpx.Response:
    batch = json.loads(request.content)
    return httpx.Response(200, json={"data": [{"id": f"id{i}"} for i in range(len(batch))]})


@respx.mock
def test_without_send_only_saves_the_previews(db, tmp_path) -> None:
    route = respx.post(RESEND_BATCH_URL)

    result = run()

    assert result.exit_code == 0, result.output
    assert not route.called
    assert "vasco: faltam receber 2" in result.output
    assert len(list((tmp_path / "out").glob("especial-natal-*.html"))) == len(natal.CAMISAS)


@respx.mock
def test_each_follower_gets_the_clubs_email_once_from_its_newsletter(db) -> None:
    route = respx.post(RESEND_BATCH_URL).mock(side_effect=ok)

    assert run("--send").exit_code == 0
    assert run("--send").exit_code == 0

    assert sorted((e["to"][0], e["from"]) for e in emails(route)) == [
        ("two@x.com", "Almirante News <almirante@geral.test>"),
        ("two@x.com", "Porco News <porco@geral.test>"),
        ("vasco@x.com", "Almirante News <almirante@geral.test>"),
    ]


@respx.mock
def test_a_club_that_fails_does_not_stop_the_others_and_goes_out_on_the_next_run(db) -> None:
    def no_vasco(request: httpx.Request) -> httpx.Response:
        if "Almirante" in json.loads(request.content)[0]["from"]:
            return httpx.Response(422, json={})
        return ok(request)

    route = respx.post(RESEND_BATCH_URL).mock(side_effect=no_vasco)
    assert run("--send").exit_code == 1
    assert db.announced(natal.name("palmeiras")) == {"two@x.com"}
    assert db.announced(natal.name("vasco")) == set()

    route.reset()
    route.mock(side_effect=ok)
    run("--send")
    assert sorted(e["to"][0] for e in emails(route)) == ["two@x.com", "vasco@x.com"]


@respx.mock
def test_to_sends_every_club_to_that_address_and_marks_nobody(db) -> None:
    route = respx.post(RESEND_BATCH_URL).mock(side_effect=ok)

    assert run("--to", "me@x.com").exit_code == 0

    assert [e["to"][0] for e in emails(route)] == ["me@x.com"] * len(natal.CAMISAS)
    assert len(natal.pending(db, "vasco")) == 2


def test_every_club_has_its_edition_with_images_on_the_public_page(db) -> None:
    assert set(natal.CAMISAS) == {t.slug for t in load_teams().values() if t.listed}
    for clube, camisas in natal.CAMISAS.items():
        html, text = natal.render(get_settings(), clube)
        assert len(natal.idolos_do_clube(clube)) == 5
        for i in natal.idolos_do_clube(clube):
            assert i["nome"] in html and i["nome"] in text
        assert all(c.startswith(f"{clube}-") for c in camisas)
        images = re.findall(r'src="https://geral\.test/static/geral/([^"]+)"', html)
        assert {f"natal/{clube}-idolos.jpg", f"natal/{clube}-camisas.jpg"} <= set(images)
        for image in images:  # every image is served by the page
            assert (STATIC / image).is_file(), image
