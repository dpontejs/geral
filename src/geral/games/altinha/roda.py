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

PERFEITO_MS, BOM_MS = 60, 135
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

RITMO: dict[Qualidade, float] = {"perfeito": 0.8, "bom": 1, "facil": 1.15}
# Set by simulation, with the bot's ENGANO: tests/test_altinha_calibragem.py.
BOMBA, MANSO = 0.82, 1.3


class Regras(NamedTuple):
    voo_ms: int
    acelera_ms: int  # shorter by this at each tap
    minimo_ms: int
    folga_ms: int
    vento_desde: int | None  # taps


NIVEIS: dict[Nivel, Regras] = {
    "facil": Regras(1400, 14, 640, 300, None),
    "normal": Regras(1250, 22, 640, 280, 8),
    "dificil": Regras(1100, 28, 500, 200, 3),
}


class Implausivel(ValueError):
    """Something no honest screen sends: an impossible hour, or a pass out of the circle."""


class Bola(BaseModel):
    model_config = ConfigDict(frozen=True)

    numero: int
    de: int
    para: int
    duracao_ms: int
    vento: Literal[-1, 0, 1]  # -1 arrives sooner, 1 later
    qualidade: Qualidade
    especial: Estilo | None = None
    falso: int | None = None  # the feint: where it seems to go until FINTA_REVELA


class Jogador(BaseModel):
    model_config = ConfigDict(frozen=True)

    estilo: Estilo
    vidas: int
    carga: int = 0
    manso: bool = False  # the maestro's next ball comes slowly
    escudo: bool = False  # on his next ball, a mistake costs the paredão nothing


class Queda(BaseModel):
    """Why the ball fell, for the player to understand it."""

    model_config = ConfigDict(frozen=True)

    jogador: int
    de: int
    motivo: Literal["cedo", "tarde", "sem_toque"]
    erro_ms: int | None
    qualidade: Qualidade
    especial: Estilo | None
    segurou: bool


class Roda(BaseModel):
    model_config = ConfigDict(frozen=True)

    nivel: Nivel
    jogadores: tuple[Jogador, ...]
    posse: int  # who passes next
    fase: Literal["voo", "passe", "queda", "fim"] = "passe"
    toques: int = 0
    qualidade: Qualidade = "facil"  # of the ball about to be passed
    armado: bool = False  # and whether it carries his special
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


def lancar(roda: Roda, para: int, rng: Random) -> Bola:
    """The ball `posse` sends to `para`."""
    de, regras = roda.posse, NIVEIS[roda.nivel]
    especial = roda.jogadores[de].estilo if roda.armado else None
    falso = None
    if especial == "driblador":
        # with only two in the circle, he pretends to keep it
        falso = rng.choice([j for j in vivos(roda) if j not in (de, para)] or [de])
    vento = 0
    if regras.vento_desde is not None and roda.toques >= regras.vento_desde:
        vento = rng.choice((-1, 1)) if rng.random() < P_VENTO else 0
    voo = max(regras.minimo_ms, regras.voo_ms - roda.toques * regras.acelera_ms)
    voo *= (1 + vento * VENTO) * RITMO[roda.qualidade]
    if especial == "matador":
        voo *= BOMBA
    # the flight follows the man on the screen, or its length would give the feint away
    if roda.jogadores[para if falso is None else falso].manso:
        voo *= MANSO
    return Bola(
        numero=roda.bola.numero + 1 if roda.bola else 1,
        de=de,
        para=para,
        duracao_ms=round(voo),
        vento=vento,
        qualidade=roda.qualidade,
        especial=especial,
        falso=falso,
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
    jogadores = roda.jogadores
    if roda.armado:
        jogadores = _mudar(roda, roda.posse, carga=0)
    if jogadores[para].manso and bola.falso is None:
        jogadores = _mudar(roda.model_copy(update={"jogadores": jogadores}), para, manso=False)
    return roda.model_copy(
        update={"fase": "voo", "bola": bola, "jogadores": jogadores, "armado": False}
    )


def prazo_ms(roda: Roda) -> int:
    """After the launch, when a ball nobody answered for falls."""
    return roda.bola.duracao_ms + NIVEIS[roda.nivel].folga_ms + RESPOSTA_MS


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


def tocar(roda: Roda, erro_ms: int | None) -> Roda:
    """The tap of the ball's owner; None when he did not tap."""
    if roda.fase != "voo":
        raise JogadaInvalida("essa bola já passou")
    if erro_ms is None or abs(erro_ms) > NIVEIS[roda.nivel].folga_ms:
        return _cair(roda, erro_ms)
    eu, erro = roda.bola.para, abs(erro_ms)
    carga = min(CARGA, roda.jogadores[eu].carga + 1)
    return roda.model_copy(
        update={
            "fase": "passe",
            "posse": eu,
            "toques": roda.toques + 1,
            "qualidade": "perfeito"
            if erro <= PERFEITO_MS
            else "bom"
            if erro <= BOM_MS
            else "facil",
            "jogadores": _mudar(roda, eu, carga=carga, escudo=False),
        }
    )


def _cair(roda: Roda, erro_ms: int | None) -> Roda:
    bola = roda.bola
    eu = roda.jogadores[bola.para]
    queda = Queda(
        jogador=bola.para,
        de=bola.de,
        motivo="sem_toque" if erro_ms is None else "cedo" if erro_ms < 0 else "tarde",
        erro_ms=erro_ms,
        qualidade=bola.qualidade,
        especial=bola.especial,
        segurou=eu.escudo,
    )
    perdeu = {"escudo": False} if eu.escudo else {"vidas": eu.vidas - 1}
    roda = roda.model_copy(
        update={"queda": queda, "posse": bola.para, "jogadores": _mudar(roda, bola.para, **perdeu)}
    )
    return roda.model_copy(update={"fase": "queda" if len(vivos(roda)) > 1 else "fim"})


def retomar(roda: Roda, rng: Random) -> Roda:
    """After a fall: who dropped it starts again, or anyone when he is out."""
    if roda.fase != "queda":
        raise JogadaInvalida("a bola não caiu")
    na_roda = vivos(roda)
    posse = roda.posse if roda.posse in na_roda else rng.choice(na_roda)
    nova = roda.model_copy(
        update={"fase": "passe", "posse": posse, "toques": 0, "qualidade": "bom", "queda": None}
    )
    return passar(nova, rng.choice([j for j in na_roda if j != posse]), rng)


def usar(roda: Roda, jogador: int) -> Roda:
    """The special: the maestro's and the paredão's stay with him, the others go in the ball."""
    eu = roda.jogadores[jogador]
    if roda.fase not in ("voo", "passe") or eu.vidas == 0:
        raise JogadaInvalida("agora não dá")
    if eu.carga < CARGA or eu.manso or eu.escudo:
        raise JogadaInvalida("o especial não está pronto")
    if eu.estilo == "maestro":
        return roda.model_copy(update={"jogadores": _mudar(roda, jogador, carga=0, manso=True)})
    if eu.estilo == "paredao":
        return roda.model_copy(update={"jogadores": _mudar(roda, jogador, carga=0, escudo=True)})
    if roda.fase != "passe" or jogador != roda.posse or roda.armado:
        raise JogadaInvalida("esse especial vai no passe")
    # the charge is spent at the launch, see `foto`
    return roda.model_copy(update={"armado": True})


def foto(roda: Roda, jogador: int, decorrido_ms: float) -> Roda:
    """What `jogador` may see: no armed special of another, no feint before it turns."""
    if roda.armado and jogador != roda.posse:
        roda = roda.model_copy(update={"armado": False})
    bola = roda.bola
    if roda.fase != "voo" or bola.falso is None or decorrido_ms >= bola.duracao_ms * FINTA_REVELA:
        return roda
    fingida = bola.model_copy(update={"para": bola.falso, "falso": None, "especial": None})
    # his charge back to zero would tell as much as the special
    return roda.model_copy(
        update={"bola": fingida, "jogadores": _mudar(roda, bola.de, carga=CARGA)}
    )
