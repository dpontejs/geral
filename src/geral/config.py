from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-flash-latest"
    RESEND_API_KEY: str | None = None
    # Sender address; the display name is the team's newsletter ("Timbu News <news@...>").
    NEWSLETTER_FROM: str = "news@seudominio.com"
    NEWSLETTER_RECIPIENTS: str | list[str] = ["voce@email.com"]
    TIMEZONE: str = "America/Sao_Paulo"
    DRY_RUN: bool = True
    # Subscription page (slice 2); unused until SUBSCRIBERS_API_TOKEN is set.
    PUBLIC_URL: str = "http://localhost:8000"
    SUBSCRIBE_SECRET: str | None = None  # signs confirmation and unsubscribe links
    SUBSCRIBERS_API_TOKEN: str | None = None  # protects /api/subscribers (and enables it in run)
    SUBSCRIBERS_DB: str = "data/subscribers.db"
    # Central (docs/features/central.md): seconds between rebuilds in the web app (0: off) and
    # the snapshot file (default: central.json next to SUBSCRIBERS_DB).
    CENTRAL_REFRESH: int = 600
    CENTRAL_SNAPSHOT: str | None = None
    PRANCHETA_LACO: bool = True  # the Prancheta's rooms loop in the web app (off in the tests)
    MANO_LACO: bool = True  # the Mano a Mano's rooms loop in the web app (off in the tests)
    GARRINCHA: bool = True  # the Garrincha (docs/features/garrincha.md); False hides it
    GARRINCHA_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    FIGURINHA: bool = False  # the Figurinha (docs/features/figurinha.md), off until playable
    LEILAO: bool = False  # the Leilão (docs/features/leilao.md), off until playable
    LEILAO_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    LINHA: bool = False  # the Linha de Passe (docs/features/linha-de-passe.md), until playable
    LINHA_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    BOTAO: bool = False  # the Futebol de Botão (docs/features/futebol-de-botao.md), until playable
    BOTAO_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    FIGURINHA_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    MANO_TORNEIO: bool = False  # the Mano's tournament (docs/features/mano-torneio.md)
    MANO_TORNEIO_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    GARRINCHA_TORNEIO: bool = (
        False  # the Garrincha's tournament (the Mano's, docs/features/mano-torneio.md)
    )
    GARRINCHA_TORNEIO_LACO: bool = True  # its rooms loop in the web app (off in the tests)
    CONTAS: bool = False  # the games' accounts (docs/features/contas.md), off until approved
    # The Hachibu's workouts pay ingressos (docs/features/ingressos-hachibu.md): the secret both
    # share and its public address. Off without both.
    HACHIBU_SECRET: str | None = None
    HACHIBU_URL: str | None = None
    CORPO_NOVO: bool = False  # the 3D games' modelled body (corpo-novo.js), off until approved
    MANO_FALTAS: bool = (
        False  # the Mano a Mano's free-kick mode, off until refined (dev, 2026-11-25)
    )
    # Instagram (docs/features/instagram.md): publishes the posts the owner approved on /revisao.
    # The token of Meta's unified login (no expiry for a business portfolio app); checked daily.
    INSTAGRAM_PUBLICAR: bool = False
    INSTAGRAM_USER_ID: str | None = None
    INSTAGRAM_TOKEN: str | None = None
    NOTIFY_EMAIL: str | None = None  # gets an e-mail whenever someone confirms a subscription
    # A single-team app that moved in (docs/adr/0001): its sent e-mails keep working. Its tokens
    # (signed with its secret) act on LEGACY_TEAM; its old hosts send the home page to the Geral.
    LEGACY_TEAM: str | None = None
    LEGACY_SUBSCRIBE_SECRET: str | None = None
    LEGACY_HOSTS: str = ""  # comma-separated host names
    # Former addresses of the Geral itself (and www): their pages lead to the same page at
    # PUBLIC_URL (web/mudanca.py). Comma-separated host names;
    # the first is the one browsers used, asked once for what they kept there.
    MOVED_HOSTS: str = ""

    @field_validator("NEWSLETTER_RECIPIENTS")
    @classmethod
    def parse_recipients(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [email.strip() for email in v.split(",") if email.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
