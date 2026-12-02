"""The Garrincha's bot: random when easy, a mania when medium, reading the human when hard."""

from collections import Counter
from random import Random

import pytest

from geral.games.garrincha.bot import chutar, defender, driblar, marcar
from geral.games.garrincha.regras import duelar

NIVEIS = ("facil", "medio", "dificil")


def test_bot_dificil_le_a_caneta():
    dribles = ["caneta", "esquerda", "caneta"]
    rng = Random(1)
    botes = Counter(marcar("dificil", dribles, rng) for _ in range(1000))
    assert botes["de_pe"] >= 800


def _passa_contra_bote_repetido(nivel: str) -> float:
    rng = Random(2)
    botes = ["esquerda"] * 5
    passou = sum(duelar(driblar(nivel, botes, rng), "esquerda") != "rouba" for _ in range(1000))
    return passou / 1000


def test_bot_dificil_pune_quem_repete_o_bote():
    assert _passa_contra_bote_repetido("dificil") >= 0.85
    assert _passa_contra_bote_repetido("facil") < 0.75


def test_bot_medio_tem_mania():
    rng = Random(3)
    escolhas = Counter(marcar("medio", [], rng) for _ in range(200))
    assert escolhas.most_common(1)[0][1] >= 120
    dribles = Counter(driblar("medio", [], rng) for _ in range(200))
    assert dribles.most_common(1)[0][1] >= 120


@pytest.mark.parametrize("nivel", NIVEIS)
def test_bot_sem_historico(nivel):
    rng = Random(4)
    assert driblar(nivel, [], rng) in ("esquerda", "direita", "caneta")
    assert marcar(nivel, [], rng) in ("esquerda", "direita", "de_pe")
    assert not chutar(nivel, [], rng).cavadinha
    assert defender(nivel, [], rng) in ("esquerda", "fica", "direita")


def test_bot_nunca_cava():
    rng = Random(5)
    assert not any(chutar(nivel, [], rng).cavadinha for nivel in NIVEIS for _ in range(2000))
