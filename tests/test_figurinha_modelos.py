import pytest
from pydantic import ValidationError

from geral.games.figurinha.modelos import Baralho, Carta, Habilidade

FALTA = {"gatilho": "falta", "efeito": "lance_extra", "valor": 1, "texto": "Falta vira lance"}


def carta(id_: str, epoca: str = "atual", habilidade: dict | None = None) -> dict:
    return {
        "id": id_,
        "nome": id_,
        "clube": "flamengo",
        "posicao": "MEI",
        "epoca": epoca,
        "forca": 80,
        "habilidade": habilidade,
    }


def test_lenda_sem_habilidade_falha():
    with pytest.raises(ValidationError, match="Q1"):
        Baralho(versao="x", cartas=[carta("Q1", "lenda")])


def test_lenda_com_habilidade_passa():
    baralho = Baralho(versao="x", cartas=[carta("Q1", "lenda", FALTA)])
    assert baralho.cartas[0].habilidade == Habilidade(**FALTA)


def test_id_repetido_falha():
    with pytest.raises(ValidationError, match="Q2"):
        Baralho(versao="x", cartas=[carta("Q2"), carta("Q2")])


def test_gatilho_desconhecido_falha():
    with pytest.raises(ValidationError):
        Habilidade(gatilho="chovendo", efeito="ataque", valor=2, texto="x")


def test_texto_longo_falha():
    with pytest.raises(ValidationError):
        Habilidade(gatilho="sempre", efeito="ataque", valor=2, texto="x" * 61)


def test_carta_e_imutavel():
    c = Carta(**carta("Q3"))
    with pytest.raises(ValidationError):
        c.forca = 10
