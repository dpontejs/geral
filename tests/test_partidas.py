"""Matches and titles tied to an account (docs/features/partidas-da-conta.md)."""

import json
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from typer.testing import CliRunner
from webkit import NOW

from geral.web.contas_store import Conta, ContaStore
from geral.web.partidas import PartidaStore, lugares, participacoes

SENHA = "bola na rede"


@pytest.fixture
def banco(tmp_path):
    return tmp_path / "geral.db"


@pytest.fixture
def contas(banco) -> ContaStore:
    return ContaStore(banco)


@pytest.fixture
def partidas(contas) -> PartidaStore:
    return PartidaStore(contas.path)


def criar(contas, apelido="Ana", now=NOW) -> Conta:
    pedido, codigo = contas.pedir_conta(f"{apelido}@example.com", SENHA, apelido, now)
    return contas.confirmar_conta(pedido, codigo, now)


def duelo(id_: str, a: str, b: str, vencedor: int | None = 0, bot: bool = False) -> dict:
    jogadores = [{"apelido": a, "bot": False}, {"apelido": b, "bot": bot}]
    return {"id": id_, "sala": id_, "jogadores": jogadores, "vencedor": vencedor}


def figurinha(id_: str, campeao: int | None, *jogadores: tuple[str, bool], fora=()) -> dict:
    """Everyone met everyone, but who had left (`fora`)."""
    dentro = [i for i in range(len(jogadores)) if i not in fora]
    return {
        "id": id_,
        "rodadas": [[{"a": a, "b": b} for a in dentro for b in dentro if a < b]],
        "jogadores": [{"apelido": a, "bot": b} for a, b in jogadores],
        "campeao": campeao,
    }


def torneio(id_: str, apelido: str | None, bot: bool = False) -> dict:
    campeao = {"apelido": apelido, "bot": bot} if apelido else None
    return {"id": id_, "sala": id_, "tipo": "torneio", "campeao": campeao}


def prancheta(id_: str, **pontos: int) -> dict:
    return {"id": id_, "jogadores": [{"apelido": a, "pontos": p} for a, p in pontos.items()]}


def do_jogo(partidas, conta, jogo) -> dict:
    linha = next(n for n in partidas.numeros(conta.id) if n["jogo"] == jogo)
    return {k: linha[k] for k in ("partidas", "vitorias", "titulos", "bots")}


def test_participacoes_de_cada_jogo() -> None:
    def resumo(sumula):
        nomes = [j["apelido"] for j in lugares(sumula)]
        return sorted((nomes[p.lugar], p.venceu, p.online, p.titulo) for p in participacoes(sumula))

    assert resumo(duelo("a", "Ana", "Bia", 1)) == [
        ("Ana", False, True, False),
        ("Bia", True, True, False),
    ]
    assert resumo(duelo("a", "Ana", "Bot", 0, bot=True)) == [("Ana", True, False, False)]
    assert resumo(figurinha("a", 1, ("Ana", False), ("Bia", False), ("Bot", True))) == [
        ("Ana", False, True, False),
        ("Bia", True, True, True),
    ]
    assert resumo(figurinha("a", 0, ("Ana", False), ("Bot", True))) == [("Ana", True, False, False)]
    assert resumo(torneio("a-t", "Ana")) == [("Ana", True, True, True)]
    assert resumo(torneio("a-t", "Bot", bot=True)) == resumo(torneio("a-t", None)) == []
    assert [p[1] for p in resumo(prancheta("a", Ana=9, Bia=4))] == [True, False]
    assert [p[1] for p in resumo(prancheta("a", Ana=9, Bia=9))] == [False, False]
    # the other one was sent off: a match (there are no bots), not a win
    assert resumo(prancheta("a", Ana=9)) == [("Ana", False, True, False)]
    saiu = figurinha("a", 1, ("Ana", False), ("Bia", False), ("Caio", False), fora=[0])
    assert [p[0] for p in resumo(saiu)] == ["Bia", "Caio"]


def test_numeros_separam_online_de_bot(contas, partidas) -> None:
    ana, bia = criar(contas), criar(contas, "Bia")
    quem = {0: ana.id, 1: bia.id}
    partidas.registrar("mano", duelo("a", "Ana", "Bia", 0), quem, NOW)
    partidas.registrar("mano", duelo("b", "Ana", "Bia", None), quem, NOW)
    partidas.registrar("mano", duelo("c", "Ana", "Bot", 0, bot=True), {0: ana.id}, NOW)
    partidas.registrar("mano", torneio("d-t", "Ana"), {0: ana.id}, NOW)
    assert do_jogo(partidas, ana, "mano") == {
        "partidas": 2,  # the tournament itself is no match
        "vitorias": 1,
        "titulos": 1,
        "bots": 1,
    }
    assert do_jogo(partidas, bia, "mano") == {
        "partidas": 2,
        "vitorias": 0,
        "titulos": 0,
        "bots": 0,
    }


def test_contra_bot_nao_e_vitoria_nem_titulo(contas, partidas) -> None:
    ana = criar(contas)
    sumula = figurinha("a", 0, ("Ana", False), ("Bot", True))
    partidas.registrar("figurinha", sumula, {0: ana.id}, NOW)
    assert do_jogo(partidas, ana, "figurinha") == {
        "partidas": 0,
        "vitorias": 0,
        "titulos": 0,
        "bots": 1,
    }


def test_registrar_duas_vezes_soma_uma(contas, partidas) -> None:
    ana = criar(contas)
    for _ in range(2):
        partidas.registrar("mano", duelo("a", "Ana", "Caio"), {0: ana.id}, NOW)
    assert do_jogo(partidas, ana, "mano")["partidas"] == 1


def test_mesma_conta_nos_dois_lados_nao_e_online(contas, partidas) -> None:
    ana = criar(contas)
    sumula = figurinha("a", 1, ("Ana", False), ("Outra", False))
    partidas.registrar("figurinha", sumula, {0: ana.id, 1: ana.id}, NOW)
    assert do_jogo(partidas, ana, "figurinha") == {
        "partidas": 0,
        "vitorias": 0,
        "titulos": 0,
        "bots": 1,
    }
    assert partidas.donos_dos_titulos("figurinha") == {"a": None}


def test_quem_nao_tem_conta_nao_deixa_linha(contas, partidas) -> None:
    ana = criar(contas)
    contas.apagar(ana.id, SENHA)
    partidas.registrar("mano", duelo("a", "Ana", "Caio"), {0: ana.id}, NOW)  # just deleted
    with closing(sqlite3.connect(contas.path)) as db:
        assert db.execute("SELECT count(*) FROM conta_partidas").fetchone() == (0,)


def test_apagar_a_conta_apaga_os_numeros(contas, partidas) -> None:
    ana = criar(contas)
    partidas.registrar("mano", torneio("a-t", "Ana"), {0: ana.id}, NOW)
    contas.apagar(ana.id, SENHA)
    assert partidas.donos_dos_titulos("mano") == {}


def test_titulo_mostra_o_apelido_atual(contas, partidas) -> None:
    ana = criar(contas)
    partidas.registrar("mano", torneio("a-t", "Ana"), {0: ana.id}, NOW)
    contas.trocar_apelido(ana.id, "Aninha")
    assert partidas.donos_dos_titulos("mano") == {"a-t": "Aninha"}


# --- the history ---


def guardar(banco, jogo: str, quando, sumula: dict) -> None:
    with closing(sqlite3.connect(banco)) as db, db:
        db.execute(
            f"CREATE TABLE IF NOT EXISTS {jogo}_sumulas"
            " (id TEXT PRIMARY KEY, encerrada_em TEXT, dados TEXT)"
        )
        db.execute(
            f"INSERT INTO {jogo}_sumulas VALUES (?, ?, ?)",
            (sumula["id"], quando.isoformat(), json.dumps(sumula)),
        )


ANTES, DEPOIS = NOW - timedelta(days=3), NOW + timedelta(days=3)


def test_herdar_so_ate_a_conta_ser_criada(banco, contas, partidas) -> None:
    ana = criar(contas, "DJAna")
    guardar(banco, "mano", ANTES, duelo("a", "Ana", "Bia"))
    guardar(banco, "mano", ANTES, torneio("a-t", "ANA"))
    guardar(banco, "mano", DEPOIS, duelo("b", "Ana", "Bia"))  # somebody else by then
    guardar(banco, "mano", DEPOIS, duelo("c", "DJAna", "Bia"))  # her own, reserved nickname
    guardar(banco, "prancheta", ANTES, prancheta("p", **{"A na": 5, "Bia": 3}))
    assert partidas.herdar(ana, ["Ana"], gravar=False) == {"mano": 3, "prancheta": 1}
    assert not any(n["partidas"] for n in partidas.numeros(ana.id))  # only a look
    partidas.herdar(ana, ["Ana"], gravar=True)
    partidas.herdar(ana, ["Ana"], gravar=True)
    assert do_jogo(partidas, ana, "mano") == {
        "partidas": 2,
        "vitorias": 2,
        "titulos": 1,
        "bots": 0,
    }
    assert do_jogo(partidas, ana, "prancheta")["vitorias"] == 1


def test_herdar_nao_tira_a_partida_de_outra_conta(banco, contas, partidas) -> None:
    ana, bia = criar(contas), criar(contas, "Bia")
    guardar(banco, "mano", ANTES, duelo("a", "Velho", "Caio"))
    partidas.herdar(ana, ["Velho"], gravar=True)
    assert partidas.herdar(bia, ["Velho"], gravar=True) == {}
    assert do_jogo(partidas, bia, "mano")["partidas"] == 0


def test_comando_herdar(banco, contas, partidas, monkeypatch) -> None:
    import geral.__main__ as cli
    from geral.config import get_settings

    monkeypatch.setenv("SUBSCRIBERS_DB", str(banco))
    get_settings.cache_clear()
    ana = criar(contas, "DJAna")
    guardar(banco, "mano", ANTES, duelo("a", "Ana", "Bia"))
    rodar = CliRunner().invoke
    so_ver = rodar(cli.app, ["herdar-partidas", "djana", "Ana"])
    assert so_ver.exit_code == 0 and "mano: 1" in so_ver.output and "--gravar" in so_ver.output
    assert do_jogo(partidas, ana, "mano")["partidas"] == 0
    assert rodar(cli.app, ["herdar-partidas", "djana", "Ana", "--gravar"]).exit_code == 0
    assert do_jogo(partidas, ana, "mano")["partidas"] == 1
    assert rodar(cli.app, ["herdar-partidas", "ninguem", "Ana"]).exit_code == 1


def test_herdar_dois_apelidos_na_mesma_partida(banco, contas, partidas) -> None:
    ana = criar(contas, "DJAna")
    trio = (("Ana", False), ("Aninha", False), ("Bia", False))
    guardar(banco, "figurinha", ANTES, figurinha("a", 1, *trio))
    guardar(banco, "figurinha", ANTES, figurinha("b", 1, *trio[:2]))  # against herself
    partidas.herdar(ana, ["Ana", "Aninha"], gravar=True)
    assert do_jogo(partidas, ana, "figurinha") == {
        "partidas": 1,
        "vitorias": 1,
        "titulos": 1,
        "bots": 1,
    }
    assert partidas.donos_dos_titulos("figurinha") == {"a": "DJAna", "b": None}


def test_herdar_apelido_so_de_emoji_nao_leva_o_dos_outros(banco, contas, partidas) -> None:
    ana = criar(contas)
    guardar(banco, "mano", ANTES, duelo("a", "🔥🔥", "!!"))
    assert partidas.herdar(ana, ["💀💀"], gravar=True) == {}
