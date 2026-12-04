from random import Random

from geral.games.figurinha.partida import Partida
from geral.games.figurinha.torneio import RODADAS, VIDAS, aplicar, campeao, parear


def partida(vencedor: int) -> Partida:
    return Partida(
        placar=(1, 0) if vencedor == 0 else (0, 1), lances=[], penaltis=None, vencedor=vencedor
    )


def test_impar_ganha_um_fantasma():
    for s in range(100):
        jogos = parear([0, 2, 3, 5, 7], {}, Random(s))
        assert sum(b is None for _, b in jogos) == 1
        assert all(a is not None for a, _ in jogos)


def test_ninguem_joga_duas_vezes():
    for s in range(100):
        jogos = parear(list(range(8)), {}, Random(s))
        lados = [x for jogo in jogos for x in jogo if x is not None]
        assert sorted(lados) == list(range(8))


def test_evita_repetir_adversario():
    anterior = {0: 1, 1: 0, 2: 3, 3: 2}
    for s in range(100):
        jogos = parear([0, 1, 2, 3], anterior, Random(s))
        assert all(anterior.get(a) != b for a, b in jogos)


def test_dois_repetem_se_nao_ha_outro():
    assert parear([0, 1], {0: 1, 1: 0}, Random(1)) in ([(0, 1)], [(1, 0)])


def test_perdedor_perde_vida():
    assert VIDAS == 3
    vidas = aplicar([5, 5, 5], [(0, 1), (2, None)], [partida(0), partida(1)])
    assert vidas == [5, 4, 4]


def test_vida_nao_fica_negativa():
    assert aplicar([0, 5], [(0, 1)], [partida(1)]) == [0, 5]


def test_ultimo_de_pe_campeao():
    assert campeao([0, 3, 0], 4, [0, 0, 0]) == 1


def test_oito_rodadas_mais_vida():
    assert RODADAS == 8
    assert campeao([2, 3, 1], 8, [9, 0, 0]) == 1


def test_empate_de_vida_vai_pro_saldo():
    assert campeao([3, 3, 1], 8, [1, 4, 9]) == 1
    assert campeao([3, 3], 8, [2, 2]) == 0


def test_sem_campeao_no_meio():
    assert campeao([2, 3, 1], 5, [0, 0, 0]) is None


def test_evita_repetir_com_anterior_de_um_lado_so():
    for s in range(100):
        jogos = parear([0, 1, 2, 3], {0: 1, 2: 3}, Random(s))
        assert {frozenset(j) for j in jogos}.isdisjoint({frozenset((0, 1)), frozenset((2, 3))})
