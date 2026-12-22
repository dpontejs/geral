"""An idol as the account's portrait (docs/features/idolos.md)."""

import re

import pytest

# ruff: noqa: F811 (the fixtures come from test_loja)
from test_loja import cliente, visitante  # noqa: F401 (fixtures)
from test_loja_idolos import sempre, tirar_do_ar
from test_web_contas import SENHA, outro_aparelho


@pytest.fixture
def com_zico(cliente, monkeypatch):
    sempre(monkeypatch, "flamengo-zico")
    cliente.post("/loja/abrir", json={"caixa": "idolos", "pedido": "pedido-1"})
    return cliente


def topo(client, pagina: str = "/jogos") -> str:
    return re.search(r'<a class="conta-link.*?</a>', client.get(pagina).text, re.S)[0]


def escolher(client, idolo: str):
    return client.post("/conta/retrato", data={"idolo": idolo})


def cabeca(client, pagina: str) -> str:
    return re.search(r'<div class="quem-e">.*?</h1>', client.get(pagina).text, re.S)[0]


def test_o_idolo_vira_o_retrato_no_perfil_na_sala_publica_e_no_topo(com_zico) -> None:
    assert "/idolos/" not in topo(com_zico) and "/idolos/" not in cabeca(com_zico, "/conta")
    feito = escolher(com_zico, "flamengo-zico")
    assert feito.status_code == 200 and feito.url.path == "/conta"
    foto = "/static/geral/idolos/flamengo-zico.webp"
    assert foto in topo(com_zico) and foto in cabeca(com_zico, "/conta")
    visita = outro_aparelho(com_zico)
    assert foto in cabeca(visita, "/jogador/Ana") and "/idolos/" not in topo(visita)
    escolher(com_zico, "")  # back to none
    assert "/idolos/" not in topo(com_zico) + cabeca(visita, "/jogador/Ana")


def test_so_o_idolo_que_a_conta_tem(com_zico) -> None:
    escolher(com_zico, "flamengo-zico")
    for outro in ("vasco-romario", "flamengo-1981", "nada", '"><script>'):
        assert escolher(com_zico, outro).status_code == 400, outro
    assert "flamengo-zico" in topo(com_zico)
    visita = outro_aparelho(com_zico)
    assert escolher(visita, "flamengo-zico").url.path == "/conta"
    assert "/idolos/" not in topo(visita)
    de_fora = com_zico.post(
        "/conta/retrato", data={"idolo": ""}, headers={"sec-fetch-site": "cross-site"}
    )
    assert de_fora.status_code == 403 and "flamengo-zico" in topo(com_zico)


def test_a_prateleira_mostra_os_meus_e_marca_o_escolhido(com_zico) -> None:
    def prateleira() -> str:
        return re.search(
            r'<section[^>]*id="idolos".*?</section>', com_zico.get("/conta").text, re.S
        )[0]

    assert re.findall(r'name="idolo" value="([^"]*)"', prateleira()) == ["flamengo-zico"]
    assert "1 de 35" in prateleira() and 'aria-pressed="false"' in prateleira()
    escolher(com_zico, "flamengo-zico")
    # his own button takes him off
    assert re.findall(r'name="idolo" value="([^"]*)"', prateleira()) == [""]
    assert 'aria-pressed="true"' in prateleira()
    assert 'id="idolos"' not in outro_aparelho(com_zico).get("/jogador/Ana").text


def test_sem_idolo_a_sala_fica_como_era(cliente) -> None:
    assert 'id="idolos"' not in cliente.get("/conta").text


def test_idolo_fora_do_ar_deixa_de_ser_retrato(com_zico, monkeypatch) -> None:
    escolher(com_zico, "flamengo-zico")
    tirar_do_ar(monkeypatch, "flamengo-zico")
    assert "/idolos/" not in topo(com_zico)
    assert "/idolos/" not in cabeca(outro_aparelho(com_zico), "/jogador/Ana")


def test_apagar_a_conta_apaga_o_retrato(com_zico, store) -> None:
    import sqlite3
    from contextlib import closing

    escolher(com_zico, "flamengo-zico")
    com_zico.post("/conta/apagar", data={"senha": SENHA})
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT count(*) FROM conta_retratos").fetchone() == (0,)
