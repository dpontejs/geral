"""The Garrincha's pages: create a room, the live room and the súmula left at its link.

The API and the live events are `geral.web.garrincha`'s; these pages only ask it whether a room
is alive and for a finished match's súmula. Wired in the app only with the `GARRINCHA` flag.
"""

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from geral.games.mano.times import GRADE
from geral.web import codigo_sala

REGRAS = [
    "Atacante contra a defesa, uma posse de cada vez: crie a sala e mande o link para um amigo, "
    "ou jogue contra o bot.",
    "Quem ataca sai do meio-campo e encara dois zagueiros. Em cada duelo os dois escolhem às "
    "escondidas: o atacante leva a bola pela esquerda, pela direita ou tenta a finta (caneta, "
    "chapéu ou lambreta); o "
    "zagueiro dá o bote num lado ou fica de pé.",
    "Bote no lado do drible rouba a bola; no outro lado, o atacante passa limpo. De pé, o "
    "zagueiro aperta quem vai pro lado, mas rouba a finta. Contra qualquer bote, a finta passa.",
    "Passou pelos dois, é o chute: mire no gol e pare a barra na faixa acesa, enquanto quem "
    "defende escolhe o lado do goleiro. Chegou limpo nos dois duelos, a faixa fica maior.",
    "Na frente do gol fica um zagueiro: chute na direção dele é bloqueado, a não ser que passe "
    "por cima. Chegou apertado em algum duelo (zagueiro de pé contra o drible pro lado), são "
    "dois zagueiros.",
    "Cinco posses para cada um, alternando; empatou, alternadas até um marcar e o outro não. "
    "Cada partida tem a sua súmula, no seu link.",
]


class Salas(Protocol):
    def viva(self, sala_id: str) -> bool: ...
    def cheia(self, sala_id: str) -> bool: ...
    def publica(self, sala_id: str) -> bool: ...
    def sumula(self, id_: str) -> dict | None: ...


class Torneios(Salas, Protocol):
    def campeoes(self) -> dict[str, list[dict]]: ...


def resenha(sumula: dict) -> list[dict]:
    """Each player's possessions in numbers: shots reached, goals, dribbles, feints (`canetas`)."""
    linhas = [{"posses": 0, "chutes": 0, "gols": 0, "dribles": 0, "canetas": 0} for _ in range(2)]
    for posse in sumula.get("posses", []):
        linha = linhas[posse["atacante"]]
        linha["posses"] += 1
        passou = [d for d in posse["duelos"] if d["passagem"] != "rouba"]
        linha["dribles"] += len(passou)
        linha["canetas"] += sum(d["passagem"] == "estilo" for d in passou)
        linha["chutes"] += posse["resultado"] != "roubada"
        linha["gols"] += posse["resultado"] == "gol"
    return linhas


def paginas_garrincha(
    garrincha: Salas, render: Callable[..., Response], torneio: Torneios | None = None
) -> APIRouter:
    """`torneio`: the tournament's hub, only with `GARRINCHA_TORNEIO` (else /t/ is 404)."""
    router = APIRouter()

    def jogo(request: Request, sala_id: str = "", em: Salas | None = None) -> Response:
        em = em or garrincha
        return render(
            request,
            "garrincha.html.j2",
            sala_id=sala_id,
            cheia=bool(sala_id) and em.cheia(sala_id),
            publica=bool(sala_id) and em.publica(sala_id),
            api="/api/jogos/garrincha/torneios" if em is torneio else "/api/jogos/garrincha",
            pagina="t" if em is torneio else "s",
            torneio=torneio is not None,
            times=GRADE,  # the team selection's grid, with the real crests
            rules=REGRAS,
            campeoes=torneio.campeoes() if torneio and not sala_id else [],
        )

    def fechou(request: Request) -> Response:
        return render(
            request,
            "message.html.j2",
            404,
            title="Sala não encontrada",
            text="Essa sala já fechou. Crie outra e chame a turma de novo.",
            link_url="/jogos/garrincha",
            link_label="Nova sala",
        )

    @router.get("/jogos/garrincha", response_class=HTMLResponse)
    def criar(request: Request):
        return jogo(request)

    @router.get("/jogos/garrincha/entrar", response_class=HTMLResponse)
    def entrar(request: Request, codigo: str = ""):
        return codigo_sala.entrar(request, "garrincha", codigo, render)

    @router.get("/jogos/garrincha/s/{sala_id}", response_class=HTMLResponse)
    def sala(request: Request, sala_id: str):
        if (minusculas := codigo_sala.em_minusculas("garrincha", sala_id)) is not None:
            return minusculas
        # A live room (also at the end, waiting for the rematch) is the game; else the súmula.
        if garrincha.viva(sala_id):
            return jogo(request, sala_id)
        if torneio is not None and torneio.viva(sala_id):  # a tournament's code, typed
            return RedirectResponse(f"/jogos/garrincha/t/{sala_id}", status_code=303)
        sumula = garrincha.sumula(sala_id)
        if sumula is not None:
            return render(
                request,
                "garrincha_sumula.html.j2",
                sala_id=sala_id,
                sumula=sumula,
                resenha=resenha(sumula),
                rules=REGRAS,
            )
        return fechou(request)

    @router.get("/jogos/garrincha/t/{sala_id}", response_class=HTMLResponse)
    def torneio_(request: Request, sala_id: str):
        if torneio is None:
            return fechou(request)
        if torneio.viva(sala_id):
            return jogo(request, sala_id, torneio)
        # over: the tournament's súmula (the bracket, with a link to each match's), the Mano's page
        sumula = torneio.sumula(f"{sala_id}-t")
        if sumula is not None and sumula.get("tipo") == "torneio":
            return render(
                request,
                "mano_torneio_sumula.html.j2",
                sala_id=sala_id,
                sumula=sumula,
                times=GRADE,
                rules=REGRAS,
                jogo="garrincha",
                jogo_nome="Garrincha",
            )
        return fechou(request)

    return router
