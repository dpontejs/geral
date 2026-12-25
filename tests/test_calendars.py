"""The calendar GitHub Actions publishes: stored by the page, read by `due` and the Central."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from typer.testing import CliRunner
from webkit import AUTH

import geral.__main__ as cli
from geral.central import build
from geral.config import get_settings
from geral.models import NextMatch
from geral.schedule import Fixture
from geral.stats.espn import StatsUnavailable
from geral.web.calendars import CalendarStore, TeamCalendar
from geral.web.store import SubscriberStore

TZ = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 10, 18, 14, 45, tzinfo=TZ)
KICKOFF = datetime(2026, 10, 18, 18, 30, tzinfo=TZ)
CALENDAR = TeamCalendar(
    fixtures=[
        Fixture(
            match_id="1",
            league="bra.1",
            kickoff=KICKOFF,
            time_valid=True,
            state="pre",
            home="Vasco",
            away="Bahia",
        )
    ],
    next_match=NextMatch(opponent="Bahia", competition="Série A", date=KICKOFF, match_id="1"),
)
DUE = "vasco\tpre\t2026-10-18\tPré-jogo — 18/10/2026\tsend\n"


def espn_down(team, settings, now):
    raise StatsUnavailable("espn answers 403")


@pytest.fixture
def db(tmp_path, monkeypatch):
    """The page's database, with one Vasco subscriber, on a server ESPN refuses."""
    path = tmp_path / "subscribers.db"
    monkeypatch.setenv("SUBSCRIBERS_DB", str(path))
    get_settings.cache_clear()
    store = SubscriberStore(path)
    store.request("ana@example.com", ["vasco"], NOW)
    store.confirm("ana@example.com", NOW)
    monkeypatch.setattr(cli, "_now", lambda: NOW)
    monkeypatch.setattr(cli, "_fixtures", espn_down)
    yield path
    get_settings.cache_clear()


def test_due_plans_with_the_published_calendar(db) -> None:
    CalendarStore(db).save("vasco", CALENDAR, NOW - timedelta(hours=23))

    assert CliRunner().invoke(cli.app, ["due", "--all"]).stdout == DUE


def test_due_ignores_a_stale_calendar(db) -> None:
    CalendarStore(db).save("vasco", CALENDAR, NOW - timedelta(hours=25))

    assert CliRunner().invoke(cli.app, ["due", "--all"]).stdout == ""


def test_due_without_a_published_calendar_reads_it_live(db, monkeypatch) -> None:
    monkeypatch.setattr(cli, "_fixtures", lambda team, settings, now: CALENDAR.fixtures)

    assert CliRunner().invoke(cli.app, ["due", "--all"]).stdout == DUE


def test_an_empty_calendar_is_a_calendar(db, monkeypatch) -> None:
    """Off-season: no matches is an answer, not a reason to ask ESPN again."""
    CalendarStore(db).save("vasco", TeamCalendar(fixtures=[]), NOW)

    def asked(team, settings, now):
        raise AssertionError("must not ask live")

    monkeypatch.setattr(cli, "_fixtures", asked)

    assert CliRunner().invoke(cli.app, ["due", "--all"]).exit_code == 0


def test_central_shows_the_published_next_match(db, monkeypatch) -> None:
    class Down:
        def get_next_match(self, now):
            raise RuntimeError("espn answers 403")

    monkeypatch.setattr(build, "stats_client_for", lambda team, tz: Down())
    calendars = CalendarStore(db)
    calendars.save("vasco", CALENDAR, NOW)

    [match] = build.team_next_matches(NOW, saved=calendars.next_match)
    assert (match.team_slug, match.opponent, match.kickoff) == ("vasco", "Bahia", KICKOFF)
    assert build.team_next_matches(KICKOFF, saved=calendars.next_match) == []  # already started


def test_page_stores_the_calendar_only_with_the_token(client, store) -> None:
    body = CALENDAR.model_dump(mode="json")
    url = "/api/teams/vasco/calendar"

    assert client.put(url, json=body).status_code == 401
    assert client.put("/api/teams/nope/calendar", json=body, headers=AUTH).status_code == 404
    assert client.put(url, json={"fixtures": "x"}, headers=AUTH).status_code == 422
    assert client.put(url, json=body, headers=AUTH).status_code == 204


def test_calendar_command_publishes_every_team_it_can_read(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_URL", "https://geral.test")
    monkeypatch.setenv("SUBSCRIBERS_API_TOKEN", "tok")
    get_settings.cache_clear()

    class Client:
        def get_next_match(self, now):
            return CALENDAR.next_match

    def fixtures(team, settings, now):
        if team.slug == "abc":
            raise StatsUnavailable("ge down")
        return CALENDAR.fixtures

    monkeypatch.setattr(cli, "_fixtures", fixtures)
    monkeypatch.setattr(cli, "stats_client_for", lambda team, tz_name: Client())
    with respx.mock(assert_all_called=False) as router:
        put = router.put(url__regex=r"https://geral\.test/api/teams/\w+/calendar")
        put.mock(return_value=httpx.Response(204))
        result = CliRunner().invoke(cli.app, ["calendar"])
        sent = {call.request.url.path.split("/")[3]: call.request for call in put.calls}
        put.mock(return_value=httpx.Response(503))
        all_failed = CliRunner().invoke(cli.app, ["calendar"])
    get_settings.cache_clear()

    assert result.exit_code == 0, result.output
    assert "vasco" in sent and "abc" not in sent
    assert sent["vasco"].headers["Authorization"] == "Bearer tok"
    assert TeamCalendar.model_validate_json(sent["vasco"].content) == CALENDAR
    assert all_failed.exit_code == 1
