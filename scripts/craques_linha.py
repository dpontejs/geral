"""Write `craques.toml`: the famous foreigners the Linha de Passe adds to the players of the games.

Candidates: the men linked in the English Wikipedia articles of every World Cup's squads and of the
Ballon d'Or, FIFA World Player, The Best, FIFA 100 and Golden Foot. Out: Brazilians, who the games
already have, and anyone in fewer than `MIN_WIKIS` Wikipedias. The first `QUANTOS` by `fama` stay:
Wikipedias with an article times the views of the Portuguese one in the last 60 days.

Usage: uv run python scripts/craques_linha.py   (then scripts/import_linha.py)
"""

import json
import re
from functools import partial

import httpx
from import_linha import CRAQUES, HEADERS, _paginas, _visitas, nomes, passo

from geral.games import mediawiki
from geral.games.linha.importacao import fama

COPAS = [ano for ano in range(1930, 2027, 4) if ano not in (1942, 1946)]
PREMIOS = [
    "Ballon d'Or",
    "FIFA World Player of the Year",
    "FIFA Ballon d'Or",
    "The Best FIFA Men's Player",
    "FIFA 100",
    "Golden Foot",
]
MIN_WIKIS = 30
QUANTOS = 300
FORA = {"Q124138", "Q1089864"}  # never had a career: Gianni Infantino and Jorge Sampaoli
HOMEM, FUTEBOLISTA, BRASIL = "Q6581097", "Q937857", "Q155"


def _links(client: httpx.Client, artigos: list[str]) -> dict[str, list[str]]:
    """Article -> the Wikidata ids of every article it links to."""
    achados: dict[str, list[str]] = {}
    for artigo in artigos:
        params = {"action": "query", "generator": "links", "titles": artigo, "redirects": 1}
        params |= {"gplnamespace": 0, "gpllimit": 500}
        params |= {"prop": "pageprops", "ppprop": "wikibase_item", "pplimit": 500}
        ids: set[str] = set()
        while True:
            resposta = mediawiki.api(client, mediawiki.ENWIKI, params)
            paginas = resposta.get("query", {}).get("pages", [])
            ids |= {q for p in paginas if (q := p.get("pageprops", {}).get("wikibase_item"))}
            if "continue" not in resposta:
                break
            params |= resposta["continue"]
        achados[artigo] = sorted(ids)
    return achados


def _estrangeiros(client: httpx.Client, qids: list[str]) -> dict[str, bool]:
    """Player -> whether the item is of a man who plays football and is not Brazilian."""

    def valores(item: dict, prop: str) -> set[str]:
        fatos = [f["mainsnak"] for f in item.get("claims", {}).get(prop, [])]
        return {f["datavalue"]["value"]["id"] for f in fatos if "datavalue" in f}

    return {
        q: HOMEM in valores(item, "P21")
        and FUTEBOLISTA in valores(item, "P106")
        and BRASIL not in valores(item, "P27")
        for q, item in mediawiki.entities(client, qids, "claims").items()
    }


def main() -> None:
    artigos = [*(f"{ano} FIFA World Cup squads" for ano in COPAS), *PREMIOS]
    with httpx.Client(headers=HEADERS, timeout=120) as client:
        links = passo("craques_links", artigos, 1, partial(_links, client))
        if vazios := [a for a in artigos if not links[a]]:
            raise SystemExit(f"artigos sem links: {vazios}")
        novos = {q for a in artigos for q in links[a]} - nomes(craques=False).keys() - FORA
        paginas = passo("craques_paginas", novos, 50, partial(_paginas, client))
        conhecidos = [q for q in novos if "pt" in paginas[q] and paginas[q]["wikis"] >= MIN_WIKIS]
        homens = passo("craques_homens", conhecidos, 50, partial(_estrangeiros, client))
        candidatos = [q for q in conhecidos if homens[q]]
        titulos = [paginas[q]["pt"] for q in candidatos]
        visitas = passo("craques_visitas", titulos, 50, partial(_visitas, client))
    ordem = sorted(candidatos, key=lambda q: (-fama(paginas[q], visitas), q))[:QUANTOS]
    linhas = [
        f"{q} = {json.dumps(re.sub(r' \(.+\)$', '', paginas[q]['pt']), ensure_ascii=False)}"
        f"  # {paginas[q]['wikis']} wikis, {visitas[paginas[q]['pt']] or 0} visitas"
        for q in ordem
    ]
    cabecalho = [
        "# Craques estrangeiros da Linha de Passe, os mais conhecidos primeiro.",
        "# Gerado por scripts/craques_linha.py, que explica o critério; não editar à mão.",
    ]
    CRAQUES.write_text("\n".join([*cabecalho, *linhas]) + "\n", encoding="utf-8")
    print(f"{len(ordem)} de {len(candidatos)} candidatos")


if __name__ == "__main__":
    main()
