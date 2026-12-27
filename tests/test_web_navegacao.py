"""Finding the way around: the edition page in the site's frame, home links, the games page."""

import re
from datetime import UTC, datetime

import pytest
from webkit import make_client, publish

DAY = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)  # puzzle #8 of every game
GAMES = ["craque-do-dia", "onde-jogou", "quem-e"]


@pytest.fixture
def site(store, mailer, clock):
    clock.now = DAY
    return make_client(store, mailer, clock)


def test_edition_page_wears_the_site_and_embeds_the_newsletter(client) -> None:
    publish(client, "abc", "Elefante News — Notícias — 09/11/2026: ABC acerta com goleiro")

    page = client.get("/t/abc/newsletter").text

    assert "<header>" in page and "Elefante News" in page
    # the headline is the e-mail's own title, in the frame: the page names the edition once
    assert "Notícias — 09/11/2026" in page and "ABC acerta com goleiro" not in page
    assert '<iframe class="edition-frame" src="/t/abc/edicao"' in page
    assert 'href="/">← Voltar para a Geral</a>' in page


def test_raw_edition_opens_its_links_outside_the_frame(client) -> None:
    publish(client, "abc")

    raw = client.get("/t/abc/edicao")

    assert raw.status_code == 200 and '<base target="_top">' in raw.text


def test_raw_edition_of_a_team_without_one_is_404(client) -> None:
    assert client.get("/t/vasco/edicao").status_code == 404


@pytest.mark.parametrize(
    "path", ["/jogos", "/jogos/quem-e", "/jogos/craque-do-dia/geral/2", "/pedir", "/bolao/vasco"]
)
def test_inner_pages_link_back_home_from_the_header(site, path) -> None:
    page = site.get(path).text

    assert '<a href="/">Início</a>' in page.split("</header>")[0]


def test_home_lights_itself_and_its_header_leads_to_the_games(site) -> None:
    page = site.get("/").text
    header = page.split("</header>")[0]

    assert '<a href="/" aria-current="page">Início</a>' in header
    assert '<a href="/jogos">Joguinhos</a>' in header
    assert 'href="/jogos">Todos os joguinhos →</a>' in page  # from the break section


def test_games_page_shows_every_game_with_todays_number_and_editions(site) -> None:
    page = site.get("/jogos")

    assert page.status_code == 200
    for path in GAMES:
        assert f'href="/jogos/{path}"' in page.text
        assert f'href="/jogos/{path}/vasco"' in page.text
    assert page.text.count(">#8 · hoje<") == 3


def test_game_pages_switch_between_games_keeping_the_edition(site) -> None:
    page = site.get("/jogos/quem-e/vasco").text
    tabs = page.split('class="game-tabs"')[1].split("</nav>")[0]

    assert 'href="/jogos/onde-jogou/vasco"' in tabs
    assert 'href="/jogos/craque-do-dia/vasco"' in tabs
    assert 'href="/jogos/quem-e/vasco" aria-current="page"' in tabs
    assert 'href="/jogos">Todos os joguinhos' in tabs


def test_game_tabs_on_the_geral_edition_lead_to_each_games_geral(site) -> None:
    page = site.get("/jogos/quem-e").text
    tabs = page.split('class="game-tabs"')[1].split("</nav>")[0]

    assert 'href="/jogos/onde-jogou"' in tabs and 'href="/jogos/craque-do-dia"' in tabs


def test_edition_page_headline_drops_the_names_already_on_the_page(client) -> None:
    publish(client, "geral", "Geral — Edição geral — 09/11/2026: Flamengo lidera")

    page = client.get("/t/geral").text

    # which edition, without the names above it; the headline is the e-mail's own title
    assert "<b>09/11/2026</b>" in page


def section(page: str, marker: str) -> str:
    return page.split(marker)[1].split("</section>")[0]


def test_home_break_holds_only_the_games(site) -> None:
    intervalo = section(site.get("/").text, 'id="intervalo"')

    for path in GAMES:
        assert f'href="/jogos/{path}"' in intervalo
    assert "Edição geral" not in intervalo and 'href="/pedir"' not in intervalo


def test_general_edition_sits_with_the_torcidas_and_the_request_has_its_own_strip(site) -> None:
    torcidas = section(site.get("/").text, 'id="torcidas"')

    assert "<h3>Edição geral</h3>" in torcidas
    assert '<a class="pedir-strip" href="/pedir">' in torcidas


def test_games_page_cards_are_one_link_each_that_lights_up(site) -> None:
    page = site.get("/jogos").text

    for path in GAMES:
        assert f'<a class="hub-main" href="/jogos/{path}">' in page
    assert ".hub-card:hover" in site.get("/static/geral/jogos.css").text


def test_ticket_team_buttons_share_one_size(site) -> None:
    assert re.search(r"\.picks \{[^}]*grid-template-columns: repeat\(auto-fill", site.get("/").text)


def test_scripts_and_styles_carry_a_version_so_browsers_drop_old_copies(site) -> None:
    page = site.get("/jogos/quem-e").text

    css = re.search(r'href="/static/geral/jogos\.css\?v=([0-9a-f]{8})"', page)
    js = re.search(r'src="/static/geral/quem-e\.js\?v=([0-9a-f]{8})"', page)
    assert css and js and css.group(1) == js.group(1)
    assert site.get(f"/static/geral/jogos.css?v={css.group(1)}").status_code == 200


def test_text_boxes_span_the_board_below_them(site) -> None:
    home = site.get("/").text
    css = site.get("/static/geral/jogos.css").text

    assert re.search(r"\.hero \.lead \{[^}]*max-width: none", home)
    assert re.search(r"\.jogo \.lead \{[^}]*max-width: none", css)


@pytest.mark.parametrize("head", ["<head>", '<HEAD lang="pt-BR">'])
def test_raw_edition_puts_the_base_inside_the_head(client, head) -> None:
    from webkit import AUTH

    from geral.send.resend_sender import UNSUBSCRIBE_PLACEHOLDER

    body = f"<body>{UNSUBSCRIBE_PLACEHOLDER}</body></html>"
    html = f"<!doctype html><html>{head}<title>t</title></head>{body}"
    edition = {"subject": "S", "html": html, "text": "t"}
    client.put("/api/teams/abc/latest-edition", json=edition, headers=AUTH)

    raw = client.get("/t/abc/edicao").text

    assert raw.startswith("<!doctype html>")
    assert f'{head}<base target="_top">' in raw


def test_raw_edition_fits_a_phone_wide_frame(client) -> None:
    # The e-mail is 600 px wide; inside a phone's frame it shrinks instead of being cut off.
    publish(client, "abc")

    raw = client.get("/t/abc/edicao").text

    assert 'table[width="600"] { width: 100% !important; }' in raw
    assert "img { max-width: 100%; height: auto; }" in raw


def test_public_edition_unsubscribe_explains_instead_of_going_home(client) -> None:
    publish(client, "abc")

    raw = client.get("/t/abc/edicao").text

    # No token on a public page: the link leads to the page that says to use one's own e-mail.
    assert '/unsubscribe">s</a>' in raw


def test_edition_page_signs_up_to_its_own_team(client) -> None:
    publish(client, "abc")

    page = client.get("/t/abc/newsletter").text

    assert 'href="/?time=abc#signup">Receber no e-mail</a>' in page


def test_portal_ticks_the_team_it_was_sent_from(client) -> None:
    page = client.get("/?time=abc").text

    assert 'id="p-abc" name="team" value="abc" checked' in page
    assert "checked" not in page.split('id="p-vasco"')[1].split(">")[0]


def test_portal_ignores_an_unknown_team(client) -> None:
    assert client.get("/?time=xyz").status_code == 200


def test_team_without_edition_keeps_its_colours_and_offers_the_first(client) -> None:
    page = client.get("/t/vasco/newsletter")

    assert page.status_code == 404
    assert 'id="club-colours"' in page.text
    assert "Almirante News" in page.text
    assert 'href="/?time=vasco#signup"' in page.text


def test_unknown_team_is_not_promised_an_edition(client) -> None:
    page = client.get("/t/xyz")

    assert page.status_code == 404
    assert "Torcida não encontrada" in page.text
    assert "ainda não tem edição" not in page.text


def test_scoreboard_rows_lead_to_each_team(client) -> None:
    board = section(client.get("/").text, 'id="placar"')

    assert '<a href="/t/vasco"' in board and '<a href="/t/nautico"' in board


def test_signup_error_comes_back_to_the_ticket_and_marks_the_field(client) -> None:
    bad_email = client.post("/subscribe", data={"email": "nope", "team": "vasco"}).text
    no_team = client.post("/subscribe", data={"email": "ana@example.com"}).text

    assert 'action="/subscribe#signup"' in bad_email
    assert 'aria-invalid="true" aria-describedby="signup-erro"' in bad_email
    assert '<p class="error" id="signup-erro" role="alert">' in bad_email
    assert 'role="group" aria-label="Torcidas" aria-describedby="signup-erro"' in no_team
    assert 'aria-invalid="true"' not in no_team


def test_ticket_names_the_club_under_each_nickname(client) -> None:
    signup = client.get("/").text.split('id="signup"')[1].split("</form>")[0]

    assert "Almirante<small>Vasco</small>" in signup
    assert "Elefante<small>ABC</small>" in signup


def test_team_card_without_a_headline_does_not_repeat_the_label(client) -> None:
    publish(client, "abc", "Elefante News — Notícias — 30/11/2026")

    torcidas = section(client.get("/").text, 'id="torcidas"')

    assert torcidas.count("Notícias — 30/11/2026") == 1


def test_break_shows_the_live_games_instead_of_a_promise(site) -> None:
    intervalo = section(site.get("/").text, 'id="intervalo"')

    assert 'href="/jogos/mano"' in intervalo and 'href="/jogos/prancheta"' in intervalo
    assert "Em breve" not in intervalo


def test_only_the_lamps_glow(client) -> None:
    page = client.get("/").text

    assert not re.search(r"nav a\[aria-current\] \{[^}]*text-shadow", page)


def test_site_colours_and_poster_shadow_come_from_the_tokens(client) -> None:
    from pathlib import Path

    css = (
        client.get("/").text
        + (Path(__file__).parents[1] / "src/geral/static/geral/jogos.css").read_text()
    )

    for loose in ("#9AA88F", "#8F978A", "rgba(0, 0, 0, .2)"):
        assert loose not in css, loose
    for token in ("#D9D4C8", "#C9D6C2"):  # only in their own definition in :root
        assert css.count(token) == 1, token
    assert "--cartaz: 6px 6px 0 rgba(0, 0, 0, .35)" in css
