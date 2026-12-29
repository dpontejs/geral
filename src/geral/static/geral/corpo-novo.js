// The modelled body (scripts/boneco/boneco.py → modelos/boneco.glb) on the joints of the capsule
// rig: the animations move the same joints, and each bone of the model copies its joint's matrix.
// Loaded in the background: a match opens on the capsules and swaps each player when the model
// arrives; if it fails, the capsules stay (CORPO_NOVO, docs: card #125).
import * as THREE from "../vendor/three/three.module.js";
import { BRANCO, ESTAMPAS, FONTE_NUMERO, PRETO, QUADRIL, descansar, escudoCarregado, medidas, montarJogador } from "./boneco-3d.js";
import { claro } from "./campo-3d.js";
import { DETALHES } from "./uniformes-historicos.js";

const ABRE = 1.2; // the arms at the model's rest (rad from vertical, near a T), the same as boneco.py
const MOLDE = 1024; // the shirt's atlas (boneco.py): front, back, sleeves and the trims' band
const OLHO = new THREE.MeshStandardMaterial({ color: 0x15110e, roughness: 0.35 });
// The cartoon outline (inverted hull): each piece drawn again, its back faces pushed out along
// the normals by a constant width on screen (in clip space), so it stays a line far off too.
const CONTORNO = new THREE.MeshBasicMaterial({ color: 0x14110f, side: THREE.BackSide });
CONTORNO.onBeforeCompile = (sh) => {
  sh.vertexShader = sh.vertexShader.replace(
    "#include <project_vertex>",
    `#include <project_vertex>
    vec4 nTela = projectionMatrix * modelViewMatrix * vec4(objectNormal, 0.0);
    gl_Position.xy += normalize(nTela.xy + 1e-6) * 0.0022 * gl_Position.w;`,
  );
};
const SOLA = new THREE.MeshStandardMaterial({ color: 0x1b1b1b, roughness: 0.9 }); // the boots' soles and studs

let modelo = null; // prepararModelo(), once loaded
let carga = null;
const esperando = [];

// ?corpo=1 turns the new body on for this tab before the flag is (to try it on a phone), ?corpo=0
// off: kept in sessionStorage, as creating a room rewrites the address and some links reload.
const OPCAO = (() => {
  if (typeof location === "undefined") return null;
  const q = new URLSearchParams(location.search).get("corpo");
  try {
    if (q === "1" || q === "0") sessionStorage.setItem("corpo", q);
    return sessionStorage.getItem("corpo");
  } catch {
    return q; // storage blocked: this page only
  }
})();

/** On for this page: ?corpo= for this tab, else the CORPO_NOVO flag (data-corpo). */
function corpoLigado() {
  if (OPCAO) return OPCAO === "1";
  return typeof document !== "undefined" && document.querySelector("[data-corpo]")?.dataset.corpo === "1";
}

/**
 * Ask for the new body on a player: now if the model is in, else when it arrives. The first ask
 * starts the download (the loaders come only with it). `molde`: the shirt atlas' side in px
 * (texture LOD: 512 where the camera stays far, a quarter of the memory).
 */
function pedirCorpoNovo(j, { molde = MOLDE } = {}) {
  if (modelo) return vestirCorpo(j, modelo, molde);
  esperando.push([j, molde]);
  adiantarCorpo();
}

/** Start the model's download, once, before any player asks for it; resolves when it is in (or
 * failed, and the capsules stay). */
function adiantarCorpo() {
  return (carga ??= carregar("/static/geral/modelos").then(
    (m) => {
      modelo = m;
      for (const [e, lado] of esperando.splice(0)) vestirCorpo(e, m, lado);
    },
    (erro) => {
      esperando.length = 0;
      console.warn("corpo novo: fica o de cápsulas", erro);
    },
  ));
}

// the deploy's version (the import map loads this module with ?v=): a new model is fetched anew
const VERSAO = new URL(import.meta.url).search;

async function carregar(base) {
  const [{ GLTFLoader }, { clone }, ao] = await Promise.all([
    import("../vendor/three/addons/loaders/GLTFLoader.js"),
    import("../vendor/three/addons/utils/SkeletonUtils.js"), // each clone gets its own bones
    imagem(`${base}/boneco-ao.webp${VERSAO}`),
  ]);
  const gltf = await new GLTFLoader().loadAsync(`${base}/boneco.glb${VERSAO}`);
  return prepararModelo(gltf.scene, clone, ao);
}

const imagem = (src) =>
  typeof Image === "undefined"
    ? Promise.resolve(null)
    : new Promise((ok) => {
        const i = new Image();
        i.onload = () => ok(i);
        i.onerror = () => ok(null); // without the baked shade the shirt is just flatter
        i.src = src;
      });

/**
 * Measure, once, each bone against its joint on a capsule player at rest: the same numbers fit
 * every player, so a player swapped mid-move gets the same body as one swapped standing.
 */
function prepararModelo(cena, clonar, ao) {
  const molde = montarJogador({ camisa: 0, calcao: 0, meia: 0 });
  const { partes } = molde;
  descansar(molde);
  partes.bracoE.rotation.z = -ABRE;
  partes.bracoD.rotation.z = ABRE;
  cena.position.y = -QUADRIL; // the GLB's origin is the ground; the player's group, the hip
  molde.grupo.add(cena);
  molde.grupo.updateMatrixWorld(true);
  const pares = {};
  const ajudantes = {};
  const repouso = {};
  cena.traverse((o) => {
    if (o.isMesh && ["meia", "calcao"].includes(o.material.name)) desdobrar(o.geometry);
    if (!o.isBone) return;
    if (partes[o.name]) pares[o.name] = partes[o.name].matrixWorld.clone().invert().multiply(o.matrixWorld);
    const r = /^(braco|cotovelo|umero1|umero2|torcao1|torcao2|mao)([ED])$/.exec(o.name);
    if (r) repouso[o.name] = partes.peito.matrixWorld.clone().invert().multiply(o.matrixWorld);
    const m = /^ombro([ED])$/.exec(o.name);
    if (!m) return;
    const B = partes[`braco${m[1]}`];
    const Pinv = partes.peito.matrixWorld.clone().invert();
    const lado = m[1] === "E" ? -1 : 1;
    const ombro = new THREE.Vector3().setFromMatrixPosition(B.matrixWorld);
    ajudantes[m[1]] = {
      lado,
      esterno: ombro.clone().setX(lado * 0.04).applyMatrix4(Pinv), // the collarbone turns on the breastbone
      off: Pinv.clone().multiply(o.matrixWorld),
      // where the arm points at rest, on the chest (the capsule arm hangs along its -y)
      dir0: new THREE.Vector3(0, -1, 0).applyQuaternion(new THREE.Quaternion().setFromRotationMatrix(Pinv.clone().multiply(B.matrixWorld))),
      pivo: ombro.applyMatrix4(Pinv),
    };
  });
  for (const l in ajudantes) {
    const restC = repouso[`cotovelo${l}`];
    // the forearm's twist bones and the hand, on the forearm bone's frame (they all ride it at rest)
    const torcao = TORCAO.map((n) => restC.clone().invert().multiply(repouso[`${n}${l}`]));
    const restB = repouso[`braco${l}`];
    const umero = UMERO.map((n) => restB.clone().invert().multiply(repouso[`${n}${l}`]));
    Object.assign(ajudantes[l], { restB, restC, torcao, umero });
  }
  molde.grupo.remove(cena);
  const pronto = { cena, clonar, pares, ajudantes, ao };
  recolherAxilas(pronto);
  return pronto;
}

// The shirt's sides with the arms up. The mesh was made with the arms almost level and its sides
// follow them (76% at the armpit), so raised arms spread the trunk into wings: 0.20 m of half
// width with the arms down, 0.32 m in a V. A corrective shape per side (pose space deformation)
// brings them back: solved once, on the V, as the offset at rest that lands each point where it
// should be, and applied by how high the arm is (cinturaEscapular).
const AXILA_POSE = 2.35;
// [height, how much of the half width goes], on the posed body: from the waist to over the armpit
const AXILA = [[1.12, 0], [1.23, 0.12], [1.3, 0.2], [1.37, 0.27], [1.46, 0.32], [1.55, 0.21], [1.66, 0]];
const noPerfil = (y) => {
  const i = AXILA.findIndex(([h]) => y < h);
  if (i <= 0) return 0;
  const [[y0, a], [y1, b]] = [AXILA[i - 1], AXILA[i]];
  return THREE.MathUtils.lerp(a, b, THREE.MathUtils.smoothstep(y, y0, y1));
};

function recolherAxilas(m) {
  const malhas = [];
  m.cena.traverse((o) => o.isSkinnedMesh && o.material.name === "camisa" && malhas.push(o));
  const j = montarJogador({ camisa: 0, calcao: 0, meia: 0 });
  vestirCorpo(j, m, 0); // (no canvas side, no outline: only its bones are read)
  j.partes.bracoE.rotation.z = -AXILA_POSE;
  j.partes.bracoD.rotation.z = AXILA_POSE;
  j.grupo.updateMatrixWorld(true);
  const posadas = [];
  j.grupo.traverse((o) => o.isSkinnedMesh && o.userData.peca === "camisa" && posadas.push(o));
  const p = new THREE.Vector3();
  const M = new THREE.Matrix4();
  const B = new THREE.Matrix4();
  malhas.forEach((malha, n) => {
    const { geometry: geo } = malha;
    const posada = posadas[n];
    const { position, skinIndex, skinWeight } = geo.attributes;
    const formas = { axilaE: new Float32Array(position.count * 3), axilaD: new Float32Array(position.count * 3) };
    for (let i = 0; i < position.count; i++) {
      // the point's blended matrix, from rest to the posed world
      M.elements.fill(0);
      for (let k = 0; k < 4; k++) {
        const w = skinWeight.getComponent(i, k);
        if (!w) continue;
        const q = skinIndex.getComponent(i, k);
        B.multiplyMatrices(posada.skeleton.bones[q].matrixWorld, posada.skeleton.boneInverses[q]);
        for (let e = 0; e < 16; e++) M.elements[e] += w * B.elements[e];
      }
      M.multiply(posada.bindMatrix);
      p.fromBufferAttribute(position, i).applyMatrix4(M);
      const x = Math.abs(p.x);
      // the middle of the shirt (crest, number) stays; past the armpit, the sleeve is the arm's
      const k = noPerfil(p.y) * THREE.MathUtils.smoothstep(x, 0.06, 0.2) * (1 - THREE.MathUtils.smoothstep(x, 0.33, 0.46));
      if (!k) continue;
      const forma = p.x < 0 ? formas.axilaE : formas.axilaD;
      p.set(p.x * (1 - k), p.y, p.z).applyMatrix4(M.invert());
      forma[3 * i] = p.x - position.getX(i);
      forma[3 * i + 1] = p.y - position.getY(i);
      forma[3 * i + 2] = p.z - position.getZ(i);
    }
    for (const [nome, forma] of Object.entries(formas)) {
      const { morphAttributes: alvos } = geo;
      malha.morphTargetDictionary[nome] = alvos.position.length;
      malha.morphTargetInfluences.push(0);
      alvos.position.push(new THREE.BufferAttribute(forma, 3));
      // every shape needs its normals when one has them: these barely turn
      alvos.normal?.push(new THREE.BufferAttribute(new Float32Array(forma.length), 3));
    }
  });
}

/**
 * The socks' and shorts' texture is laid from the front, across and up (a hooped sock, a stripe
 * down the shorts' sides): the model brings them with no unwrap.
 */
function desdobrar(geo) {
  geo.computeBoundingBox();
  const { min, max } = geo.boundingBox;
  const { position } = geo.attributes;
  const uv = new Float32Array(position.count * 2);
  for (let i = 0; i < position.count; i++) {
    uv[2 * i] = (position.getX(i) - min.x) / (max.x - min.x);
    uv[2 * i + 1] = (position.getY(i) - min.y) / (max.y - min.y);
  }
  geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
}

/** Hide the capsules and hang the model's body on the player's joints. */
function vestirCorpo(j, m, lado = MOLDE) {
  if (j.molde || j.largado) return; // a player already let go (largarJogador) stays let go
  const { partes, mats } = j;
  const tela = typeof document === "undefined" ? null : document.createElement("canvas");
  if (tela) tela.width = tela.height = lado;
  const mapa = tela && new THREE.CanvasTexture(tela);
  if (mapa) {
    mapa.colorSpace = THREE.SRGBColorSpace;
    mapa.anisotropy = 4;
    mats.camisa.normalMap = relevo();
    mats.camisa.normalScale.set(0.7, 0.7);
    mats.camisa.needsUpdate = true;
  }
  j.molde = {
    mapa,
    pintar(kit, numero) {
      if (!tela) return;
      pintarMolde(tela, kit, numero, m.ao, j.nome);
      mapa.needsUpdate = true;
    },
  };
  // the hair stays the capsule rig's, with strands in relief; the head (with a face) and the
  // keeper's gloves come with the model
  const ficam = new Set([j.cabelo.calota, j.cabelo.extra, j.cabelo.faixa, ...(j.tracos ?? [])]);
  j.grupo.traverse((o) => o.isMesh && !ficam.has(o) && o.layers.set(1));
  if (tela) {
    mats.cabelo.normalMap = fios();
    mats.cabelo.normalScale.set(0.8, 0.8);
    mats.cabelo.needsUpdate = true;
  }
  const raiz = m.clonar(m.cena);
  j.grupo.add(raiz);
  const pares = [];
  const ajudantes = [];
  const torcoes = {};
  const formas = { barra: [], axilaE: [], axilaD: [] };
  raiz.traverse((o) => {
    if (o.isBone && (m.pares[o.name] || /^(ombro|umero1|umero2|torcao1|torcao2|mao)[ED]$/.test(o.name))) {
      o.matrixAutoUpdate = false;
      o.matrixWorldAutoUpdate = false;
      if (m.pares[o.name]) pares.push([o, partes[o.name], m.pares[o.name]]);
      else if (!o.name.startsWith("ombro")) torcoes[o.name] = o;
      else ajudantes.push({ ...m.ajudantes[o.name.at(-1)], osso: o, B: partes[`braco${o.name.at(-1)}`] });
    }
    for (const f in formas) if (o.morphTargetDictionary?.[f] !== undefined) formas[f].push([o, o.morphTargetDictionary[f]]);
    if (o.isMesh) {
      o.frustumCulled = false;
      o.castShadow = true;
      const n = o.material.name;
      o.userData.peca = n;
      o.material =
        n === "antebraco" ? (mats.luvas ? mats.lado : mats.pele)
        : ["gola", "punho", "barra"].includes(n) ? mats.camisa
        : n === "sobrancelha" ? mats.cabelo
        : n === "olho" ? OLHO
        : n === "sola" ? SOLA
        : n === "luva" || n === "mao" ? (mats.luvas ?? mats.pele)
        : (mats[n] ?? mats.pele);
      // the keeper's glove is the hand itself in the gloves' colour, 20% bigger (cinturaEscapular),
      // with the velcro cuff; the others, bare hands
      if (n === "luva" && !mats.luvas) o.visible = false;
    }
  });
  // the outline: on the full-size body only (the Figurinha's far camera saves the draw calls)
  if (lado >= MOLDE) {
    const pecas = [];
    raiz.traverse((o) => o.isSkinnedMesh && o.visible && !["olho", "sobrancelha"].includes(o.userData.peca) && pecas.push(o));
    for (const o of pecas) {
      const c = new THREE.SkinnedMesh(o.geometry, CONTORNO);
      c.bind(o.skeleton, o.bindMatrix);
      c.morphTargetInfluences = o.morphTargetInfluences; // the same shapes (shoulders, hem)
      c.morphTargetDictionary = o.morphTargetDictionary;
      c.position.copy(o.position);
      c.quaternion.copy(o.quaternion);
      c.scale.copy(o.scale);
      c.frustumCulled = false;
      o.parent.add(c);
    }
  }
  if (j.vestido) {
    j.molde.pintar(...j.vestido);
    if (mapa) (mats.camisa.map = mapa), mats.camisa.color.set(0xffffff), (mats.camisa.needsUpdate = true);
  }
  const P = partes.peito;
  const osso = Object.fromEntries(pares.map(([o]) => [o.name, o]));
  for (const a of ajudantes) {
    const l = a.lado < 0 ? "E" : "D";
    a.braco = osso[`braco${l}`];
    a.cotovelo = osso[`cotovelo${l}`];
    a.torcoes = TORCAO.map((n) => torcoes[`${n}${l}`]);
    a.umeros = UMERO.map((n) => torcoes[`${n}${l}`]);
    a.mao = mats.luvas ? LUVA : 1;
    a.axila = formas[`axila${l}`];
    a.sobe = new THREE.Vector3(); // how far the girdle lifted the shoulder, in the world
  }
  // the hands rise with the shoulders: what holds them (the cup) goes up by their mean, in the world
  j.sobeOmbro = (v) => v.addVectors(ajudantes[0].sobe, ajudantes[1].sobe).multiplyScalar(0.5);
  // the shirt's hem trails the body (secondary motion): a follower of the hips' speed
  // shortcut: driven by the frame clock, so the hem alone may differ a hair between browsers; fine while it is cosmetic
  const vento = { onde: null, quando: 0, k: 0 };
  const _quadril = new THREE.Vector3();
  const original = j.grupo.updateMatrixWorld.bind(j.grupo);
  j.grupo.updateMatrixWorld = (force) => {
    original(force);
    if (formas.barra.length && typeof performance !== "undefined") {
      const agora = performance.now();
      _quadril.setFromMatrixPosition(partes.corpo.matrixWorld);
      const dt = (agora - vento.quando) / 1000;
      if (vento.onde && dt > 0.004) {
        const v = Math.hypot(_quadril.x - vento.onde.x, _quadril.z - vento.onde.z) / dt; // m/s on the ground
        // past a sprint it is a jump (a new play, or a scene posing him ahead to plan): no wind
        const alvo = v > 12 ? vento.k : THREE.MathUtils.clamp(v / 7, 0, 1);
        vento.k += (alvo - vento.k) * (1 - Math.exp(-dt / 0.15));
        for (const [malha, i] of formas.barra) malha.morphTargetInfluences[i] = vento.k;
      }
      if (dt > 0.004 || !vento.onde) (vento.onde = _quadril.clone()), (vento.quando = agora);
    }
    for (const [o, junta, off] of pares) o.matrixWorld.multiplyMatrices(junta.matrixWorld, off);
    for (const a of ajudantes) cinturaEscapular(a, P);
  };
  j.grupo.updateMatrixWorld(true);
}

// Scapulohumeral rhythm (an auto clavicle): past ~30° of arm, a third of the elevation is the
// shoulder girdle's (collarbone and blade turning up on the breastbone), the rest the shoulder's.
// The animations move one shoulder joint; here the girdle lifts that joint, the skin over the
// shoulder rides the girdle (the helper bone) and the arm, bent as animated, rides the risen
// shoulder: the hand goes up with it (j.sobeOmbro tells how far, for the cup in festa-3d.js).
const INICIO = 0.52; // the first 30° are the arm's alone
const RITMO = 1 / 3; // 2:1, arm to girdle (Inman, 1944)
// of the girdle's turn, the collarbone lifts the shoulder this much (all of it was a shrug to the ears)
const ELEVA = 0.7;
// the helper follows this much of the arm's sideways raise on the girdle: it turns on the shoulder,
// so its inner end dips as the arm rises and creased the chest in a V (half, before, 2026-12-12)
const SEGUE = 0.15;
const TORCAO = ["torcao1", "torcao2", "mao"]; // the forearm's twist bones and the hand (boneco.py)
const UMERO = ["umero1", "umero2"]; // the upper arm's twist bones (boneco.py)
const _B = new THREE.Matrix4();
const LUVA = 1.2; // the keeper's hand in a glove: the same hand, bigger
const _Pi = new THREE.Matrix4(), _A = new THREE.Matrix4(), _G = new THREE.Matrix4(), _Gw = new THREE.Matrix4();
const _R = new THREE.Matrix4(), _f0 = new THREE.Matrix4(), _t = new THREE.Matrix4(), _T = new THREE.Matrix4();
const _q = new THREE.Quaternion(), _qa = new THREE.Quaternion(), _qg = new THREE.Quaternion(), _id = new THREE.Quaternion();
const _d = new THREE.Vector3(), _S = new THREE.Vector3(), _E = new THREE.Vector3();
const _S2 = new THREE.Vector3(), _E2 = new THREE.Vector3();
const _u = new THREE.Vector3(), _v = new THREE.Vector3(), _y = new THREE.Vector3();
const _Z = new THREE.Vector3(0, 0, 1);

/**
 * The turn about `eixo` taking matrix `de` to matrix `para` (same direction, a twist). Raising the
 * arm twists it one way (-lado), up to ~170° in the cup's pump: the cut between -180° and 180° goes
 * to the other side, 90° the other way, where the arm does not go.
 */
function torcao(para, de, eixo, lado) {
  _qa.setFromRotationMatrix(para).multiply(_qg.setFromRotationMatrix(de).invert());
  if (_qa.w < 0) _qa.set(-_qa.x, -_qa.y, -_qa.z, -_qa.w);
  let tau = 2 * Math.atan2(_qa.x * eixo.x + _qa.y * eixo.y + _qa.z * eixo.z, _qa.w);
  if (tau * -lado < -Math.PI / 2) tau += lado * -2 * Math.PI;
  return tau;
}

// An arm raised sideways with no turn of its own ends with the palm facing out, backwards for a
// person (Codman's paradox): on the way up we turn the forearm, and the palms face front and in.
// The animations' joints give no such turn, so the forearm's twist bones do it here.
const PALMA = 1.9; // rad at the hand
/** How far the palm faces out (0 to 1) with the arm turned `q` on the chest: 0 hanging, level, or
 * raised forward (the palms face in already). */
const palmaParaFora = (q) => THREE.MathUtils.smoothstep(2 * (q.y * q.y + q.z * q.z) - 1, 0.1, 0.65);

/** `m` turned `angulo` about the axis `eixo` through `ponto` (the point of it nearest `m`). */
function girarEm(m, ponto, eixo, angulo) {
  _v.setFromMatrixPosition(m).sub(ponto);
  _v.copy(ponto).addScaledVector(eixo, _v.dot(eixo));
  _f0.makeTranslation(_v.x, _v.y, _v.z).multiply(_t.makeRotationAxis(eixo, angulo)).multiply(_R.makeTranslation(-_v.x, -_v.y, -_v.z));
  m.premultiply(_f0);
}

function cinturaEscapular(a, P) {
  _Pi.copy(P.matrixWorld).invert();
  _qa.setFromRotationMatrix(_A.multiplyMatrices(_Pi, a.B.matrixWorld)); // the arm on the chest
  _d.set(0, -1, 0).applyQuaternion(_qa);
  const sobe = Math.acos(THREE.MathUtils.clamp(-_d.y, -1, 1)); // 0 hanging, pi/2 level, pi overhead
  const g = RITMO * Math.max(0, sobe - INICIO);
  // the shirt's side (recolherAxilas): for an arm out or up; reaching forward, it folded the chest
  const recolhe = THREE.MathUtils.smoothstep(sobe, 0.6, 1.9) * (1 - THREE.MathUtils.smoothstep(Math.abs(_d.z), 0.4, 0.9));
  for (const [malha, i] of a.axila) malha.morphTargetInfluences[i] = recolhe;
  const fora = palmaParaFora(_qa); // (before _qa is reused)
  const e = a.esterno;
  _G.makeTranslation(e.x, e.y, e.z).multiply(_t.makeRotationZ(a.lado * g * ELEVA)).multiply(_A.makeTranslation(-e.x, -e.y, -e.z));
  // the helper: the girdle, then a little of the arm's swing on it since rest (direction to
  // direction: one turn, never the double cover that flipped at -pi in the cup's pump)
  _d.applyQuaternion(_qg.setFromAxisAngle(_Z, -a.lado * g * ELEVA));
  _q.setFromUnitVectors(a.dir0, _d);
  // the turn about the front-back axis (raising the arm sideways) dips the helper's inner end:
  // that part it follows a little; the rest (the arm forward, back) half, as the deltoid needs
  _qg.set(0, 0, _q.z, _q.w).normalize(); // swing-twist: the twist about z
  _q.multiply(_qa.copy(_qg).invert());
  _q.copy(_id.identity().slerp(_q, 0.5)).multiply(_qa.identity().slerp(_qg, SEGUE));
  const p = a.pivo;
  _A.makeTranslation(p.x, p.y, p.z).multiply(_t.makeRotationFromQuaternion(_q)).multiply(_R.makeTranslation(-p.x, -p.y, -p.z));
  a.osso.matrixWorld.multiplyMatrices(P.matrixWorld, _G).multiply(_A).multiply(a.off);
  // the model's arm as the joints put it: shoulder, elbow
  _S.setFromMatrixPosition(a.braco.matrixWorld);
  _E.setFromMatrixPosition(a.cotovelo.matrixWorld);
  // the whole arm rides the risen shoulder, bent as the animation bent it: holding the hand where it
  // was (two-bone IK) folded the straight arm 70° over the head (dev 2026-12-13); a straight arm
  // reaches higher with the shoulder up, and the cup follows the hands (festa-3d.js)
  _S2.copy(_S).applyMatrix4(_Gw.multiplyMatrices(P.matrixWorld, _G).multiply(_Pi));
  a.sobe.subVectors(_S2, _S);
  _E2.copy(_E).add(a.sobe);
  // the upper arm on the girdle, as a direction
  _u.subVectors(_E2, _S2).transformDirection(_Pi).applyQuaternion(_qg.setFromAxisAngle(_Z, -a.lado * g * ELEVA));
  // The arm's twist grows along it: none at the shoulder, all of it at the elbow. The animations
  // raise the arm forward and over (a turn about x), which from the model's arms-out rest is the
  // same direction twisted ~140° about the arm: at the shoulder, the skin's linear blend of that
  // twist with the untwisted body pinched the sleeve (candy wrapper); at the elbow the twist must
  // be all there, or the elbow's tip faces away from its bend and the arm seems bent backwards.
  _B.copy(a.braco.matrixWorld); // the upper arm and forearm as the animation turned them
  _T.copy(a.cotovelo.matrixWorld);
  _q.setFromUnitVectors(a.dir0, _u);
  _A.makeTranslation(p.x, p.y, p.z).multiply(_t.makeRotationFromQuaternion(_q)).multiply(_R.makeTranslation(-p.x, -p.y, -p.z));
  a.braco.matrixWorld.multiplyMatrices(P.matrixWorld, _G).multiply(_A).multiply(a.restB); // untwisted
  _B.premultiply(_f0.makeTranslation(a.sobe.x, a.sobe.y, a.sobe.z)); // the animation's, on the risen shoulder
  _y.subVectors(_E2, _S2).normalize();
  const tau = torcao(_B, a.braco.matrixWorld, _y, a.lado);
  for (let i = 0; i < 2; i++) {
    // each turns about the bone's axis, as the forearm below (the animation's) does: about the
    // mesh's own centre the turns met the elbow 2-3 cm apart, and the arm kinked there
    girarEm(a.umeros[i].matrixWorld.multiplyMatrices(a.braco.matrixWorld, a.umero[i]), _S2, _y, (tau * (i + 1)) / 3);
  }
  a.cotovelo.matrixWorld.copy(_T).premultiply(_f0.makeTranslation(a.sobe.x, a.sobe.y, a.sobe.z)); // forearm and hand as animated
  for (let i = 0; i < 3; i++) a.torcoes[i].matrixWorld.multiplyMatrices(a.cotovelo.matrixWorld, a.torcao[i]);
  if (fora) {
    // the palm turned in by the forearm, more and more down to the hand
    _y.setFromMatrixPosition(a.torcoes[2].matrixWorld).sub(_E2).normalize();
    for (let i = 0; i < 3; i++) girarEm(a.torcoes[i].matrixWorld, _E2, _y, (-a.lado * fora * PALMA * (i + 1)) / 3);
  }
  if (a.mao !== 1) a.torcoes[2].matrixWorld.scale(_v.setScalar(a.mao)); // the glove, about the wrist
}

// ---------------------------------------------------------------------------------------
// The shirt on the model's atlas (boneco.py): front 0-512 × 0-640, back 512-1024 × 0-640, the
// sleeves below (E left, D right), the trims' band at the foot. Front and back are flat
// projections: a metre is 800 px across and 914 down, so crest and number come 0.875× narrower.

function pintarMolde(tela, kit, numero, ao, nome = null) {
  const g = tela.getContext("2d");
  const s = tela.width / MOLDE; // painted in the atlas' 1024 px, at the canvas' size
  g.setTransform(s, 0, 0, s, 0, 0);
  const peca = (x, y, w, h, [estampa, params]) => {
    g.save();
    g.translate(x, y);
    g.beginPath();
    g.rect(0, 0, w, h);
    g.clip();
    ESTAMPAS[estampa](g, params, w, h);
    g.restore();
  };
  peca(0, 0, 512, 640, kit.camisa);
  peca(512, 0, 512, 640, kit.costas);
  for (const [x, lista] of [[0, kit.detalhes], [512, kit.detalhesCostas]])
    for (const [detalhe, params] of lista ?? []) {
      g.save();
      g.translate(x, 0);
      DETALHES[detalhe](g, params, 512, 640);
      g.restore();
    }
  const estampada = typeof kit.lado !== "string" || kit.lado === "estampa";
  for (const x of [0, 512]) {
    // (the left sleeve's seam reads right on the border with the other: its colour goes a little over)
    if (kit.mangas) peca(x, 640, 512, 350, kit.mangas[x / 512]), x && peca(512, 640, 3, 350, kit.mangas[0]);
    else if (estampada) {
      // The sleeve at the chest's scale: its 384 px are 0.2 m of cloth (640 px are 0.7 m on the
      // chest) and the arm is ~0.44 m around (the chest, 0.64 m). The pattern is painted on a
      // chest-sized cloth at that scale, its top at the armpit, and cut to the sleeve: the
      // sleeve's hoops line up with the chest's.
      const alto = 384 * (0.7 / 0.2);
      const largo = 512 * (0.64 / 0.44);
      const cava = ((1.67 - 1.55) / 0.7) * alto;
      g.save();
      g.beginPath();
      g.rect(x, 640, 512, 350);
      g.clip();
      g.translate(x - (largo - 512) / 2, 640 - cava);
      ESTAMPAS[kit.camisa[0]](g, kit.camisa[1], largo, alto);
      g.restore();
    } else {
      g.fillStyle = kit.lado;
      g.fillRect(x, 640, 512, 384);
    }
  }
  const escudo = kit.escudo && escudoCarregado(kit.escudo);
  if (escudo) {
    const alto = 640 * 0.13;
    g.save();
    g.imageSmoothingEnabled = false;
    const [lw, lh] = medidas(kit.escudo, escudo).map((m, i) => m * alto * (i ? 1 : 0.75));
    // the wearer's left chest (+x), off the moving shoulder; stars go up from there
    const [cx, pe] = kit.escudoEm ? [kit.escudoEm[0] * 512, kit.escudoEm[1] * 640 + lh / 2] : [300 + alto * 0.375, 160 + alto];
    g.drawImage(escudo, cx - lw / 2, pe - lh, lw, lh);
    g.restore();
  }
  for (const [nome, x, y, larg] of kit.patrocinios ?? []) {
    const img = escudoCarregado(nome);
    if (!img) continue;
    const w = larg * 512;
    const h = (w * img.naturalHeight) / img.naturalWidth / 0.875; // the atlas stretches down
    g.save();
    g.imageSmoothingEnabled = false;
    g.drawImage(img, x * 512 - w / 2, y * 640 - h / 2, w, h);
    g.restore();
  }
  if (nome) {
    // the number goes down a little to make room
    escreverNasCostas(g, kit, nome, { y: 0.255, corpo: 0.1, traco: 0.02, aperta: 0.8, cabe: 290 });
    if (numero) escreverNasCostas(g, kit, numero, { ...NUMERO, y: 0.47 });
  } else if (numero) escreverNasCostas(g, kit, numero, NUMERO);
  if (ao) {
    // the contact shade baked in Blender; its image comes upside down (Blender's origin is the bottom)
    g.save();
    g.globalCompositeOperation = "multiply";
    g.globalAlpha = 0.85;
    g.translate(0, MOLDE);
    g.scale(1, -1);
    g.drawImage(ao, 0, 0, MOLDE, MOLDE);
    g.restore();
  }
  // collar and cuffs last (the shade is black off the pieces): a trim in the sleeve's colour, or dark;
  // the cuff is painted at the sleeve's end (its last 2.5 cm: atlas y 944-990, boneco.py)
  const friso = estampada ? PRETO : kit.lado;
  g.fillStyle = kit.gola ?? friso;
  g.fillRect(0, 990, 1024, 34);
  g.fillStyle = kit.punho ?? friso;
  g.fillRect(0, 944, 1024, 46);
}

// The number: its middle's height and its size and outline as parts of the shirt's height, how
// much narrower it is drawn, the width it may take (atlas px).
const NUMERO = { y: 0.42, corpo: 0.34, traco: 0.03, aperta: 0.7, cabe: 420 };
/** The number, or an idol's name, on the back, in the ink that reads on that kit. */
function escreverNasCostas(g, kit, texto, { y, corpo, traco, aperta, cabe }) {
  const [estampa, params] = kit.costas;
  const fundo = params.base ?? (estampa === "aros" ? params.cores[0] : params.cores[1]);
  const escuro = claro(fundo);
  g.save();
  g.translate(768, 640 * y);
  g.scale(aperta, 1);
  g.font = `900 ${Math.round(640 * corpo)}px ${FONTE_NUMERO}`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.lineJoin = "round";
  g.lineWidth = 640 * traco;
  g.strokeStyle = kit.contorno ?? (kit.numero || escuro ? BRANCO : PRETO);
  g.fillStyle = kit.numero ?? (escuro ? PRETO : BRANCO);
  g.strokeText(String(texto), 0, 0, cabe / aperta);
  g.fillText(String(texto), 0, 0, cabe / aperta);
  g.restore();
}

/** The hair's strands: a normal map of fine grooves running along the hair (the caps' v). */
let FIOS = null;
function fios() {
  if (FIOS) return FIOS;
  const N = 256;
  const t = document.createElement("canvas");
  t.width = t.height = N;
  const g = t.getContext("2d");
  const img = g.createImageData(N, N);
  for (let y = 0; y < N; y++)
    for (let x = 0; x < N; x++) {
      // grooves across u, wavering a little down v: tufts, not a comb's straight lines
      const f = Math.sin((x + 3 * Math.sin(y / 9) + 1.7 * Math.sin(y / 23 + x)) * 0.9);
      const i = (y * N + x) * 4;
      img.data[i] = 128 + 70 * f;
      img.data[i + 1] = 128;
      img.data[i + 2] = 230;
      img.data[i + 3] = 255;
    }
  g.putImageData(img, 0, 0);
  FIOS = new THREE.CanvasTexture(t);
  FIOS.wrapS = FIOS.wrapT = THREE.RepeatWrapping;
  FIOS.repeat.set(4, 2);
  return FIOS;
}

/**
 * The cloth's relief, one normal map for every kit (the mesh is the same): a grey height on the
 * atlas (the dry-fit weave and soft folds at the armpits, sleeves and waist), its slope as colour.
 */
let RELEVO = null;
function relevo() {
  if (RELEVO) return RELEVO;
  const N = MOLDE;
  const t = document.createElement("canvas");
  t.width = t.height = N;
  const g = t.getContext("2d");
  g.fillStyle = "#808080";
  g.fillRect(0, 0, N, N);
  g.fillStyle = "#6a6a6a"; // the weave: little holes every 6 px
  for (let y = 0; y < N; y += 6) for (let x = (y / 6) % 2 ? 3 : 0; x < N; x += 6) g.fillRect(x, y, 2, 2);
  const dobra = (pts, larg, ergue = true) => {
    g.save();
    g.filter = `blur(${larg * 0.6}px)`;
    g.strokeStyle = ergue ? "#b4b4b4" : "#4c4c4c";
    g.lineWidth = larg;
    g.lineCap = "round";
    g.beginPath();
    g.moveTo(...pts[0]);
    for (const p of pts.slice(1)) g.lineTo(...p);
    g.stroke();
    g.restore();
  };
  for (const x0 of [0, 512]) {
    for (const lado of [0, 1]) {
      // armpit: folds fanning from the side to the chest
      const bx = x0 + (lado ? 500 : 12);
      const s = lado ? -1 : 1;
      for (let i = 0; i < 3; i++) dobra([[bx, 150 + i * 34], [bx + s * (70 + i * 18), 210 + i * 40]], 14, i % 2 === 0);
    }
    for (let i = 0; i < 3; i++) dobra([[x0 + 40, 560 + i * 22], [x0 + 180, 548 + i * 22], [x0 + 330, 566 + i * 22], [x0 + 470, 552 + i * 22]], 12, i % 2 === 0); // waist
    for (let i = 0; i < 4; i++) dobra([[x0 + 60 + i * 110, 660], [x0 + 120 + i * 110, 760]], 16, i % 2 === 0); // sleeves
    dobra([[x0 + 20, 940], [x0 + 490, 935]], 10, false); // by the cuff
  }
  const alt = g.getImageData(0, 0, N, N).data;
  const saida = g.createImageData(N, N);
  const h = (x, y) => alt[(((y + N) % N) * N + ((x + N) % N)) * 4] / 255;
  const K = 3.0;
  for (let y = 0; y < N; y++)
    for (let x = 0; x < N; x++) {
      const dx = (h(x + 1, y) - h(x - 1, y)) * K;
      const dy = (h(x, y + 1) - h(x, y - 1)) * K;
      const l = Math.hypot(dx, dy, 1);
      const i = (y * N + x) * 4;
      saida.data[i] = ((-dx / l) * 0.5 + 0.5) * 255;
      saida.data[i + 1] = ((dy / l) * 0.5 + 0.5) * 255; // the canvas goes down in y; texture space up
      saida.data[i + 2] = ((1 / l) * 0.5 + 0.5) * 255;
      saida.data[i + 3] = 255;
    }
  g.putImageData(saida, 0, 0);
  RELEVO = new THREE.CanvasTexture(t);
  RELEVO.anisotropy = 4;
  return RELEVO;
}

export { adiantarCorpo, corpoLigado, pedirCorpoNovo, prepararModelo, vestirCorpo };
