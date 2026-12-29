"""The Linha de Passe's bot on the real data, and whole matches of it against itself."""

import random
from statistics import median

import pytest
from linha_simulada import jogar, respostas_do_bot

from geral.games.linha import bot, dados, elos
from geral.games.linha.elos import Linha
from geral.games.linha.sala import TEMPO


@pytest.mark.parametrize("nivel", ["facil", "medio", "dificil"])
def test_robo_so_responde_o_que_vale_e_quem_ele_conhece(nivel) -> None:
    rng = random.Random(3)
    ordem = {j: n for n, j in enumerate(dados.carregar().jogadores)}
    tempos, travou = set(), 0
    for _ in range(300):
        linha = elos.nova_linha(rng)
        segundos, resposta = bot.decidir(nivel, elos.respostas(linha), rng)
        tempos.add(round(segundos))
        assert 2 <= segundos < TEMPO.total_seconds()
        if resposta is None:
            travou += 1
            continue
        assert ordem[resposta] < bot.CONHECE[nivel]
        elos.responder(linha, resposta)
    assert 0 < travou < 100 and len(tempos) > 3


def test_quem_sabe_mais_trava_menos() -> None:
    assert bot.CONHECE["facil"] < bot.CONHECE["medio"] < bot.CONHECE["dificil"]
    assert bot.TRAVA["facil"] > bot.TRAVA["medio"] > bot.TRAVA["dificil"]
    # nobody he knows: he freezes instead of guessing
    desconhecido = list(dados.carregar().jogadores)[-1]
    linha = Linha(jogadores=[desconhecido])
    conhece = set(list(dados.carregar().jogadores)[: bot.CONHECE["facil"]])
    fora = [j for j in elos.respostas(linha) if j in conhece]
    linha = Linha(jogadores=[*fora, desconhecido])
    assert bot.decidir("facil", elos.respostas(linha), random.Random(1))[1] is None


@pytest.mark.parametrize(("nivel", "fora"), [("facil", 0), ("medio", 0.06), ("dificil", 0.3)])
def test_robo_prefere_os_famosos(nivel, fora) -> None:
    """Dono, 28/12: an obscure name leaves the person with nobody to say."""
    lugares, sobram, _ = respostas_do_bot(nivel, 600)
    assert sum(n >= 1000 for n in lugares) / 600 <= fora
    assert len(set(lugares)) > 150  # and still not always the same ones
    assert median(sobram) >= 20


def test_toda_partida_termina_e_o_melhor_ganha_mais() -> None:
    partidas = [jogar(("medio", "medio"), s) for s in range(40)]
    assert all(p.vencedor in (0, 1) for p in partidas)
    assert 4 * 60 <= median(p.segundos for p in partidas) <= 10 * 60
    ganhou = sum(jogar(("dificil", "facil"), s).vencedor == 0 for s in range(40))
    assert ganhou >= 24


def test_ajudas_nao_prendem_a_partida() -> None:
    trios = (["maestro", "driblador", "matador"], ["cobrador", "paredao", "folclorico"])
    assert all(jogar(("facil", "medio"), s, trios).vencedor in (0, 1) for s in range(20))
