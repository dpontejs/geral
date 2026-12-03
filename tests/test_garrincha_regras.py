"""The Garrincha's rules: the dribble duel, the possession and the finish (clean-run bonus)."""

from random import Random

import pytest

from geral.games.garrincha.regras import (
    COBERTURA,
    FAIXA_LIMPO,
    chegou_limpo,
    duelar,
    fase_da_posse,
    finalizar,
    zagueiros_no_chute,
)
from geral.games.garrincha.tipos import Duelo, Zagueiro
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


LIMPO = [_duelo("limpo"), _duelo("estilo")]


def test_zagueiros_um_se_limpo_dois_se_apertado():
    for semente in range(20):
        um = zagueiros_no_chute(LIMPO, Random(semente))
        dois = zagueiros_no_chute([_duelo("limpo"), _duelo("apertado")], Random(semente))
        assert len(um) == 1 and len(dois) == 2


def test_zagueiros_variam_de_lugar_sem_um_dentro_do_outro():
    apertado = [_duelo("limpo"), _duelo("apertado")]
    todos = [zagueiros_no_chute(apertado, Random(s)) for s in range(300)]
    for a, b in todos:
        assert abs(a.x - b.x) > COBERTURA[a.d][0] + COBERTURA[b.d][0]
    zs = [z for par in todos for z in par]
    assert all(60 <= z.x <= 940 and z.d in COBERTURA for z in zs)
    assert {z.d for z in zs} == set(COBERTURA)  # sometimes nearer the ball, sometimes the line
    assert any(z.x < 150 for z in zs) and any(z.x > 850 for z in zs)  # by the posts too


def _no_meio(d: int) -> list[Zagueiro]:
    return [Zagueiro(x=500, d=d)]


def test_chute_baixo_no_trecho_bate_no_zagueiro():
    for semente in range(20):
        lance = finalizar(
            Chute(alvo=(500, 100), barra=500), "esquerda", LIMPO, Random(semente), _no_meio(5)
        )
        assert lance.resultado == "barreira"


def test_chute_alto_passa_por_cima_so_do_zagueiro_perto_da_linha():
    for semente in range(20):
        alto = Chute(alvo=(500, 920), barra=500)
        assert finalizar(alto, "esquerda", LIMPO, Random(semente), _no_meio(5)).resultado == "gol"
        assert (
            finalizar(alto, "esquerda", LIMPO, Random(semente), _no_meio(8)).resultado == "barreira"
        )


def test_chute_fora_do_trecho_segue():
    for semente in range(20):
        lance = finalizar(
            Chute(alvo=(150, 100), barra=500),
            "direita",
            LIMPO,
            Random(semente),
            [Zagueiro(x=700, d=5)],
        )
        assert lance.resultado == "gol"


def test_finalizar_com_o_lado_do_goleiro():
    lance = finalizar(Chute(alvo=(500, 500), barra=500), "fica", [_duelo("limpo")] * 2, Random(2))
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
