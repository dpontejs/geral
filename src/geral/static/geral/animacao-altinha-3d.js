// The Altinha's motion on the shared players (boneco-3d.js): a live stance that follows the ball, the
// control with the boot, the thigh, the chest or the head, the keep-ups, the pass, the miss, the way
// out of the circle and sitting down. Pure functions of the clock, like animacao-3d.js.
//
// The feet are always put where they should be (two-bone IK): planted ones never slide, and the
// piece that strikes is brought onto the ball itself, so they meet in the frame of the touch.
import * as THREE from "../vendor/three/three.module.js";
import { descansar } from "./boneco-3d.js";
import { entre, lerp, suave } from "./animacao-3d.js";
import { RAIO_BOLA } from "./altinha-ui.js";

const [COXA, CANELA] = [0.42, 0.44]; // animacao-3d.js
const TORNOZELO = 0.045; // over the sole
const BASE = 0.17; // m each foot stands off the middle
const PEITO_DO_PE = new THREE.Vector3(0, 0.062 + RAIO_BOLA, 0.085); // the ball on the laces, from the ankle
const BICO = new THREE.Vector3(0, 0.055, 0.19 + RAIO_BOLA); // against the toe, on the sand
/** The ball's middle when it touches each part: [joint, point in its frame]. */
const CALCANHAR = new THREE.Vector3(0, 0, -0.07 - RAIO_BOLA); // on the heel, the toe pointing down
const ENCOSTOS = {
  coxa: [null, new THREE.Vector3(0, -0.3, 0.085 + RAIO_BOLA)],
  peito: ["peito", new THREE.Vector3(0, 0.2, 0.155 + RAIO_BOLA)],
  ombro: ["peito", new THREE.Vector3(0.24, 0.45 + RAIO_BOLA, 0)], // (the left; mirrored for the right)
  cabeca: ["cabeca", new THREE.Vector3(0, 0.6, 0.8).multiplyScalar(0.137 + RAIO_BOLA)],
};
const NO_PE = new Set(["pe", "letra", "calcanhar"]);
export const SUBIDA = 230; // ms the limb takes to the ball
export const DESCIDA = 260; // and back

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _d = new THREE.Vector3(), _x = new THREE.Vector3(), _z = new THREE.Vector3();
const _m = new THREE.Matrix4();
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion();
const _e = new THREE.Euler(0, 0, 0, "YXZ");
const X = new THREE.Vector3(1, 0, 0);
const arco = (v) => Math.acos(Math.min(1, Math.max(-1, v)));
const giro = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));

/** Leg `lado` bent so its ankle sits at `alvo` (world); the knee points ahead, and up as the leg rises. */
function porTornozelo(j, lado, alvo) {
  const quadril = j.partes[`perna${lado}`];
  _d.copy(alvo);
  j.partes.corpo.worldToLocal(_d).sub(quadril.position);
  const D = Math.max(0.12, Math.min(_d.length(), COXA + CANELA - 1e-4));
  _d.normalize().negate(); // the thigh's own up
  _z.set(lado === "E" ? -0.18 : 0.18, 0.55, 1);
  _x.crossVectors(_d, _z).normalize();
  _z.crossVectors(_x, _d);
  quadril.quaternion.setFromRotationMatrix(_m.makeBasis(_x, _d, _z));
  quadril.quaternion.multiply(_q.setFromAxisAngle(X, -arco((COXA * COXA + D * D - CANELA * CANELA) / (2 * COXA * D))));
  j.partes[`joelho${lado}`].rotation.set(Math.PI - arco((COXA * COXA + CANELA * CANELA - D * D) / (2 * COXA * CANELA)), 0, 0);
}

/** The boot of `lado` turned to `yaw` in the world, its toe up by `bico` (rad). */
function porPe(j, lado, yaw, bico) {
  const t = j.partes[`tornozelo${lado}`];
  t.parent.updateWorldMatrix(true, false);
  t.parent.getWorldQuaternion(_q).invert();
  t.quaternion.copy(_q.multiply(_q2.setFromEuler(_e.set(-bico, yaw, 0))));
}

/** The head (and, first, a share of the chest) turned to `alvo` (world). */
function olhar(j, alvo, peito) {
  const p = j.partes;
  p.corpo.updateWorldMatrix(true, false);
  _a.copy(alvo);
  p.corpo.worldToLocal(_a);
  p.peito.rotation.y += peito * Math.min(0.8, Math.max(-0.8, Math.atan2(_a.x, Math.max(0.15, _a.z))));
  p.peito.updateWorldMatrix(false, false);
  _a.copy(alvo);
  p.peito.worldToLocal(_a).sub(p.cabeca.position);
  const lado = Math.min(1.05, Math.max(-1.05, Math.atan2(_a.x, Math.max(0.08, _a.z))));
  const cima = Math.min(0.72, Math.max(-0.7, Math.atan2(_a.y, Math.hypot(_a.x, _a.z))));
  p.cabeca.quaternion.setFromEuler(_e.set(-cima, lado, 0));
}

/** The ball's middle, in the world, if it lay on `parte` (leg `lado`) as `j` is now: into `o`. */
export function encosto(j, parte, lado, o, baixo = false) {
  if (NO_PE.has(parte)) {
    const t = j.partes[`tornozelo${lado}`];
    t.updateWorldMatrix(true, false);
    return o.copy(parte === "calcanhar" ? CALCANHAR : baixo ? BICO : PEITO_DO_PE).applyMatrix4(t.matrixWorld);
  }
  const [junta, ponto] = ENCOSTOS[parte];
  const n = j.partes[junta ?? `perna${lado}`];
  n.updateWorldMatrix(true, false);
  o.copy(ponto);
  if (parte === "ombro" && lado === "E") o.x = -o.x;
  return o.applyMatrix4(n.matrixWorld);
}

// ---- steps -----------------------------------------------------------------------------------

/** A body standing at (x, z) turned `yaw`: where it is, and where each boot is planted. */
export function parado(x, z, yaw) {
  const pe = (l) => [x + l * BASE * Math.cos(yaw), z - l * BASE * Math.sin(yaw), yaw + l * 0.22];
  return { x, z, yaw, pes: { E: pe(-1), D: pe(1) } };
}

const _corpo = { x: 0, z: 0, yaw: 0, pes: { E: [0, 0, 0, 0], D: [0, 0, 0, 0] } };
/**
 * Where a body is at `t` going from `de` to `para` (both `parado`) over `dur` ms from `t0`: one
 * boot, then the other, the hips between them. Each boot: [x, z, yaw, height].
 */
export function passo({ de, para, t0, dur }, t, o = _corpo) {
  const k = entre(t, t0, t0 + dur);
  const c = suave(k);
  o.x = lerp(de.x, para.x, c);
  o.z = lerp(de.z, para.z, c);
  o.yaw = de.yaw + giro(de.yaw, para.yaw) * c;
  // the boot on the side he goes to leaves first
  const primeiro = Math.hypot(para.pes.E[0] - de.x, para.pes.E[1] - de.z) > Math.hypot(para.pes.D[0] - de.x, para.pes.D[1] - de.z) ? "E" : "D";
  for (const l of ["E", "D"]) {
    const [a, b, f] = [de.pes[l], para.pes[l], l === primeiro ? suave(entre(k, 0.02, 0.56)) : suave(entre(k, 0.44, 0.98))];
    const longe = Math.hypot(b[0] - a[0], b[1] - a[1]) + 0.15 * Math.abs(giro(a[2], b[2]));
    const p = o.pes[l];
    p[0] = lerp(a[0], b[0], f);
    p[1] = lerp(a[1], b[1], f);
    p[2] = a[2] + giro(a[2], b[2]) * f;
    p[3] = Math.min(0.11, 0.04 + 0.2 * longe) * Math.sqrt(Math.sin(Math.PI * f)) * (longe > 0.02 ? 1 : 0);
    // (a step cut short by another: that boot was in the air)
    p[3] = Math.max(p[3], (a[3] ?? 0) * (1 - entre(k, 0, 0.3)));
  }
  return o;
}
/** `passo`'s answer as a place to leave from. */
export const daqui = (o) => ({ x: o.x, z: o.z, yaw: o.yaw, pes: { E: o.pes.E.slice(), D: o.pes.D.slice() } });

// ---- the pose ----------------------------------------------------------------------------------

/** How much of a strike `g` ({tc: when it meets the ball}) the body is in at `t`, 0-1; 1 on the ball. */
export function pesoDoGolpe(g, t) {
  if (!g) return 0;
  if (g.espera) return 0.4 * suave(entre(t, g.tc - 330, g.tc - 40)); // ready, until the tap says when
  if (t > g.tc) return 1 - suave(entre(t, g.tc + 20, g.tc + (g.descida ?? DESCIDA)));
  const k = entre(t, g.tc - (g.subida ?? SUBIDA), g.tc);
  return k * k * (2 - k); // late and fast: a strike, not a lift
}

const _bola = new THREE.Vector3(), _alvo = new THREE.Vector3(), _mao = new THREE.Vector3();
/**
 * `j` at `t` (ms). `corpo`: `passo`'s answer. `olho`: what he watches (world). `golpe`, the strike
 * on: {parte, lado, tc (`espera`: only getting ready for it), bola: [x, y, z] where it meets the ball, segue: [x, y, z] the boot's follow
 * through}. `humor`, each 0-1: `torto` (a poor control: off balance), `cabisbaixo` (hands on the
 * head), `acena` (waving goodbye), `senta`, `palma` (clapping), `pronto` (a ball is coming to him).
 */
export function posar(j, t, { corpo, olho, golpe = null, humor = {}, fase = 0, calmo = false }) {
  const { torto = 0, cabisbaixo = 0, acena = 0, senta = 0, palma = 0, pronto = 0 } = humor;
  const p = j.partes;
  const s = j.grupo.scale.y;
  const vivo = calmo ? 0.25 : 1;
  const w = pesoDoGolpe(golpe, t);
  const balanca = Math.sin(t / 460 + fase);
  const respira = Math.sin(t / 230 + fase * 2);
  descansar(j);
  const g = j.grupo;
  g.rotation.set(0, corpo.yaw, 0);
  const [fx, fz] = [Math.sin(corpo.yaw), Math.cos(corpo.yaw)];
  // on his toes: the weight side to side, the knees giving with it
  const lado = 0.035 * vivo * balanca * (1 - senta);
  const baixa = 0.055 + 0.03 * pronto + vivo * 0.012 * (1 + respira) + 0.05 * cabisbaixo;
  g.position.set(corpo.x + lado * fz - 0.28 * senta * fx, lerp(j.quadril - baixa * s, 0.17 * s, senta), corpo.z - lado * fx - 0.28 * senta * fz);
  const descendo = Math.sin(Math.PI * senta);
  p.corpo.rotation.set(0.1 + 0.05 * pronto + 0.16 * cabisbaixo + 0.55 * descendo - 0.32 * senta, 0, -0.05 * vivo * balanca * (1 - senta) + 0.2 * torto * Math.sin(t / 75) * vivo);

  // the arms: off the body and loose; each mood over them
  const solto = 0.42 + 0.14 * pronto + 0.45 * torto;
  const b = { Ex: 0.08 + 0.12 * vivo * balanca, Ez: -solto, Ek: -0.75, Dx: 0.08 - 0.12 * vivo * balanca, Dz: solto, Dk: -0.75 };
  const para = (k, alvo) => {
    for (const c in alvo) b[c] = lerp(b[c], alvo[c], k);
  };
  if (torto) para(torto, { Ex: -0.5 + 0.5 * Math.sin(t / 80), Dx: -0.5 - 0.5 * Math.sin(t / 80), Ez: -1.35, Dz: 1.35, Ek: -0.35, Dk: -0.35 });
  if (senta) para(senta, { Ex: 0.75, Dx: 0.75, Ez: -0.3, Dz: 0.3, Ek: -0.1, Dk: -0.1 });
  if (palma) para(palma, { Ex: -0.95, Dx: -0.95, Ez: 0.28 - 0.3 * Math.max(0, Math.sin(t / 95)), Dz: -0.28 + 0.3 * Math.max(0, Math.sin(t / 95)), Ek: -0.95, Dk: -0.95 });
  if (cabisbaixo) para(cabisbaixo, { Ex: -2.35, Dx: -2.35, Ez: -0.75, Dz: 0.75, Ek: -2.35, Dk: -2.35 });
  if (acena) para(acena, { Dx: -0.25, Dz: 2.55 + 0.28 * Math.sin(t / 130) * (calmo ? 0.4 : 1), Dk: -0.35 });

  // the strike's own trunk and arms
  const parte = golpe?.parte;
  const L = golpe?.lado ?? "E";
  const O = L === "E" ? "D" : "E";
  const fora = O === "D" ? 1 : -1;
  if (w > 0) {
    if (parte === "letra" || parte === "calcanhar") {
      // off balance on purpose: the arms wide, the trunk against the leg
      para(w, { Ex: -0.2, Dx: -0.2, Ez: -1.45, Dz: 1.45, Ek: -0.3, Dk: -0.3 });
      p.corpo.rotation.x = lerp(p.corpo.rotation.x, parte === "letra" ? -0.12 : 0.42, w);
      p.corpo.rotation.z = lerp(p.corpo.rotation.z, parte === "letra" ? -fora * 0.2 : 0, w);
    } else if (parte === "ombro") {
      // under it: the shoulder up, the far arm out
      const s = L === "D" ? 1 : -1;
      para(w, { [`${L}x`]: 0.15, [`${L}z`]: s * 0.25, [`${L}k`]: -0.5, [`${O}x`]: -0.4, [`${O}z`]: -s * 1.35, [`${O}k`]: -0.5 });
      p.corpo.rotation.x = lerp(p.corpo.rotation.x, 0.02, w);
      p.corpo.rotation.z = lerp(p.corpo.rotation.z, s * 0.16, w);
    } else if (parte === "pe" || parte === "coxa") {
      para(w, { [`${O}x`]: -0.75, [`${O}z`]: fora * 0.75, [`${O}k`]: -0.5, [`${L}x`]: 0.45, [`${L}z`]: -fora * 0.85, [`${L}k`]: -0.45 });
      p.corpo.rotation.x = lerp(p.corpo.rotation.x, parte === "coxa" ? -0.02 : -0.06, w);
    } else {
      const c = parte === "peito";
      p.corpo.rotation.x = lerp(p.corpo.rotation.x, c ? -0.22 : 0.04, w);
      para(w, { Ex: c ? 0.5 : -0.35, Dx: c ? 0.5 : -0.35, Ez: -1.0, Dz: 1.0, Ek: -0.7, Dk: -0.7 });
    }
  }
  p.bracoE.rotation.set(b.Ex, 0, b.Ez);
  p.bracoD.rotation.set(b.Dx, 0, b.Dz);
  p.cotoveloE.rotation.x = b.Ek;
  p.cotoveloD.rotation.x = b.Dk;
  // eyes on it: the head, and the chest a little (not under a ball on the chest or the head)
  const [ex, ey, ez] = olho;
  olhar(j, _alvo.set(ex, ey + 0.8 * cabisbaixo, ez), 0.38 * (1 - 0.8 * w) * (1 - cabisbaixo) * (1 - 0.6 * senta));
  if (w > 0 && parte === "cabeca") p.cabeca.quaternion.slerp(_q.setFromEuler(_e.set(-0.12, 0, 0)), w);

  // the body carried under a ball on the thigh, the chest or the head
  let sobe = 0;
  let [segueX, segueZ] = [0, 0];
  const comPe = w > 0 && NO_PE.has(parte);
  if (w > 0) _bola.fromArray(golpe.bola);
  if (w > 0 && !comPe) {
    if (parte === "coxa") {
      p[`perna${L}`].rotation.set(-1.42, 0, 0); // measured with the thigh up; blended below
      encosto(j, parte, L, _b);
    } else encosto(j, parte, L, _b);
    _b.subVectors(_bola, _b).multiplyScalar(w);
    g.position.add(_b);
    sobe = Math.max(0, _b.y - baixa * s); // higher than he stands: he leaves the sand
    // too far to reach by leaning: a hop takes the feet along
    [segueX, segueZ] = [0.75 * _b.x, 0.75 * _b.z];
    sobe = Math.max(sobe, Math.min(0.06, 0.5 * Math.hypot(segueX, segueZ)));
  }
  g.updateWorldMatrix(true, false);
  p.corpo.updateWorldMatrix(false, false);

  for (const l of ["E", "D"]) {
    const [px, pz, py, ar] = corpo.pes[l];
    const sinal = l === "E" ? -1 : 1;
    _alvo.set(px + segueX, TORNOZELO * s + ar + sobe, pz + segueZ);
    if (senta) _alvo.lerp(_mao.set(corpo.x + 0.36 * fx + sinal * 0.16 * fz, TORNOZELO * s, corpo.z + 0.36 * fz - sinal * 0.16 * fx), senta);
    let bico = ar > 0 ? -0.35 * entre(ar, 0, 0.1) : 0;
    let rumo = py;
    if (l === L && comPe) {
      // the boot under the ball (or its toe behind a ball on the sand)
      const baixo = parte === "pe" && golpe.bola[1] < 0.3;
      const ponta = parte === "calcanhar" ? -Math.PI / 2 : baixo ? 0 : 0.12; // the toe up, or straight down
      bico = lerp(bico, ponta, w);
      rumo = py + giro(py, golpe.rumo ?? corpo.yaw) * w;
      _b.copy(parte === "calcanhar" ? CALCANHAR : baixo ? BICO : PEITO_DO_PE).applyQuaternion(_q2.setFromEuler(_e.set(-ponta, golpe.rumo ?? corpo.yaw, 0))).multiplyScalar(s);
      _mao.subVectors(_bola, _b);
      _mao.y = Math.max(TORNOZELO * s, _mao.y);
      _alvo.lerp(_mao, w);
      _alvo.y += 0.1 * Math.sqrt(w) * (1 - w); // it leaves the sand and comes down on it, never skims
      if (golpe.segue && t > golpe.tc) {
        const k = Math.sin(Math.PI * entre(t, golpe.tc, golpe.tc + (golpe.descida ?? DESCIDA)));
        _alvo.x += golpe.segue[0] * k;
        _alvo.y += golpe.segue[1] * k;
        _alvo.z += golpe.segue[2] * k;
      }
    }
    porTornozelo(j, l, _alvo);
    if (l === L && w > 0 && parte === "coxa") {
      // the thigh rises to level, the shin hanging from it
      _q.setFromAxisAngle(X, -1.42);
      p[`perna${l}`].quaternion.slerp(_q, w);
      p[`joelho${l}`].rotation.x = lerp(p[`joelho${l}`].rotation.x, 1.35, w);
      p[`tornozelo${l}`].quaternion.identity();
    } else porPe(j, l, rumo, bico);
  }
}

export { giro };
