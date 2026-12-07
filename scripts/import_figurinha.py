"""Build `figurinha.json`, the Figurinha deck, from the 7a0 squads, the legends and the CBF.

The legends and abilities are hand-written (`lendas.toml`, `habilidades.toml`); the current
players are the 7a0's with a recent spell plus the ABC and CSA starters in the CBF line-ups of
Série C and Série D, 2025 and 2026. A starter whose position is unknown goes in `posicoes.toml`
to be filled by hand (an empty position is still pending).

Usage:
  uv run python scripts/import_figurinha.py             # download the CBF, write the json, report
  uv run python scripts/import_figurinha.py --cache     # rebuild from the last download
  uv run python scripts/import_figurinha.py --sugerir   # also append the pending to posicoes.toml
"""

import json
import sys
import tomllib
from datetime import date
from pathlib import Path

import httpx

from geral.games.figurinha import dados
from geral.games.figurinha.importacao import Titular, montar, posicao_pela_camisa, titulares
from geral.games.setea0 import dados as setea0
from geral.stats.cbf import CBF_GAMES_URL, CBF_PAGE_URL, COMPETITION, PHASE

CACHE = Path.home() / ".cache" / "geral" / "figurinha-cbf.json"
POSICOES = dados.HERE / "posicoes.toml"
CLUBES_CBF = {"abc": "20042", "csa": "20045"}
SERIES = ("campeonato-brasileiro/serie-c", "campeonato-brasileiro/serie-d")
ANOS = (2025, 2026)
CABECALHO = """# Figurinha: posição dos titulares de ABC e CSA na CBF, que só diz quem é goleiro.
# Chave = nome normalizado. Sugeridas por `import_figurinha.py --sugerir` pelo número da camisa
# mais usada (palpite): a revisão é humana. "" = ainda pendente (fica fora do baralho)."""


def baixar() -> list[dict]:
    """Every game of Série C and D in ANOS with one of our clubs in it (line-ups included)."""
    nossos = set(CLUBES_CBF.values())
    jogos: list[dict] = []
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=60) as client:
        for serie in SERIES:
            for ano in ANOS:
                pagina = client.get(CBF_PAGE_URL.format(path=serie, year=ano)).text
                competicao = COMPETITION.search(pagina)
                if competicao is None:
                    print(f"{serie} {ano}: sem competição na página")
                    continue
                for fase, rodadas in sorted(
                    {int(f): int(n) for f, n in PHASE.findall(pagina)}.items()
                ):
                    for n in range(1, rodadas + 1):
                        url = CBF_GAMES_URL.format(
                            competition=competicao.group(1), round=n, phase=fase
                        )
                        resposta = client.get(url)
                        if resposta.status_code != 200:
                            continue
                        for grupo in resposta.json().get("jogos") or []:
                            for jogo in grupo.get("jogo") or []:
                                lados = {jogo["mandante"]["id"], jogo["visitante"]["id"]}
                                if lados & nossos:
                                    jogos.append(jogo)
                print(f"{serie} {ano}: {len(jogos)} jogos nossos até aqui")
    return jogos


def _posicoes() -> dict[str, dict[str, str]]:
    if not POSICOES.exists():
        return {}
    cru = tomllib.loads(POSICOES.read_text(encoding="utf-8"))
    return {slug: {k: p for k, p in nomes.items() if p} for slug, nomes in cru.items()}


def sugerir(cbf: dict[str, dict[str, Titular]], pendentes: list[str]) -> None:
    """Rewrite posicoes.toml with the pending starters added, guessed by the shirt number.

    The guesses are the review: who keeps "" (an unusual number) is still pending.
    """
    cru = tomllib.loads(POSICOES.read_text(encoding="utf-8")) if POSICOES.exists() else {}
    for linha in pendentes:
        slug, resto = linha.split(": ", 1)
        nome = resto.rsplit(" (", 1)[0]
        chave = next(k for k, t in cbf[slug].items() if t.nome == nome)
        cru.setdefault(slug, {})[chave] = posicao_pela_camisa(cbf[slug][chave].camisa) or ""
    linhas = [CABECALHO]
    for slug in sorted(cru):
        linhas.append(f"\n[{slug}]")
        for chave in sorted(cru[slug]):
            titular = cbf.get(slug, {}).get(chave)
            nota = (
                f"  # {titular.nome}, {titular.jogos} jogos, camisa {titular.camisa}"
                if titular
                else ""
            )
            linhas.append(f'"{chave}" = "{cru[slug][chave]}"{nota}')
    POSICOES.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main() -> None:
    if "--cache" in sys.argv and CACHE.exists():
        jogos = json.loads(CACHE.read_text(encoding="utf-8"))
    else:
        jogos = baixar()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(jogos, ensure_ascii=False), encoding="utf-8")
    cbf = {slug: titulares(jogos, cbf_id) for slug, cbf_id in CLUBES_CBF.items()}
    lendas = tomllib.loads((dados.HERE / "lendas.toml").read_text(encoding="utf-8"))["lenda"]
    habilidades = tomllib.loads((dados.HERE / "habilidades.toml").read_text(encoding="utf-8"))
    baralho, pendentes = montar(
        setea0.carregar(), lendas, habilidades, cbf, _posicoes(), date.today().year
    )
    dados.DADOS.write_text(baralho.model_dump_json(indent=1) + "\n", encoding="utf-8")
    por_clube: dict[str, int] = {}
    for carta in baralho.cartas:
        if carta.epoca == "atual":
            por_clube[carta.clube] = por_clube.get(carta.clube, 0) + 1
    print(f"{len(baralho.cartas)} cartas; atuais por clube: {por_clube}")
    for linha in pendentes:
        print("pendente:", linha)
    if "--sugerir" in sys.argv:
        sugerir(cbf, pendentes)


if __name__ == "__main__":
    main()
