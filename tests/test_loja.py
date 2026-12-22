"""The shop: what a box costs, what it draws and what comes back (docs/features/loja.md)."""

import json
import random
import re
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest

# ruff: noqa: F811 (the fixtures come from test_partidas)
from test_partidas import banco, contas, criar, partidas  # noqa: F401 (fixtures)
from webkit import NOW

from geral.web import loja
from geral.web.loja import CATALOGO, Fechada, LojaStore

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
POR_ID = {p["id"]: p for p in CATALOGO}


@pytest.fixture
def ana(contas):
    return criar(contas)


@pytest.fixture
def balcao(banco, partidas) -> LojaStore:
    return LojaStore(banco)


def dar(banco, conta, valor: int) -> None:
    with closing(sqlite3.connect(banco)) as db, db:
        db.execute(
            "INSERT INTO conta_ingressos (conta_id, motivo, ref, valor, dia, quando)"
            " VALUES (?, 'teste', ?, ?, '2026-01-01', '2026-01-01T12:00:00+00:00')",
            (conta.id, str(random.random()), valor),  # noqa: S311
        )


def ter(banco, conta, *pecas: str) -> None:
    """Pieces already out of a box, none of them seen by the ledger."""
    with closing(sqlite3.connect(banco)) as db, db:
        for peca in pecas:
            db.execute(
                "INSERT INTO conta_caixas (conta_id, pedido, caixa, peca, repetida, quando)"
                " VALUES (?, ?, 'geral', ?, 0, '2026-01-01T12:00:00+00:00')",
                (conta.id, f"antes-{peca}", peca),
            )


def sempre(monkeypatch, id_: str) -> None:
    monkeypatch.setattr(loja, "sortear", lambda pote, garantida: POR_ID[id_])


def test_catalogo_e_o_mesmo_do_boneco_e_tem_foto() -> None:
    js = (ESTATICO / "uniformes-historicos.js").read_text()
    do_boneco = re.findall(r'^  "?([a-z]+-\d{4}[a-z-]*)"?:', js, re.M)
    assert sorted(POR_ID) == sorted(do_boneco) and len(POR_ID) == 63
    fotos = {f"{id_}{fim}.webp" for id_ in POR_ID for fim in ("", "-giro")}
    fotos |= {f"{p['clube']}-{lado}.webp" for p in CATALOGO for lado in ("casa", "fora")}
    assert {f.name for f in (ESTATICO / "uniformes").iterdir()} == fotos
    por_clube = {(p["clube"], p["raridade"]) for p in CATALOGO}
    # a club's box draws the rarity first: every club needs a piece of each
    assert len(por_clube) == 3 * len({p["clube"] for p in CATALOGO})
    assert all(p["clube"] == p["id"].split("-")[0] and p["ano"] in p["id"] for p in CATALOGO)
    assert all(p["nome"] and p["historia"] for p in CATALOGO)


def test_caixa_cobra_e_guarda_a_peca(banco, ana, balcao, partidas, monkeypatch) -> None:
    dar(banco, ana, 13)
    monkeypatch.setattr(loja, "sortear", lambda pote, garantida: pote[0])  # the first of the box
    achado = balcao.abrir(ana.id, "geral", "a", NOW)
    assert not achado["repetida"] and achado["volta"] == 0 and achado["saldo"] == 10
    assert balcao.colecao(ana.id) == {achado["peca"]} and partidas.saldo(ana.id) == 10
    do_clube = balcao.abrir(ana.id, "bahia", "b", NOW)
    assert POR_ID[do_clube["peca"]]["clube"] == "bahia"
    assert do_clube["saldo"] == 4 and not do_clube["repetida"]
    with pytest.raises(Fechada, match="ingressos"):
        balcao.abrir(ana.id, "flamengo", "c", NOW)
    assert partidas.saldo(ana.id) == do_clube["saldo"]


@pytest.mark.parametrize(
    ("caixa", "peca", "volta"),
    [
        ("geral", "bahia-1931", 1),
        ("geral", "bahia-1934", 2),
        ("geral", "bahia-1988", 3),
        ("bahia", "bahia-1931", 2),
        ("bahia", "bahia-1934", 4),
        ("bahia", "bahia-1988", 6),
    ],
)
def test_repetida_devolve_pela_raridade_e_em_dobro_na_do_clube(
    banco, ana, balcao, partidas, monkeypatch, caixa, peca, volta
) -> None:
    dar(banco, ana, 20)
    ter(banco, ana, peca)
    sempre(monkeypatch, peca)
    achado = balcao.abrir(ana.id, caixa, "a", NOW)
    assert achado["repetida"] and achado["volta"] == volta
    assert achado["saldo"] == 20 - (3 if caixa == "geral" else 6) + volta
    assert partidas.saldo(ana.id) == achado["saldo"]
    assert [e["texto"] for e in partidas.extrato(ana.id)][:2] == [
        "Camisa repetida",
        "Caixa geral" if caixa == "geral" else "Caixa do Bahia",
    ]
    assert partidas.hoje(ana.id, NOW)["ganho"] == 0  # what comes back is no gain of the day


@pytest.mark.parametrize("caixa", ["bahia", "geral", "idolos-bahia", "idolos"])
def test_repetida_so_com_a_raridade_completa(banco, ana, balcao, caixa) -> None:
    """Dono, 22/12: the rarity is drawn as ever; within it, what the account still has not."""
    linha = loja.LINHAS["idolos" if caixa.startswith("idolos") else "camisas"]
    pote = [p for p in linha.pecas if not caixa.endswith("bahia") or p["clube"] == "bahia"]
    falta = Counter(p["raridade"] for p in pote)
    dar(banco, ana, 10_000)
    abertas = 0
    while sum(falta.values()):
        achado = balcao.abrir(ana.id, caixa, f"p{abertas}", NOW)
        raridade = next(p["raridade"] for p in pote if p["id"] == achado["peca"])
        assert achado["repetida"] == (falta[raridade] == 0)
        falta[raridade] -= not achado["repetida"]
        abertas += 1
    with pytest.raises(Fechada, match="todas|todos"):
        balcao.abrir(ana.id, caixa, "mais", NOW)


@pytest.mark.parametrize("linha", ["camisas", "idolos"])
def test_um_clube_cabe_na_semana_de_quem_joga_pouco(linha) -> None:
    """Dono, 22/12: about 20 ingressos a day, a club in 3 to 5 days, on average over the clubs."""
    sorte = random.Random(1)  # noqa: S311
    da = loja.LINHAS[linha]
    gastos = []
    for clube in {p["clube"] for p in da.pecas}:
        for _ in range(300):
            falta = Counter(p["raridade"] for p in da.pecas if p["clube"] == clube)
            gasto = seca = 0
            while sum(falta.values()):
                raridade = "lendaria"
                if seca < loja.GARANTIA:
                    raridade = sorte.choices(list(loja.CHANCES), loja.CHANCES.values())[0]
                gasto += da.precos["clube"] - (0 if falta[raridade] else 2 * da.volta[raridade])
                falta[raridade] -= falta[raridade] > 0
                seca = 0 if raridade == "lendaria" else seca + 1
            gastos.append(gasto)
    assert 3 <= sum(gastos) / len(gastos) / 20 <= 5


@pytest.mark.parametrize("linha", ["camisas", "idolos"])
def test_repetida_nunca_da_lucro(linha) -> None:
    da = loja.LINHAS[linha]
    assert (
        max(da.volta.values()) <= da.precos["geral"]
        and da.precos["clube"] == 2 * da.precos["geral"]
    )


def test_mesmo_pedido_nao_cobra_de_novo(banco, ana, balcao, partidas) -> None:
    dar(banco, ana, 3)  # not enough for a second one
    primeiro = balcao.abrir(ana.id, "geral", "a", NOW)
    assert balcao.abrir(ana.id, "geral", "a", NOW) == primeiro
    assert partidas.saldo(ana.id) == 0 and len(balcao.colecao(ana.id)) == 1


def test_o_pedido_e_de_cada_conta(banco, contas, ana, balcao, partidas) -> None:
    bia = criar(contas, "Bia")
    dar(banco, ana, 10)
    balcao.abrir(ana.id, "geral", "a", NOW)
    with pytest.raises(Fechada):
        balcao.abrir(bia.id, "geral", "a", NOW)
    assert balcao.colecao(bia.id) == set()


def test_abrir_ao_mesmo_tempo_nao_gasta_o_que_nao_tem(
    banco, ana, balcao, partidas, monkeypatch
) -> None:
    dar(banco, ana, 9)
    livres = iter(["abc-1915", "abc-2001", "abc-2004", "abc-2009"])
    monkeypatch.setattr(loja, "sortear", lambda pote, garantida: POR_ID[next(livres)])

    def abrir(i: int) -> bool:
        try:
            balcao.abrir(ana.id, "geral", f"p{i}", NOW)
        except Fechada:
            return False
        return True

    with ThreadPoolExecutor(8) as varios:
        assert sum(varios.map(abrir, range(20))) == 3
    assert partidas.saldo(ana.id) == 0 and len(balcao.colecao(ana.id)) == 3


def test_lendaria_garantida_depois_de_dez(banco, ana, balcao, monkeypatch) -> None:
    dar(banco, ana, 1000)
    pedidas = []

    def azar(pote, garantida):
        pedidas.append(garantida)
        return POR_ID["abc-1915" if garantida else "abc-2004"]

    monkeypatch.setattr(loja, "sortear", azar)
    for i in range(12):  # the two boxes count together
        achado = balcao.abrir(ana.id, "abc" if i % 2 else "geral", f"p{i}", NOW)
        assert achado["seca"] == [*range(1, 11), 0, 1][i]
    assert pedidas == [False] * 10 + [True, False]
    assert balcao.seca(ana.id) == 1


def test_chances() -> None:
    n = 20_000
    tirou = Counter(loja.sortear(CATALOGO, False)["raridade"] for _ in range(n))
    assert {r: round(q / n, 2) for r, q in tirou.items()} == {
        r: pytest.approx(c / 100, abs=0.015) for r, c in loja.CHANCES.items()
    }
    assert {loja.sortear(CATALOGO, True)["raridade"] for _ in range(50)} == {"lendaria"}
    assert len({loja.sortear(CATALOGO, False)["id"] for _ in range(n)}) == 63


def test_colecao_completa_fecha_a_caixa(banco, ana, balcao, partidas) -> None:
    dar(banco, ana, 100)
    ter(banco, ana, *(p["id"] for p in CATALOGO if p["clube"] == "csa"))
    with pytest.raises(Fechada, match="todas"):
        balcao.abrir(ana.id, "csa", "a", NOW)
    assert partidas.saldo(ana.id) == 100
    ter(banco, ana, *(p["id"] for p in CATALOGO if p["clube"] != "csa"))
    with pytest.raises(Fechada, match="todas"):
        balcao.abrir(ana.id, "geral", "a", NOW)


def test_apagar_a_conta_apaga_a_colecao(banco, contas, ana, balcao) -> None:
    from test_partidas import SENHA

    dar(banco, ana, 10)
    balcao.abrir(ana.id, "geral", "a", NOW)
    assert contas.apagar(ana.id, SENHA)
    with closing(sqlite3.connect(banco)) as db:
        assert db.execute("SELECT count(*) FROM conta_caixas").fetchone() == (0,)


# --- a página ---


@pytest.fixture
def visitante(store, mailer, clock):
    from webkit import make_client

    return make_client(store, mailer, clock, CONTAS=True)


@pytest.fixture
def cliente(visitante, mailer):
    from test_web_contas import criar as criar_conta

    criar_conta(visitante, mailer)
    return visitante


def dados(client) -> dict:
    pagina = client.get("/loja").text
    return json.loads(
        re.search(r'<script type="application/json" id="loja">(.*?)</script>', pagina, re.S)[1]
    )


def test_visitante_ve_a_loja_trancada(visitante) -> None:
    pagina = visitante.get("/loja")
    assert pagina.status_code == 200
    assert '<a href="/loja" aria-current="page">Loja</a>' in pagina.text
    assert 'href="/conta/criar"' in pagina.text and "63 camisas históricas" in pagina.text
    assert "Esquadrão de 88" not in pagina.text and "bahia-1988" not in pagina.text
    sem_conta = visitante.post("/loja/abrir", json={"caixa": "geral", "pedido": "a" * 8})
    assert sem_conta.status_code == 401


def test_a_loja_esta_no_menu_so_com_as_contas_ligadas(visitante, store, mailer, clock) -> None:
    from webkit import make_client

    assert '<a href="/loja">Loja</a>' in visitante.get("/jogos").text
    sem = make_client(store, mailer, clock)
    assert "/loja" not in sem.get("/jogos").text and sem.get("/loja").status_code == 404


def test_abrir_pela_pagina(cliente) -> None:
    antes = dados(cliente)
    assert antes["minhas"] == [] and antes["saldo"] == 50 and antes["seca"] == 0
    assert len(antes["pecas"]) == 63 and antes["precos"] == {"geral": 3, "clube": 6}
    feito = cliente.post("/loja/abrir", json={"caixa": "geral", "pedido": "pedido-1"})
    assert feito.status_code == 200 and feito.json()["saldo"] == 47
    depois = dados(cliente)
    assert depois["minhas"] == [feito.json()["peca"]] and depois["saldo"] == 47
    assert "Caixa geral" in cliente.get("/conta").text


def test_pedidos_recusados(cliente, monkeypatch) -> None:
    def abrir(**corpo):
        return cliente.post("/loja/abrir", json={"caixa": "geral", "pedido": "pedido-9"} | corpo)

    assert abrir(caixa="santos").status_code == 422
    assert abrir(pedido="").status_code == 422
    assert abrir(pedido="x" * 200).status_code == 422
    sempre(monkeypatch, "vasco-2003")
    saldos = [abrir(caixa="vasco", pedido=f"pedido-{i}").json()["saldo"] for i in range(2)]
    assert saldos == [44, 40]  # the second one repeated: 2 back
    monkeypatch.setitem(loja.LINHAS["camisas"].precos, "clube", 50)
    recusa = abrir(caixa="vasco")
    assert recusa.status_code == 409
    assert recusa.json() == {"detail": "Faltam 10 ingressos para abrir essa caixa.", "saldo": 40}


def test_outro_site_nao_abre_caixa(cliente) -> None:
    feito = cliente.post(
        "/loja/abrir",
        json={"caixa": "geral", "pedido": "pedido-1"},
        headers={"sec-fetch-site": "cross-site"},
    )
    assert feito.status_code == 403 and dados(cliente)["saldo"] == 50


def test_colecao_para_os_jogos(cliente, visitante) -> None:
    from test_web_contas import outro_aparelho

    assert outro_aparelho(cliente).get("/api/colecao").json() == {
        "conta": False,
        "pecas": [],
        "idolos": [],
    }
    peca = cliente.post("/loja/abrir", json={"caixa": "geral", "pedido": "pedido-1"}).json()["peca"]
    minha = cliente.get("/api/colecao")
    assert minha.json() == {"conta": True, "pecas": [POR_ID[peca]], "idolos": []}
    assert minha.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("jogo", ["mano", "garrincha", "figurinha"])
def test_so_joga_com_a_camisa_quem_a_tem(store, mailer, clock, monkeypatch, jogo) -> None:
    from test_web_contas import criar as criar_conta
    from test_web_contas import outro_aparelho
    from webkit import make_client

    ana = make_client(store, mailer, clock, CONTAS=True, FIGURINHA=True)
    criar_conta(ana, mailer)
    sempre(monkeypatch, "bahia-1988")
    ana.post("/loja/abrir", json={"caixa": "bahia", "pedido": "pedido-1"})
    api = f"/api/jogos/{jogo}/salas"
    corpo = {"apelido": "Ana", "time": "bahia", "bot": "facil"}
    if jogo == "mano":
        corpo["modo"] = "penaltis"

    def vestir(client, sala, uniforme, **mais):
        acao = {"token": sala["token"], "tipo": "uniforme", "uniforme": uniforme, **mais}
        return client.post(f"{api}/{sala['id']}/acao", json=acao)

    sala = ana.post(api, json=corpo).json()
    assert vestir(ana, sala, "bahia-1931").status_code == 422  # not out of a box yet
    assert vestir(ana, sala, "bahia-1988").status_code == 204
    if jogo != "figurinha":  # the bot wears mine too, never one I do not have
        hub = next(h for h in ana.app.state.hubs if getattr(h, "jogo", "") == jogo)
        hub._salas[sala["id"]].sala._jogadores[1].time = "bahia"
        clock.now += timedelta(seconds=1)
        assert vestir(ana, sala, "bahia-1931", do_bot=True).status_code == 422
        assert vestir(ana, sala, "fora").status_code == 204
        clock.now += timedelta(seconds=1)
        assert vestir(ana, sala, "bahia-1988", do_bot=True).status_code == 204
    visitante = outro_aparelho(ana)
    dele = visitante.post(api, json=corpo | {"apelido": "Visita"}).json()
    recusa = vestir(visitante, dele, "bahia-1988")
    assert recusa.status_code == 422 and recusa.json() == {"erro": "not your kit"}
    clock.now += timedelta(seconds=1)
    assert vestir(visitante, dele, "fora").status_code == 204
