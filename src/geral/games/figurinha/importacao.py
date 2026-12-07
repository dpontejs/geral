"""Pure steps of the Figurinha import: the CBF starters and the deck.

`scripts/import_figurinha.py` downloads the CBF rounds and calls these; nothing here touches the
network. A CBF game is the API's dict: `mandante`/`visitante`, each with `id` and `atletas`.
"""

import hashlib
import json
import re
from collections import Counter
from typing import NamedTuple

from geral.games.craque import normalize
from geral.games.figurinha.forca import BASE_DO_CLUBE, forca_atual
from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.setea0.forca import percentis
from geral.games.setea0.modelos import Dados, Jogador, Posicao

NUMERO = re.compile(r"^\s*\d+\s*-\s*|\s*-\s*\d+\s*$")  # "08 - Fulano - 16"
# The classic Brazilian numbers of a starting eleven: a guess to review, not a fact.
CAMISAS: dict[int, Posicao] = {1: "GOL", 2: "LAT", 6: "LAT", 3: "ZAG", 4: "ZAG", 5: "MEI", 8: "MEI",
                               10: "MEI", 7: "ATA", 9: "ATA", 11: "ATA"}  # fmt: skip


class Titular(NamedTuple):
    nome: str
    goleiro: bool
    jogos: int
    camisa: int | None  # the number worn most often as a starter


def apelido(texto: str) -> str:
    """'09 - Wallyson ' -> 'Wallyson': the CBF prefixes the shirt number (sometimes suffixes
    another); an all-caps name is title-cased."""
    nome = NUMERO.sub("", texto).strip()
    return nome.title() if nome.isupper() else nome


def posicao_pela_camisa(camisa: int | None) -> Posicao | None:
    return CAMISAS.get(camisa) if camisa is not None else None


def titulares(jogos: list[dict], clube_cbf_id: str) -> dict[str, Titular]:
    """Who started for the club, by normalized name, with how many starts."""
    contagem: dict[str, tuple[str, bool, int]] = {}
    camisas: dict[str, Counter[int]] = {}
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
                _, goleiro, jogos_ = contagem.get(chave, (nome, False, 0))
                contagem[chave] = (nome, goleiro or atleta.get("goleiro") == "true", jogos_ + 1)
                numero = str(atleta.get("numero_camisa") or "")
                if numero.isdigit():
                    camisas.setdefault(chave, Counter())[int(numero)] += 1
    return {
        chave: Titular(nome, goleiro, jogos_, _mais_usada(camisas.get(chave)))
        for chave, (nome, goleiro, jogos_) in contagem.items()
    }


def _mais_usada(numeros: Counter[int] | None) -> int | None:
    return numeros.most_common(1)[0][0] if numeros else None


MIN_TITULAR = 3  # CBF starts for a current ABC/CSA player to become a sticker
ANOS_ATUAIS = 3  # a spell ending in `ano - 3` or later is current (2023 for 2026)


def _nomes(nome: str) -> tuple[str, str | None]:
    """The short name and, for 'Edson (Edson Felipe da Cruz)', the full one in parentheses."""
    curto, _, resto = nome.partition(" (")
    return normalize(curto), normalize(resto.rstrip(")")) if resto else None


def _casar(chave: str, jogadores: list[Jogador]) -> Jogador | None:
    """The 7a0 player the CBF name `chave` is: same short name, or the start of the full one
    ("EDSON FELIPE" in "EDSON FELIPE DA CRUZ"); among namesakes, the latest spell."""
    candidatos = []
    for jogador in jogadores:
        curto, completo = _nomes(jogador.nome)
        if chave == curto or (completo and (completo + " ").startswith(chave + " ")):
            candidatos.append(jogador)
    return max(candidatos, key=_fim, default=None)


def _fim(jogador: Jogador) -> int:
    return max((f for _, f in jogador.passagens), default=0)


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
    # One sticker per player: whoever played for two of the clubs goes to the latest spell.
    dono: dict[str, tuple[int, str]] = {}
    for slug in BASE_DO_CLUBE:
        clube = setea0.clubes.get(slug)
        for jogador in clube.jogadores if clube else []:
            fim = _fim(jogador)
            if fim > dono.get(jogador.id, (-1, ""))[0]:
                dono[jogador.id] = (fim, slug)
    for slug in BASE_DO_CLUBE:
        clube = setea0.clubes.get(slug)
        jogadores = [
            j
            for j in (clube.jogadores if clube else [])
            if j.id not in lenda_ids and dono[j.id][1] == slug
        ]
        do_cbf = {k: t for k, t in cbf.get(slug, {}).items() if t.jogos >= MIN_TITULAR}
        recentes: dict[str, int] = {}  # id -> peso
        for jogador in jogadores:
            fim = _fim(jogador)
            if fim >= ano - ANOS_ATUAIS:
                recentes[jogador.id] = 2 if fim >= ano - 1 else 1
        for chave in list(do_cbf):
            casado = _casar(chave, jogadores)
            if casado is not None:
                recentes[casado.id] = 2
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
