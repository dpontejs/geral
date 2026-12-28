import random

import pytest

from geral.games.linha import dados, elos
from geral.games.linha.dados import Dados
from geral.games.linha.elos import Elo, Linha, RespostaInvalida, responder, respostas

FLA, VAS, FLU = "Q1", "Q2", "Q3"


@pytest.fixture(autouse=True)
def poucos(monkeypatch):
    """Seven players, the best known first."""
    jogadores = {
        "romario": ("Romário", [(VAS, 1985, 1988), (FLA, 1995, 1999), (VAS, 2000, 2002)]),
        "edmundo": ("Edmundo", [(VAS, 1992, 1992), (FLA, 1995, 1995), (VAS, 1999, 2000)]),
        "savio": ("Sávio", [(FLA, 1992, 1997), (FLU, 2006, 2006)]),
        "geovani": ("Geovani", [(VAS, 1983, 1989)]),
        "iranildo": ("Iranildo", [(FLA, 1996, 2000)]),
        "romario2": ("Romário", [(FLU, 2010, 2012)]),
        "ze": ("Zé Romário", [(FLA, 1997, 1997)]),
    }
    d = Dados(
        clubes={FLA: "Flamengo", VAS: "Vasco", FLU: "Fluminense"},
        jogadores={k: {"nome": n, "passagens": p} for k, (n, p) in jogadores.items()},
    )
    monkeypatch.setattr(dados, "carregar", lambda: d)


def motivo(linha: Linha, jogador: str) -> str:
    with pytest.raises(RespostaInvalida) as erro:
        responder(linha, jogador)
    return erro.value.motivo


def test_mesmo_clube_no_mesmo_ano() -> None:
    assert elos.elos("romario", "edmundo") == [
        Elo(clube=FLA, ano=1995),
        Elo(clube=VAS, ano=2000),
    ]
    assert elos.elos("edmundo", "geovani") == []  # Vasco for both, three years apart
    assert elos.elos("savio", "romario2") == []
    assert motivo(Linha(jogadores=["edmundo"]), "geovani") == "sem_elo"


def test_resposta_certa_vira_o_jogador_da_vez() -> None:
    antes = Linha(jogadores=["romario"])
    depois = responder(antes, "geovani")
    assert depois.atual == "geovani"
    assert depois.elos == [Elo(clube=VAS, ano=1985)]
    assert antes.jogadores == ["romario"]


def test_repetido_nao_vale() -> None:
    linha = responder(Linha(jogadores=["romario"]), "edmundo")
    assert motivo(linha, "romario") == "repetido"
    assert motivo(linha, "edmundo") == "repetido"
    assert "romario" not in respostas(linha)


def test_clube_esgota_na_terceira() -> None:
    fla = Elo(clube=FLA, ano=1996)
    duas = Linha(jogadores=["savio"], elos=[fla] * 2)
    assert respostas(duas) == ["romario", "edmundo", "iranildo", "ze"]
    tres = responder(duas, "iranildo")
    assert respostas(tres) == []
    assert motivo(tres, "ze") == "esgotado"


def test_usa_o_clube_menos_gasto() -> None:
    linha = Linha(jogadores=["romario"], elos=[Elo(clube=VAS, ano=1985)])
    assert responder(linha, "edmundo").elos[-1].clube == FLA


def test_clube_proibido_pelo_paredao_vale_uma_resposta() -> None:
    linha = Linha(jogadores=["romario"], proibido=FLA)
    assert respostas(linha) == ["edmundo", "geovani"]
    assert motivo(linha, "savio") == "proibido"
    depois = responder(linha, "edmundo")
    assert depois.elos[-1].clube == VAS
    assert depois.proibido is None


def test_jogador_desconhecido() -> None:
    assert motivo(Linha(jogadores=["romario"]), "Q0") == "desconhecido"


def test_homonimos_se_distinguem() -> None:
    assert elos.buscar("romario") == ["romario", "romario2", "ze"]
    d = dados.carregar()
    assert d.jogadores["romario"].anos == (1985, 2002)
    assert d.jogadores["romario2"].anos == (2010, 2012)
    assert elos.buscar("rom") == ["romario", "romario2", "ze"]
    d.jogadores["edmundo"].nome = "Zeca"  # better known than Zé, but another name
    assert elos.buscar("Zé") == ["ze", "edmundo"]
    assert elos.buscar("  ") == []


def test_comeca_por_famoso_com_passagem_depois_de_1985(monkeypatch) -> None:
    monkeypatch.setattr(elos, "FAMOSOS", 4)
    monkeypatch.setattr(elos, "MIN_RESPOSTAS", 2)
    inicios = {elos.nova_linha(random.Random(i)).atual for i in range(50)}
    assert inicios == {"romario", "edmundo", "savio"}  # Geovani has a single answer
    d = dados.carregar()
    d.so_resposta.append("savio")
    assert {elos.nova_linha(random.Random(i)).atual for i in range(50)} == {"romario", "edmundo"}
    d.so_resposta.clear()
    d.jogadores["romario"].passagens[:] = [(VAS, 1980, 1985)]
    assert "romario" not in {elos.nova_linha(random.Random(i)).atual for i in range(50)}
