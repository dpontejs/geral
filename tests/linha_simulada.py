"""Whole Linha de Passe matches between two bots, through the room's own actions and clock.

`uv run python tests/linha_simulada.py [matches]` prints how famous each level's answers are, the
duration by level and each style's wins, one help a side.
"""

import random
import sys
from datetime import UTC, datetime, timedelta
from itertools import product
from statistics import median
from typing import NamedTuple, get_args

from geral.games.estilos import Estilo, da_semana
from geral.games.linha import bot, dados, elos
from geral.games.linha.sala import SalaLinha
from geral.games.salas import ErroSala

T0 = datetime(2026, 12, 28, 21, 0, tzinfo=UTC)
SEGUNDO, DESISTE = timedelta(seconds=1), timedelta(seconds=8)  # with no name by then: an idol
ATAQUE = ("matador",)
SOCORRO = ("maestro", "driblador", "cobrador", "folclorico", "paredao")
IDOLO = dict(zip(get_args(Estilo), da_semana(T0), strict=True))


class Resultado(NamedTuple):
    vencedor: int | None
    segundos: float
    passes: int


def _chamar(sala: SalaLinha, quem: int, estilos: tuple, agora: datetime) -> str | None:
    """Calls the first idol left of these styles; None: there is none, or nobody to swap for."""
    foto = sala.foto(quem, agora)
    for ajuda in foto["ajudas"]:
        if not ajuda["gasta"] and ajuda["estilo"] in estilos:
            acao = {"tipo": "ajuda", "vez": foto["vez"], "idolo": ajuda["id"]}
            try:
                sala.agir(quem, acao, agora)
            except ErroSala:
                continue
            return ajuda["estilo"]
    return None


def jogar(niveis: tuple, semente: int, trios: tuple = ([], [])) -> Resultado:
    rng, agora = random.Random(semente), T0
    sala = SalaLinha("sala01", None, T0, random.Random(semente))
    for quem, nome in enumerate(("Ana", "Bia")):
        sala.entrar(nome, T0)
        sala.conectou(quem, T0)
    # straight to the first turn, with the helps of the experiment (three or less a side)
    sala._escolhas = [[{"id": IDOLO[e], "estilo": e} for e in trio] for trio in trios]
    sala._comecar_partida(agora)
    for _ in range(5000):
        foto = sala.foto(0, agora)
        if foto["fase"] == "fim":
            sumula = sala.sumula()
            return Resultado(sumula["vencedor"], (agora - T0).total_seconds(), sumula["passes"])
        prazo = datetime.fromisoformat(foto["prazo"])
        if foto["fase"] != "vez":
            agora = prazo
            sala.avancar(agora)
            continue
        quem = foto["da_vez"]
        segundos, resposta = bot.decidir(niveis[quem], elos.respostas(sala._linha), rng)
        if resposta and _chamar(sala, quem, ATAQUE, agora + SEGUNDO):
            agora += SEGUNDO
        elif resposta is None or agora + timedelta(seconds=segundos) >= prazo:
            quando = min(agora + DESISTE, prazo - SEGUNDO)
            if usou := _chamar(sala, quem, SOCORRO, quando):
                agora = quando
                if usou == "maestro":
                    continue
                if usou == "paredao":  # no more time to think: it holds the fall
                    agora = prazo
                    sala.avancar(agora)
                    continue
                servem = elos.respostas(sala._linha)
                segundos, resposta = bot.decidir(niveis[quem], servem, rng)
                if usou == "folclorico":  # he finds out which one serves
                    segundos = 5
                    resposta = next(
                        n["id"] for n in sala.foto(quem, agora)["dica"] if n["id"] in servem
                    )
        foto = sala.foto(quem, agora)
        prazo = datetime.fromisoformat(foto["prazo"])
        quando = agora + timedelta(seconds=segundos)
        if resposta is None or quando >= prazo:
            agora = prazo
            sala.avancar(agora)
            continue
        agora = quando
        sala.agir(quem, {"tipo": "resposta", "vez": foto["vez"], "jogador": resposta}, agora)
    raise AssertionError("the match did not end")


def respostas_do_bot(nivel: str, quantas: int, semente: int = 7) -> tuple[list, list, float]:
    """In lines the level plays alone: each answer's place by fame, how many of the 1,000 best
    known then serve whoever goes on, and how often it froze."""
    rng, ordem = random.Random(semente), {j: n for n, j in enumerate(dados.carregar().ordem)}
    lugares, sobram, travou = [], [], 0
    linha = elos.nova_linha(rng)
    while len(lugares) < quantas:
        servem = elos.respostas(linha)
        resposta = bot.decidir(nivel, servem, rng)[1] if servem else None
        if resposta is None:
            travou += bool(servem)
            linha = elos.nova_linha(rng)
            continue
        linha = elos.responder(linha, resposta)
        lugares.append(ordem[resposta])
        sobram.append(sum(ordem[j] < 1000 for j in elos.respostas(linha)))
    return lugares, sobram, travou / (travou + quantas)


def main(partidas: int) -> None:
    for nivel in ("facil", "medio", "dificil"):
        lugares, sobram, travou = respostas_do_bot(nivel, 2000)
        fora = sum(n >= 1000 for n in lugares) / len(lugares)
        print(
            nivel,
            f"fama {median(lugares):.0f}, {100 * fora:.1f}% fora dos 1.000,",
            f"sobram {median(sobram):.0f} (menos de 5 em"
            f" {100 * sum(n < 5 for n in sobram) / len(sobram):.1f}%), travou {100 * travou:.1f}%",
        )
    for niveis in product(("facil", "medio", "dificil"), repeat=2):
        r = [jogar(niveis, s) for s in range(partidas)]
        print(
            *niveis,
            f"{median(p.segundos for p in r) / 60:.1f} min",
            f"{median(p.passes for p in r)} passes",
            f"{100 * sum(p.vencedor == 0 for p in r) / partidas:.0f}%",
        )
    estilos = get_args(Estilo)
    ganhou = dict.fromkeys(estilos, 0)
    jogou = dict.fromkeys(estilos, 0)
    for a, b in product(estilos, repeat=2):
        if a != b:
            for s in range(partidas):
                vencedor = jogar(("medio", "medio"), s, ([a], [b])).vencedor
                ganhou[a if vencedor == 0 else b] += 1
                jogou[a] += 1
                jogou[b] += 1
    for e in estilos:
        print(e, f"{100 * ganhou[e] / jogou[e]:.1f}%", jogou[e])


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
