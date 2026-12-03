"""The Garrincha's rules: two dribble duels, then the Mano a Mano's penalty as the finish.

Both choose in secret. A tackle on the dribble's side wins the ball; on the other side the
attacker goes through clean; a defender on his feet squeezes a dribble to a side but wins the
nutmeg, and any tackle against the nutmeg is beaten in style. Arriving clean (no squeeze) widens
the finish's good band by FAIXA_LIMPO everywhere (dev, 2026-12-02: it must be felt).
At the finish defenders stand between the ball and the goal, at random: one after a clean run,
two after a squeezed one, nearer the line or the ball and by the posts too, never one inside the
other; a ball in the stretch one hides hits him unless it goes over him (dev, 2026-12-03).
"""

from collections.abc import Sequence
from random import Random
from typing import Literal

from geral.games.garrincha.tipos import Bote, Drible, Duelo, Passagem, Zagueiro
from geral.games.mano.regras import resolver
from geral.games.mano.tipos import Chute, Defesa, Lado, Lance

DUELOS = 2
FAIXA_LIMPO = 60
# Metres off the line -> (half the stretch of x, height) of the goal a man hides, seen from the
# ball 16 m out (garrincha-cena.js, measured on bola-3d.js's curve): nearer the ball, more.
COBERTURA = {3: (55, 810), 4: (60, 830), 5: (66, 850), 6: (72, 890), 7: (80, 940), 8: (90, 1000)}
X_ZAGUEIRO = (60, 940)


def duelar(drible: Drible, bote: Bote) -> Passagem:
    if drible == "caneta":
        return "rouba" if bote == "de_pe" else "estilo"
    if bote == "de_pe":
        return "apertado"
    return "rouba" if bote == drible else "limpo"


def fase_da_posse(duelos: list[Duelo]) -> Literal["duelo", "chute", "fim"]:
    """What comes next in a possession: another duel, the finish, or its end (ball lost)."""
    if len(duelos) > DUELOS:
        raise ValueError(f"a posse has at most {DUELOS} duels")
    if any(d.passagem == "rouba" for d in duelos):
        return "fim"
    return "duelo" if len(duelos) < DUELOS else "chute"


def chegou_limpo(duelos: list[Duelo]) -> bool:
    return all(d.passagem in ("limpo", "estilo") for d in duelos)


def _sortear_zagueiro(rng: Random) -> Zagueiro:
    return Zagueiro(x=rng.randint(*X_ZAGUEIRO), d=rng.choice(list(COBERTURA)))


def _separados(a: Zagueiro, b: Zagueiro) -> bool:
    return abs(a.x - b.x) > COBERTURA[a.d][0] + COBERTURA[b.d][0]


def zagueiros_no_chute(duelos: list[Duelo], rng: Random) -> list[Zagueiro]:
    """The defenders standing in front of the finish."""
    zagueiros = [_sortear_zagueiro(rng)]
    if not chegou_limpo(duelos):
        outro = _sortear_zagueiro(rng)
        while not _separados(zagueiros[0], outro):
            outro = _sortear_zagueiro(rng)
        zagueiros.append(outro)
    return zagueiros


def _no_zagueiro(onde: tuple[int, int], zagueiro: Zagueiro) -> bool:
    meia, altura = COBERTURA[zagueiro.d]
    return abs(onde[0] - zagueiro.x) <= meia and onde[1] <= altura


def finalizar(
    chute: Chute, lado: Lado, duelos: list[Duelo], rng: Random, bloqueio: Sequence[Zagueiro] = ()
) -> Lance:
    """The finish: an aimed penalty against the keeper's side, no chip and no exit."""
    if chute.cavadinha:
        raise ValueError("no cavadinha in the Garrincha's finish")
    if len(duelos) > DUELOS or fase_da_posse(duelos) != "chute":
        raise ValueError("the posse has not reached the finish")
    extra = FAIXA_LIMPO if chegou_limpo(duelos) else 0
    lance = resolver(chute, Defesa(lado=lado), rng, faixa_extra=extra)
    if any(_no_zagueiro(lance.onde, z) for z in bloqueio):
        return lance.model_copy(update={"resultado": "barreira"})
    return lance
