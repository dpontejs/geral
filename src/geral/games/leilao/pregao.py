"""One sale: who leads, who is out and when it is over. Pure; the room holds the clock.

A bid carries the value its player saw (optimistic concurrency): if someone got there first it is
refused, and nobody ever pays more than what was on their screen.
"""

from collections.abc import Collection
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

from geral.games.figurinha.mesa import JogadaInvalida

INICIO, RENDA = 80, 30  # coins at the start, and at each round after the first
PASSOS = (5, 10)
RELOGIO = timedelta(seconds=10)  # a sale opens with this
RELOGIO_LANCE = timedelta(seconds=6.5)  # and every bid puts the clock back here (soft close)
VEREDITO = timedelta(seconds=4)  # the strength and the verdict on screen

type Veredito = Literal["china", "justo", "caro"]


class Lote(BaseModel):
    model_config = ConfigDict(frozen=True)

    carta: str
    valor: int = 0
    lider: int | None = None
    fora: tuple[int, ...] = ()


def dar_lance(lote: Lote, jogador: int, valor: int, moedas: int) -> Lote:
    if type(valor) is not int or valor - lote.valor not in PASSOS:
        raise JogadaInvalida("esse lance já foi superado")
    if jogador == lote.lider:
        raise JogadaInvalida("o maior lance já é seu")
    if jogador in lote.fora:
        raise JogadaInvalida("você saiu desta venda")
    if valor > moedas:
        raise JogadaInvalida("sem moedas")
    return lote.model_copy(update={"valor": valor, "lider": jogador})


def sair(lote: Lote, jogador: int) -> Lote:
    if jogador == lote.lider:
        raise JogadaInvalida("o maior lance é seu")
    if jogador in lote.fora:
        return lote
    return lote.model_copy(update={"fora": (*lote.fora, jogador)})


def decidido(lote: Lote, vivos: Collection[int]) -> bool:
    """Nobody is left to raise. One player alone with no bid may still open it."""
    return all(j in lote.fora or j == lote.lider for j in vivos)


def valor_justo(forca: float) -> float:
    return max(5, (forca - 54) * 1.5)


def veredito(forca: int, valor: int) -> Veredito:
    justo = valor_justo(forca)
    return "china" if valor < 0.6 * justo else "caro" if valor > 1.35 * justo else "justo"
