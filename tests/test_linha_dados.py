"""The real `linha.json`. `linha_referencia.json` holds the careers of the 300 best known players
in Wikidata, which the import never reads for careers: the data is not compared with itself.
Wikidata is wrong too, so `linha_conferencia.toml` says, one by one, which of its rows do not count.
"""

import json
import tomllib
from collections import Counter
from pathlib import Path

from geral.games.linha import dados, elos
from geral.games.linha.elos import Linha

FIXTURES = Path(__file__).parent / "fixtures"
REFERENCIA = json.loads((FIXTURES / "linha_referencia.json").read_text(encoding="utf-8"))
CONFERENCIA = tomllib.loads((FIXTURES / "linha_conferencia.toml").read_text(encoding="utf-8"))
ROMARIO = "Q178649"


def faltam(qid: str) -> list[list]:
    """The clubs of the reference our career lacks, or has in other years (one year of slack)."""
    jogador = dados.carregar().jogadores.get(qid)
    passagens = jogador.passagens if jogador else []
    return [
        [clube, inicio, fim, nome]
        for clube, inicio, fim, nome in REFERENCIA[qid]["clubes"]
        if not any(c == clube and i <= fim + 1 and inicio <= f + 1 for c, i, f in passagens)
    ]


def inteira(qid: str) -> bool:
    if not REFERENCIA[qid]["clubes"]:  # no dates in Wikidata: the clubs the articles tell
        d = dados.carregar()
        nossos = (
            {d.clubes[p[0]] for p in d.jogadores[qid].passagens} if qid in d.jogadores else set()
        )
        contados = CONFERENCIA["sem_data"].get(qid)
        return bool(contados) and set(contados) <= nossos
    enganos = {(clube, ano) for clube, ano, _ in CONFERENCIA["enganos"].get(qid, [])}
    return all((clube, ano) in enganos for clube, ano, _, _ in faltam(qid))


def test_dados_cobrem() -> None:
    assert len(REFERENCIA) == 300  # the famous players `linha.json` lacks are in it too
    ruins = [r["nome"] for q, r in REFERENCIA.items() if not inteira(q)]
    assert len(ruins) <= 300 * 0.05, ruins


def test_conferencia_so_tem_engano_que_ainda_falta() -> None:
    for qid, enganos in CONFERENCIA["enganos"].items():
        ausentes = {(clube, ano) for clube, ano, _, _ in faltam(qid)}
        assert {(clube, ano) for clube, ano, _ in enganos} <= ausentes, REFERENCIA[qid]["nome"]


def test_dados_sao_coerentes() -> None:
    d = dados.carregar()
    assert {c for j in d.jogadores.values() for c, _, _ in j.passagens} == set(d.clubes)
    nomes = Counter(d.clubes.values())
    assert [n for n, vezes in nomes.items() if vezes > 1] == []
    for jogador in d.jogadores.values():
        assert jogador.passagens
        assert all(1880 <= inicio <= fim <= 2100 for _, inicio, fim in jogador.passagens)


def test_nenhum_clube_tem_o_id_de_um_jogador() -> None:
    """An article may link a club to its namesake: Eusébio, of Ceará, was the striker's page."""
    d = dados.carregar()
    assert d.clubes.keys() & d.jogadores.keys() == set()
    isac = d.jogadores["Q4276515"]
    assert ("Q10278354", 2008, 2009) in isac.passagens
    assert d.clubes["Q10278354"] == "Eusébio"


def test_busca_por_romario_traz_o_famoso_primeiro() -> None:
    achados = elos.buscar("Romário")
    assert achados[0] == ROMARIO
    d = dados.carregar()
    inicio, fim = d.jogadores[ROMARIO].anos
    assert inicio == 1985 and fim >= 2009
    assert len({(d.jogadores[j].nome, d.jogadores[j].anos) for j in achados}) == len(achados)


def test_diego_cavalieri_nao_para_em_2008() -> None:
    cavalieri = elos.buscar("Diego Cavalieri")[0]
    fred = next(j for j in elos.buscar("Fred", 30) if elos.elos(j, cavalieri))
    assert [e.clube for e in elos.elos(fred, cavalieri)] == ["Q80987"]  # Fluminense


def test_todo_famoso_que_comeca_uma_linha_tem_resposta() -> None:
    famosos = list(dados.carregar().jogadores)[: elos.FAMOSOS]
    com_resposta = [j for j in famosos if len(elos.respostas(Linha(jogadores=[j]))) >= 20]
    assert len(com_resposta) >= 250


def test_busca_poe_a_palavra_inteira_antes_e_o_mais_conhecido_primeiro() -> None:
    def nomes(texto: str) -> list[str]:
        return [dados.carregar().jogadores[j].nome for j in elos.buscar(texto)]

    assert nomes("Messi")[0] == "Lionel Messi"  # not Messias
    assert nomes("Juninho")[0] == "Juninho Pernambucano"  # not one of the other ten
    assert {"Ronaldo", "Cristiano Ronaldo"} <= set(nomes("Ronaldo")[:2])
