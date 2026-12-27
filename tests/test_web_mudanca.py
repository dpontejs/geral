"""The former address (web/mudanca.py): same page at the new one; what must stay, stays."""

import pytest
from webkit import ANA, NOW, SECRET, make_client

from geral.web.tokens import make_token

ANTIGO = {"host": "geral.antigo"}


@pytest.fixture
def mudou(store, mailer, clock):
    return make_client(store, mailer, clock, MOVED_HOSTS="geral.antigo, www.geral.test")


@pytest.mark.parametrize(
    "path", ["/", "/jogos/quem-e/abc?de=grupo-abc", "/jogos/figurinha/s/abc123", "/nao-existe"]
)
def test_a_page_leads_to_the_same_one_at_the_new_address(mudou, path) -> None:
    antiga = mudou.get(path, headers=ANTIGO, follow_redirects=False)

    assert antiga.status_code == 302
    assert antiga.headers["location"] == f"https://geral.test{path}"
    assert "set-cookie" not in antiga.headers  # the origin is counted at the new address
    assert mudou.get("/", headers={"host": "www.geral.test"}, follow_redirects=False).is_redirect


@pytest.mark.parametrize(
    "path", ["/static/geral/icon-512.png", "/health", "/version.json", "/api/jogos/salas-abertas"]
)
def test_pictures_apis_and_probes_answer_at_the_old_address(mudou, path) -> None:
    assert mudou.get(path, headers=ANTIGO, follow_redirects=False).status_code == 200


def test_one_click_unsubscribe_of_an_old_email_still_works(mudou, store) -> None:
    store.request(ANA, ["vasco"], NOW)
    store.confirm(ANA, NOW)
    token = make_token(SECRET, "unsubscribe", ANA, NOW)

    saida = mudou.post(
        "/unsubscribe", params={"token": token}, headers=ANTIGO, follow_redirects=False
    )

    assert saida.status_code == 200
    assert store.get(ANA).status == "unsubscribed"


def test_the_current_address_and_an_unset_list_change_nothing(mudou, client) -> None:
    assert mudou.get("/", follow_redirects=False).status_code == 200
    assert client.get("/", headers=ANTIGO, follow_redirects=False).status_code == 200


NAVEGADOR = {"user-agent": "Mozilla/5.0 (iPhone) Safari/605", **ANTIGO}


def test_a_browser_is_handed_over_with_what_it_keeps(mudou) -> None:
    ponte = mudou.get(
        "/jogos/quem-e/abc?de=x&b=</script><b>", headers=NAVEGADOR, follow_redirects=False
    )

    assert ponte.status_code == 200 and ponte.headers["cache-control"] == "no-store"
    assert "localStorage" in ponte.text and "https://geral.test/jogos/quem-e/abc?de=x" in ponte.text
    assert r"b=\u003c/script>\u003cb>" in ponte.text.replace("%3C", r"\u003c").replace("%3E", ">")
    assert ponte.text.count("</script>") == 1  # nothing in the address leaves its string
    robo = {"user-agent": "Mozilla/5.0 (compatible; facebookexternalhit/1.1)", **ANTIGO}
    assert mudou.get("/", headers=robo, follow_redirects=False).status_code == 302


def test_only_a_site_that_moved_takes_things_in(mudou, client) -> None:
    pagina = mudou.get("/").text
    assert '["geral.antigo", "www.geral.test"].includes(hostname)' in pagina
    assert 'url.hostname = "geral.antigo"' in pagina  # where it asks, once
    assert "#geral=" not in client.get("/").text
