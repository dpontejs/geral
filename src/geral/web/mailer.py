"""E-mails the page sends: confirmation (from the Geral) and welcome editions (from each team)."""

import logging
from email.utils import formataddr, parseaddr
from pathlib import Path
from typing import Literal, Protocol

import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape

from geral.config import Settings
from geral.send.recipients import Recipient
from geral.send.resend_sender import ResendSender, SendError, display_address
from geral.teams import Team

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"
SUBJECT = "Confirme sua inscrição na Geral"
HUB_NAME = "Geral"
HUB_MAILBOX = "geral"  # confirmations and notices: geral@<domain>, with the Geral's own avatar
TEMPLATES = Path(__file__).parent / "templates"
Motivo = Literal["criar", "senha", "ja_tem"]  # why an account e-mail goes out (contas.py)


class MailError(Exception):
    """Raised when an e-mail cannot be sent."""


class Mailer(Protocol):
    def send_confirmation(self, email: str, confirm_url: str, teams: list[Team]) -> None: ...

    def send_edition(
        self,
        email: str,
        team: Team,
        subject: str,
        html: str,
        text: str,
        unsubscribe_url: str,
        bet_token: str | None = None,
    ) -> None: ...

    def send_account(self, email: str, codigo: str | None, motivo: Motivo) -> None: ...

    def send_notification(self, to: str, subject: str, text: str) -> None: ...


_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html.j2"]))


class ResendConfirmationMailer:
    def __init__(
        self, api_key: str, sender: str, public_url: str, client: httpx.Client | None = None
    ) -> None:
        self.api_key = api_key
        self.address = parseaddr(sender)[1]
        self.hub_address = f"{HUB_MAILBOX}@{self.address.rpartition('@')[2]}"
        self.public_url = public_url.rstrip("/")
        self._client = client or httpx.Client(timeout=15.0)

    def _post(self, payload: dict) -> dict:
        try:
            response = self._client.post(
                RESEND_URL, json=payload, headers={"Authorization": f"Bearer {self.api_key}"}
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise MailError(f"Resend rejected the e-mail: {_message(e.response)}") from e
        except httpx.TransportError as e:
            raise MailError(f"Could not reach Resend: {e}") from e
        return response.json()

    def send_confirmation(self, email: str, confirm_url: str, teams: list[Team]) -> None:
        context = {"confirm_url": confirm_url, "public_url": self.public_url, "teams": teams}
        sent = self._post(
            {
                "from": formataddr((HUB_NAME, self.hub_address)),
                "to": [email],
                "subject": SUBJECT,
                "html": _env.get_template("email/confirm.html.j2").render(context),
                "text": _env.get_template("email/confirm.txt.j2").render(context),
            }
        )
        logger.info("Confirmation sent (id=%s)", sent.get("id"))

    def send_edition(
        self,
        email: str,
        team: Team,
        subject: str,
        html: str,
        text: str,
        unsubscribe_url: str,
        bet_token: str | None = None,
    ) -> None:
        """A team's latest edition to a new subscriber, same path as the newsletter run."""
        sender = ResendSender(
            self.api_key,
            display_address(team.newsletter, team.sender_address(self.address)),
            dry_run=False,
            client=self._client,
        )
        try:
            sender.send(subject, html, text, [Recipient(email, unsubscribe_url, bet_token)])
        except SendError as e:
            raise MailError(str(e)) from e

    def send_account(self, email: str, codigo: str | None, motivo: Motivo) -> None:
        """The games' account: the code to confirm it or to change the password, or, for a
        sign-up with an e-mail that has one, the notice to its owner."""
        assunto = {
            "criar": f"{codigo} é o seu código da Geral",
            "senha": f"{codigo} é o seu código para trocar a senha",
            "ja_tem": "Você já tem conta na Geral",
        }[motivo]
        context = {
            "codigo": codigo,
            "motivo": motivo,
            "assunto": assunto,
            "public_url": self.public_url,
        }
        sent = self._post(
            {
                "from": formataddr((HUB_NAME, self.hub_address)),
                "to": [email],
                "subject": assunto,
                "html": _env.get_template("email/conta.html.j2").render(context),
                "text": _env.get_template("email/conta.txt.j2").render(context),
            }
        )
        logger.info("Account e-mail sent (%s, id=%s)", motivo, sent.get("id"))

    def send_notification(self, to: str, subject: str, text: str) -> None:
        """Plain-text notice to the owner (new subscriber)."""
        self._post(
            {
                "from": formataddr((HUB_NAME, self.hub_address)),
                "to": [to],
                "subject": subject,
                "text": text,
            }
        )


class LogMailer:
    """Local development without RESEND_API_KEY: links and sends go to the log."""

    def send_confirmation(self, email: str, confirm_url: str, teams: list[Team]) -> None:
        names = ", ".join(t.newsletter for t in teams)
        logger.warning("RESEND_API_KEY not set; confirm %s (%s): %s", email, names, confirm_url)

    def send_edition(
        self,
        email: str,
        team: Team,
        subject: str,
        html: str,
        text: str,
        unsubscribe_url: str,
        bet_token: str | None = None,
    ) -> None:
        logger.warning("RESEND_API_KEY not set; would send %r to %s", subject, email)

    def send_account(self, email: str, codigo: str | None, motivo: Motivo) -> None:
        logger.warning(
            "RESEND_API_KEY not set; account code for %s (%s): %s", email, motivo, codigo
        )

    def send_notification(self, to: str, subject: str, text: str) -> None:
        logger.warning("RESEND_API_KEY not set; would notify %s: %s", to, subject)


def mailer_from_settings(settings: Settings) -> Mailer:
    if not settings.RESEND_API_KEY:
        return LogMailer()
    return ResendConfirmationMailer(
        settings.RESEND_API_KEY, settings.NEWSLETTER_FROM, settings.PUBLIC_URL
    )


def _message(response: httpx.Response) -> str:
    try:
        return response.json().get("message") or response.text
    except ValueError:
        return response.text
