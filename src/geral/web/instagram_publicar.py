"""Publishes the approved Instagram posts that are due (docs/features/instagram.md, PR 3).

A task of the web app (`INSTAGRAM_PUBLICAR`): every 5 minutes it renews the token when a week old
(it lasts 60 days and renews only while valid), tells the owner about posts stuck in `publicando`
and publishes what is due through the Instagram API with Instagram Login (no Facebook Page).
The token lives only on the server: seeded from the .env, renewed into the database.

A post goes `publicando` before anything is sent to Meta (one statement: two rounds never take the
same post). Meta's container id is kept as soon as it exists, so a retry looks at it first: already
PUBLISHED means it went out (the job died before saying so), FINISHED is published as is, EXPIRED or
ERROR makes a new one. A post left in `publicando` (a deploy mid-way) is never retried by itself:
the owner is told and checks the profile, rather than risk a double post.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

import httpx

from geral.web.instagram import InstagramStore, Post, hash_semente

logger = logging.getLogger(__name__)

GRAPH = "https://graph.instagram.com/v27.0"
RENOVAR = "https://graph.instagram.com/refresh_access_token"  # Meta documents it unversioned
INTERVALO = 300  # seconds between rounds
RENOVAR_A_CADA = timedelta(days=7)
AVISAR_TOKEN_A_CADA = timedelta(days=1)
TRAVADO_DEPOIS = timedelta(minutes=15)
TENTATIVAS, ESPERA = 5, 60  # Meta: check a container once a minute, for up to 5 minutes


class ErroMeta(RuntimeError):
    """Meta refused a call or the container did not get ready."""


def _erro(response: httpx.Response) -> ErroMeta:
    try:
        mensagem = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        mensagem = response.text[:200]
    return ErroMeta(f"Meta respondeu {response.status_code}: {mensagem}")


class Publicador:
    def __init__(
        self,
        posts: InstagramStore,
        *,
        user_id: str,
        token_semente: str,
        public_url: str,
        now: Callable[[], datetime],
        avisar: Callable[[str, str], None],
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.posts, self.user_id, self.semente = posts, user_id, token_semente
        self.public_url, self.now, self.avisar, self.sleep = public_url, now, avisar, sleep

    def token(self) -> str:
        """The renewed token, or the .env's when it is new (the owner pasted another one)."""
        guardado = self.posts.ler_token()
        if guardado is None or guardado[2] != hash_semente(self.semente):
            self.posts.salvar_token(self.semente, self.now(), self.semente)
            return self.semente
        return guardado[0]

    async def rodar(self) -> None:
        """The lifespan's task: one round every 5 minutes, until cancelled."""
        while True:
            try:
                await self.rodada()
            except Exception:  # one bad round must not stop the next ones
                logger.exception("Instagram: a publishing round failed")
            await self.sleep(INTERVALO)

    async def rodada(self) -> None:
        token = self.token()
        async with httpx.AsyncClient(timeout=60) as client:
            token = await self._renovar(client, token)
            self._avisar_travados()
            for post in self.posts.due(self.now()):
                await self._publicar(client, token, post)

    async def _renovar(self, client: httpx.AsyncClient, token: str) -> str:
        _, renovado_em, _, alerta = self.posts.ler_token()
        agora = self.now()
        if agora - renovado_em < RENOVAR_A_CADA:
            return token
        response = await client.get(
            RENOVAR,
            params={"grant_type": "ig_refresh_token", "access_token": token},
        )
        if response.is_success and response.json().get("access_token"):
            novo = response.json()["access_token"]
            self.posts.salvar_token(novo, agora, self.semente)
            logger.info("Instagram: token renewed")
            return novo
        logger.error("Instagram: token renewal failed: %s", _erro(response))
        if alerta is None or agora - alerta >= AVISAR_TOKEN_A_CADA:
            self.avisar(
                "Instagram: o token não renovou",
                f"{_erro(response)}\n\nO token dura 60 dias desde a última renovação"
                f" ({renovado_em:%d/%m}). Se vencer, gere outro no painel da Meta e troque o"
                " INSTAGRAM_TOKEN no .env da VPS.",
            )
            self.posts.marcar_alerta_token(agora)
        return token

    def _avisar_travados(self) -> None:
        for post in self.posts.travados(self.now() - TRAVADO_DEPOIS):
            self.avisar(
                f"Instagram: {post.title} parado em publicando",
                "O publicador parou no meio (um deploy, talvez). Confira o perfil: se o post saiu,"
                " marque 'Já publiquei à mão' na revisão; se não saiu, nada sai sozinho.",
            )
            self.posts.marcar_avisado(post.id)

    async def _publicar(self, client: httpx.AsyncClient, token: str, post: Post) -> None:
        if not self.posts.move(post.id, "publicando", self.now()):
            return  # another round took it
        auth = {"Authorization": f"Bearer {token}"}
        try:
            criado = post.creation_id
            if criado:
                estado = await self._estado(client, auth, criado)
                if estado == "PUBLISHED":
                    self.posts.move(post.id, "publicado", self.now())
                    return
                if estado in ("EXPIRED", "ERROR"):
                    criado = None
            if not criado:
                criado = await self._criar(client, auth, post)
                self.posts.set_creation_id(post.id, criado)
            estado = await self._esperar(client, auth, criado)
            if estado == "PUBLISHED":
                self.posts.move(post.id, "publicado", self.now())
                return
            if estado != "FINISHED":
                raise ErroMeta(
                    f"o contêiner da Meta ficou {estado} depois de {TENTATIVAS} consultas"
                )
            media = await self._post(
                client, auth, f"{GRAPH}/{self.user_id}/media_publish", {"creation_id": criado}
            )
            self.posts.move(post.id, "publicado", self.now(), media_id=media)
            logger.info("Instagram: %s published as %s", post.slug, media)
        except (ErroMeta, httpx.HTTPError) as e:
            self.posts.move(post.id, "falhou", self.now(), error=str(e)[:500])
            logger.error("Instagram: %s failed: %s", post.slug, e)
            self.avisar(
                f"Instagram: {post.title} não saiu",
                f"{e}\n\nAprove de novo na revisão para tentar outra vez.",
            )

    async def _post(self, client, auth, url: str, dados: dict[str, str]) -> str:
        response = await client.post(url, data=dados, headers=auth)
        if not response.is_success:
            raise _erro(response)
        return response.json()["id"]

    async def _criar(self, client, auth, post: Post) -> str:
        urls = [f"{self.public_url}/i/{post.slug}/{n}.jpg" for n in range(1, post.n_images + 1)]
        media = f"{GRAPH}/{self.user_id}/media"
        if len(urls) == 1:
            return await self._post(
                client, auth, media, {"image_url": urls[0], "caption": post.caption}
            )
        filhos = [
            await self._post(client, auth, media, {"image_url": u, "is_carousel_item": "true"})
            for u in urls
        ]
        return await self._post(
            client,
            auth,
            media,
            {"media_type": "CAROUSEL", "children": ",".join(filhos), "caption": post.caption},
        )

    async def _estado(self, client, auth, criado: str) -> str:
        response = await client.get(f"{GRAPH}/{criado}?fields=status_code", headers=auth)
        if not response.is_success:
            raise _erro(response)
        return response.json().get("status_code", "")

    async def _esperar(self, client, auth, criado: str) -> str:
        estado = ""
        for tentativa in range(TENTATIVAS):
            estado = await self._estado(client, auth, criado)
            if estado != "IN_PROGRESS":
                return estado
            if tentativa < TENTATIVAS - 1:
                await self.sleep(ESPERA)
        return estado
