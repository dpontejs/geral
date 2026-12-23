"""The account pages: sign up, sign in, a forgotten password and the profile.

Everything on the site stays open to who has no account. The forms are plain `def` routes on
purpose: hashing a password takes a while, and the live rooms' loop must not wait for it.
"""

import logging
import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Annotated
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from geral.games.mano.times import GRADE
from geral.games.salas import ErroSala
from geral.web.contas_store import SESSAO_VALE, Conta, ContaStore, ErroConta, TetoDoDia
from geral.web.ingressos import CAIXA, vale_do_jogo
from geral.web.loja import (
    CAIXAS,
    CATALOGO,
    CHANCES,
    GARANTIA,
    LINHAS,
    Fechada,
    LojaStore,
)
from geral.web.mailer import Mailer, MailError, Motivo
from geral.web.partidas import JOGOS, PartidaStore
from geral.web.store import normalize
from geral.web.team_requests import network

if TYPE_CHECKING:
    from geral.web.app import RateLimiter

logger = logging.getLogger(__name__)

COOKIE = "geral_sessao"
LIGAR = "geral_ligar"  # the Hachibu's signed link, while the person signs in (hachibu.py)
BOAS_VINDAS = "boas-vindas"  # the notice of the welcome gift
SEM_INTERROMPER = ("/", "/jogos", "/conta")  # where a notice may open over the page
BRASILIA = ZoneInfo("America/Sao_Paulo")
PECAS_MAX = 12  # a shelf's pieces; the rest is a number
MUITAS = "Muitas tentativas. Espere um pouco e tente de novo."
HOJE_NAO = "Muitos pedidos hoje. Tente de novo amanhã."

Campo = Annotated[str, Form()]


class Abertura(BaseModel):
    caixa: str = Field(max_length=40)
    pedido: str = Field(pattern=r"^[\w-]{8,64}$")  # the page's own id for this opening


class Contas:
    def __init__(
        self,
        store: ContaStore,
        partidas: PartidaStore,
        loja: LojaStore,
        mailer: Mailer,
        render: Callable[..., Response],
        now: Callable[[], datetime],
        email_valido: Callable[[str], bool],
        limite: "Callable[[int, timedelta], RateLimiter]",
        seguro: bool,
    ) -> None:
        self.store = store
        self.partidas = partidas
        self._loja = loja
        self._mailer = mailer
        self._render = render
        self._now = now
        self._email_valido = email_valido
        self.seguro = seguro  # https: the cookie never travels in the clear
        self._entradas = limite(10, timedelta(minutes=15))  # per network and e-mail
        self._entradas_rede = limite(60, timedelta(minutes=15))
        self._codigos_email = limite(3, timedelta(hours=1))
        self._codigos_rede = limite(15, timedelta(hours=1))
        # a group on one Wi-Fi signs up together; the last codes of the day
        # (contas_store.CODIGOS_POR_DIA) stay out of one network's reach
        self._codigos_rede_dia = limite(20, timedelta(days=1))
        store.limpar(now())
        self._boas_vindas()  # who had an account before the ingressos
        loja.devolver_fora(now())
        self.router = APIRouter(dependencies=[Depends(do_proprio_site)])
        self._rotas()

    # --- sessão ---

    def conta_da(self, request: Request) -> Conta | None:
        """Who is signed in, read once per request; a bad or expired cookie is just a visitor."""
        if not hasattr(request.state, "conta"):
            token = request.cookies.get(COOKIE)
            try:
                achada = self.store.sessao(token, self._now()) if token else None
            except sqlite3.OperationalError:
                logger.exception("contas: could not read a session")
                achada = None
            request.state.conta, request.state.renova = achada or (None, False)
        return request.state.conta

    def saldo(self, request: Request) -> int | None:
        """The ingressos of who is signed in, for the top of every page."""
        conta = self.conta_da(request)
        try:
            return self.partidas.saldo(conta.id) if conta else None
        except sqlite3.OperationalError:
            logger.exception("contas: could not read a balance")
            return None

    def retrato(self, request: Request) -> dict | None:
        """The portrait of who is signed in, for the top of every page."""
        conta = self.conta_da(request)
        try:
            return self._loja.retrato(conta.id) if conta else None
        except sqlite3.OperationalError:
            logger.exception("contas: could not read a portrait")
            return None

    def colecao(self, request: Request) -> set[str]:
        """The historical kits and the idols of who is signed in."""
        conta = self.conta_da(request)
        try:
            if conta is None:
                return set()
            return self._loja.colecao(conta.id) | self._loja.colecao(conta.id, "idolos")
        except sqlite3.OperationalError:
            logger.exception("contas: could not read a collection")
            return set()  # today's kits are everyone's: the match goes on

    def presente(self, request: Request) -> int | None:
        """The welcome gift still to be announced, on the pages where it interrupts nothing."""
        conta = self.conta_da(request) if request.url.path in SEM_INTERROMPER else None
        try:
            return self.partidas.presente(conta.id) if conta else None
        except sqlite3.OperationalError:
            return None

    async def apelido_livre(self, request: Request) -> None:
        """A dependency of every room API: an account's nickname is only its owner's to use.

        It leaves who is signed in on `request.state.conta`, for the room (`anotar_conta`)."""
        if request.method != "POST":
            return
        try:
            corpo = await request.json()
        except ValueError:
            return  # the route itself refuses it
        apelido = corpo.get("apelido") if isinstance(corpo, dict) else None
        if not isinstance(apelido, str):
            return
        # in a thread: a slow database must not stop the loop, and with it every live room
        if not await run_in_threadpool(self._pode, request, apelido):
            raise ErroSala(422, "nickname belongs to an account")

    def _pode(self, request: Request, apelido: str) -> bool:
        conta = self.conta_da(request)
        try:
            dono = self.store.dono_do_apelido(apelido)
        except sqlite3.OperationalError:
            logger.exception("contas: could not check a nickname")
            return True  # playing matters more than a namesake for a moment
        return dono is None or (conta is not None and conta.id == dono)

    def renovar(self, request: Request, response: Response) -> None:
        """The session in use, pushed forward together with its cookie (only a page can)."""
        if not getattr(request.state, "renova", False):
            return
        token = request.cookies[COOKIE]
        try:
            self.store.renovar_sessao(token, self._now())
        except sqlite3.OperationalError:
            return  # the next page tries again
        self._gravar(response, token)

    def _gravar(self, response: Response, token: str) -> None:
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(SESSAO_VALE.total_seconds()),
            httponly=True,
            samesite="lax",  # another site's form never arrives signed in
            secure=self.seguro,
        )

    def _boas_vindas(self) -> None:
        """The welcome gift of whoever is still without it, the new account included."""
        try:
            self.partidas.boas_vindas(self._now())
        except sqlite3.OperationalError:
            logger.exception("contas: the welcome gift waits for the next sign-in")

    def _entrou(self, request: Request, conta: Conta) -> Response:
        self._boas_vindas()
        resposta = ir("/conta/hachibu" if LIGAR in request.cookies else "/conta")
        self._gravar(resposta, self.store.abrir_sessao(conta.id, self._now()))
        return resposta

    # --- telas ---

    def tela(self, request: Request, tela: str, status: int = 200, **contexto) -> Response:
        minha_sala = tela in ("perfil", "ajustes")
        if minha_sala and (conta := self.conta_da(request)):
            jogos = self.partidas.numeros(conta.id)
            saldo = self.saldo(request)
            meus = self._loja.colecao(conta.id, "idolos")
            contexto |= {
                "idolos": [p for p in LINHAS["idolos"].pecas if p["id"] in meus],
                "idolos_total": len(LINHAS["idolos"].pecas),
                "prateleiras": self._prateleiras(conta),
                "numeros": [n for n in jogos if n["partidas"] or n["titulos"] or n["bots"]],
                "solos": self.partidas.solos(conta.id),
                "caixas": (saldo or 0) // CAIXA,
                "hoje": self.partidas.hoje(conta.id, self._now()),
                "extrato": [
                    {**e, "quando": e["quando"].astimezone(BRASILIA)}
                    for e in self.partidas.extrato(conta.id)
                ],
            }
        pagina = "minha_sala.html.j2" if minha_sala else "conta.html.j2"
        resposta = self._render(request, pagina, status, tela=tela, **contexto)
        resposta.headers["Cache-Control"] = "no-store"
        return resposta

    def _prateleiras(self, conta: Conta) -> list[dict]:
        """The trophy room's shelves: the latest titles of each game, and how many in all."""
        return [
            {
                "jogo": jogo,
                "nome": JOGOS[jogo],
                "total": len(ganhos),
                "pecas": [
                    {**t, "quando": t["quando"].astimezone(BRASILIA)} for t in ganhos[:PECAS_MAX]
                ],
            }
            for jogo, ganhos in self.partidas.titulos(conta.id).items()
        ]

    def _pode_entrar(self, request: Request, email: str) -> bool:
        rede = _rede(request)
        return self._entradas_rede.allow(rede, self._now()) and self._entradas.allow(
            f"{rede}|{normalize(email)}", self._now()
        )

    def _sem_codigo(self, request: Request, email: str, finalidade: Motivo) -> str | None:
        """Why no code can be asked for now; the same with or without an account."""
        agora = self._now()
        if not self.store.cabe(finalidade, agora):
            logger.warning("Daily cap of account codes reached (%s)", finalidade)
            return HOJE_NAO
        rede = _rede(request)
        if not self._codigos_rede.allow(rede, agora) or not self._codigos_email.allow(
            normalize(email), agora
        ):
            return MUITAS
        return None if self._codigos_rede_dia.allow(rede, agora) else HOJE_NAO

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
            return self.tela(request, "perfil" if self.conta_da(request) else "entrar")

        @router.post("/conta/boas-vindas", status_code=204)
        def boas_vindas_vistas(request: Request):
            """The welcome message was closed: once per account, on any device."""
            if conta := self.conta_da(request):
                self.partidas.avisar(conta.id, BOAS_VINDAS, self._now())
            return Response(status_code=204)

        @router.get("/conta/ajustes", response_class=HTMLResponse)
        def ajustes(request: Request):
            return self.tela(request, "ajustes") if self.conta_da(request) else ir("/conta")

        @router.get("/conta/criar", response_class=HTMLResponse)
        def criar_tela(request: Request):
            return ir("/conta") if self.conta_da(request) else self.tela(request, "criar")

        @router.get("/conta/esqueci", response_class=HTMLResponse)
        def esqueci_tela(request: Request):
            return self.tela(request, "esqueci")

        @router.post("/conta/criar", response_class=HTMLResponse)
        def criar(request: Request, email: Campo = "", senha: Campo = "", apelido: Campo = ""):
            def recusa(status: int, erro: str, campo: str = "") -> Response:
                return self.tela(
                    request, "criar", status, erro=erro, campo=campo, email=email, apelido=apelido
                )

            if not self._email_valido(normalize(email)):
                return recusa(400, "Digite um e-mail válido.", "email")
            try:
                self.store.validar(senha, apelido)
                if motivo := self._sem_codigo(request, email, "criar"):
                    return recusa(429, motivo)
                pedido, codigo = self.store.pedir_conta(email, senha, apelido, self._now())
            except ErroConta as erro:
                return recusa(400, erro.texto, erro.campo)
            except TetoDoDia:
                return recusa(429, HOJE_NAO)
            if not self._enviar(pedido, email, codigo, "criar" if codigo else "ja_tem"):
                return recusa(502, "Não conseguimos enviar o e-mail agora. Tente de novo.")
            # a page of its own: a phone that drops the tab reloads it without asking for another
            return ir(f"/conta/confirmar?pedido={pedido}")

        @router.get("/conta/confirmar", response_class=HTMLResponse)
        def confirmar_tela(request: Request, pedido: str = ""):
            if not pedido:
                return ir("/conta")
            email, _ = self.store.do_pedido(pedido)
            return self.tela(request, "confirmar", pedido=pedido, email=email)

        @router.post("/conta/confirmar", response_class=HTMLResponse)
        def confirmar(request: Request, pedido: Campo = "", codigo: Campo = ""):
            try:
                return self._entrou(
                    request, self.store.confirmar_conta(pedido, codigo, self._now())
                )
            except ErroConta as erro:
                tela = {"codigo": "confirmar", "apelido": "criar", "email": "entrar"}[erro.campo]
                email, apelido = self.store.do_pedido(pedido)
                return self.tela(
                    request,
                    tela,
                    400,
                    erro=erro.texto,
                    campo=erro.campo,
                    pedido=pedido,
                    email=email,
                    apelido=apelido,
                )

        @router.post("/conta/entrar", response_class=HTMLResponse)
        def entrar(request: Request, email: Campo = "", senha: Campo = ""):
            if not self._pode_entrar(request, email):
                return self.tela(request, "entrar", 429, erro=MUITAS, email=email)
            conta = self.store.autenticar(email, senha)
            if conta is None:
                return self.tela(
                    request, "entrar", 400, erro="E-mail ou senha errados.", email=email
                )
            return self._entrou(request, conta)

        @router.post("/conta/sair")
        def sair(request: Request):
            if token := request.cookies.get(COOKIE):
                self.store.fechar_sessao(token)
            return _sair("/conta")

        @router.post("/conta/esqueci", response_class=HTMLResponse)
        def esqueci(request: Request, depois: BackgroundTasks, email: Campo = ""):
            if not self._email_valido(normalize(email)):
                return self.tela(
                    request,
                    "esqueci",
                    400,
                    erro="Digite um e-mail válido.",
                    campo="email",
                    email=email,
                )
            if motivo := self._sem_codigo(request, email, "senha"):
                return self.tela(request, "esqueci", 429, erro=motivo, email=email)
            try:
                pedido, codigo = self.store.pedir_senha(email, self._now())
            except TetoDoDia:
                return self.tela(request, "esqueci", 429, erro=HOJE_NAO, email=email)
            if codigo:  # after the answer: waiting for it would tell there is an account
                depois.add_task(self._enviar, pedido, email, codigo, "senha")
            return ir(f"/conta/nova-senha?pedido={pedido}")

        @router.get("/conta/nova-senha", response_class=HTMLResponse)
        def nova_senha_tela(request: Request, pedido: str = ""):
            if not pedido:
                return ir("/conta")
            return self.tela(request, "nova-senha", pedido=pedido)

        @router.post("/conta/nova-senha", response_class=HTMLResponse)
        def nova_senha(request: Request, pedido: Campo = "", codigo: Campo = "", senha: Campo = ""):
            try:
                conta = self.store.trocar_com_codigo(pedido, codigo, senha, self._now())
            except ErroConta as erro:
                return self.tela(
                    request, "nova-senha", 400, erro=erro.texto, campo=erro.campo, pedido=pedido
                )
            return self._entrou(request, conta)

        for so_formulario in ("entrar", "sair", "apelido", "retrato", "senha", "apagar"):
            router.add_api_route(f"/conta/{so_formulario}", lambda: ir("/conta"), methods=["GET"])

        @router.get("/jogador/{apelido:path}", response_class=HTMLResponse)
        def jogador(request: Request, apelido: str):
            """The trophy room: public, with nothing of the account but the nickname."""
            conta = self.store.do_apelido(apelido)
            if conta is None:
                return self._render(
                    request,
                    "message.html.j2",
                    404,
                    title="Jogador não encontrado",
                    text="Ninguém com conta usa esse apelido agora. Pode ter mudado.",
                    link_url="/jogos",
                    link_label="Ver os joguinhos",
                )
            if conta.apelido != apelido:
                return ir(f"/jogador/{quote(conta.apelido, safe='')}")
            return self._render(
                request,
                "jogador.html.j2",
                apelido=conta.apelido,
                retrato_dele=self._loja.retrato(conta.id),
                prateleiras=self._prateleiras(conta),
                numeros=[n for n in self.partidas.numeros(conta.id) if n["partidas"]],
                solos=self.partidas.solos(conta.id),
            )

        # --- loja ---

        @router.get("/loja", response_class=HTMLResponse)
        def loja(request: Request):
            return vitrine(request, "camisas")

        @router.get("/loja/idolos", response_class=HTMLResponse)
        def loja_idolos(request: Request):
            return vitrine(request, "idolos")

        def vitrine(request: Request, nome: str) -> Response:
            """The shop; a visitor sees it locked, without the catalogue in the page."""
            conta = self.conta_da(request)
            linha = LINHAS[nome]
            clubes = {p["clube"] for p in linha.pecas}
            dados = conta and {
                "linha": nome,
                "pecas": linha.pecas,
                "minhas": sorted(self._loja.colecao(conta.id, nome)),
                "saldo": self.partidas.saldo(conta.id),
                "seca": self._loja.seca(conta.id, nome),
                "garantia": GARANTIA,
                "precos": linha.precos,
                "volta": linha.volta,
                "clubes": [t for t in GRADE if t["slug"] in clubes],
            }
            resposta = self._render(
                request,
                "loja.html.j2",
                dados=dados,
                idolos=nome == "idolos",
                chances=CHANCES,
                camisas=len(CATALOGO),
                craques=len(LINHAS["idolos"].pecas),
            )
            resposta.headers["Cache-Control"] = "no-store"
            return resposta

        @router.get("/api/conta/ganho")
        def ganho(request: Request, ref: str = Query(max_length=120)):
            """What a finished match paid (docs/features/ingressos.md): the end screen asks."""
            vale = vale_do_jogo(ref.partition("/")[0])
            if vale is None:
                return JSONResponse({"detail": "jogo desconhecido"}, status_code=404)
            conta = self.conta_da(request)
            if conta is None:
                return {"conta": False, "vale": vale}
            return self.partidas.ganho(conta.id, ref, self._now())

        @router.get("/api/colecao")
        def colecao(request: Request):
            """The games' choices: the historical kits and the idols of who is signed in."""
            minhas = self.colecao(request)
            corpo = {
                "conta": self.conta_da(request) is not None,
                "pecas": [p for p in CATALOGO if p["id"] in minhas],
                "idolos": [p for p in LINHAS["idolos"].pecas if p["id"] in minhas],
            }
            return JSONResponse(corpo, headers={"Cache-Control": "no-store"})

        @router.post("/loja/abrir")
        def abrir(request: Request, abertura: Abertura):
            conta = self.conta_da(request)
            if conta is None:
                raise HTTPException(401, "Entre na sua conta para abrir caixas.")
            if abertura.caixa not in CAIXAS:
                raise HTTPException(422, "unknown box")
            try:
                return self._loja.abrir(conta.id, abertura.caixa, abertura.pedido, self._now())
            except Fechada as motivo:
                saldo = self.partidas.saldo(conta.id)  # the page may be an old one
                return JSONResponse({"detail": str(motivo), "saldo": saldo}, 409)

        # --- perfil ---

        @router.post("/conta/apelido", response_class=HTMLResponse)
        def trocar_apelido(request: Request, apelido: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return ir("/conta")
            try:
                self.store.trocar_apelido(conta.id, apelido)
            except ErroConta as erro:
                return self.tela(
                    request,
                    "ajustes",
                    400,
                    erro=erro.texto,
                    campo="apelido",
                    secao="apelido",
                    apelido=apelido,
                )
            return ir("/conta")

        @router.post("/conta/retrato", response_class=HTMLResponse)
        def trocar_retrato(request: Request, idolo: Campo = ""):
            conta = self.conta_da(request)
            if conta is not None and not self._loja.escolher_retrato(conta.id, idolo):
                raise HTTPException(400, "not your idol")
            return ir("/conta")

        @router.post("/conta/senha", response_class=HTMLResponse)
        def trocar_senha(request: Request, atual: Campo = "", nova: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return ir("/conta")
            if not self._pode_entrar(request, conta.email):
                return self.tela(request, "ajustes", 429, erro=MUITAS, secao="senha")
            try:
                trocou = self.store.trocar_senha(conta.id, atual, nova)
            except ErroConta as erro:
                return self.tela(
                    request, "ajustes", 400, erro=erro.texto, campo="nova", secao="senha"
                )
            if not trocou:
                return self.tela(
                    request,
                    "ajustes",
                    400,
                    erro="A senha atual está errada.",
                    campo="atual",
                    secao="senha",
                )
            return self._entrou(request, conta)  # every other device has to sign in again

        @router.post("/conta/apagar", response_class=HTMLResponse)
        def apagar(request: Request, senha: Campo = ""):
            conta = self.conta_da(request)
            if conta is None:
                return ir("/conta")
            if not self._pode_entrar(request, conta.email):
                return self.tela(request, "ajustes", 429, erro=MUITAS, secao="apagar")
            if not self.store.apagar(conta.id, senha):
                return self.tela(
                    request,
                    "ajustes",
                    400,
                    erro="A senha está errada.",
                    campo="senha",
                    secao="apagar",
                )
            return _sair("/conta")


def do_proprio_site(request: Request) -> None:
    """Another site's form can neither sign a person out nor into someone else's account."""
    if request.method == "GET":
        return
    vem_de = request.headers.get("sec-fetch-site")
    origem = request.headers.get("origin")
    if vem_de is not None:
        proprio = vem_de in ("same-origin", "none")
    else:  # an old browser
        proprio = origem is None or urlsplit(origem).netloc == request.headers.get("host")
    if not proprio:
        raise HTTPException(403, "envie o formulário pela página da Geral")


def _rede(request: Request) -> str:
    return network(request.client.host if request.client else "unknown")


def ir(url: str) -> Response:
    return RedirectResponse(url, status_code=303)


def _sair(url: str) -> Response:
    resposta = ir(url)
    resposta.delete_cookie(COOKIE)
    return resposta
