"""The generator's side of the site's API: the editions that went out, and posts into the queue."""

import json
from datetime import date

import httpx

from geral.config import Settings
from geral.instagram.pauta import Post, publish_at
from geral.send.recipients import _auth


class SemToken(RuntimeError):
    """SUBSCRIBERS_API_TOKEN is missing: nothing can be read from or put on the site."""


def exigir_token(settings: Settings) -> None:
    if not settings.SUBSCRIBERS_API_TOKEN:
        raise SemToken("SUBSCRIBERS_API_TOKEN não configurado: o gerador não fala com o site")


def _get(settings: Settings, client: httpx.Client, caminho: str, **params):
    response = client.get(
        f"{settings.PUBLIC_URL.rstrip('/')}{caminho}", params=params, headers=_auth(settings)
    )
    response.raise_for_status()
    return response.json()


def noticias(settings: Settings, client: httpx.Client) -> list[dict]:
    """The Central's ge news (title, summary, published_at...). Raises httpx.HTTPError."""
    return _get(settings, client, "/api/central/noticias")


def historias(settings: Settings, client: httpx.Client) -> dict[str, list[dict]]:
    """The accepted stories of each club with special sections."""
    return _get(settings, client, "/api/instagram/historias")


def usadas(settings: Settings, client: httpx.Client) -> set[str]:
    """What already went to the queue ("story:12"): never twice."""
    return set(_get(settings, client, "/api/instagram/refs"))


def fatos(
    settings: Settings, client: httpx.Client, times: list[str], dia: date
) -> dict[str, list[dict]]:
    """Each club's dated facts near `dia` (the same as the editions' Nesta semana)."""
    return {
        t: _get(settings, client, f"/api/teams/{t}/stories/on-this-day", day=dia.isoformat())
        for t in times
    }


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
    if post.ref:
        meta["ref"] = post.ref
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
