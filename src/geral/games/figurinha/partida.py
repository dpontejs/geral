"""The match: a handful of decisive moments, each a goal, a save or the post.

Who gets each moment depends on the midfields; whether it is a goal, on the attack against the
other defence and goalkeeper. The moment abilities (free kick, penalty, second half, losing)
act here; a draw goes to penalties. First calibration (Claude, 2026-12-03): retune the
constants below; `test_figurinha_partida.py` holds the targets (1–4 goals between equals,
≥ 80% for legends over weak current players, ≥ 1.5× conceded with an outfield goalkeeper).
"""

from random import Random
from typing import Literal

from pydantic import BaseModel

from geral.games.figurinha.forca_do_time import Setores, entrosados, setores
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho, Carta

MOMENTOS = 10
RAZAO = 2  # exponent of attack/defence: stronger teams win more often, ties are rarer
MEIO_MINIMO = 30  # a team without midfield still gets some moments
CHANCE_FALTA, CHANCE_PENALTI = 0.15, 0.05
BASE_JOGADA, BASE_FALTA, BASE_PENALTI = 0.22, 0.25, 0.75
GOLEIRO_NEUTRO, GOLEIRO_ESCALA = 115, 30  # (115 − goleiro) / 30: 85 → ×1, 35 → ×2.7
MINIMO, MAXIMO = 0.05, 0.85
FATOR_MINIMO = 0.2  # a goalkeeper past GOLEIRO_NEUTRO (stars, chemistry) still concedes
TRAVE = 0.3  # of the misses
COBRANCAS, MORTE_SUBITA = 5, 10

type Origem = Literal["jogada", "falta", "penalti"]


class Lance(BaseModel):
    minuto: int
    time: Literal[0, 1]  # who attacks
    tipo: Literal["gol", "defesa", "trave"]
    origem: Origem
    autor: str | None
    goleiro: str | None
    habilidade: str | None  # the card whose ability made or changed the moment


class Cobranca(BaseModel):
    time: Literal[0, 1]  # who kicks
    autor: str
    goleiro: str | None
    gol: bool
    habilidade: str | None  # the goalkeeper whose ability saved it


class Partida(BaseModel):
    placar: tuple[int, int]
    lances: list[Lance]
    penaltis: tuple[int, int] | None
    cobrancas: list[Cobranca] | None = None  # the shootout, kick by kick
    vencedor: Literal[0, 1]


class _Momento(BaseModel):
    minuto: int
    time: Literal[0, 1] | None  # None: the midfields decide, at that minute
    origem: Origem
    habilidade: str | None = None
    so_perdendo: bool = False


def _campo(time: list[Escalado | None], cartas: dict[str, Carta]) -> list[tuple[int, Carta]]:
    return [(i, cartas[e.carta]) for i, e in enumerate(time) if e is not None]


def _gatilho_vale(carta: Carta, minuto: int, perdendo: bool, clubes: set[str]) -> bool:
    h = carta.habilidade
    assert h is not None
    return (
        (h.gatilho == "segundo_tempo" and minuto > 45)
        or (h.gatilho == "perdendo" and perdendo)
        or (h.gatilho == "entrosado" and carta.clube in clubes)
        or h.gatilho == "sempre"
    )


def _momentos(
    campos: list[list[tuple[int, Carta]]], s: list[Setores], clubes: list[set[str]], rng: Random
) -> list[_Momento]:
    if not any(campos):
        return []
    momentos = []
    for _ in range(MOMENTOS):
        sorte = rng.random()
        origem: Origem = (
            "penalti"
            if sorte < CHANCE_PENALTI
            else "falta"
            if sorte < CHANCE_PENALTI + CHANCE_FALTA
            else "jogada"
        )
        momentos.append(_Momento(minuto=rng.randint(1, 90), time=None, origem=origem))
    for t in (0, 1):
        for _, carta in campos[t]:
            h = carta.habilidade
            if h is None or h.efeito != "lance_extra":
                continue
            origem = h.gatilho if h.gatilho in ("falta", "penalti") else "jogada"
            if h.gatilho == "entrosado" and carta.clube not in clubes[t]:
                continue
            for _ in range(h.valor):
                minuto = (
                    rng.randint(46, 90)
                    if h.gatilho in ("segundo_tempo", "perdendo")
                    else rng.randint(1, 90)
                )
                momentos.append(
                    _Momento(
                        minuto=minuto,
                        time=t,
                        origem=origem,
                        habilidade=carta.id,
                        so_perdendo=h.gatilho == "perdendo",
                    )
                )
    return sorted(momentos, key=lambda m: m.minuto)


def _bonus(
    campo: list[tuple[int, Carta]],
    setor: str,
    minuto: int,
    placar: list[int],
    lado: int,
    clubes: set[str],
) -> float:
    """What the moment abilities (second half, losing) add to `setor` right now."""
    return sum(
        carta.habilidade.valor
        for _, carta in campo
        if carta.habilidade is not None
        and carta.habilidade.gatilho in ("segundo_tempo", "perdendo")
        and carta.habilidade.efeito == setor
        and _gatilho_vale(carta, minuto, placar[lado] < placar[1 - lado], clubes)
    )


def _autor(campo: list[tuple[int, Carta]], rng: Random) -> str | None:
    linha = [c for vaga, c in campo if vaga != 0]
    for posicoes in (("ATA",), ("MEI",), ("ZAG", "LAT", "GOL")):
        candidatos = [c for c in linha if c.posicao in posicoes]
        if candidatos:
            return rng.choices(candidatos, weights=[c.forca for c in candidatos])[0].id
    return campo[0][1].id if campo else None


def _goleiro(campo: list[tuple[int, Carta]]) -> Carta | None:
    return next((c for vaga, c in campo if vaga == 0), None)


def _fator_goleiro(goleiro: float) -> float:
    return max(FATOR_MINIMO, (GOLEIRO_NEUTRO - goleiro) / GOLEIRO_ESCALA)


def simular(
    a: list[Escalado | None], b: list[Escalado | None], baralho: Baralho, rng: Random
) -> Partida:
    cartas = {c.id: c for c in baralho.cartas}
    times = (a, b)
    campos = [_campo(t, cartas) for t in times]
    s = [setores(a, b, baralho), setores(b, a, baralho)]
    clubes = [entrosados(a, baralho), entrosados(b, baralho)]
    defesas = [0, 0]  # penalties already saved by each goalkeeper's ability
    placar = [0, 0]
    lances: list[Lance] = []
    for m in _momentos(campos, s, clubes, rng):
        if m.time is None:
            meio = [
                s[x].meio + MEIO_MINIMO + _bonus(campos[x], "meio", m.minuto, placar, x, clubes[x])
                if campos[x]
                else 0.0
                for x in (0, 1)
            ]
            t: Literal[0, 1] = 0 if rng.random() < meio[0] / (meio[0] + meio[1]) else 1
        else:
            t = m.time
        d = 1 - t
        if m.so_perdendo and placar[t] >= placar[d]:
            continue
        habilidade = m.habilidade
        bonus = {"ataque": 0.0, "defesa": 0.0}
        for lado, setor in ((t, "ataque"), (d, "defesa")):
            for _, carta in campos[lado]:
                h = carta.habilidade
                if (
                    h is not None
                    and h.gatilho in ("segundo_tempo", "perdendo")
                    and h.efeito == setor
                    and _gatilho_vale(
                        carta, m.minuto, placar[lado] < placar[1 - lado], clubes[lado]
                    )
                ):
                    bonus[setor] += h.valor
                    habilidade = habilidade or carta.id
        goleiro = _goleiro(campos[d])
        fator = _fator_goleiro(s[d].goleiro)
        h_gol = goleiro.habilidade if goleiro else None
        if (
            m.origem == "penalti"
            and h_gol
            and h_gol.efeito == "defende_penalti"
            and defesas[d] < h_gol.valor
        ):
            defesas[d] += 1
            tipo: Literal["gol", "defesa", "trave"] = "defesa"
            habilidade = goleiro.id if goleiro else habilidade
        else:
            if m.origem == "penalti":
                chance = BASE_PENALTI * fator**0.3
            elif m.origem == "falta":
                chance = BASE_FALTA * fator
            else:
                ataque = s[t].ataque + bonus["ataque"]
                defesa = s[d].defesa + bonus["defesa"]
                razao = (2 * ataque / (ataque + defesa)) ** RAZAO if ataque + defesa else 0.0
                chance = BASE_JOGADA * razao * fator
            chance = min(MAXIMO, max(MINIMO, chance))
            tipo = "gol" if rng.random() < chance else "trave" if rng.random() < TRAVE else "defesa"
        if tipo == "gol":
            placar[t] += 1
        lances.append(
            Lance(
                minuto=m.minuto,
                time=t,
                tipo=tipo,
                origem=m.origem,
                autor=m.habilidade if m.time is not None else _autor(campos[t], rng),
                goleiro=goleiro.id if goleiro else None,
                habilidade=habilidade,
            )
        )
    if placar[0] != placar[1]:
        vencedor: Literal[0, 1] = 0 if placar[0] > placar[1] else 1
        return Partida(
            placar=(placar[0], placar[1]), lances=lances, penaltis=None, vencedor=vencedor
        )
    penaltis, cobrancas = _penaltis(campos, defesas, rng)
    vencedor = 0 if penaltis[0] > penaltis[1] else 1
    return Partida(
        placar=(placar[0], placar[1]),
        lances=lances,
        penaltis=penaltis,
        cobrancas=cobrancas,
        vencedor=vencedor,
    )


def _penaltis(
    campos: list[list[tuple[int, Carta]]], defesas: list[int], rng: Random
) -> tuple[tuple[int, int], list[Cobranca]]:
    """Five each, stopping once one side cannot catch up; then sudden death up to MORTE_SUBITA
    rounds, then a coin: always ends."""
    cobradores = [
        [c for vaga, c in campo if vaga != 0] or [c for _, c in campo] for campo in campos
    ]
    gols, batidas = [0, 0], [0, 0]
    cobrancas: list[Cobranca] = []

    def cobrar(t: Literal[0, 1], forcado: bool | None = None) -> None:
        if not cobradores[t]:
            return
        autor = cobradores[t][batidas[t] % len(cobradores[t])]
        batidas[t] += 1
        goleiro = _goleiro(campos[1 - t])
        h = goleiro.habilidade if goleiro else None
        salvou = (
            forcado is None
            and h is not None
            and h.efeito == "defende_penalti"
            and defesas[1 - t] < h.valor
        )
        if salvou:
            defesas[1 - t] += 1
        gol = not salvou and rng.random() < BASE_PENALTI if forcado is None else forcado
        gols[t] += gol
        cobrancas.append(
            Cobranca(
                time=t,
                autor=autor.id,
                goleiro=goleiro.id if goleiro else None,
                gol=gol,
                habilidade=goleiro.id if salvou and goleiro else None,
            )
        )

    def decidida() -> bool:
        restam = [max(0, COBRANCAS - batidas[t]) if cobradores[t] else 0 for t in (0, 1)]
        return gols[0] > gols[1] + restam[1] or gols[1] > gols[0] + restam[0]

    for _ in range(COBRANCAS):
        for t in (0, 1):
            if not decidida():
                cobrar(t)
    for _ in range(MORTE_SUBITA):
        if gols[0] != gols[1]:
            break
        cobrar(0)
        cobrar(1)
    if gols[0] == gols[1] and all(cobradores):
        # still level: one last round decided by a draw, kept as kicks so the dots match
        vence = rng.randint(0, 1)
        cobrar(0, forcado=vence == 0)
        cobrar(1, forcado=vence == 1)
    if gols[0] == gols[1]:  # a side with nobody to kick: a coin, no kick to show
        gols[rng.randint(0, 1)] += 1
    return (gols[0], gols[1]), cobrancas
