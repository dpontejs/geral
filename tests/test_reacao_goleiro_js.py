"""How a kick ends for the keeper (animacao-3d.js): a catch, a parry, a howler, by the lance."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/animacao-3d.js"


def rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"import {{ encaixa, frango }} from {json.dumps(MODULO.as_uri())};{corpo}"
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_encaixa_so_a_defesa_que_chega_no_corpo():
    saida = rodar("""
const p = (x, y) => ({ chegada: { x, y } });
const defesa = { resultado: "defesa", defesa: { lado: "fica" } };
console.log(JSON.stringify([
  encaixa(defesa, p(0.3, 1.0)),   // at his chest: caught
  encaixa(defesa, p(2.2, 0.8)),   // at full stretch: parried
  encaixa(defesa, p(0.2, 2.1)),   // over his head: tipped over
  encaixa({ ...defesa, resultado: "gol" }, p(0.3, 1.0)),
]));
""")
    assert saida == [True, False, False, False]


def test_frango_so_no_gol_do_lado_certo_e_ao_alcance_e_metade_das_vezes():
    saida = rodar("""
const gol = (lado, x, y) => frango({ resultado: "gol", defesa: { lado } }, { chegada: { x, y } });
const alcance = [];
for (let i = 0; i < 200; i++) {
  alcance.push(gol("direita", 0.3 + (i % 20) * 0.1, 0.3 + Math.floor(i / 20) * 0.15));
}
console.log(JSON.stringify({
  lado_errado: gol("esquerda", 1.5, 1.0) || gol("fica", 1.5, 1.0),
  longe: gol("direita", 3.3, 1.0),
  defesa: frango({ resultado: "defesa", defesa: { lado: "direita" } }, { chegada: { x: 1, y: 1 } }),
  mesmo: gol("direita", 1.37, 0.9) === gol("direita", 1.37, 0.9),
  parte: alcance.filter(Boolean).length / alcance.length,
}));
""")
    assert not saida["lado_errado"] and not saida["longe"] and not saida["defesa"]
    assert saida["mesmo"]  # drawn from where the ball arrived: both browsers agree
    assert 0.3 < saida["parte"] < 0.7
