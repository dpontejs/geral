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
    inicio = "" if corpo.lstrip().startswith("import") else "import { encaixa, frango } from "
    script = f"{inicio}{json.dumps(MODULO.as_uri()) + ';' if inicio else ''}{corpo}"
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


ESTATICO = ROOT / "src/geral/static/geral"


def _pose_depois(lance: dict) -> dict:
    """The keeper 1.5 s after a kick lands: how far his hands are from his chest and head."""
    imp = {m: json.dumps((ESTATICO / m).as_uri()) for m in ("bola-3d.js", "mergulho-3d.js")}
    script = f"""
import * as THREE from {json.dumps((ESTATICO.parent / "vendor/three/three.module.js").as_uri())};
import {{ animarGoleiro }} from {json.dumps(MODULO.as_uri())};
import {{ montarJogador }} from {json.dumps((ESTATICO / "boneco-3d.js").as_uri())};
import {{ alvoDoGoleiro, encaixa, planejarVoo }} from {imp["bola-3d.js"]};
import {{ planoMergulho }} from {imp["mergulho-3d.js"]};
const lance = {json.dumps(lance)};
const bolaEm = new THREE.Vector3(0, 0.11, 11);
const voo = planejarVoo(lance, bolaEm, {{ ms: 600 }});
const tGolpe = 3000;
const chegada = tGolpe + 600 * voo.fim;
const tl = {{
  lance, voo, tGolpe, lento: 1, t0: 0, tArma: 2700, bolaEm,
  alvoGoleiro: alvoDoGoleiro(lance, voo),
  mergulho: planoMergulho({{ tGolpe, chegada, defesa: lance.resultado === "defesa" }}),
  encaixe: encaixa(lance, voo),
}};
const pose = (calmo) => {{
  const g = montarJogador({{ camisa: 1, calcao: 2, meia: 3, luvas: 4 }});
  animarGoleiro(g, chegada + 1500, tl, {{ bolaEm, calmo }});
  g.grupo.updateMatrixWorld(true);
  const em = (o) => o.getWorldPosition(new THREE.Vector3());
  const maos = [g.partes.cotoveloE, g.partes.cotoveloD].map((c) => em(c.children[1]));
  const ate = (alvo) => Math.max(...maos.map((m) => m.distanceTo(alvo)));
  return {{ juntas: maos[0].distanceTo(maos[1]), cabeca: ate(em(g.partes.cabeca)) }};
}};
// calmo: no reaction (less motion asked), the same landing: what the reaction alone changes
console.log(JSON.stringify({{ reage: pose(false), parado: pose(true) }}));
"""
    return rodar(script)


def test_encaixe_abraca_a_bola_e_frango_leva_as_maos_a_cabeca():
    encaixe = _pose_depois(
        {
            "chute": {"alvo": [500, 250], "barra": 500},
            "defesa": {"lado": "fica", "saida": False},
            "resultado": "defesa",
            "onde": [500, 250],
        }
    )
    # both gloves come together around the ball (a hug), from wherever the save left them
    assert encaixe["reage"]["juntas"] < 0.35 < encaixe["parado"]["juntas"]
    frango = _pose_depois(
        {
            "chute": {"alvo": [560, 250], "barra": 500},
            "defesa": {"lado": "direita", "saida": False},
            "resultado": "gol",
            "onde": [560, 250],
        }
    )
    assert frango["reage"]["cabeca"] < 0.4  # hands on his head
    # (the dive already took his arms up high: the elbows bend them onto his head)
    assert frango["reage"]["cabeca"] < frango["parado"]["cabeca"] - 0.1
