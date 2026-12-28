"""The table: physics, what each style does and the match's score. Pure; the rng comes from outside.

Side 0 defends x=0 and attacks x=LARGURA. The server runs this and the screen only shows the
frames (authoritative server), so the numbers may change without touching the page.
"""

import math
from random import Random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from geral.games.estilos import Estilo

LARGURA, ALTURA = 900, 560
MEIO = ALTURA / 2
BOCA = 118  # half the goal's mouth
RAIO_BOLA, RAIO_BOTAO, RAIO_GOLEIRO = 13, 34, 31
MASSA_BOLA = 0.35
ATRITO_BOLA, ATRITO_BOTAO = 1.05, 1.8
PARADO = 7  # below this speed a piece stops
PAREDE, CHOQUE = 0.75, 1.85  # bounce on the edge; 1 + restitution between pieces
HZ, QUADROS_POR_SEGUNDO = 120, 30
DURACAO_MAXIMA = 9  # seconds of a play

FORCA = 1120  # speed of a full kick
FORCA_MATADOR = 1800
EMPURRAO = 1.6  # the matador's kick throws a rival's button this many times faster
ERRO_MATADOR = 0.06  # radians to each side: 3.4 degrees
MASSA_PAREDAO = 3
CURVA_TEMPO, CURVA_GIRO, CURVA_CANTO = 0.28, 1.1, 52  # seconds, radians/s, off the goal's centre
CHANCE_FOLCLORICO = 1 / 4
FURA_ATE = 60  # below this speed the driblador is solid again

META, LIMITE = 3, 40  # goals to win; plays, then the leader wins or the next goal decides


class TrioInvalido(ValueError):
    """A trio with a style twice (the room answers 422)."""


type Papel = Estilo | Literal["zagueiro"]
type Trio = tuple[Papel, Papel, Papel]
type Quadro = tuple[tuple[float, float], ...]

# order of the pieces in a Quadro: the ball, side 0's four buttons and keeper, then side 1's
BOLA, GOLEIROS = 0, (5, 10)
# the keeper stands so near the line that no ball rests behind him out of the buttons' reach
FORMACAO = ((330, MEIO), (250, 125), (250, ALTURA - 125), (140, MEIO), (28, MEIO))


def indice(lado: int, botao: int) -> int:
    return 1 + 5 * lado + botao


class Chute(BaseModel):
    model_config = ConfigDict(frozen=True)

    botao: int = Field(ge=0, le=3)  # the three idols, then the plain defender
    angulo: float = Field(ge=-math.pi, le=math.pi)
    forca: float = Field(gt=0, le=1)


class Mesa(BaseModel):
    model_config = ConfigDict(frozen=True)

    estilos: tuple[Trio, Trio]
    posicoes: Quadro


class Lance(BaseModel):
    model_config = ConfigDict(frozen=True)

    quadros: list[Quadro]
    mesa: Mesa  # ready for the next play: keepers settled, or the kick-off after a goal
    gol: int | None  # the side that scored, own goals included
    de_novo: bool  # the folclórico earned another play


class Partida(BaseModel):
    model_config = ConfigDict(frozen=True)

    mesa: Mesa
    vez: int
    gols: tuple[int, int] = (0, 0)
    jogadas: int = 0


class Corpo:
    """A piece while it moves; plain and mutable because a play takes a thousand steps."""

    __slots__ = (
        "x", "y", "vx", "vy", "raio", "inv", "atrito", "lado", "estilo",
        "ativo", "chutou", "fura", "tocou", "curva", "alvo",
    )  # fmt: skip

    def __init__(self, x: float, y: float, raio: int, massa: float, atrito: float) -> None:
        self.x, self.y, self.vx, self.vy = x, y, 0.0, 0.0
        self.raio, self.inv, self.atrito = raio, 1 / massa, atrito
        self.lado, self.estilo = -1, ""
        self.ativo = True  # moving, or pushed in this step: only these look for collisions
        self.chutou = self.fura = self.tocou = False
        self.curva, self.alvo = 0.0, (0.0, 0.0)


def formar(estilos: tuple[Trio, Trio]) -> Mesa:
    for trio in estilos:
        idolos = [e for e in trio if e != "zagueiro"]  # the plain one stands in for no style
        if len(set(idolos)) < len(idolos):
            raise TrioInvalido(f"one of each style: {trio}")
    casa = tuple((float(x), float(y)) for x, y in FORMACAO)
    fora = tuple((LARGURA - x, y) for x, y in casa)
    return Mesa(estilos=estilos, posicoes=((LARGURA / 2, MEIO), *casa, *fora))


def corpos(mesa: Mesa) -> list[Corpo]:
    todos = [Corpo(*mesa.posicoes[BOLA], RAIO_BOLA, MASSA_BOLA, ATRITO_BOLA)]
    for lado in (0, 1):
        for b, estilo in enumerate((*mesa.estilos[lado], "zagueiro", "goleiro")):
            raio, massa = RAIO_BOTAO, 1.0
            if estilo == "paredao":
                massa = MASSA_PAREDAO
            elif estilo == "goleiro":
                raio, massa = RAIO_GOLEIRO, math.inf
            c = Corpo(*mesa.posicoes[indice(lado, b)], raio, massa, ATRITO_BOTAO)
            c.lado, c.estilo = lado, estilo
            todos.append(c)
    return todos


def impulsionar(c: Corpo, angulo: float, forca: float) -> None:
    v = forca * (FORCA_MATADOR if c.estilo == "matador" else FORCA)
    c.vx, c.vy = v * math.cos(angulo), v * math.sin(angulo)
    c.chutou, c.fura = True, c.estilo == "driblador"


def _curvar(bola: Corpo, dt: float) -> None:
    bola.curva -= dt
    a = math.atan2(bola.vy, bola.vx)
    falta = math.remainder(
        math.atan2(bola.alvo[1] - bola.y, bola.alvo[0] - bola.x) - a, 2 * math.pi
    )
    if abs(falta) < 1.3:  # a ball going away from the goal does not turn back
        a += max(-CURVA_GIRO * dt, min(CURVA_GIRO * dt, falta))
        v = math.hypot(bola.vx, bola.vy)
        bola.vx, bola.vy = v * math.cos(a), v * math.sin(a)


def _empurrao(quem: Corpo, em: Corpo) -> float:
    matador = quem.chutou and quem.estilo == "matador" and em.lado == 1 - quem.lado
    return EMPURRAO if matador else 1


def _colidir(a: Corpo, b: Corpo) -> None:
    dx, dy = b.x - a.x, b.y - a.y
    soma = a.raio + b.raio
    d = math.hypot(dx, dy)
    if d >= soma:
        return
    if (a.fura or b.fura) and a.lado + b.lado == 1 and a.inv and b.inv:
        return  # the driblador through a rival's button; the ball's side is -1, a keeper's inv 0
    if d:
        dx, dy = dx / d, dy / d
    else:
        dx, dy = 1.0, 0.0
    inv = a.inv + b.inv
    k = (soma - d) / inv
    a.x -= dx * k * a.inv
    a.y -= dy * k * a.inv
    b.x += dx * k * b.inv
    b.y += dy * k * b.inv
    v = (b.vx - a.vx) * dx + (b.vy - a.vy) * dy
    if v < 0:
        q = -CHOQUE * v / inv
        qa, qb = q * a.inv * _empurrao(b, a), q * b.inv * _empurrao(a, b)
        a.vx -= qa * dx
        a.vy -= qa * dy
        b.vx += qb * dx
        b.vy += qb * dy
    a.ativo = b.ativo = True
    bola, outro = (a, b) if a.lado < 0 else (b, a)
    if bola.lado < 0 and outro.chutou:
        bola.tocou = True
        if outro.estilo == "cobrador" and bola.curva <= 0:
            canto = CURVA_CANTO if bola.y < MEIO else -CURVA_CANTO
            bola.curva, bola.alvo = CURVA_TEMPO, (0 if outro.lado else LARGURA, MEIO + canto)


def _borda(c: Corpo) -> None:
    r = c.raio
    if c.x < r:
        c.x, c.vx = r, abs(c.vx) * PAREDE
    elif c.x > LARGURA - r:
        c.x, c.vx = LARGURA - r, -abs(c.vx) * PAREDE
    if c.y < r:
        c.y, c.vy = r, abs(c.vy) * PAREDE
    elif c.y > ALTURA - r:
        c.y, c.vy = ALTURA - r, -abs(c.vy) * PAREDE


def passo(todos: list[Corpo], dt: float) -> int | None:
    """One step for every piece; the side that scored in it, if any."""
    bola = todos[BOLA]
    if bola.curva > 0:
        _curvar(bola, dt)
    ativos, quietos = [], []
    for c in todos:
        if not c.ativo:
            quietos.append(c)
            continue
        ativos.append(c)
        c.x += c.vx * dt
        c.y += c.vy * dt
        f = 1 - c.atrito * dt
        c.vx *= f
        c.vy *= f
        v = c.vx * c.vx + c.vy * c.vy
        if v < PARADO * PARADO:
            c.vx = c.vy = 0.0
            c.ativo = False
        if c.fura and v < FURA_ATE * FURA_ATE:
            c.fura = False
    for n, a in enumerate(ativos, 1):
        for outros in (quietos, ativos[n:]):
            for b in outros:
                soma = a.raio + b.raio
                if -soma < b.x - a.x < soma and -soma < b.y - a.y < soma:
                    _colidir(a, b)
    for c in todos:
        if c is bola and abs(c.y - MEIO) < BOCA - 4:
            if c.x < 0:
                return 1
            if c.x > LARGURA:
                return 0
            if not RAIO_BOLA <= c.x <= LARGURA - RAIO_BOLA:  # between the posts
                trave = BOCA - RAIO_BOLA
                if abs(c.y - MEIO) > trave:
                    c.y, c.vy = MEIO + math.copysign(trave, c.y - MEIO), -0.6 * c.vy
        elif c.inv:
            _borda(c)
    return None


def parado(todos: list[Corpo]) -> bool:
    return not any(c.vx or c.vy for c in todos)


def _quadro(todos: list[Corpo]) -> Quadro:
    return tuple((round(c.x, 1), round(c.y, 1)) for c in todos)


def _ajeitar_goleiros(quadro: Quadro) -> Quadro:
    """The keepers follow the ball; one whose new place is taken stays, or he would push it in."""
    y = MEIO + max(-55, min(55, (quadro[BOLA][1] - MEIO) * 0.35))
    novo = list(quadro)
    for g in GOLEIROS:
        lugar = (quadro[g][0], y)
        if all(
            math.dist(lugar, p) >= RAIO_GOLEIRO + (RAIO_BOTAO if i else RAIO_BOLA)
            for i, p in enumerate(quadro)
            if i not in GOLEIROS
        ):
            novo[g] = lugar
    return tuple(novo)


def chutar(mesa: Mesa, lado: int, chute: Chute, rng: Random) -> Lance:
    todos = corpos(mesa)
    c = todos[indice(lado, chute.botao)]
    erro = rng.uniform(-ERRO_MATADOR, ERRO_MATADOR) if c.estilo == "matador" else 0
    impulsionar(c, chute.angulo + erro, chute.forca)
    quadros, gol = [mesa.posicoes], None
    for n in range(1, DURACAO_MAXIMA * HZ + 1):
        gol = passo(todos, 1 / HZ)
        fim = gol is not None or parado(todos)
        if fim or n % (HZ // QUADROS_POR_SEGUNDO) == 0:
            quadros.append(_quadro(todos))
        if fim:
            break
    if gol is None:
        nova = mesa.model_copy(update={"posicoes": _ajeitar_goleiros(quadros[-1])})
    else:
        nova = formar(mesa.estilos)
    de_novo = (
        gol is None
        and c.estilo == "folclorico"
        and todos[BOLA].tocou
        and rng.random() < CHANCE_FOLCLORICO
    )
    return Lance(quadros=quadros, mesa=nova, gol=gol, de_novo=de_novo)


def vencedor(gols: tuple[int, int], jogadas: int) -> int | None:
    """Three goals, or the lead once the limit is over: tied there, the next goal decides."""
    if gols[0] != gols[1] and (max(gols) >= META or jogadas >= LIMITE):
        return int(gols[1] > gols[0])
    return None


def nova_partida(estilos: tuple[Trio, Trio], vez: int) -> Partida:
    return Partida(mesa=formar(estilos), vez=vez)


def _aberta(p: Partida) -> None:
    if vencedor(p.gols, p.jogadas) is not None:
        raise ValueError("the match is over")


def passar_a_vez(p: Partida) -> Partida:
    """The clock ran out: it counts as a play, or two idle players would never finish."""
    _aberta(p)
    return p.model_copy(update={"vez": 1 - p.vez, "jogadas": p.jogadas + 1})


def jogar(p: Partida, chute: Chute, rng: Random) -> tuple[Partida, Lance]:
    _aberta(p)
    lance = chutar(p.mesa, p.vez, chute, rng)
    gols, vez = p.gols, p.vez if lance.de_novo else 1 - p.vez
    if lance.gol is not None:
        gols = (gols[0] + (lance.gol == 0), gols[1] + (lance.gol == 1))
        vez = 1 - lance.gol  # who conceded restarts
    return Partida(mesa=lance.mesa, vez=vez, gols=gols, jogadas=p.jogadas + 1), lance
