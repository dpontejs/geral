import json
from pathlib import Path

import pytest

from geral.games.figurinha.importacao import (
    Titular,
    apelido,
    montar,
    posicao_pela_camisa,
    titulares,
)
from geral.games.setea0.modelos import Clube, Dados, Jogador

JOGOS = json.loads((Path(__file__).parent / "fixtures/cbf/jogo_figurinha.json").read_text())


def test_apelido_sem_numero():
    assert apelido("09 - Wallyson ") == "Wallyson"
    assert apelido("9-Gênesis") == "Gênesis"


def test_apelido_sem_numero_no_fim_nem_caixa_alta():
    assert apelido("08 - Matheus Melo - 16") == "Matheus Melo"
    assert apelido("10 - RANDERSON") == "Randerson"
    assert apelido("10 - João da SILVA") == "João da SILVA"


def test_camisa_mais_usada():
    jogos = [
        {
            "mandante": {
                "id": "1",
                "atletas": [
                    {
                        "apelido": "Zé",
                        "numero_camisa": n,
                        "goleiro": "false",
                        "entrou_jogando": "true",
                    }
                ],
            }
        }
        for n in ("9", "9", "11")
    ]
    assert titulares(jogos, "1")["ZE"].camisa == 9


def test_posicao_pela_camisa():
    assert [posicao_pela_camisa(n) for n in (1, 2, 3, 5, 9, 6, 4, 8, 10, 7, 11, 17, None)] == [
        "GOL",
        "LAT",
        "ZAG",
        "MEI",
        "ATA",
        "LAT",
        "ZAG",
        "MEI",
        "MEI",
        "ATA",
        "ATA",
        None,
        None,
    ]


def test_conta_so_quem_comecou():
    abc = titulares(JOGOS, "20042")
    assert "RESERVA" not in abc
    assert abc["MATHEUS"] == Titular("Matheus", True, 1, None)


def test_lado_visitante():
    assert titulares(JOGOS, "20042")["WALLYSON"] == Titular("Wallyson", False, 2, None)
    assert titulares(JOGOS, "20042")["GENESIS"].jogos == 1


def test_jogo_sem_atletas_ignorado():
    assert titulares(JOGOS, "20045") == {"NINGUEM": Titular("Ninguém", False, 1, None)}


def test_goleiro_marcado():
    assert titulares(JOGOS, "20042")["MATHEUS"].goleiro
    assert not titulares(JOGOS, "20042")["WALLYSON"].goleiro


HAB = {"gatilho": "sempre", "efeito": "ataque", "valor": 3, "texto": "Craque"}


def jogador(id_: str, nome: str, pos: str, *passagens: tuple[int, int], forca: int = 60):
    return Jogador(id=id_, nome=nome, posicoes=[pos], passagens=list(passagens), forca=forca)


def dados(**clubes: list[Jogador]) -> Dados:
    return Dados(versao="t", clubes={k: Clube(nome=k, jogadores=v) for k, v in clubes.items()})


ZICO = {"id": "Q1", "clube": "flamengo", "nome": "Zico", "posicao": "MEI", "forca": 95}


def ids(baralho) -> dict:
    return {c.id: c for c in baralho.cartas}


def test_lenda_vira_carta_com_habilidade():
    baralho, _ = montar(dados(flamengo=[]), [ZICO], {"Q1": HAB}, {}, {}, 2026)
    zico = ids(baralho)["Q1"]
    assert (zico.epoca, zico.forca, zico.habilidade.texto) == ("lenda", 95, "Craque")


def test_idolo_ativo_e_uma_carta_atual_com_habilidade():
    arrasca = jogador("Q2", "Arrascaeta", "MEI", (2019, 2026), forca=92)
    baralho, _ = montar(dados(flamengo=[arrasca]), [], {"Q2": HAB}, {}, {}, 2026)
    assert [(c.id, c.epoca, c.habilidade is not None) for c in baralho.cartas] == [
        ("Q2", "atual", True)
    ]


def test_passagem_antiga_fica_fora():
    velho = jogador("Q3", "Velho", "ZAG", (2010, 2022))
    baralho, _ = montar(dados(flamengo=[velho]), [], {}, {}, {}, 2026)
    assert baralho.cartas == []


def test_peso_dois_para_2025():
    a = jogador("Q4", "Novo", "ATA", (2024, 2025))
    b = jogador("Q5", "Antigo", "ATA", (2022, 2023))
    baralho, _ = montar(dados(vasco=[a, b]), [], {}, {}, {}, 2026)
    assert (ids(baralho)["Q4"].peso, ids(baralho)["Q5"].peso) == (2, 1)


def test_cbf_e_wikipedia_nao_duplicam():
    wally = jogador("Q6", "Wallyson", "ATA", (2008, 2010))  # stale on the wiki, starts in 2025
    cbf = {"abc": {"WALLYSON": Titular("Wallyson", False, 9, None)}}
    baralho, _ = montar(dados(abc=[wally]), [], {}, cbf, {}, 2026)
    assert [(c.id, c.posicao, c.peso) for c in baralho.cartas] == [("Q6", "ATA", 2)]


def test_cbf_com_posicao_e_goleiro():
    cbf = {
        "csa": {"FULANO": Titular("Fulano", False, 5, None), "BETO": Titular("Beto", True, 4, None)}
    }
    baralho, pendentes = montar(dados(csa=[]), [], {}, cbf, {"csa": {"FULANO": "LAT"}}, 2026)
    assert {c.nome: c.posicao for c in baralho.cartas} == {"Fulano": "LAT", "Beto": "GOL"}
    assert ids(baralho)["cbf:csa:FULANO"].peso == 2
    assert pendentes == []


def test_sem_posicao_vira_pendente():
    cbf = {"csa": {"FULANO": Titular("Fulano", False, 5, None)}}
    baralho, pendentes = montar(dados(csa=[]), [], {}, cbf, {}, 2026)
    assert baralho.cartas == []
    assert pendentes == ["csa: Fulano (5 jogos) sem posição"]


def test_poucos_jogos_fica_fora():
    cbf = {"csa": {"FULANO": Titular("Fulano", False, 2, None)}}
    baralho, pendentes = montar(dados(csa=[]), [], {}, cbf, {}, 2026)
    assert (baralho.cartas, pendentes) == ([], [])


def test_habilidade_sem_carta_falha():
    with pytest.raises(ValueError, match="Q99"):
        montar(dados(flamengo=[]), [], {"Q99": HAB}, {}, {}, 2026)


def test_versao_muda_com_as_cartas():
    a, _ = montar(dados(flamengo=[]), [ZICO], {"Q1": HAB}, {}, {}, 2026)
    b, _ = montar(dados(flamengo=[]), [{**ZICO, "forca": 94}], {"Q1": HAB}, {}, {}, 2026)
    assert a.versao != b.versao


def test_atual_em_dois_clubes_fica_no_mais_recente():
    rayan_csa = jogador("Q7", "Rayan", "ATA", (2023, 2024))
    rayan_nautico = jogador("Q7", "Rayan", "ATA", (2025, 2026))
    baralho, _ = montar(dados(nautico=[rayan_nautico], csa=[rayan_csa]), [], {}, {}, {}, 2026)
    assert [(c.id, c.clube) for c in baralho.cartas] == [("Q7", "nautico")]


def test_cbf_casa_com_o_nome_completo_entre_parenteses():
    edson = jogador("Q8", "Edson (Edson Felipe da Cruz)", "MEI", (2025, 2026))
    cbf = {"abc": {"EDSON FELIPE": Titular("Edson Felipe", False, 10, 8)}}
    posicoes = {"abc": {"EDSON FELIPE": "MEI"}}
    baralho, _ = montar(dados(abc=[edson]), [], {}, cbf, posicoes, 2026)
    assert [c.id for c in baralho.cartas] == ["Q8"]


def test_homonimo_casa_com_a_passagem_mais_recente():
    goleiro = jogador("Q9", "Edson (Edson Pereira Lisboa)", "GOL", (2016, 2019))
    meia = jogador("Q10", "Edson (Edson Felipe da Cruz)", "MEI", (2021, 2022))
    cbf = {"abc": {"EDSON": Titular("Edson", False, 10, 8)}}
    baralho, _ = montar(dados(abc=[meia, goleiro]), [], {}, cbf, {}, 2026)
    assert [(c.id, c.peso) for c in baralho.cartas] == [("Q10", 2)]
