from random import Random

from geral.games.figurinha import dados
from geral.games.figurinha.bot import jogar_loja
from geral.games.figurinha.mesa import nova_mesa, nova_rodada
from geral.games.figurinha.partida import simular

B = dados.carregar()
CARTAS = {c.id: c for c in B.cartas}


def rodadas(nivel: str, semente: str, jogador: int, n: int = 8):
    mesa = nova_mesa()
    rng = Random(f"{semente}:{jogador}")
    for rodada in range(1, n + 1):
        mesa = nova_rodada(mesa, B, semente, rodada, jogador)
        mesa = jogar_loja(mesa, B, nivel, rng, semente, rodada, jogador)
        yield mesa


def test_bot_nunca_faz_jogada_invalida():
    for s in range(50):
        for nivel in ("facil", "dificil"):
            for mesa in rodadas(nivel, str(s), 0):
                assert mesa.moedas >= 0
                assert len(mesa.time) == 5 and len(mesa.banco) == 3


def test_bots_escalam_alguem():
    for nivel in ("facil", "dificil"):
        ultima = list(rodadas(nivel, "x", 0))[-1]
        assert sum(e is not None for e in ultima.time) == 5


def test_dificil_poe_goleiro():
    for s in range(30):
        ultima = list(rodadas("dificil", str(s), 0))[-1]
        assert CARTAS[ultima.time[0].carta].posicao == "GOL"


def test_dificil_vence_facil():
    vitorias = jogos = 0
    for s in range(200):
        for rodada, (dificil, facil) in enumerate(
            zip(rodadas("dificil", str(s), 0), rodadas("facil", str(s), 1), strict=True)
        ):
            if rodada >= 2:
                vitorias += (
                    simular(dificil.time, facil.time, B, Random(f"{s}:{rodada}")).vencedor == 0
                )
                jogos += 1
    assert vitorias / jogos >= 0.65
