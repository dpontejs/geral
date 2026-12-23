"""The link with the Hachibu and its webhook on the site (docs/features/ingressos-hachibu.md)."""

import base64
import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from test_web_contas import criar, entrar, outro_aparelho, pedido_de, pedir
from webkit import NOW, make_client

SEGREDO = "s" * 32
HACHIBU = "https://hachibu.test"
PORTADOR = {"Authorization": f"Bearer {SEGREDO}"}
ALUNO = 7


@pytest.fixture
def client(store, mailer, clock):
    return make_client(
        store, mailer, clock, CONTAS=True, HACHIBU_SECRET=SEGREDO, HACHIBU_URL=HACHIBU
    )


def ticket(aluno=ALUNO, vale=timedelta(minutes=10), segredo=SEGREDO) -> str:
    dados = {"aluno": aluno, "email": "d•••@gmail.com", "vence": int((NOW + vale).timestamp())}
    corpo = base64.urlsafe_b64encode(json.dumps(dados).encode()).rstrip(b"=")
    return f"{corpo.decode()}.{hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()}"


def abrir(client, t=None):
    return client.get("/conta/hachibu", params={"t": t or ticket()})


def confirmar(client, tela: str):
    """The confirmation's button, with what that page showed."""
    par = tela.partition('name="par" value="')[2].partition('"')[0]
    dados = {"acao": "ligar", "par": par}
    return client.post("/conta/hachibu", data=dados, follow_redirects=False)


def ligar(client):
    return confirmar(client, abrir(client).text)


def treino(client, sessao=1, data="2026-11-10", aluno=ALUNO):
    corpo = {"aluno": aluno, "sessao": sessao, "data": data}
    return client.post("/api/hachibu/treinos", json=corpo, headers=PORTADOR)


def vinculo(client, aluno=ALUNO):
    return client.get(f"/api/hachibu/vinculo/{aluno}", headers=PORTADOR).json()["apelido"]


def saldo(client) -> str:
    return client.get("/").text.partition('title="Seus ingressos">')[2].partition("</svg>")[2][:3]


@pytest.mark.parametrize("cabecalhos", [{}, {"Authorization": "Bearer errado"}])
def test_segredo_errado_401(client, mailer, cabecalhos) -> None:
    criar(client, mailer)
    ligar(client)
    corpo = {"aluno": ALUNO, "sessao": 1, "data": "2026-11-10"}
    respostas = [
        client.post("/api/hachibu/treinos", json=corpo, headers=cabecalhos),
        client.get(f"/api/hachibu/vinculo/{ALUNO}", headers=cabecalhos),
        client.delete(f"/api/hachibu/vinculo/{ALUNO}", headers=cabecalhos),
    ]
    assert [r.status_code for r in respostas] == [401] * 3
    assert (vinculo(client), saldo(client)) == ("Ana", "50<")


def test_treino_responde_204_sempre(client, mailer) -> None:
    assert treino(client).status_code == 204  # nobody is linked
    criar(client, mailer)
    ligar(client)
    respostas = [treino(client, s) for s in (1, 1, 2, 3)]  # repeated, and over the cap
    assert [r.status_code for r in respostas] == [204] * 4
    assert saldo(client) == "80<"
    assert treino(client, data="ontem").status_code == 422


def test_desligar(client, mailer) -> None:
    criar(client, mailer)
    ligar(client)
    assert client.delete(f"/api/hachibu/vinculo/{ALUNO}", headers=PORTADOR).status_code == 204
    assert vinculo(client) is None


def test_ligar_exige_login_e_confirmacao(client, mailer) -> None:
    criar(client, mailer)
    outro = outro_aparelho(client)
    tela = abrir(outro)
    assert 'action="/conta/entrar"' in tela.text
    assert "d•••@gmail.com" in tela.text
    # confirming without an account changes nothing
    assert outro.post("/conta/hachibu", data={"acao": "ligar"}).status_code == 200
    assert vinculo(client) is None

    tela = entrar(outro)
    assert tela.url.path == "/conta/hachibu"
    assert "Ana" in tela.text and "d•••@gmail.com" in tela.text
    assert vinculo(client) is None  # opening the page links nothing

    fim = confirmar(outro, tela.text)
    assert (fim.status_code, fim.headers["location"]) == (303, f"{HACHIBU}/perfil?geral=ligada")
    assert vinculo(client) == "Ana"
    assert entrar(outro).url.path == "/conta"  # the ticket is spent


def test_quem_cria_a_conta_volta_para_a_confirmacao(client, mailer) -> None:
    abrir(client)
    tela = pedir(client)
    codigo = {"pedido": pedido_de(tela.text), "codigo": mailer.accounts[-1][1]}
    assert client.post("/conta/confirmar", data=codigo).url.path == "/conta/hachibu"


def test_so_liga_o_que_a_tela_mostrou(client, mailer) -> None:
    """Another link or another account, opened in a second tab, asks again instead of linking."""
    criar(client, mailer)
    tela = abrir(client).text
    abrir(client, ticket(aluno=666))
    fim = confirmar(client, tela)
    assert fim.headers["location"] == "/conta/hachibu"
    assert (vinculo(client), vinculo(client, 666)) == (None, None)

    tela = abrir(client).text
    client.post("/conta/sair")
    criar(client, mailer, "bia@example.com", "Bia")
    assert confirmar(client, tela).headers["location"] == "/conta/hachibu"
    assert vinculo(client) is None


def test_cookie_do_ticket(client) -> None:
    r = client.get("/conta/hachibu", params={"t": ticket()}, follow_redirects=False)
    cookie = r.headers["set-cookie"].lower()
    for parte in ("httponly", "secure", "samesite=lax", "max-age=600"):
        assert parte in cookie, parte


def test_agora_nao(client, mailer) -> None:
    criar(client, mailer)
    abrir(client)
    fim = client.post("/conta/hachibu", data={"acao": "recusar"}, follow_redirects=False)
    assert fim.headers["location"] == f"{HACHIBU}/perfil"
    assert vinculo(client) is None
    assert client.get("/conta/hachibu").status_code == 400  # the ticket is gone


def test_ticket_vencido_ou_adulterado_nao_liga(client, mailer, clock) -> None:
    criar(client, mailer)
    for ruim in (ticket(vale=-timedelta(minutes=1)), ticket(segredo="x" * 32), "nada"):
        tela = abrir(client, ruim)
        assert tela.status_code == 400
        assert "Volte ao Hachibu e tente de novo" in tela.text
    abrir(client)
    clock.now += timedelta(minutes=11)  # it expired with the page open
    assert client.post("/conta/hachibu", data={"acao": "ligar"}).status_code == 400
    assert vinculo(client) is None


def test_outro_site_nao_confirma(client, mailer) -> None:
    criar(client, mailer)
    abrir(client)
    fora = {"sec-fetch-site": "cross-site"}
    resposta = client.post("/conta/hachibu", data={"acao": "ligar"}, headers=fora)
    assert (resposta.status_code, vinculo(client)) == (403, None)


def test_aviso_nas_paginas_certas(client, mailer) -> None:
    criar(client, mailer)
    ligar(client)
    treino(client, 1)
    treino(client, 2)
    assert 'id="boas-vindas"' in client.get("/").text
    assert 'id="aviso-hachibu"' not in client.get("/").text  # one at a time
    client.post("/conta/boas-vindas")
    for rota in ("/", "/jogos", "/conta"):
        tela = client.get(rota).text
        assert "2 treinos no Hachibu" in tela and "+30 ingressos" in tela, rota
    for rota in ("/jogos/mano-a-mano", "/loja", "/conta/ajustes"):
        assert 'id="aviso-hachibu"' not in client.get(rota).text, rota
    ate = int(client.get("/").text.partition('data-ate="')[2].partition('"')[0])
    treino(client, 3, "2026-11-11")
    assert client.post("/conta/hachibu/visto", json={"ate": ate}).status_code == 204
    assert "1 treino no Hachibu" in client.get("/").text
    assert 'id="aviso-hachibu"' not in outro_aparelho(client).get("/").text


def test_visto_sem_conta_nao_quebra(client) -> None:
    assert client.post("/conta/hachibu/visto", json={"ate": 1}).status_code == 204


@pytest.mark.parametrize("falta", ["HACHIBU_SECRET", "HACHIBU_URL", "CONTAS"])
def test_sem_configuracao_nao_existe(store, mailer, clock, falta) -> None:
    config = {"CONTAS": True, "HACHIBU_SECRET": SEGREDO, "HACHIBU_URL": HACHIBU}
    vazio = False if falta == "CONTAS" else ""  # Ansible writes an empty line, not none
    client = make_client(store, mailer, clock, **(config | {falta: vazio}))
    assert abrir(client).status_code == 404
    assert treino(client).status_code in (404, 405)
