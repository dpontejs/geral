"""The games' shared helpers (jogo-comum.js): share with a way out, confirm with a second tap."""

import json
import shutil
import subprocess
from pathlib import Path

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/jogo-comum.js"

# Just enough of a page for the helpers: a button, a status line, a textarea, timers by hand.
PAGINA = """
const timers = [];
globalThis.setTimeout = (fn) => timers.push(fn);
globalThis.clearTimeout = () => {};
globalThis.matchMedia = () => ({ matches: false });
const no = () => ({
  dataset: {}, textContent: "", filhos: [],
  replaceChildren() { this.filhos = []; this.textContent = ""; },
  append(...xs) { this.filhos.push(...xs); },
  setAttribute() {}, select() {},
});
globalThis.document = { createElement: () => no() };
"""


def rodar(script: str) -> dict:
    node = shutil.which("node")
    assert node, "node is needed to run the page's script (GitHub's runners have it)"
    codigo = PAGINA + MODULO.read_text() + script
    feito = subprocess.run(
        [node, "--input-type=module", "-e", codigo], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_confirmar_pede_um_segundo_toque_e_desarma_sozinho():
    saida = rodar("""
const b = no(); b.textContent = "Desistir";
const primeiro = geral.confirmado(b, "Ver a resposta? Toque de novo");
const pergunta = b.textContent;
const segundo = geral.confirmado(b, "Ver a resposta? Toque de novo");
const depois = b.textContent;
geral.confirmado(b, "?"); timers.at(-1)();  // armed again, then 3 s pass
console.log(JSON.stringify({ primeiro, pergunta, segundo, depois, sozinho: b.textContent,
  armado: Boolean(b.dataset.armado) }));
""")
    assert saida == {
        "primeiro": False,
        "pergunta": "Ver a resposta? Toque de novo",
        "segundo": True,
        "depois": "Desistir",
        "sozinho": "Desistir",
        "armado": False,
    }


def test_compartilhar_sem_folha_nem_area_de_transferencia_mostra_o_texto():
    saida = rodar("""
Object.defineProperty(globalThis, "navigator", { value: {
  clipboard: { writeText: () => Promise.reject(new Error("blocked")) } } });
const status = no();
await geral.compartilhar(status, "Quem é? #22 3/6", "https://geral.test/x");
console.log(JSON.stringify({ texto: status.filhos[0], campo: status.filhos[1].value }));
""")
    assert saida == {
        "texto": "Segure para copiar:",
        "campo": "Quem é? #22 3/6 https://geral.test/x",
    }


def test_compartilhar_so_diz_copiado_quando_copiou():
    saida = rodar("""
let copiado = "";
Object.defineProperty(globalThis, "navigator", { value: {
  clipboard: { writeText: (t) => { copiado = t; return Promise.resolve(); } } } });
const status = no();
await geral.compartilhar(status, "Craque do dia #8");
console.log(JSON.stringify({ status: status.textContent, copiado }));
""")
    assert saida == {"status": "Copiado!", "copiado": "Craque do dia #8"}


def test_compartilhar_fechado_pelo_torcedor_nao_copia():
    saida = rodar("""
let copiou = false;
Object.defineProperty(globalThis, "navigator", { value: {
  share: () => Promise.reject(Object.assign(new Error("x"), { name: "AbortError" })),
  clipboard: { writeText: () => { copiou = true; return Promise.resolve(); } } } });
const status = no();
await geral.compartilhar(status, "7a0");
console.log(JSON.stringify({ copiou, status: status.textContent }));
""")
    assert saida == {"copiou": False, "status": ""}


def test_o_titulo_do_resultado_fala_como_arquibancada_pelo_numero_de_chutes():
    saida = rodar("""
console.log(JSON.stringify([[true, 1], [true, 2], [true, 5], [true, 6], [false, 6]]
  .map(([a, n]) => geral.titulo(a, n, 6))));
""")
    assert saida == [
        "De primeira! Nem o goleiro viu",
        "Acertou em 2! Olho de olheiro",
        "Acertou em 5!",
        "No último lance! Que sufoco",
        "Dessa vez a bola não entrou",
    ]
