"""The bots of a solo room (and of whoever left): they shop and line up like a player.

`facil` buys at random; `dificil` closes on one club, goes after copies that fuse, keeps a
goalkeeper in goal and sells its weakest card for a clearly better one.
"""

from random import Random
from typing import Literal

from geral.games.figurinha.forca_do_time import ESTRELA
from geral.games.figurinha.mesa import (
    BANCO,
    FAIXAS,
    TIME,
    TROCA,
    Escalado,
    JogadaInvalida,
    Mesa,
    Vaga,
    comprar,
    preco,
    trocar_loja,
    vender,
)
from geral.games.figurinha.modelos import Baralho, Carta

type Nivel = Literal["facil", "dificil"]
BARATO = FAIXAS[-1][1]
MARGEM_DE_VENDA = 12  # a card is only swapped for one this much better
BONUS_CLUBE, BONUS_FUSAO, BONUS_GOLEIRO = 10, 20, 40


def _forca(e: Escalado, cartas: dict[str, Carta]) -> int:
    return cartas[e.carta].forca + ESTRELA * (e.estrelas - 1)


def _escalados(mesa: Mesa) -> list[Escalado]:
    return [e for e in mesa.time + mesa.banco if e is not None]


def _escalar(mesa: Mesa, cartas: dict[str, Carta], goleiro_primeiro: bool) -> Mesa:
    """The best goalkeeper in goal, then the strongest by sector (attack, midfield, defence),
    then the strongest left; the rest on the bench."""
    todos = sorted(_escalados(mesa), key=lambda e: -_forca(e, cartas))
    time: list[Escalado | None] = [None] * TIME
    if goleiro_primeiro:
        goleiro = next((e for e in todos if cartas[e.carta].posicao == "GOL"), None)
        if goleiro is not None:
            time[0] = goleiro
            todos.remove(goleiro)
        linha = [e for e in todos if cartas[e.carta].posicao != "GOL"] + [
            e for e in todos if cartas[e.carta].posicao == "GOL"
        ]
        for posicoes in (("ATA",), ("MEI",), ("ZAG", "LAT")):
            escolhido = next((e for e in linha if cartas[e.carta].posicao in posicoes), None)
            if escolhido is not None:
                time[time.index(None, 1)] = escolhido
                linha.remove(escolhido)
        todos = linha
    for e in list(todos):  # the strongest left: outfield first, the goal last
        livres = [v for v in range(1, TIME) if time[v] is None] + ([0] if time[0] is None else [])
        if not livres:
            break
        time[livres[0]] = e
        todos.remove(e)
    banco: list[Escalado | None] = (todos + [None] * BANCO)[:BANCO]
    return mesa.model_copy(update={"time": time, "banco": banco})


def _valor(carta: Carta, mesa: Mesa, cartas: dict[str, Carta], foco: str | None) -> int:
    meus = _escalados(mesa)
    valor = carta.forca
    if carta.clube == foco:
        valor += BONUS_CLUBE
    if sum(e.carta == carta.id for e in meus) >= 1:
        valor += BONUS_FUSAO
    if carta.posicao == "GOL" and not _tem_goleiro(mesa, cartas):
        valor += BONUS_GOLEIRO
    return valor


def _tem_goleiro(mesa: Mesa, cartas: dict[str, Carta]) -> bool:
    return any(cartas[e.carta].posicao == "GOL" for e in _escalados(mesa))


def _foco(mesa: Mesa, cartas: dict[str, Carta]) -> str | None:
    clubes = [cartas[e.carta].clube for e in _escalados(mesa)]
    return max(set(clubes), key=lambda c: (clubes.count(c), c)) if clubes else None


def _ao_alcance(mesa: Mesa, cartas: dict[str, Carta]) -> list[int]:
    return [i for i, c in enumerate(mesa.loja) if c is not None and preco(cartas[c]) <= mesa.moedas]


def _dificil(
    mesa: Mesa, baralho: Baralho, cartas: dict[str, Carta], semente: str, rodada: int, jogador: int
) -> Mesa:
    trocou = False

    def trocar(mesa: Mesa) -> Mesa | None:  # one new shop a round, if a card is still affordable
        if trocou or mesa.moedas < TROCA + BARATO:
            return None
        return trocar_loja(mesa, baralho, semente, rodada, jogador)

    while True:
        foco = _foco(mesa, cartas)
        opcoes = sorted(
            (
                (_valor(cartas[mesa.loja[i]], mesa, cartas, foco), i)
                for i in _ao_alcance(mesa, cartas)
            ),
            reverse=True,
        )
        if not opcoes:
            if (nova := trocar(mesa)) is None:
                break
            mesa, trocou = nova, True
            continue
        valor, i = opcoes[0]
        try:
            mesa = comprar(mesa, i, baralho)
            continue
        except JogadaInvalida:
            pass
        ocupadas: list[tuple[Vaga, Escalado]] = [
            (("time", j), e) for j, e in enumerate(mesa.time) if e is not None
        ] + [(("banco", j), e) for j, e in enumerate(mesa.banco) if e is not None]
        goleiros = [par for par in ocupadas if cartas[par[1].carta].posicao == "GOL"]
        if len(goleiros) == 1:
            ocupadas.remove(goleiros[0])  # never sell the only goalkeeper
        pior, atual = min(ocupadas, key=lambda par: _forca(par[1], cartas))
        if valor - _forca(atual, cartas) >= MARGEM_DE_VENDA:
            mesa = comprar(vender(mesa, pior, baralho), i, baralho)
        elif (nova := trocar(mesa)) is not None:
            mesa, trocou = nova, True
        else:
            break
    return _escalar(mesa, cartas, goleiro_primeiro=True)


def _facil(mesa: Mesa, baralho: Baralho, cartas: dict[str, Carta], rng: Random) -> Mesa:
    while opcoes := _ao_alcance(mesa, cartas):
        try:
            mesa = comprar(mesa, rng.choice(opcoes), baralho)
        except JogadaInvalida:
            break
    return _escalar(mesa, cartas, goleiro_primeiro=False)


def jogar_loja(
    mesa: Mesa, baralho: Baralho, nivel: Nivel, rng: Random, semente: str, rodada: int, jogador: int
) -> Mesa:
    cartas = {c.id: c for c in baralho.cartas}
    if nivel == "facil":
        return _facil(mesa, baralho, cartas, rng)
    return _dificil(mesa, baralho, cartas, semente, rodada, jogador)
