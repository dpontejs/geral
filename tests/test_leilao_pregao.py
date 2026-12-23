import pytest

from geral.games.figurinha.mesa import JogadaInvalida
from geral.games.leilao.pregao import Lote, dar_lance, decidido, sair, veredito


def test_dois_lances_iguais():
    lote = dar_lance(Lote(carta="x"), 0, 5, 80)
    with pytest.raises(JogadaInvalida):
        dar_lance(lote, 1, 5, 80)
    assert (lote.valor, lote.lider) == (5, 0)


def test_passos():
    lote = Lote(carta="x", valor=20, lider=0)
    assert [dar_lance(lote, 1, v, 80).valor for v in (25, 30)] == [25, 30]
    for v in (20, 27, 35, -5):
        with pytest.raises(JogadaInvalida):
            dar_lance(lote, 1, v, 80)


@pytest.mark.parametrize("valor", [True, "25", 25.0, None])
def test_valor_estranho(valor):
    with pytest.raises(JogadaInvalida):
        dar_lance(Lote(carta="x", valor=20, lider=0), 1, valor, 80)


def test_sem_moeda():
    lote = Lote(carta="x", valor=20, lider=0)
    with pytest.raises(JogadaInvalida):
        dar_lance(lote, 1, 25, 24)
    assert dar_lance(lote, 1, 25, 25).lider == 1


def test_quem_lidera_ou_saiu_nao_da_lance():
    lote = sair(Lote(carta="x", valor=20, lider=0), 1)
    for jogador in (0, 1):
        with pytest.raises(JogadaInvalida):
            dar_lance(lote, jogador, 25, 80)


def test_sair():
    lote = Lote(carta="x", valor=20, lider=0)
    with pytest.raises(JogadaInvalida):
        sair(lote, 0)
    assert sair(sair(lote, 1), 1).fora == (1,)


def test_decidido():
    assert decidido(Lote(carta="x", valor=5, lider=0, fora=(1, 2)), [0, 1, 2])
    assert decidido(Lote(carta="x", fora=(0, 1)), [0, 1])
    assert not decidido(Lote(carta="x", valor=5, lider=0, fora=(1,)), [0, 1, 2])
    assert not decidido(Lote(carta="x", fora=(0,)), [0, 1])


def test_veredito():
    # fair value of 74 is 30: under 18 is a steal, over 40.5 is too much
    assert [veredito(74, v) for v in (15, 20, 40, 45)] == ["china", "justo", "justo", "caro"]
    assert [veredito(40, v) for v in (5, 10)] == ["justo", "caro"]
