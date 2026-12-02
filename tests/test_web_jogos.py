def test_quanto_foi_is_gone(client) -> None:
    assert client.get("/jogos/quanto-foi").status_code == 404
    assert (
        client.post("/api/jogos/quanto-foi/geral/1", json={"guesses": [[0, 0]]}).status_code == 404
    )
    assert "quanto-foi" not in client.get("/").text


def test_intervalo_cards_share_one_layout(client) -> None:
    intervalo = client.get("/").text.split('id="intervalo"', 1)[1].split("</section>", 1)[0]

    cards = intervalo.count('class="board mini')
    # the four daily games and the two live rooms; the bolão "em breve" left for them
    assert cards == 6
    assert 'href="/jogos/velha"' in intervalo
    assert intervalo.count('class="lamp tag"') == cards
    assert intervalo.count('class="lamp title"') == cards
    assert intervalo.count('class="go') == cards  # a footer on every card, playable or not
    assert 'class="lamp big' not in intervalo and 'class="series"' not in intervalo


def test_craque_page_does_not_say_nome_de_guerra(client) -> None:
    assert "nome de guerra" not in client.get("/jogos/craque-do-dia").text.lower()


GAMES_WITH_THE_HELPERS = [
    "/jogos/craque-do-dia",
    "/jogos/quem-e",
    "/jogos/onde-jogou",
    "/jogos/velha",
    "/jogos/velha/duelo",
    "/jogos/7a0/geral",
    "/jogos/prancheta",
    "/jogos/mano",
]


def test_games_load_the_shared_helpers_and_never_the_browsers_confirm(client) -> None:
    from pathlib import Path

    for path in GAMES_WITH_THE_HELPERS:
        assert "/static/geral/jogo-comum.js" in client.get(path).text, path
    static = Path(__file__).parents[1] / "src/geral/static/geral"
    for script in static.glob("*.js"):
        assert "confirm(" not in script.read_text(), script.name  # blocked in in-app browsers


def test_long_games_offer_to_continue_a_kept_one(client) -> None:
    assert 'id="cr-continuar" hidden' in client.get("/jogos/carreira").text
    assert 'id="s7-continuar" hidden' in client.get("/jogos/7a0/geral").text


def test_prancheta_asks_a_phone_lying_down_to_stand_up(client) -> None:
    from pathlib import Path

    page = client.get("/jogos/prancheta").text
    # outside the stage, which the script rewrites; the stage itself is not one live region
    assert page.index('class="pr-gire') < page.index('id="palco"')
    assert '<div class="palco" id="palco">' in page
    js = (Path(__file__).parents[1] / "src/geral/static/geral/prancheta.js").read_text()
    assert '<ol id="feed" aria-live="polite">' in js  # the guesses are what gets announced


def test_velha_categories_are_readable_letters(client) -> None:
    import re
    from pathlib import Path

    css = (Path(__file__).parents[1] / "src/geral/static/geral/jogos.css").read_text()
    rule = re.search(r"\.velha-head \{([^}]*)\}", css).group(1)
    assert "var(--display)" in rule and "clamp(13px" in rule


def test_carreira_starts_with_no_club_picked_and_names_its_scales(client) -> None:
    page = client.get("/jogos/carreira").text

    assert '<option value="" selected disabled>Escolha o clube</option>' in page
    assert " selected>" not in page.split('id="cr-clube"')[1].split("</select>")[0].replace(
        'value="" selected disabled>', ""
    )
    assert "<small>média</small>" in page  # not "geral": that's the site's name
    assert 'id="cr-desfazer" hidden' in page and 'id="cr-comecar" hidden' in page
