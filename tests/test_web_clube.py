"""The club's page (/t/<slug>): everything of the club in one place."""

import re
from datetime import timedelta

import pytest
from webkit import make_client, publish

from geral.models import NextMatch
from geral.teams import load_teams
from geral.web.calendars import CalendarStore, TeamCalendar

CLUBES = [t.slug for t in load_teams().values() if t.listed]


@pytest.fixture
def site(store, mailer, clock):
    return make_client(store, mailer, clock, CONTAS=True, FIGURINHA=True)


@pytest.mark.parametrize("slug", CLUBES)
def test_every_club_has_its_page_and_every_link_in_it_opens(site, slug) -> None:
    resposta = site.get(f"/t/{slug}")
    assert resposta.status_code == 200
    conteudo = resposta.text.split('<main id="inicio">')[1].split("</main>")[0]
    links = set(re.findall(r'href="(/[^"#]+)"', conteudo))
    assert {"/jogos/figurinha", "/jogos/mano", "/loja", "/loja/idolos"} <= links
    # CSA has no Quem é? of its own yet
    assert (f"/jogos/quem-e/{slug}" in links) == (slug != "csa")
    for link in links:
        assert site.get(link).status_code == 200, link
    fotos = set(re.findall(r'src="(/static/[^"?]+)', conteudo))
    assert len(fotos) >= 10
    for foto in fotos:
        assert site.get(foto).status_code == 200, foto
    previa = re.search(r'og:image" content="https://geral\.test([^"]+)"', resposta.text)[1]
    assert previa == f"/static/{slug}/previa.jpg" and site.get(previa).status_code == 200


def test_the_next_match_leads_the_page_and_a_time_not_set_is_not_shown(site, store, clock) -> None:
    assert 'class="prox' not in site.get("/t/abc").text
    jogo = NextMatch(
        opponent="Laguna",
        competition="Potiguar",
        date=(clock.now + timedelta(days=3)).replace(hour=19, minute=0),
        venue="Frasqueirão",
    )
    calendario = CalendarStore(store.path)
    calendario.save("abc", TeamCalendar(fixtures=[], next_match=jogo), clock.now)
    pagina = site.get("/t/abc").text
    assert "ABC x Laguna" in pagina and "16h · Frasqueirão · Potiguar" in pagina

    fora = jogo.model_copy(update={"is_home": False, "date": jogo.date.replace(hour=3)})
    calendario.save("abc", TeamCalendar(fixtures=[], next_match=fora), clock.now)
    pagina = site.get("/t/abc").text
    assert "Laguna x ABC" in pagina and "00h" not in pagina


def test_the_days_player_is_not_named(site) -> None:
    pagina = site.get("/t/abc").text
    quem = site.get("/jogos/quem-e/abc").text
    assert "? ? ?" in pagina and "e mais" in pagina
    numero = quem.split('data-number="')[1].split('"')[0]
    resposta = site.post(
        f"/api/jogos/quem-e/abc/{numero}", json={"palpites": [], "desistiu": True}
    ).json()
    nome = resposta["reveal"]["nome"]
    assert nome and nome not in pagina


def test_the_form_signs_up_to_the_club(site, store, mailer) -> None:
    assert 'name="team" value="abc"' in site.get("/t/abc").text
    site.post("/subscribe", data={"email": "ze@example.com", "team": ["abc"]})
    assert mailer.sent[-1][0] == "ze@example.com" and mailer.sent[-1][2] == ["abc"]


def test_without_accounts_and_figurinha_the_page_does_not_offer_them(client) -> None:
    pagina = client.get("/t/abc").text
    assert "/loja" not in pagina and "/jogos/figurinha" not in pagina


def test_an_edition_kept_from_before_loses_the_outlets_photo(client) -> None:
    publish(client, "abc")
    from geral.web.store import FOTO_DE_MATERIA

    velha = '<img src="https://s2-ge.glbimg.com/x.jpg" alt="t" width="512" height="268" style="x">'
    nova = velha.replace("268", "288")
    assert FOTO_DE_MATERIA.sub("", f"<div>{velha}</div>{nova}") == f"<div></div>{nova}"
    assert 'href="/t/abc/newsletter"' in client.get("/t/abc").text
    assert 'src="/t/abc/edicao"' in client.get("/t/abc/newsletter").text
