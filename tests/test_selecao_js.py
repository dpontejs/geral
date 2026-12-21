"""The team selection's own pieces (escolha.js) and the create flow it starts: selection first,
the room's form after, never both on screen (docs/features/selecao-geral-rascunho.html)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from geral.games.mano.times import GRADE

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static/geral"
MODULO = ESTATICO / "escolha.js"
SLUGS = [t["slug"] for t in GRADE]


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"import * as S from {json.dumps(MODULO.as_uri())};" + corpo
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_setas_andam_na_grade_de_tres_colunas_dando_a_volta():
    slugs = json.dumps(SLUGS)
    feito = _rodar(
        f"const s = {slugs};"
        "console.log(JSON.stringify(['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp', 'Enter']"
        ".map((k) => S.passo(s, s[0], k))));"
    )
    # down and up move three places (a row), wrapping round the list
    assert feito == [SLUGS[1], SLUGS[-1], SLUGS[3], SLUGS[-3 % len(SLUGS)], None]


def test_escolha_antes_da_sala_mostra_meu_time_e_a_grade_sem_relogio():
    grade = json.dumps(GRADE)
    html = _rodar(
        f"const h = S.htmlEscolha({{ jogo: 'Mano a Mano', times: {grade}, cursor: 'vasco' }});"
        "console.log(JSON.stringify(h));"
    )
    assert "Escolha seu time" in html and "sl-relogio" not in html
    assert len(re.findall(r'data-sl="time"', html)) == len(GRADE)
    assert re.search(r'class="sl-time foco[^"]*"[^>]*data-valor="vasco"', html)
    assert html.count("sl-time foco") == 1
    assert "/static/geral/escudos-16bit/vasco.png" in html  # the 16-bit crest
    assert 'data-sl="confirmar"' in html and 'data-sl="aleatorio"' in html


def test_formulario_no_quadro_da_escolha_com_o_caminho_de_volta():
    vasco = json.dumps(next(t for t in GRADE if t["slug"] == "vasco"))
    html = _rodar(
        "console.log(JSON.stringify(S.htmlQuadro({ form: 'x', titulo: 'Nova <sala>', modo: 'Mano',"
        f" passo: 2, placa: S.placaTime({vasco}), cabeca: 'c', corpo: '<p>oi</p>',"
        " rodape: S.TROCAR })));"
    )
    assert html.startswith('<form class="sl sl-quadro" id="x">') and "Nova &lt;sala&gt;" in html
    assert "Vasco" in html and "escudos-16bit/vasco.png" in html and 'data-sl="trocar-time"' in html


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js", "figurinha.js"])
def test_telas_antes_da_partida_no_mesmo_quadro(jogo):
    """Every screen before the match is `htmlQuadro`: no loose paper of its own."""
    js = (ESTATICO / jogo).read_text(encoding="utf-8")
    assert js.count("htmlQuadro({") >= 4
    for solto in ("espera so", "Entrando…</p>", "Conectando…</p>"):
        assert solto not in js, solto


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js"])
def test_formulario_da_sala_sem_grade_e_so_depois_da_escolha(jogo):
    js = (ESTATICO / jogo).read_text(encoding="utf-8")
    criar = js[js.index("function telaCriar(") : js.index("function telaEntrar(")]
    assert "htmlGrade" not in criar and "sl-grade" not in criar  # no grid in the form
    assert "placaTime(" in criar and "if (!meuTime) return telaEscolha();" in criar
    assert "time: meuTime" in criar
    assert "if (!SALA) telaEscolha();" in js  # the page opens on the selection


def test_entrar_no_torneio_tambem_escolhe_antes():
    js = (ESTATICO / "mano.js").read_text(encoding="utf-8")
    entrar = js[js.index("function telaEntrar(") : js.index("function telaEspera(")]
    assert "htmlGrade" not in entrar
    assert "if (TORNEIO && !meuTime) return telaEscolha();" in entrar


@pytest.mark.parametrize(
    "jogo", ["mano.js", "garrincha.js", "figurinha.js", "escolha.js", "selecao.js"]
)
def test_paginas_dos_jogos_sao_js_valido(jogo):
    node = shutil.which("node")
    assert node, "node is needed to check the page's module"
    feito = subprocess.run([node, "--check", str(ESTATICO / jogo)], capture_output=True, text=True)
    assert feito.returncode == 0, feito.stderr


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js", "figurinha.js"])
def test_escolha_do_time_abre_sem_esperar_o_3d(jogo):
    """The create step is on screen before the 3D (~2 MB) downloads: nothing the page imports
    statically, however deep, may pull Three.js in; the scene comes by import()."""
    vistos, fila = set(), [jogo]
    while fila:
        nome = fila.pop()
        texto = (ESTATICO / nome).read_text(encoding="utf-8")
        assert "three.module" not in texto, f"{jogo} waits for the 3D through {nome}"
        novos = set(re.findall(r'from "(?:\./|/static/geral/)([\w-]+\.js)"', texto)) - vistos
        vistos |= novos
        fila += novos
    assert "escolha.js" in vistos
    assert 'import("/static/geral/' in (ESTATICO / jogo).read_text(encoding="utf-8")


def test_previa_do_uniforme_veste_o_corpo_novo():
    js = (ESTATICO / "selecao.js").read_text(encoding="utf-8")
    previa = js[js.index("function montarPrevias(") : js.index("function girar(")]
    assert "pedirCorpoNovo(j)" in previa and "largarJogador(" in previa
    # never the capsules first: hidden until the body is in, or failed
    assert previa.index("j.grupo.visible = false") < previa.index("adiantarCorpo().then(")
    # the download starts with the 3D, not with the screen: against the bot the kit comes first
    assert js.index("adiantarCorpo();") < js.index("let est = null")


def _carga(corpo: str):
    """Runs `corpo` with carga-3d.js as C and a form stand-in, `form(ligado)`."""
    return _rodar(
        f"const C = await import({json.dumps((ESTATICO / 'carga-3d.js').as_uri())});"
        "const botao = { disabled: false, textContent: 'Criar sala' };"
        "const erro = { hidden: true, textContent: '' };"
        "const form = { isConnected: true,"
        " querySelector: (s) => (s === '.pr-erro' ? erro : botao) };" + corpo
    )


def test_envio_espera_o_3d_antes_de_ocupar_a_vaga():
    """The server counts a seat absent from the POST on (10 s in the Figurinha): the form waits
    for the 3D first, its button saying so, and a second tap does not send twice."""
    feito = _carga(
        "let solta; const c = C.criarCarga(() => new Promise((r) => (solta = r)));"
        "const um = c.antesDeEnviar(form); const durante = { ...botao };"
        "const dois = await c.antesDeEnviar(form); solta();"
        "console.log(JSON.stringify([durante, dois, await um, botao]));"
    )
    assert feito == [
        {"disabled": True, "textContent": "Carregando…"},
        False,
        True,
        {"disabled": False, "textContent": "Criar sala"},
    ]


def test_envio_desiste_se_o_formulario_saiu_da_tela():
    assert (
        _carga(
            "const c = C.criarCarga(async () => {}); const p = c.antesDeEnviar(form);"
            "form.isConnected = false; console.log(JSON.stringify(await p));"
        )
        is False
    )


def test_falha_do_3d_avisa_no_formulario_e_tenta_de_novo():
    feito = _carga(
        "let vez = 0; const c = C.criarCarga(async () => {"
        " if (++vez === 1) throw new Error('rede'); });"
        "const um = await c.antesDeEnviar(form); const aviso = { ...erro }; const b = { ...botao };"
        "console.log(JSON.stringify([um, aviso.hidden, aviso.textContent, b,"
        " await c.antesDeEnviar(form), vez]));"
    )
    assert feito[:2] == [False, False] and "internet" in feito[2]
    assert feito[3:] == [{"disabled": False, "textContent": "Criar sala"}, True, 2]


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js", "figurinha.js"])
def test_todo_formulario_de_sala_espera_o_3d(jogo):
    js = (ESTATICO / jogo).read_text(encoding="utf-8")
    envios = js.split('addEventListener("submit"')[1:]
    assert len(envios) == (2 if jogo == "figurinha.js" else 3)  # create, join (and watch)
    for envio in envios:
        assert "antesDeEnviar(" in envio[: envio.index("postar(")]


def test_camisa_usada_volta_em_cada_etapa_de_uniforme():
    """selecao.js itself, in a room online: team, kit, back to the team, kit again. The shirt last
    played in is asked for once each time the kit step opens, whenever the collection arrives."""
    selecao = json.dumps((ESTATICO / "selecao.js").as_uri())
    feito = _rodar(
        """
        const nada = () => {};
        globalThis.document = { addEventListener: nada, removeEventListener: nada,
          activeElement: null, querySelector: () => null };
        globalThis.setInterval = () => 0;
        globalThis.requestAnimationFrame = () => 1;
        globalThis.cancelAnimationFrame = nada;
        const guardado = { "geral:camisa:abc": "abc-1915" };
        globalThis.localStorage = { getItem: (k) => guardado[k] ?? null,
          setItem: (k, v) => (guardado[k] = v) };
        let chega;
        const minha = { id: "abc-1915", clube: "abc",
          nome: "Primeira", ano: "1915", raridade: "rara" };
        const resposta = { ok: true, json: async () => ({ conta: true, pecas: [minha] }) };
        globalThis.fetch = () => new Promise((ok) => (chega = () => ok(resposta)));
        """
        f"const {{ criarSelecao }} = await import({selecao});"
        """
        const pedidos = [];
        const el = { addEventListener: nada, contains: () => false, querySelector: () => null,
            querySelectorAll: () => [] };
        const sel = criarSelecao({ el, jogo: "x", sala: () => "s", restam: () => 9,
          times: [{ slug: "abc", nome: "ABC", escudo: "" },
            { slug: "vasco", nome: "Vasco", escudo: "" }],
          acao: async (tipo, d) => (pedidos.push([tipo, d.uniforme]), 204) });
        const lado = (time, uniforme) => ({ cursor: time, time: uniforme ? time : null,
            uniforme, pronto: false, bot: false });
        const estado = (etapa, u) => ({ voce: 0, partida: 1,
            jogadores: [{ apelido: "A" }, { apelido: "B" }],
          selecao: { etapa, bloqueado: null,
            lados: [lado("abc", u), lado("vasco", u && "casa")] } });
        const passos = [];
        const respira = () => new Promise((r) => setTimeout(r, 5));
        const passo = async (...e) => { sel.mostrar(estado(...e));
            await respira(); passos.push(pedidos.length); };
        await passo("time", null);
        await passo("uniforme", "casa"); // the collection is still on its way
        chega(); await respira(); passos.push(pedidos.length);
        await passo("uniforme", "abc-1915");
        passos.push(el.innerHTML.includes("Primeira"));
        await passo("uniforme", "casa"); // I changed my mind: it does not insist
        await passo("time", null);
        await passo("uniforme", "casa"); // back from the team, or a rematch
        console.log(JSON.stringify([passos, pedidos]));
        """
    )
    assert feito == [[0, 0, 1, 1, True, 1, 1, 2], [["uniforme", "abc-1915"]] * 2]
