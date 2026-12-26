"""The news drawings (geral/arte.py): one of ours for every headline."""

import re

import pytest

from geral.__main__ import STATIC
from geral.arte import ASSUNTOS, arte, assunto


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        ("Raniele, do Corinthians, sofre lesão no joelho e passará por cirurgia", "medico"),
        ("Chapecoense anuncia a contratação do lateral-direito Dudu", "mercado"),
        ("Remo inicia venda de ingressos para o jogo contra o Flamengo", "torcida"),
        ("Escalação da Chapecoense: treinos fechados e mistério na preparação", "treino"),
        ("Flamengo x Corinthians: onde assistir ao vivo, horário e escalações", "jogo"),
        ("Boca 0 x 1 Vasco: veja os melhores momentos", "jogo"),
        ("Eleições do Corinthians: Zé Mendes registra candidatura à presidência", "radio"),
        # words inside others: Libertadores is no pain, a coach is no training
        ("Tendência é que Flamengo e Palmeiras façam a final da Libertadores", "jogo"),
        ("Treinadores estrangeiros são maioria na Libertadores", "radio"),
    ],
)
def test_the_drawing_follows_the_headline(titulo, esperado) -> None:
    assert assunto(titulo) == esperado


def test_every_subject_has_its_drawing() -> None:
    nomes = {nome for nome, _ in ASSUNTOS} | {assunto("")}
    pasta = STATIC / "geral/noticias"
    assert {f"{n}.png" for n in nomes} == {f.name for f in pasta.iterdir()}
    assert all(re.fullmatch(r"[^A-ZÀ-ú]*", padrao) for _, padrao in ASSUNTOS)  # no accents
    assert arte("Gol!") == "/static/geral/noticias/jogo.png"
