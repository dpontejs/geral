"""Who is on sale and who plays: the room's deck, the opening reserves and the signings.

The deck, the abilities and the chemistry are the Figurinha's; a room only shifts each card's
strength a little (its form), so nobody learns the numbers by heart.
"""

from random import Random

from geral.games.figurinha.forca_do_time import entrosados, setores
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Carta

FASE = 7  # a card's strength in a room is the deck's ± this
TETO_RESERVA = 66  # the opening five are current players up to this strength
VAGAS = ("GOL", "DEF", "MEI", "ATA", "ATA")
VENDAS_MINIMO, VENDAS_MAXIMO = 4, 5  # five: eight people finish within 15 min (test_duracao)
CHANCE_LENDA = 0.25
TENTATIVAS = 200
# The match's engine gives a goalkeeper's points six times a forward's. Here each position is sold
# apart, so its distance from an average player is scaled: ten points win ~5% more matches in any
# of them (test_cada_posicao_vale_parecido).
MEDIA = 74
PESO = {"GOL": 0.4, "DEF": 1.6, "MEI": 1.3, "ATA": 3.0}
# What an extra chance is worth in points of strength, by simulation against the same scale.
LANCE_EXTRA = {
    "penalti": 28,
    "sempre": 18,
    "segundo_tempo": 18,
    "entrosado": 18,
    "falta": 11,
    "perdendo": 10,
}
DEFENDE_PENALTI = 10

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


def para_a_partida(baralho: Baralho) -> Baralho:
    """The deck as the match reads it (`simular`), each position with its weight."""
    cartas = [
        c.model_copy(update={"forca": max(1, round(MEDIA + (c.forca - MEDIA) * PESO[vaga_de(c)]))})
        for c in baralho.cartas
    ]
    return baralho.model_copy(update={"cartas": cartas})


def bonus(carta: Carta) -> int:
    """An ability that only shows in the match (an extra chance, a penalty saved), in points."""
    h = carta.habilidade
    if h is None:
        return 0
    if h.efeito == "lance_extra":
        return LANCE_EXTRA[h.gatilho] * h.valor
    return DEFENDE_PENALTI * h.valor if h.efeito == "defende_penalti" else 0


def reservas(baralho: Baralho, usadas: set[str], rng: Random) -> Time:
    """Five weak players of five clubs, or two of one when they run short (three would start with
    chemistry), none in `usadas`. Draw them
    from the deck before the room's form, or a lucky form would leave too few."""
    fracas = [
        c
        for c in baralho.cartas
        if c.epoca == "atual" and c.forca <= TETO_RESERVA and c.id not in usadas
    ]
    time: list[Carta] = []
    for tentativa in range(2 * TENTATIVAS):
        por_clube = 1 if tentativa < TENTATIVAS else 2
        time = []
        for vaga in VAGAS:
            opcoes = [
                c
                for c in fracas
                if vaga_de(c) == vaga
                and c not in time
                and sum(t.clube == c.clube for t in time) < por_clube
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
    cartas = {c.id: c for c in baralho.cartas}
    juntos = entrosados(time, baralho)
    extras = sum(
        bonus(c)
        for c in (cartas[e.carta] for e in time if e)
        if c.habilidade and (c.habilidade.gatilho != "entrosado" or c.clube in juntos)
    )
    return s.goleiro + s.defesa + s.meio + s.ataque + extras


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
