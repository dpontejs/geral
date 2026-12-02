"""The Garrincha's bot: `facil` at random, `medio` with a mania, `dificil` reading the human.

The hard bot reads the human's last JANELA choices in the role he is playing against it: his
dribbles when it defends, his tackles when it attacks. The finish is the Mano a Mano's bot,
without the cavadinha (the Garrincha has none).
"""

import random
from collections import Counter
from typing import get_args
from weakref import WeakKeyDictionary

from geral.games.garrincha.tipos import Bote, Drible
from geral.games.mano import bot as mano_bot
from geral.games.mano.tipos import Chute, Lado, Lance, Nivel

DRIBLES: tuple[Drible, ...] = get_args(Drible)
BOTES: tuple[Bote, ...] = get_args(Bote)
P_MANIA = 0.6
P_LEITURA = 0.75
P_DE_PE_NA_CANETA = 0.9
CANETAS_PARA_FICAR = 2
JANELA = 3

_manias: WeakKeyDictionary[random.Random, dict[str, str]] = WeakKeyDictionary()


def _mania(rng: random.Random, papel: str, opcoes: tuple[str, ...]) -> str:
    """One preferred option per match (the match's own Random) and per role."""
    manias = _manias.setdefault(rng, {})
    if papel not in manias:
        manias[papel] = rng.choice(opcoes)
    return manias[papel]


def driblar(nivel: Nivel, botes_do_humano: list[Bote], rng: random.Random) -> Drible:
    if nivel == "medio" and rng.random() < P_MANIA:
        return _mania(rng, "drible", DRIBLES)  # type: ignore[return-value]
    recentes = botes_do_humano[-JANELA:]
    if nivel == "dificil" and recentes and rng.random() < P_LEITURA:
        bote = Counter(recentes).most_common(1)[0][0]
        if bote == "de_pe":
            return rng.choice(("esquerda", "direita"))
        return rng.choice(("direita" if bote == "esquerda" else "esquerda", "caneta"))
    return rng.choice(DRIBLES)


def marcar(nivel: Nivel, dribles_do_humano: list[Drible], rng: random.Random) -> Bote:
    if nivel == "medio" and rng.random() < P_MANIA:
        return _mania(rng, "bote", BOTES)  # type: ignore[return-value]
    recentes = dribles_do_humano[-JANELA:]
    if nivel == "dificil" and recentes:
        if recentes.count("caneta") >= CANETAS_PARA_FICAR:
            if rng.random() < P_DE_PE_NA_CANETA:
                return "de_pe"
        elif rng.random() < P_LEITURA:
            lados = [d for d in recentes if d != "caneta"]
            if lados:
                return Counter(lados).most_common(1)[0][0]  # type: ignore[return-value]
    return rng.choice(BOTES)


def chutar(nivel: Nivel, chutes: list[Lance], rng: random.Random) -> Chute:
    """The finish as the Mano a Mano's bot aims it; a chip becomes an aim anywhere."""
    chute = mano_bot.chutar(nivel, chutes, rng, barreira=None)
    if chute.cavadinha:
        return Chute(alvo=(rng.randint(0, 1000), rng.randint(0, 1000)), barra=chute.barra)
    return chute


def defender(nivel: Nivel, chutes: list[Lance], rng: random.Random) -> Lado:
    return mano_bot.defender(nivel, chutes, rng).lado
