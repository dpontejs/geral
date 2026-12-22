"""The idols who take my kicks: their order in the room and the match (docs/features/idolos.md)."""

import json
from datetime import timedelta

import pytest
from test_corpo_novo_js import ESTATICO
from test_mano_torneio import SLUGS, Copa
from test_sala_selecao import PASSO, T0, _dupla, _erro, _garrincha, _mano
from test_selecao_js import _rodar

from geral.games.sala_de_dois import APRESENTACAO

FLA = ["flamengo-zico", "flamengo-junior"]


@pytest.fixture(params=[_mano, _garrincha], ids=["mano", "garrincha"])
def nova(request):
    return request.param


def _no_uniforme(nova, bot=None):
    """Both teams locked (Flamengo and Vasco), and when."""
    if bot:
        sala = nova(bot)
        sala.entrar("Ana", T0, "flamengo")
        return sala, T0 + PASSO
    sala = _dupla(nova)
    sala.agir(0, {"tipo": "time", "time": "flamengo"}, T0)
    sala.agir(1, {"tipo": "time", "time": "vasco"}, T0)
    return sala, T0 + PASSO


def _ordem(sala, jogador, ordem, agora):
    return sala.agir(jogador, {"tipo": "idolos", "ordem": ordem}, agora)


def _idolos(sala, agora, de=0):
    return [j["idolos"] for j in sala.foto(de, agora)["jogadores"]]


def test_a_ordem_vale_para_os_dois_e_para_a_arquibancada(nova):
    sala, agora = _no_uniforme(nova)
    visita = sala.assistir("Cida", agora)[0]
    sala.agir(0, {"tipo": "aceitar_espectador", "espectador": visita}, agora)
    agora += PASSO
    assert _idolos(sala, agora) == [[], []]
    eventos = _ordem(sala, 0, FLA, agora)
    assert {e.para for e in eventos} == {0, 1, visita}
    _ordem(sala, 1, ["vasco-romario"], agora)
    for quem in (0, 1, visita):
        assert _idolos(sala, agora, quem) == [FLA, ["vasco-romario"]]
    agora += PASSO
    _ordem(sala, 0, FLA[::-1], agora)
    agora += PASSO
    for jogador in (0, 1):
        sala.agir(jogador, {"tipo": "pronto"}, agora)
    agora += APRESENTACAO
    sala.avancar(agora)
    assert sala.foto(1, agora)["fase"] not in ("selecao", "apresentacao")
    assert _idolos(sala, agora, 1) == [FLA[::-1], ["vasco-romario"]]  # all through the match


@pytest.mark.parametrize(
    "ordem",
    [
        ["vasco-romario"],  # another club's
        ["flamengo-1981"],  # a kit
        ["flamengo-zico", "flamengo-zico"],
        ["flamengo-zico"] * 6,
        "flamengo-zico",
        [["flamengo-zico"]],
        None,
    ],
)
def test_ordem_que_nao_vale(nova, ordem):
    sala, agora = _no_uniforme(nova)
    assert _erro(sala, 0, {"tipo": "idolos", "ordem": ordem}, agora) == 422
    assert _idolos(sala, agora) == [[], []]


def test_ordem_so_na_etapa_do_uniforme_e_antes_do_pronto(nova):
    sala = _dupla(nova)
    assert _erro(sala, 0, {"tipo": "idolos", "ordem": FLA}, T0) == 409
    sala, agora = _no_uniforme(nova, bot="facil")
    _ordem(sala, 0, FLA, agora)
    assert _idolos(sala, agora) == [FLA, []]  # against the bot too; the bot has none
    sala, agora = _no_uniforme(nova)
    sala.agir(0, {"tipo": "pronto"}, agora)
    assert _erro(sala, 0, {"tipo": "idolos", "ordem": FLA}, agora + PASSO) == 409


def test_trocar_de_time_ou_revanche_desfaz_a_ordem(nova):
    sala, agora = _no_uniforme(nova)
    _ordem(sala, 0, FLA, agora)
    _ordem(sala, 1, ["vasco-romario"], agora)
    agora += PASSO
    sala.agir(0, {"tipo": "time", "time": None}, agora)
    assert _idolos(sala, agora) == [[], ["vasco-romario"]]
    sala._fim(agora)
    agora += PASSO
    for jogador in (0, 1):
        sala.agir(jogador, {"tipo": "revanche"}, agora)
    assert _idolos(sala, agora) == [[], []]


def test_ordem_no_torneio_vai_para_os_jogos():
    copa = Copa(4)
    times = [SLUGS[i] for i in range(4)]
    donos = {"flamengo": "zico", "vasco": "dinamite", "palmeiras": "ademir", "bahia": "bobo"}
    donos |= {"nautico": "kuki", "csa": "jacozinho", "abc": "alberi"}
    ordens = [[f"{t}-{donos[t]}"] for t in times]
    for i, ordem in enumerate(ordens):
        copa.torneio.agir(i, {"tipo": "idolos", "ordem": ordem}, copa.agora)
    assert _erro(copa.torneio, 0, {"tipo": "idolos", "ordem": ordens[1]}, T0 + PASSO) == 422
    copa.t = 1
    copa.torneio.agir(3, {"tipo": "trocar_time", "time": times[0]}, copa.agora)  # his is undone
    ordens[3] = []
    copa.t = 2
    copa.torneio.agir(0, {"tipo": "comecar"}, copa.agora)
    for i in range(4):
        foto = copa.torneio.foto(i, copa.agora)
        assert foto["jogadores"][foto["voce"]]["idolos"] == ordens[i]
        rival = foto["jogadores"][1 - foto["voce"]]
        assert rival["idolos"] == ordens[[f"Pessoa {n}" for n in range(4)].index(rival["apelido"])]


# --- a API ---


@pytest.mark.parametrize("jogo", ["mano", "garrincha"])
def test_so_escala_quem_tem_o_idolo(store, mailer, clock, monkeypatch, jogo) -> None:
    from test_loja_idolos import sempre
    from test_web_contas import criar as criar_conta
    from test_web_contas import outro_aparelho
    from webkit import make_client

    ana = make_client(store, mailer, clock, CONTAS=True, MANO_TORNEIO=True)
    criar_conta(ana, mailer)
    sempre(monkeypatch, "bahia-bobo")
    ana.post("/loja/abrir", json={"caixa": "idolos-bahia", "pedido": "pedido-1"})
    minha = ana.get("/api/colecao").json()
    assert minha["pecas"] == [] and [i["id"] for i in minha["idolos"]] == ["bahia-bobo"]
    assert outro_aparelho(ana).get("/api/colecao").json()["idolos"] == []

    def escalar(client, api, sala, *ordem):
        clock.now += timedelta(seconds=1)
        acao = {"token": sala["token"], "tipo": "idolos", "ordem": ordem}
        return client.post(f"{api}/{sala['id']}/acao", json=acao).status_code

    api = f"/api/jogos/{jogo}/salas"
    corpo = {"apelido": "Ana", "time": "bahia"}
    sala_ = corpo | {"bot": "facil"} | ({"modo": "penaltis"} if jogo == "mano" else {})
    sala = ana.post(api, json=sala_).json()
    assert escalar(ana, api, sala, "bahia-bobo") == 204
    assert escalar(ana, api, sala, "bahia-bobo", "bahia-charles") == 422  # not out of a box yet
    assert escalar(ana, api, sala) == 204  # nobody: plain kickers
    visita = outro_aparelho(ana)
    dele = visita.post(api, json=sala_ | {"apelido": "Visita"}).json()
    assert escalar(visita, api, dele, "bahia-bobo") == 422
    if jogo == "mano":
        torneios = "/api/jogos/mano/torneios/salas"
        copa = ana.post(torneios, json=corpo | {"publica": True}).json()
        assert escalar(ana, torneios, copa, "bahia-bobo") == 204
        assert escalar(ana, torneios, copa, "bahia-charles") == 422


# --- a página ---


def test_cada_cobranca_e_do_proximo_e_depois_da_quinta_recomeca():
    feito = _rodar(
        f"const I = await import({json.dumps((ESTATICO / 'geral/idolos.js').as_uri())});"
        "const base = { numero: 99, jeito: { festa: 1 } };"
        f"const ordem = {json.dumps(FLA)};"
        "const quem = (o, n) => I.batedor(o, n, base).idolo ?? null;"
        "console.log(JSON.stringify([[0, 1, 2, 4, 5, 6].map((n) => quem(ordem, n)),"
        " quem([], 0), quem(undefined, 3), I.batedor(ordem, 0, base).jeito]))"
    )
    zico, junior = FLA
    assert feito == [[zico, junior, None, None, zico, junior], None, None, {"festa": "alto"}]


def _camisas(corpo: str):
    """camisas.js with an account that has four idols (three of Flamengo's)."""
    tem = [
        {"id": f"{c}-{n}", "clube": c, "nome": n.title(), "ano": "1981", "raridade": r}
        for c, n, r in [
            ("flamengo", "zico", "lendaria"),
            ("flamengo", "junior", "rara"),
            ("flamengo", "adriano", "comum"),
            ("vasco", "romario", "rara"),
        ]
    ]
    dados = json.dumps({"conta": True, "pecas": [], "idolos": tem})
    return _rodar(
        "const caixa = new Map(); globalThis.localStorage = {"
        " getItem: (k) => caixa.get(k) ?? null, setItem: (k, v) => caixa.set(k, v) };"
        f"globalThis.fetch = async () => ({{ ok: true, json: async () => ({dados}) }});"
        f"const C_URL = {json.dumps((ESTATICO / 'geral/camisas.js').as_uri())};"
        "const C = await import(C_URL);"
        "await new Promise((ok) => C.pedirColecao(ok));" + corpo
    )


def test_ordem_guardada_e_o_toque_que_muda():
    primeira, depois, banco, sumiu = _camisas(
        "const out = [C.ordemGuardada('flamengo')];"
        "let o = C.mudarOrdem(out[0], 'flamengo-adriano'); C.guardarOrdem('flamengo', o);"
        "out.push(C.ordemGuardada('flamengo'));"  # a tap: he kicks first
        "o = C.mudarOrdem(o, 'flamengo-adriano'); C.guardarOrdem('flamengo', o);"
        "out.push(C.ordemGuardada('flamengo'));"  # the first one, tapped: to the bench
        "C.guardarOrdem('flamengo', ['flamengo-petkovic', 'flamengo-junior']);"
        "out.push(C.ordemGuardada('flamengo'));"  # one no longer mine
        "console.log(JSON.stringify(out));"
    )
    zico, junior, adriano = [*FLA, "flamengo-adriano"]
    assert primeira == [zico, junior, adriano]  # never chose: all of them
    assert depois == [adriano, zico, junior]
    assert banco == [zico, junior] and sumiu == [junior]


def test_faixa_dos_idolos():
    html, sem = _camisas(
        "console.log(JSON.stringify(["
        "C.htmlIdolos({ time: 'flamengo', ordem: ['flamengo-junior'], vez: 'cobrança' }),"
        "C.htmlIdolos({ time: 'csa', ordem: [], vez: 'posse' })]));"
    )
    assert html.index("flamengo-junior") < html.index("flamengo-zico")  # who kicks comes first
    assert "1ª cobrança" in html and html.count("No banco") == 2 and html.count("vago") == 2
    assert html.count('aria-pressed="true"') == 1
    assert 'href="/loja/idolos"' in sem and "data-sl" not in sem


def test_a_sala_manda_a_ordem_e_o_pronto_espera_por_ela():
    """selecao.js in a room: the order I left goes in by itself, a tap changes it, and "Pronto"
    right after the tap does not get there first (the server would refuse the order)."""
    pedidos, html = _camisas(
        """
        const nada = () => {};
        const ouve = {};
        globalThis.document = { addEventListener: nada, removeEventListener: nada,
          activeElement: null, querySelector: () => null };
        globalThis.setInterval = () => 0;
        globalThis.requestAnimationFrame = () => 1;
        const el = { addEventListener: (t, f) => (ouve[t] = f), contains: () => false,
          querySelector: () => null, querySelectorAll: () => [] };
        const Sel = await import(new URL("selecao.js", C_URL));
        const pedidos = [];
        const lado = (time) => ({ cursor: time, time, uniforme: "casa", pronto: false });
        const est = { voce: 0, partida: 1,
          jogadores: [{ apelido: "A", idolos: [] }, { apelido: "B", idolos: ["vasco-romario"] }],
          selecao: { etapa: "uniforme", bloqueado: null,
            lados: [lado("flamengo"), lado("vasco")] } };
        const sel = Sel.criarSelecao({ el, jogo: "Garrincha", sala: () => "s", restam: () => 9,
          times: [{ slug: "flamengo", nome: "Flamengo" }, { slug: "vasco", nome: "Vasco" }],
          acao: async (tipo, d) => {
            await new Promise((r) => setTimeout(r, 20));
            pedidos.push([tipo, d.ordem?.map((i) => i.split("-")[1])]);
            return 204;
          } });
        sel.mostrar(est);
        await new Promise((r) => setTimeout(r, 40));
        const toca = (sl, valor) => ouve.click({ target: { closest: (s) =>
          s === "[data-sl]" ? { dataset: { sl, valor }, getAttribute: () => null } : null } });
        toca("aba", "idolos");
        toca("idolo", "flamengo-adriano");
        const html = el.innerHTML;
        toca("pronto");
        await new Promise((r) => setTimeout(r, 80));
        console.log(JSON.stringify([pedidos, html]));
        """
    )
    assert pedidos == [
        ["idolos", ["zico", "junior", "adriano"]],
        ["idolos", ["adriano", "zico", "junior"]],
        ["pronto", None],
    ]
    assert "1ª posse: ADRIANO" in html and "1ª posse: ROMÁRIO" in html  # both see both
    assert "2ª posse" in html and 'data-sl="kit"' not in html


def test_os_idolos_levantam_a_taca():
    feito = _rodar(
        f"const F = await import({json.dumps((ESTATICO / 'geral/festa-3d.js').as_uri())});"
        "const nomes = (o) => F.elenco('k:1', 'g', o).map((j) => j.visual.idolo ?? j.papel);"
        f"console.log(JSON.stringify([nomes({json.dumps(FLA)}), nomes()]));"
    )
    assert feito[0] == [*FLA, "batedor", "goleiro", "batedor"]
    assert feito[1] == ["batedor", "batedor", "batedor", "goleiro", "batedor"]
