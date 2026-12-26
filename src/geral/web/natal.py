"""The Christmas special edition (`geral especial-natal`): an e-mail per club, from its newsletter,
with its idols in Santa hats and three of its historical kits.

Who follows two clubs gets both. Same rules as the other special edition (`especial.py`): who got
it is kept in announcements_sent, by club, and the unsubscribe link leaves every list. The
pictures come from scripts/fotos_natal.py."""

import tomllib
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from geral.config import Settings
from geral.games import idolos, uniformes
from geral.send.resend_sender import BATCH_SIZE, UNSUBSCRIBE_PLACEHOLDER, ResendSender
from geral.teams import get_team
from geral.web.announce import TEMPLATES, recipient
from geral.web.ingressos import BOAS_VINDAS
from geral.web.store import SubscriberStore

# the kits under each club's tree, in the picture's order
CAMISAS: dict[str, list[str]] = tomllib.loads(
    Path(__file__).with_suffix(".toml").read_text(encoding="utf-8")
)
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html.j2"]))


def idolos_do_clube(clube: str) -> list[dict]:
    """The club's idols from left to right in the picture, the legend in the middle."""
    lenda, *outros = [i for i in idolos.CATALOGO if i["clube"] == clube and not i.get("fora")]
    return [*outros[:2], lenda, *outros[2:]]


def name(clube: str) -> str:
    """Its key in announcements_sent."""
    return f"natal-2026-{clube}"


def subject(clube: str) -> str:
    return f"Feliz Natal, {get_team(clube).fans}!"


def render(settings: Settings, clube: str) -> tuple[str, str]:
    """HTML and text, with the unsubscribe placeholder the sender fills per person."""
    public_url = settings.PUBLIC_URL.rstrip("/")
    context = {
        "team": get_team(clube),
        "subject": subject(clube),
        "idolos": idolos_do_clube(clube),
        "camisas": [uniformes.PECAS[c] for c in CAMISAS[clube]],
        "boas_vindas": BOAS_VINDAS,
        "public_url": public_url,
        "static": f"{public_url}/static/geral",
        "unsubscribe_url": UNSUBSCRIBE_PLACEHOLDER,
    }
    return (
        _env.get_template("email/especial_natal.html.j2").render(context),
        _env.get_template("email/especial_natal.txt.j2").render(context),
    )


def pending(store: SubscriberStore, clube: str) -> list[str]:
    """The club's active followers who have not got its e-mail yet."""
    sent = store.announced(name(clube))
    return [e for e in store.active(clube) if e not in sent]


def send(
    settings: Settings,
    store: SubscriberStore,
    clube: str,
    emails: list[str],
    now: datetime,
    mark: bool = True,
) -> int:
    """Send in batches, marking each batch once Resend accepted it; returns how many went.

    A test (`mark=False`) marks nobody, so the real send still reaches that address."""
    html, text = render(settings, clube)
    mail = ResendSender.from_settings(settings, get_team(clube))
    mail.dry_run = False
    for start in range(0, len(emails), BATCH_SIZE):
        batch = emails[start : start + BATCH_SIZE]
        mail.send(subject(clube), html, text, [recipient(settings, e, now) for e in batch])
        if mark:
            store.mark_announced(name(clube), batch, now)
    return len(emails)
