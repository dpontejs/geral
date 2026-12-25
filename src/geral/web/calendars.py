"""Each team's match calendar, published by GitHub Actions (`geral calendar`).

ESPN refuses the address of the server the page runs on, so the page plans with this copy. Stale
is unknown: whoever reads it goes back to asking the sources live.
"""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from geral.models import NextMatch
from geral.schedule import Fixture

# The workflow runs every 2 h, but GitHub drops many scheduled runs.
MAX_AGE = timedelta(hours=24)

SCHEMA = """
CREATE TABLE IF NOT EXISTS team_calendars (
    team TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,
    calendar TEXT NOT NULL
);
"""


class TeamCalendar(BaseModel):
    fixtures: list[Fixture]
    next_match: NextMatch | None = None


class CalendarStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA)

    def save(self, team: str, calendar: TeamCalendar, now: datetime) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO team_calendars VALUES (?, ?, ?)",
                (team, now.isoformat(), calendar.model_dump_json()),
            )

    def fresh(self, team: str, now: datetime) -> TeamCalendar | None:
        """The team's calendar, or None when there is none or it is older than MAX_AGE."""
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT fetched_at, calendar FROM team_calendars WHERE team = ?", (team,)
            ).fetchone()
        if row is None or now - datetime.fromisoformat(row[0]) > MAX_AGE:
            return None
        return TeamCalendar.model_validate_json(row[1])

    def next_match(self, team: str, now: datetime) -> NextMatch | None:
        saved = self.fresh(team, now)
        match = saved.next_match if saved else None
        return match if match and match.date > now else None
