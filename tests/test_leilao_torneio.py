from random import Random

import pytest

from geral.games.leilao.torneio import confrontos


@pytest.mark.parametrize(
    "vivos", [[0, 1], [0, 2, 5], [0, 1, 2, 3], [0, 1, 2, 4, 7], list(range(7))]
)
def test_folga_nao_se_repete(vivos):
    for semente in range(200):
        rng, folgou, anterior = Random(semente), None, {}
        for _ in range(4):
            jogos, folga = confrontos(vivos, anterior, folgou, rng)
            jogaram = [j for jogo in jogos for j in jogo]
            assert sorted(jogaram + ([] if folga is None else [folga])) == vivos
            assert (folga is None) == (len(vivos) % 2 == 0)
            assert folga is None or folga != folgou
            folgou = folga
            anterior = {a: b for a, b in jogos} | {b: a for a, b in jogos}


def test_evita_repetir_o_adversario():
    for semente in range(100):
        jogos, _ = confrontos([0, 1, 2, 3], {0: 1, 1: 0, 2: 3, 3: 2}, None, Random(semente))
        assert {frozenset(j) for j in jogos}.isdisjoint({frozenset((0, 1)), frozenset((2, 3))})
