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
        # each bone rides its joint rigidly (the head's bone starts at the neck, 0.18 m under)
        assert abs(saida["posado"][nome] - d) < 1e-4 and d < 0.2, nome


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


def test_braco_erguido_liga_a_forma_do_ombro():
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
descansar(j);
const forma = () => {
  j.grupo.updateMatrixWorld(true);
  let k = 0;
  j.grupo.traverse((o) => {
    // the deltoid's push, or past level the delta-mush correction that takes its place
    for (const nome of ["ombroD", "cimaD"]) {
      const i = o.morphTargetDictionary?.[nome];
      if (i !== undefined) k = Math.max(k, o.morphTargetInfluences[i]);
    }
  });
  return k;
};
const parado = forma();
j.partes.bracoD.rotation.z = 2.6;
console.log(JSON.stringify({ parado, erguido: forma() }));
""")
    assert saida["parado"] == 0
    assert saida["erguido"] > 0.5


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
    # the cup lifter pumps his arm around -pi (festa-3d.js): the shoulder's helper bone and its
    # shape must move smoothly through it, not flip (it flickered, dev 2026-12-12)
    saida = rodar("""
const j = novo();
vestirCorpo(j, modelo);
const aux = {};
j.grupo.traverse((o) => o.isBone && /^ombro/.test(o.name) && (aux[o.name] = o));
let pior = 0;
const casos = [["E", [0.25, -0.35, 0.2]], ["D", [-0.25, 0.35, -0.2]]];
for (const [lado, zs] of casos) {
  for (const z of zs) {
    let antes = null;
    for (let x = -1.2; x >= -3.4; x -= 0.004) {
      j.partes[`braco${lado}`].rotation.set(x, 0, z);
      j.grupo.updateMatrixWorld(true);
      const q = new THREE.Quaternion().setFromRotationMatrix(aux[`ombro${lado}`].matrixWorld);
      if (antes) pior = Math.max(pior, 2 * Math.acos(Math.min(1, Math.abs(q.dot(antes)))));
      antes = q;
    }
    j.partes[`braco${lado}`].rotation.set(0, 0, 0);
  }
}
console.log(JSON.stringify({ pior }));
""")
    assert saida["pior"] < 0.02  # rad per 0.004 rad of arm: no jump anywhere on the way up
