"""The account pages: sign up, sign in, a forgotten password and the profile.

Everything on the site stays open to who has no account. The forms are plain `def` routes on
purpose: hashing a password takes a while, and the live rooms' loop must not wait for it.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from geral.games.salas import ErroSala
from geral.web.contas_store import SESSAO_VALE, Conta, ContaStore, ErroConta
from geral.web.mailer import Mailer, MailError, Motivo
from geral.web.store import normalize
from geral.web.team_requests import network

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

logger = logging.getLogger(__name__)

COOKIE = "geral_sessao"
CODIGOS_POR_DIA = 30  # global cap: the Resend quota is the newsletters' too
MUITAS = "Muitas tentativas. Espere um pouco e tente de novo."

Campo = Annotated[str, Form()]


class Contas:
    def __init__(
        self,
        store: ContaStore,
        mailer: Mailer,
        render: Callable[..., Response],
        now: Callable[[], datetime],
        email_valido: Callable[[str], bool],
        limite: "Callable[[int, timedelta], RateLimiter]",
        seguro: bool,
    ) -> None:
        self.store = store
        self._mailer = mailer
        self._render = render
        self._now = now
        self._email_valido = email_valido
        self._seguro = seguro  # https: the cookie never travels in the clear
        self._entradas = limite(10, timedelta(minutes=15))  # per network and e-mail
        self._entradas_rede = limite(60, timedelta(minutes=15))
        self._codigos_email = limite(3, timedelta(hours=1))
        self._codigos_rede = limite(5, timedelta(hours=1))
        self.router = APIRouter()
        self._rotas()

    # --- sessão ---

    def conta_da(self, request: Request) -> Conta | None:
        """Who is signed in, read once per request; a bad or expired cookie is just a visitor."""
        if not hasattr(request.state, "conta"):
            token = request.cookies.get(COOKIE)
            achada = self.store.sessao(token, self._now()) if token else None
            request.state.conta, request.state.renovou = achada or (None, False)
        return request.state.conta

    async def apelido_livre(self, request: Request) -> None:
        """A dependency of every room API: an account's nickname is only its owner's to use."""
        if request.method != "POST":
            return
        try:
            corpo = await request.json()
        except ValueError:
            return  # the route itself refuses it
        apelido = corpo.get("apelido") if isinstance(corpo, dict) else None
        dono = self.store.dono_do_apelido(apelido) if isinstance(apelido, str) else None
        if dono is None:
            return
        conta = self.conta_da(request)
        if conta is None or conta.id != dono:
            raise ErroSala(422, "nickname belongs to an account")

    def renovar(self, request: Request, response: Response) -> None:
        if getattr(request.state, "renovou", False):
            self._gravar(response, request.cookies[COOKIE])

    def _gravar(self, response: Response, token: str) -> None:
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(SESSAO_VALE.total_seconds()),
            httponly=True,
            samesite="lax",  # another site's form never arrives signed in
            secure=self._seguro,
        )

    def _entrou(self, conta: Conta) -> Response:
        resposta = _ir("/conta")
        self._gravar(resposta, self.store.abrir_sessao(conta.id, self._now()))
        return resposta

    # --- telas ---

    def _tela(self, request: Request, tela: str, status: int = 200, **contexto) -> Response:
        resposta = self._render(request, "conta.html.j2", status, tela=tela, **contexto)
        resposta.headers["Cache-Control"] = "no-store"
        return resposta

    def _pode_entrar(self, request: Request, email: str) -> bool:
        rede = _rede(request)
        return self._entradas_rede.allow(rede, self._now()) and self._entradas.allow(
            f"{rede}|{normalize(email)}", self._now()
        )

    def _sem_codigo(self, request: Request, email: str) -> str | None:
        """Why no code can be asked for now; the same with or without an account."""
        agora = self._now()
        if self.store.pedidos_desde(agora - timedelta(days=1)) >= CODIGOS_POR_DIA:
            logger.warning("Daily cap of %d account codes reached", CODIGOS_POR_DIA)
            return "Muitos pedidos hoje. Tente de novo amanhã."
        if self._codigos_rede.allow(_rede(request), agora) and self._codigos_email.allow(
            normalize(email), agora
        ):
            return None
        return MUITAS

    def _enviar(self, pedido: str, email: str, codigo: str | None, motivo: Motivo) -> bool:
        try:
            self._mailer.send_account(normalize(email), codigo, motivo)
        except MailError as erro:
            logger.error("Account e-mail failed: %s", erro)
            self.store.esquecer_pedido(pedido)
            return False
        return True

    def _rotas(self) -> None:
        router = self.router

        @router.get("/conta", response_class=HTMLResponse)
        def conta(request: Request):
            return self._tela(request, "perfil" if self.conta_da(request) else "entrar")

        @router.get("/conta/criar", response_class=HTMLResponse)
        def criar_tela(request: Request):
            return _ir("/conta") if self.conta_da(request) else self._tela(request, "criar")

        @router.get("/conta/esqueci", response_class=HTMLResponse)
        def esqueci_tela(request: Request):
            return self._tela(request, "esqueci")

        @router.post("/conta/criar", response_class=HTMLResponse)
        def criar(request: Request, email: Campo = "", senha: Campo = "", apelido: Campo = ""):
            def recusa(status: int, erro: str, campo: str = "") -> Response:
                return self._tela(
                    request, "criar", status, erro=erro, campo=campo, email=email, apelido=apelido
                )

            if not self._email_valido(normalize(email)):
                return recusa(400, "Digite um e-mail válido.", "email")
            try:
                self.store.validar(senha, apelido)
                if motivo := self._sem_codigo(request, email):
                    return recusa(429, motivo)
                pedido, codigo = self.store.pedir_conta(email, senha, apelido, self._now())
            except ErroConta as erro:
                return recusa(400, erro.texto, erro.campo)
            if not self._enviar(pedido, email, codigo, "criar" if codigo else "ja_tem"):
                return recusa(502, "Não conseguimos enviar o e-mail agora. Tente de novo.")
            return self._tela(request, "confirmar", pedido=pedido, email=normalize(email))

        @router.post("/conta/confirmar", response_class=HTMLResponse)
        def confirmar(request: Request, pedido: Campo = "", codigo: Campo = ""):
            try:
                return self._entrou(self.store.confirmar_conta(pedido, codigo, self._now()))
            except ErroConta as erro:
                tela = {"codigo": "confirmar", "apelido": "criar", "email": "entrar"}[erro.campo]
                return self._tela(
                    request, tela, 400, erro=erro.texto, campo=erro.campo, pedido=pedido
                )

        @router.post("/conta/entrar", response_class=HTMLResponse)
        def entrar(request: Request, email: Campo = "", senha: Campo = ""):
            if not self._pode_entrar(request, email):
                return self._tela(request, "entrar", 429, erro=MUITAS, email=email)
            conta = self.store.autenticar(email, senha)
            if conta is None:
                return self._tela(
                    request, "entrar", 400, erro="E-mail ou senha errados.", email=email
                )
            return self._entrou(conta)

        @router.post("/conta/sair")
        def sair(request: Request):
            if token := request.cookies.get(COOKIE):
                self.store.fechar_sessao(token)
            return _sair("/conta")

        @router.post("/conta/esqueci", response_class=HTMLResponse)
        def esqueci(request: Request, depois: BackgroundTasks, email: Campo = ""):
            if not self._email_valido(normalize(email)):
                return self._tela(
                    request,
                    "esqueci",
                    400,
                    erro="Digite um e-mail válido.",
                    campo="email",
                    email=email,
                )
            if motivo := self._sem_codigo(request, email):
                return self._tela(request, "esqueci", 429, erro=motivo, email=email)
            pedido, codigo = self.store.pedir_senha(email, self._now())
            if codigo:  # after the answer: waiting for it would tell there is an account
                depois.add_task(self._enviar, pedido, email, codigo, "senha")
            return self._tela(request, "nova-senha", pedido=pedido, email=normalize(email))

        @router.post("/conta/nova-senha", response_class=HTMLResponse)
        def nova_senha(request: Request, pedido: Campo = "", codigo: Campo = "", senha: Campo = ""):
            try:
                conta = self.store.trocar_com_codigo(pedido, codigo, senha, self._now())
            except ErroConta as erro:
                return self._tela(
                    request, "nova-senha", 400, erro=erro.texto, campo=erro.campo, pedido=pedido
                )
            return self._entrou(conta)

        # --- perfil ---

        @router.post("/conta/apelido", response_class=HTMLResponse)
        def trocar_apelido(request: Request, apelido: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return _ir("/conta")
            try:
                self.store.trocar_apelido(conta.id, apelido)
            except ErroConta as erro:
                return self._tela(
                    request, "perfil", 400, erro=erro.texto, secao="apelido", apelido=apelido
                )
            return _ir("/conta")

        @router.post("/conta/senha", response_class=HTMLResponse)
        def trocar_senha(request: Request, atual: Campo = "", nova: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return _ir("/conta")
            if not self._pode_entrar(request, conta.email):
                return self._tela(request, "perfil", 429, erro=MUITAS, secao="senha")
            try:
                trocou = self.store.trocar_senha(conta.id, atual, nova)
            except ErroConta as erro:
                return self._tela(request, "perfil", 400, erro=erro.texto, secao="senha")
            if not trocou:
                return self._tela(
                    request, "perfil", 400, erro="A senha atual está errada.", secao="senha"
                )
            return self._entrou(conta)  # every other device has to sign in again

        @router.post("/conta/apagar", response_class=HTMLResponse)
        def apagar(request: Request, senha: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return _ir("/conta")
            if not self._pode_entrar(request, conta.email):
                return self._tela(request, "perfil", 429, erro=MUITAS, secao="apagar")
            if not self.store.apagar(conta.id, senha):
                return self._tela(
                    request, "perfil", 400, erro="A senha está errada.", secao="apagar"
                )
            return _sair("/conta")


def _rede(request: Request) -> str:
    return network(request.client.host if request.client else "unknown")


def _ir(url: str) -> Response:
    return RedirectResponse(url, status_code=303)


def _sair(url: str) -> Response:
    resposta = _ir(url)
    resposta.delete_cookie(COOKIE)
    return resposta
