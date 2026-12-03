"""The Mano a Mano's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.mano`'s; these pages only ask it whether a room is
alive and for a finished match's súmula. `render` is the app's template helper.
"""

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from geral.games.mano.times import GRADE
from geral.web import codigo_sala

REGRAS = [
    "Batedor contra goleiro, um de cada vez: crie a sala, escolha pênaltis ou faltas e mande o "
    "link para um amigo, ou jogue contra o bot.",
    "Quem bate mira num ponto do gol e para a barra na faixa acesa. Perto da trave e do "
    "travessão a faixa estreita, e quanto mais alta a mira, mais rápida a barra. Passou da "
    "faixa, a bola sobe (travessão ou pra fora); ficou abaixo, o chute sai fraco e o goleiro "
    "alcança mais longe.",
    "No pênalti dá para bater de cavadinha: a bola vai no meio, com uma faixa mais estreita. "
    "Contra goleiro que pula é gol; contra quem fica, defesa.",
    "Quem defende escolhe às escondidas: pular para um lado ou ficar.",
    "Na falta, o goleiro arma a barreira antes; o batedor escolhe rasteira, por cima ou pelo "
    "lado, e a curva.",
    "Cinco cobranças para cada um, alternando; empatou, alternadas até alguém errar. Cada "
    "partida tem a sua súmula, no seu link.",
]


# Without the free-kick mode (MANO_FALTAS off): the same rules, minus what only free kicks have.
REGRAS_SEM_FALTAS = [
    "Batedor contra goleiro, um de cada vez: crie a sala e mande o link para um amigo, ou jogue "
    "contra o bot.",
    *(r for r in REGRAS[1:] if "barreira" not in r),
]


class Salas(Protocol):
    faltas: bool

    def viva(self, sala_id: str) -> bool: ...
    def cheia(self, sala_id: str) -> bool: ...
    def publica(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...


class Torneios(Protocol):
    def cheia(self, sala_id: str) -> bool: ...  # begun, or 16 in
    def publica(self, sala_id: str) -> bool: ...
    def viva(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...
    def campeoes(self) -> dict[str, list[dict]]: ...


def paginas_mano(
    mano: Salas, render: Callable[..., Response], torneio: Torneios | None = None
) -> APIRouter:
    """`torneio`: the tournament's hub, only with `MANO_TORNEIO` (else /jogos/mano/t/ is 404)."""
    router = APIRouter()

    def jogo(request: Request, sala_id: str = "", em: Salas | Torneios | None = None) -> Response:
        em = em or mano
        return render(
            request,
            "mano.html.j2",
            sala_id=sala_id,
            cheia=bool(sala_id) and em.cheia(sala_id),
            publica=bool(sala_id) and em.publica(sala_id),
            api="/api/jogos/mano/torneios" if em is torneio else "/api/jogos/mano",
            pagina="t" if em is torneio else "s",
            torneio=torneio is not None,
            times=GRADE,  # the team selection's grid, with the real crests
            faltas=mano.faltas,
            rules=regras(),
            campeoes=torneio.campeoes() if torneio and not sala_id else [],
        )

    def fechou(request: Request) -> Response:
        return render(
            request,
            "message.html.j2",
            404,
            title="Sala não encontrada",
            text="Essa sala já fechou. Crie outra e chame a turma de novo.",
            link_url="/jogos/mano",
            link_label="Nova sala",
        )

    def regras() -> list[str]:
        return REGRAS if mano.faltas else REGRAS_SEM_FALTAS

    @router.get("/jogos/mano", response_class=HTMLResponse)
    def criar(request: Request):
        return jogo(request)

    @router.get("/jogos/mano/entrar", response_class=HTMLResponse)
    def entrar(request: Request, codigo: str = ""):
        return codigo_sala.entrar(request, "mano", codigo, render)

    @router.get("/jogos/mano/s/{sala_id}", response_class=HTMLResponse)
    def sala(request: Request, sala_id: str):
        if (minusculas := codigo_sala.em_minusculas("mano", sala_id)) is not None:
            return minusculas
        # A live room (also at the end of a match, waiting for the rematch) is the game; else
        # the súmula of that match (`{sala}-{n}`), or the room's last one.
        if mano.viva(sala_id):
            return jogo(request, sala_id)
        if torneio is not None and torneio.viva(sala_id):  # a tournament's code, typed
            return RedirectResponse(f"/jogos/mano/t/{sala_id}", status_code=303)
        sumula = mano.sumula(sala_id)
        if sumula is not None:
            return render(
                request, "mano_sumula.html.j2", sala_id=sala_id, sumula=sumula, rules=regras()
            )
        return fechou(request)

    @router.get("/jogos/mano/t/{sala_id}", response_class=HTMLResponse)
    def torneio_(request: Request, sala_id: str):
        if torneio is None:
            return fechou(request)
        if torneio.viva(sala_id):
            return jogo(request, sala_id, torneio)
        # over: the tournament's súmula (the bracket, with a link to each match's)
        sumula = torneio.sumula(f"{sala_id}-t")
        if sumula is not None and sumula.get("tipo") == "torneio":
            return render(
                request,
                "mano_torneio_sumula.html.j2",
                sala_id=sala_id,
                sumula=sumula,
                times=GRADE,
                rules=regras(),
            )
        return fechou(request)

    return router
