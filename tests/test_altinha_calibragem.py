"""The goals of docs/features/altinha.md, by simulation: tune our constants, never these numbers.

The specials that fool the eye are as strong as the bot's `ENGANO` says; people are not measured.
"""

import pytest
from altinha_simulada import equilibrio, minutos


def test_estilos_equilibrados():
    taxas, _ = equilibrio("normal", 400)  # 2,000 games a style: ±2.2 points
    assert all(0.45 <= t <= 0.55 for t in taxas.values()), taxas


@pytest.mark.parametrize(("jogadores", "teto"), [(4, 5), (8, 7)])
def test_duracao(jogadores, teto):
    assert minutos(jogadores, "normal", 200) <= teto
