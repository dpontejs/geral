"""Ingressos: what each game pays, the caps and the welcome gift (docs/features/ingressos.md)."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta

import pytest

# ruff: noqa: F811 (the fixtures come from test_partidas)
from test_partidas import banco, contas, criar, duelo, figurinha, guardar, partidas, torneio  # noqa: F401 (fixtures)
from webkit import NOW

from geral.web.ingressos import (
    JOGOS_DO_DIA,
    PAGA,
    TETO_DO_DIA,
    TETO_JOGOS_DO_DIA,
    TITULO,
    TITULOS_POR_DIA,
)
from geral.web.partidas import DO_DIA, JOGOS

DIA = timedelta(days=1)


@pytest.fixture
def ana(contas):
    return criar(contas)


def test_valores_de_cada_jogo(ana, partidas) -> None:
    casos = [
        (lambda q: partidas.solo(ana.id, "craque-do-dia", "geral/9", True, q, dono=False), 2),
        # each edition is its own challenge (dono, 21/12): it pays too
        (lambda q: partidas.solo(ana.id, "craque-do-dia", "vasco/9", True, q, dono=False), 2),
        (lambda q: partidas.solo(ana.id, "quem-e", "geral/9", False, q, dono=False), 2),
        (lambda q: partidas.solo(ana.id, "carreira", "a/b", True, q, dono=True), 3),
        (lambda q: partidas.solo(ana.id, "7a0", "abc/s", False, q, dono=True), 3),
        (lambda q: partidas.registrar("mano", duelo("a", "Ana", "Bia"), {0: ana.id}, q), 5),
        (lambda q: partidas.registrar("mano", duelo("b", "Ana", "Bia", 1), {0: ana.id}, q), 3),
        (lambda q: partidas.registrar("mano", duelo("c", "Ana", "B", bot=True), {0: ana.id}, q), 1),
        (lambda q: partidas.registrar("mano", torneio("d-t", "Ana"), {0: ana.id}, q), 10),
        (
            lambda q: partidas.registrar(
                "figurinha", figurinha("e", 0, ("Ana", False), ("Bia", False)), {0: ana.id}, q
            ),
            26,
        ),
    ]
    for n, (jogar, vale) in enumerate(casos):
        antes = partidas.saldo(ana.id)
        jogar(NOW + n * DIA)
        assert partidas.saldo(ana.id) - antes == vale, n


def test_mesma_partida_paga_uma_vez(ana, partidas) -> None:
    for _ in range(3):
        partidas.registrar("mano", duelo("a", "Ana", "Bia"), {0: ana.id}, NOW)
    assert partidas.saldo(ana.id) == 5


def test_teto_do_dia_e_titulos_fora_dele(ana, partidas) -> None:
    campea = PAGA["figurinha"][0] + PAGA["figurinha"][1]  # the match's part of a title
    for i in range(TETO_DO_DIA // campea + 1):  # one over the day's limit
        sala = figurinha(f"f{i}", 0, ("Ana", False), ("Bia", False))
        partidas.registrar("figurinha", sala, {0: ana.id}, NOW)
    assert partidas.saldo(ana.id) == TETO_DO_DIA + TITULOS_POR_DIA * TITULO
    partidas.registrar("mano", duelo("a", "Ana", "Bia"), {0: ana.id}, NOW)
    assert partidas.saldo(ana.id) == TETO_DO_DIA + TITULOS_POR_DIA * TITULO
    amanha = figurinha("g", 0, ("Ana", False), ("Bia", False))
    partidas.registrar("figurinha", amanha, {0: ana.id}, NOW + DIA)
    assert partidas.saldo(ana.id) == TETO_DO_DIA + (TITULOS_POR_DIA + 1) * TITULO + campea


def test_tetos_com_partidas_acabando_ao_mesmo_tempo(ana, partidas) -> None:
    def acabar(i: int) -> None:
        sala = figurinha(f"f{i}", 0, ("Ana", False), ("Bia", False))
        partidas.registrar("figurinha", sala, {0: ana.id}, NOW)

    with ThreadPoolExecutor(8) as varios:
        list(varios.map(acabar, range(TETO_DO_DIA // 16 + 8)))
    assert partidas.saldo(ana.id) == TETO_DO_DIA + TITULOS_POR_DIA * TITULO


def test_o_dia_e_o_de_brasilia(ana, partidas) -> None:
    noite = NOW.replace(hour=2)  # 23 h of the day before in Brasília
    for i in range(TETO_DO_DIA // 5 + 1):
        partidas.registrar("mano", duelo(f"a{i}", "Ana", "Bia"), {0: ana.id}, noite)
    assert partidas.saldo(ana.id) == TETO_DO_DIA
    partidas.registrar("mano", duelo("b", "Ana", "Bia"), {0: ana.id}, NOW)
    assert partidas.saldo(ana.id) == TETO_DO_DIA + 5


def test_cada_jogo_paga_pelo_tempo_que_leva(ana, partidas) -> None:
    """Dono, 21/12 (opção A): ~1,6 ingresso por minuto de partida, pela mediana em produção;
    contra o bot, um terço. Teto de 200 por dia."""
    assert TETO_DO_DIA == 200
    assert PAGA == {
        "mano": (3, 2),
        "velha": (3, 2),
        "garrincha": (4, 2),
        "prancheta": (8, 4),
        "figurinha": (12, 4),
    }
    casos = [
        ("garrincha", duelo("a", "Ana", "Bia"), 6),
        ("garrincha", duelo("b", "Ana", "Bia", 1), 4),
        ("garrincha", duelo("c", "Ana", "B", bot=True), 1),
        ("figurinha", figurinha("d", 1, ("Ana", False), ("Bia", False)), 12),
        ("figurinha", figurinha("e", 0, ("Ana", False), ("B", True)), 4),
        ("velha", duelo("f", "Ana", "Bia"), 5),
    ]
    for n, (jogo, sumula, vale) in enumerate(casos):
        antes = partidas.saldo(ana.id)
        partidas.registrar(jogo, sumula, {0: ana.id}, NOW + n * DIA)
        assert partidas.saldo(ana.id) - antes == vale, n


def test_boas_vindas_uma_vez_para_quem_ja_tem_e_para_quem_cria(
    ana,
    contas,
    partidas,
) -> None:
    partidas.boas_vindas(NOW)  # the site starts with Ana already there
    bia = criar(contas, "Bia")
    partidas.boas_vindas(NOW + DIA)
    partidas.boas_vindas(NOW + 2 * DIA)
    assert partidas.saldo(ana.id) == partidas.saldo(bia.id) == 50


def test_historico_herdado_nao_paga(ana, banco, partidas) -> None:
    guardar(banco, "mano", NOW - DIA, duelo("a", "Ana", "Bia"))
    assert partidas.herdar(ana, ["Ana"], gravar=True) == {"mano": 1}
    assert partidas.saldo(ana.id) == 0


def test_partida_e_pagamento_ficam_juntos(ana, partidas, monkeypatch) -> None:
    def quebrar(*_a, **_k):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr("geral.web.ingressos.pagar_partida", quebrar)
    with pytest.raises(sqlite3.OperationalError):
        partidas.registrar("mano", duelo("a", "Ana", "Bia"), {0: ana.id}, NOW)
    monkeypatch.undo()
    partidas.registrar("mano", duelo("a", "Ana", "Bia"), {0: ana.id}, NOW)  # tried again
    assert partidas.saldo(ana.id) == 5


def test_extrato_e_apagar_a_conta(ana, contas, partidas) -> None:
    partidas.boas_vindas(NOW)
    sala = figurinha("f", 0, ("Ana", False), ("Bia", False))
    partidas.registrar("figurinha", sala, {0: ana.id}, NOW + DIA)
    partidas.solo(ana.id, "quem-e", "geral/9", False, NOW + 2 * DIA, dono=False)
    assert [(e["texto"], e["valor"]) for e in partidas.extrato(ana.id)] == [
        ("Quem é?", 2),
        ("Título no Figurinha", 10),
        ("Figurinha", 16),
        ("Boas-vindas", 50),
    ]
    contas.apagar(ana.id, "bola na rede")
    with closing(sqlite3.connect(contas.path)) as db:
        assert db.execute("SELECT count(*) FROM conta_ingressos").fetchone() == (0,)


def test_partida_abandonada_paga_so_quem_ficou_e_so_a_participacao(ana, partidas) -> None:
    """Regra C (dono, 21/12): quem abandona não ganha; quem fica contra pessoa ganha só a
    participação, e só se já houve lance; sala encerrada pelo servidor não paga."""
    lance = {"cobrancas": [{"batedor": 0, "resultado": "gol"}]}
    casos = [
        ({**duelo("a", "Ana", "Bia"), "wo": True, **lance}, 3),  # ficou: participação
        ({**duelo("b", "Ana", "Bia"), "wo": True, "posses": [{}]}, 3),  # Garrincha
        ({**duelo("c", "Ana", "Bia"), "wo": True, "cobrancas": []}, 0),  # W.O. na escolha
        ({**duelo("d", "Ana", "Bia", 1), "wo": True, **lance}, 0),  # abandonou
        ({**duelo("e", "Ana", "B", 1, bot=True), "wo": True, **lance}, 0),  # fechou contra o bot
        ({**duelo("f", "Ana", "Bia"), "interrompida": True, **lance}, 0),
    ]
    for n, (sumula, vale) in enumerate(casos):
        antes = partidas.saldo(ana.id)
        partidas.registrar("mano", sumula, {0: ana.id}, NOW + n * DIA)
        assert partidas.saldo(ana.id) - antes == vale, n
    assert [p["partidas"] for p in partidas.numeros(ana.id) if p["jogo"] == "mano"] == [5]


def test_quem_sai_do_figurinha_nao_ganha_nem_o_titulo(ana, partidas) -> None:
    sumula = figurinha("a", 0, ("Ana", False), ("Bia", False))
    sumula["jogadores"][0]["saiu"] = True  # her team played on and won
    partidas.registrar("figurinha", sumula, {0: ana.id}, NOW)
    assert partidas.saldo(ana.id) == 0
    sumula = figurinha("b", 0, ("Ana", False), ("Bia", False))
    partidas.registrar("figurinha", sumula, {0: ana.id}, NOW + DIA)
    assert partidas.saldo(ana.id) == 26


def test_jogos_do_dia_pagam_cada_edicao_ate_o_teto_deles(ana, partidas) -> None:
    """Dono, 21/12: cada edição paga 2, até 12 por dia somando os jogos do dia; o resto do teto
    geral fica para as partidas."""
    edicoes = ["geral", "vasco", "abc", "flamengo", "bahia", "csa", "nautico"]
    for e in edicoes:
        partidas.solo(ana.id, "quem-e", f"{e}/9", True, NOW, dono=False)
    assert partidas.saldo(ana.id) == TETO_JOGOS_DO_DIA == 12
    partidas.solo(ana.id, "onde-jogou", "geral/9", True, NOW, dono=False)
    assert partidas.saldo(ana.id) == 12  # the four daily games share it
    partidas.solo(ana.id, "carreira", "a/b", True, NOW, dono=True)
    assert partidas.saldo(ana.id) == 15  # a career is not a daily game
    partidas.solo(ana.id, "quem-e", "geral/9", True, NOW, dono=False)
    assert partidas.saldo(ana.id) == 15  # the same edition again: once
    partidas.solo(ana.id, "quem-e", "sport/9", True, NOW + DIA, dono=False)
    assert partidas.saldo(ana.id) == 17  # a new day


def test_lista_dos_jogos_do_dia_e_a_mesma() -> None:
    assert set(JOGOS_DO_DIA) == set(DO_DIA)


def test_todo_jogo_com_partidas_tem_valor() -> None:
    """Sem valor, `pagar_partida` quebraria e `contar` perderia a partida inteira."""
    assert set(PAGA) == set(JOGOS)


def test_hoje_fecha_os_jogos_do_dia_so_com_os_12(ana, partidas) -> None:
    for n, e in enumerate(["geral", "vasco", "abc", "flamengo", "bahia", "csa"]):
        assert partidas.hoje(ana.id, NOW)["do_dia_aberto"], n  # one played: others still pay
        partidas.solo(ana.id, "quem-e", f"{e}/9", True, NOW, dono=False)
    assert not partidas.hoje(ana.id, NOW)["do_dia_aberto"]
    assert partidas.hoje(ana.id, NOW + DIA)["do_dia_aberto"]


def test_recibo_explica_o_zero(ana, partidas) -> None:
    for e in ["geral", "vasco", "abc", "flamengo", "bahia", "csa", "sport"]:
        partidas.solo(ana.id, "quem-e", f"{e}/9", True, NOW, dono=False)
    assert partidas.ganho(ana.id, "quem-e/sport/9", NOW)["motivo"] == "do_dia"
    partidas.registrar("mano", {**duelo("a", "Ana", "Bia", 1), "wo": True}, {0: ana.id}, NOW)
    abandono = partidas.ganho(ana.id, "mano/a", NOW)
    assert abandono["valor"] == 0 and abandono["motivo"] == "nada"
    partidas.registrar(
        "figurinha", figurinha("f", 0, ("Ana", False), ("Bia", False)), {0: ana.id}, NOW
    )
    titulo = partidas.ganho(ana.id, "figurinha/f", NOW)
    assert (titulo["valor"], titulo["partida"], titulo["titulo"]) == (26, 16, 10)
    assert titulo["venceu"] and titulo["online"] and titulo["paga"] == [12, 4]
    for i in range(20):
        partidas.registrar(
            "figurinha", figurinha(f"g{i}", 1, ("Ana", False), ("Bia", False)), {0: ana.id}, NOW
        )
    assert partidas.ganho(ana.id, "figurinha/g19", NOW)["motivo"] == "teto"
