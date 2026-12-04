"""Each player's table: the coins, the shop of the round, the five on the pitch and the bench.

Pure functions that return a new `Mesa`; every draw is `Random(f"{semente}:...")`, so a reload
shows the same shop. A wrong move raises `JogadaInvalida` (the room answers 409).
"""

from random import Random
from typing import Literal

from pydantic import BaseModel, ConfigDict

from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.setea0.modelos import JogadaInvalida

__all__ = ["JogadaInvalida"]

PRIMEIRA_RENDA = 15  # enough for a whole team; then 11, 12, 13... (dev 2026-12-04)
TROCA = 1
FAIXAS = ((80, 4), (70, 3), (0, 2))  # a current card's price by strength (dev 2026-12-04)
PRECO_LENDA = 5
LOJA, TIME, BANCO = 5, 5, 3
RODADA_DAS_LENDAS = 2  # the first shop has no legend: nobody starts with a Zico

type Vaga = tuple[Literal["time", "banco"], int]


class Escalado(BaseModel):
    model_config = ConfigDict(frozen=True)

    carta: str
    estrelas: Literal[1, 2, 3] = 1


class Mesa(BaseModel):
    moedas: int
    loja: list[str | None]
    trocas: int
    time: list[Escalado | None]  # index 0 is the goalkeeper
    banco: list[Escalado | None]


def renda(rodada: int) -> int:
    """The coins of a round; what is left does not carry over."""
    return PRIMEIRA_RENDA if rodada == 1 else 9 + rodada


def preco(carta: Carta) -> int:
    if carta.epoca == "lenda":
        return PRECO_LENDA
    return next(p for piso, p in FAIXAS if carta.forca >= piso)


def venda(carta: Carta) -> int:
    return preco(carta) // 2


def _carta(baralho: Baralho, id_: str) -> Carta:
    return next(c for c in baralho.cartas if c.id == id_)


def tem_goleiro(mesa: Mesa, baralho: Baralho) -> bool:
    return any(
        e is not None and _carta(baralho, e.carta).posicao == "GOL" for e in mesa.time + mesa.banco
    )


def nova_mesa() -> Mesa:
    return Mesa(moedas=0, loja=[None] * LOJA, trocas=0, time=[None] * TIME, banco=[None] * BANCO)


def oferta(
    baralho: Baralho, semente: str, rodada: int, jogador: int, trocas: int, goleiro: bool = False
) -> list[str]:
    """Five different cards, drawn by `peso`; legends only from RODADA_DAS_LENDAS on. With
    `goleiro` (the player has none) the last card is a goalkeeper if the draw brought none."""
    rng = Random(f"{semente}:{rodada}:{jogador}:{trocas}")
    cartas = [c for c in baralho.cartas if c.epoca == "atual" or rodada >= RODADA_DAS_LENDAS]
    escolhidas: list[str] = []
    while len(escolhidas) < LOJA and cartas:
        carta = rng.choices(cartas, weights=[c.peso for c in cartas])[0]
        escolhidas.append(carta.id)
        cartas.remove(carta)
    goleiros = [c for c in cartas if c.posicao == "GOL"]
    if goleiro and goleiros and not any(_carta(baralho, c).posicao == "GOL" for c in escolhidas):
        escolhidas[-1] = rng.choices(goleiros, weights=[c.peso for c in goleiros])[0].id
    return escolhidas


def nova_rodada(mesa: Mesa, baralho: Baralho, semente: str, rodada: int, jogador: int) -> Mesa:
    falta = not tem_goleiro(mesa, baralho)
    loja: list[str | None] = list(oferta(baralho, semente, rodada, jogador, 0, falta))
    return mesa.model_copy(update={"moedas": renda(rodada), "trocas": 0, "loja": loja})


def _vagas() -> list[Vaga]:
    return [("time", i) for i in range(TIME)] + [("banco", i) for i in range(BANCO)]


def _ler(mesa: Mesa, vaga: Vaga) -> Escalado | None:
    lugar, i = vaga
    lista = mesa.time if lugar == "time" else mesa.banco
    if lugar not in ("time", "banco") or not 0 <= i < len(lista):
        raise JogadaInvalida(f"vaga inexistente: {vaga}")
    return lista[i]


def _com(mesa: Mesa, vagas: dict[Vaga, Escalado | None], **update) -> Mesa:
    time = [vagas[("time", i)] for i in range(TIME)]
    banco = [vagas[("banco", i)] for i in range(BANCO)]
    return mesa.model_copy(update={"time": time, "banco": banco, **update})


def _fundir(vagas: dict[Vaga, Escalado | None], novo: Escalado) -> bool:
    """With two copies of `novo` already there, the three become one star higher in the oldest
    copy's slot (pitch before bench), fusing again if that makes a third copy."""
    iguais = [v for v in _vagas() if vagas[v] == novo]
    if novo.estrelas == 3 or len(iguais) < 2:
        return False
    primeira, segunda = iguais[:2]
    vagas[primeira] = vagas[segunda] = None
    maior = Escalado(carta=novo.carta, estrelas=novo.estrelas + 1)
    if not _fundir(vagas, maior):
        vagas[primeira] = maior
    return True


def comprar(mesa: Mesa, i: int, baralho: Baralho, vaga: Vaga | None = None) -> Mesa:
    """Buy the shop's card `i`: a third copy fuses before any slot is needed; otherwise it goes
    to `vaga` (dragged there; who was in it goes where the card would have), or to the bench,
    then to the pitch."""
    if vaga is not None:
        _ler(mesa, vaga)  # a wrong slot fails before paying
    if not 0 <= i < len(mesa.loja) or mesa.loja[i] is None:
        raise JogadaInvalida("essa figurinha não está na loja")
    custo = preco(_carta(baralho, mesa.loja[i]))
    if mesa.moedas < custo:
        raise JogadaInvalida("sem moedas")
    vagas = {v: _ler(mesa, v) for v in _vagas()}
    novo = Escalado(carta=mesa.loja[i])
    if not _fundir(vagas, novo):
        ordem = [("banco", j) for j in range(BANCO)] + [("time", j) for j in range(TIME)]
        livre = next((v for v in ordem if vagas[v] is None), None)
        if livre is None:
            raise JogadaInvalida("sem vaga: venda uma figurinha antes")
        vagas[livre] = novo
        if vaga is not None:
            vagas[livre], vagas[vaga] = vagas[vaga], novo
    loja = list(mesa.loja)
    loja[i] = None
    return _com(mesa, vagas, moedas=mesa.moedas - custo, loja=loja)


def vender(mesa: Mesa, vaga: Vaga, baralho: Baralho) -> Mesa:
    vendido = _ler(mesa, vaga)
    if vendido is None:
        raise JogadaInvalida("vaga vazia")
    vagas = {v: _ler(mesa, v) for v in _vagas()}
    vagas[vaga] = None
    return _com(mesa, vagas, moedas=mesa.moedas + venda(_carta(baralho, vendido.carta)))


def trocar_loja(mesa: Mesa, baralho: Baralho, semente: str, rodada: int, jogador: int) -> Mesa:
    if mesa.moedas < TROCA:
        raise JogadaInvalida("sem moedas")
    trocas = mesa.trocas + 1
    falta = not tem_goleiro(mesa, baralho)
    loja: list[str | None] = list(oferta(baralho, semente, rodada, jogador, trocas, falta))
    return mesa.model_copy(update={"moedas": mesa.moedas - TROCA, "trocas": trocas, "loja": loja})


def mover(mesa: Mesa, de: Vaga, para: Vaga) -> Mesa:
    origem, destino = _ler(mesa, de), _ler(mesa, para)
    vagas = {v: _ler(mesa, v) for v in _vagas()}
    vagas[de], vagas[para] = destino, origem
    return _com(mesa, vagas)
