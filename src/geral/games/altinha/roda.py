"""The circle: whose ball it is, how it flies, the tap, the specials and the fall.

Pure functions that return a new `Roda`; the room holds the clock and the Random. The player's
screen measures the tap (`erro_ms`, negative when early) and `conferir_toque` says whether that
fits the hour it arrived. `JogadaInvalida` is a move out of turn (the room answers 409) and
`Implausivel` one that no honest screen sends (422). docs/features/altinha.md.
"""

from random import Random
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict

from geral.games.estilos import Estilo
from geral.games.setea0.modelos import JogadaInvalida

# Of the ball's margin: a perfect stays as hard to get as the margin shrinks.
PERFEITO, BOM = 0.13, 0.44
CEDO_DEMAIS_MS = 550  # earlier than this the screen ignores the tap
MIRA_MS = 1600  # to choose who gets the ball
QUEDA_MS = 3200  # the fall and its reason on screen
RESPOSTA_MS = 1500  # what the network may take after the margin
RELOGIO_MS = 50  # how far the screen's clock and ours may disagree
CARGA = 3
P_VENTO, VENTO = 0.5, 0.22
FINTA_REVELA = 0.5  # of the flight

type Nivel = Literal["facil", "normal", "dificil"]
type Qualidade = Literal["perfeito", "bom", "facil"]
type Dominio = Literal["simples", "peito", "efeito"]

RITMO: dict[Qualidade, float] = {"perfeito": 0.65, "bom": 1, "facil": 1.15}
PISO_MS = 320  # no ball flies shorter than this, whatever adds up
# What the ball does to the margin of who gets it: playing well is what knocks the others down.
APERTO: dict[Qualidade, float] = {"perfeito": 0.9, "bom": 1, "facil": 1.1}
# The margin shrinks a little at each touch and a lot around `aperta_em`: one may react to the
# green while it warms up, and has to go by the closing ring after that.
AOS_POUCOS, SUBITO = 0.99, 6
# The way he controls it, chosen in the tap itself: how much of the ball's margin it has and what
# it puts in the charge. The chest sends the ball one step better, the trick always a perfect one.
JANELA: dict[Dominio, float] = {"simples": 1, "peito": 0.7, "efeito": 0.45}
CARREGA: dict[Dominio, int] = {"simples": 1, "peito": 2, "efeito": 3}
CALOR_POR_RITMO, RITMO_MAX = 4, 6  # the pace on the board: 1, then one more each 4 touches
# Set by simulation, with the bot's ENGANO: tests/test_altinha_calibragem.py.
BOMBA, MANSO = 0.75, 1.5


class Regras(NamedTuple):
    voo_ms: int
    acelera_ms: int  # shorter by this at each touch
    minimo_ms: int
    folga_ms: int  # half the window at the start of the game
    folga_minima_ms: int  # and where it stops shrinking
    aperta_em: int  # the `Roda.calor` where it is halfway there
    vento_desde: int | None  # in `Roda.calor`


NIVEIS: dict[Nivel, Regras] = {
    "facil": Regras(1400, 18, 640, 300, 145, 19, None),
    "normal": Regras(1250, 26, 640, 260, 90, 17, 8),
    "dificil": Regras(1100, 40, 500, 235, 65, 19, 3),
}


class Implausivel(ValueError):
    """Something no honest screen sends: an impossible hour, or a pass out of the circle."""


class Bola(BaseModel):
    model_config = ConfigDict(frozen=True)

    numero: int
    de: int
    para: int
    duracao_ms: int
    folga_ms: int  # how far from the hour a tap still counts
    vento: Literal[-1, 0, 1]  # -1 arrives sooner, 1 later
    qualidade: Qualidade
    especial: Estilo | None = None
    falso: int | None = None  # the feint: where it seems to go until FINTA_REVELA
    mansa: bool = False  # slowed by the maestro it goes (or seems to go) to


class Jogador(BaseModel):
    model_config = ConfigDict(frozen=True)

    estilo: Estilo
    vidas: int
    carga: int = 0  # spent when the special takes effect, not when it is armed
    # The maestro's works on the next ball sent to him, the paredão's on the next one he plays and
    # the others' on his next pass.
    armado: bool = False


class Queda(BaseModel):
    """Why the ball fell, for the player to understand it."""

    model_config = ConfigDict(frozen=True)

    jogador: int
    de: int
    motivo: Literal["cedo", "tarde", "sem_toque"]
    dominio: Dominio  # the one he tried
    erro_ms: int | None
    folga_ms: int  # that control's
    qualidade: Qualidade
    especial: Estilo | None
    segurou: bool


class Roda(BaseModel):
    model_config = ConfigDict(frozen=True)

    nivel: Nivel
    jogadores: tuple[Jogador, ...]
    posse: int  # who passes next
    fase: Literal["voo", "passe", "queda", "fim"] = "passe"
    toques: int = 0  # since the last fall, for the board
    calor: int = 0  # the touches that make it hard: a fall only halves them
    qualidade: Qualidade = "facil"  # of the ball about to be passed
    bola: Bola | None = None
    queda: Queda | None = None


def vivos(roda: Roda) -> list[int]:
    return [i for i, j in enumerate(roda.jogadores) if j.vidas > 0]


def _mudar(roda: Roda, jogador: int, **mudou) -> tuple[Jogador, ...]:
    js = list(roda.jogadores)
    js[jogador] = js[jogador].model_copy(update=mudou)
    return tuple(js)


def comecar(estilos: list[Estilo], nivel: Nivel, rng: Random) -> Roda:
    if not 2 <= len(estilos) <= 8:
        raise ValueError("the circle has 2 to 8 players")
    vidas = 2 if len(estilos) >= 6 else 3
    jogadores = tuple(Jogador(estilo=e, vidas=vidas) for e in estilos)
    roda = Roda(nivel=nivel, jogadores=jogadores, posse=rng.randrange(len(estilos)))
    return passar(roda, None, rng)


def ritmo(calor: int) -> int:
    return min(RITMO_MAX, 1 + calor // CALOR_POR_RITMO)


def folga(nivel: Nivel, calor: int, qualidade: Qualidade) -> int:
    """Half the window of a ball, in ms."""
    r = NIVEIS[nivel]
    sobra = (r.folga_ms - r.folga_minima_ms) * AOS_POUCOS**calor
    sobra /= 1 + (calor / r.aperta_em) ** SUBITO
    return int((r.folga_minima_ms + sobra) * APERTO[qualidade] + 0.5)


def lancar(roda: Roda, para: int, rng: Random) -> Bola:
    """The ball `posse` sends to `para`."""
    de, regras = roda.posse, NIVEIS[roda.nivel]
    eu = roda.jogadores[de]
    especial = eu.estilo if eu.armado and eu.estilo not in ("maestro", "paredao") else None
    falso = None
    if especial == "driblador":
        # with only two in the circle, he pretends to keep it
        falso = rng.choice([j for j in vivos(roda) if j not in (de, para)] or [de])
    vento = 0
    if regras.vento_desde is not None and roda.calor >= regras.vento_desde:
        vento = rng.choice((-1, 1)) if rng.random() < P_VENTO else 0
    voo = max(regras.minimo_ms, regras.voo_ms - roda.calor * regras.acelera_ms)
    voo *= (1 + vento * VENTO) * RITMO[roda.qualidade]
    if especial == "matador":
        voo *= BOMBA
    # the flight follows the man on the screen, or its length would give the feint away
    visto = roda.jogadores[para if falso is None else falso]
    mansa = visto.armado and visto.estilo == "maestro"
    if mansa:
        voo *= MANSO
    return Bola(
        numero=roda.bola.numero + 1 if roda.bola else 1,
        de=de,
        para=para,
        duracao_ms=max(PISO_MS, round(voo)),
        folga_ms=folga(roda.nivel, roda.calor, roda.qualidade),
        vento=vento,
        qualidade=roda.qualidade,
        especial=especial,
        falso=falso,
        mansa=mansa,
    )


def passar(roda: Roda, para: int | None, rng: Random) -> Roda:
    """The ball in the air; None when he let the time to choose run out."""
    if roda.fase != "passe":
        raise JogadaInvalida("a bola não está no pé")
    outros = [j for j in vivos(roda) if j != roda.posse]
    if para is None:
        para = rng.choice(outros)
        roda = roda.model_copy(update={"qualidade": "facil"})
    elif para not in outros:
        raise Implausivel("esse destino não está na roda")
    bola = lancar(roda, para, rng)
    if bola.especial:
        roda = _gastar(roda, roda.posse)
    if bola.mansa and bola.falso is None:
        roda = _gastar(roda, para)
    return roda.model_copy(update={"fase": "voo", "bola": bola})


def _gastar(roda: Roda, jogador: int) -> Roda:
    """His special took effect."""
    jogadores = _mudar(roda, jogador, carga=0, armado=False)
    return roda.model_copy(update={"jogadores": jogadores})


def prazo_ms(roda: Roda) -> int:
    """After the launch, when a ball nobody answered for falls."""
    return roda.bola.duracao_ms + roda.bola.folga_ms + RESPOSTA_MS


def hora_plausivel(roda: Roda, erro_ms: int, chegada_ms: int) -> bool:
    """Whether a tap that far from the ball could reach us `chegada_ms` after the launch.

    The network only delays, so a tap never arrives before it was made.
    """
    toque_ms = roda.bola.duracao_ms + erro_ms
    if erro_ms < -CEDO_DEMAIS_MS:
        return False
    if roda.bola.falso is not None and toque_ms < roda.bola.duracao_ms * FINTA_REVELA:
        return False
    return toque_ms - RELOGIO_MS <= chegada_ms <= prazo_ms(roda)


def conferir_toque(roda: Roda, jogador: int, numero: int, erro_ms: int, chegada_ms: int) -> None:
    if roda.fase != "voo" or numero != roda.bola.numero:
        raise JogadaInvalida("essa bola já passou")
    if jogador != roda.bola.para:
        raise JogadaInvalida("a bola não é sua")
    if not hora_plausivel(roda, erro_ms, chegada_ms):
        raise Implausivel("a hora do toque não combina com a bola")


def limite(bola: Bola, dominio: Dominio) -> int:
    """How far from the hour that control still counts, in ms."""
    return int(bola.folga_ms * JANELA[dominio] + 0.5)


def _qualidade(parte: float, dominio: Dominio) -> Qualidade:
    """Of a tap `parte` (0-1) of its margin away from the hour."""
    if dominio == "efeito" or parte <= PERFEITO:
        return "perfeito"
    boa = parte <= BOM
    if dominio == "peito":
        return "perfeito" if boa else "bom"
    return "bom" if boa else "facil"


def tocar(roda: Roda, erro_ms: int | None, dominio: Dominio = "simples") -> Roda:
    """The tap of the ball's owner; None when he did not tap."""
    if roda.fase != "voo":
        raise JogadaInvalida("essa bola já passou")
    eu, margem = roda.bola.para, limite(roda.bola, dominio)
    if erro_ms is None or abs(erro_ms) > margem:
        return _cair(roda, erro_ms, dominio)
    if _protegido(roda, eu):  # it was for this ball, needed or not
        roda = _gastar(roda, eu)
    carga = min(CARGA, roda.jogadores[eu].carga + CARREGA[dominio])
    return roda.model_copy(
        update={
            "fase": "passe",
            "posse": eu,
            "toques": roda.toques + 1,
            "calor": roda.calor + 1,
            "qualidade": _qualidade(abs(erro_ms) / margem, dominio),
            "jogadores": _mudar(roda, eu, carga=carga),
        }
    )


def _protegido(roda: Roda, jogador: int) -> bool:
    j = roda.jogadores[jogador]
    return j.armado and j.estilo == "paredao"


def _cair(roda: Roda, erro_ms: int | None, dominio: Dominio) -> Roda:
    bola = roda.bola
    segurou = _protegido(roda, bola.para)
    queda = Queda(
        jogador=bola.para,
        de=bola.de,
        motivo="sem_toque" if erro_ms is None else "cedo" if erro_ms < 0 else "tarde",
        dominio=dominio,
        erro_ms=erro_ms,
        folga_ms=limite(bola, dominio),
        qualidade=bola.qualidade,
        especial=bola.especial,
        segurou=segurou,
    )
    if segurou:
        roda = _gastar(roda, bola.para)
    else:
        vidas = roda.jogadores[bola.para].vidas - 1
        roda = roda.model_copy(update={"jogadores": _mudar(roda, bola.para, vidas=vidas)})
    roda = roda.model_copy(update={"queda": queda, "posse": bola.para})
    return roda.model_copy(update={"fase": "queda" if len(vivos(roda)) > 1 else "fim"})


def retomar(roda: Roda, rng: Random) -> Roda:
    """After a fall: who dropped it starts again, or anyone when he is out, at half the pace."""
    if roda.fase != "queda":
        raise JogadaInvalida("a bola não caiu")
    na_roda = vivos(roda)
    posse = roda.posse if roda.posse in na_roda else rng.choice(na_roda)
    nova = roda.model_copy(
        update={
            "fase": "passe",
            "posse": posse,
            "toques": 0,
            "calor": roda.calor // 2,
            "qualidade": "bom",
            "queda": None,
        }
    )
    return passar(nova, rng.choice([j for j in na_roda if j != posse]), rng)


def usar(roda: Roda, jogador: int) -> Roda:
    """Arms his special, whoever has the ball, or takes it back while it has not taken effect."""
    eu = roda.jogadores[jogador]
    if roda.fase == "fim" or eu.vidas == 0:
        raise JogadaInvalida("agora não dá")
    if eu.carga < CARGA:
        raise JogadaInvalida("o especial não está pronto")
    return roda.model_copy(update={"jogadores": _mudar(roda, jogador, armado=not eu.armado)})


def foto(roda: Roda, jogador: int, decorrido_ms: float) -> Roda:
    """What `jogador` may see: no armed special of another, no feint before it turns.

    A full charge tells nothing: arming does not spend it.
    """
    vistos = tuple(
        j if i == jogador else j.model_copy(update={"armado": False})
        for i, j in enumerate(roda.jogadores)
    )
    roda = roda.model_copy(update={"jogadores": vistos})
    bola = roda.bola
    if roda.fase != "voo" or bola.falso is None or decorrido_ms >= bola.duracao_ms * FINTA_REVELA:
        return roda
    fingida = bola.model_copy(update={"para": bola.falso, "falso": None, "especial": None})
    roda = roda.model_copy(update={"bola": fingida})
    if jogador == bola.de:
        return roda
    # his charge back to zero would tell as much as the special
    return roda.model_copy(update={"jogadores": _mudar(roda, bola.de, carga=CARGA)})
