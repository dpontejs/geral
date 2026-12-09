from random import Random

from figurinha_fake import baralho, carta

from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Habilidade
from geral.games.figurinha.partida import simular


def e(id_: str) -> Escalado:
    return Escalado(carta=id_)


def hab(gatilho: str, efeito: str, valor: int) -> Habilidade:
    return Habilidade(gatilho=gatilho, efeito=efeito, valor=valor, texto="x")


B = baralho(
    carta("paredao", "c", "GOL", 70, habilidade=hab("penalti", "defende_penalti", 1)),
    carta("cobrador", "d", "ATA", 70, habilidade=hab("penalti", "lance_extra", 3)),
    carta("zico", "d", "MEI", 70, habilidade=hab("falta", "lance_extra", 2)),
    carta("folego", "f", "MEI", 70, habilidade=hab("segundo_tempo", "meio", 20)),
    carta("fMEI", "f", "MEI", 70),
    carta("muro", "e", "GOL", 99, "lenda"),
    carta("guru", "e", "MEI", 70, habilidade=hab("sempre", "contagia", 20)),
    carta("guru2", "e", "MEI", 70, habilidade=hab("sempre", "contagia", 20)),
    *[
        carta(f"craque{n}", "e", pos, 92, "lenda")
        for n, pos in enumerate(["GOL", "ZAG", "MEI", "ATA", "ATA"])
    ],
)
A = [e("aGOL0"), e("aZAG0"), e("aLAT0"), e("aMEI0"), e("aATA0")]
BB = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("bMEI0"), e("bATA0")]
SEM_GOLEIRO = [e("aMEI1"), e("aZAG0"), e("aLAT0"), e("aMEI0"), e("aATA0")]
VAZIO = [None] * 5


def test_reproduzivel():
    assert simular(A, BB, B, Random(7)) == simular(A, BB, B, Random(7))


def test_calibragem():
    partidas = [simular(A, BB, B, Random(s)) for s in range(10_000)]
    gols = sum(sum(p.placar) for p in partidas) / len(partidas)
    vitorias = sum(p.vencedor == 0 for p in partidas) / len(partidas)
    assert 1 <= gols <= 4
    assert 0.45 <= vitorias <= 0.55


def test_sem_goleiro_leva_mais_gol():
    com = sum(simular(BB, A, B, Random(s)).placar[0] for s in range(5_000))
    sem = sum(simular(BB, SEM_GOLEIRO, B, Random(s)).placar[0] for s in range(5_000))
    assert sem >= 1.5 * com


def test_time_vazio_perde():
    for s in range(200):
        p = simular(VAZIO, A, B, Random(s))
        assert (p.vencedor, p.placar[0]) == (1, 0)


def test_defende_penalti_dispara():
    meu = [e("paredao"), e("aZAG0"), e("aLAT0"), e("aMEI0"), e("aATA0")]
    deles = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("bMEI0"), e("cobrador")]
    for s in range(50):
        contra = [
            x
            for x in simular(meu, deles, B, Random(s)).lances
            if x.time == 1 and x.origem == "penalti"
        ]
        assert (contra[0].tipo, contra[0].habilidade) == ("defesa", "paredao")


def test_falta_extra_do_zico():
    deles = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("zico"), e("bATA0")]
    p = simular(A, deles, B, Random(3))
    assert (
        sum(x.origem == "falta" and x.habilidade == "zico" and x.time == 1 for x in p.lances) == 2
    )


def test_empate_vai_aos_penaltis():
    vistos = {True: 0, False: 0}
    for s in range(300):
        p = simular(A, BB, B, Random(s))
        empate = p.placar[0] == p.placar[1]
        assert (p.penaltis is not None) == empate
        if empate:
            assert p.vencedor == (0 if p.penaltis[0] > p.penaltis[1] else 1)
        else:
            assert p.vencedor == (0 if p.placar[0] > p.placar[1] else 1)
        vistos[empate] += 1
    assert vistos[True] and vistos[False]


def test_penaltis_terminam():
    p = simular(VAZIO, VAZIO, B, Random(1))
    assert p.placar == (0, 0) and p.vencedor in (0, 1)


def test_lendas_vencem_atuais_fracos():
    lendas = [e(f"craque{n}") for n in range(5)]
    assert sum(simular(lendas, A, B, Random(s)).vencedor == 0 for s in range(1_000)) >= 800


def test_goleiro_forte_demais_nao_quebra():
    # 99 + entrosamento + lendas + 2 × contagia 20 = 147: past GOLEIRO_NEUTRO
    muralha = [
        e("muro"),
        e("guru"),
        e("guru2"),
        e("craque1"),
        e("craque3"),
    ]
    deles = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("bMEI0"), e("cobrador")]
    for s in range(100):
        simular(deles, muralha, B, Random(s))


def test_segundo_tempo_no_meio_da_mais_lances_no_fim():
    com = [e("aGOL0"), e("aZAG0"), e("aLAT0"), e("folego"), e("aATA0")]
    sem = [e("aGOL0"), e("aZAG0"), e("aLAT0"), e("fMEI"), e("aATA0")]

    def no_fim(time):
        return sum(
            x.time == 0 and x.minuto > 45
            for s in range(2_000)
            for x in simular(time, BB, B, Random(s)).lances
        )

    assert no_fim(com) > 1.05 * no_fim(sem)  # +20 de meio: ~9% mais lances no 2º tempo


def test_autor_do_lance_extra_e_quem_tem_a_habilidade():
    deles = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("zico"), e("bATA0")]
    for s in range(30):
        extras = [x for x in simular(A, deles, B, Random(s)).lances if x.habilidade == "zico"]
        assert extras and all(x.autor == "zico" for x in extras)


def _empates(n: int = 300):
    for s in range(n):
        p = simular(A, BB, B, Random(s))
        if p.penaltis is not None:
            yield p


def test_cada_cobranca_vem_na_partida():
    vistos = 0
    for p in _empates():
        assert p.cobrancas is not None
        feitos = [sum(c.gol for c in p.cobrancas if c.time == t) for t in (0, 1)]
        if feitos[0] != feitos[1]:  # a coin settles only a tie after the sudden death
            assert tuple(feitos) == p.penaltis
        assert [c.time for c in p.cobrancas[:2]] == [0, 1]  # they alternate, A first
        assert all(c.autor in {x.carta for x in (A if c.time == 0 else BB)} for c in p.cobrancas)
        vistos += 1
    assert vistos


def test_disputa_para_quando_ja_esta_decidida():
    for p in _empates():
        gols, batidas = [0, 0], [0, 0]
        for i, c in enumerate(p.cobrancas):
            if batidas[c.time] >= 5:  # sudden death: both kick every round
                break
            restam = [max(0, 5 - batidas[0]), max(0, 5 - batidas[1])]
            decidida = gols[0] > gols[1] + restam[1] or gols[1] > gols[0] + restam[0]
            assert not decidida, f"kick {i} after it was decided"
            gols[c.time] += c.gol
            batidas[c.time] += 1
    assert any(len(p.cobrancas) < 10 for p in _empates())


def test_sem_penaltis_sem_cobrancas():
    p = next(p for s in range(100) if (p := simular(A, BB, B, Random(s))).penaltis is None)
    assert p.cobrancas is None


def test_moeda_da_disputa_vira_cobranca():
    # still level after the sudden death: the last round decides with kicks on record, so the
    # dots always match the shootout's score (review, 2026-12-06)
    for s in range(3000):
        p = simular(A, BB, B, Random(s))
        if p.cobrancas:
            feitos = tuple(sum(c.gol for c in p.cobrancas if c.time == t) for t in (0, 1))
            assert feitos == p.penaltis, s
