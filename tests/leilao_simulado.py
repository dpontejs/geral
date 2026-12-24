"""A whole Leilão game without waiting: an instant English auction, for the calibration tests."""

from random import Random
from typing import NamedTuple

from geral.games.figurinha.dados import carregar
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.figurinha.partida import simular
from geral.games.figurinha.torneio import VIDAS, aplicar, campeao
from geral.games.leilao.bot import Perfil, limite_do_bot
from geral.games.leilao.elenco import (
    baralho_da_sala,
    contratar,
    para_a_partida,
    reservas,
    vendas_da_rodada,
)
from geral.games.leilao.pregao import INICIO, PASSOS, RELOGIO, RELOGIO_LANCE, RENDA, VEREDITO
from geral.games.leilao.torneio import confrontos

POR_LANCE, PARTIDA = 1.5, 32.0  # seconds: thinking about one bid, watching the round's match


class Resultado(NamedTuple):
    campeao: int
    rodadas: int
    segundos: float


def _so_de(sala: dict[str, Carta], *times: list) -> Baralho:
    """Only the cards in play: the engine scans the whole deck at every call."""
    return Baralho.model_construct(
        versao="t", cartas=[sala[id_] for id_ in {e.carta for t in times for e in t}]
    )


def jogar(perfis: list[Perfil], semente: int) -> Resultado:
    rng, n, base = Random(semente), len(perfis), carregar()
    sala = baralho_da_sala(base, str(semente))
    cartas = {c.id: c for c in sala.cartas}
    usadas: set[str] = set()
    times = []
    for _ in range(n):
        times.append(reservas(base, usadas, rng))
        usadas |= {e.carta for e in times[-1]}
    moedas, vidas, saldos = [INICIO] * n, [VIDAS] * n, [0] * n
    folgou, anterior, rodada, segundos = None, {}, 0, 0.0
    while True:
        rodada += 1
        vivos = [j for j in range(n) if vidas[j]]
        if rodada > 1:
            for j in vivos:
                moedas[j] += RENDA
        for id_ in vendas_da_rodada(sala, usadas, len(vivos), rng):
            usadas.add(id_)
            carta = cartas[id_]
            limites = sorted(
                (
                    (
                        limite_do_bot(
                            carta, times[j], moedas[j], perfis[j], _so_de(cartas, times[j]), rng
                        ),
                        rng.random(),
                        j,
                    )
                    for j in vivos
                ),
                reverse=True,
            )
            (maior, _, dono), (segundo, _, _) = limites[:2]
            pago = min(maior, segundo + PASSOS[0])
            segundos += (RELOGIO_LANCE if maior else RELOGIO).total_seconds()
            segundos += VEREDITO.total_seconds()
            segundos += pago / PASSOS[0] * POR_LANCE
            if maior >= PASSOS[0]:
                moedas[dono] -= pago
                mini = _so_de(cartas, times[dono], [Escalado(carta=id_)])
                times[dono], _ = contratar(times[dono], carta, mini)
        jogos, folgou = confrontos(vivos, anterior, folgou, rng)
        anterior = {a: b for a, b in jogos} | {b: a for a, b in jogos}
        menor = _so_de(cartas, *times)
        partidas = [simular(times[a], times[b], para_a_partida(menor), rng) for a, b in jogos]
        for (a, b), p in zip(jogos, partidas, strict=True):
            saldos[a] += p.placar[0] - p.placar[1]
            saldos[b] += p.placar[1] - p.placar[0]
        vidas = aplicar(vidas, jogos, partidas)
        segundos += PARTIDA
        if (vencedor := campeao(vidas, rodada, saldos)) is not None:
            return Resultado(vencedor, rodada, segundos)
