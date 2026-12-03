"""Pure steps of the Figurinha import: the CBF starters and the deck.

`scripts/import_figurinha.py` downloads the CBF rounds and calls these; nothing here touches the
network. A CBF game is the API's dict: `mandante`/`visitante`, each with `id` and `atletas`.
"""

import hashlib
import json
import re
from typing import NamedTuple

from geral.games.craque import normalize
from geral.games.figurinha.forca import BASE_DO_CLUBE, forca_atual
from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.setea0.forca import percentis
from geral.games.setea0.modelos import Dados, Posicao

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


MIN_TITULAR = 3  # CBF starts for a current ABC/CSA player to become a sticker
ANOS_ATUAIS = 3  # a spell ending in `ano - 3` or later is current (2023 for 2026)


def _chave(nome: str) -> str:
    """'Edson (Edson Felipe da Cruz)' -> 'EDSON': the name the CBF would print."""
    return normalize(nome.split(" (")[0])


def montar(
    setea0: Dados,
    lendas: list[dict],
    habilidades: dict[str, dict],
    cbf: dict[str, dict[str, Titular]],
    posicoes: dict[str, dict[str, Posicao]],
    ano: int,
) -> tuple[Baralho, list[str]]:
    """The deck and the pending notes ("csa: Fulano (5 jogos) sem posição").

    Legends come from `lendas`; the current players are the 7a0's with a recent spell plus the
    CBF starters, matched to a 7a0 player of the club by name (then they are current even when
    the wiki spell is stale). Who has no position is left out and reported.
    """
    lenda_ids = {lenda["id"] for lenda in lendas}
    cartas = [
        Carta(**lenda, epoca="lenda", peso=1, habilidade=habilidades.get(lenda["id"]))
        for lenda in lendas
    ]
    pendentes: list[str] = []
    for slug in BASE_DO_CLUBE:
        clube = setea0.clubes.get(slug)
        jogadores = [j for j in (clube.jogadores if clube else []) if j.id not in lenda_ids]
        do_cbf = {k: t for k, t in cbf.get(slug, {}).items() if t.jogos >= MIN_TITULAR}
        por_nome = {_chave(j.nome): j for j in jogadores}
        recentes: dict[str, int] = {}  # id -> peso
        for jogador in jogadores:
            fim = max((f for _, f in jogador.passagens), default=0)
            if fim >= ano - ANOS_ATUAIS:
                recentes[jogador.id] = 2 if fim >= ano - 1 else 1
        for chave in list(do_cbf):
            if chave in por_nome:
                recentes[por_nome[chave].id] = 2
                del do_cbf[chave]
        atuais = [j for j in jogadores if j.id in recentes]
        for jogador, p in zip(atuais, percentis([j.forca for j in atuais]), strict=True):
            cartas.append(
                Carta(
                    id=jogador.id,
                    nome=jogador.nome,
                    clube=slug,
                    posicao=jogador.posicoes[0],
                    epoca="atual",
                    forca=forca_atual(slug, p),
                    peso=recentes[jogador.id],
                    habilidade=habilidades.get(jogador.id),
                )
            )
        titulares_ = sorted(do_cbf.items())
        jogos = [t.jogos for _, t in titulares_]
        for (chave, titular), p in zip(titulares_, percentis(jogos), strict=True):
            posicao = "GOL" if titular.goleiro else posicoes.get(slug, {}).get(chave)
            if not posicao:
                pendentes.append(f"{slug}: {titular.nome} ({titular.jogos} jogos) sem posição")
                continue
            cartas.append(
                Carta(
                    id=f"cbf:{slug}:{chave}",
                    nome=titular.nome,
                    clube=slug,
                    posicao=posicao,
                    epoca="atual",
                    forca=forca_atual(slug, p),
                    peso=2,
                )
            )
    sem_carta = sorted(set(habilidades) - {c.id for c in cartas})
    if sem_carta:
        raise ValueError(f"habilidade sem carta: {', '.join(sem_carta)}")
    conteudo = json.dumps([c.model_dump() for c in cartas], sort_keys=True, ensure_ascii=False)
    versao = hashlib.sha256(conteudo.encode()).hexdigest()[:12]
    return Baralho(versao=versao, cartas=cartas), pendentes
