"""The goals of docs/features/altinha.md, by simulation: tune our constants, never these numbers.

The specials that fool the eye are as strong as the bot's `ENGANO` says; the person is a model
(altinha_simulada.py `Pessoa`), not somebody measured.
"""

import pytest
from altinha_simulada import BOA, CASUAL, contra_robos, equilibrio, minutos


def test_estilos_equilibrados():
    taxas, _ = equilibrio("normal", 400)  # 2,000 games a style: ±2.2 points
    assert all(0.45 <= t <= 0.55 for t in taxas.values()), taxas


@pytest.mark.parametrize(("jogadores", "teto"), [(4, 5), (8, 7)])
def test_duracao(jogadores, teto):
    assert minutos(jogadores, "normal", 200) <= teto


def test_partida_de_quatro_nao_acaba_logo():
    for nivel in ("facil", "normal", "dificil"):
        assert minutos(4, nivel, 200) >= 2


@pytest.mark.parametrize(
    ("pessoa", "nivel", "de", "ate"),
    [
        (CASUAL, "facil", 0.40, 0.50),
        (CASUAL, "normal", 0.25, 0.35),
        (CASUAL, "dificil", 0.10, 0.20),
        (BOA, "dificil", 0.35, 0.50),
    ],
)
def test_pessoa_contra_tres_robos(pessoa, nivel, de, ate):
    assert de <= contra_robos(pessoa, nivel, 1500).vence <= ate  # chance would be 25%


def test_ninguem_segura_a_bola_para_sempre():
    casual = contra_robos(CASUAL, "normal", 1500)
    assert 6 <= casual.primeira <= 14  # her touches before she first drops it
    assert casual.sequencia_p95 <= 25 and casual.passam_de_25 < 0.01
