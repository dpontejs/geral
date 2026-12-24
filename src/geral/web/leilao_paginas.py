"""The Leilão's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.leilao`'s; these pages only ask it whether a room
is alive and for a finished game's súmula. Wired in the app only with the `LEILAO` flag.
"""

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from geral.games.mano.times import GRADE, TIMES
from geral.web import codigo_sala

REGRAS = [
    "Aparece um jogador da Geral, lenda ou de agora: você vê o nome, o clube e a posição, mas "
    "não a força. Quem conhece futebol sabe até onde ir.",
    "Todos dão lances ao mesmo tempo. O relógio começa em 10 segundos, e cada lance devolve 6 e "
    "meio. Quem toca em Fora não volta naquela venda.",
    "Vendido! A força aparece. O jogador entra no lugar do seu mais fraco da posição, se melhorar "
    "o time. Em cada sala os jogadores estão em fase melhor ou pior: não adianta decorar.",
    "Você começa com 80 moedas e cinco reservas, e ganha 30 a cada rodada. O que sobra fica "
    "com você.",
    "Três do mesmo clube, ou três lendas, jogam entrosados: +4 para cada um.",
    "Depois das vendas, os times jogam sozinhos, e quem perde fica sem uma das 3 vidas. Com número "
    "ímpar, um folga.",
    "Ganha quem sobrar, ou quem tiver mais vida depois de 8 rodadas.",
]


class Salas(Protocol):
    def viva(self, sala_id: str) -> bool: ...
    def publica(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...
    def campeoes(self) -> dict[str, list[dict]]: ...


def paginas_leilao(leilao: Salas, render: Callable[..., Response]) -> APIRouter:
    router = APIRouter()

    def jogo(request: Request, sala_id: str = "") -> Response:
        return render(
            request,
            "leilao.html.j2",
            sala_id=sala_id,
            publica=bool(sala_id) and leilao.publica(sala_id),
            clubes=TIMES,
            times=GRADE,  # the team selection's grid (as in the Garrincha)
            rules=REGRAS,
            campeoes={} if sala_id else leilao.campeoes(),
            campeoes_titulo="Campeões do Leilão",
        )

    @router.get("/jogos/leilao", response_class=HTMLResponse)
    def criar(request: Request):
        return jogo(request)

    @router.get("/jogos/leilao/entrar", response_class=HTMLResponse)
    def entrar(request: Request, codigo: str = ""):
        return codigo_sala.entrar(request, "leilao", codigo, render)

    @router.get("/jogos/leilao/s/{sala_id}", response_class=HTMLResponse)
    def sala(request: Request, sala_id: str):
        if (minusculas := codigo_sala.em_minusculas("leilao", sala_id)) is not None:
            return minusculas
        if leilao.viva(sala_id):  # alive (also at the end, waiting for the rematch): the game
            return jogo(request, sala_id)
        sumula = leilao.sumula(sala_id)
        if sumula is not None:
            return render(
                request, "leilao_sumula.html.j2", sala_id=sala_id, sumula=sumula, rules=REGRAS
            )
        return render(
            request,
            "message.html.j2",
            404,
            title="Sala não encontrada",
            text="Essa sala já fechou. Crie outra e chame a turma de novo.",
            link_url="/jogos/leilao",
            link_label="Nova sala",
        )

    return router
