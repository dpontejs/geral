"""The generator's side of the site's API: the editions that went out, and posts into the queue."""

import json
from datetime import date, timedelta

import httpx

from geral.config import Settings
from geral.instagram.pauta import Enviada, Post, publish_at
from geral.send.recipients import DraftOut, _auth


class SemToken(RuntimeError):
    """SUBSCRIBERS_API_TOKEN is missing: nothing can be read from or put on the site."""


def exigir_token(settings: Settings) -> None:
    if not settings.SUBSCRIBERS_API_TOKEN:
        raise SemToken("SUBSCRIBERS_API_TOKEN não configurado: o gerador não fala com o site")


def edicoes_enviadas(
    settings: Settings, times: list[str], hoje: date, dias: int, client: httpx.Client
) -> list[Enviada]:
    """The news editions of `times` sent in the `dias` days up to `hoje` (drafts never sent, or
    never built, are left out). Raises httpx.HTTPError."""
    base = settings.PUBLIC_URL.rstrip("/")
    saida = []
    for team in times:
        for k in range(dias, -1, -1):
            dia = hoje - timedelta(days=k)
            url = f"{base}/api/teams/{team}/drafts/news/{dia.isoformat()}"
            response = client.get(url, headers=_auth(settings))
            if response.status_code == 404:
                continue
            response.raise_for_status()
            draft = DraftOut.model_validate(response.json())
            if draft.sent_at is not None:
                saida.append(Enviada(team, dia, draft.newsletter, list(draft.removed_topics)))
    return saida


def resumo(settings: Settings, client: httpx.Client) -> None:
    """Asks the site for the owner's e-mail with every draft waiting (none: no e-mail)."""
    url = f"{settings.PUBLIC_URL.rstrip('/')}/api/instagram/resumo"
    client.post(url, headers=_auth(settings)).raise_for_status()


def enviar(settings: Settings, post: Post, jpegs: list[bytes], client: httpx.Client) -> bool:
    """PUT the post as a draft; False when the queue already has it (409).

    Raises httpx.HTTPError."""
    meta = {
        "kind": post.kind,
        "title": post.titulo,
        "caption": post.legenda,
        "publish_at": publish_at(post.dia).isoformat(),
    }
    response = client.put(
        f"{settings.PUBLIC_URL.rstrip('/')}/api/instagram/posts/{post.slug}",
        data={"meta": json.dumps(meta, ensure_ascii=False)},
        files=[("imagens", (f"{n:02d}.jpg", j, "image/jpeg")) for n, j in enumerate(jpegs, 1)],
        headers=_auth(settings),
    )
    if response.status_code == 409:
        return False
    response.raise_for_status()
    return True
