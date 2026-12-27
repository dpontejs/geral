"""The Geral's former addresses: their pages lead to the same page at the current one.

What a browser keeps (the daily games' streaks, a career under way, the seat in a room) belongs to
the address. So a browser gets, instead of a redirect, a page that hands it over in the link's
fragment, which never reaches a server; `_mudanca.html.j2` takes it in at the current address,
only when it comes from a former one and never over what is already there.
"""

import json
from html import escape

from starlette.datastructures import URL, Headers
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from geral.web.metricas import ROBOS

# These answer where they are asked: pictures in sent e-mails, open matches, the runs, the probes.
FICAM = ("/static/", "/api/", "/i/", "/health", "/version.json")
PONTE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width"><title>A Geral mudou de endereço</title>
<noscript><meta http-equiv="refresh" content="0;url=%(html)s"></noscript>
<script>
let leva = "";
try {
  const tudo = { ...localStorage };
  const { hash } = location;
  if (Object.keys(tudo).length)
    leva = "#geral=" + encodeURIComponent(JSON.stringify({ tudo, hash }));
} catch { /* the storage is blocked: only the address changes */ }
location.replace(%(js)s + (leva || location.hash));
</script></head>
<body><p><a href="%(html)s">A Geral mudou de endereço. Continuar</a></p></body></html>
"""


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
                await self._levar(destino, Headers(scope=scope))(scope, receive, send)
                return
        await self.app(scope, receive, send)

    @staticmethod
    def _levar(destino: str, headers: Headers) -> RedirectResponse | HTMLResponse:
        quem = headers.get("user-agent", "")
        if "Mozilla" not in quem or ROBOS.search(quem):  # link previews want the page's own tags
            return RedirectResponse(destino, status_code=302)
        js = json.dumps(destino).replace("<", "\\u003c")
        return HTMLResponse(
            PONTE % {"html": escape(destino), "js": js},
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "strict-origin-when-cross-origin",  # tells where it comes from
            },
        )
