"""The Garrincha's tournament: the Mano's `Torneio` (`geral.games.mano.torneio`) with its game.

Each match is a Garrincha room; two bots' match is played at once, possession by possession,
with the room's rules and two medium bots (each with its own Random, so its own mania).
"""

import random

from geral.games.garrincha import bot
from geral.games.garrincha.regras import duelar, fase_da_posse, finalizar
from geral.games.garrincha.sala import Sala
from geral.games.garrincha.tipos import Duelo
from geral.games.mano.disputa import Disputa
from geral.games.mano.torneio import NIVEL_BOT, Jogo


def _sala(id, nivel, agora, rng, apelido_bot, time_bot) -> Sala:
    return Sala(id, nivel, agora, rng, apelido_bot=apelido_bot, time_bot=time_bot)


def simular(rng: random.Random) -> tuple[Disputa, dict]:
    """Two medium bots' match: the Disputa (player 0 attacks first) and the súmula's `posses`."""
    bots = [random.Random(rng.getrandbits(64)) for _ in range(2)]
    disputa, posses = Disputa(), []
    while not disputa.acabou():
        atacante = disputa.batedor()
        ataque, defesa = bots[atacante], bots[1 - atacante]
        duelos: list[Duelo] = []
        while fase_da_posse(duelos) == "duelo":
            drible = bot.driblar(NIVEL_BOT, [], ataque)
            bote = bot.marcar(NIVEL_BOT, [], defesa)
            duelos.append(Duelo(drible=drible, bote=bote, passagem=duelar(drible, bote)))
        resultado = "roubada"
        if fase_da_posse(duelos) == "chute":
            chute = bot.chutar(NIVEL_BOT, [], ataque)
            resultado = finalizar(chute, bot.defender(NIVEL_BOT, [], defesa), duelos, rng).resultado
        disputa.registrar(resultado == "gol")
        posses.append(
            {
                "atacante": atacante,
                "duelos": [d.model_dump() for d in duelos],
                "resultado": resultado,
            }
        )
    return disputa, {"posses": posses}


def serie(sumula: dict) -> list[list[bool]]:
    return [
        [p["resultado"] == "gol" for p in sumula["posses"] if p["atacante"] == i] for i in (0, 1)
    ]


JOGO = Jogo(_sala, simular, serie)
