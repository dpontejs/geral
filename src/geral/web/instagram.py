"""Instagram posts (docs/features/instagram.md): a queue in its own table of the site's SQLite.

A generator puts each post in as a draft (`rascunho`); only the owner approves it on /revisao, and
only approved posts are due or have public images (Meta fetches them by URL). The publisher marks
`publicando` before calling Meta, so a second run of its cron never takes the same post again.
Images live on disk next to the database: `instagram/<slug>/01.jpg`.
"""

import json
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import AwareDatetime, BaseModel, Field, ValidationError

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
# Columns added after the table was in production (PR 3): when a post went to Meta, and whether
# the owner was told it got stuck there.
# `ref`: what the post is made of ("story:12"), so the generator never sends it twice.
NOVAS_COLUNAS = {"publicando_em": "TEXT", "avisado": "INTEGER NOT NULL DEFAULT 0", "ref": "TEXT"}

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
            existentes = {row[1] for row in db.execute("PRAGMA table_info(instagram_posts)")}
            for coluna, tipo in NOVAS_COLUNAS.items():
                if coluna not in existentes:
                    db.execute(f"ALTER TABLE instagram_posts ADD COLUMN {coluna} {tipo}")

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
        ref: str | None = None,
    ) -> bool:
        """A new draft; False (nothing written) when the slug exists, whatever its state."""
        folder = self.images / slug
        with closing(self._connect()) as db, db:
            try:
                db.execute(
                    "INSERT INTO instagram_posts (slug, kind, title, caption, n_images, publish_at,"
                    " created_at, ref) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        slug,
                        kind,
                        title,
                        caption,
                        len(images),
                        publish_at.isoformat(),
                        now.isoformat(),
                        ref,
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
        if action == "publicando":
            changes |= {"publicando_em": now.isoformat(), "avisado": 0}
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

    def refs(self) -> list[str]:
        with closing(self._connect()) as db:
            # A rejected post gives its story back: the owner may have refused the format only.
            rows = db.execute(
                "SELECT DISTINCT ref FROM instagram_posts"
                " WHERE ref IS NOT NULL AND status != 'rejeitado'"
            )
            return sorted(r["ref"] for r in rows)

    def set_creation_id(self, post_id: int, creation_id: str) -> None:
        """Meta's container, kept as soon as it exists: a retry checks it, never makes another."""
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE instagram_posts SET creation_id = ? WHERE id = ?", (creation_id, post_id)
            )

    def travados(self, antes_de: datetime) -> list[Post]:
        """Posts left in `publicando` since before `antes_de` that nobody was told about."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT * FROM instagram_posts WHERE status = 'publicando' AND avisado = 0"
                " AND publicando_em < ?",
                (antes_de.isoformat(),),
            ).fetchall()
        return [_post(r) for r in rows]

    def marcar_avisado(self, post_id: int) -> None:
        with closing(self._connect()) as db, db:
            db.execute("UPDATE instagram_posts SET avisado = 1 WHERE id = ?", (post_id,))

    def image(self, slug: str, n: int) -> Path | None:
        post = self.get(slug)
        if post is None or not 1 <= n <= post.n_images:
            return None
        return self.images / slug / f"{n:02d}.jpg"


# --- API: the generator puts posts in (as drafts), the publisher takes the due ones -----------

SLUG = r"^[a-z0-9][a-z0-9-]{2,59}$"  # it names a folder on disk: no dots, no slashes
MAX_IMAGES = 10  # Meta's carousel limit
MAX_BYTES = 8 * 1024 * 1024  # Meta refuses images over 8 MB
PUBLIC = {"aprovado", "publicando", "publicado"}  # Meta may fetch these; drafts stay private


class PostMeta(BaseModel):
    kind: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=120)
    caption: str = Field(min_length=1, max_length=2200)  # Instagram's caption limit
    publish_at: AwareDatetime
    ref: str | None = Field(default=None, max_length=60)


class MarkIn(BaseModel):
    creation_id: str | None = None
    media_id: str | None = None
    error: str | None = None


def _invalid(detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=422)


def rotas_instagram(
    posts: InstagramStore,
    *,
    authorized: Callable[[Request], bool],
    now: Callable[[], datetime],
    public_url: str,
    notify: Callable[[list[Post]], None],
    historias: Callable[[], dict[str, list[dict]]],
) -> APIRouter:
    """`notify(drafts)`: the owner's daily e-mail with the posts waiting for approval."""
    router = APIRouter()
    Slug = Annotated[str, PathParam(pattern=SLUG)]

    def unauthorized() -> JSONResponse:
        return JSONResponse({"detail": "unauthorized"}, status_code=401)

    @router.put("/api/instagram/posts/{slug}", status_code=204)
    async def put_post(
        request: Request,
        slug: Slug,
        meta: Annotated[str, Form()],
        imagens: list[UploadFile] | None = None,
    ):
        if not authorized(request):
            return unauthorized()
        try:
            info = PostMeta.model_validate(json.loads(meta))
        except (ValueError, ValidationError) as e:
            return _invalid(f"meta: {e}")
        imagens = imagens or []
        if not 1 <= len(imagens) <= MAX_IMAGES:
            return _invalid(f"1 to {MAX_IMAGES} images")
        images = [await f.read(MAX_BYTES + 1) for f in imagens]
        if any(len(i) > MAX_BYTES or not i.startswith(b"\xff\xd8\xff") for i in images):
            return _invalid("images must be JPEG files up to 8 MB")
        added = posts.add(
            slug, info.kind, info.title, info.caption, info.publish_at, images, now(), info.ref
        )
        if not added:
            return JSONResponse({"detail": "this post already exists"}, status_code=409)
        return Response(status_code=204)

    @router.post("/api/instagram/resumo", status_code=204)
    def summary(request: Request):
        """The generator calls it after each run: one e-mail with every draft, none if there is
        none (a post per e-mail would be seven a week)."""
        if not authorized(request):
            return unauthorized()
        if drafts := [p for p in posts.pending() if p.status == "rascunho"]:
            notify(drafts)
        return Response(status_code=204)

    @router.get("/api/instagram/refs")
    def refs(request: Request):
        if not authorized(request):
            return unauthorized()
        return posts.refs()

    @router.get("/api/instagram/historias")
    def stories(request: Request):
        """The accepted stories of each club with special sections (the generator's source)."""
        if not authorized(request):
            return unauthorized()
        return historias()

    @router.get("/api/instagram/posts/due")
    def due(request: Request):
        if not authorized(request):
            return unauthorized()
        return [
            {
                "slug": p.slug,
                "caption": p.caption,
                "publish_at": p.publish_at.isoformat(),
                "creation_id": p.creation_id,  # set: Meta already has the container, reuse it
                "images": [f"{public_url}/i/{p.slug}/{n}.jpg" for n in range(1, p.n_images + 1)],
            }
            for p in posts.due(now())
        ]

    @router.post("/api/instagram/posts/{slug}/{action}", status_code=204)
    def mark(
        request: Request,
        slug: Slug,
        action: Literal["publicando", "publicado", "falhou"],
        body: MarkIn | None = None,
    ):
        if not authorized(request):
            return unauthorized()
        post = posts.get(slug)
        if post is None:
            return JSONResponse({"detail": "no such post"}, status_code=404)
        fields = (body or MarkIn()).model_dump(exclude_none=True)
        if not posts.move(post.id, action, now(), **fields):
            return JSONResponse(
                {"detail": f"cannot go {action} from {post.status}"}, status_code=409
            )
        return Response(status_code=204)

    @router.get("/i/{slug}/{n}.jpg")
    def public_image(slug: Slug, n: int):
        post = posts.get(slug)
        path = posts.image(slug, n) if post is not None and post.status in PUBLIC else None
        if path is None:
            return Response(status_code=404)
        return FileResponse(path, media_type="image/jpeg")

    return router


# --- /revisao: the owner's buttons (the same signed link as the editions) --------------------

ReviewAction = Literal["aprovar", "rejeitar", "publicado-a-mao"]


def revisao_instagram(
    posts: InstagramStore,
    *,
    review_owner: Callable[[str], bool],
    now: Callable[[], datetime],
    timezone: tzinfo,
    not_found: Callable[[Request], Response],
    refused: Callable[[Request, str], Response],
    back: Callable[[str], str],
) -> APIRouter:
    """`refused(request, text)`: the 409 page; `back(token)`: the review page's URL."""
    router = APIRouter()

    def act(request: Request, post_id: int, token: str, change: Callable[[Post], bool]) -> Response:
        post = posts.by_id(post_id) if review_owner(token) else None
        if post is None:
            return not_found(request)
        if not change(post):
            return refused(request, f"Esse post está {post.status}: não dá mais para mudar.")
        return RedirectResponse(back(token), status_code=303)

    @router.get("/revisao/instagram/{post_id}/{n}.jpg")
    def private_image(request: Request, post_id: int, n: int, t: str = ""):
        post = posts.by_id(post_id) if review_owner(t) else None
        path = posts.image(post.slug, n) if post else None
        if path is None:
            return not_found(request)
        response = FileResponse(path, media_type="image/jpeg")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @router.post("/revisao/instagram/aprovar-todos")
    def approve_all(request: Request, t: Annotated[str, Form()] = ""):
        """Every draft at once (a rejected post stays rejected)."""
        if not review_owner(t):
            return not_found(request)
        for post in posts.pending():
            if post.status == "rascunho":
                posts.move(post.id, "aprovar", now())
        return RedirectResponse(back(t), status_code=303)

    @router.post("/revisao/instagram/{post_id}/legenda")
    def caption(
        request: Request,
        post_id: int,
        caption: Annotated[str, Form(min_length=1, max_length=2200)],
        t: Annotated[str, Form()] = "",
    ):
        return act(request, post_id, t, lambda p: posts.edit(p.id, caption=caption.strip()))

    @router.post("/revisao/instagram/{post_id}/horario")
    def when(
        request: Request,
        post_id: int,
        publish_at: Annotated[datetime, Form()],  # <input type="datetime-local">: Brasília
        t: Annotated[str, Form()] = "",
    ):
        local = publish_at.replace(tzinfo=publish_at.tzinfo or timezone)
        return act(request, post_id, t, lambda p: posts.edit(p.id, publish_at=local))

    @router.post("/revisao/instagram/{post_id}/{action}")
    def decide(
        request: Request, post_id: int, action: ReviewAction, t: Annotated[str, Form()] = ""
    ):
        move = "publicado" if action == "publicado-a-mao" else action
        return act(request, post_id, t, lambda p: posts.move(p.id, move, now()))

    return router
