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
const PASSOS = [0.8, 1, 1, 1.3]; // relative lengths: right, left, right, left (the plant)
const APOIO = 0.2; // m of the hip's travel each side of a planted foot while it bears weight

/**
 * The run's distance (0-1) over its time `k` (0-1): speeding up over the first `sobe`, a steady
 * pace, braking over the last `desce` to a stop on the plant foot. Speed has no jumps (it used to
 * arrive at half pace and stop dead).
 */
export function perfilCorrida(k, sobe = 0.2, desce = 0.3) {
  k = prender(k, 0, 1);
  const v = 1 / (1 - sobe / 2 - desce / 2); // the steady pace, the time's average being 1
  if (k < sobe) return (v * k * k) / (2 * sobe);
  if (k > 1 - desce) return 1 - (v * (1 - k) ** 2) / (2 * desce);
  return v * (sobe / 2 + k - sobe);
}
const corrida = (k) => perfilCorrida(k);

/**
 * How the shot is struck (dev, 2026-12-02), from the chute the server sends: the chip has its
 * own scoop; a strong one (bar over the band's middle) or one aimed high goes with the laces
 * (peito do pé); a placed one with the inside of the foot (chapa), as a curler round a wall.
 */
export function tipoDeBatida(chute) {
  if (!chute) return "peito";
  if (chute.cavadinha) return "cavadinha";
  if (chute.trajetoria === "pelo_lado") return "chapa";
  const y = chute.alvo?.[1] ?? 0;
  return (chute.barra ?? 500) >= 560 || y >= 600 ? "peito" : "chapa";
}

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
      torce: 0,
    },
  };
}

/** ms the ball sits squashed on the boot (bola-3d.js); the kicker holds the contact as long. */
export const NO_PE = 55;

// The kicker's body over the kick (ease: each pose blended into the next, never a snap).
// `torce`: the hips' turn (+ brings the kicking hip forward).
const PARADINHA = { inclina: 0.06, rola: 0, bEx: 0.15, bDx: 0.15, bEz: -0.15, bDz: 0.15, cot: -0.45, escala: 1, avanca: 0, baixa: 0.03, torce: 0 };
// The wind-up: leaning back and over the plant foot, the free arm wide, the kicking leg cocked.
const ARMADO = { inclina: -0.28, rola: -0.13, bEx: 0.75, bDx: -0.45, bEz: -0.6, bDz: 1.3, cot: -0.35, escala: 0.95, avanca: -0.06, baixa: 0.07, torce: -0.12, coxa: 1.0, joelho: 1.95 };
// The strike, through the ball: over it, the arms swapped, stretched long.
const GOLPE = { inclina: 0.16, rola: -0.06, bEx: -0.65, bDx: 0.1, bEz: -0.35, bDz: 1.0, cot: -0.4, escala: 1.07, avanca: 0.12, baixa: 0.04, torce: 0.18, coxa: -1.35, joelho: 0.05 };
// After: the follow-through lands a step ahead, upright, arms down.
const DEPOIS_CHUTE = { inclina: 0.06, rola: 0, bEx: 0.1, bDx: 0.1, bEz: -0.18, bDz: 0.18, cot: -0.4, escala: 1, avanca: 0.42, baixa: 0.02, torce: 0 };

/**
 * Each strike (tipoDeBatida): its wind-up, the pose through the ball, the follow-through (the
 * thigh's peak `alto` and where it comes down, `solta`), the step and skip after, the leg turned
 * out (`gira`, the inside of the foot to the ball) and the toes (`ponta`, + pointed down).
 */
const BATIDAS = {
  // the laces: the big swing, the trunk pitched over the ball, the leg high after it, the free
  // arm swept across the body and a real skip
  peito: {
    armado: ARMADO,
    golpe: { ...GOLPE, inclina: 0.32 },
    depois: { ...DEPOIS_CHUTE, inclina: 0.2, bDx: -0.85, bDz: -0.15 },
    alto: -1.85, solta: -0.5, joelho: 0.35, passo: 0.55, fora: 0.2, pulo: 0.13, gira: 0, abre: 0, ponta: 0.55, olha: 0.28, fimCoxa: 50, fimJoelho: 12,
  },
  // the side-foot: shorter swing, the trunk rolled and the hips open through it, the leg turned
  // out, a low follow-through ending out to his side, the free arm out for balance, no skip
  chapa: {
    armado: { ...ARMADO, inclina: -0.16, rola: -0.18, bDz: 1.25, escala: 0.97, torce: -0.4, coxa: 0.75, joelho: 1.55 },
    golpe: { ...GOLPE, inclina: 0.06, rola: -0.24, bEx: -0.4, bDz: 1.45, escala: 1.0, avanca: 0.08, baixa: -0.01, torce: -0.35, coxa: -1.0, joelho: 0.15 },
    depois: { ...DEPOIS_CHUTE, avanca: 0.3, rola: -0.1, bDz: 0.5, torce: -0.2 },
    alto: -1.1, solta: -0.45, joelho: 0.25, passo: 0.36, fora: 0.42, pulo: 0, gira: 1.05, abre: 0.22, ponta: 0.1, olha: 0.32, fimCoxa: 55, fimJoelho: 14,
  },
  // the chip: a short, soft swing, leaning back, the toes under the ball, the leg lifted after it
  // as a scoop and held a beat, arms out wide and light, eyes following the ball up
  cavadinha: {
    armado: { ...ARMADO, inclina: -0.1, rola: -0.08, bEz: -0.8, bDz: 1.05, escala: 0.98, torce: -0.06, coxa: 0.55, joelho: 1.45 },
    golpe: { ...GOLPE, inclina: -0.2, rola: -0.03, bEx: -0.2, bDx: -0.2, bEz: -1.15, bDz: 1.15, cot: -0.2, escala: 1.0, avanca: 0.03, baixa: 0.08, torce: 0.04, coxa: -0.75, joelho: 0.5 },
    depois: { ...DEPOIS_CHUTE, inclina: -0.06, avanca: 0.16, bEz: -0.7, bDz: 0.7 },
    alto: -1.3, solta: -0.45, joelho: 0.4, passo: 0.2, fora: 0.2, pulo: 0, gira: 0, abre: 0, ponta: -0.45, olha: -0.32, macio: true, fimCoxa: 40, fimJoelho: 0,
  },
};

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
  // Landing on the plant foot: the knee gives and springs back (the run's weight, not a stop).
  // (the trunk carries on over it and settles back)
  const pousa = Math.sin(Math.PI * entre(t, tl.tChute - 80 * lento, tl.tChute + 380 * lento));
  c.baixa += ef * 0.075 * pousa;
  c.inclina += 0.12 * pousa;
  // The strike, once the shot is known (live, only a moment before it: its wind-up blends in).
  const B = BATIDAS[tipoDeBatida(tl.lance?.chute)];
  const wTipo = !tl.lance ? 0 : tl.tTipo == null ? 1 : suave(entre(t, tl.tTipo, tl.tTipo + 120 * lento));
  const armado0 = mistura(ARMADO, B.armado, wTipo);
  // Facing the goal the whole way (dev, 2026-11-27: no turn on the last stride); the run comes
  // in on the slight diagonal from where he stands.
  const yaw = Math.atan2(d.x, d.z);
  const tArma = tl.tArmaFixo ?? Infinity;
  const golpe0 = tGolpe - 50 * lento;
  // The strike's own clock: held at the contact while the ball sits on the boot (a hit-stop),
  // so the leg never goes on through a ball that has not left yet.
  const tk = t > tGolpe ? Math.max(tGolpe, t - NO_PE * lento) : t;
  // (no wind-up yet: entre() over an infinite window is NaN, which hid the head on the run)
  const wArma = Number.isFinite(tArma) ? suave(entre(Math.min(t, golpe0), tArma, tArma + 200 * lento)) : 0;
  let perna = null; // the kicking leg's own pose, over the IK one: {coxa, joelho, w}
  if (wArma > 0) {
    const armado = { ...armado0, inclina: armado0.inclina + Math.sin(fixo / 35) * 0.012 };
    c = mistura(c, armado, wArma);
    perna = { coxa: armado0.coxa, joelho: armado0.joelho, w: wArma };
  }
  // The leg turned out for the inside of the foot, only on the way down to the ball: turned
  // with the knee still bent, the shin would swing across behind the standing leg.
  let gira = 0;
  let pulo = null;
  if (t >= golpe0) {
    // The strike, at full speed through the ball; the knee snaps straight a beat after the
    // thigh (the whip), just before the contact at tGolpe.
    // (windows tuned so the boot passes through the ball's centre at tGolpe: test_mano_batidas_js)
    const s = entre(tk, golpe0, tGolpe + B.fimCoxa * lento);
    const sj = suave(entre(tk, golpe0 + 10 * lento, tGolpe + B.fimJoelho * lento));
    const G = B.golpe;
    // turned out only once the knee is nearly straight: turned bent, the shins would cross
    gira = B.gira * suave(entre(sj, 0.4, 1));
    c = mistura(c, G, s);
    perna = { coxa: lerp(armado0.coxa * wArma, G.coxa, s), joelho: lerp(armado0.joelho * wArma, G.joelho, sj), w: 1 };
    const f = entre(tk, tGolpe + 70 * lento, tGolpe + 650 * lento);
    if (f > 0) {
      // Follow-through: the leg rises on past the ball (the chip slower, a scoop), comes down a
      // step ahead; the body carries on with a skip on the standing foot.
      c = mistura(c, B.depois, saiRapido(f));
      c.escala = lerp(G.escala, 1, saiRapido(entre(f, 0, 0.35)));
      const sobe = B.macio ? suave(f / 0.3) : saiRapido(f / 0.15);
      perna.coxa = f < (B.macio ? 0.3 : 0.15) ? lerp(G.coxa, B.alto, sobe) : lerp(B.alto, B.solta, suave((f - (B.macio ? 0.3 : 0.15)) / 0.35));
      perna.joelho = lerp(G.joelho, B.joelho, suave(entre(f, 0.1, 0.4)));
      perna.w = 1 - suave(entre(f, 0.3, 0.62));
      gira *= 1 - suave(entre(f, 0.45, 0.8)); // the chapa's foot comes down still turned out
      const ahead = pes.D.clone().addScaledVector(d, B.passo * esc).addScaledVector(new THREE.Vector3(-d.z, 0, d.x), B.fora * esc);
      ahead.y = 0.08 * esc * (1 - suave(entre(f, 0.3, 0.6)));
      pes.E = ahead;
      const hf = entre(f, 0.08, 0.42);
      pulo = ef * B.pulo * esc * Math.sin(Math.PI * hf);
      pes.D.addScaledVector(d, (B.pulo ? 0.22 : 0.08) * esc * suave(hf));
      pes.D.y = pulo;
      // landing the skip: a small squash
      c.escala -= ef * (B.pulo ? 0.03 : 0.01) * Math.sin(Math.PI * entre(f, 0.38, 0.6));
      // standing after it, the weight shifts from foot to foot instead of freezing
      c.rola += ef * 0.035 * Math.sin((tk - tGolpe) / lento / 240) * suave(entre(f, 0.7, 1));
    }
  }
  if (calmo) c.escala = 1;

  pos.addScaledVector(d, c.avanca * esc);
  pos.y -= c.baixa * esc;
  if (pulo) pos.y += pulo;
  b.grupo.position.copy(pos);
  b.grupo.rotation.set(0, yaw, 0);
  p.corpo.rotation.set(c.inclina, c.torce, c.rola);
  p.corpo.scale.set(1 / Math.sqrt(c.escala), c.escala, 1 / Math.sqrt(c.escala));
  b.grupo.updateMatrixWorld(true);
  for (const lado of ["E", "D"]) {
    const ik = pisar(b, lado, pes[lado]);
    p[`perna${lado}`].rotation.x = ik.coxa;
    p[`joelho${lado}`].rotation.x = ik.joelho;
    // (the IK is in the leg's plane: the legs hang straight down whatever the trunk's roll,
    // or a rolled trunk swings the planted foot across under him)
    p[`perna${lado}`].rotation.z = -c.rola;
  }
  if (perna) {
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, perna.coxa, perna.w);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, perna.joelho, perna.w);
    p.pernaE.rotation.y = -gira; // toes out to his right (-x)
    p.pernaE.rotation.z -= B.abre * gira; // and the hip opened out, clear of the standing leg
  }
  // Boots flat on the grass; the kicking one follows the shin as the leg swings, its toes
  // pointed for the laces or up under a chip.
  nivelarPe(b, "E", 1 - (perna?.w ?? 0));
  if (perna) p.tornozeloE.rotation.x += B.ponta * perna.w * wTipo;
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
    if (lado === "E" && gira > 0.05) {
      // The turned-out leg is outside the IK's plane, whose answer is a different bend: eased
      // in by how deep the boot went (up to 6 cm of grass), so letting go is not a jump.
      const w = suave(prender(-fundo / (0.06 * esc), 0, 1));
      p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, ik.coxa, w);
      p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, ik.joelho, w);
      b.grupo.updateMatrixWorld(true);
      continue;
    }
    p[`perna${lado}`].rotation.x = ik.coxa;
    p[`joelho${lado}`].rotation.x = ik.joelho;
    nivelarPe(b, lado); // skimming the grass flat, not stabbed into it toe first
    b.grupo.updateMatrixWorld(true);
  }
  p.bracoE.rotation.set(c.bEx, 0, c.bEz);
  p.bracoD.rotation.set(c.bDx, 0, c.bDz);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = c.cot;
  // The head stays on the ball through the strike; the hair bobs a beat behind the body.
  const olhar = (B.macio ? 1100 : 600) * lento; // the chip flies longer
  const olhaBola = t >= tGolpe ? 1 - suave(entre(tk, tGolpe + olhar - 400 * lento, tGolpe + olhar)) : 1;
  // (the chip's eyes go up with the ball)
  p.cabeca.rotation.x = lerp(0.28 * wArma, B.olha, t >= tGolpe ? suave(entre(tk, tGolpe, tGolpe + 250 * lento)) : 0) * olhaBola;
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
  // Upright, facing the ball: a replay draws the stance again after the dive turned him over.
  g.grupo.rotation.set(0, Math.atan2(bolaEm.x, bolaEm.z) * 0.6, 0);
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
