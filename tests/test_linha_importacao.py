"""The import of the Linha de Passe: the pure steps, and the script's resumable download."""

import sys
from pathlib import Path

import httpx
import pytest
import respx

from geral.games.linha.importacao import (
    carreira_pt,
    em_atividade,
    ids_de_clubes,
    juntar,
    montar,
    quadro,
)
from geral.games.wikipedia import Stint

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

import import_linha  # noqa: E402


def test_quadro_acha_a_carreira_atras_de_outra_infobox() -> None:
    texto = (
        "{{Info/Político\n|nome = Romário\n|partido = PL\n}}\n"
        "{{Info/Futebolista\n|nome = Romário\n|ano = 1985–1988\n"
        "|clubes = [[Club de Regatas Vasco da Gama|Vasco]]\n}}"
    )
    assert quadro(texto)["ano"] == "1985–1988"
    assert quadro("{{Info/Político\n|nome = Fulano\n}}") == {}


def carreira(anos: str, clubes: str) -> list[Stint]:
    return carreira_pt({"ano": anos, "clubes": "x"}, clubes)


def test_carreira_ignora_a_linha_do_total() -> None:
    assert carreira("1990–1992<br />1993<br />'''Total'''", "[[A]]<br />[[B]]") == [
        Stint(1990, 1992, "A"),
        Stint(1993, 1993, "B"),
    ]


def test_carreira_com_colunas_que_nao_batem_fica_de_fora() -> None:
    assert carreira("1990<br />1993", "[[A]]<br />[[B]]<br />[[C]]") == []


def test_passagem_aberta_so_chega_a_hoje_quando_confirmada() -> None:
    aberta, recente = [Stint(2013, None, "Q1")], [Stint(2020, None, "Q1")]
    assert juntar(recente, [], 2026, ativo=True) == [("Q1", 2020, 2026)]
    assert juntar(recente, [], 2026, ativo=False) == [("Q1", 2020, 2020)]
    assert juntar([], recente, 2026, ativo=False) == [("Q1", 2020, 2020)]
    assert juntar(aberta, [], 2026, ativo=True) == [("Q1", 2013, 2013)]
    assert juntar(aberta, [Stint(2013, 2015, "Q1")], 2026, ativo=False) == [("Q1", 2013, 2015)]
    assert juntar(aberta, aberta, 2026, ativo=True) == [("Q1", 2013, 2026)]
    assert juntar([Stint(2025, None, "Q1")], [], 2026, ativo=False) == [("Q1", 2025, 2026)]


def test_emprestimo_nao_fecha_a_passagem_pelo_clube_atual() -> None:
    params = {"ano": "2017–<br />2017–2018", "clubes": "{{Futebol Real}}<br />{{Futebol Depor}}"}
    clubes = "[[Real Madrid|Real]]<br />[[Deportivo|Depor]]"
    emprestimo = Stint(2017, 2018, "Deportivo")
    de_volta = params | {"clube atual": "{{Futebol Real}}"}
    assert carreira_pt(de_volta, clubes) == [Stint(2017, None, "Real Madrid"), emprestimo]
    assert carreira_pt(params, clubes) == [Stint(2017, 2017, "Real Madrid"), emprestimo]


def test_ano_desconhecido_ou_impossivel_nao_alonga_a_passagem() -> None:
    assert juntar([Stint(0, 1991, "Q1")], [], 2026) == [("Q1", 1991, 1991)]
    assert juntar([Stint(1937, 2019, "Q1")], [], 2026) == [("Q1", 1937, 1937)]


def test_em_atividade_so_com_o_clube_atual_na_carreira() -> None:
    coluna = "{{Futebol Remo}}<br />{{Futebol Flamengo}}"
    assert em_atividade({"clubes": coluna, "actualclube": "{{Futebol Flamengo}}"})
    assert not em_atividade({"clubes": coluna, "actualclube": "''aposentado''"})
    assert not em_atividade({"clubes": coluna})


def test_ingles_so_completa_a_passagem_que_falta() -> None:
    pt = [Stint(1990, 1992, "Q1")]
    en = [Stint(1989, 1993, "Q1"), Stint(1994, 1995, "Q2"), Stint(None, None, "Q3")]
    assert juntar(pt, en, 2026) == [("Q1", 1990, 1992), ("Q2", 1994, 1995)]
    volta = [*en, Stint(2000, 2000, "Q1")]
    assert ("Q1", 2000, 2000) in juntar(pt, volta, 2026)


def test_segunda_passagem_sem_link_e_o_mesmo_clube() -> None:
    assert carreira("1995<br />1998<br />2000", "[[G FBPA|Grêmio]]<br />[[B]]<br />Grêmio") == [
        Stint(1995, 1995, "G FBPA"),
        Stint(1998, 1998, "B"),
        Stint(2000, 2000, "G FBPA"),
    ]


def test_volta_ao_clube_nao_inventa_os_anos_do_meio() -> None:
    stints = [Stint(1990, 1991, "Q1"), Stint(1992, 1995, "Q2"), Stint(1996, 1997, "Q1")]
    assert juntar(stints, [], 2026) == [("Q1", 1990, 1991), ("Q2", 1992, 1995), ("Q1", 1996, 1997)]


def test_clubes_tira_selecao_base_e_junta_ids() -> None:
    info = {
        "Q1": {"label": "Club de Regatas Vasco da Gama"},
        "Q2": {"label": "Seleção Brasileira de Futebol"},
        "Q3": {"label": "Barcelona B"},
        "Q4": {"label": "Vasco (remo)"},
        "Q5": {"label": "Brasil"},
        "Q6": {"label": "Club de Regatas Vasco da Gama"},
    }
    fixes = {"Q4": {"mesmo_que": "Q1"}, "Q5": {"ignorar": True}}
    paginas = {f"p{n}": f"Q{n}" for n in range(1, 6)}
    paginas["Vasco (futebol feminino)"] = "Q6"
    assert ids_de_clubes(paginas, info, fixes) == {"p1": "Q1", "p4": "Q1"}


def test_montar_une_as_fontes_pelo_id_e_poe_o_mais_conhecido_antes() -> None:
    bruto = {
        "paginas": {
            "J1": {"pt": "Fulano", "wikis": 1},
            "J2": {"pt": "Romário", "en": "Romário", "wikis": 90},
            "J3": {"wikis": 5},
        },
        "quadros": {
            "Fulano": {"nome": "Marquinhos", "ano": "2001", "clubes": "[[ABC]]"},
            "Romário": {"ano": "1985–1988", "clubes": "{{Futebol Vasco}}"},
        },
        "expandidos": {"[[ABC]]": "[[ABC]]", "{{Futebol Vasco}}": "[[CR Vasco|Vasco]]"},
        "ingles": {"Romário": [[1985, 1988, "Vasco da Gama"], [1988, 1993, "PSV"]]},
        "clubes_pt": {"ABC": "Q9", "CR Vasco": "Q1"},
        "clubes_en": {"Vasco da Gama": "Q1", "PSV": "Q2"},
        "info": {"Q1": {"label": "Vasco"}, "Q2": {"label": "PSV Eindhoven"}, "Q9": None},
        "visitas": {"Fulano": 10, "Romário": 900},
    }
    dados = montar({"J1": "Marcos Corrêa", "J2": "Romário", "J3": "Sicrano"}, bruto, {}, 2026)
    assert list(dados.jogadores) == ["J2", "J1"]
    assert dados.jogadores["J1"].nome == "Marquinhos (Marcos Corrêa)"
    assert dados.jogadores["J2"].passagens == [("Q1", 1985, 1988), ("Q2", 1988, 1993)]
    assert dados.clubes == {"Q1": "Vasco", "Q2": "PSV Eindhoven", "Q9": "ABC"}


def test_clubes_de_mesmo_nome_se_distinguem() -> None:
    bruto = {
        "paginas": {f"J{n}": {"pt": f"J{n}", "wikis": 1} for n in range(3)},
        "quadros": {f"J{n}": {"ano": "2001", "clubes": c} for n, c in enumerate("abb")},
        "expandidos": {"a": "[[Botafogo (PB)|Botafogo]]", "b": "[[Botafogo FR|Botafogo]]"},
        "ingles": {},
        "clubes_pt": {"Botafogo (PB)": "Q1", "Botafogo FR": "Q2"},
        "clubes_en": {},
        "info": {},
        "visitas": {},
    }
    dados = montar({f"J{n}": f"J{n}" for n in range(3)}, bruto, {}, 2026)
    assert dados.clubes == {"Q1": "Botafogo (PB)", "Q2": "Botafogo"}


def test_homonimos_com_os_mesmos_anos_levam_o_nome_completo() -> None:
    quadro_ = {"ano": "2001", "clubes": "[[ABC]]"}
    bruto = {
        "paginas": {"J1": {"pt": "A", "wikis": 1}, "J2": {"pt": "B", "wikis": 1}},
        "quadros": {"A": quadro_ | {"nomecompleto": "Artur Silva"}, "B": quadro_},
        "expandidos": {"[[ABC]]": "[[ABC]]"},
        "ingles": {},
        "clubes_pt": {"ABC": "Q9"},
        "clubes_en": {},
        "info": {},
        "visitas": {},
    }
    dados = montar({"J1": "Artur", "J2": "Artur"}, bruto, {}, 2026)
    assert [j.nome for j in dados.jogadores.values()] == ["Artur (Artur Silva)", "Artur (B)"]


def test_importacao_retoma_de_onde_parou(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(import_linha, "CACHE", tmp_path)
    monkeypatch.setattr(import_linha.time, "sleep", lambda s: None)
    pedidos: list[list[str]] = []

    def cai_no_segundo(lote: list[str]) -> dict:
        pedidos.append(lote)
        if len(pedidos) > 1:
            raise httpx.ConnectError("caiu")
        return {"a": 1}

    with pytest.raises(httpx.ConnectError):
        import_linha.passo("x", "abc", 2, cai_no_segundo)
    assert len(pedidos) == 1 + import_linha.TENTATIVAS
    assert import_linha.passo("x", "abc", 2, lambda lote: {"c": 3}) == {"a": 1, "b": None, "c": 3}


@respx.mock
def test_visitas_somam_as_respostas_em_partes(monkeypatch) -> None:
    monkeypatch.setattr(import_linha.mediawiki.time, "sleep", lambda s: None)
    partes = [
        {"continue": {"pvipcontinue": "B"}, "query": {"pages": [{"title": "A"}, {"title": "B"}]}},
        {"query": {"pages": [{"title": "A", "pageviews": {"d1": 2, "d2": None, "d3": 5}}]}},
    ]
    respx.get(import_linha.ptwiki.API).mock(
        side_effect=[httpx.Response(200, json=p) for p in partes]
    )
    with httpx.Client() as client:
        assert import_linha._visitas(client, ["A", "B"]) == {"A": 7}
