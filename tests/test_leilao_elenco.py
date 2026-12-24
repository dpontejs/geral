from random import Random

import pytest
from figurinha_fake import carta

from geral.games.figurinha.dados import carregar
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Habilidade
from geral.games.figurinha.partida import simular
from geral.games.leilao.elenco import (
    FASE,
    TETO_RESERVA,
    VAGAS,
    baralho_da_sala,
    contratar,
    forca_total,
    para_a_partida,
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
    for semente in range(300):
        rng, usadas = Random(semente), set()
        for _ in range(8):
            time = [r.carta for r in reservas(B, usadas, rng)]
            assert not usadas & set(time)
            clubes = [CARTAS[id_].clube for id_ in time]
            assert max(map(clubes.count, clubes)) <= 2  # three would start with chemistry
            usadas |= set(time)
        assert len(usadas) == 40


@pytest.mark.parametrize(("vivos", "quantas"), [(2, 4), (4, 4), (5, 5), (8, 5)])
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
        assert len(usadas) == 40 + 40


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


def test_habilidade_de_lance_conta_na_troca():
    """A free kick more is worth more than one point of strength (it wins more matches)."""
    time, _, baralho = _time_fraco()
    falta = Habilidade(gatilho="falta", efeito="lance_extra", valor=1, texto="x")
    batedor = carta("batedor", "f", "MEI", 83, habilidade=falta)
    comum = carta("comum", "g", "MEI", 84)
    baralho = Baralho(versao="t", cartas=[*baralho.cartas, batedor, comum])
    time = [*time[:2], e("batedor"), *time[3:]]
    assert contratar(time, comum, baralho) == (time, False)


@pytest.mark.parametrize("vaga", range(4))
def test_cada_posicao_vale_parecido(vaga):
    """Ten points more win about as much wherever they are: every sale is worth fighting for (in
    the Figurinha's plain engine they are 11% in goal and 2% in attack)."""
    posicoes = ("GOL", "ZAG", "MEI", "ATA", "ATA")
    casa = [carta(f"a{i}", f"a{i}", p, 84 if i == vaga else 74) for i, p in enumerate(posicoes)]
    fora = [carta(f"b{i}", f"b{i}", p, 74) for i, p in enumerate(posicoes)]
    baralho = para_a_partida(Baralho(versao="t", cartas=[*casa, *fora]))
    times = [[e(c.id) for c in t] for t in (casa, fora)]
    n = 6000
    vitorias = sum(simular(*times, baralho, Random(s)).vencedor == 0 for s in range(n)) / n
    assert 0.52 <= vitorias <= 0.58
