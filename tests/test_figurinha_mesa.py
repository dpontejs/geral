import pytest
from figurinha_fake import baralho, carta

from geral.games.figurinha.mesa import (
    Escalado,
    JogadaInvalida,
    Mesa,
    comprar,
    mover,
    nova_mesa,
    nova_rodada,
    oferta,
    preco,
    renda,
    trocar_loja,
    vender,
)

B = baralho()


def mesa(**kw) -> Mesa:
    base = {"moedas": 10, "loja": ["aMEI0", "aATA0", "bGOL0", "aMEI0", "aMEI0"], "trocas": 0,
            "time": [None] * 5, "banco": [None] * 3}  # fmt: skip
    return Mesa(**(base | kw))


def test_loja_reproduzivel():
    assert oferta(B, "s", 3, 1, 0) == oferta(B, "s", 3, 1, 0)
    assert oferta(B, "s", 3, 1, 0) != oferta(B, "s", 3, 1, 1)


def test_loja_sem_lenda_na_rodada_1():
    assert all(not c.startswith("L") for s in range(200) for c in oferta(B, str(s), 1, 0, 0))
    assert any(c.startswith("L") for s in range(200) for c in oferta(B, str(s), 2, 0, 0))


def test_loja_sem_repetir():
    for s in range(50):
        loja = oferta(B, str(s), 2, 0, 0)
        assert len(loja) == len(set(loja)) == 5


def test_comprar_custa_o_preco_e_vai_para_o_banco():
    m = comprar(mesa(), 1, B)
    assert (m.moedas, m.banco[0], m.loja[1]) == (7, Escalado(carta="aATA0"), None)


def test_comprada_some_da_loja():
    with pytest.raises(JogadaInvalida):
        comprar(comprar(mesa(), 1, B), 1, B)


def test_compra_sem_moeda_falha():
    with pytest.raises(JogadaInvalida):
        comprar(mesa(moedas=2), 0, B)


def test_sem_vaga_falha():
    cheio = [Escalado(carta="bZAG0")] * 3
    with pytest.raises(JogadaInvalida):
        comprar(mesa(banco=cheio, time=[Escalado(carta="bLAT0")] * 5), 1, B)


def test_tres_iguais_viram_estrela():
    m = comprar(comprar(comprar(mesa(moedas=9), 0, B), 3, B), 4, B)
    estrelas = [e for e in m.time + m.banco if e]
    assert estrelas == [Escalado(carta="aMEI0", estrelas=2)]


def test_terceira_igual_funde_com_tudo_cheio():
    time = [Escalado(carta="aMEI0"), Escalado(carta="aMEI0")] + [Escalado(carta="bLAT0")] * 3
    m = comprar(mesa(time=time, banco=[Escalado(carta="bZAG0")] * 3), 0, B)
    assert m.time[0] == Escalado(carta="aMEI0", estrelas=2)
    assert m.time[1] is None


def test_cascata_ate_tres_estrelas():
    dois = Escalado(carta="aMEI0", estrelas=2)
    um = Escalado(carta="aMEI0")
    m = comprar(mesa(time=[dois, dois, um, um, None]), 3, B)
    assert [e for e in m.time + m.banco if e] == [Escalado(carta="aMEI0", estrelas=3)]


def test_vender_devolve_metade_do_preco():
    m = vender(mesa(time=[Escalado(carta="aGOL0")] + [None] * 4), ("time", 0), B)
    assert (m.moedas, m.time[0]) == (11, None)
    with pytest.raises(JogadaInvalida):
        vender(m, ("time", 0), B)


def test_trocar_custa_1_e_muda_a_loja():
    m = trocar_loja(mesa(), B, "s", 2, 0)
    assert (m.moedas, m.trocas, m.loja) == (9, 1, oferta(B, "s", 2, 0, 1, goleiro=True))
    with pytest.raises(JogadaInvalida):
        trocar_loja(mesa(moedas=0), B, "s", 2, 0)


def test_mover_troca_vagas():
    m = mover(mesa(banco=[Escalado(carta="aGOL0"), None, None]), ("banco", 0), ("time", 0))
    assert (m.time[0], m.banco[0]) == (Escalado(carta="aGOL0"), None)
    with pytest.raises(JogadaInvalida):
        mover(m, ("time", 7), ("banco", 0))


def test_renda_cresce_e_a_primeira_monta_o_time():
    assert [renda(r) for r in range(1, 6)] == [15, 11, 12, 13, 14]


def test_nova_rodada_traz_a_renda_sem_acumular():
    m = nova_rodada(
        mesa(moedas=4, trocas=2, time=[Escalado(carta="aGOL0")] + [None] * 4), B, "s", 3, 0
    )
    assert (m.moedas, m.trocas, m.loja, m.time[0]) == (
        12,
        0,
        oferta(B, "s", 3, 0, 0),
        Escalado(carta="aGOL0"),
    )
    assert nova_mesa().moedas == 0


def test_preco_pelas_faixas_de_forca():
    precos = [preco(carta("x", forca=f)) for f in (54, 69, 70, 79, 80, 85)]
    assert precos == [2, 2, 3, 3, 4, 4]
    assert preco(carta("y", forca=92, epoca="lenda")) == 5


def test_comprar_e_vender_pelo_preco_da_carta():
    b = baralho(carta("barato", forca=60), carta("caro", forca=82))
    m = comprar(mesa(loja=["barato", "caro", "L0", None, None]), 0, b)
    assert m.moedas == 8
    m = comprar(m, 2, b)
    assert m.moedas == 3
    with pytest.raises(JogadaInvalida):
        comprar(m, 1, b)  # 4 > 3
    m = vender(m, ("banco", 1), b)  # the legend: half of 5
    assert m.moedas == 5


def test_loja_garante_goleiro_a_quem_nao_tem():
    sem = mesa(time=[Escalado(carta="aMEI0")] + [None] * 4)
    for s in range(60):
        for m in (nova_rodada(sem, B, str(s), 2, 0), trocar_loja(sem, B, str(s), 2, 0)):
            assert any(c.startswith(("aGOL", "bGOL")) for c in m.loja), s


def test_quem_tem_goleiro_nao_ganha_outro_a_forca():
    com = mesa(banco=[Escalado(carta="aGOL0"), None, None])
    lojas = [nova_rodada(com, B, str(s), 2, 0).loja for s in range(60)]
    assert any(not any(c.startswith(("aGOL", "bGOL")) for c in loja) for loja in lojas)


def test_comprar_direto_numa_vaga():
    m = comprar(mesa(), 2, B, ("time", 0))
    assert (m.time[0], m.banco[0]) == (Escalado(carta="bGOL0"), None)
    ocupado = mesa(time=[Escalado(carta="aGOL0")] + [None] * 4)
    m = comprar(ocupado, 2, B, ("time", 0))  # who was there goes to the bench
    assert (m.time[0], m.banco[0]) == (Escalado(carta="bGOL0"), Escalado(carta="aGOL0"))


def test_comprar_a_terceira_numa_vaga_funde():
    time = [Escalado(carta="aMEI0"), Escalado(carta="aMEI0")] + [None] * 3
    m = comprar(mesa(time=time), 0, B, ("time", 4))
    assert [e for e in m.time + m.banco if e] == [Escalado(carta="aMEI0", estrelas=2)]
