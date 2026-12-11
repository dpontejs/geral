import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from geral.__main__ import STATIC, app
from geral.models import NextMatch
from geral.summarizer.pipeline import render_prompt
from geral.teams import Team, UnknownTeam, get_team, load_teams

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def test_load_teams_validates_catalog():
    teams = load_teams()

    assert {"vasco", "palmeiras", "abc", "nautico", "csa"} <= teams.keys()
    for slug, team in teams.items():
        assert team.slug == slug
        assert HEX.match(team.accent)
        assert team.espn_id > 0
        assert team.leagues


def test_catalog_brands():
    teams = load_teams()

    assert teams["vasco"].newsletter == "Almirante News"
    assert teams["palmeiras"].newsletter == "Porco News"
    assert teams["abc"].newsletter == "Elefante News"
    assert teams["nautico"].newsletter == "Timbu News"
    assert teams["csa"].newsletter == "Azulão News"


def test_get_team_unknown_lists_valid_slugs():
    with pytest.raises(UnknownTeam) as exc:
        get_team("xyz")

    assert "vasco" in str(exc.value)


def test_load_teams_rejects_duplicate_espn_id(tmp_path):
    catalog = tmp_path / "teams.toml"
    entry = """
[{slug}]
name = "Time"
newsletter = "Time News"
fans = "torcedores"
espn_id = 1
ge_url = "https://ge.globo.com/futebol/times/time/"
news_query = "Time futebol"
keywords = ["time"]
accent = "#000000"
leagues = ["bra.1"]
"""
    catalog.write_text(entry.format(slug="a") + entry.format(slug="b"), encoding="utf-8")

    with pytest.raises(ValueError, match="espn_id"):
        load_teams(catalog)


def test_team_mentions_matches_keywords():
    team = get_team("nautico")

    assert team.mentions("Timbu vence em casa")
    assert team.mentions("NÁUTICO anuncia reforço")
    assert not team.mentions("Sport vence o clássico")


def test_team_short_word_keyword_needs_word_boundary():
    team = get_team("abc")

    assert team.mentions("ABC empata em Natal")
    assert not team.mentions("Programa abcdário do futebol")


def test_team_logo_comes_from_espn():
    assert get_team("vasco").logo == "https://a.espncdn.com/i/teamlogos/soccer/500/3454.png"


def test_outdated_espn_crests_are_served_by_geral():
    """ESPN still has ABC's and CSA's old crests: the current ones are served by the site."""
    for slug in ("abc", "csa"):
        logo = get_team(slug).logo
        assert logo == f"https://geral.diegoponte.dev/static/{slug}/escudo.png"
        assert (STATIC / slug / "escudo.png").exists()


def test_team_is_frozen():
    team = get_team("vasco")
    with pytest.raises(ValidationError):
        team.name = "Outro"  # type: ignore[misc]
    assert isinstance(team, Team)


def test_source_has_no_hardcoded_club() -> None:
    # Every club-specific word comes from teams.toml; the code and prompts are generic.
    source = Path(__file__).parents[1] / "src" / "geral"
    leftovers = [
        f"{path.relative_to(source)}:{n}"
        for path in source.rglob("*")
        if path.suffix in {".py", ".md", ".j2"}
        # The importer reads the moved-in app's own schema (columns `flamengo_home`, `fla_goals`).
        and path.name != "legacy.py"
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"flamengo|urubu|rubro-negr|mengão", line, re.IGNORECASE)
    ]
    assert leftovers == []


def test_prompts_name_the_team() -> None:
    nautico = get_team("nautico")
    match = NextMatch(
        opponent="Sport",
        competition="Série B",
        date=datetime(2026, 11, 14, 16, tzinfo=UTC),
        is_home=True,
    )

    prompt = render_prompt(
        "intro", team=nautico, topics=[], last_match=None, label="Pré-jogo", next_match=match
    )

    assert '"Timbu News", sobre o Náutico' in prompt
    assert "Náutico x Sport" in prompt


def test_unknown_team_exits_2_listing_valid_slugs(tmp_path) -> None:
    result = CliRunner().invoke(app, ["preview", "--team", "xyz", "--edition", "news"])

    assert result.exit_code == 2
    assert "nautico" in result.output


def test_flamengo_is_the_urubu_news_and_is_on_the_portal() -> None:
    flamengo = load_teams()["flamengo"]

    assert flamengo.newsletter == "Urubu News" and flamengo.accent == "#A51C24"
    assert flamengo.espn_id == 819 and "fifa.cwc" in flamengo.leagues
    assert set(flamengo.other_sports) == {"Basquete", "Vôlei", "Futebol feminino"}
    assert flamengo.listed  # the switch is done; a team moving in waits with listed = false


def test_every_team_has_its_brand_files() -> None:
    static = Path(__file__).parents[1] / "src" / "geral" / "static"
    for slug in load_teams():
        for name in ("icon-512.png", "logo-email.png", "og-image.png"):
            assert (static / slug / name).exists(), f"{slug}/{name}"


def test_ge_tables_require_ge_id():
    with pytest.raises(ValidationError, match="ge_id"):
        Team(
            slug="abc",
            name="ABC",
            newsletter="Elefante News",
            fans="abecedistas",
            espn_id=9965,
            ge_url="https://ge.globo.com/rn/futebol/times/abc/",
            news_query="ABC",
            keywords=("abc",),
            accent="#141414",
            leagues=("bra.copa_do_nordeste",),
            ge_tables={"Potiguar": "https://ge.globo.com/rn/futebol/campeonato-potiguar/"},
        )


def test_abc_follows_series_c_and_d_and_potiguar_on_ge():
    # Série D 2026 holds the ABC's last matches (form, last game) until the 2027 season.
    abc = load_teams()["abc"]

    assert abc.ge_id == 350
    assert set(abc.ge_tables) == {"Série C", "Série D", "Potiguar"}


def test_cbf_tables_need_cbf_id_and_a_ge_table():
    abc = load_teams()["abc"]

    with pytest.raises(ValidationError, match="cbf_id"):
        Team.model_validate(abc.model_dump() | {"cbf_id": None})
    with pytest.raises(ValidationError, match="ge_tables"):
        Team.model_validate(abc.model_dump() | {"cbf_tables": {"Série Z": "x"}})


def test_abc_takes_series_c_and_d_goals_from_cbf():
    abc = load_teams()["abc"]

    assert abc.cbf_id == 20042
    assert abc.cbf_tables == {
        "Série C": "campeonato-brasileiro/serie-c",
        "Série D": "campeonato-brasileiro/serie-d",
    }


def test_csa_follows_series_d_and_alagoano_on_ge_with_cbf_goals():
    csa = load_teams()["csa"]

    assert (csa.espn_id, csa.ge_id, csa.cbf_id) == (7531, 341, 20045)
    assert set(csa.ge_tables) == {"Série D", "Alagoano"}
    assert csa.cbf_tables == {"Série D": "campeonato-brasileiro/serie-d"}
    assert csa.league is None  # ESPN has no table for the Série D
    assert set(csa.other_sports) == {"Categorias de base"}  # the youth teams in "Saiba mais"


def test_csa_club_terms_leave_out_the_sao_caetano():
    # "Azulão" names the São Caetano too: idols and stories need "CSA" itself.
    csa = load_teams()["csa"]

    assert csa.club_terms == ("CSA",)
    assert csa.mentions("Azulão vence o CRB no Rei Pelé")


def test_specials_teams_have_a_wikipedia_article():
    specials = [t for t in load_teams().values() if t.specials]

    assert {t.slug for t in specials} == {
        "abc",
        "nautico",
        "csa",
        "vasco",
        "palmeiras",
        "flamengo",
        "bahia",
    }
    assert all(t.wikipedia and t.club_terms for t in specials)
    assert get_team("nautico").classics[0] == "Clássico dos Clássicos"
    assert "Clássico dos Milhões" in get_team("vasco").classics
    assert "Clássico dos Milhões" in get_team("flamengo").classics
    assert {"Derby Paulista", "Choque-Rei"} <= set(get_team("palmeiras").classics)


def test_big_clubs_club_terms_name_only_the_club():
    # "alviverde", "rubro-negro", "cruzmaltino" are other clubs' too (Coritiba, Sport, Portuguesa)
    for slug in ("vasco", "palmeiras", "flamengo"):
        assert get_team(slug).club_terms == (get_team(slug).name,)


def test_news_weekdays_follow_specials():
    assert get_team("abc").news_weekdays == (0, 3)
    assert get_team("csa").news_weekdays == (0, 3)  # Thursday news with stories, off-season
    assert get_team("flamengo").news_weekdays == (0, 3)
    assert get_team("vasco").news_weekdays == (0, 3)
    assert get_team("vasco").model_copy(update={"specials": False}).news_weekdays == (0,)


def test_csa_leaves_out_the_mancha_azul():
    csa = load_teams()["csa"]

    assert csa.excludes("Briga da Mancha Azul") and not csa.excludes("CSA vence")
    assert not get_team("abc").excludes("Mancha Azul")  # only the CSA
