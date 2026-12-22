// An idol's hair, beard and mouth on the shared doll's head (idolos.js), all made by code: a shell
// over the head's ellipsoid, its edge, thickness and curl read from his data. No model to download.
import * as THREE from "../vendor/three/three.module.js";
import { IDOLOS } from "./idolos.js";

const RAIOS = [0.12, 0.1365, 0.13]; // the modelled head (boneco.py), centred on the head's joint
const GRAU = Math.PI / 180;
const SOLTO = 95; // degrees from the crown where loose hair stops hugging the head and hangs
const BOCA = new THREE.MeshStandardMaterial({ color: 0x4a1f18, roughness: 0.6 });

/** The value at a bearing (rad, 0 the face) from five: [front, temple, ear, behind it, nape]. */
function emVolta(cinco, rumo) {
  const x = Math.min(4, Math.abs(rumo) / (45 * GRAU));
  const i = Math.min(3, Math.floor(x));
  const f = x - i;
  return cinco[i] + (cinco[i + 1] - cinco[i]) * f * f * (3 - 2 * f);
}

const sorteio = (x, y, z) => {
  const s = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453;
  return s - Math.floor(s);
};
/** Smooth noise in space, 0 to 1: the curls. */
function ruido(...p) {
  const c = p.map(Math.floor);
  const f = p.map((v, i) => (v - c[i]) ** 2 * (3 - 2 * (v - c[i])));
  let soma = 0;
  for (let k = 0; k < 8; k++) {
    const d = [k & 1, (k >> 1) & 1, k >> 2];
    soma += sorteio(...c.map((v, i) => v + d[i])) * d.reduce((w, um, i) => w * (um ? f[i] : 1 - f[i]), 1);
  }
  return soma;
}

/** The chin of the modelled head (boneco.py `queixo`): narrower and a little forward below the eyes. */
function noQueixo(p) {
  const k = Math.min(1, Math.max(0, (-0.02 - p[1]) / 0.11));
  p[0] *= 1 - 0.18 * k;
  if (p[2] > 0) p[2] += 0.012 * k;
}

const ZERO = [0, 0, 0, 0, 0];
/** One shell (its data: idolos.js). */
function casca({ topo = ZERO, fim, alto, cocuruto = null, cacho = [0, 1], cai = null, aba = 12, meia = Math.PI }) {
  const inteira = meia === Math.PI;
  const [lados, aneis] = inteira ? [56, 30] : [28, 12];
  const pontos = [];
  const uvs = [];
  const faces = [];
  for (let i = 0; i <= lados; i++) {
    const rumo = (i === lados && inteira ? -1 : (2 * i) / lados - 1) * meia; // the seam closes on itself
    const [de, ate, grosso] = [topo, fim, alto].map((v) => emVolta(v, rumo));
    for (let k = 0; k <= aneis; k++) {
      const graus = de + ((ate - de) * k) / aneis;
      // it thins out to the skin at every edge
      const borda = Math.min(1, (ate - graus) / aba, de > 0 ? (graus - de) / aba : 1, inteira ? 1 : Math.min(i, lados - i) / 6);
      const solto = cai && graus > SOLTO;
      const t = Math.min(graus, solto ? SOLTO : 178) * GRAU;
      const dir = [Math.sin(t) * Math.sin(rumo), Math.cos(t), Math.sin(t) * Math.cos(rumo)];
      const cm = cocuruto === null ? grosso : cocuruto + (grosso - cocuruto) * Math.min(1, graus / 70);
      const onda = cacho[0] ? 1 + cacho[0] * (2 * ruido(...dir.map((d) => d * cacho[1] + 9)) - 1) : 1;
      const sobra = 0.002 + (cm / 100) * Math.max(solto ? 0.25 : 0, Math.sqrt(Math.max(0, borda))) * onda;
      const p = dir.map((d, e) => d * (RAIOS[e] + sobra));
      if (!solto) noQueixo(p);
      else p[1] = dir[1] * RAIOS[1] - (emVolta(cai, rumo) / 100) * Math.min(1, (graus - SOLTO) / Math.max(1, ate - SOLTO));
      pontos.push(...p);
      uvs.push(i / lados, k / aneis);
      if (i < lados && k < aneis) {
        const a = i * (aneis + 1) + k;
        const b = a + aneis + 1;
        faces.push(a, a + 1, b, b, a + 1, b + 1);
      }
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pontos, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(faces);
  geo.computeVertexNormals();
  if (inteira) {
    // the two ends of the seam, on the nape, share their light
    const n = geo.attributes.normal;
    const [a, b] = [new THREE.Vector3(), new THREE.Vector3()];
    for (let k = 0; k <= aneis; k++) {
      const outro = lados * (aneis + 1) + k;
      a.fromBufferAttribute(n, k).add(b.fromBufferAttribute(n, outro)).normalize();
      n.setXYZ(k, a.x, a.y, a.z);
      n.setXYZ(outro, a.x, a.y, a.z);
    }
  }
  return geo;
}

/** The mouth: a short curved line on the face (the shared doll has none). */
function boca() {
  const pontos = [];
  for (let k = -1; k <= 1; k += 0.25) {
    const t = (124 - 5 * k * k) * GRAU;
    const rumo = 0.3 * k;
    pontos.push(new THREE.Vector3(0.112 * Math.sin(t) * Math.sin(rumo), RAIOS[1] * Math.cos(t), 0.142 * Math.sin(t) * Math.cos(rumo)));
  }
  return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pontos), 12, 0.0032, 5);
}

const geometrias = new Map(); // by idol, shared by every doll that plays him, like the doll's own
function geometriasDe(id) {
  if (!geometrias.has(id)) {
    const { cabelo, barba = [] } = IDOLOS[id];
    geometrias.set(id, { cabelo: casca(cabelo), barba: barba.map(casca), boca: boca() });
  }
  return geometrias.get(id);
}

/**
 * Give player `j` the traits of idol `id`, or take away the ones he had (no `id`). `j.tracos`: the
 * meshes on his head. Their two materials live in `j.mats`, freed with the player's others.
 */
export function caracterizar(j, id = null) {
  for (const m of j.tracos ?? []) m.removeFromParent();
  j.tracos = [];
  if (!id) return;
  const { cor, corBarba = cor } = IDOLOS[id];
  const geo = geometriasDe(id);
  for (const [nome, tinta] of [["fios", cor], ["barba", corBarba]]) {
    j.mats[nome] ??= new THREE.MeshStandardMaterial({ roughness: 0.85, side: THREE.DoubleSide });
    j.mats[nome].color.set(tinta);
  }
  for (const [g, mat] of [[geo.cabelo, j.mats.fios], ...geo.barba.map((b) => [b, j.mats.barba]), [geo.boca, BOCA]]) {
    const m = new THREE.Mesh(g, mat);
    m.castShadow = g === geo.cabelo;
    j.partes.cabeca.add(m);
    j.tracos.push(m);
  }
}
