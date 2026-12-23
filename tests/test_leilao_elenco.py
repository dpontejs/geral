from random import Random

import pytest
from figurinha_fake import carta

from geral.games.figurinha.dados import carregar
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho
from geral.games.leilao.elenco import (
    FASE,
    TETO_RESERVA,
    VAGAS,
    baralho_da_sala,
    contratar,
    forca_total,
    reservas,
    vaga_de,
    vendas_da_rodada,
)

B = carregar()
CARTAS = {c.id: c for c in B.cartas}


def e(id_: str) -> Escalado:
    return Escalado(carta=id_)


def test_fase():
    base = Baralho(versao="t", cartas=[*B.cartas, carta("monstro", forca=99)])
    um, outro = baralho_da_sala(base, "1"), baralho_da_sala(base, "2")
    assert um == baralho_da_sala(base, "1")
    assert um != outro
    for semente in range(20):
        sala = baralho_da_sala(base, str(semente))
        for antes, depois in zip(base.cartas, sala.cartas, strict=True):
            assert antes.id == depois.id
            assert abs(antes.forca - depois.forca) <= FASE == 7
            assert 1 <= depois.forca <= 99


def test_reservas():
    for semente in range(50):
        cartas = [CARTAS[r.carta] for r in reservas(B, set(), Random(semente))]
        assert tuple(vaga_de(c) for c in cartas) == VAGAS
        assert all(c.epoca == "atual" and c.forca <= TETO_RESERVA for c in cartas)
        assert len({c.clube for c in cartas}) == 5


def test_reservas_para_oito():
    for semente in range(50):
        rng, usadas = Random(semente), set()
        for _ in range(8):
            time = [r.carta for r in reservas(B, usadas, rng)]
            assert not usadas & set(time)
            usadas |= set(time)
        assert len(usadas) == 40


@pytest.mark.parametrize(("vivos", "quantas"), [(2, 4), (4, 4), (5, 5), (8, 8)])
def test_vendas(vivos, quantas):
    usadas = {c.id for c in B.cartas[::3]}
    for semente in range(50):
        vendas = vendas_da_rodada(B, usadas, vivos, Random(semente))
        assert len(vendas) == len(set(vendas)) == quantas
        assert not usadas & set(vendas)
        for i in range(0, quantas - 3, 4):
            bloco = sorted(vaga_de(CARTAS[v]) for v in vendas[i : i + 4])
            assert bloco in (["ATA", "DEF", "GOL", "MEI"], ["ATA", "ATA", "DEF", "MEI"])


def test_lendas_nas_vendas():
    vendas = [v for s in range(500) for v in vendas_da_rodada(B, set(), 4, Random(s))]
    assert 0.2 <= sum(CARTAS[v].epoca == "lenda" for v in vendas) / len(vendas) <= 0.3


def test_oito_rodadas_com_oito():
    for semente in range(20):
        rng, usadas = Random(semente), set()
        for _ in range(8):
            usadas |= {r.carta for r in reservas(B, usadas, rng)}
        for _ in range(8):
            usadas |= set(vendas_da_rodada(B, usadas, 8, rng))
        assert len(usadas) == 40 + 64


def _time_fraco():
    cartas = [
        carta("gol", "a", "GOL", 60),
        carta("def", "b", "ZAG", 60),
        carta("mei", "c", "MEI", 60),
        carta("ata1", "d", "ATA", 60),
        carta("ata2", "e", "ATA", 65),
    ]
    novas = [
        carta("goleiro", "f", "GOL", 80),
        carta("lateral", "f", "LAT", 80),
        carta("craque", "f", "ATA", 80),
        carta("ruim", "f", "MEI", 55),
    ]
    baralho = Baralho(versao="t", cartas=[*cartas, *novas])
    return [e(c.id) for c in cartas], {c.id: c for c in novas}, baralho


@pytest.mark.parametrize(("nova", "vaga"), [("goleiro", 0), ("lateral", 1), ("craque", 3)])
def test_contratar(nova, vaga):
    time, novas, baralho = _time_fraco()
    antes = list(time)
    novo, entrou = contratar(time, novas[nova], baralho)
    assert entrou
    assert time == antes
    assert [i for i in range(5) if novo[i] != time[i]] == [vaga]
    assert forca_total(novo, baralho) > forca_total(time, baralho)


def test_contratar_quem_nao_melhora():
    time, novas, baralho = _time_fraco()
    assert contratar(time, novas["ruim"], baralho) == (time, False)


def test_contratar_pelo_entrosamento():
    time, _, baralho = _time_fraco()
    amigos = [carta("x1", "x", "GOL", 60), carta("x2", "x", "ZAG", 60), carta("x3", "x", "MEI", 58)]
    baralho = Baralho(versao="t", cartas=[*baralho.cartas, *amigos])
    novo, entrou = contratar([e("x1"), e("x2"), *time[2:]], amigos[2], baralho)
    assert entrou
    assert novo[2] == e("x3")
