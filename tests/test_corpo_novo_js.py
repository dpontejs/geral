"""The new body (corpo-novo.js) hangs the real GLB on the capsule rig's joints, in node."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static"
# the vendored addons import the bare "three" (the page's import map maps it): the same here
GANCHO = (
    "data:text/javascript,"
    + "export async function resolve(s, c, n) {"
    + f"return n(s === 'three' ? {json.dumps((ESTATICO / 'vendor/three/three.module.js').as_uri())}"
    + " : s, c); }"
)


def rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"""
import {{ register }} from "node:module";
import {{ readFileSync }} from "node:fs";
register({json.dumps(GANCHO)});
const THREE = await import({json.dumps((ESTATICO / "vendor/three/three.module.js").as_uri())});
const {{ GLTFLoader }} = await import(
  {json.dumps((ESTATICO / "vendor/three/addons/loaders/GLTFLoader.js").as_uri())});
const {{ clone }} = await import(
  {json.dumps((ESTATICO / "vendor/three/addons/utils/SkeletonUtils.js").as_uri())});
const {{ montarJogador, descansar, podarBonecos }} = await import(
  {json.dumps((ESTATICO / "geral/boneco-3d.js").as_uri())});
const {{ prepararModelo, vestirCorpo }} = await import(
  {json.dumps((ESTATICO / "geral/corpo-novo.js").as_uri())});
const glb = readFileSync({json.dumps(str(ESTATICO / "geral/modelos/boneco.glb"))});
const gltf = await new GLTFLoader().parseAsync(
  glb.buffer.slice(glb.byteOffset, glb.byteOffset + glb.byteLength), "");
const modelo = prepararModelo(gltf.scene, clone, null);
const novo = (luvas = null) => montarJogador({{ camisa: 1, calcao: 2, meia: 3, luvas }});
const ossos = (j) => {{
  const m = {{}};
  j.grupo.traverse((o) => {{ if (o.isBone) m[o.name] = o.matrixWorld.toArray(); }});
  return m;
}};
const posar = (j) => {{
  j.grupo.position.set(1, 0.2, -3);
  j.grupo.rotation.y = 0.7;
  j.partes.peito.rotation.y = 0.3;
  j.partes.pernaE.rotation.x = -1.1;
  j.partes.joelhoE.rotation.x = 0.9;
  j.partes.bracoD.rotation.z = 2.4;
  j.partes.cotoveloE.rotation.x = -1.2;
}};
{corpo}
"""
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_trocar_no_meio_do_lance_da_o_mesmo_corpo():
    # the model arrives mid-kick: the body must be the one it would have had from the start
    saida = rodar("""
const antes = novo();
vestirCorpo(antes, modelo);
posar(antes);
antes.grupo.updateMatrixWorld(true);
const depois = novo();
posar(depois);
vestirCorpo(depois, modelo);
depois.grupo.updateMatrixWorld(true);
console.log(JSON.stringify({ antes: ossos(antes), depois: ossos(depois) }));
""")
    assert set(saida["antes"]) == set(saida["depois"])
    for nome, m in saida["antes"].items():
        assert all(abs(a - b) < 1e-5 for a, b in zip(m, saida["depois"][nome], strict=True)), nome


def test_ossos_seguem_as_juntas():
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const pos = (o) => new THREE.Vector3().setFromMatrixPosition(o.matrixWorld);
const longe = () => {
  j.grupo.updateMatrixWorld(true);
  const d = {};
  j.grupo.traverse((o) => {
    if (o.isBone && j.partes[o.name]) d[o.name] = pos(o).distanceTo(pos(j.partes[o.name]));
  });
  return d;
};
const parado = longe();
posar(j);
console.log(JSON.stringify({ parado, posado: longe() }));
""")
    assert len(saida["parado"]) >= 13
    for nome, d in saida["parado"].items():
        if nome in ("bracoD", "cotoveloD"):
            continue  # posar raises the right arm: its shoulder rides the collarbone (test below)
        # each bone rides its joint rigidly (the head's bone starts at the neck, 0.18 m under)
        assert abs(saida["posado"][nome] - d) < 1e-4 and d < 0.2, nome


def test_ombro_sobe_com_o_braco_e_o_braco_sobe_inteiro_com_ele():
    # scapulohumeral rhythm: past ~30° of arm, a third of the elevation is the shoulder girdle's,
    # so the shoulder joint rises; the arm rides it as animated (holding the hand still folded the
    # straight arm 70° over the head), so the hand rises by just as much, and sobeOmbro says how far
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const inv = {};
for (const n of ["bracoD", "cotoveloD"]) inv[n] = modelo.pares[n].clone().invert();
const osso = {};
j.grupo.traverse((o) => o.isBone && (osso[o.name] = o));
// the joint's frame as the model's bone carries it
const junta = (n) => osso[n].matrixWorld.clone().multiply(inv[n]);
const ponto = (m, y) => new THREE.Vector3(0, y, 0).applyMatrix4(m);
// the model's hand: on its forearm bone's y, where the joint alone (no girdle) would put it
const cotovelo = () => j.partes.cotoveloD.matrixWorld.clone().multiply(modelo.pares.cotoveloD);
const medir = (x, z) => {
  j.partes.bracoE.rotation.set(x, 0, -z);
  j.partes.bracoD.rotation.set(x, 0, z);
  j.grupo.updateMatrixWorld(true);
  const ombro = ponto(junta("bracoD"), 0).sub(ponto(j.partes.bracoD.matrixWorld, 0));
  const mao = ponto(osso.cotoveloD.matrixWorld, 0.31).sub(ponto(cotovelo(), 0.31));
  const media = j.sobeOmbro(new THREE.Vector3()).y;
  return { sobe: ombro.y, mao: mao.distanceTo(ombro), media: Math.abs(media - ombro.y) };
};
console.log(JSON.stringify({
  parado: medir(0, 0.12), festa: medir(-2.75, 0.35), taca: medir(-3.1, 0),
}));
""")
    assert abs(saida["parado"]["sobe"]) < 1e-4 and saida["parado"]["mao"] < 1e-4
    for pose in ("festa", "taca"):
        assert saida[pose]["sobe"] > 0.04, pose
        assert saida[pose]["mao"] < 1e-4, pose
        # the arms mirror: the mean rises as each one, sideways it cancels
        assert saida[pose]["media"] < 1e-4, pose


def test_capsulas_somem_e_ficam_cabelo_e_luvas():
    saida = rodar("""
const camada0 = (j) => {
  const n = [];
  j.grupo.traverse((o) => {
    if (!o.isMesh || !o.layers.isEnabled(0) || !o.visible) return;
    if (o.isSkinnedMesh) n.push("glb");
    else if (o === j.cabelo.calota) n.push("cabelo");
    else n.push(o.material === j.mats.luvas ? "luva" : "capsula");
  });
  return n;
};
const linha = novo(); vestirCorpo(linha, modelo);
const goleiro = novo(0xffffff); vestirCorpo(goleiro, modelo);
console.log(JSON.stringify({ linha: camada0(linha), goleiro: camada0(goleiro) }));
""")
    assert "capsula" not in saida["linha"] and "glb" in saida["linha"]
    assert "cabelo" in saida["linha"]
    # the keeper's gloves come with the model now: no capsule glove left on screen
    assert "luva" not in saida["goleiro"] and "capsula" not in saida["goleiro"]
    assert "glb" in saida["goleiro"]


def test_teto_de_bonecos_larga_os_mais_antigos_fora_de_vista():
    saida = rodar("""
const cena = new THREE.Group();
const cache = new Map();
for (const k of ["a", "b", "c", "d", "e"]) {
  const j = novo();
  j.grupo.visible = k === "a"; // "a", the oldest, is in the lance on screen
  cena.add(j.grupo);
  cache.set(k, { j });
}
const b = cache.get("b").j;
vestirCorpo(b, modelo);
podarBonecos(cache, 3, (v) => v.j);
console.log(JSON.stringify({
  ficam: [...cache.keys()],
  largado: b.largado === true,
  fora: b.grupo.parent === null,
  naCena: cena.children.length,
}));
""")
    assert saida["ficam"] == ["a", "d", "e"]  # the oldest out of sight go; on screen stays
    assert saida["largado"] and saida["fora"] and saida["naCena"] == 3


def test_opcao_da_url_vale_para_a_aba_depois_que_a_sala_reescreve_o_endereco():
    # creating a room calls history.replaceState: ?corpo=1 must survive it (and a reload)
    modulo = json.dumps((ESTATICO / "geral/corpo-novo.js").as_uri())
    saida = rodar(f"""
const guardado = new Map();
globalThis.sessionStorage = {{
  getItem: (k) => guardado.get(k) ?? null,
  setItem: (k, v) => guardado.set(k, v),
}};
globalThis.location = {{ search: "?corpo=1" }};
const a = await import({modulo} + "?a");
location.search = "";
const depois = a.corpoLigado();
const recarregada = (await import({modulo} + "?b")).corpoLigado();
location.search = "?corpo=0";
const desligada = (await import({modulo} + "?c")).corpoLigado();
console.log(JSON.stringify({{ depois, recarregada, desligada }}));
""")
    assert saida == {"depois": True, "recarregada": True, "desligada": False}


def test_luvas_do_modelo_vestem_o_material_das_luvas_do_goleiro():
    saida = rodar("""
const g = novo(0xabcdef);
vestirCorpo(g, modelo);
const cores = [];
g.grupo.traverse((o) => {
  if (o.isSkinnedMesh && o.visible && o.material === g.mats.luvas) cores.push(1);
});
console.log(JSON.stringify({ luvas: cores.length }));
""")
    assert saida["luvas"] >= 1


def test_ombro_nao_salta_com_o_braco_erguido_da_festa():
    # the cup lifter pumps his arm around -pi (festa-3d.js): the shoulder's helper bone and the
    # arm's bones must move smoothly through it, not flip (it flickered, dev 2026-12-12)
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const aux = {};
const ossoDoBraco = /^(ombro|braco|umero|cotovelo|torcao|mao)/;
j.grupo.traverse((o) => o.isBone && ossoDoBraco.test(o.name) && (aux[o.name] = o));
let pior = 0;
const casos = [["E", [0.25, -0.35, 0.2]], ["D", [-0.25, 0.35, -0.2]]];
for (const [lado, zs] of casos) {
  for (const z of zs) {
    let antes = null;
    for (let x = -1.2; x >= -3.4; x -= 0.004) {
      j.partes[`braco${lado}`].rotation.set(x, 0, z);
      j.grupo.updateMatrixWorld(true);
      // the shoulder's helper and the arm's two bones (the girdle and the IK move them too)
      const qs = ["ombro", "braco", "cotovelo", "torcao1", "torcao2", "mao"].map((n) =>
        new THREE.Quaternion().setFromRotationMatrix(aux[`${n}${lado}`].matrixWorld));
      const giro = (q, i) => 2 * Math.acos(Math.min(1, Math.abs(q.dot(antes[i]))));
      if (antes) qs.forEach((q, i) => (pior = Math.max(pior, giro(q, i))));
      antes = qs;
    }
    j.partes[`braco${lado}`].rotation.set(0, 0, 0);
  }
}
console.log(JSON.stringify({ pior }));
""")
    assert saida["pior"] < 0.02  # rad per 0.004 rad of arm: no jump anywhere on the way up


def test_mao_e_cotovelo_ficam_virados_como_a_animacao_mandou():
    # the arm's twist grows from none at the shoulder (it pinched the sleeve at the body) to all of
    # it at the elbow: the elbow's tip and the hand face where the animation turned them (with
    # the twist all in the forearm, the elbow faced ~140° off and the arm seemed bent backwards)
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const osso = {};
j.grupo.traverse((o) => o.isBone && (osso[o.name] = o));
const torcao = modelo.ajudantes.D.torcao[2];
const giro = (x, y, z, nome = "maoD") => {
  j.partes.bracoD.rotation.set(x, y, z);
  j.grupo.updateMatrixWorld(true);
  // the hand as the joints alone would turn it (no girdle, no untwisting)
  const cot = j.partes.cotoveloD.matrixWorld.clone().multiply(modelo.pares.cotoveloD);
  const alvo = nome === "maoD" ? cot.clone().multiply(torcao) : cot;
  const q0 = new THREE.Quaternion().setFromRotationMatrix(alvo);
  const q1 = new THREE.Quaternion().setFromRotationMatrix(osso[nome].matrixWorld);
  // the forearm re-aimed from the hand at the risen elbow: the only turn the hand may take
  const v = (m, y) => new THREE.Vector3(0, y, 0).applyMatrix4(m);
  const H = v(cot, 0.31);
  const mira = v(cot, 0).sub(H).angleTo(v(osso.cotoveloD.matrixWorld, 0).sub(H));
  return 2 * Math.acos(Math.min(1, Math.abs(q0.dot(q1)))) - mira;
};
console.log(JSON.stringify({
  torcido: giro(0.2, 1.0, 0.1), frente: giro(-1.5, 0, 0), festa: giro(-2.75, 0, 0.35),
  taca: giro(-3.1, 0, 0),
  cotovelo_festa: giro(-2.75, 0, 0.35, "cotoveloD"), cotovelo_taca: giro(-3.1, 0, 0, "cotoveloD"),
}));
""")
    for pose, angulo in saida.items():
        assert angulo < 0.01, pose


def test_luva_do_goleiro_e_a_mao_nova_maior_e_com_o_material_das_luvas():
    # the keeper's glove is the model's own hand: its material swapped and the hand bone 20% bigger
    saida = rodar("""
const ver = (j) => {
  const pecas = {};
  j.grupo.traverse((o) => {
    if (!o.isSkinnedMesh || !o.visible) return;
    const n = o.userData.peca;
    if (n === "mao" || n === "luva") pecas[n] = o.material === j.mats.luvas ? "luvas" : "pele";
  });
  let mao;
  j.grupo.traverse((o) => o.isBone && o.name === "maoD" && (mao = o));
  return { pecas, escala: +new THREE.Vector3().setFromMatrixScale(mao.matrixWorld).x.toFixed(3) };
};
const linha = novo(); vestirCorpo(linha, modelo); linha.grupo.updateMatrixWorld(true);
const goleiro = novo(0xabcdef); vestirCorpo(goleiro, modelo); goleiro.grupo.updateMatrixWorld(true);
console.log(JSON.stringify({ linha: ver(linha), goleiro: ver(goleiro) }));
""")
    assert saida["linha"]["pecas"] == {"mao": "pele"}
    assert saida["goleiro"]["pecas"] == {"mao": "luvas", "luva": "luvas"}
    assert abs(saida["goleiro"]["escala"] / saida["linha"]["escala"] - 1.2) < 0.01


def test_palma_nao_vira_para_fora_com_os_bracos_erguidos_pela_lateral():
    # raised sideways with no turn of its own, the arm ends with the palm facing out (Codman's
    # paradox): a person turns the forearm on the way up. Raised forward, the palms already face in.
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const osso = {};
j.grupo.traverse((o) => o.isBone && (osso[o.name] = o));
// the palm: what faces the thigh with the arm hanging, as the hand bone carries it
const palma = {};
const eixo = (n) => new THREE.Vector3().setFromMatrixPosition(osso[n].matrixWorld);
const medir = (x, z) => {
  j.partes.bracoE.rotation.set(x, 0, -z);
  j.partes.bracoD.rotation.set(x, 0, z);
  j.grupo.updateMatrixWorld(true);
  const r = {};
  for (const [l, lado] of [["E", -1], ["D", 1]]) {
    const m = osso[`mao${l}`].matrixWorld;
    palma[l] ??= new THREE.Vector3(-lado, 0, 0).transformDirection(m.clone().invert());
    const p = palma[l].clone().transformDirection(m);
    r[l] = { fora: p.x * lado, frente: p.z, pulso: eixo(`mao${l}`).toArray() };
  }
  return r;
};
medir(0, 0);
const passos = [];
for (let z = 0.1; z < 2.9; z += 0.05) passos.push(medir(0, z).D);
console.log(JSON.stringify({ asas: medir(0, 1.45), v: medir(-0.3, 2.35), alto: medir(-0.3, 2.62),
  frente: medir(-2.8, 0.15), passos }));
""")
    for lado in ("E", "D"):
        assert saida["v"][lado]["fora"] < 0.15, saida["v"][lado]
        assert saida["alto"][lado]["fora"] < 0.15, saida["alto"][lado]
        assert saida["v"][lado]["frente"] > 0.7, saida["v"][lado]
        assert saida["frente"][lado]["fora"] < -0.9, saida["frente"][lado]
        assert abs(saida["asas"][lado]["frente"]) < 0.2, saida["asas"][
            lado
        ]  # wings: palms down, as before
    # no jump on the way up
    for a, b in zip(saida["passos"], saida["passos"][1:], strict=False):
        assert abs(a["fora"] - b["fora"]) < 0.2 and abs(a["frente"] - b["frente"]) < 0.2


def test_tronco_nao_abre_em_asas_com_os_bracos_erguidos():
    # half the shirt's width under the armpits (the sleeve left out): it was 0.20 m with the arms
    # down and 0.32 m with them up in a V
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const v = new THREE.Vector3();
const lados = [];
j.grupo.traverse((o) => {
  if (!o.isSkinnedMesh || o.userData.peca !== "camisa") return;
  const { position, skinWeight, skinIndex } = o.geometry.attributes;
  for (let i = 0; i < position.count; i++) {
    let braco = 0;
    for (let k = 0; k < 4; k++)
      if (/^(braco|umero|cotovelo)/.test(o.skeleton.bones[skinIndex.getComponent(i, k)].name))
        braco += skinWeight.getComponent(i, k);
    const y = position.getY(i);
    if (braco < 0.5 && y > 1.2 && y < 1.44) lados.push([o, i]);
  }
});
const largura = (e, d = e) => {
  j.partes.bracoE.rotation.set(0, 0, -e);
  j.partes.bracoD.rotation.set(0, 0, d);
  j.grupo.updateMatrixWorld(true);
  const m = { E: 0, D: 0 };
  for (const [o, i] of lados) {
    o.skeleton.update();
    o.getVertexPosition(i, v).applyMatrix4(o.matrixWorld);
    if (v.x < 0) m.E = Math.max(m.E, -v.x);
    else m.D = Math.max(m.D, v.x);
  }
  return m;
};
const forma = (x) => {
  for (const b of ["bracoE", "bracoD"]) j.partes[b].rotation.set(x, 0, 0);
  j.grupo.updateMatrixWorld(true);
  const [o] = lados[0];
  return o.morphTargetInfluences[o.morphTargetDictionary.axilaD];
};
console.log(JSON.stringify({ frente: forma(-1.57), n: lados.length, baixo: largura(0.12),
  asas: largura(1.45),
  v: largura(2.35), alto: largura(2.8), um: largura(0.12, 2.35) }));
""")
    assert saida["n"] > 200
    for lado in ("E", "D"):
        assert 0.19 < saida["baixo"][lado] < 0.22, saida
        for pose in ("asas", "v", "alto"):
            assert saida[pose][lado] < 0.26, (pose, saida[pose])
    assert saida["frente"] < 0.01  # reaching forward, the shape folded the chest's stripes
    # one arm up: the other side stays as it was
    assert abs(saida["um"]["E"] - saida["baixo"]["E"]) < 0.005, saida
