"""The kicker's strikes (animacao-3d.js): one per kind of shot, the boot meeting the ball as it
leaves, and a run-up and strike with no jumps from one frame to the next."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static/geral"

CHAPA = {"alvo": [150, 250], "barra": 500}
PEITO = {"alvo": [850, 800], "barra": 640}
CAVADINHA = {"alvo": [500, 500], "barra": 500, "cavadinha": True}

# A kick as mano-cena.js times it: at the ball at 1500, the result at `chega`, the strike at 2100.
PREPARO = """
const THREE = await import(new URL("../vendor/three/three.module.js", a3url));
console.warn = () => {};
const j = b3.montarJogador({ camisa: 0xffffff, calcao: 0, meia: 0xffffff });
const bola = new THREE.Vector3(0, 0.11, 11);
const d = new THREE.Vector3(0, 0, -1);
const cobranca = (chute, chega = 0) => {
  j.grupo.position.set(-0.9, j.quadril, 13.2);
  const tl = {
    t0: 0, tChute: 1500, tGolpe: Infinity, antecipa: 320, tArma: 1870, lance: null, lento: 1, d,
    inicio: j.grupo.position.clone(),
    plantio: bola.clone().addScaledVector(d, -0.14)
      .addScaledVector(new THREE.Vector3(-d.z, 0, d.x), -0.1),
  };
  const recebe = () => Object.assign(tl, { lance: { chute }, tGolpe: 2100, tTipo: chega });
  if (!chega) recebe();
  return (t) => {
    if (!tl.lance && t >= chega) recebe();
    a3.animarBatedor(j, t, tl);
    j.grupo.updateMatrixWorld(true);
  };
};
const bota = () => new THREE.Vector3(0, 0, 0.06).applyMatrix4(j.partes.tornozeloE.matrixWorld);
"""


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    a3 = (ESTATICO / "animacao-3d.js").as_uri()
    b3 = (ESTATICO / "boneco-3d.js").as_uri()
    script = (
        f"const a3url = {json.dumps(a3)};const a3 = await import(a3url);"
        f"const b3 = await import({json.dumps(b3)});{PREPARO}"
        f"console.log(JSON.stringify(await (async () => {{ {corpo} }})()));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize(
    ("chute", "tipo"),
    [
        (CAVADINHA, "cavadinha"),
        (PEITO, "peito"),  # strong
        ({"alvo": [200, 750], "barra": 500}, "peito"),  # aimed high
        (CHAPA, "chapa"),  # placed low
        ({"alvo": [200, 700], "barra": 450, "trajetoria": "pelo_lado"}, "chapa"),  # curled
        (None, "peito"),  # not known yet
    ],
)
def test_tipo_de_batida_pelo_chute(chute, tipo):
    assert _rodar(f"return a3.tipoDeBatida({json.dumps(chute)});") == tipo


def test_corrida_acelera_e_freia_sem_tranco():
    passos = _rodar("return Array.from({length: 201}, (_, i) => a3.perfilCorrida(i / 200));")
    assert passos[0] == 0
    assert passos[-1] == pytest.approx(1)
    v = [b - a for a, b in zip(passos, passos[1:], strict=False)]
    assert all(x >= 0 for x in v)
    assert v[0] < 0.001 and v[-1] < 0.001  # from a standstill, to a stop on the plant foot
    assert max(abs(b - a) for a, b in zip(v, v[1:], strict=False)) < 0.0005  # speed never jumps


@pytest.mark.parametrize("chute", [CHAPA, PEITO, CAVADINHA], ids=["chapa", "peito", "cavadinha"])
def test_a_bota_chega_na_bola_quando_ela_sai_e_fica_enquanto_ela_achata(chute):
    d = _rodar(
        f"const em = cobranca({json.dumps(chute)});"
        "const no_pe = a3.NO_PE;"
        "return [2080, 2090, 2100, 2100 + no_pe / 2, 2100 + no_pe - 1]"
        ".map((t) => (em(t), bota().distanceTo(bola)));"
    )
    assert d[0] > d[1] > d[2]  # coming in fast
    # on the ball as it leaves (bola-3d.js: the strike is the ball's start); the chapa meets it
    # with the inside of a turned-out boot, a little off its centre
    assert d[2] < 0.12
    # held there while the ball sits squashed on the boot, not going on through it
    assert d[3] == pytest.approx(d[2], abs=0.005)
    assert d[4] == pytest.approx(d[2], abs=0.005)


@pytest.mark.parametrize("chute", [CHAPA, PEITO, CAVADINHA], ids=["chapa", "peito", "cavadinha"])
def test_resultado_no_ultimo_instante_nao_da_salto(chute):
    """Live, the shot is known only 50 ms before the strike: its wind-up blends in, no snap."""
    saltos = _rodar(
        f"const em = cobranca({json.dumps(chute)}, 2050);"
        "const juntas = ['corpo', 'pernaD', 'joelhoD', 'bracoE', 'bracoD', 'pernaE', 'joelhoE'];"
        "let antes = null; let quadril = 0; const junta = [0, 0];"
        "for (let t = 0; t <= 2800; t += 4) {"
        "  em(t);"
        "  const r = juntas.map((k) => j.partes[k].rotation.toArray().slice(0, 3));"
        "  const agora = { pos: j.grupo.position.clone(), r };"
        "  if (antes) {"
        "    quadril = Math.max(quadril, agora.pos.distanceTo(antes.pos));"
        "    r.forEach((x, i) => x.forEach((v, e) => {"
        "      const k = +(i >= 5);"
        "      junta[k] = Math.max(junta[k], Math.abs(v - antes.r[i][e]));"
        "    }));"
        "  }"
        "  antes = agora;"
        "}"
        "return {quadril, junta};"
    )
    assert saltos["quadril"] < 0.04  # m in 4 ms: a sprint, never a teleport
    assert saltos["junta"][0] < 0.2  # rad in 4 ms: the body, the arms, the standing leg
    # the kicking leg's whip is the fastest; its knee gives sharply where the boot brushes the
    # grass (a nearly straight leg: 1 cm shorter is a big bend), as it did before (0.38)
    assert saltos["junta"][1] < 0.5


def test_chega_na_bola_sem_parar_de_supetao():
    v = _rodar(
        "const em = cobranca(null, 99999);"
        "const z = (t) => (em(t), j.grupo.position.z);"
        "return [1300, 1400, 1480, 1496].map((t) => Math.abs(z(t + 4) - z(t)) / 4);"
    )
    # slowing down over the last stride, to nothing at the plant (m/ms)
    assert v[0] > v[1] > v[2] > v[3]
    assert v[3] < 0.2 * v[0]


def test_replay_goleiro_comeca_na_posicao_inicial():
    # The replay runs the keeper's frames again from before the strike: after the dive, a frame
    # before it must stand him up again, not leave him lying as the dive ended.
    girado, de_pe = _rodar("""
    const mg = await import(new URL("./mano-mergulho.js", a3url));
    const g = b3.montarJogador({ camisa: 0xffff00, calcao: 0, meia: 0xffff00, luvas: 0xffffff });
    const tl = {
      t0: 0, tChute: 1500, tGolpe: 2100, antecipa: 320, tArma: 1870, lento: 1, d,
      lance: { resultado: "gol", defesa: { lado: "esquerda" } },
      alvoGoleiro: new THREE.Vector3(-2.4, 0.9, 0.2),
    };
    tl.mergulho = mg.planoMergulho({ tGolpe: 2100, chegada: 2700 });
    const rot = () =>
      g.grupo.rotation.toArray().slice(0, 3).map((v) => Math.round(v * 1000) / 1000);
    a3.animarGoleiro(g, 3500, tl, { bolaEm: bola });
    const fim = rot();
    a3.animarGoleiro(g, 1850, tl, { bolaEm: bola });
    return [fim, rot()];
    """)
    assert girado != [0, 0, 0]  # the dive did turn him
    assert de_pe == [0, 0, 0]
