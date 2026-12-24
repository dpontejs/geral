"""The bots of a solo room: how far each one goes on a sale, drawn once when it opens.

A bot does not see the strength either: it guesses it, each profile with its own error.
"""

from random import Random
from typing import NamedTuple

from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.leilao.elenco import Time, contratar, forca_total
from geral.games.leilao.pregao import PASSOS, valor_justo

POR_PONTO = 1.6  # coins a bot gives for each point its team would gain
BLEFE = 0.4  # of the fair price: how far it goes just to make the others pay


class Perfil(NamedTuple):
    nome: str
    gasto: float  # how freely it spends
    ruido: int  # how wrong its guess of the strength can be
    blefe: float  # how often it raises a card it does not need


PERFIS = (
    Perfil("Bot Zezé", 0.92, 9, 0.05),  # shy
    Perfil("Bot Tião", 1.2, 14, 0.2),  # reckless
    Perfil("Bot Lelé", 0.95, 4, 0.3),  # knows the players, and bluffs
)


def limite_do_bot(
    carta: Carta, time: Time, moedas: int, perfil: Perfil, baralho: Baralho, rng: Random
) -> int:
    palpite = min(99, max(1, carta.forca + rng.randint(-perfil.ruido, perfil.ruido)))
    chute = carta.model_copy(update={"forca": palpite})
    meus = {e.carta for e in time if e is not None}
    visto = Baralho.model_construct(
        versao=baralho.versao, cartas=[c for c in baralho.cartas if c.id in meus] + [chute]
    )
    novo, entrou = contratar(time, chute, visto)
    ganho = forca_total(novo, visto) - forca_total(time, visto) if entrou else 0
    limite = ganho * POR_PONTO * perfil.gasto * rng.uniform(0.85, 1.15)
    if rng.random() < perfil.blefe:
        limite = max(limite, BLEFE * valor_justo(palpite))
    passo = PASSOS[0]
    return min(round(limite / passo), moedas // passo) * passo
