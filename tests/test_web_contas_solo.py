"""The solo games and the duel by link count for who is signed in (partidas-da-conta.md)."""

import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest
import test_web_carreira as carreira
import test_web_craque as craque
import test_web_setea0 as setea0
import test_web_velha as velha
import test_web_velha_partidas as duelo
from test_web_contas import SENHA, criar, numeros, outro_aparelho
from test_web_setea0 import publicado  # noqa: F401 (a fixture)
from webkit import ANA, make_client

from geral.games import onde_jogou, quem_e
from geral.games.velha.base import answers


@pytest.fixture
def ana(store, mailer, clock):
    """Signed in, on a day with every daily game."""
    clock.now = craque.DAY
    client = make_client(store, mailer, clock, CONTAS=True)
    criar(client, mailer)
    return client


def solo(client, pagina: str = "/conta") -> str:
    achado = re.search(r'<table class="numeros solo".*?</table>', client.get(pagina).text, re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", achado.group(0))) if achado else ""


def chutar(client, certo: bool = True, edicao: str = "geral"):
    do_dia = craque.today(edicao)
    chute = do_dia.nome if certo else "Z" * len(do_dia.answer)
    guesses = [chute] * (1 if certo else 6)
    resposta = client.post(f"{craque.API}/{edicao}/9", json={"guesses": guesses})
    assert resposta.status_code == 200 and resposta.json()["over"]


def test_jogo_do_dia_conta_uma_vez(ana) -> None:
    assert solo(ana) == ""
    chutar(ana)
    chutar(ana)  # the page reopened
    assert "Craque do dia 1 1 acerto" in solo(ana)
    chutar(ana, edicao="vasco")  # another challenge
    assert "Craque do dia 2 2 acertos" in solo(ana)
    assert numeros(ana) == ""  # no online match


def test_o_primeiro_resultado_e_o_que_vale(ana) -> None:
    chutar(ana, certo=False)
    chutar(ana)
    assert "Craque do dia 1 0 acertos" in solo(ana)


def test_desafio_antigo_nao_conta(ana) -> None:
    antigo = ana.post("/api/jogos/onde-jogou/geral/8", json={"palpites": [], "desistiu": True})
    assert antigo.json()["over"]
    assert solo(ana) == ""


def test_cada_conta_tem_o_seu_resultado_do_dia(ana, mailer) -> None:
    bia = outro_aparelho(ana)
    criar(bia, mailer, "bia@example.com", "Bia")
    chutar(ana)
    chutar(bia)
    assert "Craque do dia 1 1 acerto" in solo(ana) and "Craque do dia 1 1 acerto" in solo(bia)


def test_visitante_joga_o_do_dia_e_nao_deixa_linha(ana, store) -> None:
    chutar(outro_aparelho(ana))
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT count(*) FROM conta_partidas").fetchone() == (0,)


def test_onde_jogou_e_quem_e(ana) -> None:
    ana.post("/api/jogos/onde-jogou/geral/9", json={"palpites": [], "desistiu": True})
    dados = onde_jogou.load()
    quem = quem_e.by_number(quem_e.pool(dados, "geral", {}), 9)
    resposta = ana.post("/api/jogos/quem-e/geral/9", json={"palpites": [quem.wikidata]})
    assert resposta.json()["over"]
    assert "Onde jogou? 1 0 acertos" in solo(ana)
    assert "Quem é? 1 1 acerto" in solo(ana)


def test_velha_do_dia(ana, clock) -> None:
    clock.now = velha.DAY
    base, tabuleiro = velha.board()
    chutes, usados = [], set()
    for casa in (0, 4, 8):  # a diagonal
        jogador = next(p.id for p in answers(base, *tabuleiro.cell(casa)) if p.id not in usados)
        usados.add(jogador)
        chutes.append({"casa": casa, "jogador": jogador})
    resposta = ana.post(f"{velha.API}/geral/8", json={"chutes": chutes})
    assert resposta.json()["over"], resposta.text
    assert "Velha do dia 1 1 vitória" in solo(ana)
    assert ana.get("/api/conta/ganho?ref=velha-do-dia/geral/8").json()["valor"] == 2


def test_carreira_terminada_conta_uma_vez(ana) -> None:
    pedido = carreira._comeco(ana) | {"semente": "fixa", "escolhas": []}
    while True:
        corpo = ana.post(f"{carreira.API}/geral/simular", json=pedido).json()
        if corpo["carreira"]["final"]:
            break
        assert solo(ana) == ""  # only at the end
        pedido["escolhas"].append(0)
    ana.post(f"{carreira.API}/geral/simular", json=pedido)
    outro_nome = pedido | {"craque": pedido["craque"] | {"nome": "Tião", "camisa": 7}}
    assert ana.post(f"{carreira.API}/geral/simular", json=outro_nome).json()["carreira"]["final"]
    lendas = int(corpo["carreira"]["final"]["nota"] >= 85)
    ref = f"carreira/{pedido['semente_draft']}/{corpo['semente']}"  # as carreira.js asks
    recibo = ana.get("/api/conta/ganho", params={"ref": ref}).json()
    assert recibo["valor"] == 3 and recibo["motivo"] == "ganhou"
    assert f"Carreira 1 {lendas} lenda" in solo(ana)


def test_campanha_do_7a0(ana, publicado) -> None:  # noqa: F811
    pedido = setea0._terminada()
    corpo = ana.post(f"{setea0.API}/jogo", json=pedido).json()
    ana.post(f"{setea0.API}/jogo", json=pedido)
    trocado = pedido | {"escolhas": pedido["escolhas"][::-1]}  # the same lineup, sent backwards
    assert ana.post(f"{setea0.API}/jogo", json=trocado).status_code == 200
    ref = f"7a0/{setea0.API.rsplit('/', 1)[1]}/{pedido['semente']}"  # as setea0.js asks
    assert ana.get("/api/conta/ganho", params={"ref": ref}).json()["valor"] == 3
    taca = "1 taça" if corpo["campanha"]["campeao"] else "0 taças"
    assert f"7a0 1 {taca}" in solo(ana)


def duelar(x, o):
    """A duel by link: `x` creates (whatever the side drawn), `o` joins."""
    criado = x.post(duelo.API).json()
    entrou = o.post(f"{duelo.API}/{criado['id']}/entrar").json()
    return criado, entrou


def acabar(client, id_: str, clock) -> dict:
    """Nobody moves: the clock ends the duel."""
    for _ in range(60):
        clock.now += timedelta(minutes=5)
        estado = client.get(f"{duelo.API}/{id_}").json()
        if estado["over"]:
            return estado
    raise AssertionError("the duel never ended")


def vencer(client, criado: dict, entrou: dict, vencedor: dict) -> None:
    """`vencedor` takes the first row; the other one lets the time go."""
    from geral.games.velha.board import parse_board

    id_ = criado["id"]
    estado = client.get(f"{duelo.API}/{id_}").json()
    tabuleiro = parse_board(duelo.BASE, estado["codigo"])
    tokens = {criado["lado"]: criado["token"], entrou["lado"]: entrou["token"]}
    casas, usados = [0, 1, 2], []
    while not estado["over"]:
        corpo = {"token": tokens[estado["vez"]], "vez_n": estado["jogou"]}
        if estado["vez"] == vencedor["lado"]:
            casa = casas.pop(0)
            usados.append(duelo.right(tabuleiro, casa, usados))
            corpo |= {"casa": casa, "jogador": usados[-1]}
        else:
            corpo |= {"pular": True}
        resposta = client.post(f"{duelo.API}/{id_}/jogada", json=corpo)
        assert resposta.status_code == 200, resposta.text
        estado = resposta.json()
    assert estado["vencedor"] == vencedor["lado"]


def test_duelo_da_velha_e_partida_online(ana) -> None:
    for _ in range(4):  # the sides are drawn
        criado, entrou = duelar(ana, outro_aparelho(ana))
        vencer(ana, criado, entrou, criado)
    criado, entrou = duelar(outro_aparelho(ana), ana)
    vencer(ana, criado, entrou, criado)
    assert "Jogo da velha 5 4 0 0" in numeros(ana)


def test_revanche_do_duelo_troca_os_lados_e_conta(ana) -> None:
    visitante = outro_aparelho(ana)
    criado, entrou = duelar(ana, visitante)
    vencer(ana, criado, entrou, criado)
    url = f"{duelo.API}/{criado['id']}/revanche"
    da_ana = ana.post(url, json={"token": criado["token"]}).json()
    do_outro = visitante.post(url, json={"token": entrou["token"]}).json()
    vencer(ana, da_ana, do_outro, do_outro)
    assert "Jogo da velha 2 1 0 0" in numeros(ana)


def jogar_uma(client, criado, entrou) -> None:
    """X takes a cell; nobody moves again."""
    from geral.games.velha.board import parse_board

    id_ = criado["id"]
    tabuleiro = parse_board(duelo.BASE, client.get(f"{duelo.API}/{id_}").json()["codigo"])
    token = {criado["lado"]: criado["token"], entrou["lado"]: entrou["token"]}["X"]
    assert duelo.move(client, id_, token, 0, 0, duelo.right(tabuleiro, 0)).status_code == 200


def test_duelo_que_acaba_pelo_relogio_conta_com_a_hora_do_fim(ana, clock, store) -> None:
    criado, entrou = duelar(ana, outro_aparelho(ana))
    jogar_uma(ana, criado, entrou)
    comeco = clock.now
    clock.now += timedelta(hours=20)  # someone comes back to look
    assert ana.get(f"{duelo.API}/{criado['id']}").json()["over"]
    linha = numeros(ana)
    assert "Jogo da velha 1 " in linha
    with closing(sqlite3.connect(store.path)) as db:
        (quando,) = db.execute("SELECT quando FROM conta_partidas").fetchone()
    assert datetime.fromisoformat(quando) < comeco + timedelta(hours=1)


def test_duelo_sem_nenhuma_jogada_nao_conta(ana, clock) -> None:
    criado, _ = duelar(ana, outro_aparelho(ana))
    acabar(ana, criado["id"], clock)
    assert numeros(ana) == ""


def test_duelo_contra_si_mesmo_nao_conta(ana) -> None:
    criado, entrou = duelar(ana, ana)
    vencer(ana, criado, entrou, criado)
    assert numeros(ana) == ""


def test_duelo_entre_duas_contas(ana, mailer) -> None:
    bia = outro_aparelho(ana)
    criar(bia, mailer, "bia@example.com", "Bia")
    criado, entrou = duelar(ana, bia)
    vencer(ana, criado, entrou, entrou)
    assert "Jogo da velha 1 0 0 0" in numeros(ana)
    assert "Jogo da velha 1 1 0 0" in numeros(bia)


def test_revanche_tem_limite_por_rede(ana, monkeypatch) -> None:
    visitante = outro_aparelho(ana)
    criado, entrou = duelar(ana, visitante)
    vencer(ana, criado, entrou, criado)
    url = f"{duelo.API}/{criado['id']}/revanche"
    respostas = [ana.post(url, json={"token": criado["token"]}).status_code for _ in range(41)]
    assert respostas == [200] * 40 + [429]


def test_campanha_conta_mesmo_sem_link(ana, publicado, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr("geral.web.app.RateLimiter.allow", lambda self, k, n: self.limit != 30)
    corpo = ana.post(f"{setea0.API}/jogo", json=setea0._terminada()).json()
    assert corpo["fim"] and corpo["codigo"] is None
    assert "7a0 1 " in solo(ana)


def test_uma_conta_nao_soma_solos_sem_fim(ana, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.app.RateLimiter.allow", lambda self, k, n: self.limit != 60)
    chutar(ana)
    assert solo(ana) == ""


@pytest.mark.parametrize(("hora", "conta"), [(2, True), (3, False)])
def test_jogo_de_ontem_vale_ate_as_tres(ana, clock, hora, conta) -> None:
    clock.now = craque.DAY.replace(hour=0) + timedelta(days=1, hours=3 + hora)  # Brasília: UTC-3
    ana.post("/api/jogos/onde-jogou/geral/9", json={"palpites": [], "desistiu": True})
    assert ("Onde jogou? 1" in solo(ana)) is conta


def test_carreira_de_nota_alta_e_lenda(ana, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.app.LENDA", 1)
    pedido = carreira._comeco(ana) | {"semente": "fixa", "escolhas": []}
    while not ana.post(f"{carreira.API}/geral/simular", json=pedido).json()["carreira"]["final"]:
        pedido["escolhas"].append(0)
    assert "Carreira 1 1 lenda" in solo(ana)


def test_banco_de_duelos_antigo_ganha_as_colunas(tmp_path) -> None:
    from webkit import NOW

    from geral.web.velha_partidas import DuelStore

    velho = tmp_path / "geral.db"
    with closing(sqlite3.connect(velho)) as db, db:
        db.execute(
            "CREATE TABLE velha_partidas (id TEXT PRIMARY KEY, tabuleiro TEXT NOT NULL,"
            " x_token TEXT, o_token TEXT, jogadas TEXT NOT NULL DEFAULT '[]', prazo TEXT,"
            " criada_em TEXT NOT NULL, revanche TEXT, proposta TEXT,"
            " reservada INTEGER NOT NULL DEFAULT 0)"
        )
    DuelStore(velho)
    duelos = DuelStore(velho)  # twice: the second start finds them there
    id_, _, _ = duelos.create("abc", NOW, "X", conta=7)
    assert duelos.join(id_, NOW)


def test_sala_de_trofeus_mostra_os_solos(ana) -> None:
    chutar(ana)
    assert "Craque do dia 1 1 acerto" in solo(outro_aparelho(ana), "/jogador/Ana")


def test_falha_ao_contar_nao_quebra_o_jogo(ana, monkeypatch) -> None:
    from geral.web.partidas import PartidaStore

    def quebrar(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(PartidaStore, "solo", quebrar)
    chutar(ana)


# --- ingressos ---


def saldo(client) -> str | None:
    achado = re.search(r'class="saldo"[^>]*>.*?(\d+)<', client.get("/jogos").text, re.S)
    return achado.group(1) if achado else None


def test_saldo_so_aparece_para_a_dona(ana, mailer) -> None:
    visitante = outro_aparelho(ana)
    assert saldo(visitante) is None
    assert saldo(ana) == "50"  # the welcome gift, on creating the account
    chutar(ana)
    assert saldo(ana) == "52"
    perfil = ana.get("/conta").text
    assert "Boas-vindas" in perfil and "Craque do dia" in perfil
    assert "ngresso" not in visitante.get("/jogador/Ana").text.partition("<main")[2]


def test_conta_de_antes_dos_ingressos_ganha_as_boas_vindas(ana, store, mailer, clock) -> None:
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("DELETE FROM conta_ingressos")  # as it was before this version
    assert saldo(ana) == "0"
    make_client(store, mailer, clock, CONTAS=True)  # the site starts again
    assert saldo(ana) == "50"


def quebrar(*_args, **_kwargs):
    raise sqlite3.OperationalError("database is locked")


def test_boas_vindas_perdidas_no_cadastro_chegam_na_proxima_entrada(
    store, mailer, clock, monkeypatch
) -> None:
    from geral.web.partidas import PartidaStore

    monkeypatch.setattr(PartidaStore, "boas_vindas", quebrar)
    client = make_client(store, mailer, clock, CONTAS=True)  # nor does it stop the site
    criar(client, mailer)
    assert saldo(client) == "0"  # in, all the same
    monkeypatch.undo()
    monkeypatch.setenv("CENTRAL_REFRESH", "0")
    client.post("/conta/entrar", data={"email": ANA, "senha": SENHA})
    assert saldo(client) == "50"


def test_saldo_que_nao_da_para_ler_some_da_pagina(ana, monkeypatch) -> None:
    from geral.web.partidas import PartidaStore

    monkeypatch.setattr(PartidaStore, "saldo", quebrar)
    assert ana.get("/jogos").status_code == 200 and saldo(ana) is None
    ana.post("/conta/boas-vindas")
    assert "0 ingressos" not in ana.get("/conta").text


# --- minha sala ---


def test_minha_sala_abre_com_a_vitrine_e_os_ajustes_ficam_na_outra_aba(ana) -> None:
    chutar(ana)
    sala = ana.get("/conta").text.partition("<main")[2]
    assert sala.index('class="vitrine"') < sala.index('class="bilhete"') < sala.index("<table")
    assert "52" in sala and "Dá para 17 caixas de camisas" in sala
    assert re.search(r'id="painel-ajustes"[^>]* hidden', sala)
    ajustes = ana.get("/conta/ajustes")
    assert ajustes.url.path == "/conta/ajustes" and ajustes.headers["cache-control"] == "no-store"
    for acao in ("apelido", "senha", "apagar", "sair"):
        assert f'action="/conta/{acao}"' in ajustes.text
    assert ANA in ajustes.text


def test_ajustes_de_visitante_levam_a_entrada(ana) -> None:
    assert outro_aparelho(ana).get("/conta/ajustes").url.path == "/conta"


def test_erro_nos_ajustes_fica_nos_ajustes(ana) -> None:
    tela = ana.post("/conta/senha", data={"atual": "chute", "nova": "senha novinha"})
    assert tela.status_code == 400 and 'action="/conta/senha"' in tela.text
    assert re.search(r'id="painel-sala"[^>]* hidden', tela.text)


def test_hoje_mostra_o_que_ja_ganhou_e_o_que_falta_jogar(ana, clock) -> None:
    sala = ana.get("/conta").text
    assert (
        '<span class="lamp">+0</span>' in sala and sala.count("<b>+2") == 4
    )  # the four daily games
    chutar(ana)
    sala = ana.get("/conta").text
    assert '<span class="lamp">+2</span>' in sala and sala.count('class="feito"') == 1
    hoje = sala[sala.index('id="hoje"') : sala.index("</section>", sala.index('id="hoje"'))]
    assert hoje.count("<b>+2") == 4 and "em outro time" in hoje  # other editions still pay (21/12)
    assert "Figurinha 12 (+4 se vencer)" in sala  # each game's value, from the table
    clock.now += timedelta(days=1)
    sala = ana.get("/conta").text
    assert '<span class="lamp">+0</span>' in sala and 'class="feito"' not in sala


def test_as_duas_abas_vem_na_mesma_moldura(ana) -> None:
    """Changing tabs swaps what is below: the tabs and the nickname do not move."""
    paginas = {aba: ana.get(url).text for aba, url in ABAS.items()}
    for aba, html in paginas.items():
        assert 'id="painel-sala"' in html and 'id="painel-ajustes"' in html
        fechado = {"sala": "ajustes", "ajustes": "sala"}[aba]
        assert re.search(rf'id="painel-{fechado}"[^>]* hidden', html)
        assert not re.search(rf'id="painel-{aba}"[^>]* hidden', html)
        assert html.count('aria-current="page">') >= 1
    moldura = [
        html.partition("<main")[2].partition('id="painel-sala"')[0] for html in paginas.values()
    ]
    sem_aba = [re.sub(r' aria-current="page"', "", m) for m in moldura]
    assert sem_aba[0] == sem_aba[1]


ABAS = {"sala": "/conta", "ajustes": "/conta/ajustes"}


def test_boas_vindas_aparecem_ate_a_pessoa_fechar(ana) -> None:
    aviso = 'id="boas-vindas"'
    assert aviso not in outro_aparelho(ana).get("/jogos").text
    for pagina in ("/", "/jogos", "/conta"):
        assert aviso in ana.get(pagina).text
    assert aviso not in ana.get("/jogos/mano").text  # never over a game
    assert ana.post("/conta/boas-vindas").status_code == 204
    assert ana.post("/conta/boas-vindas").status_code == 204
    assert aviso not in ana.get("/conta").text
    outro = outro_aparelho(ana)
    outro.post("/conta/entrar", data={"email": ANA, "senha": SENHA})
    assert aviso not in outro.get("/conta").text  # once per account, not per device


def test_boas_vindas_de_visitante(ana) -> None:
    assert outro_aparelho(ana).post("/conta/boas-vindas").status_code == 204


def test_sem_o_presente_nao_ha_aviso(ana, store) -> None:
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("DELETE FROM conta_ingressos")
    assert 'id="boas-vindas"' not in ana.get("/conta").text


def test_recibo_da_partida_para_o_aviso_do_fim(ana, store, mailer, clock) -> None:
    """docs/features/ingressos.md: o fim da partida pergunta quanto ela pagou, pela chave."""
    chutar(ana)
    recibo = ana.get("/api/conta/ganho", params={"ref": "craque-do-dia/geral/9"}).json()
    assert recibo["conta"] and recibo["valor"] == 2 and recibo["motivo"] == "ganhou"
    assert recibo["hoje"] == 2
    antigo = ana.get("/api/conta/ganho", params={"ref": "craque-do-dia/geral/8"}).json()
    assert antigo["valor"] == 0 and antigo["motivo"] == "treino"
    visitante = make_client(store, mailer, clock, CONTAS=True)
    assert visitante.get("/api/conta/ganho", params={"ref": "quem-e/geral/9"}).json() == {
        "conta": False,
        "vale": 2,
    }
    assert visitante.get("/api/conta/ganho", params={"ref": "figurinha/abc-1"}).json()["vale"] == 12
    assert visitante.get("/api/conta/ganho", params={"ref": "xadrez/1"}).status_code == 404


@pytest.mark.parametrize("jogo", ["onde-jogou", "quem-e"])
def test_desistir_conta_mas_nao_paga(ana, jogo) -> None:
    """Dono, 22/12: giving up paid the day's 2 ingressos, even without a guess."""
    url, ref = f"/api/jogos/{jogo}/geral/9", f"/api/conta/ganho?ref={jogo}/geral/9"
    saldo = ana.get(ref).json()["saldo"]
    assert ana.post(url, json={"palpites": [], "desistiu": True}).json()["over"]
    recibo = ana.get(ref).json()
    assert (recibo["valor"], recibo["motivo"], recibo["saldo"]) == (0, "errou", saldo)
    assert " 1 0 acertos" in solo(ana)


def test_so_o_primeiro_resultado_paga(ana) -> None:
    ref = "/api/conta/ganho?ref=craque-do-dia/"
    chutar(ana, certo=False)
    chutar(ana)  # the answer was shown: sending it now pays nothing
    assert ana.get(ref + "geral/9").json()["valor"] == 0
    chutar(ana, edicao="vasco")
    assert ana.get(ref + "vasco/9").json()["valor"] == 2


def test_velha_do_dia_sem_linha_nao_paga(ana, clock) -> None:
    clock.now = velha.DAY
    base, tabuleiro = velha.board()
    certo = next(p.id for p in answers(base, *tabuleiro.cell(0)))
    errado = next(
        q for q in base.players if q not in {p.id for p in answers(base, *tabuleiro.cell(1))}
    )
    chutes = [{"casa": 0, "jogador": certo}] + [{"casa": 1, "jogador": errado}] * 11
    fim = ana.post(f"{velha.API}/geral/8", json={"chutes": chutes})
    assert fim.json()["over"], fim.text
    assert ana.get("/api/conta/ganho?ref=velha-do-dia/geral/8").json()["motivo"] == "errou"
