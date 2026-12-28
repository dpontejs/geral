"""Build `linha.json`, the whole club careers of the Linha de Passe, from Wikipedia.

The players are the ones the other games already have (careers, 7a0 and jogo da velha) and the
famous foreigners of `craques.toml` (`scripts/craques_linha.py`). The career comes from the
Portuguese Wikipedia infobox, completed by the English one; Wikidata only links the pages and gives
each club a single id. Every step is saved in `~/.cache/geral/linha/` after each batch: a run that
stops goes on from there; delete the folder to download everything again.

Usage:
  uv run python scripts/import_linha.py            # download what is missing, write linha.json
      # and tests/fixtures/linha_referencia.json (Wikidata), which the coverage test compares
  uv run python scripts/import_linha.py --cache    # rebuild from the last download, no network
"""

import json
import re
import sys
import time
import tomllib
from collections.abc import Callable, Iterable
from datetime import date
from itertools import batched
from pathlib import Path

import httpx

from geral.games import mediawiki, ptwiki
from geral.games.linha.dados import DADOS, Dados, Jogador
from geral.games.linha.importacao import fama, ids_de_clubes, montar, quadro
from geral.games.onde_jogou import CAREERS, CAREERS_PT, load_fixes
from geral.games.setea0.dados import DADOS as SETEA0
from geral.games.setea0.importacao import colunas
from geral.games.velha.base import BASE as VELHA
from geral.games.wikipedia import parse_career

CACHE = Path.home() / ".cache" / "geral" / "linha"
HEADERS = {"User-Agent": "football-careers-import/1.0 (httpx)", "Accept-Encoding": "gzip"}
CLUBES = DADOS.with_name("clubes.toml")
CRAQUES = DADOS.with_name("craques.toml")  # written by scripts/craques_linha.py
REFERENCIA = Path(__file__).parents[1] / "tests" / "fixtures" / "linha_referencia.json"
CONHECIDOS = 300
WIKIS_DE_INICIO = 60  # a foreigner of `craques.toml` in fewer Wikipedias does not start a line
FALCAO_DO_FUTSAL = "Q919942"  # his article links the futsal teams to the football clubs
DIDIRA = "Q63345345"  # idol of the CSA, only in the English Wikipedia
# Idol of the ABC, without an article or a Wikidata item. The years are the ones he played in the
# top division, from "List of foreign Campeonato Brasileiro Série A players" (en.wikipedia.org).
DANILO_MENEZES = Jogador(
    nome="Danilo Menezes",
    passagens=[
        ("Q5014111", 1965, 1965),
        ("Q5014111", 1967, 1969),
        ("Q287129", 1972, 1972),
        ("Q287129", 1976, 1979),
    ],
)
ABUDA_DESAMBIGUACAO = "Q15301500"  # a disambiguation page; the player is Q352716
# A plain "Barcelona" is the city; only full names are looked up in the other Wikipedia.
NOME_DE_CLUBE = re.compile(r"\b(Clube|Club|Futebol|Esporte|Sport|Associação|Sociedade|Grêmio .+)\b")
TENTATIVAS = 6


def _craques() -> dict[str, str]:
    return tomllib.loads(CRAQUES.read_text(encoding="utf-8"))


def nomes(craques: bool = True) -> dict[str, str]:
    """Wikidata id -> name as the fans say it: every player the games have and the `craques`."""
    achados: dict[str, str] = {}
    for arquivo in (CAREERS, CAREERS_PT):
        for j in json.loads(arquivo.read_text(encoding="utf-8"))["jogadores"]:
            achados.setdefault(j["wikidata"], j["nome"])
    for clube in json.loads(SETEA0.read_text(encoding="utf-8"))["clubes"].values():
        for j in clube["jogadores"]:
            achados.setdefault(j["id"], j["nome"])
    for j in json.loads(VELHA.read_text(encoding="utf-8"))["jogadores"]:
        achados.setdefault(j["id"], j["nome"])
    if craques:
        achados = _craques() | achados
    achados.setdefault(DIDIRA, "Didira")
    achados.pop(ABUDA_DESAMBIGUACAO, None)
    return achados


def _com_recuo(baixa: Callable[[list[str]], dict], lote: list[str]) -> dict:
    for tentativa in range(TENTATIVAS):
        try:
            return baixa(lote)
        except httpx.HTTPError as erro:
            if tentativa == TENTATIVAS - 1:
                raise
            espera = 30 * 2**tentativa
            print(f"  {type(erro).__name__}: espera {espera}s", flush=True)
            time.sleep(espera)
    raise AssertionError


def passo(
    nome: str, chaves: Iterable[str], tamanho: int, baixa: Callable[[list[str]], dict] | None
) -> dict:
    """Key -> what `baixa` found (None: asked, nothing there), saved after every batch.

    `baixa` None (`--cache`): only what is already on disk.
    """
    arquivo = CACHE / f"{nome}.json"
    feito = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    falta = sorted(set(chaves) - feito.keys())
    if baixa is None:
        if falta:
            print(f"{nome}: {len(falta)} fora do cache", file=sys.stderr)
        return feito
    CACHE.mkdir(parents=True, exist_ok=True)
    for n, lote in enumerate(batched(falta, tamanho, strict=False), 1):
        achado = _com_recuo(baixa, list(lote))
        feito |= {chave: achado.get(chave) for chave in lote}
        parcial = arquivo.with_suffix(".tmp")
        parcial.write_text(json.dumps(feito, ensure_ascii=False), encoding="utf-8")
        parcial.replace(arquivo)
        print(f"{nome}: {min(n * tamanho, len(falta))}/{len(falta)}", flush=True)
    return feito


def _paginas(client: httpx.Client, qids: list[str]) -> dict[str, dict]:
    """Player -> the titles of the two articles and how many Wikipedias have one."""
    params = {"action": "wbgetentities", "ids": "|".join(qids), "props": "sitelinks"}
    achadas = {}
    for qid, item in mediawiki.api(client, mediawiki.WIKIDATA, params)["entities"].items():
        sites = item.get("sitelinks", {})
        wikis = [s for s in sites if s.endswith("wiki") and s not in ptwiki.NOT_WIKIPEDIAS]
        titulos = {s: sites[f"{s}wiki"]["title"] for s in ("pt", "en") if f"{s}wiki" in sites}
        achadas[qid] = {**titulos, "wikis": len(wikis)}
    return achadas


def _quadros(client: httpx.Client, titulos: list[str]) -> dict[str, dict]:
    paginas = ptwiki.fetch_pages(client, titulos)
    for titulo in titulos:  # an answer too big leaves pages out: ask for them alone
        if titulo not in paginas:
            paginas |= ptwiki.fetch_pages(client, [titulo])
    return {titulo: quadro(pagina["text"]) for titulo, pagina in paginas.items()}


def _expandidos(client: httpx.Client, textos: list[str]) -> dict[str, str]:
    return dict(zip(textos, ptwiki.expand_many(client, textos), strict=True))


def _ingles(client: httpx.Client, titulos: list[str]) -> dict[str, list]:
    textos = mediawiki.wikitexts(client, titulos)
    return {t: [(s.start, s.end, s.target) for s in parse_career(x)] for t, x in textos.items()}


def _no_ingles(client: httpx.Client, links: list[str]) -> dict[str, str]:
    ids = mediawiki.page_qids(client, [link.removeprefix(":en:") for link in links])
    return {f":en:{titulo}": qid for titulo, qid in ids.items()}


def _visitas(client: httpx.Client, titulos: list[str]) -> dict[str, int]:
    """Article -> its views on the Portuguese Wikipedia in the last 60 days."""
    params = {"action": "query", "prop": "pageviews", "titles": "|".join(titulos)}
    visitas: dict[str, int] = {}
    while True:
        resposta = mediawiki.api(client, ptwiki.API, params)
        for pagina in resposta["query"]["pages"]:
            if dias := pagina.get("pageviews"):
                visitas[pagina["title"]] = sum(v or 0 for v in dias.values())
        if "continue" not in resposta:
            return visitas
        params |= resposta["continue"]


def _brasileiras(client: httpx.Client, _: list[str]) -> dict[str, list[str]]:
    futebolistas = "Q6581072 haswbstatement:P106=Q937857 haswbstatement:P27=Q155"
    return {"brasileiras": mediawiki.with_statement(client, "P21", futebolistas)}


def _vinculos(client: httpx.Client, qids: list[str]) -> dict[str, list]:
    """Player -> [club id, first year, last year] of every "member of sports team" in Wikidata."""

    def ano(vinculo: dict, prop: str) -> int | None:
        datas = [
            q["datavalue"] for q in vinculo.get("qualifiers", {}).get(prop, []) if "datavalue" in q
        ]
        return int(datas[0]["value"]["time"][1:5]) if datas else None

    achados = {}
    for qid, item in mediawiki.entities(client, qids, "claims").items():
        vinculos = [v for v in item.get("claims", {}).get("P54", []) if v["rank"] != "deprecated"]
        achados[qid] = [
            [v["mainsnak"]["datavalue"]["value"]["id"], ano(v, "P580"), ano(v, "P582")]
            for v in vinculos
            if "datavalue" in v["mainsnak"]
        ]
    return achados


def referencia(
    client: httpx.Client | None, conhecidos: dict[str, str], fixes: dict[str, dict]
) -> dict[str, dict]:
    """The careers Wikidata gives to `conhecidos`: a source `linha.json` does not use."""

    def de(funcao: Callable[[httpx.Client, list[str]], dict]) -> Callable | None:
        return (lambda lote: funcao(client, lote)) if client else None

    vinculos = passo("vinculos", conhecidos, 50, de(_vinculos))
    clubes = {v[0] for q in conhecidos for v in vinculos.get(q) or []}
    rotulos = passo("rotulos", clubes, 50, de(mediawiki.labels))
    info = {q: {"label": rotulo or ""} for q, rotulo in rotulos.items()}
    ids = ids_de_clubes({q: q for q in clubes}, info, fixes)
    return {
        qid: {
            "nome": nome,
            "clubes": [
                [ids[c], inicio or fim, fim or inicio, rotulos[c]]
                for c, inicio, fim in vinculos.get(qid) or []
                if c in ids and (inicio or fim)
            ],
        }
        for qid, nome in conhecidos.items()
    }


def baixar(client: httpx.Client | None) -> dict[str, dict]:
    """Every step in order; without a client, only what the cache has."""

    def de(funcao: Callable[[httpx.Client, list[str]], dict]) -> Callable | None:
        return (lambda lote: funcao(client, lote)) if client else None

    paginas = passo("paginas", nomes(), 50, de(_paginas))
    pt = [p["pt"] for p in paginas.values() if p and "pt" in p]
    en = [p["en"] for p in paginas.values() if p and "en" in p]
    quadros = passo("quadros", pt, 25, de(_quadros))
    colunas_ = {c[1] for q in quadros.values() if q and (c := colunas(q))}
    expandidos = passo("expandidos", colunas_, 25, de(_expandidos))
    ingles = passo("ingles", en, 50, de(_ingles))
    links = {t for texto in expandidos.values() for t in ptwiki.shown_names(texto or "")}
    clubes_pt = passo("clubes_pt", links, 50, de(ptwiki.page_ids))
    links = {alvo for stints in ingles.values() for _, _, alvo in stints or []}
    clubes_en = passo("clubes_en", links, 50, de(mediawiki.page_qids))
    # Each article links some clubs through the other Wikipedia: "[[:en:Tecos F.C.]]" and
    # "{{ill|Grêmio Atlético Guarany|pt}}".
    de_fora = [t for t, q in clubes_pt.items() if not q and t.startswith(":en:")]
    cruzados = passo("clubes_pt_no_en", de_fora, 50, de(_no_ingles))
    clubes_pt |= {t: q for t, q in cruzados.items() if q}
    de_fora = [t for t, q in clubes_en.items() if not q and NOME_DE_CLUBE.search(t)]
    de_fora = [t for t in de_fora if not mediawiki.INVALID_TITLE.search(t)]
    cruzados = passo("clubes_en_no_pt", de_fora, 50, de(ptwiki.page_ids))
    clubes_en |= {t: q for t, q in cruzados.items() if q}
    clubes = {q for q in [*clubes_pt.values(), *clubes_en.values()] if q}
    return {
        "paginas": paginas,
        "quadros": quadros,
        "expandidos": expandidos,
        "ingles": ingles,
        "clubes_pt": clubes_pt,
        "clubes_en": clubes_en,
        "info": passo("info", clubes, 50, de(ptwiki.club_info)),
        "visitas": passo("visitas", pt, 50, de(_visitas)),
        "mulheres": passo("mulheres", ["brasileiras"], 1, de(_brasileiras)),
    }


def _json(dados: Dados) -> str:
    """The data with one player per line: small, and a diff shows who changed."""

    def linha(valor: object) -> str:
        return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))

    jogadores = [f"{linha(q)}:{linha(j.model_dump())}" for q, j in dados.jogadores.items()]
    corpo = ",\n".join(jogadores)
    inicio = f'{{"clubes":{linha(dados.clubes)},\n"so_resposta":{linha(dados.so_resposta)},\n'
    return f'{inicio}"jogadores":{{\n{corpo}\n}}}}\n'


def main() -> None:
    fixes = load_fixes() | load_fixes(CLUBES)
    with httpx.Client(headers=HEADERS, timeout=120) as aberto:
        client = None if "--cache" in sys.argv else aberto
        bruto = baixar(client)
        ano = date.fromtimestamp((CACHE / "quadros.json").stat().st_mtime).year  # of the download
        # The articles link women to the men's club: they would "play with" who they never met.
        fora = {FALCAO_DO_FUTSAL, *(bruto["mulheres"].get("brasileiras") or [])}
        todos = {qid: nome for qid, nome in nomes().items() if qid not in fora}
        dados = montar(todos, bruto, fixes, ano)
        dados.jogadores["danilo-menezes"] = DANILO_MENEZES
        dados.so_resposta = [
            q for q in _craques() if bruto["paginas"][q]["wikis"] < WIKIS_DE_INICIO
        ]
        DADOS.write_text(_json(dados), encoding="utf-8")
        print(f"{len(dados.jogadores)} de {len(todos)} jogadores, {len(dados.clubes)} clubes")
        # Ranked among everyone, so a famous player without a career counts as a miss.
        ordem = sorted(todos, key=lambda q: (-fama(bruto["paginas"][q], bruto["visitas"]), q))
        famosos = {q: todos[q] for q in ordem[:CONHECIDOS]}
        linhas = [
            f"{json.dumps(q)}:{json.dumps(r, ensure_ascii=False)}"
            for q, r in referencia(client, famosos, fixes).items()
        ]
    REFERENCIA.write_text("{\n" + ",\n".join(linhas) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
