"""The net (campo-3d.js geometriaDaRede, bola-3d.js sacudirRede): on a goal the ball pushes a
pocket into it and drops inside, the net always behind the ball, and it settles back; nothing
moves on any other result. Cosmetic: the ball's arrival (voo.chegada) is not touched."""

import json
import shutil
import subprocess
from itertools import pairwise
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static/geral"

PREPARO = """
const THREE = await import(new URL("../vendor/three/three.module.js", c3url));
const geo = c3.geometriaDaRede();
const base = Float32Array.from(geo.attributes.position.array);
const rede = { geometry: geo, userData: { base } };
const lance = (onde, resultado = "gol") => ({ onde, resultado, chute: {} });
const voo = (onde) => b3.planejarVoo(lance(onde), new THREE.Vector3(0, 0.11, 11), { ms: 520 });
const vertices = () => {
  const a = geo.attributes.position.array, b = rede.userData.base, out = [];
  for (let i = 0; i < a.length; i += 3) {
    out.push([a[i], a[i + 1], a[i + 2], b[i], b[i + 1], b[i + 2]]);
  }
  return out;
};
const R = 0.13;
const mexido = () =>
  Math.max(...vertices().map(([x, y, z, bx, by, bz]) => Math.hypot(x - bx, y - by, z - bz)));
"""


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    c3 = (ESTATICO / "campo-3d.js").as_uri()
    b3 = (ESTATICO / "bola-3d.js").as_uri()
    script = (
        f"const c3url = {json.dumps(c3)};const c3 = await import(c3url);"
        f"const b3 = await import({json.dumps(b3)});{PREPARO}"
        f"console.log(JSON.stringify(await (async () => {{ {corpo} }})()));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


CANTOS = [[80, 150], [920, 850], [500, 500], [300, 950]]


@pytest.mark.parametrize("onde", CANTOS)
def test_bola_afunda_a_rede_e_a_rede_fica_atras_dela(onde):
    r = _rodar(f"""
      const plano = voo({json.dumps(onde)});
      let fundo = 0, furou = 0;
      for (let dt = 0; dt <= 3; dt += 0.01) {{
        const p = b3.bolaDepois(plano, "gol", dt);
        b3.sacudirRede(rede, plano, "gol", dt);
        fundo = Math.max(fundo, c3.fundoDaRede(p.x, p.y) - (p.z - R));
        // the back panel's knots right behind the ball: never in front of its back
        for (const [x, y, z, bx, by, bz] of vertices()) {{
          if (Math.abs(bz - c3.fundoDaRede(bx, by)) > 1e-6) continue;
          const r = Math.hypot(x - p.x, y - p.y);
          if (r > 0.1) continue;
          furou = Math.max(furou, z - (p.z - Math.sqrt(R * R - r * r)));
        }}
      }}
      return {{ fundo, furou }};
    """)
    assert r["fundo"] > 0.15  # the pocket: the ball goes past where the net hangs
    assert r["furou"] < 0.02  # and the net is always behind it


@pytest.mark.parametrize("onde", CANTOS)
def test_rede_afunda_so_perto_da_bola_e_volta_ao_lugar(onde):
    r = _rodar(f"""
      const plano = voo({json.dumps(onde)});
      const toque = b3.naRede(plano);
      b3.sacudirRede(rede, plano, "gol", toque.toque + 0.11);
      const p = b3.bolaDepois(plano, "gol", toque.toque + 0.11);
      let longe = 0, perto = 0;
      for (const [x, y, z, bx, by, bz] of vertices()) {{
        const d = Math.hypot(bx - p.x, by - p.y, bz - p.z);
        const mexeu = Math.hypot(x - bx, y - by, z - bz);
        if (d > 2.5) longe = Math.max(longe, mexeu);
        else perto = Math.max(perto, mexeu);
      }}
      b3.sacudirRede(rede, plano, "gol", 4);
      const parada = mexido();
      const pAntes = b3.bolaDepois(plano, "gol", 0);
      return {{ longe, perto, parada, chegada: plano.chegada.toArray(), pAntes: pAntes.toArray() }};
    """)
    assert r["perto"] > 0.2
    assert r["longe"] < 0.02
    assert r["parada"] < 0.01
    assert r["pAntes"] == pytest.approx(r["chegada"])  # leaves from where the flight lands


@pytest.mark.parametrize("resultado", ["defesa", "trave", "fora"])
def test_rede_parada_sem_gol(resultado):
    mexeu = _rodar(f"""
      const plano = voo([200, 300]);
      b3.sacudirRede(rede, plano, "gol", 0.3);
      b3.sacudirRede(rede, plano, {json.dumps(resultado)}, 0.3);
      return mexido();
    """)
    assert mexeu == 0


def test_rede_presa_na_armacao():
    # the net hangs (a belly at the back, the roof sags) but its edges are on the frame
    r = _rodar("""
      const { meia, altura, fundo } = c3.GOL;
      return {
        canto: c3.fundoDaRede(meia + 0.06, 0), topo: c3.fundoDaRede(0, altura + 0.06),
        meio: c3.fundoDaRede(0, altura / 2), fundo,
      };
    """)
    assert r["canto"] == pytest.approx(-r["fundo"])
    assert r["topo"] == pytest.approx(-r["fundo"])
    assert r["meio"] < -r["fundo"] - 0.05


@pytest.mark.parametrize("chute", [{}, {"cavadinha": True}, {"curva": 0.8}])
def test_giro_da_bola_continuo_do_voo_ao_fim(chute):
    # pure of the clock (it used to add a turn per frame): no frame rate shows in it
    r = _rodar(f"""
      const l = {{ chute: {json.dumps(chute)} }};
      const voo = [...Array(101).keys()].map((i) => b3.giroDaBola(l, i / 100, 0));
      const depois = [...Array(100).keys()].map((i) => b3.giroDaBola(l, 1, i * 0.03));
      return {{ voo, depois, zero: b3.giroDaBola(l, 0, 0) }};
    """)
    seq = r["voo"] + r["depois"]
    assert r["zero"] == [0, 0, 0]
    assert max(abs(b[0] - a[0]) for a, b in pairwise(seq)) < 0.2
    assert abs(seq[-1][0] - seq[-2][0]) < 0.01  # it stops
    assert (seq[-1][0] > 0) == bool(chute.get("cavadinha"))  # a chip turns back


def test_rebote_da_barreira_igual_nos_dois():
    r = _rodar("""
      const plano = b3.planejarVoo({ onde: [500, 600], resultado: "barreira", chute: {} },
        new THREE.Vector3(0, 0.11, 20), { falta: true, ms: 700 });
      return [0.2, 0.6].map((dt) => [b3.bolaDepois(plano, "barreira", dt).toArray(),
                                     b3.bolaDepois(plano, "barreira", dt).toArray()]);
    """)
    for a, b in r:
        assert a == b


@pytest.mark.parametrize("cavadinha", [True, False])
def test_cavadinha_defendida_fica_nas_maos_e_as_outras_rebatem(cavadinha):
    # dev, 2026-12-04: the chip caught in the middle bounced off and crossed his head
    r = _rodar(f"""
      const l = {{ onde: [507, 550], resultado: "defesa", defesa: {{ lado: "fica" }},
                   chute: {{ cavadinha: {json.dumps(cavadinha)} }} }};
      const v = b3.planejarVoo(l, new THREE.Vector3(0, 0.11, 11), {{ ms: 1150 }});
      const contato = new THREE.Vector3(0.05, 1.3, 0.75);
      const tl = {{ lance: l, tGolpe: 0, voo: v, lento: 1, contato,
                   mergulho: {{ toque: 1150, pausa: 0 }} }};
      const fimVoo = 1150;
      const bola = new THREE.Object3D(), malha = new THREE.Object3D();
      const bolaEm = new THREE.Vector3(0, 0.11, 11);
      const onde = (t) => (b3.porBola({{ bola, malha }}, t, tl, {{ bolaEm, fimVoo }}),
                           bola.position.distanceTo(contato));
      return {{ chegou: onde(1150), depois: onde(1150 + 900), meio: onde(1150 * 0.7) }};
    """)
    assert r["chegou"] < 0.05  # the ball meets the glove
    if cavadinha:
        assert r["depois"] < 0.05  # held: caught against his chest
    else:
        assert r["depois"] > 1  # parried away
