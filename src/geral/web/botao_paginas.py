"""The Futebol de Botão's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.botao`'s; these pages only ask it whether a room is
alive and for a finished match's súmula. Wired in the app only with the `BOTAO` flag.
"""

from collections.abc import Callable

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from geral.games.botao import mesa
from geral.games.botao.sala import APRESENTACAO, TEMPO
from geral.games.estilos import POR_ID
from geral.games.mano.times import GRADE
from geral.web import codigo_sala
from geral.web.linha_paginas import IDOLOS, Salas

PAGINA = "botao"
REGRAS = [
    "Puxe um dos seus botões para trás, mire e solte: quanto mais longe puxar, mais forte o "
    "chute. É um toque por vez, e você tem 20 segundos.",
    "Quem fizer 3 gols primeiro vence, e quem sofre o gol recomeça. O goleiro é um "
    "botão como os outros: dá para chutar com ele, mas ele fica onde parar.",
    "Em 40 jogadas ninguém chegou a 3? Vence quem tem mais gols. Se estiver empatado, o próximo "
    "gol decide.",
    "Você joga com três ídolos, um de cada estilo, um zagueiro e um goleiro. Maestro: vê o caminho "
    "da bola. Cobrador: a bola faz curva para o gol. Matador: chuta mais forte e afasta o rival, "
    "mas erra um pouco a mira. Driblador: atravessa os botões do rival, menos o goleiro. Paredão: "
    "pesa duas vezes e meia um botão comum. Folclórico: se tocar na bola, tem 1 chance em 4 de "
    "jogar de novo.",
    "Mudou de ideia? Volte o dedo para cima do botão e solte: o chute não sai. Para jogar sem "
    "arrastar, abra “Mirar sem arrastar”, junto da mesa.",
]
# the table's own numbers, for the drawing and the maestro's aim: the page repeats none of them
MESA = {
    nome: getattr(mesa, nome)
    for nome in (
        *("LARGURA", "ALTURA", "BOCA", "RAIO_BOLA", "RAIO_BOTAO"),
        *("MASSA_BOLA", "MASSA_PAREDAO", "MASSA_GOLEIRO", "ATRITO_BOLA", "ATRITO_BOTAO", "PARADO"),
        *("PAREDE", "CHOQUE", "HZ", "QUADROS_POR_SEGUNDO", "FORCA", "META", "LIMITE"),
    )
} | {"TEMPO": TEMPO.total_seconds(), "APRESENTACAO": APRESENTACAO.total_seconds()}


def paginas_botao(botao: Salas, render: Callable[..., Response]) -> APIRouter:
    router = APIRouter(prefix=f"/jogos/{PAGINA}")

    def jogo(request: Request, sala_id: str = "") -> Response:
        return render(
            request,
            "botao.html.j2",
            sala_id=sala_id,
            cheia=bool(sala_id) and botao.cheia(sala_id),
            publica=bool(sala_id) and botao.publica(sala_id),
            idolos=IDOLOS,
            times=GRADE,
            mesa=MESA,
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
        if botao.viva(sala_id):  # alive (also at the end, waiting for the rematch): the game
            return jogo(request, sala_id)
        sumula = botao.sumula(sala_id)
        if sumula is not None:
            return render(
                request,
                "botao_sumula.html.j2",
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
