"""The Linha de Passe's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.linha`'s; these pages only ask it whether a room is
alive and for a finished match's súmula. Wired in the app only with the `LINHA` flag.
"""

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from geral.games.estilos import POR_ID
from geral.games.idolos import CATALOGO
from geral.web import codigo_sala
from geral.web.linha import PAGINA

REGRAS = [
    "Sai um jogador, e você responde com outro que esteve no mesmo clube no mesmo ano. O rival "
    "responde ao seu, e a linha segue.",
    "São 25 segundos por resposta. Deixou o tempo acabar, perdeu uma das 3 vidas. Ganha quem "
    "sobrar.",
    "Nome errado custa até 5 segundos. Quem já saiu na linha não vale de novo, e cada clube só "
    "vale 3 vezes.",
    "Tem certeza e o nome foi recusado? Diga o clube e chame o VAR: o relógio para, e o rival "
    "confirma ou não. Contra o bot não há VAR: avise com um toque, e a gente confere os dados.",
    "Você leva três ídolos, um de cada estilo, e cada um ajuda uma vez por partida. Maestro: pula "
    "a vez. Cobrador: mais 15 segundos. Matador: rival com 8 segundos nas duas próximas vezes. "
    "Driblador: troca o jogador da vez. Paredão: segura uma queda, só na vez em que é usado. "
    "Folclórico: sopra três nomes, e um serve.",
]
IDOLOS = [  # what the choice of the trio shows
    {k: p[k] for k in ("id", "nome", "clube", "cor", "estilos")}
    for p in CATALOGO
    if not p.get("fora")
]


class Salas(Protocol):
    def viva(self, sala_id: str) -> bool: ...
    def cheia(self, sala_id: str) -> bool: ...
    def publica(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...


def paginas_linha(linha: Salas, render: Callable[..., Response]) -> APIRouter:
    router = APIRouter(prefix=f"/jogos/{PAGINA}")

    def jogo(request: Request, sala_id: str = "") -> Response:
        return render(
            request,
            "linha.html.j2",
            sala_id=sala_id,
            cheia=bool(sala_id) and linha.cheia(sala_id),
            publica=bool(sala_id) and linha.publica(sala_id),
            idolos=IDOLOS,
            rules=REGRAS,
        )

    @router.get("", response_class=HTMLResponse)
    def criar(request: Request):
        return jogo(request)

    @router.get("/entrar", response_class=HTMLResponse)
    def entrar(request: Request, codigo: str = ""):
        return codigo_sala.entrar(request, PAGINA, codigo, render)

    @router.get("/s/{sala_id}", response_class=HTMLResponse)
    def sala(request: Request, sala_id: str):
        if (minusculas := codigo_sala.em_minusculas(PAGINA, sala_id)) is not None:
            return minusculas
        if linha.viva(sala_id):  # alive (also at the end, waiting for the rematch): the game
            return jogo(request, sala_id)
        sumula = linha.sumula(sala_id)
        if sumula is not None:
            return render(
                request,
                "linha_sumula.html.j2",
                sala_id=sala_id,
                sumula=sumula,
                idolos=POR_ID,
                rules=REGRAS,
            )
        return render(
            request,
            "message.html.j2",
            404,
            title="Sala não encontrada",
            text="Essa sala já fechou. Crie outra e chame alguém de novo.",
            link_url=f"/jogos/{PAGINA}",
            link_label="Nova sala",
        )

    return router
