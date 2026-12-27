"""The Geral's former addresses: their pages lead to the same page at the current one."""

from starlette.datastructures import URL
from starlette.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# These answer where they are asked: pictures in sent e-mails, open matches, the runs, the probes.
FICAM = ("/static/", "/api/", "/i/", "/health", "/version.json")


class EnderecoAntigo:
    def __init__(self, app: ASGIApp, hosts: set[str], public_url: str) -> None:
        self.app = app
        self.hosts = hosts
        self.public_url = public_url

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # a form's POST also stays: the one-click unsubscribe of old e-mails follows no redirect
        if (
            scope["type"] == "http"
            and scope["method"] in ("GET", "HEAD")
            and not scope["path"].startswith(FICAM)
        ):
            url = URL(scope=scope)
            if (url.hostname or "").lower() in self.hosts:
                destino = self.public_url + url.path + (f"?{url.query}" if url.query else "")
                await RedirectResponse(destino, status_code=302)(scope, receive, send)
                return
        await self.app(scope, receive, send)
