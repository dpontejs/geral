"""The Altinha's bot: its aim, its pass and its special."""

from random import Random
from statistics import pstdev

import pytest

from geral.games.altinha.bot import dominar, errar, escolher, quer_especial
from geral.games.altinha.roda import CARGA, comecar, passar, tocar


def espalha(nivel="normal", **bola) -> float:
    roda = comecar(["maestro"] * 4, nivel, Random(1))
    roda = roda.model_copy(update={"bola": roda.bola.model_copy(update=bola)})
    rng = Random(2)
    return pstdev(errar(roda, rng) for _ in range(3000))


def test_erra_mais_na_bola_rapida():
    assert espalha(duracao_ms=700) > espalha(duracao_ms=1250) > espalha(duracao_ms=1800)


def test_erra_menos_no_dificil():
    facil, normal, dificil = (espalha(n, duracao_ms=1000) for n in ("facil", "normal", "dificil"))
    assert facil > normal > dificil


@pytest.mark.parametrize("especial", ["cobrador", "folclorico", "driblador"])
def test_o_especial_engana_o_robo(especial):
    assert espalha(especial=especial) > 1.1 * espalha()


def test_robo_ousa_mais_no_dificil_e_com_vida_sobrando():
    def ousa(nivel, vidas):
        roda = comecar(["maestro"] * 4, nivel, Random(1))
        js = tuple(j.model_copy(update={"vidas": vidas}) for j in roda.jogadores)
        roda = roda.model_copy(update={"jogadores": js})
        rng = Random(4)
        return sum(dominar(roda, rng) != "simples" for _ in range(2000))

    assert ousa("facil", 3) < ousa("normal", 3) < ousa("dificil", 3)
    assert 0 < ousa("dificil", 1) < 0.7 * ousa("dificil", 3)


def test_robo_nao_arrisca_sem_chance():
    roda = comecar(["maestro"] * 4, "dificil", Random(1))
    roda = roda.model_copy(update={"bola": roda.bola.model_copy(update={"folga_ms": 65})})
    assert {dominar(roda, Random(s)) for s in range(100)} == {"simples"}


def test_passe_mira_em_gente():
    roda = tocar(comecar(["maestro"] * 4, "dificil", Random(1)), 0)
    pessoa = next(j for j in range(4) if j != roda.posse)
    rng = Random(3)
    alvos = [escolher(roda, {pessoa}, rng) for _ in range(1000)]
    assert roda.posse not in alvos and len(set(alvos)) == 3
    assert alvos.count(pessoa) > 500
    so_robos = [escolher(roda, set(), rng) for _ in range(1000)]
    assert so_robos.count(pessoa) < 400


def test_passe_nunca_sai_da_roda():
    roda = tocar(comecar(["maestro"] * 3, "normal", Random(1)), 0)
    fora = next(j for j in range(3) if j != roda.posse)
    js = list(roda.jogadores)
    js[fora] = js[fora].model_copy(update={"vidas": 0})
    roda = roda.model_copy(update={"jogadores": tuple(js)})
    assert {escolher(roda, {fora}, Random(s)) for s in range(50)} == {3 - fora - roda.posse}


def test_so_quer_o_especial_pronto():
    roda = tocar(comecar(["matador"] * 2, "normal", Random(1)), 0)
    assert not any(quer_especial(roda, Random(s)) for s in range(50))
    cheio = tuple(j.model_copy(update={"carga": CARGA}) for j in roda.jogadores)
    roda = roda.model_copy(update={"jogadores": cheio})
    assert {quer_especial(roda, Random(s)) for s in range(50)} == {True, False}
    assert not quer_especial(passar(roda, None, Random(1)), Random(1))
