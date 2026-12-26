"""The idols' box in the shop: its own price, its own guarantee (docs/features/idolos.md)."""

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing

import pytest

# ruff: noqa: F811 (the fixtures come from test_loja and test_partidas)
from test_loja import (  # noqa: F401 (fixtures)
    ESTATICO,
    ana,
    balcao,
    cliente,
    dar,
    ter,
    visitante,
)
from test_partidas import banco, contas, partidas  # noqa: F401 (fixtures)
from webkit import NOW, make_client

from geral.games.uniformes import e_do_clube
from geral.web import loja
from geral.web.loja import IDOLOS, Fechada

POR_ID = {p["id"]: p for p in IDOLOS}
NO_AR = [p for p in IDOLOS if not p.get("fora")]  # the ones off the air keep only the record


def sempre(monkeypatch, id_: str) -> None:
    monkeypatch.setattr(loja, "sortear", lambda pote, garantida: POR_ID[id_])


def tirar_do_ar(monkeypatch, *ids: str) -> None:
    for id_ in ids:
        monkeypatch.setitem(POR_ID[id_], "fora", True)


def dados(client, pagina: str = "/loja/idolos") -> dict:
    texto = client.get(pagina).text
    return json.loads(
        re.search(r'<script type="application/json" id="loja">(.*?)</script>', texto, re.S)[1]
    )


def test_catalogo_de_idolos_e_o_do_boneco_e_tem_foto() -> None:
    js = (ESTATICO / "idolos.js").read_text()
    assert sorted(p["id"] for p in NO_AR) == sorted(
        re.findall(r'^  "([a-z]+-[a-z]+)": \{ nome', js, re.M)
    )
    fotos = {f"{id_}{fim}.webp" for id_ in (p["id"] for p in NO_AR) for fim in ("", "-giro")}
    assert {f.name for f in (ESTATICO / "idolos").iterdir()} == fotos
    por_clube = Counter((p["clube"], p["raridade"]) for p in NO_AR)
    for clube in {p["clube"] for p in NO_AR}:
        leva = [por_clube[clube, r] for r in ("comum", "rara", "lendaria")]
        assert leva == [2, 2, 1], clube
    for p in NO_AR:
        assert p["clube"] == p["id"].split("-")[0] and p["nome"] and p["ano"] and p["historia"]
        assert e_do_clube(p["clube"], p["camisa"]), p["id"]
    com_festa = re.findall(r'^  "([a-z-]+)": .*festa: ', js, re.M)
    assert {p["id"] for p in NO_AR if p.get("gesto")} == set(com_festa) and len(com_festa) == 12


@pytest.mark.parametrize(
    ("caixa", "idolo", "volta"),
    [
        ("idolos", "bahia-charles", 1),
        ("idolos", "bahia-beijoca", 2),
        ("idolos", "bahia-bobo", 5),
        ("idolos-bahia", "bahia-charles", 2),
        ("idolos-bahia", "bahia-beijoca", 4),
        ("idolos-bahia", "bahia-bobo", 10),
    ],
)
def test_caixa_de_idolos_cobra_e_devolve(
    banco, ana, balcao, partidas, monkeypatch, caixa, idolo, volta
) -> None:
    preco = 5 if caixa == "idolos" else 10
    dar(banco, ana, 2 * preco)
    sempre(monkeypatch, idolo)
    primeiro = balcao.abrir(ana.id, caixa, "a", NOW)
    assert not primeiro["repetida"] and primeiro["saldo"] == preco
    assert balcao.abrir(ana.id, caixa, "a", NOW) == primeiro  # the same request charges once
    segundo = balcao.abrir(ana.id, caixa, "b", NOW)
    assert segundo["repetida"] and segundo["volta"] == volta
    assert segundo["saldo"] == partidas.saldo(ana.id) == volta
    assert balcao.abrir(ana.id, caixa, "b", NOW) == segundo
    assert [e["texto"] for e in partidas.extrato(ana.id)][:2] == [
        "Ídolo repetido",
        "Caixa de ídolos" if caixa == "idolos" else "Caixa de ídolos do Bahia",
    ]


def test_caixa_do_clube_so_traz_idolo_dele(banco, ana, balcao, monkeypatch) -> None:
    dar(banco, ana, 60)
    potes = []

    def primeiro(pote, garantida):
        potes.append({p["id"] for p in pote})
        return pote[0]

    monkeypatch.setattr(loja, "sortear", primeiro)
    balcao.abrir(ana.id, "idolos-abc", "a", NOW)
    balcao.abrir(ana.id, "idolos", "b", NOW)
    assert potes[0] == {i for i in POR_ID if i.startswith("abc-")}
    assert len(potes[1]) == len(NO_AR) - 1  # without the one that came: there are others as rare


def test_idolos_e_camisas_nao_se_misturam(banco, ana, balcao, monkeypatch) -> None:
    dar(banco, ana, 1000)
    ter(banco, ana, "bahia-1931")
    pedidas = []

    def azar(pote, garantida):
        pedidas.append((pote[0] in IDOLOS, garantida))
        comuns = [p for p in pote if p["raridade"] == "comum"]
        return next(p for p in pote if p["raridade"] == "lendaria") if garantida else comuns[0]

    monkeypatch.setattr(loja, "sortear", azar)
    for i in range(11):  # the idols' guarantee counts only their boxes, the two of them
        if i < 6:
            balcao.abrir(ana.id, "geral", f"c{i}", NOW)
        balcao.abrir(ana.id, "idolos-abc" if i % 2 else "idolos", f"i{i}", NOW)
    assert [g for idolo, g in pedidas if idolo] == [False] * 10 + [True]
    assert not any(g for idolo, g in pedidas if not idolo)
    assert balcao.seca(ana.id) == 7 and balcao.seca(ana.id, "idolos") == 0
    # what the matches' rooms read as kits has no idol in it
    assert balcao.colecao(ana.id).isdisjoint(POR_ID) and "bahia-1931" in balcao.colecao(ana.id)
    assert balcao.colecao(ana.id, "idolos") <= set(POR_ID)


def test_quem_tem_todos_os_idolos_do_clube_nao_abre(banco, ana, balcao, partidas) -> None:
    dar(banco, ana, 100)
    with closing(sqlite3.connect(banco)) as db, db:
        db.executemany(
            "INSERT INTO conta_caixas (conta_id, pedido, caixa, peca, repetida, quando)"
            " VALUES (?, ?, 'idolos', ?, 0, '2026-01-01T12:00:00+00:00')",
            [(ana.id, i, i) for i in POR_ID if i.startswith("csa-")],
        )
    with pytest.raises(Fechada, match="todos os ídolos"):
        balcao.abrir(ana.id, "idolos-csa", "a", NOW)
    assert partidas.saldo(ana.id) == 100


def test_idolo_fora_do_ar_nao_sai_e_devolve_a_caixa(
    banco, ana, balcao, partidas, monkeypatch
) -> None:
    dar(banco, ana, 60)
    sempre(monkeypatch, "bahia-bobo")
    monkeypatch.setitem(loja.LINHAS["idolos"].precos, "clube", 40)  # what it cost at first
    balcao.abrir(ana.id, "idolos-bahia", "a", NOW)
    monkeypatch.setitem(loja.LINHAS["idolos"].precos, "clube", 10)
    balcao.abrir(ana.id, "idolos-bahia", "b", NOW)  # repeated: that one was already returned
    assert partidas.saldo(ana.id) == 20
    monkeypatch.undo()
    balcao.devolver_fora(NOW)
    assert partidas.saldo(ana.id) == 20  # nobody is off the air
    tirar_do_ar(monkeypatch, "bahia-bobo")
    for _ in range(2):  # at every start of the app: paid once
        balcao.devolver_fora(NOW)
    assert partidas.saldo(ana.id) == 60  # the 40 paid then, not today's price
    assert partidas.extrato(ana.id)[0]["texto"] == "Ídolo que saiu da loja"
    assert balcao.colecao(ana.id, "idolos") == set()
    # the club is left without a legendary: its box still opens, even when one is due
    monkeypatch.setattr(loja, "GARANTIA", 0)
    achado = balcao.abrir(ana.id, "idolos-bahia", "c", NOW)
    assert achado["peca"] != "bahia-bobo" and achado["peca"].startswith("bahia-")


def test_sorteio_sem_a_raridade_no_pote() -> None:
    pote = [p for p in IDOLOS if p["clube"] == "bahia" and p["raridade"] != "lendaria"]
    saiu = Counter(loja.sortear(pote, False)["raridade"] for _ in range(5000))
    assert saiu["comum"] / 5000 == pytest.approx(65 / 92, abs=0.03)
    assert set(saiu) == {"comum", "rara"}
    assert loja.sortear(pote, True) in pote


# --- a página ---


def test_a_pagina_dos_idolos(cliente) -> None:
    antes = dados(cliente)
    assert len(antes["pecas"]) == 35 and antes["minhas"] == [] and antes["saldo"] == 50
    assert antes["precos"] == {"geral": 5, "clube": 10}
    assert antes["volta"] == {"comum": 1, "rara": 2, "lendaria": 5}
    feito = cliente.post("/loja/abrir", json={"caixa": "idolos", "pedido": "pedido-1"})
    assert feito.status_code == 200 and feito.json()["saldo"] == 45
    assert dados(cliente)["minhas"] == [feito.json()["peca"]]
    camisas = dados(cliente, "/loja")
    assert camisas["minhas"] == [] and camisas["seca"] == 0 and len(camisas["pecas"]) == 63
    assert cliente.get("/api/colecao").json()["pecas"] == []
    errada = cliente.post("/loja/abrir", json={"caixa": "idolos-santos", "pedido": "pedido-2"})
    assert errada.status_code == 422


def test_idolo_fora_do_ar_some_da_pagina(cliente, monkeypatch) -> None:
    tirar_do_ar(monkeypatch, "flamengo-zico")
    assert "flamengo-zico" not in cliente.get("/loja/idolos").text
    assert len(dados(cliente)["pecas"]) == 34


def test_clube_sem_idolo_no_ar_some_da_pagina(cliente, monkeypatch) -> None:
    tirar_do_ar(monkeypatch, *(i for i in POR_ID if i.startswith("csa-")))
    assert "csa" not in {t["slug"] for t in dados(cliente)["clubes"]}
    assert "csa" in {t["slug"] for t in dados(cliente, "/loja")["clubes"]}


def test_nenhum_texto_da_loja_sai_sem_o_valor() -> None:
    """The "Novo" tag once read `${T.nova}`: a placeholder in a plain string, not a template."""
    js = (ESTATICO / "loja.js").read_text()
    assert re.findall(r"'<[^'`\n]*\$\{", js) == []


def test_as_duas_secoes_da_loja(cliente, visitante) -> None:
    for pagina, outra in (("/loja", "/loja/idolos"), ("/loja/idolos", "/loja")):
        texto = cliente.get(pagina).text
        abas = re.search(r'<nav class="abas".*?</nav>', texto, re.S)[0]
        assert f'<a href="{pagina}" aria-current="page"' in abas and f'<a href="{outra}">' in abas
        assert '<a href="/loja" aria-current="page">Loja</a>' in texto  # the site's menu


def test_visitante_ve_os_idolos_trancados(visitante) -> None:
    pagina = visitante.get("/loja/idolos")
    assert pagina.status_code == 200 and "35 ídolos" in pagina.text
    assert "Zico" not in pagina.text and "flamengo-zico" not in pagina.text
    recusa = visitante.post("/loja/abrir", json={"caixa": "idolos", "pedido": "a" * 8})
    assert recusa.status_code == 401


def test_quem_ja_tinha_o_idolo_recebe_quando_a_geral_sobe(
    cliente, monkeypatch, store, mailer, clock
) -> None:
    sempre(monkeypatch, "flamengo-zico")
    cliente.post("/loja/abrir", json={"caixa": "idolos", "pedido": "pedido-1"})
    assert dados(cliente)["saldo"] == 45
    tirar_do_ar(monkeypatch, "flamengo-zico")
    make_client(store, mailer, clock, CONTAS=True)  # the deploy that took him out
    assert dados(cliente)["saldo"] == 50
