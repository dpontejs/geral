"""The goals of docs/features/leilao.md, by simulation: tune our constants, never these numbers."""

from collections import Counter
from statistics import median

import pytest
from leilao_simulado import jogar

from geral.games.leilao.bot import PERFIS, Perfil
from geral.games.leilao.elenco import FASE

PARTIDAS = 1500
NORMAL = Perfil("normal", 1, 8, 0.1)
# knows every player's usual strength, but nobody can know the form drawn for the room
SABE = Perfil("sabe", 1, FASE, 0)


def vitorias(perfis: list[Perfil]) -> list[float]:
    # each seat rotates, so a first-seat tie-break cannot pass for skill
    ganhou: Counter[int] = Counter()
    for s in range(PARTIDAS):
        giro = s % len(perfis)
        mesa = perfis[giro:] + perfis[:giro]
        ganhou[(jogar(mesa, s).campeao + giro) % len(perfis)] += 1
    return [ganhou[i] / PARTIDAS for i in range(len(perfis))]


def test_saber_ajuda():
    leigo = Perfil("leigo", 1, 20, 0)
    assert vitorias([SABE, leigo, leigo, leigo])[0] >= 0.30


def test_iguais():
    assert all(0.20 <= v <= 0.30 for v in vitorias([NORMAL] * 4))


def test_guardar_dinheiro_nao_compensa():
    assert vitorias([Perfil("sovina", 0.5, 8, 0.1), *[NORMAL] * 3])[0] <= 0.15


def test_ganha_dos_robos_quem_sabe():
    # a person who knows football should beat the solo room's bots a little more often than chance
    assert 0.25 <= vitorias([SABE, *PERFIS])[0] <= 0.55


@pytest.mark.parametrize(("mesa", "minutos"), [(4, 12), (8, 17)])
def test_duracao(mesa, minutos):
    # 10 and 15 until the owner asked for every lance on screen (2026-12-24)
    tempos = [jogar([NORMAL] * mesa, s).segundos for s in range(300)]
    assert median(tempos) <= minutos * 60
