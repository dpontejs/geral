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
const cobranca = (chute, chega = 0, de = null, mais = 0, golpe = null) => {
  j.grupo.position.set(de?.x ?? -0.9, j.quadril, de?.z ?? 13.2);
  const tl = {
    t0: 0, tChute: 1500 + mais, tGolpe: Infinity, tPrevisto: 2100 + mais, antecipa: 320,
    tArma: 1870 + mais,
    lance: null, lento: 1, d,
    inicio: j.grupo.position.clone(),
    plantio: bola.clone().addScaledVector(d, -0.14)
      .addScaledVector(new THREE.Vector3(-d.z, 0, d.x), -0.1),
  };
  const tGolpe = golpe ?? 2100 + mais;
  const recebe = () => Object.assign(tl, { lance: { chute }, tGolpe, tTipo: chega });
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
        # the plant lands PISA (120 ms) before the strike expected at 2100
        "return [1300, 1780, 1880, 1960, 1976, 1992, 2092]"
        ".map((t) => Math.abs(z(t + 4) - z(t)) / 4);"
    )
    corre, *freia, planta, depois, golpe = v
    # slowing down over the last stride with no jolt (m/ms), into the plant still on the move
    # (dev, 2026-12-02, after the motion review: he runs into the kick and brakes over it)
    assert all(
        a > b
        for a, b in zip(
            [corre, *freia, planta, depois], [*freia, planta, depois, golpe], strict=False
        )
    )
    assert planta > 0.4 * corre
    assert golpe < 0.1 * corre  # and nearly still at the strike


def test_corrida_nao_para_antes_do_golpe():
    """The run flows into the strike (dev, 2026-12-02): the plant foot lands as the leg comes
    through, no standing still by the ball before it is kicked."""
    parado = _rodar(
        f"const em = cobranca({json.dumps(PEITO)});"
        "let antes = null; let desde = null; let maior = 0; let correu = false;"  # forward travel
        "for (let t = 0; t <= 2100; t += 4) {"
        "  em(t);"
        "  const p = j.grupo.position.clone();"
        "  if (antes) {"
        "    const mexe = Math.abs(p.z - antes.z) > 0.0005;"
        "    if (mexe) correu = true;"
        "    if (correu && !mexe) desde ??= t;"
        "    if (mexe && desde !== null) { maior = Math.max(maior, t - desde); desde = null; }"
        "  }"
        "  antes = p;"
        "}"
        "if (desde !== null) maior = Math.max(maior, 2100 - desde);"
        "return maior;"
    )
    assert parado < 150  # ms: at most the plant foot's beat before the leg comes through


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


CORRIDAS = [
    "reta",
    "diagonal",
    "curva",
    "curtinha",
    "cristiano",
    "neymar",
    "recomeco",
    "bruno",
    "rene",
]
PES = [(PEITO, "peito"), (PEITO, "bico"), (CHAPA, "chapa"), (CHAPA, "fora")]


@pytest.mark.parametrize("corrida", CORRIDAS)
@pytest.mark.parametrize(("chute", "pe"), PES, ids=[p for _, p in PES])
def test_jeito_nao_muda_o_lance(corrida, chute, pe):
    """Each run-up and foot (mano-visual.js jeito) is cosmetic (dev, 2026-12-02): the strike
    keeps its time, the boot meets the ball as it leaves, the keeper's dive keeps its plan."""
    r = _rodar(f"""
    const mg = await import(new URL("./mano-mergulho.js", a3url));
    const jeito = {{ corrida: {json.dumps(corrida)}, angulo: 0.2, inclina: 0.08, bracos: 1.3,
      pe: {{ peito: {json.dumps(pe)}, chapa: {json.dumps(pe)} }} }};
    j.jeito = jeito;
    const s = a3.inicioDaCorrida(bola, d, jeito);
    const em = cobranca({json.dumps(chute)}, 0, s, 1000);
    const mergulho = mg.planoMergulho({{ tGolpe: 3100, chegada: 3700 }});
    const antes = JSON.stringify(mergulho);
    let ant = null; let salto = 0; let quadril = 0; let desde = null; let parado = 0;
    let correu = false; let naBola = null;
    for (let t = 0; t <= 3800; t += 4) {{
      em(t);
      if (t === 3100) naBola = bota().distanceTo(bola);
      const pos = j.grupo.position.clone();
      const r = ['corpo', 'pernaD', 'joelhoD', 'bracoE', 'bracoD']
        .map((k) => j.partes[k].rotation.toArray().slice(0, 3));
      if (ant) {{
        quadril = Math.max(quadril, pos.distanceTo(ant.pos));
        r.forEach((x, i) => x.forEach((v, e) => {{
          salto = Math.max(salto, Math.abs(v - ant.r[i][e]));
        }}));
        if (t <= 3100) {{
          const mexe = pos.distanceTo(ant.pos) > 0.0005 && Math.abs(pos.z - ant.pos.z) > 0.0002;
          if (mexe) correu = true;
          if (correu && !mexe) desde ??= t;
          if (mexe && desde !== null) {{ parado = Math.max(parado, t - desde); desde = null; }}
        }}
      }}
      ant = {{ pos, r }};
    }}
    if (desde !== null) parado = Math.max(parado, 3100 - desde);
    return {{ naBola, salto, quadril, parado,
      mesmoMergulho: JSON.stringify(mergulho) === antes }};
    """)
    assert r["naBola"] < 0.12
    assert r["mesmoMergulho"]
    assert r["quadril"] < 0.04  # m in 4 ms
    assert r["salto"] < 0.2  # rad in 4 ms: the body, the arms, the standing leg
    if corrida != "recomeco":  # (it stops halfway on purpose)
        assert r["parado"] < 150


@pytest.mark.parametrize("espera", ["balanca", "quica", "firme", None])
def test_goleiro_espera_do_seu_jeito_sem_salto_e_mergulha_no_mesmo_tempo(espera):
    """The keeper's wait (mano-visual.js jeito) moves him differently but never jumps a frame,
    and the dive keeps its plan: takeoff and full stretch at the same times."""
    r = _rodar(f"""
    const mg = await import(new URL("./mano-mergulho.js", a3url));
    const g = b3.montarJogador({{ camisa: 0xffff00, calcao: 0, meia: 0xffff00, luvas: 0xffffff }});
    g.jeito = {json.dumps(espera)} && {{ espera: {json.dumps(espera)}, bracos: 1.25, ritmo: 1.2,
      fase: 2 }};
    const tl = {{
      t0: 0, tChute: 1500, tGolpe: 2100, tArmaFixo: 1870, antecipa: 320, lento: 1, d,
      lance: {{ resultado: "gol", defesa: {{ lado: "esquerda" }} }},
      alvoGoleiro: new THREE.Vector3(-2.4, 0.9, 0.2),
    }};
    tl.mergulho = mg.planoMergulho({{ tGolpe: 2100, chegada: 2700 }});
    const plano = JSON.stringify(tl.mergulho);
    const juntas = ["corpo", "peito", "pernaE", "pernaD", "joelhoE", "joelhoD", "bracoE", "bracoD"];
    let ant = null; let salto = 0; let anda = 0; const xs = []; let peito = 0; let pAnt = null;
    for (let t = 0; t <= 3200; t += 4) {{
      a3.animarGoleiro(g, t, tl, {{ bolaEm: bola }});
      const r = juntas.map((k) => g.partes[k].rotation.toArray().slice(0, 3));
      const pos = g.grupo.position.clone();
      if (t < 1700) xs.push(pos.x);
      // the chest a beat behind the pelvis, through the dive too: never a snap
      const pr = g.partes.peito.rotation.toArray().slice(0, 3);
      if (pAnt) pr.forEach((v, e) => (peito = Math.max(peito, Math.abs(v - pAnt[e]))));
      pAnt = pr;
      if (t > 2000) continue;
      if (ant) {{
        anda = Math.max(anda, pos.distanceTo(ant.pos));
        r.forEach((x, i) => x.forEach((v, e) => {{
          salto = Math.max(salto, Math.abs(v - ant.r[i][e]));
        }}));
      }}
      ant = {{ pos, r }};
    }}
    return {{ salto, anda, peito, mesmo: JSON.stringify(tl.mergulho) === plano,
      vai: Math.max(...xs) - Math.min(...xs) }};
    """)
    assert r["mesmo"]
    assert r["salto"] < 0.08  # rad in 4 ms
    assert r["anda"] < 0.01  # m in 4 ms
    assert r["peito"] < 0.06  # rad in 4 ms
    if espera == "balanca":
        assert r["vai"] > 0.12  # he really shifts his weight side to side


def test_monotona_passa_pelos_pontos_sem_voltar_atras():
    v = _rodar(
        "const f = a3.monotona([[0, 0], [0.3, 0.46], [0.62, 0.46], [1, 1]]);"
        "return Array.from({length: 101}, (_, i) => f(i / 100));"
    )
    assert v[0] == 0 and v[-1] == pytest.approx(1)
    assert v[30] == pytest.approx(0.46) and v[62] == pytest.approx(0.46)
    assert all(abs(x - 0.46) < 1e-9 for x in v[30:63])  # stopped on the spot, not drifting
    assert all(b >= a - 1e-12 for a, b in zip(v, v[1:], strict=False))  # never back


@pytest.mark.parametrize("chute", [CHAPA, PEITO], ids=["chapa", "peito"])
def test_resultado_atrasado_pela_rede_segura_o_balanco_sem_salto(chute):
    """Live the result comes after the expected strike (the network): the thigh holds mid-swing
    and the strike is 50 ms after it arrives, with no jump and the boot on the ball."""
    r = _rodar(
        f"const em = cobranca({json.dumps(chute)}, 2150, null, 0, 2200);"
        "const juntas = ['corpo', 'peito', 'pernaD', 'joelhoD', 'bracoE', 'bracoD', 'pernaE'];"
        "let antes = null; let salto = 0; let quadril = 0; let naBola = null;"
        "for (let t = 1900; t <= 2400; t += 4) {"
        "  em(t);"
        "  if (t === 2200) naBola = bota().distanceTo(bola);"
        "  const r = juntas.map((k) => j.partes[k].rotation.toArray().slice(0, 3));"
        "  const pos = j.grupo.position.clone();"
        "  if (antes) {"
        "    quadril = Math.max(quadril, pos.distanceTo(antes.pos));"
        "    r.slice(0, 6).forEach((x, i) => x.forEach((v, e) => {"
        "      salto = Math.max(salto, Math.abs(v - antes.r[i][e]));"
        "    }));"
        "  }"
        "  antes = { pos, r };"
        "}"
        "return { salto, quadril, naBola };"
    )
    assert r["naBola"] < 0.12
    assert r["quadril"] < 0.04
    assert r["salto"] < 0.2


@pytest.mark.parametrize("espera", ["balanca", "quica", "firme", None])
def test_goleiro_sai_do_parado_para_a_espera_sem_salto(espera):
    # dev, 2026-12-03: the keeper stands set while the kick is chosen (prontoGoleiro) and his own
    # wait began mid-swing when the kick started: from that still pose, it eases in
    r = _rodar(f"""
    const g = b3.montarJogador({{ camisa: 0xffff00, calcao: 0, meia: 0xffff00, luvas: 0xffffff }});
    g.jeito = {json.dumps(espera)} && {{ espera: {json.dumps(espera)}, bracos: 1.25, ritmo: 1.2,
      fase: 2 }};
    const juntas = ["corpo", "pernaE", "pernaD", "joelhoE", "joelhoD", "bracoE", "bracoD"];
    const foto = () => [g.grupo.position.toArray(),
      ...juntas.map((k) => g.partes[k].rotation.toArray().slice(0, 3))];
    g.grupo.position.set(0, b3.GOLEIRO_QUADRIL, 0.35);
    a3.prontoGoleiro(g, 0);
    const parado = foto();
    const tl = {{ t0: 0, tChute: 1500, tGolpe: Infinity, tArmaFixo: 1870, lento: 1, d,
      lance: null }};
    a3.animarGoleiro(g, 0, tl, {{ bolaEm: bola }});
    const comeco = foto();
    let dif = 0;
    const d1 = (v, a, b) => Math.max(v, Math.abs(a - b));
    parado.forEach((a, i) => a.forEach((v, e) => (dif = d1(dif, v, comeco[i][e]))));
    return dif;
    """)
    assert r < 0.02  # the kick's first frame is the still pose he stood in
