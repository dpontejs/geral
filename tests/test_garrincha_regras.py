"""The Garrincha's rules: the dribble duel, the possession and the finish (clean-run bonus)."""

from random import Random

import pytest

from geral.games.garrincha.regras import (
    FAIXA_LIMPO,
    chegou_limpo,
    duelar,
    fase_da_posse,
    finalizar,
)
from geral.games.garrincha.tipos import Duelo
from geral.games.mano.regras import faixa_boa
from geral.games.mano.tipos import Chute

TABELA = [
    ("esquerda", "esquerda", "rouba"),
    ("esquerda", "direita", "limpo"),
    ("esquerda", "de_pe", "apertado"),
    ("direita", "direita", "rouba"),
    ("direita", "esquerda", "limpo"),
    ("direita", "de_pe", "apertado"),
    ("caneta", "esquerda", "estilo"),
    ("caneta", "direita", "estilo"),
    ("caneta", "de_pe", "rouba"),
]


def _duelo(passagem: str) -> Duelo:
    par = next((d, b) for d, b, p in TABELA if p == passagem)
    return Duelo(drible=par[0], bote=par[1], passagem=passagem)


@pytest.mark.parametrize(("drible", "bote", "passagem"), TABELA)
def test_duelo_tabela(drible, bote, passagem):
    assert duelar(drible, bote) == passagem


def test_posse_acaba_no_roubo():
    d = _duelo
    assert fase_da_posse([d("rouba")]) == "fim"
    assert fase_da_posse([]) == "duelo"
    assert fase_da_posse([d("limpo")]) == "duelo"
    assert fase_da_posse([d("limpo"), d("apertado")]) == "chute"
    assert fase_da_posse([d("limpo"), d("rouba")]) == "fim"


def test_chegou_limpo_so_sem_aperto():
    d = _duelo
    assert chegou_limpo([d("limpo"), d("estilo")])
    assert not chegou_limpo([d("limpo"), d("apertado")])


def test_limpo_alarga_a_faixa():
    mira = (90, 300)
    acima = 500 + faixa_boa(mira, False) // 2 + 20  # over the normal band, inside +60
    assert 20 < FAIXA_LIMPO // 2
    limpo = finalizar(
        Chute(alvo=mira, barra=acima), "direita", [_duelo("limpo"), _duelo("estilo")], Random(1)
    )
    certo = finalizar(
        Chute(alvo=mira, barra=500), "direita", [_duelo("limpo"), _duelo("estilo")], Random(1)
    )
    apertado = finalizar(
        Chute(alvo=mira, barra=acima), "direita", [_duelo("limpo"), _duelo("apertado")], Random(1)
    )
    assert limpo.onde == certo.onde  # in the band: the same ball as a perfect bar
    assert apertado.onde[1] > limpo.onde[1]  # out of it: it rises


def test_finalizar_sem_saida():
    lance = finalizar(Chute(alvo=(500, 500), barra=500), "fica", [_duelo("limpo")] * 2, Random(2))
    assert lance.defesa.saida is False
    assert lance.defesa.lado == "fica"


def test_finalizar_recusa_cavadinha():
    with pytest.raises(ValueError, match="cavadinha"):
        finalizar(
            Chute(alvo=(500, 500), barra=500, cavadinha=True),
            "fica",
            [_duelo("limpo")] * 2,
            Random(3),
        )


@pytest.mark.parametrize(
    "passagens", [[], ["limpo"], ["rouba"], ["limpo", "rouba"], ["limpo", "limpo", "limpo"]]
)
def test_finalizar_recusa_posse_incompleta(passagens):
    with pytest.raises(ValueError, match="posse"):
        finalizar(
            Chute(alvo=(500, 500), barra=500), "fica", [_duelo(p) for p in passagens], Random(4)
        )


def test_calibragem_aleatoria():
    rng = Random(11)
    gols = 0
    posses = 10_000
    for _ in range(posses):
        duelos: list[Duelo] = []
        while fase_da_posse(duelos) == "duelo":
            drible = rng.choice(("esquerda", "direita", "caneta"))
            bote = rng.choice(("esquerda", "direita", "de_pe"))
            duelos.append(Duelo(drible=drible, bote=bote, passagem=duelar(drible, bote)))
        if fase_da_posse(duelos) == "chute":
            chute = Chute(
                alvo=(rng.randint(0, 1000), rng.randint(0, 1000)), barra=rng.randint(0, 1000)
            )
            lado = rng.choice(("esquerda", "fica", "direita"))
            gols += finalizar(chute, lado, duelos, rng).resultado == "gol"
    assert 0.20 <= gols / posses <= 0.30


def test_posse_com_duelos_demais_e_invalida():
    with pytest.raises(ValueError, match="posse"):
        fase_da_posse([_duelo("limpo")] * 3)
