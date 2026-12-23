"""Who is on sale and who plays: the room's deck, the opening reserves and the signings.

The deck, the abilities and the chemistry are the Figurinha's; a room only shifts each card's
strength a little (its form), so nobody learns the numbers by heart.
"""

from random import Random

from geral.games.figurinha.forca_do_time import setores
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Carta

FASE = 7  # a card's strength in a room is the deck's ± this
TETO_RESERVA = 66  # the opening five are current players up to this strength
VAGAS = ("GOL", "DEF", "MEI", "ATA", "ATA")
VENDAS_MINIMO, VENDAS_MAXIMO = 4, 5  # five: eight people finish within 15 min (test_duracao)
CHANCE_LENDA = 0.25
TENTATIVAS = 200

type Time = list[Escalado | None]


def vaga_de(carta: Carta) -> str:
    return "DEF" if carta.posicao in ("ZAG", "LAT") else carta.posicao


def baralho_da_sala(baralho: Baralho, semente: str) -> Baralho:
    rng = Random(f"{semente}:fase")
    cartas = [
        c.model_copy(update={"forca": min(99, max(1, c.forca + rng.randint(-FASE, FASE)))})
        for c in baralho.cartas
    ]
    return baralho.model_copy(update={"cartas": cartas})


def reservas(baralho: Baralho, usadas: set[str], rng: Random) -> Time:
    """Five weak players of five clubs (nobody starts with chemistry), none in `usadas`. Draw them
    from the deck before the room's form, or a lucky form would leave too few."""
    fracas = [
        c
        for c in baralho.cartas
        if c.epoca == "atual" and c.forca <= TETO_RESERVA and c.id not in usadas
    ]
    time: list[Carta] = []
    for tentativa in range(TENTATIVAS + 1):
        time = []
        for vaga in VAGAS:
            opcoes = [
                c
                for c in fracas
                if vaga_de(c) == vaga
                and c not in time
                and (tentativa == TENTATIVAS or c.clube not in {t.clube for t in time})
            ]
            if not opcoes:
                break
            time.append(rng.choice(opcoes))
        if len(time) == len(VAGAS):
            break
    return [Escalado(carta=c.id) for c in time]


def vendas_da_rodada(baralho: Baralho, usadas: set[str], vivos: int, rng: Random) -> list[str]:
    """One sale per player alive, from four to five; every four bring a defender, a midfielder, a
    forward and a goalkeeper or a second forward."""
    quantas = min(VENDAS_MAXIMO, max(VENDAS_MINIMO, vivos))
    vagas: list[str] = []
    while len(vagas) < quantas:
        bloco = ["DEF", "MEI", "ATA", rng.choice(["GOL", "ATA"])]
        rng.shuffle(bloco)
        vagas += bloco
    vendas: list[str] = []
    for vaga in vagas[:quantas]:
        livres = [
            c
            for c in baralho.cartas
            if vaga_de(c) == vaga and c.id not in usadas and c.id not in vendas
        ]
        epoca = "lenda" if rng.random() < CHANCE_LENDA else "atual"
        vendas.append(rng.choice([c for c in livres if c.epoca == epoca] or livres).id)
    return vendas


def forca_total(time: Time, baralho: Baralho) -> float:
    s = setores(time, [None] * len(VAGAS), baralho)
    return s.goleiro + s.defesa + s.meio + s.ataque


def contratar(time: Time, carta: Carta, baralho: Baralho) -> tuple[Time, bool]:
    """The team with the card where it helps most, and whether it got in at all."""
    melhor, forca = time, forca_total(time, baralho)
    for i, vaga in enumerate(VAGAS):
        if vaga != vaga_de(carta):
            continue
        novo = [*time[:i], Escalado(carta=carta.id), *time[i + 1 :]]
        if (total := forca_total(novo, baralho)) > forca:
            melhor, forca = novo, total
    return melhor, melhor is not time
