"""The Figurinha's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.figurinha`'s; these pages only ask it whether a room
is alive and for a finished game's súmula. Wired in the app only with the `FIGURINHA` flag.
"""

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from geral.games.mano.times import GRADE, TIMES
from geral.web import codigo_sala

REGRAS = [
    "Monte um time de 5 com figurinhas de jogadores da Geral, lendas e de agora: crie a sala e "
    "mande o link para até 7 amigos, ou jogue sozinho contra 3 bots.",
    "A cada rodada chega um pacotinho com 5 figurinhas e moedas: 15 na primeira, 11 na segunda e "
    "uma a mais a cada rodada. O preço vai pela força: 2 "
    "(abaixo de 70), 3 (70 a 79), 4 (80 ou mais) e 5 a lenda; vender devolve a metade e trocar o "
    "pacotinho custa 1. Enquanto você não tem goleiro, o pacotinho sempre traz um.",
    "Arraste a figurinha para a vaga, ou toque nela e depois na vaga; a vaga da área é a do "
    "goleiro. O goleiro segura os chutes, o meio decide quem ataca e o ataque contra a defesa "
    "decide o gol: as barras ao lado do seu time mostram quanto vale cada setor.",
    "O pacotinho nunca traz uma figurinha que você já tem. Três do mesmo clube em campo, ou três "
    "lendas, jogam entrosadas e ganham força.",
    "Quando todos dão pronto (dá para cancelar enquanto a sala espera), ou o relógio acaba, os "
    "times se enfrentam sozinhos: quem perde perde uma vida. As lendas têm habilidades, como a "
    "falta do Zico.",
    "Começa com 3 vidas; ganha quem sobrar, ou quem tiver mais vida depois de 8 rodadas.",
]


class Salas(Protocol):
    def viva(self, sala_id: str) -> bool: ...
    def publica(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...
    def campeoes(self) -> dict[str, list[dict]]: ...


def paginas_figurinha(figurinha: Salas, render: Callable[..., Response]) -> APIRouter:
    router = APIRouter()

    def jogo(request: Request, sala_id: str = "") -> Response:
        return render(
            request,
            "figurinha.html.j2",
            sala_id=sala_id,
            publica=bool(sala_id) and figurinha.publica(sala_id),
            clubes=TIMES,
            times=GRADE,  # the team selection's grid (as in the Garrincha)
            rules=REGRAS,
            campeoes={} if sala_id else figurinha.campeoes(),
            campeoes_titulo="Campeões do Figurinha",
        )

    @router.get("/jogos/figurinha", response_class=HTMLResponse)
    def criar(request: Request):
        return jogo(request)

    @router.get("/jogos/figurinha/entrar", response_class=HTMLResponse)
    def entrar(request: Request, codigo: str = ""):
        return codigo_sala.entrar(request, "figurinha", codigo, render)

    @router.get("/jogos/figurinha/s/{sala_id}", response_class=HTMLResponse)
    def sala(request: Request, sala_id: str):
        if (minusculas := codigo_sala.em_minusculas("figurinha", sala_id)) is not None:
            return minusculas
        if figurinha.viva(sala_id):  # alive (also at the end, waiting for the rematch): the game
            return jogo(request, sala_id)
        sumula = figurinha.sumula(sala_id)
        if sumula is not None:
            return render(
                request, "figurinha_sumula.html.j2", sala_id=sala_id, sumula=sumula, rules=REGRAS
            )
        return render(
            request,
            "message.html.j2",
            404,
            title="Sala não encontrada",
            text="Essa sala já fechou. Crie outra e chame a turma de novo.",
            link_url="/jogos/figurinha",
            link_label="Nova sala",
        )

    return router
