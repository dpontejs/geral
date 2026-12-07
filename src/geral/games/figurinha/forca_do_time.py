"""A team's strength by sector, before the match: goalkeeper, defence, midfield and attack.

Slot 0 is the goal; the others count in their card's sector. Chemistry (3+ of a club, or 3+
legends) and the always-on abilities are added here; the moment abilities (losing, second half,
free kick, penalty) are the match's (`partida.py`).
"""

from pydantic import BaseModel

from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Carta

ESTRELA = 8  # strength per star above the first
ENTROSAMENTO = 4  # to each card of a club with 3+ on the pitch, and to each of 3+ legends
FORA_DE_POSICAO = 0.5  # an outfield player in goal, or a goalkeeper outfield
ANULA = 2  # anula_atacante takes valor × ANULA from the other attack
SETOR = {"ZAG": "defesa", "LAT": "defesa", "MEI": "meio", "ATA": "ataque", "GOL": "defesa"}


class Setores(BaseModel):
    goleiro: float
    defesa: float
    meio: float
    ataque: float
    ativas: list[str]  # cards whose ability is on before the match
    entrosamento: dict[str, float] = {}  # how much of each sector is chemistry (the page's bars)


def _em_campo(time: list[Escalado | None], baralho: Baralho) -> list[tuple[int, Carta, int]]:
    cartas = {c.id: c for c in baralho.cartas}
    return [(i, cartas[e.carta], e.estrelas) for i, e in enumerate(time) if e is not None]


def entrosados(time: list[Escalado | None], baralho: Baralho) -> set[str]:
    """The clubs with 3+ cards on the pitch."""
    clubes = [carta.clube for _, carta, _ in _em_campo(time, baralho)]
    return {clube for clube in clubes if clubes.count(clube) >= 3}


def _fixa(carta: Carta, clubes: set[str]) -> bool:
    h = carta.habilidade
    return h is not None and (
        h.gatilho == "sempre" or (h.gatilho == "entrosado" and carta.clube in clubes)
    )


def setores(
    time: list[Escalado | None], adversario: list[Escalado | None], baralho: Baralho
) -> Setores:
    campo = _em_campo(time, baralho)
    clubes = entrosados(time, baralho)
    lendas = sum(carta.epoca == "lenda" for _, carta, _ in campo) >= 3
    soma = {"goleiro": 0.0, "defesa": 0.0, "meio": 0.0, "ataque": 0.0}
    quimica = dict.fromkeys(soma, 0.0)
    ativas: list[str] = []

    def setor_de(vaga: int, carta: Carta) -> str:
        return "goleiro" if vaga == 0 else SETOR[carta.posicao]

    for vaga, carta, estrelas in campo:
        valor = min(99, carta.forca + ESTRELA * (estrelas - 1))
        if (vaga == 0) != (carta.posicao == "GOL"):
            valor *= FORA_DE_POSICAO
        extra = ENTROSAMENTO * ((carta.clube in clubes) + (lendas and carta.epoca == "lenda"))
        soma[setor_de(vaga, carta)] += valor + extra
        quimica[setor_de(vaga, carta)] += extra
    for vaga, carta, _ in campo:
        if not _fixa(carta, clubes):
            continue
        h = carta.habilidade
        assert h is not None
        if h.efeito in ("ataque", "meio", "defesa"):
            soma[h.efeito] += h.valor
        elif h.efeito == "contagia":
            for outra_vaga, outra, _ in campo:
                if outra.clube == carta.clube and outra_vaga != vaga:
                    soma[setor_de(outra_vaga, outra)] += h.valor
        elif h.efeito != "anula_atacante":
            continue
        ativas.append(carta.id)
    deles = _em_campo(adversario, baralho)
    clubes_deles = entrosados(adversario, baralho)
    for _, carta, _ in deles:
        h = carta.habilidade
        if _fixa(carta, clubes_deles) and h is not None and h.efeito == "anula_atacante":
            soma["ataque"] = max(0.0, soma["ataque"] - ANULA * h.valor)
    return Setores(**soma, ativas=ativas, entrosamento=quimica)
