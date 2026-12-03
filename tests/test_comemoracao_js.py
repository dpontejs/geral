"""The celebrations after a kick (comemoracao-3d.js): pure of the clock, smooth, never through
the grass, the same in both browsers."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static/geral"


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"const cm = await import({json.dumps((ESTATICO / 'comemoracao-3d.js').as_uri())});"
        f"const b3 = await import({json.dumps((ESTATICO / 'boneco-3d.js').as_uri())});"
        "console.warn = () => {};"
        f"console.log(JSON.stringify(await (async () => {{ {corpo} }})()));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout.strip().splitlines()[-1])


def test_quem_comemora():
    assert _rodar("return ['gol', 'defesa', 'fora', 'trave'].map(cm.quemComemora);") == [
        "batedor",
        "goleiro",
        "goleiro",
        "goleiro",
    ]


@pytest.mark.parametrize("calmo", [False, True], ids=["normal", "calmo"])
def test_cada_comemoracao_e_suave_e_repetivel(calmo):
    r = _rodar(f"""
    const j = b3.montarJogador({{ camisa: 0xffffff, calcao: 0, meia: 0xffffff }});
    const juntas = ['corpo', 'peito', 'cabeca', 'pernaE', 'pernaD', 'joelhoE', 'joelhoD',
      'bracoE', 'bracoD', 'cotoveloE', 'cotoveloD'];
    const pose = () => juntas.flatMap((k) => j.partes[k].rotation.toArray().slice(0, 3));
    const out = {{}};
    for (const tipo of cm.COMEMORACOES) {{
      let ant = null; let salto = 0; let anda = 0; let ar = 0; let nan = false; let a0 = null;
      for (let ms = 0; ms <= 2600; ms += 4) {{
        const o = cm.comemorar(j, tipo, ms, {{ calmo: {json.dumps(calmo)} }});
        const p = pose();
        if (p.some(Number.isNaN) || !Number.isFinite(o.anda + o.ar + o.vira)) nan = true;
        if (ant) {{
          p.forEach((v, i) => (salto = Math.max(salto, Math.abs(v - ant.p[i]))));
          anda = Math.max(anda, Math.abs(o.anda - ant.o.anda));
          ar = Math.max(ar, Math.abs(o.ar - ant.o.ar));
        }}
        if (ms === 1000) a0 = JSON.stringify(p);
        ant = {{ p, o }};
      }}
      cm.comemorar(j, tipo, 1000, {{ calmo: {json.dumps(calmo)} }});
      out[tipo] = {{ salto, anda, ar, nan, igual: JSON.stringify(pose()) === a0,
        alto: Math.max(...[0, 500, 650, 1500, 2500].map((ms) => cm.comemorar(j, tipo, ms).ar)) }};
    }}
    return out;
    """)
    for tipo, v in r.items():
        assert not v["nan"], tipo
        assert v["igual"], tipo  # the same frame for the same moment
        assert v["salto"] < 0.25, tipo  # rad in 4 ms: no snap
        assert v["anda"] < 0.03 and v["ar"] < 0.03, tipo  # m in 4 ms
        assert v["alto"] < 0.4, tipo  # a leap, not a flight


def test_calmo_nao_pula():
    r = _rodar(
        "const j = b3.montarJogador({ camisa: 0xffffff, calcao: 0, meia: 0xffffff });"
        "return cm.COMEMORACOES.map((t) => Math.max(...Array.from({length: 650},"
        " (_, i) => cm.comemorar(j, t, i * 4, { calmo: true }).ar)));"
    )
    assert max(r) == 0


def test_comemoracao_poe_os_pes_no_chao():
    # the keeper's bent knees once left him floating (dev's motion review): whatever the pose,
    # his lowest piece is on the grass, unless it is a leap
    r = _rodar(
        "const j = b3.montarJogador({ camisa: 0xffffff, calcao: 0, meia: 0xffffff });"
        "const ant = cm.capturar(j); const out = [];"
        "for (const res of ['gol', 'defesa', 'fora']) for (let f = 0; f < 5; f++)"
        " for (const ms of [300, 900, 1600, 2400]) {"
        "  const o = cm.festejar({ quem: j, antes: ant, resultado: res, festa: f, ms,"
        "    base: [0, 5], frente: [0, 1] });"
        "  j.grupo.updateMatrixWorld(true);"
        "  out.push([cm.festaDe(res, f), ms, b3.alturaDoChao(j)]);"
        " }"
        "return out;"
    )
    for tipo, ms, h in r:
        assert -0.005 < h < (0.4 if tipo == "soco" else 0.005), (tipo, ms, h)
