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


def test_goleiro_estrela_tres_nao_quebra():
    # 99 + entrosamento + lendas + 2 × contagia 20 = 147: past GOLEIRO_NEUTRO
    muralha = [
        Escalado(carta="craque0", estrelas=3),
        e("guru"),
        e("guru2"),
        e("craque1"),
        e("craque3"),
    ]
    deles = [e("bGOL0"), e("bZAG0"), e("bLAT0"), e("bMEI0"), e("cobrador")]
    for s in range(100):
        simular(deles, muralha, B, Random(s))
