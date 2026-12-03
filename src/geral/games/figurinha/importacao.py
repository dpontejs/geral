"""Pure steps of the Figurinha import: the CBF starters and the deck.

`scripts/import_figurinha.py` downloads the CBF rounds and calls these; nothing here touches the
network. A CBF game is the API's dict: `mandante`/`visitante`, each with `id` and `atletas`.
"""

import re
from typing import NamedTuple

from geral.games.craque import normalize

NUMERO = re.compile(r"^\s*\d+\s*-\s*")


class Titular(NamedTuple):
    nome: str
    goleiro: bool
    jogos: int


def apelido(texto: str) -> str:
    """'09 - Wallyson ' -> 'Wallyson': the CBF prefixes the shirt number."""
    return NUMERO.sub("", texto).strip()


def titulares(jogos: list[dict], clube_cbf_id: str) -> dict[str, Titular]:
    """Who started for the club, by normalized name, with how many starts."""
    contagem: dict[str, Titular] = {}
    for jogo in jogos:
        for lado in ("mandante", "visitante"):
            time = jogo.get(lado) or {}
            if str(time.get("id")) != clube_cbf_id:
                continue
            for atleta in time.get("atletas") or []:
                if atleta.get("entrou_jogando") != "true":
                    continue
                nome = apelido(atleta.get("apelido") or atleta.get("nome") or "")
                if not nome:
                    continue
                chave = normalize(nome)
                antes = contagem.get(chave)
                goleiro = atleta.get("goleiro") == "true" or (antes is not None and antes.goleiro)
                contagem[chave] = Titular(nome, goleiro, (antes.jogos if antes else 0) + 1)
    return contagem
