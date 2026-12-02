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
