"""The account pages (docs/features/contas.md), behind `CONTAS`."""

import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from webkit import ANA, NOW, make_client

from geral.games.prancheta.sala import Evento as EventoPrancheta
from geral.games.salas import Evento
from geral.web.partidas import DAO_TITULO, JOGOS

SENHA = "bola na rede"
COOKIE = "geral_sessao"


@pytest.fixture
def client(store, mailer, clock):
    return make_client(store, mailer, clock, CONTAS=True)


def outro_aparelho(client):
    """The same site from another browser: no cookies in common."""
    from fastapi.testclient import TestClient

    return TestClient(client.app, base_url="https://geral.test")


def pedido_de(html: str) -> str:
    return re.search(r'name="pedido" value="([^"]+)"', html).group(1)


def pedir(client, email=ANA, apelido="Ana", senha=SENHA):
    return client.post("/conta/criar", data={"email": email, "senha": senha, "apelido": apelido})


def criar(client, mailer, email=ANA, apelido="Ana", senha=SENHA):
    tela = pedir(client, email, apelido, senha)
    assert tela.status_code == 200, tela.text
    return client.post(
        "/conta/confirmar",
        data={"pedido": pedido_de(tela.text), "codigo": mailer.accounts[-1][1]},
    )


def entrar(client, email=ANA, senha=SENHA):
    return client.post("/conta/entrar", data={"email": email, "senha": senha})


def conectado(client, apelido="Ana") -> bool:
    return f"<span>{apelido}</span><b" in client.get("/").text


def sem_pedido(html: str) -> str:
    return re.sub(r'name="pedido" value="[^"]+"', "", html)


def test_criar_confirmar_e_continuar_conectado(client, mailer, clock) -> None:
    assert not conectado(client)
    resposta = criar(client, mailer)
    assert mailer.accounts[0][0] == ANA and mailer.accounts[0][2] == "criar"
    assert resposta.url.path == "/conta" and "Ana" in resposta.text
    clock.now += timedelta(days=60)
    assert conectado(client)
    clock.now += timedelta(days=60)  # 120 days in, but used on the way: still in
    assert conectado(client)
    clock.now += timedelta(days=91)
    assert not conectado(client)
    assert client.get("/conta").status_code == 200  # an expired cookie is just a visitor


def test_cookie_da_sessao(client, mailer) -> None:
    tela = pedir(client)
    resposta = client.post(
        "/conta/confirmar",
        data={"pedido": pedido_de(tela.text), "codigo": mailer.accounts[-1][1]},
        follow_redirects=False,
    )
    assert resposta.status_code == 303
    cookie = resposta.headers["set-cookie"]
    for parte in (f"{COOKIE}=", "HttpOnly", "Max-Age=7776000", "Path=/", "SameSite=lax", "Secure"):
        assert parte in cookie


def test_cookie_inventado_e_so_um_visitante(client) -> None:
    client.cookies.set(COOKIE, "inventado")
    assert client.get("/").status_code == 200
    assert "Criar conta" in client.get("/conta").text


def test_email_com_conta_nao_e_revelado(client, mailer) -> None:
    criar(client, mailer)
    outro = outro_aparelho(client)
    com = pedir(outro, ANA, "Impostor")
    sem = pedir(outro, "bia@example.com", "Bia")
    assert com.status_code == sem.status_code == 200
    assert sem_pedido(com.text).replace(ANA, "X") == sem_pedido(sem.text).replace(
        "bia@example.com", "X"
    )
    assert mailer.accounts[1] == (ANA, None, "ja_tem")
    com = outro.post("/conta/esqueci", data={"email": ANA})
    sem = outro.post("/conta/esqueci", data={"email": "ninguem@example.com"})
    assert com.status_code == sem.status_code == 200
    assert sem_pedido(com.text).replace(ANA, "X") == sem_pedido(sem.text).replace(
        "ninguem@example.com", "X"
    )
    assert "ninguem@example.com" not in [a[0] for a in mailer.accounts]


def test_codigo_errado_deixa_tentar_de_novo_na_mesma_tela(client, mailer) -> None:
    pedido = pedido_de(pedir(client).text)
    certo = mailer.accounts[-1][1]
    errado = "000000" if certo != "000000" else "111111"
    tela = client.post("/conta/confirmar", data={"pedido": pedido, "codigo": errado})
    assert tela.status_code == 400 and "Código errado" in tela.text
    assert pedido_de(tela.text) == pedido
    client.post("/conta/confirmar", data={"pedido": pedido, "codigo": certo})
    assert conectado(client)


def test_apelido_tomado_antes_da_confirmacao_volta_ao_cadastro(client, mailer) -> None:
    pedido = pedido_de(pedir(client, "bia@example.com", "Ana").text)
    codigo = mailer.accounts[-1][1]
    criar(outro_aparelho(client), mailer)
    tela = client.post("/conta/confirmar", data={"pedido": pedido, "codigo": codigo})
    assert tela.status_code == 400
    assert "já é de outra conta" in tela.text and 'action="/conta/criar"' in tela.text
    assert 'value="bia@example.com"' in tela.text  # nothing to type again but the password


@pytest.mark.parametrize(
    ("dados", "erro"),
    [
        ({"email": "ana"}, "e-mail válido"),
        ({"senha": "curta"}, "A senha precisa"),
        ({"apelido": "🔥🔥"}, "letra ou número"),
    ],
)
def test_cadastro_recusado_mantem_o_que_foi_digitado(client, mailer, dados, erro) -> None:
    campos = {"email": ANA, "senha": SENHA, "apelido": "Aninha"} | dados
    tela = client.post("/conta/criar", data=campos)
    assert tela.status_code == 400 and erro in tela.text
    assert f'value="{campos["email"]}"' in tela.text and SENHA not in tela.text
    assert mailer.accounts == []


def test_entrar_e_sair(client, mailer) -> None:
    criar(client, mailer)
    client.post("/conta/sair")
    assert not conectado(client)
    errada = entrar(client, senha="chute errado")
    sem_conta = entrar(client, email="ninguem@example.com")
    assert errada.status_code == sem_conta.status_code == 400
    for tela in (errada, sem_conta):
        assert "E-mail ou senha errados" in tela.text
    entrar(client)
    assert conectado(client)


def test_esqueci_troca_a_senha_e_desconecta_todos(client, mailer) -> None:
    criar(client, mailer)
    outro = outro_aparelho(client)
    pedido = pedido_de(outro.post("/conta/esqueci", data={"email": ANA}).text)
    assert mailer.accounts[-1][2] == "senha"
    outro.post(
        "/conta/nova-senha",
        data={"pedido": pedido, "codigo": mailer.accounts[-1][1], "senha": "senha novinha"},
    )
    assert conectado(outro) and not conectado(client)
    assert entrar(client).status_code == 400
    entrar(client, senha="senha novinha")
    assert conectado(client)


def test_trocar_a_senha_no_perfil_desconecta_os_outros(client, mailer) -> None:
    criar(client, mailer)
    outro = outro_aparelho(client)
    entrar(outro)
    recusa = client.post("/conta/senha", data={"atual": "chute", "nova": "senha novinha"})
    assert recusa.status_code == 400 and conectado(outro)
    client.post("/conta/senha", data={"atual": SENHA, "nova": "senha novinha"})
    assert conectado(client) and not conectado(outro)


def test_trocar_o_apelido(client, mailer) -> None:
    criar(outro_aparelho(client), mailer, "bia@example.com", "Bia")
    criar(client, mailer)
    recusa = client.post("/conta/apelido", data={"apelido": "BIA"})
    assert recusa.status_code == 400 and conectado(client, "Ana")
    client.post("/conta/apelido", data={"apelido": "Aninha"})
    assert conectado(client, "Aninha")


def test_apagar_conta_libera_o_apelido(client, mailer) -> None:
    criar(client, mailer)
    assert client.post("/conta/apagar", data={"senha": "chute"}).status_code == 400
    assert conectado(client)
    client.post("/conta/apagar", data={"senha": SENHA})
    assert not conectado(client)
    criar(client, mailer, "bia@example.com", "Ana")
    assert conectado(client)


@pytest.mark.parametrize("rota", ["apelido", "senha", "apagar"])
def test_visitante_no_perfil_vai_para_a_entrada(client, rota) -> None:
    resposta = client.post(f"/conta/{rota}", follow_redirects=False)
    assert resposta.status_code == 303 and resposta.headers["location"] == "/conta"


def test_falha_no_envio_avisa_e_nao_conta(client, mailer, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.contas_store.CADASTROS_POR_DIA", 1)
    mailer.fail = True
    tela = pedir(client)
    assert tela.status_code == 502 and "Não conseguimos enviar" in tela.text
    mailer.fail = False
    criar(client, mailer)
    assert conectado(client)


def test_falha_no_envio_do_esqueci_nao_revela_a_conta(client, mailer) -> None:
    criar(client, mailer)
    mailer.fail = True
    outro = outro_aparelho(client)
    assert outro.post("/conta/esqueci", data={"email": ANA}).status_code == 200


def test_limite_de_entradas(client, mailer, clock) -> None:
    criar(client, mailer)
    client.post("/conta/sair")
    for _ in range(10):
        assert entrar(client, senha="chute errado").status_code == 400
    assert entrar(client).status_code == 429  # even the right one, for now
    clock.now += timedelta(minutes=15)
    entrar(client)
    assert conectado(client)


def test_limite_de_entradas_da_rede(client) -> None:
    respostas = [entrar(client, f"p{i}@example.com").status_code for i in range(61)]
    assert respostas == [400] * 60 + [429]


def test_limite_de_codigos_por_email_e_por_rede(client, mailer) -> None:
    for i in range(3):
        assert pedir(client, ANA, f"Ana {i}").status_code == 200
    assert pedir(client, ANA, "Ana 4").status_code == 429
    for i in range(11):  # the network's 5th to 15th
        assert pedir(client, f"p{i}@example.com", f"Pessoa {i}").status_code == 200
    assert pedir(client, "carla@example.com", "Carla").status_code == 429


def test_cadastro_recusado_nao_gasta_o_limite(client) -> None:
    for _ in range(8):
        assert pedir(client, apelido="A").status_code == 400
    assert pedir(client).status_code == 200


def test_teto_do_dia(client, mailer, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.contas_store.CODIGOS_POR_DIA", 1)
    monkeypatch.setattr("geral.web.contas_store.CADASTROS_POR_DIA", 1)
    pedir(client)
    assert pedir(client, "bia@example.com", "Bia").status_code == 429
    assert client.post("/conta/esqueci", data={"email": ANA}).status_code == 429
    assert len(mailer.accounts) == 1


@pytest.mark.parametrize("pagina", ["/conta", "/conta/criar", "/conta/esqueci"])
def test_paginas_nao_ficam_em_cache(client, pagina) -> None:
    resposta = client.get(pagina)
    assert resposta.status_code == 200 and resposta.headers["cache-control"] == "no-store"


def test_quem_entrou_nao_ve_cadastro(client, mailer) -> None:
    criar(client, mailer)
    assert client.get("/conta/criar").url.path == "/conta"


def test_desligada_nao_existe(store, mailer, clock) -> None:
    client = make_client(store, mailer, clock)
    assert client.get("/conta").status_code == 404
    assert client.post("/conta/entrar").status_code == 404
    inicio = client.get("/").text
    assert "/conta" not in inicio and "cookies que usa" in inicio  # geral_de is always there


def test_rodape_avisa_do_cookie(client) -> None:
    assert "cookie" in client.get("/").text and "sem cookies" not in client.get("/").text


def test_limite_de_codigos_da_rede_por_dia(client, clock, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.contas_store.CADASTROS_POR_DIA", 99)
    for i in range(20):
        assert pedir(client, f"p{i}@example.com", f"Pessoa {i}").status_code == 200
        clock.now += timedelta(hours=1)
    assert pedir(client, "outra@example.com", "Outra").status_code == 429


def test_recarregar_a_tela_do_codigo_nao_manda_outro(client, mailer) -> None:
    for rota, dados in (
        ("criar", {"email": ANA, "senha": SENHA, "apelido": "Ana"}),
        ("esqueci", {"email": ANA}),
    ):
        ida = client.post(f"/conta/{rota}", data=dados, follow_redirects=False)
        assert ida.status_code == 303
        tela = client.get(ida.headers["location"])
        assert tela.status_code == 200 and "Código" in tela.text
    assert len(mailer.accounts) == 1


@pytest.mark.parametrize("rota", ["confirmar", "nova-senha", "entrar", "sair", "senha", "apagar"])
def test_abrir_o_endereco_de_um_formulario_leva_a_conta(client, rota) -> None:
    resposta = client.get(f"/conta/{rota}")
    assert resposta.status_code == 200 and resposta.url.path == "/conta"


@pytest.mark.parametrize(
    "cabecalhos", [{"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://outro.example"}]
)
def test_outro_site_nao_entra_nem_sai_por_ninguem(client, mailer, cabecalhos) -> None:
    criar(client, mailer)
    dados = {"email": ANA, "senha": SENHA}
    for rota in ("sair", "entrar"):
        resposta = client.post(
            f"/conta/{rota}", data=dados, headers=cabecalhos, follow_redirects=False
        )
        assert resposta.status_code == 403 and "set-cookie" not in resposta.headers
    assert conectado(client)
    client.post("/conta/sair", headers={"Origin": "https://geral.test"})
    assert not conectado(client)


def test_erro_aponta_o_campo(client) -> None:
    tela = pedir(client, email="ana").text
    assert re.search(r'<input name="email"[^>]*aria-invalid="true"[^>]*autofocus', tela)
    assert tela.count("aria-invalid") == 1


def test_renovar_com_o_banco_ocupado_nao_quebra_a_pagina(client, mailer, clock, store) -> None:
    criar(client, mailer)
    clock.now += timedelta(days=2)
    with closing(sqlite3.connect(store.path, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")  # reads go on, writes wait
        assert client.get("/jogos").status_code == 200
        db.execute("ROLLBACK")
    assert "set-cookie" in client.get("/jogos").headers  # renewed on the next page


# --- the rooms -------------------------------------------------------------------------------

RECUSA = {"erro": "nickname belongs to an account"}
SALAS = {
    "mano": {"modo": "penaltis"},
    "mano/torneios": {},
    "garrincha": {},
    "garrincha/torneios": {},
    "figurinha": {},
    "leilao": {},
    "linha": {},
    "botao": {},
    "prancheta": {"rodadas": 1},
}


@pytest.fixture
def jogos(store, mailer, clock):
    """Every online game on; Ana has an account and is signed in."""
    ligados = dict.fromkeys(
        (
            "CONTAS",
            "GARRINCHA",
            "FIGURINHA",
            "LEILAO",
            "LINHA",
            "BOTAO",
            "MANO_TORNEIO",
            "GARRINCHA_TORNEIO",
        ),
        True,
    )
    client = make_client(store, mailer, clock, **ligados)
    criar(client, mailer)
    return client


def abrir(client, jogo: str, apelido: str):
    corpo = {"apelido": apelido, "publica": True} | SALAS[jogo]
    if jogo != "prancheta":
        corpo["time"] = "flamengo"
    return client.post(f"/api/jogos/{jogo}/salas", json=corpo)


def chegar(client, jogo: str, sala: str, como: str, apelido: str):
    corpo = {"apelido": apelido}
    if como == "entrar" and jogo != "prancheta":
        corpo["time"] = "vasco"
    return client.post(f"/api/jogos/{jogo}/salas/{sala}/{como}", json=corpo)


@pytest.mark.parametrize("jogo", SALAS)
def test_apelido_de_conta_e_so_dela(jogos, jogo) -> None:
    visitante = outro_aparelho(jogos)
    for parecido in ("Ana", " ANA ", "aná"):
        recusa = abrir(visitante, jogo, parecido)
        assert recusa.status_code == 422 and recusa.json() == RECUSA
    sala = abrir(visitante, jogo, "Bia").json()["id"]
    recusa = chegar(visitante, jogo, sala, "entrar", "Ana")
    assert recusa.status_code == 422 and recusa.json() == RECUSA
    assert chegar(jogos, jogo, sala, "entrar", "Ana").status_code == 200
    assert abrir(jogos, jogo, "Ana").status_code == 201


@pytest.mark.parametrize("jogo", [j for j in SALAS if j != "prancheta"])
def test_apelido_de_conta_na_arquibancada(jogos, jogo) -> None:
    visitante = outro_aparelho(jogos)
    sala = abrir(visitante, jogo, "Bia").json()["id"]
    recusa = chegar(visitante, jogo, sala, "assistir", "Ana")
    assert recusa.status_code == 422 and recusa.json() == RECUSA


@pytest.mark.parametrize("jogo", SALAS)
def test_visitante_joga_tudo_sem_conta(jogos, jogo) -> None:
    visitante = outro_aparelho(jogos)
    pagina = "linha-de-passe" if jogo == "linha" else jogo.partition("/")[0]
    assert visitante.get(f"/jogos/{pagina}").status_code == 200
    assert abrir(visitante, jogo, "🔥🔥").status_code == 201  # as before the accounts
    sala = abrir(visitante, jogo, "Bia").json()["id"]
    assert chegar(visitante, jogo, sala, "entrar", "Caio").status_code == 200


def test_sala_com_corpo_ruim_continua_422(jogos) -> None:
    assert jogos.post("/api/jogos/mano/salas", json=["Ana"]).status_code == 422
    assert jogos.post("/api/jogos/mano/salas", json={"apelido": 7}).status_code == 422
    assert jogos.post("/api/jogos/mano/salas", content=b"{").status_code == 422


def test_apelido_vai_na_pagina_para_preencher_o_campo(jogos) -> None:
    assert '<body data-apelido="Ana" data-conta="1">' in jogos.get("/jogos/mano").text
    assert "<body>" in outro_aparelho(jogos).get("/jogos/mano").text


def test_banco_travado_nao_para_quem_joga(jogos, store) -> None:
    visitante = outro_aparelho(jogos)
    sala = abrir(visitante, "mano", "Bia").json()["id"]
    with closing(sqlite3.connect(store.path, isolation_level=None)) as db:
        db.execute("BEGIN EXCLUSIVE")
        assert chegar(visitante, "mano", sala, "entrar", "Caio").status_code == 200
        db.execute("ROLLBACK")


# --- the matches -----------------------------------------------------------------------------


def hub_de(client, jogo: str):
    """The live hub behind a game's API (the tests end matches by hand)."""
    return next(h for h in client.app.state.hubs if h.router.prefix == f"/api/jogos/{jogo}")


def acabar(client, jogo: str, sala: str, apelidos: list[str], partida: int = 1) -> None:
    """The room announces its end: the first one won."""
    hub = hub_de(client, jogo)
    sumula: dict = {"id": f"{sala}-{partida}", "sala": sala}
    if jogo.endswith("torneios"):
        campeao = {"apelido": apelidos[0], "bot": False, "time": "abc", "time_nome": "ABC"}
        sumula |= {"id": f"{sala}-t", "tipo": "torneio", "campeao": campeao}
    else:
        sumula["jogadores"] = [
            {"apelido": a, "bot": False, "pontos": 9 - i} for i, a in enumerate(apelidos)
        ]
        if jogo == "prancheta":  # with each one's own number in the room
            na_sala = {j.apelido: j.id for j in hub._salas[sala].sala._todos.values()}
            for j in sumula["jogadores"]:
                j["id"] = na_sala[j["apelido"]]
        if jogo != "prancheta":
            sumula["campeao" if jogo in ("figurinha", "leilao") else "vencedor"] = 0
    evento = EventoPrancheta if jogo == "prancheta" else Evento
    hub._entregar(hub._salas[sala], [evento("fim", {"sumula": sumula})])


def numeros(client) -> str:
    achado = re.search(r'<table class="numeros".*?</table>', client.get("/conta").text, re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", achado.group(0))) if achado else ""


@pytest.mark.parametrize("jogo", SALAS)
def test_partida_conta_para_quem_estava_conectado(jogos, jogo) -> None:
    assert numeros(jogos) == ""  # nothing yet: no empty table
    visitante = outro_aparelho(jogos)
    sala = abrir(visitante, jogo, "Bia").json()["id"]
    # signed in, under another nickname: it still counts
    assert chegar(jogos, jogo, sala, "entrar", "Craque").status_code == 200
    acabar(jogos, jogo, sala, ["Craque", "Bia"])
    linha = numeros(jogos)
    nome = JOGOS[jogo.partition("/")[0]]
    titulos = 1 if jogo in ("figurinha", "leilao", "mano/torneios", "garrincha/torneios") else 0
    partidas = 0 if jogo.endswith("torneios") else 1
    assert f"{nome} {partidas} {partidas} {titulos} 0" in linha


def test_visitante_nao_soma_para_ninguem(jogos) -> None:
    visitante = outro_aparelho(jogos)
    sala = abrir(visitante, "mano", "Bia").json()["id"]
    assert chegar(visitante, "mano", sala, "entrar", "Caio").status_code == 200
    acabar(jogos, "mano", sala, ["Bia", "Caio"])
    assert numeros(jogos) == ""


def test_ranking_mostra_o_apelido_atual(jogos) -> None:
    visitante = outro_aparelho(jogos)
    sala = abrir(jogos, "figurinha", "Ana").json()["id"]
    chegar(visitante, "figurinha", sala, "entrar", "Bia")
    acabar(jogos, "figurinha", sala, ["Ana", "Bia"])
    jogos.post("/conta/apelido", data={"apelido": "Aninha"})
    ranking = hub_de(jogos, "figurinha").campeoes()["apelidos"]
    assert ranking == [{"apelido": "Aninha", "titulos": 1, "conta": True}]


def test_falha_ao_contar_nao_derruba_a_sala(jogos, monkeypatch) -> None:
    sala = abrir(jogos, "mano", "Ana").json()["id"]
    hub = hub_de(jogos, "mano")
    monkeypatch.setattr(hub.partidas, "registrar", lambda *a: 1 / 0)
    acabar(jogos, "mano", sala, ["Ana", "Bia"])
    assert hub.viva(sala) and hub.sumula(sala)


def test_partida_de_verdade_do_comeco_ao_wo(jogos, clock) -> None:
    """The room's own súmula, not a made-up one: both signed in, one walks out."""

    def agir(quem, tipo, **campos) -> None:
        clock.now += timedelta(seconds=1)
        corpo = {"token": quem["token"], "tipo": tipo, **campos}
        resposta = jogos.post(f"/api/jogos/mano/salas/{sala}/acao", json=corpo)
        assert resposta.status_code == 204, resposta.text

    visitante = outro_aparelho(jogos)
    ana = abrir(jogos, "mano", " Ana ").json()
    sala = ana["id"]
    bia = chegar(visitante, "mano", sala, "entrar", "Bia").json()
    agir(bia, "time", time="vasco")  # the host locked hers on creating
    for quem in (ana, bia):
        agir(quem, "uniforme", uniforme="casa")
        agir(quem, "pronto")
    agir(bia, "sair")
    assert "Mano a Mano 1 1 0 0" in numeros(jogos)


def test_apelido_que_vagou_na_prancheta_nao_leva_a_partida(jogos) -> None:
    """Ana plays as "Craque" and leaves; a visitor takes the nickname before the game ends."""

    def agir(quem, tipo, **campos) -> None:
        corpo = {"token": quem["token"], "tipo": tipo, **campos}
        resposta = jogos.post(f"/api/jogos/prancheta/salas/{sala}/acao", json=corpo)
        assert resposta.status_code == 204, resposta.text

    visitante = outro_aparelho(jogos)
    bia = abrir(visitante, "prancheta", "Bia").json()
    sala = bia["id"]
    ana = chegar(jogos, "prancheta", sala, "entrar", "Craque").json()
    chegar(visitante, "prancheta", sala, "entrar", "Caio")
    agir(bia, "comecar")
    agir(ana, "sair")
    assert chegar(visitante, "prancheta", sala, "entrar", "Craque").status_code == 200
    hub = hub_de(jogos, "prancheta")
    hub._entregar(hub._salas[sala], hub._salas[sala].sala.encerrar(hub._now()))
    assert "Prancheta 1 0 0 0" in numeros(jogos)


# --- the trophy room -------------------------------------------------------------------------


def ganhar(jogos, jogo: str, vezes: int = 1, quando=None) -> list[str]:
    """Ana's titles, straight into her account's matches; their súmulas' ids."""
    hub, conta = hub_de(jogos, jogo), hub_de(jogos, jogo).partidas
    ids = []
    for i in range(vezes):
        id_ = f"{jogo[0]}{i:05d}-{1 if jogo == 'figurinha' else 't'}"
        if jogo == "figurinha":
            gente = [{"apelido": a, "bot": False} for a in ("Ana", "Bia")]
            sumula = {"id": id_, "rodadas": [[{"a": 0, "b": 1}]], "jogadores": gente, "campeao": 0}
        else:
            sumula = {"id": id_, "tipo": "torneio", "campeao": {"apelido": "Ana", "bot": False}}
        conta.registrar(jogo, sumula, {0: 1}, (quando or hub._now()) + timedelta(minutes=i))
        ids.append(id_)
    return ids


def test_sala_de_trofeus_mostra_cada_titulo_com_a_sumula(jogos) -> None:
    # 01:30 UTC of the 11th is still the 10th in Brasília
    ganhar(jogos, "figurinha", 2, quando=datetime(2026, 11, 11, 1, 30, tzinfo=UTC))
    ganhar(jogos, "mano")
    pagina = outro_aparelho(jogos).get("/jogador/Ana")  # anyone sees it
    assert pagina.status_code == 200
    assert "3 títulos" in pagina.text and "2 vitórias em 2 partidas online" in pagina.text
    assert pagina.text.count("trofeus/figurinha.png") == 2
    for link in (
        "/jogos/figurinha/s/f00000-1",
        "/jogos/figurinha/s/f00001-1",
        "/jogos/mano/t/m00000",
    ):
        assert f'href="{link}"' in pagina.text
    assert "10/11" in pagina.text and "11/11" not in pagina.text


def test_sala_vazia_convida_a_jogar(jogos) -> None:
    pagina = jogos.get("/jogador/Ana").text
    assert "Nenhum título ainda" in pagina
    for jogo in ("figurinha", "garrincha", "mano"):
        assert f'href="/jogos/{jogo}"' in pagina


def test_muitos_titulos_mostram_os_recentes_e_o_resto_em_numero(jogos) -> None:
    ids = ganhar(jogos, "figurinha", 17)
    pagina = jogos.get("/jogador/Ana").text
    assert pagina.count("trofeus/figurinha.png") == 12 and "+ 5" in pagina
    assert ids[-1] in pagina and ids[0] not in pagina
    assert "17 títulos" in pagina


def test_sala_publica_nao_mostra_email_nem_bots(jogos) -> None:
    bot = {"id": "b-1", "jogadores": [{"apelido": "Ana"}, {"apelido": "Z", "bot": True}]}
    hub_de(jogos, "mano").partidas.registrar("mano", bot | {"vencedor": 0}, {0: 1}, NOW)
    pagina = outro_aparelho(jogos).get("/jogador/Ana").text
    assert ANA not in pagina and "bot" not in pagina.casefold().split("<main")[1]
    assert "Nenhuma partida online ainda" in pagina


def test_grafia_do_apelido_leva_a_pagina_certa(jogos) -> None:
    assert jogos.get("/jogador/ANA", follow_redirects=False).headers["location"] == "/jogador/Ana"
    assert jogos.get("/jogador/ninguem").status_code == 404
    jogos.post("/conta/apelido", data={"apelido": "Zé/10 ?"})
    achada = jogos.get("/jogador/z%C3%A910")
    assert achada.status_code == 200 and "Zé/10 ?" in achada.text


def test_ranking_leva_a_sala_de_quem_tem_conta(jogos) -> None:
    visitante = outro_aparelho(jogos)
    sala = abrir(jogos, "figurinha", "Ana").json()["id"]
    chegar(visitante, "figurinha", sala, "entrar", "Bia")
    acabar(jogos, "figurinha", sala, ["Ana", "Bia"])
    acabar(jogos, "figurinha", sala, ["Bia", "Ana"], partida=2)
    pagina = visitante.get("/jogos/figurinha").text
    assert 'href="/jogador/Ana"' in pagina and "/jogador/Bia" not in pagina
    assert '/jogador/Ana"' in jogos.get("/conta").text


@pytest.mark.parametrize("ligado", [False, True])
def test_linha_de_passe_desligada_nao_aparece_na_conta(store, mailer, clock, ligado) -> None:
    client = make_client(store, mailer, clock, CONTAS=True, LEILAO=True, LINHA=ligado)
    criar(client, mailer)
    conta = client.get("/conta").text
    assert ("Linha de Passe" in conta) == ligado and "Leilão" in conta


@pytest.mark.parametrize("ligado", [False, True])
def test_futebol_de_botao_desligado_nao_aparece_na_conta(store, mailer, clock, ligado) -> None:
    client = make_client(store, mailer, clock, CONTAS=True, LEILAO=True, BOTAO=ligado)
    criar(client, mailer)
    conta = client.get("/conta").text
    assert ("Futebol de Botão 8 (+3 se vencer)" in conta) == ligado and "Leilão" in conta


@pytest.mark.parametrize("ligado", [False, True])
def test_jogo_desligado_nao_aparece_na_conta(store, mailer, clock, ligado) -> None:
    """The Leilão behind its flag: no shelf whose "Jogar" is a 404, nor its price."""
    client = make_client(store, mailer, clock, CONTAS=True, LEILAO=ligado)
    criar(client, mailer)
    conta = client.get("/conta").text
    assert "Figurinha 12 (+4 se vencer)" in conta
    assert ("Leilão" in conta) == ligado
    assert ("/jogos/leilao" in conta) == ligado


def test_todo_titulo_tem_a_sua_peca() -> None:
    pasta = Path(__file__).resolve().parents[1] / "src/geral/static/geral/trofeus"
    assert [j for j in DAO_TITULO if not (pasta / f"{j}.png").exists()] == []
