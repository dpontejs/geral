// The modelled body (scripts/boneco/boneco.py → modelos/boneco.glb) on the joints of the capsule
// rig: the animations move the same joints, and each bone of the model copies its joint's matrix.
// Loaded in the background: a match opens on the capsules and swaps each player when the model
// arrives; if it fails, the capsules stay (CORPO_NOVO, docs: card #125).
import * as THREE from "../vendor/three/three.module.js";
import { BRANCO, ESTAMPAS, FONTE_NUMERO, PRETO, QUADRIL, descansar, escudoCarregado, montarJogador } from "./boneco-3d.js";
import { claro } from "./campo-3d.js";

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
  carga ??= carregar("/static/geral/modelos").then(
    (m) => {
      modelo = m;
      for (const [e, lado] of esperando.splice(0)) vestirCorpo(e, m, lado);
    },
    (erro) => {
      esperando.length = 0;
      console.warn("corpo novo: fica o de cápsulas", erro);
    },
  );
}

// the deploy's version (the import map loads this module with ?v=): a new model is fetched anew
const VERSAO = new URL(import.meta.url).search;

async function carregar(base) {
  const [{ GLTFLoader }, { clone }, ao] = await Promise.all([
    import("../vendor/three/addons/loaders/GLTFLoader.js"),
    import("../vendor/three/addons/utils/SkeletonUtils.js"), // each clone gets its own bones
    imagem(`${base}/boneco-ao.png${VERSAO}`),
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
  cena.traverse((o) => {
    if (!o.isBone) return;
    if (partes[o.name]) pares[o.name] = partes[o.name].matrixWorld.clone().invert().multiply(o.matrixWorld);
    const m = /^ombro([ED])$/.exec(o.name);
    if (!m) return;
    // the shoulder's helper bone turns half the arm's turn on the chest (half-rotation joint):
    // the deltoid does not cave in when the arm goes up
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
  molde.grupo.remove(cena);
  return { cena, clonar, pares, ajudantes, ao };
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
      pintarMolde(tela, kit, numero, m.ao);
      mapa.needsUpdate = true;
    },
  };
  // the hair stays the capsule rig's, with strands in relief; the head (with a face) and the
  // keeper's gloves come with the model
  const ficam = new Set([j.cabelo.calota, j.cabelo.extra, j.cabelo.faixa]);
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
  const formas = { E: [], D: [], barra: [], cimaE: [], cimaD: [], topoE: [], topoD: [] };
  raiz.traverse((o) => {
    if (o.isBone && (m.pares[o.name] || /^ombro[ED]$/.test(o.name))) {
      o.matrixAutoUpdate = false;
      o.matrixWorldAutoUpdate = false;
      if (m.pares[o.name]) pares.push([o, partes[o.name], m.pares[o.name]]);
      else ajudantes.push({ ...m.ajudantes[o.name.at(-1)], osso: o, B: partes[`braco${o.name.at(-1)}`], formas: formas[o.name.at(-1)], cima: formas[`cima${o.name.at(-1)}`], topo: formas[`topo${o.name.at(-1)}`] });
    }
    if (o.morphTargetDictionary) {
      for (const l of ["E", "D"]) {
        const i = o.morphTargetDictionary[`ombro${l}`];
        if (i !== undefined) formas[l].push([o, i]);
        for (const f of ["cima", "topo"]) {
          const c = o.morphTargetDictionary[`${f}${l}`];
          if (c !== undefined) formas[`${f}${l}`].push([o, c]);
        }
      }
      if (o.morphTargetDictionary.barra !== undefined) formas.barra.push([o, o.morphTargetDictionary.barra]);
    }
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
        : n === "luva" ? (mats.luvas ?? mats.pele)
        : (mats[n] ?? mats.pele);
      // the keeper: gloves and long sleeves (no cuff halfway up the arm); the others, bare hands
      if ((n === "mao" || n === "punho") && mats.luvas) o.visible = false;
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
  const _m = new THREE.Matrix4(), _t = new THREE.Matrix4(), _cl = new THREE.Matrix4(), _ida = new THREE.Matrix4(), _volta = new THREE.Matrix4();
  const _q = new THREE.Quaternion(), _qa = new THREE.Quaternion(), _id = new THREE.Quaternion(), _baixo = new THREE.Vector3();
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
    for (const [osso, junta, off] of pares) osso.matrixWorld.multiplyMatrices(junta.matrixWorld, off);
    for (const a of ajudantes) {
      _m.copy(P.matrixWorld).invert().multiply(a.B.matrixWorld);
      _qa.setFromRotationMatrix(_m); // the arm on the chest, as it is
      // how far the arm went up: 0 hanging, pi/2 level, pi overhead
      const sobe = Math.acos(THREE.MathUtils.clamp(-_baixo.set(0, -1, 0).applyQuaternion(_qa).y, -1, 1));
      // half the arm's swing since rest (where it points, not its twist): from direction to
      // direction it is one turn, never the double cover that flipped at -pi (the cup's pump)
      _q.setFromUnitVectors(a.dir0, _baixo);
      _q.copy(_id.identity().slerp(_q, 0.5));
      _t.makeTranslation(a.pivo.x, a.pivo.y, a.pivo.z).multiply(_m.makeRotationFromQuaternion(_q)).multiply(_volta.makeTranslation(-a.pivo.x, -a.pivo.y, -a.pivo.z));
      // past level, the shoulder rises with the arm (the collarbone, around the breastbone)
      const encolhe = a.lado * 0.4 * Math.max(0, sobe - Math.PI / 2);
      _cl.makeTranslation(a.esterno.x, a.esterno.y, a.esterno.z).multiply(_ida.makeRotationZ(encolhe)).multiply(_volta.makeTranslation(-a.esterno.x, -a.esterno.y, -a.esterno.z));
      a.osso.matrixWorld.multiplyMatrices(P.matrixWorld, _cl).multiply(_t).multiply(a.off);
      // the corrective shape comes in from 60° to 150° of arm
      const k = THREE.MathUtils.smoothstep(sobe, 1.05, 2.6);
      // the raised arm's correction (boneco.py, delta mush): from level to overhead; it was baked
      // without the deltoid's push, so that one gives way as it comes in
      const kc = THREE.MathUtils.smoothstep(sobe, 1.6, 2.75);
      for (const [malha, i] of a.formas) malha.morphTargetInfluences[i] = k * (1 - kc);
      // two baked targets (boneco.py): "cima" for an arm up and out, "topo" for one straight up and
      // a little in (the cup's lift); mixed by how far out the arm points (+: away from his body)
      const fora = _baixo.x * a.lado;
      const kt = THREE.MathUtils.smoothstep(-fora, -0.22, 0.1);
      for (const [malha, i] of a.cima) malha.morphTargetInfluences[i] = kc * (1 - kt);
      for (const [malha, i] of a.topo) malha.morphTargetInfluences[i] = kc * kt;
    }
  };
  j.grupo.updateMatrixWorld(true);
}

// ---------------------------------------------------------------------------------------
// The shirt on the model's atlas (boneco.py): front 0-512 × 0-640, back 512-1024 × 0-640, the
// sleeves below (E left, D right), the trims' band at the foot. Front and back are flat
// projections: a metre is 800 px across and 914 down, so crest and number come 0.875× narrower.

function pintarMolde(tela, kit, numero, ao) {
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
  const estampada = typeof kit.lado !== "string" || kit.lado === "estampa";
  for (const x of [0, 512]) {
    if (estampada) {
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
    g.drawImage(escudo, 256 + 44, 640 * 0.25, alto * 0.75, alto); // the wearer's left chest (+x), off the moving shoulder
    g.restore();
  }
  if (numero) pintarNumero(g, kit, numero);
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
  g.fillStyle = estampada ? PRETO : kit.lado;
  g.fillRect(0, 990, 1024, 34);
  g.fillRect(0, 944, 1024, 46);
}

function pintarNumero(g, kit, numero) {
  const [estampa, params] = kit.costas;
  const fundo = params.base ?? (estampa === "aros" ? params.cores[0] : params.cores[1]);
  const escuro = claro(fundo);
  g.save();
  g.translate(768, 640 * 0.42);
  g.scale(0.7, 1);
  g.font = `900 ${Math.round(640 * 0.34)}px ${FONTE_NUMERO}`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.lineJoin = "round";
  g.lineWidth = 640 * 0.03;
  g.strokeStyle = kit.numero ? BRANCO : escuro ? BRANCO : PRETO;
  g.fillStyle = kit.numero ?? (escuro ? PRETO : BRANCO);
  g.strokeText(String(numero), 0, 0, 420 / 0.7);
  g.fillText(String(numero), 0, 0, 420 / 0.7);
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

export { corpoLigado, pedirCorpoNovo, prepararModelo, vestirCorpo };
