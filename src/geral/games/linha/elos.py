"""The rules of the Linha de Passe: who links to whom, and what a line still accepts.

Two players link when they were at the same club in the same year. Everything here is pure: the
clock, the lives and the idols belong to the room.
"""

import random
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from geral.games.linha import dados
from geral.games.onde_jogou import normalize

LIMITE = 3  # times a club may be used in one line
FAMOSOS = 300  # a line starts from one of the best known
MIN_RESPOSTAS = 20  # and from one with this many answers
DEPOIS_DE = 1985

type Motivo = Literal["desconhecido", "repetido", "sem_elo", "esgotado", "proibido"]


class RespostaInvalida(ValueError):
    def __init__(self, motivo: Motivo) -> None:
        super().__init__(motivo)
        self.motivo = motivo


class Elo(BaseModel):
    clube: str  # Wikidata id
    ano: int | None  # None: the rival took it by the VAR, the data has no year


class Linha(BaseModel):
    jogadores: list[str]  # everyone who appeared; the last one is the one to answer
    elos: list[Elo] = []  # one per answer
    proibido: str | None = None  # club the paredão closed for the next answer

    @property
    def atual(self) -> str:
        return self.jogadores[-1]


def elos(a: str, b: str) -> list[Elo]:
    """The clubs where both were in the same year, each with the first year in common."""
    jogadores = dados.carregar().jogadores
    comuns: dict[str, int] = {}
    for clube, inicio, fim in jogadores[a].passagens:
        for outro, inicio2, fim2 in jogadores[b].passagens:
            if clube == outro and inicio <= fim2 and inicio2 <= fim:
                ano = max(inicio, inicio2)
                comuns[clube] = min(ano, comuns.get(clube, ano))
    return [Elo(clube=clube, ano=ano) for clube, ano in comuns.items()]


def _livres(linha: Linha, achados: list[Elo]) -> list[Elo]:
    """The links the line still accepts, the least used club first."""
    usos = Counter(e.clube for e in linha.elos)
    livres = [e for e in achados if usos[e.clube] < LIMITE and e.clube != linha.proibido]
    return sorted(livres, key=lambda e: usos[e.clube])


def respostas(linha: Linha) -> list[str]:
    """Everyone who may answer now, the best known first."""
    d = dados.carregar()
    usos = Counter(e.clube for e in linha.elos)
    achados: set[int] = set()
    for clube, inicio, fim in d.jogadores[linha.atual].passagens:
        if usos[clube] < LIMITE and clube != linha.proibido:
            anos = d.por_ano[clube]
            achados.update(*(anos[ano] for ano in range(inicio, fim + 1)))
    fora = set(linha.jogadores)
    return [j for n in sorted(achados) if (j := d.ordem[n]) not in fora]


def responder(linha: Linha, jogador: str) -> Linha:
    if jogador not in dados.carregar().jogadores:
        raise RespostaInvalida("desconhecido")
    if jogador in linha.jogadores:
        raise RespostaInvalida("repetido")
    achados = elos(linha.atual, jogador)
    if not achados:
        raise RespostaInvalida("sem_elo")
    livres = _livres(linha, achados)
    if not livres:
        so_proibido = any(e.clube == linha.proibido for e in achados)
        raise RespostaInvalida("proibido" if so_proibido else "esgotado")
    return Linha(jogadores=[*linha.jogadores, jogador], elos=[*linha.elos, livres[0]])


def pelo_var(linha: Linha, jogador: str, clube: str) -> Linha:
    """The line with an answer the data does not have, at the club its author says."""
    elo = Elo(clube=clube, ano=None)
    if not _livres(linha, [elo]):
        raise RespostaInvalida("proibido" if clube == linha.proibido else "esgotado")
    return Linha(jogadores=[*linha.jogadores, jogador], elos=[*linha.elos, elo])


def nova_linha(rng: random.Random) -> Linha:
    """A line starting from a famous player with a stay after 1985 and many answers."""
    d = dados.carregar()
    famosos = d.ordem[:FAMOSOS]
    rng.shuffle(famosos)
    for jogador in famosos:
        if jogador in d.so_resposta or d.jogadores[jogador].anos[1] <= DEPOIS_DE:
            continue
        linha = Linha(jogadores=[jogador])
        if len(respostas(linha)) >= MIN_RESPOSTAS:
            return linha
    raise ValueError("nenhum jogador famoso com respostas bastantes")


def buscar(texto: str, limite: int = 7) -> list[str]:
    """Players by name: with the text as whole words ("Lionel Messi" before "Messias"), starting
    with it, the rest; in each, the best known first (Pernambucano before the other Juninhos)."""
    procurado = normalize(texto)
    if not procurado:
        return []
    nomes = {j: normalize(d.nome) for j, d in dados.carregar().jogadores.items()}
    achados = [j for j, nome in nomes.items() if procurado in nome]

    def ordem(jogador: str) -> int:
        nome = nomes[jogador]
        if f" {procurado} " in f" {nome} ":
            return 0
        return 1 if nome.startswith(procurado) else 2

    return sorted(achados, key=ordem)[:limite]
