import random
from datetime import UTC, datetime, timedelta
from typing import Annotated, get_args

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from geral.games import estilos
from geral.games.estilos import Estilo, da_semana, pode_usar
from geral.games.idolos import CATALOGO
from geral.web.app import RateLimiter
from geral.web.salas import AcaoChat, AcaoEstilos, Hub

SEGUNDA = datetime(2026, 12, 28, 3, tzinfo=UTC)  # midnight in Brasília
NO_AR = {p["id"]: p for p in CATALOGO if not p.get("fora")}


def fora_da_semana(raridade: str) -> dict:
    return next(
        p for p in NO_AR.values() if p["raridade"] == raridade and p["id"] not in da_semana(SEGUNDA)
    )


def test_todo_idolo_tem_estilo() -> None:
    for p in CATALOGO:
        assert set(p["estilos"]) <= set(get_args(Estilo)), p["id"]
        assert len(set(p["estilos"])) == len(p["estilos"]), p["id"]
        assert len(p["estilos"]) == (2 if p["raridade"] == "lendaria" else 1), p["id"]


def test_semana_tem_um_de_cada_estilo() -> None:
    vistos = set()
    for n in range(60):
        semana = da_semana(SEGUNDA + timedelta(weeks=n))
        assert [NO_AR[i]["estilos"][0] for i in semana] == list(get_args(Estilo))
        vistos |= set(semana)
    assert vistos == set(NO_AR)  # everyone has his week


def test_semana_vira_na_segunda_em_brasilia() -> None:
    antes = da_semana(SEGUNDA - timedelta(seconds=1))
    assert antes == da_semana(SEGUNDA - timedelta(days=7))
    assert antes != da_semana(SEGUNDA) == da_semana(SEGUNDA + timedelta(days=6, hours=23))


def test_sem_colecao_usa_so_os_da_semana() -> None:
    for id_ in da_semana(SEGUNDA):
        assert pode_usar(id_, NO_AR[id_]["estilos"][0], set(), SEGUNDA)
    p = fora_da_semana("comum")
    assert not pode_usar(p["id"], p["estilos"][0], set(), SEGUNDA)
    assert pode_usar(p["id"], p["estilos"][0], {p["id"]}, SEGUNDA)


def test_estilo_que_nao_e_dele() -> None:
    assert not pode_usar("vasco-romario", "paredao", {"vasco-romario"}, SEGUNDA)
    assert not pode_usar("vasco-ninguem", "matador", {"vasco-ninguem"}, SEGUNDA)


def test_lendario_emprestado_so_no_primeiro_estilo() -> None:
    lendario, agora = next(
        (NO_AR[i], agora)
        for agora in (SEGUNDA + timedelta(weeks=n) for n in range(60))
        for i in da_semana(agora)
        if NO_AR[i]["raridade"] == "lendaria"
    )
    primeiro, segundo = lendario["estilos"]
    assert pode_usar(lendario["id"], primeiro, set(), agora)
    assert not pode_usar(lendario["id"], segundo, set(), agora)
    assert pode_usar(lendario["id"], segundo, {lendario["id"]}, agora)


def test_fora_do_ar_nao_entra(monkeypatch) -> None:
    p = fora_da_semana("comum") | {"fora": True}
    monkeypatch.setitem(estilos.POR_ID, p["id"], p)
    assert not pode_usar(p["id"], p["estilos"][0], {p["id"]}, SEGUNDA)


class Nova(BaseModel):
    apelido: str = "Ana"


class SalaFalsa:
    """The least of a room the hub needs to hand it an action."""

    encerrada = False

    def __init__(self) -> None:
        self.feito: list[dict] = []

    def jogador(self, token: str) -> int:
        return 0

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list:
        self.feito.append(acao)
        return []


@pytest.fixture
def mesa(tmp_path):
    acao = Annotated[AcaoEstilos | AcaoChat, Field(discriminator="tipo")]
    hub = Hub(
        tmp_path / "x.db",
        lambda: SEGUNDA,
        RateLimiter(100, timedelta(hours=1)),
        None,
        random.Random(1),
        nome="falso",
        prefixo="/api/jogos/falso",
        tabela="falso_sumulas",
        nova=Nova,
        acao=acao,
    )
    return hub


def mandar(hub: Hub, monkeypatch, *idolos: tuple[str, str]) -> tuple[int, list[dict]]:
    sala = SalaFalsa()
    viva = type("Viva", (), {"sala": sala})()
    monkeypatch.setitem(hub._salas, "s1", viva)
    monkeypatch.setattr(hub, "_entregar", lambda *_: None)
    app = FastAPI()
    app.include_router(hub.router)
    corpo = {
        "token": "t",
        "tipo": "estilos",
        "idolos": [{"id": i, "estilo": e} for i, e in idolos],
    }
    r = TestClient(app).post("/api/jogos/falso/salas/s1/acao", json=corpo)
    return r.status_code, sala.feito


def test_sala_so_aceita_idolo_que_a_pessoa_pode_usar(mesa, monkeypatch) -> None:
    emprestado = da_semana(SEGUNDA)[0]
    meu = fora_da_semana("rara")
    escolha = [(emprestado, NO_AR[emprestado]["estilos"][0]), (meu["id"], meu["estilos"][0])]
    assert mandar(mesa, monkeypatch, *escolha) == (422, [])  # not in this account's collection
    mesa.colecao = lambda _request: {meu["id"]}
    status, feito = mandar(mesa, monkeypatch, *escolha)
    assert status == 204
    assert feito[0]["idolos"] == [{"id": i, "estilo": e} for i, e in escolha]


def test_sala_recusa_idolo_repetido(mesa, monkeypatch) -> None:
    id_ = da_semana(SEGUNDA)[0]
    dois = [(id_, NO_AR[id_]["estilos"][0])] * 2
    assert mandar(mesa, monkeypatch, *dois) == (422, [])
