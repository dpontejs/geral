// The shared 3D players' motion: the kicker's run-up (feet planted by IK), wind-up, strike and
// follow-through, and the keeper's stance, split step and dive timed from the ball
// (mano-mergulho.js). Pure functions of the clock (no random, no frame dt), so both browsers
// in a match draw the same frame; `calmo` (prefers-reduced-motion) keeps the motion but drops
// the cartoon extras: squash and stretch, hops, overshoots and the hair lagging behind.
import * as THREE from "../vendor/three/three.module.js";
import { alturaDoChao, descansar, GOLEIRO_QUADRIL } from "./boneco-3d.js";
import { alturaNoVoo, chegaAoChao, relogio } from "./mano-mergulho.js";

const prender = (v, lo = 0, hi = 1000) => Math.min(hi, Math.max(lo, v));

const lerp = (a, b, k) => a + (b - a) * k;
const suave = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
const saiRapido = (k) => 1 - (1 - k) ** 3; // ease-out
const emEntra = (k) => (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2); // ease-in-out
const entre = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));

/** Every key of `a` blended towards `b` by `w`. */
const mistura = (a, b, w) => {
  const r = {};
  for (const k in a) r[k] = lerp(a[k], b[k] ?? a[k], w);
  return r;
};

// The leg's bones (montarJogador): hip to knee, knee to the boot's centre, the boot's centre
// over its sole.
const COXA = 0.42;
const CANELA = 0.44;
const SOLA = 0.045;
const _pe = new THREE.Vector3();
const arco = (x) => Math.acos(Math.min(1, Math.max(-1, x)));
/**
 * Two-bone IK in the leg's plane: hip and knee bent so the boot sits at `pe` (world; y = 0 on
 * the grass). The knee only bends forward. Needs the player's matrices up to date.
 */
function pisar(j, lado, pe) {
  const p = j.partes;
  const quadril = p[`perna${lado}`];
  const joelho = p[`joelho${lado}`];
  _pe.copy(pe);
  _pe.y += SOLA * j.grupo.scale.y;
  p.corpo.worldToLocal(_pe);
  const dy = _pe.y - quadril.position.y;
  const dz = _pe.z - quadril.position.z;
  const D = Math.max(0.05, Math.min(Math.hypot(dy, dz), COXA + CANELA - 1e-4));
  return {
    coxa: Math.atan2(-dz, -dy) - arco((COXA * COXA + D * D - CANELA * CANELA) / (2 * COXA * D)),
    joelho: Math.PI - arco((COXA * COXA + CANELA * CANELA - D * D) / (2 * COXA * CANELA)),
  };
}

const _qPai = new THREE.Quaternion();
const _qNivel = new THREE.Quaternion();
const _euler = new THREE.Euler(0, 0, 0, "YXZ");
/**
 * The ankle turned so the boot lies flat on the grass, whatever the shin does (`peso` 0: the
 * boot follows the shin, as in a kick); `ponta` tips the toes down (radians).
 */
function nivelarPe(j, lado, peso = 1, ponta = 0) {
  const tornozelo = j.partes[`tornozelo${lado}`];
  tornozelo.parent.updateWorldMatrix(true, false);
  tornozelo.parent.getWorldQuaternion(_qPai).invert();
  _qNivel.setFromEuler(_euler.set(ponta, j.grupo.rotation.y, 0));
  tornozelo.quaternion.identity().slerp(_qPai.multiply(_qNivel), peso);
}

/** Lift `j` out of the grass if any piece went into it (a dive's landing, a stretched jump). */
function acimaDoChao(j) {
  j.grupo.updateMatrixWorld(true);
  const h = alturaDoChao(j);
  if (h < 0) {
    j.grupo.position.y -= h;
    j.grupo.updateMatrixWorld(true);
  }
}

// The run-up (dev, 2026-11-27): four steps whose feet stay where they land (the hip carries
// the body over them, no skating), a longer last stride into the plant foot beside the ball.
const PASSOS = [0.8, 1, 1, 1.15]; // relative lengths: right, left, right, left (the plant)
const APOIO = 0.2; // m of the hip's travel each side of a planted foot while it bears weight
// The run's distance over its time: a softer ease-in-out than emEntra, so the first stride is
// not slow motion; still from 0 to 1.
const corrida = (k) => lerp(k, emEntra(k), 0.5);

/** The run's footprints, from where he stands to the plant (once per kick). */
function planoCorrida(tl, j) {
  if (tl.plano) return tl.plano;
  const esc = j.grupo.scale.x;
  const S = tl.inicio.clone().setY(0);
  const P = tl.plantio.clone().setY(0);
  const u = P.clone().sub(S);
  const L = u.length();
  u.normalize();
  const direita = new THREE.Vector3(-tl.d.z, 0, tl.d.x); // his right, facing the goal
  const C = APOIO * esc;
  const pegada = (x, lado, lateral = 0.1) => S.clone().addScaledVector(u, x).addScaledVector(direita, (lado === "E" ? 1 : -1) * lateral * esc);
  const soma = PASSOS.reduce((a, b) => a + b, 0);
  const total = L + 0.08 * esc;
  let x = 0;
  const xs = PASSOS.map((w) => (x += (total * w) / soma));
  // Each foot: where it stands, from which point of the hip's travel it bears weight
  // (`chega`) and when it lifts (`sai`). The kicking foot (right, E) goes first and ends
  // resting a little behind, lightly on its toes, for the wind-up.
  const pes = {
    E: [
      { pos: pegada(0, "E"), chega: -Infinity, sai: 0 },
      { pos: pegada(xs[0], "E"), chega: xs[0] - C, sai: xs[0] + C },
      { pos: pegada(xs[2], "E"), chega: xs[2] - C, sai: xs[2] + C },
      { pos: pegada(L - 0.22 * esc, "E", 0.14), chega: L, sai: Infinity, leve: true },
    ],
    D: [
      { pos: pegada(0, "D"), chega: -Infinity, sai: C },
      { pos: pegada(xs[1], "D"), chega: xs[1] - C, sai: xs[1] + C },
      { pos: pegada(xs[3], "D"), chega: xs[3] - C, sai: Infinity },
    ],
  };
  tl.plano = { S, P, u, L, esc, pes, quadril: j.quadril };
  return tl.plano;
}

/** A foot at the hip's travel `h`: {pos, apoio: 0-1 into its stance or -1 in the air}. */
function peEm(lista, h, esc) {
  for (let i = 0; i < lista.length; i++) {
    const a = lista[i];
    if (h < a.chega) {
      // Swinging from the previous print to this one, lifted in an arc.
      const b = lista[i - 1];
      const s = entre(h, b.sai, a.chega);
      const pos = b.pos.clone().lerp(a.pos, suave(s));
      pos.y = (a.leve ? 0.05 : 0.13) * esc * Math.sin(Math.PI * suave(s)); // eased: no snap of the knee off the grass
      return { pos, apoio: -1 };
    }
    if (h <= a.sai) {
      // The resting toe bears no weight; the plant foot settles to midstance and stays there.
      if (a.leve) return { pos: a.pos.clone(), apoio: -1 };
      const apoio = Number.isFinite(a.sai) ? (h - a.chega) / (a.sai - a.chega) : Math.min(0.5, (h - a.chega) / (2 * APOIO * esc));
      return { pos: a.pos.clone(), apoio };
    }
  }
  return { pos: lista.at(-1).pos.clone(), apoio: 0.5 };
}

/** The run's pose at the hip's travel `h` (m): where the hip and both feet are, and the body. */
function corridaEm(pl, h) {
  const { S, u, L, esc, pes } = pl;
  const E = peEm(pes.E, h, esc);
  const D = peEm(pes.D, h, esc);
  // Lowest over the middle of a stance, highest in the air between steps.
  const desce = Math.max(E.apoio >= 0 ? Math.sin(Math.PI * E.apoio) : 0, D.apoio >= 0 ? Math.sin(Math.PI * D.apoio) : 0);
  const entra = suave(h / (0.35 * esc)); // from standing into the run
  const freia = suave(entre(h, L - 0.6 * esc, L)); // the last stride, slowing into the plant
  const quadril = S.clone().addScaledVector(u, h);
  quadril.y = pl.quadril - esc * entra * (0.05 + 0.025 * desce);
  // Arms against the legs: each one back while its leg is forward.
  const frente = (pe) => pe.pos.clone().sub(quadril).dot(u) / esc;
  return {
    quadril,
    pes: { E: E.pos, D: D.pos },
    corpo: {
      inclina: entra * (0.2 - 0.14 * freia),
      rola: 0.04 * entra * ((E.apoio >= 0 ? -Math.sin(Math.PI * E.apoio) : 0) + (D.apoio >= 0 ? Math.sin(Math.PI * D.apoio) : 0)),
      bEx: entra * prender(1.5 * frente(E), -0.8, 0.8),
      bDx: entra * prender(1.5 * frente(D), -0.8, 0.8),
      bEz: -0.12,
      bDz: 0.12,
      cot: -0.25 - 0.9 * entra,
      escala: 1,
      avanca: 0,
      baixa: 0,
    },
  };
}

// The kicker's body over the kick (ease: each pose blended into the next, never a snap).
const PARADINHA = { inclina: 0.06, rola: 0, bEx: 0.15, bDx: 0.15, bEz: -0.15, bDz: 0.15, cot: -0.45, escala: 1, avanca: 0, baixa: 0.03 };
// The wind-up: leaning back and over the plant foot, the free arm wide, the kicking leg cocked.
const ARMADO = { inclina: -0.28, rola: -0.13, bEx: 0.75, bDx: -0.45, bEz: -0.6, bDz: 1.3, cot: -0.35, escala: 0.95, avanca: -0.06, baixa: 0.07, coxa: 1.0, joelho: 1.95 };
// The strike, through the ball: over it, the arms swapped, stretched long.
const GOLPE = { inclina: 0.16, rola: -0.06, bEx: -0.65, bDx: 0.1, bEz: -0.35, bDz: 1.0, cot: -0.4, escala: 1.07, avanca: 0.12, baixa: 0.04, coxa: -1.35, joelho: 0.05 };
// After: the follow-through lands a step ahead, upright, arms down.
const DEPOIS_CHUTE = { inclina: 0.06, rola: 0, bEx: 0.1, bDx: 0.1, bEz: -0.18, bDz: 0.18, cot: -0.4, escala: 1, avanca: 0.42, baixa: 0.02 };

/** The kicker `b` at `t` (ms) of the kick's timeline `tl`. */
export function animarBatedor(b, t, tl, { calmo = false } = {}) {
  const p = b.partes;
  const { lento, d } = tl;
  const pl = planoCorrida(tl, b);
  const { u, L, esc } = pl;
  const ef = calmo ? 0 : 1;
  descansar(b);
  const tAnt = tl.t0 + tl.antecipa;
  const tGolpe = tl.lance ? tl.tGolpe : Infinity;
  // The wind-up's start, kept once it began: a late result may pull tl.tArma earlier, and that
  // must not jump the pose or cut the wind-up short.
  if (tl.tArmaFixo === undefined && t >= tl.tArma) tl.tArmaFixo = Math.max(tl.tArma, tl.tVisto ?? tl.tArma);
  tl.tVisto = t;

  // The run (and before it, a rock back on the spot to get going), then the paradinha.
  const r = corridaEm(pl, L * corrida(entre(t, tAnt, tl.tChute)));
  let c = r.corpo;
  const pes = r.pes;
  const pos = r.quadril;
  if (t < tAnt) {
    const m = Math.sin(Math.PI * suave(entre(t, tl.t0, tAnt)));
    pos.addScaledVector(u, -0.07 * esc * m);
    c = { ...c, inclina: -0.15 * m, baixa: 0.04 * m, bEx: 0.5 * m, bDx: 0.5 * m };
  }
  const fixo = (t - tl.t0) / lento; // ms since the kick began, for the idle sway
  if (t > tl.tChute) {
    const parado = { ...PARADINHA, rola: 0.04 * Math.sin((t - tl.tChute) / lento / 110) };
    c = mistura(c, parado, suave(entre(t, tl.tChute, tl.tChute + 260 * lento)));
  }
  // Facing the goal the whole way (dev, 2026-11-27: no turn on the last stride); the run comes
  // in on the slight diagonal from where he stands.
  const yaw = Math.atan2(d.x, d.z);
  const tArma = tl.tArmaFixo ?? Infinity;
  const golpe0 = tGolpe - 50 * lento;
  // (no wind-up yet: entre() over an infinite window is NaN, which hid the head on the run)
  const wArma = Number.isFinite(tArma) ? suave(entre(Math.min(t, golpe0), tArma, tArma + 200 * lento)) : 0;
  let perna = null; // the kicking leg's own pose, over the IK one: {coxa, joelho, w}
  if (wArma > 0) {
    const armado = { ...ARMADO, inclina: ARMADO.inclina + Math.sin(fixo / 35) * 0.012 };
    c = mistura(c, armado, wArma);
    perna = { coxa: ARMADO.coxa, joelho: ARMADO.joelho, w: wArma };
  }
  let pulo = null;
  if (t >= golpe0) {
    // The strike, at full speed through the ball; the knee snaps straight a beat after the
    // thigh (the whip), just before the contact at tGolpe.
    const s = entre(t, golpe0, tGolpe + 70 * lento);
    const sj = suave(entre(t, golpe0 + 10 * lento, tGolpe + 25 * lento));
    c = mistura(c, GOLPE, s);
    perna = { coxa: lerp(ARMADO.coxa * wArma, GOLPE.coxa, s), joelho: lerp(ARMADO.joelho * wArma, GOLPE.joelho, sj), w: 1 };
    const f = entre(t, tGolpe + 70 * lento, tGolpe + 650 * lento);
    if (f > 0) {
      // Follow-through: the leg rises on past the ball, comes down a step ahead; the body
      // carries on with a skip on the standing foot.
      c = mistura(c, DEPOIS_CHUTE, saiRapido(f));
      c.escala = lerp(GOLPE.escala, 1, saiRapido(entre(f, 0, 0.35)));
      perna.coxa = f < 0.15 ? lerp(GOLPE.coxa, -1.6, saiRapido(f / 0.15)) : lerp(-1.6, -0.5, suave((f - 0.15) / 0.35));
      perna.joelho = lerp(GOLPE.joelho, 0.35, suave(entre(f, 0.1, 0.4)));
      perna.w = 1 - suave(entre(f, 0.3, 0.62));
      const ahead = pes.D.clone().addScaledVector(d, 0.55 * esc).addScaledVector(new THREE.Vector3(-d.z, 0, d.x), 0.2 * esc);
      ahead.y = 0.08 * esc * (1 - suave(entre(f, 0.3, 0.6)));
      pes.E = ahead;
      const hf = entre(f, 0.08, 0.42);
      pulo = ef * 0.06 * esc * Math.sin(Math.PI * hf);
      pes.D.addScaledVector(d, 0.22 * esc * suave(hf));
      pes.D.y = pulo;
      // landing the skip: a small squash
      c.escala -= ef * 0.03 * Math.sin(Math.PI * entre(f, 0.38, 0.6));
    }
  }
  if (calmo) c.escala = 1;

  pos.addScaledVector(d, c.avanca * esc);
  pos.y -= c.baixa * esc;
  if (pulo) pos.y += pulo;
  b.grupo.position.copy(pos);
  b.grupo.rotation.set(0, yaw, 0);
  p.corpo.rotation.set(c.inclina, 0, c.rola);
  p.corpo.scale.set(1 / Math.sqrt(c.escala), c.escala, 1 / Math.sqrt(c.escala));
  b.grupo.updateMatrixWorld(true);
  for (const lado of ["E", "D"]) {
    const ik = pisar(b, lado, pes[lado]);
    p[`perna${lado}`].rotation.x = ik.coxa;
    p[`joelho${lado}`].rotation.x = ik.joelho;
  }
  if (perna) {
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, perna.coxa, perna.w);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, perna.joelho, perna.w);
  }
  // Boots flat on the grass; the kicking one follows the shin as the leg swings.
  nivelarPe(b, "E", 1 - (perna?.w ?? 0));
  nivelarPe(b, "D");
  // The swinging boot brushes the grass, never through it (the stretch makes the leg longer
  // than the hip is high): the knee gives, the boot slides along the top.
  b.grupo.updateMatrixWorld(true);
  // (a few passes: bending the knee tips the boot, which brings its toe a little lower)
  for (const lado of ["E", "D", "E", "D", "E", "D"]) {
    const tornozelo = p[`tornozelo${lado}`];
    const fundo = Math.min(...[0.13, -0.01].map((z) => _pe.set(0, 0, z).applyMatrix4(tornozelo.matrixWorld).y)) - SOLA * esc;
    if (fundo >= -0.002) continue;
    tornozelo.getWorldPosition(_pe);
    _pe.y -= fundo + SOLA * esc;
    const ik = pisar(b, lado, _pe.clone());
    p[`perna${lado}`].rotation.x = ik.coxa;
    p[`joelho${lado}`].rotation.x = ik.joelho;
    nivelarPe(b, lado); // skimming the grass flat, not stabbed into it toe first
    b.grupo.updateMatrixWorld(true);
  }
  p.bracoE.rotation.set(c.bEx, 0, c.bEz);
  p.bracoD.rotation.set(c.bDx, 0, c.bDz);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = c.cot;
  // The head stays on the ball through the strike; the hair bobs a beat behind the body.
  const olhaBola = t >= tGolpe ? 1 - suave(entre(t, tGolpe + 200 * lento, tGolpe + 600 * lento)) : 1;
  p.cabeca.rotation.x = 0.28 * wArma * olhaBola;
  if (ef) {
    const atras = corridaEm(pl, Math.max(0, L * corrida(entre(t - 45 * lento, tAnt, tl.tChute))));
    balancarCabelo(b, (atras.quadril.y - r.quadril.y) / esc);
  }
}

/** The hair lagging the head: `dy` (m) how far the body just went up (+) or down. */
function balancarCabelo(j, dy) {
  const { calota, extra } = j.cabelo;
  const v = prender(dy * 6, -0.12, 0.12);
  calota.rotation.x = (j.cabelo.inc ?? 0) - v * 0.6;
  extra.rotation.x = -v * 1.6;
}

/** The keeper's ready stance with the split step: a hop as the kicker winds up, landing low. */
export function goleiroPronto(g, t, tl, H0, { calmo = false } = {}) {
  const p = g.partes;
  const { lento } = tl;
  const ef = calmo ? 0 : 1;
  const tA = tl.tArmaFixo ?? tl.tArma;
  const sp = entre(t, tA - 60 * lento, tA + 150 * lento);
  const agacha = suave(entre(t, tA + 60 * lento, tA + 220 * lento));
  const rel = (t - tl.t0) / lento;
  const s = Math.sin(rel / 140) * (1 - agacha);
  prontoGoleiro(g, s);
  const estende = ef * Math.sin(Math.PI * sp);
  p.pernaE.rotation.x = p.pernaD.rotation.x = -0.35 - 0.2 * agacha + 0.2 * estende;
  p.joelhoE.rotation.x = p.joelhoD.rotation.x = 0.6 + 0.35 * agacha - 0.35 * estende;
  p.corpo.rotation.x = 0.15 + 0.12 * agacha;
  p.bracoE.rotation.z -= 0.15 * agacha;
  p.bracoD.rotation.z += 0.15 * agacha;
  g.grupo.position.copy(H0);
  g.grupo.position.y += -Math.abs(s) * 0.025 - 0.06 * agacha + 0.07 * estende;
  g.grupo.position.x += Math.sin(rel / 260) * 0.04 * (1 - agacha);
  // flat-footed while the hop is low; on the toes at its top
  for (const lado of ["E", "D"]) nivelarPe(g, lado, 1 - 0.6 * estende);
  acimaDoChao(g);
  return agacha;
}

/**
 * The keeper `g` at `t` (ms): his stance until the strike, then the dive to `tl.alvoGoleiro` on
 * `tl.mergulho`. `bolaEm`: where the ball was kicked from (he faces it); `seguir(k, T)`: the
 * keeper's camera following the dive, if any.
 */
export function animarGoleiro(g, t, tl, { calmo = false, bolaEm, seguir = null } = {}) {
  const p = g.partes;
  const { lento } = tl;
  const ef = calmo ? 0 : 1;
  const H0 = new THREE.Vector3(0, GOLEIRO_QUADRIL, 0.35);
  // The exit: a step off the line, from the local press or from the result.
  const tSaida = tl.saidaLocal ?? (tl.lance?.defesa?.saida ? tl.tGolpe - 220 * lento : null);
  const passo = tSaida != null ? suave(entre(t, tSaida, tSaida + 200 * lento)) * 0.6 : 0;
  H0.z += passo;
  const tG = tl.tGolpe;
  if (!tl.lance || t < tG - 40 * lento) {
    goleiroPronto(g, t, tl, H0, { calmo });
    return;
  }
  const m = tl.mergulho;
  t = relogio(t, m); // held still for a save's beat
  // The stance keeps going (sway and all) until he leaves the ground, then the dive starts from it.
  const agacha = goleiroPronto(g, Math.min(t, m.decola), tl, H0, { calmo });
  const H = g.grupo.position.clone();
  const T = tl.alvoGoleiro;
  const lado = tl.lance.defesa.lado;
  const sx = lado === "esquerda" ? -1 : lado === "direita" ? 1 : 0;
  // The load (a dip and a lean to the side) until takeoff, the flight to full stretch as the
  // ball arrives (mano-mergulho.js), the fall, the landing.
  const kc = suave(entre(t, tG - 40 * lento, m.decola));
  const kd = entre(t, m.decola, m.toque);
  const k = suave(kd);
  seguir?.(k, T);
  const pe = new THREE.Vector3(H.x, 0.35, H.z);
  const dir = T.clone().sub(pe);
  dir.z = 0;
  dir.y = Math.max(dir.y, 0.15); // never head-first into the grass
  dir.normalize();
  const fica = Math.abs(dir.x) < 0.35;
  const lider = sx === 0 ? 0 : Math.sign(dir.x); // the side he flies to, -1 = his right (E)
  const alto = prender((T.y - 0.7) / 1.2, 0, 1);
  const QA = T.clone().addScaledVector(dir, -1.15);
  QA.y = Math.max(0.42, QA.y);
  QA.z = T.z;
  const theta = Math.atan2(-dir.x, dir.y);
  const virado = Math.atan2(bolaEm.x, bolaEm.z) * 0.6; // stance facing the ball
  const H1 = H.clone();
  H1.y -= 0.13 * kc; // the load, deep enough to read: down and onto the side he'll go
  H1.x += lider * 0.2 * kc;
  // A gravity arc: the peak is the touch, then straight down, onto his side (or his feet,
  // jumping in the middle), and the landing.
  const yChao = fica ? H1.y : 0.3;
  const chao = chegaAoChao(m, H1.y, QA.y, yChao);
  const q = fica ? 0 : suave(entre(t, m.toque, chao));
  const pouso = entre(t, chao, chao + 270 * lento);
  const queda = -lider * 1.42; // lying on his side, facing the pitch
  g.grupo.rotation.set(0, virado * (1 - k), lerp(lerp(0, 0.15 * -lider, kc), theta, k) * (1 - q) + q * queda);
  // Sideways at a steady speed, as thrown, and carried past the touch, dying out.
  const v = (QA.x - H1.x) / ((m.toque - m.decola) / lento); // m/ms
  const tau = 120;
  const deriva = Math.sign(v) * Math.min(Math.abs(v) * tau, 0.45) * (1 - Math.exp(-Math.max(0, t - m.toque) / lento / tau));
  g.grupo.position.set(
    lerp(H1.x, QA.x, kd) + deriva,
    alturaNoVoo(t, m, H1.y, QA.y, yChao) + ef * 0.035 * Math.sin(Math.PI * pouso) * (1 - fica),
    lerp(H1.z, QA.z, k),
  );
  descansar(g);
  // Squash and stretch: long in the air, squashed against the grass as he lands (his body's
  // x is the vertical when lying on his side); a jump in the middle lands on his feet.
  let estica = 1 + ef * (fica ? 0.08 : 0.14) * Math.sin(Math.PI * kd);
  let achata = 1;
  if (fica) estica -= ef * 0.08 * Math.sin(Math.PI * Math.min(1, pouso * 1.4));
  else achata = 1 - ef * 0.13 * Math.sin(Math.PI * Math.min(1, pouso * 2.2));
  p.corpo.scale.set(achata / Math.sqrt(estica), estica * (2 - achata) ** 0.5, 1 / Math.sqrt(estica));
  // Jumping in the middle, the stretched legs must not sink into the grass.
  if (fica) g.grupo.position.y += (estica - 1) * GOLEIRO_QUADRIL;

  // Arms: reaching for the ball from the first moment (they lead the body). The near arm goes
  // up the side, the far one across the face, both ending past the head towards the ball.
  const a = suave(entre(t, m.decola - 150 * lento, m.toque - 100 * lento));
  for (const [ombro, cot, fora] of [[p.bracoE, p.cotoveloE, -1], [p.bracoD, p.cotoveloD, 1]]) {
    let alvo;
    if (fica) alvo = alto > 0.35 ? { x: -0.25, z: fora * 2.75, c: -0.1 } : { x: -1.35, z: fora * 0.35, c: -0.3 };
    else if (fora === lider) alvo = { x: -0.25, z: fora * (Math.PI - 0.32), c: -0.04 };
    else alvo = { x: -2.75, z: lider * 0.28, c: -0.22 };
    ombro.rotation.set(lerp(-0.3, alvo.x, a), 0, lerp(fora * (0.9 + 0.15 * agacha), alvo.z, a));
    cot.rotation.x = lerp(-0.5, alvo.c, a);
  }
  // Legs: the near one pushed straight, the far one tucked (higher for a high ball); on a jump
  // in the middle both tuck; lying on the grass they relax.
  for (const [perna, joelho, fora] of [[p.pernaE, p.joelhoE, -1], [p.pernaD, p.joelhoD, 1]]) {
    let alvo;
    // in the middle: a squat to block a low ball, a tucked jump for a high one
    if (fica) alvo = mistura({ x: -1.3, z: fora * 0.4, j: 2.1 }, { x: -0.45, z: fora * 0.15, j: 0.6 }, prender(alto * 2.5, 0, 1));
    else if (fora === lider) alvo = { x: 0.25, z: fora * 0.12, j: 0.08 };
    else alvo = { x: lerp(-0.2, -0.7, alto), z: fora * 0.05, j: lerp(0.55, 1.1, alto) };
    const solto = { x: 0.1, z: fora * 0.1, j: 0.35 };
    const x0 = -0.35 - 0.2 * agacha;
    const j0 = 0.6 + 0.35 * agacha;
    perna.rotation.set(lerp(lerp(x0, alvo.x, k), solto.x, q), 0, lerp(lerp(fora * 0.25, alvo.z, k), solto.z, q));
    joelho.rotation.x = lerp(lerp(j0, alvo.j, k), solto.j, q);
  }
  p.corpo.rotation.set((0.15 + 0.12 * agacha) * (1 - k), 0, 0);
  // The head keeps his eyes nearer level, a beat behind the dive (and the hair a beat more).
  const atras = ef ? suave(entre(t - 60 * lento, m.decola, m.toque)) - k : 0;
  p.cabeca.rotation.z = -0.3 * (theta * k * (1 - q) + q * queda) - (fica ? 0 : 0.5 * theta * atras);
  if (ef) {
    const { calota, extra } = g.cabelo;
    calota.rotation.z = -theta * atras * 0.5;
    extra.rotation.z = -theta * atras * 1.2;
  }
  // Feet flat until he leaves the ground, then they follow the legs; squatting in the middle
  // for a low ball he never leaves it: the knees give so both boots stay planted.
  const agachado = fica ? 1 - prender(alto * 2.5, 0, 1) : 0;
  const plano = Math.max(agachado, 1 - suave(entre(t, m.decola - 60 * lento, m.decola + 60 * lento)));
  if (agachado > 0) {
    g.grupo.updateMatrixWorld(true);
    for (const lado of ["E", "D"]) {
      p[`tornozelo${lado}`].getWorldPosition(_pe);
      _pe.y = 0;
      const ik = pisar(g, lado, _pe.clone());
      p[`perna${lado}`].rotation.x = lerp(p[`perna${lado}`].rotation.x, ik.coxa, agachado);
      p[`joelho${lado}`].rotation.x = lerp(p[`joelho${lado}`].rotation.x, ik.joelho, agachado);
    }
  }
  for (const lado of ["E", "D"]) nivelarPe(g, lado, plano);
  acimaDoChao(g);
}

/** The keeper standing at ease in his ready stance; `s` sways it. */
export function prontoGoleiro(g, s) {
  const p = g.partes;
  descansar(g);
  p.corpo.rotation.x = 0.15;
  p.pernaE.rotation.set(-0.35, 0, -0.25);
  p.pernaD.rotation.set(-0.35, 0, 0.25);
  p.joelhoE.rotation.x = 0.6;
  p.joelhoD.rotation.x = 0.6;
  p.bracoE.rotation.set(-0.3, 0, -0.9 - s * 0.08);
  p.bracoD.rotation.set(-0.3, 0, 0.9 + s * 0.08);
  p.cotoveloE.rotation.x = -0.5;
  p.cotoveloD.rotation.x = -0.5;
}

export { emEntra, entre, lerp, prender, saiRapido, suave };
