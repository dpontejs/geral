import json
from pathlib import Path

from geral.games.figurinha.importacao import Titular, apelido, titulares

JOGOS = json.loads((Path(__file__).parent / "fixtures/cbf/jogo_figurinha.json").read_text())


def test_apelido_sem_numero():
    assert apelido("09 - Wallyson ") == "Wallyson"
    assert apelido("9-Gênesis") == "Gênesis"


def test_conta_so_quem_comecou():
    abc = titulares(JOGOS, "20042")
    assert "RESERVA" not in abc
    assert abc["MATHEUS"] == Titular("Matheus", True, 1)


def test_lado_visitante():
    assert titulares(JOGOS, "20042")["WALLYSON"] == Titular("Wallyson", False, 2)
    assert titulares(JOGOS, "20042")["GENESIS"].jogos == 1


def test_jogo_sem_atletas_ignorado():
    assert titulares(JOGOS, "20045") == {"NINGUEM": Titular("Ninguém", False, 1)}


def test_goleiro_marcado():
    assert titulares(JOGOS, "20042")["MATHEUS"].goleiro
    assert not titulares(JOGOS, "20042")["WALLYSON"].goleiro
