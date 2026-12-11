"""Instagram posts (docs/features/instagram.md): a queue in its own table of the site's SQLite.

A generator puts each post in as a draft (`rascunho`); only the owner approves it on /revisao, and
only approved posts are due or have public images (Meta fetches them by URL). The publisher marks
`publicando` before calling Meta, so a second run of its cron never takes the same post again.
Images live on disk next to the database: `instagram/<slug>/01.jpg`.
"""

import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS instagram_posts (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    caption TEXT NOT NULL,
    n_images INTEGER NOT NULL,
    publish_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'rascunho',
    approved_at TEXT,
    creation_id TEXT,
    media_id TEXT,
    error TEXT,
    created_at TEXT NOT NULL
);
"""

STATES = ("rascunho", "aprovado", "publicando", "publicado", "rejeitado", "falhou")
# action -> (states it may start from, state it leads to)
TRANSITIONS = {
    "aprovar": ({"rascunho", "rejeitado", "falhou"}, "aprovado"),
    "rejeitar": ({"rascunho", "aprovado", "falhou"}, "rejeitado"),
    "publicando": ({"aprovado"}, "publicando"),
    "publicado": ({"publicando", "aprovado"}, "publicado"),  # from `aprovado`: posted by hand
    "falhou": ({"publicando"}, "falhou"),
}
LOCKED = {"publicando", "publicado"}  # Meta has it (or is getting it): no more edits


@dataclass(frozen=True)
class Post:
    id: int
    slug: str
    kind: str
    title: str
    caption: str
    n_images: int
    publish_at: datetime
    status: str
    approved_at: datetime | None
    creation_id: str | None
    media_id: str | None
    error: str | None


def _post(row: sqlite3.Row) -> Post:
    approved = row["approved_at"]
    return Post(
        id=row["id"],
        slug=row["slug"],
        kind=row["kind"],
        title=row["title"],
        caption=row["caption"],
        n_images=row["n_images"],
        publish_at=datetime.fromisoformat(row["publish_at"]),
        status=row["status"],
        approved_at=datetime.fromisoformat(approved) if approved else None,
        creation_id=row["creation_id"],
        media_id=row["media_id"],
        error=row["error"],
    )


class InstagramStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.images = self.path.parent / "instagram"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def add(
        self,
        slug: str,
        kind: str,
        title: str,
        caption: str,
        publish_at: datetime,
        images: list[bytes],
        now: datetime,
    ) -> bool:
        """A new draft; False (nothing written) when the slug exists, whatever its state."""
        folder = self.images / slug
        with closing(self._connect()) as db, db:
            try:
                db.execute(
                    "INSERT INTO instagram_posts (slug, kind, title, caption, n_images, publish_at,"
                    " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        slug,
                        kind,
                        title,
                        caption,
                        len(images),
                        publish_at.isoformat(),
                        now.isoformat(),
                    ),
                )
            except sqlite3.IntegrityError:
                return False
            # Inside the transaction: a failed write rolls the row back with it.
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            for n, data in enumerate(images, 1):
                (folder / f"{n:02d}.jpg").write_bytes(data)
        return True

    def _one(self, where: str, value) -> Post | None:
        with closing(self._connect()) as db:
            row = db.execute(
                f"SELECT * FROM instagram_posts WHERE {where} = ?", (value,)
            ).fetchone()
        return _post(row) if row else None

    def get(self, slug: str) -> Post | None:
        return self._one("slug", slug)

    def by_id(self, post_id: int) -> Post | None:
        return self._one("id", post_id)

    def pending(self) -> list[Post]:
        """Everything the owner may still act on, the soonest first."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT * FROM instagram_posts WHERE status != 'publicado' ORDER BY publish_at, id"
            ).fetchall()
        return [_post(r) for r in rows]

    def due(self, now: datetime) -> list[Post]:
        """Approved posts whose time came; the publisher marks each `publicando` before posting."""
        return [p for p in self.pending() if p.status == "aprovado" and p.publish_at <= now]

    def move(self, post_id: int, action: str, now: datetime, **fields: str | None) -> bool:
        """Applies `action` (a key of TRANSITIONS); False when the post is not in a state it
        starts from. `fields`: creation_id, media_id or error, kept with the new state."""
        sources, target = TRANSITIONS[action] if action in TRANSITIONS else (None, None)
        if target is None:
            raise ValueError(f"unknown action {action!r}")
        assert set(fields) <= {"creation_id", "media_id", "error"}, fields
        changes = dict(fields, status=target)
        if action == "aprovar":
            changes |= {"approved_at": now.isoformat(), "error": None}
        sets = ", ".join(f"{k} = ?" for k in changes)
        marks = ", ".join("?" * len(sources))
        with closing(self._connect()) as db, db:
            # One statement checks and moves: two publishers racing cannot both take the post.
            cur = db.execute(
                f"UPDATE instagram_posts SET {sets} WHERE id = ? AND status IN ({marks})",
                (*changes.values(), post_id, *sorted(sources)),
            )
        return cur.rowcount == 1

    def edit(
        self, post_id: int, caption: str | None = None, publish_at: datetime | None = None
    ) -> bool:
        """The owner's caption or time; False once the post is with Meta."""
        changes = {}
        if caption is not None:
            changes["caption"] = caption
        if publish_at is not None:
            changes["publish_at"] = publish_at.isoformat()
        sets = ", ".join(f"{k} = ?" for k in changes) or "id = id"
        marks = ", ".join("?" * len(LOCKED))
        with closing(self._connect()) as db, db:
            cur = db.execute(
                f"UPDATE instagram_posts SET {sets} WHERE id = ? AND status NOT IN ({marks})",
                (*changes.values(), post_id, *sorted(LOCKED)),
            )
        return cur.rowcount == 1

    def image(self, slug: str, n: int) -> Path | None:
        post = self.get(slug)
        if post is None or not 1 <= n <= post.n_images:
            return None
        return self.images / slug / f"{n:02d}.jpg"
