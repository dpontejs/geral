"""The Geral's own special editions (`geral especial-jogos`, `geral especial-endereco`): one e-mail
per active person, whatever teams they follow, from the Geral, never twice.

Same rules as the announcement (`announce.py`): who got it is kept in announcements_sent under
the edition's name, and the unsubscribe link leaves every list."""

from dataclasses import dataclass
from datetime import datetime
from email.utils import formataddr, parseaddr

from jinja2 import Environment, FileSystemLoader, select_autoescape

from geral.config import Settings
from geral.send.resend_sender import BATCH_SIZE, UNSUBSCRIBE_PLACEHOLDER, ResendSender
from geral.web.announce import TEMPLATES, recipient
from geral.web.store import SubscriberStore


@dataclass(frozen=True)
class Edicao:
    name: str  # its key in announcements_sent
    subject: str
    template: str


JOGOS = Edicao("jogos-2026-11", "Os joguinhos da Geral", "especial_jogos")
ENDERECO = Edicao("endereco-2026-12", "A Geral agora é jogageral.com.br", "especial_endereco")
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html.j2"]))


def render(settings: Settings, edicao: Edicao) -> tuple[str, str]:
    """HTML and text, with the unsubscribe placeholder the sender fills per person."""
    public_url = settings.PUBLIC_URL.rstrip("/")
    context = {
        "subject": edicao.subject,
        "public_url": public_url,
        "static": f"{public_url}/static/geral",
        "unsubscribe_url": UNSUBSCRIBE_PLACEHOLDER,
    }
    return (
        _env.get_template(f"email/{edicao.template}.html.j2").render(context),
        _env.get_template(f"email/{edicao.template}.txt.j2").render(context),
    )


def pending(store: SubscriberStore, edicao: Edicao) -> list[str]:
    """Active people who have not got it yet."""
    sent = store.announced(edicao.name)
    return [e for e in store.everyone_active() if e not in sent]


def send(
    settings: Settings,
    store: SubscriberStore,
    edicao: Edicao,
    emails: list[str],
    now: datetime,
    mark: bool = True,
) -> int:
    """Send in batches, marking each batch once Resend accepted it; returns how many went.

    A test (`mark=False`) marks nobody, so the real send still reaches that address."""
    html, text = render(settings, edicao)
    sender = formataddr(("Geral", parseaddr(settings.NEWSLETTER_FROM)[1]))
    mail = ResendSender(settings.RESEND_API_KEY, sender, dry_run=False)
    for start in range(0, len(emails), BATCH_SIZE):
        batch = emails[start : start + BATCH_SIZE]
        mail.send(edicao.subject, html, text, [recipient(settings, e, now) for e in batch])
        if mark:
            store.mark_announced(edicao.name, batch, now)
    return len(emails)
