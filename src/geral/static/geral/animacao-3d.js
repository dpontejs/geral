// The shared 3D players' motion: the kicker's run-up (feet planted by IK), wind-up, strike and
// follow-through, and the keeper's stance, split step and dive timed from the ball
// (mergulho-3d.js). Pure functions of the clock (no random, no frame dt), so both browsers
// in a match draw the same frame; `calmo` (prefers-reduced-motion) keeps the motion but drops
// the cartoon extras: squash and stretch, hops, overshoots and the hair lagging behind.
import * as THREE from "../vendor/three/three.module.js";
import { alturaDoChao, descansar, GOLEIRO_QUADRIL } from "./boneco-3d.js";
import { alturaNoVoo, chegaAoChao, relogio } from "./mergulho-3d.js";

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
const CALCANHAR = 0.055; // m the heel comes up as a stance ends, pushing off the toes
const APOIO = 0.2; // m of the hip's travel each side of a planted foot while it bears weight

/**
 * The run's distance (0-1) over its time `k` (0-1): speeding up over the first `sobe`, a steady
 * pace, braking over the last `desce` to a stop on the plant foot. Speed has no jumps (it used to
 * arrive at half pace and stop dead).
 */
export function perfilCorrida(k, sobe = 0.2, desce = 0.3, fim = 0) {
  k = prender(k, 0, 1);
  // (`fim`: the speed it brakes to at the end, a part of the steady pace; 0 stops)
  const v = 1 / (1 - sobe / 2 - desce + (desce * (1 + fim)) / 2); // the steady pace, the time's average being 1
  if (k < sobe) return (v * k * k) / (2 * sobe);
  if (k > 1 - desce) {
    const r = 1 - k; // time left; the speed falls linearly from v to v*fim over `desce`
    return 1 - v * (fim * r + ((1 - fim) * r * r) / (2 * desce));
  }
  return v * (sobe / 2 + k - sobe);
}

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

/**
 * The Garrincha's free finish (dev, 2026-12-04: its own set, not the penalty's), struck on the
 * run from the chute the server sends: pressed (not `limpo` past the men), a quick toe-poke; hit
 * hard or aimed high, the laces with all of him (bomba); else placed with the inside (colocada).
 */
export function tipoDaFinalizacao(chute, limpo = true) {
  if (limpo === false) return "bico";
  if (!chute) return "bomba";
  return (chute.barra ?? 500) >= 560 || (chute.alvo?.[1] ?? 0) >= 600 ? "bomba" : "colocada";
}

/**
 * A monotone curve through the keyframes `pts` ([[k, h], ...], k and h rising or flat): smooth
 * (Fritsch-Carlson cubic), from rest at the first and to rest at the last, never overshooting
 * a flat stretch (he stops on the spot, he never steps back).
 */
export function monotona(pts, fim = 0) {
  const n = pts.length;
  const d = pts.slice(1).map(([k1, h1], i) => (h1 - pts[i][1]) / (k1 - pts[i][0]));
  // (`fim`: the slope it ends on, a part of the last stretch's: 0 comes to rest)
  const m = pts.map((_, i) => (i === 0 ? 0 : i === n - 1 ? fim * d[n - 2] : d[i - 1] * d[i] <= 0 ? 0 : (2 * d[i - 1] * d[i]) / (d[i - 1] + d[i])));
  return (k) => {
    k = prender(k, pts[0][0], pts[n - 1][0]);
    let i = 0;
    while (i < n - 2 && k > pts[i + 1][0]) i++;
    const [k0, h0] = pts[i];
    const [k1, h1] = pts[i + 1];
    const w = k1 - k0;
    const x = (k - k0) / w;
    const x2 = x * x;
    const x3 = x2 * x;
    return (2 * x3 - 3 * x2 + 1) * h0 + (x3 - 2 * x2 + x) * w * m[i] + (-2 * x3 + 3 * x2) * h1 + (x3 - x2) * w * m[i + 1];
  };
}

// Each run-up (visual-jogador.js `jeito`; dev, 2026-12-02, from real takers): where he starts
// (`dist` m back, `abre` rad off the line through the ball; within ~20° of the kicker camera's
// middle, as the usual spot), the path's bow (`arco`, m, out to his left), his steps (relative
// lengths, an even count: the plant is the left foot), how long the run takes (`ms`, squeezed if
// the kick leaves less), the hip's progress over it (`perfil`: [k, h] keyframes; none: speed up
// and brake), a hop (`pulo`: over that part of the distance both feet leave the grass, `alto`
// m), when he looks up at the keeper (`olha`: parts of the run's time), the stance before it
// (`base`: how wide the feet, m; `peito`: chest out, a deep breath) and his body on the run.
const CORRIDA = {
  // straight from behind the ball: four firm, even strides
  reta: { dist: 2.6, abre: 0.12, passos: [0.9, 1, 1, 1.2], ms: 950, inclina: 0.06 },
  // from wide, a straight diagonal in, the hips opening into the ball
  diagonal: { dist: 2.0, abre: 0.75, passos: [0.8, 0.9, 0.9, 1, 1.2, 1.3], ms: 1050 },
  // from the side, a C bowed out round to come in straight for the last two strides
  curva: { dist: 2.5, abre: 0.42, arco: 0.6, passos: [0.8, 0.9, 1, 1, 1.1, 1.3], ms: 1200 },
  // almost beside the ball: two short steps and a clip, no run at all
  curtinha: { dist: 1.3, abre: 0.4, passos: [0.9, 1.2], ms: 600, perfil: [[0, 0], [0.5, 0.45], [1, 1]] },
  // legs wide, chest out, a deep breath, then long quick strides
  cristiano: { dist: 2.6, abre: 0.12, passos: [1.1, 1.3, 1.3, 1.4], ms: 950, base: 0.24, peito: true, inclina: 0.1, bracos: 1.25 },
  // a normal run, then short choppy steps nearly on the spot, low, eyes on the keeper; the last stride
  // (upright, no crouch; a brief freeze, eyes on the keeper, then a quick plant)
  neymar: { dist: 2.5, abre: 0.35, passos: [1, 1.1, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3, 0.6, 1.2], ms: 1700, perfil: [[0, 0], [0.38, 0.6], [0.7, 0.84], [0.8, 0.85], [1, 1]], olha: [[0.4, 0.9]] },
  // halfway, stop, set the body, look at the keeper; then off again to the ball
  recomeco: { dist: 2.6, abre: 0.3, passos: [0.9, 1, 1, 1, 1.1, 1.3], ms: 2100, perfil: [[0, 0], [0.3, 0.46], [0.62, 0.46], [1, 1]], olha: [[0.3, 0.64]] },
  // Bruno Fernandes: a brisk run, then a hop off the last stride that lands on the plant foot,
  // straight into the strike (dev, 2026-12-02: the hop goes with the kick), eyes on the keeper in the air
  bruno: { dist: 2.6, abre: 0.3, passos: [0.9, 1, 1, 1.1, 1.3, 1.6], ms: 1300, perfil: [[0, 0], [0.55, 0.62], [1, 1]], pulo: { h: [0.8, 1], alto: 0.3 }, olha: [[0.6, 0.97]], inclina: 0.04 },
  // very short, slow steps all the way, upright, arms quiet; then the strike
  rene: { dist: 2.1, abre: 0.28, passos: [0.45, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.55, 0.8], ms: 1900, perfil: [[0, 0], [0.08, 0.05], [0.9, 0.93], [1, 1]], inclina: -0.05, bracos: 0.5 },
};
const corridaDe = (j) => CORRIDA[j?.jeito?.corrida] ?? null;
// The free finish's run (the Garrincha): from the ball at his feet, a push and quick strides
// onto it, leaning in, the arms pumping; his own run-up (jeito) is for penalties.
const CONDUCAO = { passos: [0.8, 0.95, 1, 1.05, 1.1, 1.25], ms: 1500, inclina: 0.12, bracos: 1.15 };
const estiloDe = (tl, j) => (tl.conjunto === "livre" ? CONDUCAO : corridaDe(j));

/**
 * Where a kicker with the run-up `jeito` stands before a penalty at `bola` towards `d` (the
 * ground point; y is the caller's). With no jeito, the usual spot: 2.2 m back, 1.1 m left.
 */
export function inicioDaCorrida(bola, d, jeito = null) {
  const c = CORRIDA[jeito?.corrida];
  const direita = new THREE.Vector3(-d.z, 0, d.x);
  if (!c) return new THREE.Vector3(bola.x, 0, bola.z).addScaledVector(d, -2.2).addScaledVector(direita, -1.1);
  const a = c.abre + (jeito.angulo ?? 0) * (c.abre < 0.3 ? 0.3 : 0.4);
  return new THREE.Vector3(bola.x, 0, bola.z).addScaledVector(d, -c.dist * Math.cos(a)).addScaledVector(direita, -c.dist * Math.sin(a));
}

const _perfis = new Map();
/** The run's progress (0-1 of its distance) at `k` (0-1 of its time), for the run-up `estilo`. */
export function progressoCorrida(k, estilo = null) {
  if (!estilo?.perfil) return perfilCorrida(k, 0.2, 0.3, EMBALO);
  if (!_perfis.has(estilo)) _perfis.set(estilo, monotona(estilo.perfil, EMBALO));
  return _perfis.get(estilo)(k);
}
// The pace he still has as the plant foot lands (dev, 2026-12-02, after the motion review: he
// runs into the kick and brakes over it, not before it); a part of the run's pace there.
const EMBALO = 0.6;

/** 0-1: how much he is looking up at the keeper at `k` of the run (eased in and out). */
const olhando = (estilo, k) => Math.max(0, ...(estilo?.olha ?? []).map(([a, b]) => Math.sin(Math.PI * entre(k, a, b)) ** 0.5));

/** The run's footprints, from where he stands to the plant (once per kick). */
function planoCorrida(tl, j) {
  if (tl.plano) return tl.plano;
  const estilo = estiloDe(tl, j) ?? { passos: PASSOS };
  const esc = j.grupo.scale.x;
  // The run's times (all known when the kick starts): it ends with the plant foot landing PISA
  // before the strike expected (`tPrevisto`; a late result never brings it earlier).
  const lento = tl.lento;
  const tAnt = tl.t0 + tl.antecipa;
  const tPrevisto = tl.tPrevisto ?? tl.tChute + PISA * lento;
  const tFim = tPrevisto - PISA * lento;
  // (a run-up longer than the kick leaves is squeezed into it, never cut)
  const tIni = Math.max(tAnt, tFim - (estiloDe(tl, j) ? estilo.ms * lento : tl.tChute - tAnt));
  // He lands the plant still moving (EMBALO) and the hip carries on, braking to the strike: the
  // run is that much shorter, so at the strike the hip is where it always was.
  const fimDaCorrida = (1 - progressoCorrida(1 - 1e-3, estiloDe(tl, j))) / 1e-3; // its last slope (distance per run time)
  const sobra = (fimDaCorrida * (tFim - tIni) ** -1 * (tPrevisto - tFim)) / 2; // the carry, as a part of the run
  const S = tl.inicio.clone().setY(0);
  // (it ends where the wind-up leaned back to, towards the goal whatever the angle he came
  // in on: the hip never goes back on the last stride, and meets the ball where it always did)
  const P0 = tl.plantio.clone().setY(0).addScaledVector(tl.d, -RECUO * esc);
  const u = P0.clone().sub(S);
  const L = u.length() / (1 + sobra);
  const carrega = u.length() - L;
  u.normalize();
  const P = S.clone().addScaledVector(u, L);
  const direita = new THREE.Vector3(-tl.d.z, 0, tl.d.x); // his right, facing the goal
  const C = APOIO * esc;
  // A curved run bows out to his left, back onto the line for the last stride.
  const arco = (x) => -(estilo.arco ?? 0) * esc * Math.sin(Math.PI * Math.min(1, Math.max(0, x / L)));
  const pegada = (x, lado, lateral = 0.1) => S.clone().addScaledVector(u, x).addScaledVector(direita, arco(x) + (lado === "E" ? 1 : -1) * lateral * esc);
  const soma = estilo.passos.reduce((a, b) => a + b, 0);
  const total = L + 0.08 * esc;
  let x = 0;
  const xs = estilo.passos.map((w) => (x += (total * w) / soma));
  // Each foot: where it stands, from which point of the hip's travel it bears weight
  // (`chega`) and when it lifts (`sai`). The kicking foot (right, E) goes first and ends
  // resting a little behind, lightly on its toes, for the wind-up.
  // (steps alternate from the right foot, E; the last, the left, D, is the plant)
  // (a short step bears weight over a shorter stretch of the hip's travel, or the feet's stances
  // overlap and a foot jumps: half the gap to the steps either side at most)
  const meio = (i) => Math.min(C, 0.5 * (xs[i] - (xs[i - 1] ?? 0)), 0.5 * ((xs[i + 1] ?? Infinity) - xs[i]));
  const ultimo = xs.length - 1;
  // (the plant lands as the hip gets there, not a stance's length early)
  const passo = (i) => ({ pos: pegada(xs[i], i % 2 ? "D" : "E"), chega: i === ultimo ? L - 0.02 * esc : xs[i] - meio(i), sai: i === ultimo ? Infinity : xs[i] + meio(i) });
  // After its last push-off the kicking foot never comes down by the ball: it swings up behind
  // him, the heel high, into the wind-up (the kick's own pose takes over from there).
  const armada = pegada(L - 0.45 * esc, "E", 0.12);
  armada.y = 0.3 * esc;
  const pes = {
    E: [{ pos: pegada(0, "E", estilo.base), chega: -Infinity, sai: 0 }, ...xs.flatMap((_, i) => (i % 2 ? [] : [passo(i)])), { pos: armada, chega: L, sai: Infinity, leve: true }],
    D: [{ pos: pegada(0, "D", estilo.base), chega: -Infinity, sai: C }, ...xs.flatMap((_, i) => (i % 2 ? [passo(i)] : []))],
  };
  tl.plano = { S, P, u, L, esc, pes, quadril: j.quadril, arco, dir: direita, tIni, tFim, tPrevisto, carrega };
  return tl.plano;
}

/** A foot at the hip's travel `h`: {pos, apoio: 0-1 into its stance or -1 in the air}. */
function peEm(lista, h, esc) {
  for (let i = 0; i < lista.length; i++) {
    const a = lista[i];
    if (h < a.chega) {
      // Swinging from the previous print to this one, lifted in an arc.
      const b = lista[i - 1];
      // The heel comes up behind first, the knee passes high, the foot reaches and drops in:
      // the peak early in the swing, its height by the stride's length (short steps shuffle).
      const s = entre(h, b.sai, a.chega);
      const pos = b.pos.clone().lerp(a.pos, suave(s));
      const alto = a.leve ? 0.05 * esc : Math.min(0.22 * esc, 0.05 * esc + 0.28 * b.pos.distanceTo(a.pos));
      // (from the height the heel had come up to as it pushed off: no drop as it leaves)
      pos.y += alto * Math.sin(Math.PI * suave(s) ** 0.8) + (b.leve || !Number.isFinite(b.chega) ? 0 : CALCANHAR * esc * (1 - suave(entre(s, 0, 0.35)))); // eased: no snap of the knee off the grass
      return { pos, apoio: -1, voo: s, empurrou: b.leve || !Number.isFinite(b.chega) ? 0 : 1 };
    }
    if (h <= a.sai) {
      // The resting toe bears no weight; the plant foot settles to midstance and stays there.
      if (a.leve) return { pos: a.pos.clone(), apoio: -1, voo: 1, empurrou: 1 };
      // (standing where he started: mid-stance, flat-footed)
      const apoio = !Number.isFinite(a.chega) ? 0.5 : Number.isFinite(a.sai) ? (h - a.chega) / (a.sai - a.chega) : Math.min(0.5, (h - a.chega) / (2 * APOIO * esc));
      // pushing off: the heel comes up as the weight goes over the toes
      const pos = a.pos.clone();
      pos.y = CALCANHAR * esc * suave(entre(apoio, 0.55, 1));
      return { pos, apoio };
    }
  }
  return { pos: lista.at(-1).pos.clone(), apoio: 0.5 };
}

/** The ankle through a stride (rad, + toes down): pushing off the toes, then toes up to land. */
const pontaDaPassada = (f) => (f.apoio >= 0 ? 0.55 * suave(entre(f.apoio, 0.55, 1)) : f.voo != null ? lerp(0.55 * f.empurrou, -0.12, suave(f.voo)) : 0);

/** The run's pose at the hip's travel `h` (m): where the hip and both feet are, and the body. */
function corridaEm(pl, h) {
  const { S, u, L, esc, pes } = pl;
  const E = peEm(pes.E, h, esc);
  const D = peEm(pes.D, h, esc);
  // Lowest over the middle of a stance, highest in the air between steps.
  const desce = Math.max(E.apoio >= 0 ? Math.sin(Math.PI * E.apoio) : 0, D.apoio >= 0 ? Math.sin(Math.PI * D.apoio) : 0);
  const entra = suave(h / (0.35 * esc)); // from standing into the run
  const freia = suave(entre(h, L - 0.6 * esc, L)); // the last stride, slowing into the plant
  const quadril = S.clone().addScaledVector(u, h).addScaledVector(pl.dir, pl.arco(h));
  quadril.y = pl.quadril - esc * entra * (0.05 + 0.025 * desce);
  // Arms against the legs: each one back while its leg is forward.
  const frente = (pe) => pe.pos.clone().sub(quadril).dot(u) / esc;
  return {
    quadril,
    pes: { E: E.pos, D: D.pos },
    passada: { E, D, entra },
    corpo: {
      // the pelvis turns with the legs (the forward leg's hip forward); the chest against it
      gingado: 0.14 * entra * prender(frente(E) - frente(D), -1, 1),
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

/** ms from the plant foot landing by the ball to the strike: the run flows into the kick. */
export const PISA = 120;
// The wind-up's lean back (ARMADO.avanca), taken off the run instead of the hip going back.
const RECUO = 0.06;
const ARMA = 180; // ms before the plant that the leg starts cocking: cocked as the forward swing begins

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
  // the toe-poke (a variant of the laces, jeito.pe): a short stabbing swing, the leg nearly
  // straight and the ankle locked, toes at the ball; a shorter follow-through, a little hop
  bico: {
    armado: { ...ARMADO, inclina: -0.2, bDz: 1.15, coxa: 0.85, joelho: 1.6 },
    golpe: { ...GOLPE, inclina: 0.22, bEx: -0.5, escala: 1.05, avanca: 0.0, baixa: 0.02 },
    depois: { ...DEPOIS_CHUTE, inclina: 0.12, avanca: 0.34, bDx: -0.5 },
    alto: -1.45, solta: -0.45, joelho: 0.2, passo: 0.45, fora: 0.18, pulo: 0.07, gira: 0, abre: 0, ponta: -0.1, olha: 0.26, fimCoxa: 45, fimJoelho: 10,
  },
  // the outside of the foot (a variant of the side-foot): the leg turned in, the toes pointing
  // across him, the body rolled the other way, the follow-through swept across
  fora: {
    armado: { ...ARMADO, inclina: -0.18, rola: -0.05, bDz: 1.2, escala: 0.97, torce: 0.05, coxa: 0.8, joelho: 1.6 },
    golpe: { ...GOLPE, inclina: 0.1, rola: 0.1, bEx: -0.45, bDz: 1.3, escala: 1.02, avanca: 0.1, torce: -0.15, coxa: -1.1, joelho: 0.1 },
    depois: { ...DEPOIS_CHUTE, avanca: 0.32, rola: 0.08, bEz: -0.5, torce: 0.15 },
    alto: -1.3, solta: -0.45, joelho: 0.25, passo: 0.4, fora: -0.05, pulo: 0, gira: -0.18, abre: 0, ponta: 0.35, olha: 0.3, fimCoxa: 52, fimJoelho: 12,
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

/**
 * The free finish's strikes (tipoDaFinalizacao): the penalty's swings, struck at a run: leaning
 * further into the ball, and the follow-through carrying him on a long step past it, not
 * stopping on the spot.
 */
const FINALIZACOES = {
  bomba: {
    ...BATIDAS.peito,
    golpe: { ...BATIDAS.peito.golpe, inclina: 0.4, avanca: 0.2 },
    depois: { ...BATIDAS.peito.depois, inclina: 0.28, avanca: 1.4 },
    passo: 1.3, pulo: 0.2,
  },
  colocada: {
    ...BATIDAS.chapa,
    golpe: { ...BATIDAS.chapa.golpe, inclina: 0.14, avanca: 0.14 },
    depois: { ...BATIDAS.chapa.depois, inclina: 0.12, avanca: 1.0 },
    passo: 1.0, pulo: 0.05,
  },
  bico: {
    ...BATIDAS.bico,
    golpe: { ...BATIDAS.bico.golpe, inclina: 0.3, avanca: 0.12 },
    depois: { ...BATIDAS.bico.depois, inclina: 0.2, avanca: 1.1 },
    passo: 1.1, pulo: 0.12,
  },
};

/**
 * The kicker's pose at `t` (ms) of the kick `tl`, pure: where the hip and the feet go, the body
 * (`c`: lean, roll, the hips' turn, the arms...), the kicking leg's own pose over the IK.
 * animarBatedor samples it a beat late for the chest, the arms and the head (overlap).
 */
function poseDoBatedor(b, t, tl, ef) {
  const { lento, d } = tl;
  const pl = planoCorrida(tl, b);
  const { u, L, esc } = pl;
  const tGolpe = tl.lance ? tl.tGolpe : Infinity;
  // The run's times (planoCorrida). The leg cocks on the last stride. A late result holds the
  // wind-up at its top (dev, 2026-12-02: no standing by the ball).
  const { tIni, tFim, tPrevisto } = pl;
  const estilo = estiloDe(tl, b);
  const jeito = b.jeito ?? {};
  tl.tArmaFixo = tFim - ARMA * lento; // (the keeper's split step goes with it)
  const kCorrida = (tt) => progressoCorrida(entre(tt, tIni, tFim), estilo);

  // The run (and before it, a rock back on the spot to get going).
  const h = L * kCorrida(t);
  const r = corridaEm(pl, h);
  let c = r.corpo;
  const pes = r.pes;
  const pos = r.quadril;
  // past the plant the hip carries on, braking to the strike (the run's last pace, to nothing)
  const xc = entre(t, tFim, tPrevisto);
  pos.addScaledVector(u, pl.carrega * (2 * xc - xc * xc));
  const fixo = (t - tl.t0) / lento; // ms since the kick began, for the idle sway
  if (t < tIni) {
    // Waiting for the whistle: breathing, the weight drifting foot to foot, never a statue.
    const m = Math.sin(Math.PI * suave(entre(t, tIni - tl.antecipa, tIni)));
    const vivo = ef * (1 - suave(entre(t, tIni - tl.antecipa - 200 * lento, tIni - tl.antecipa))); // gone before the rock
    pos.addScaledVector(u, -0.07 * esc * m);
    c = { ...c, inclina: -0.15 * m + vivo * 0.025 * Math.sin(fixo / 520), rola: vivo * 0.03 * Math.sin(fixo / 900 + 1), baixa: 0.04 * m + vivo * 0.008 * (1 + Math.sin(fixo / 520)), bEx: 0.5 * m, bDx: 0.5 * m };
    if (estilo?.peito) {
      // chest out, arms off the body, a slow deep breath that lifts him (gone before the rock)
      const w = suave(1 - entre(t, tIni - tl.antecipa - 250 * lento, tIni - tl.antecipa));
      const ar = 0.5 + 0.5 * Math.sin(fixo / 700);
      c = { ...c, inclina: c.inclina - 0.14 * w, bEz: -0.12 - 0.22 * w, bDz: 0.12 + 0.22 * w, escala: 1 + ef * 0.035 * ar * w, baixa: c.baixa - 0.01 * ar * w };
    }
  }
  // His own run: leaning into it more or less, arms pumping more or less.
  const entra = suave(entre(t, tIni, tIni + 250 * lento)) * (1 - suave(entre(t, tFim - 150 * lento, tFim)));
  const bracos = (jeito.bracos ?? 1) * (estilo?.bracos ?? 1);
  c.inclina += ((jeito.inclina ?? 0) + (estilo?.inclina ?? 0)) * entra;
  c.baixa += (estilo?.baixa ?? 0) * entra;
  c.bEx *= 1 + (bracos - 1) * entra;
  c.bDx *= 1 + (bracos - 1) * entra;
  const olha = t >= tIni && t <= tFim ? olhando(estilo, entre(t, tIni, tFim)) : 0;
  if (estilo?.pulo) {
    // The hop: over that part of the run both feet leave the grass, the hip up on an arc,
    // landing on the plant foot into the strike (dev: the hop goes with the kick).
    const [h0, h1] = estilo.pulo.h;
    const sobe = estilo.pulo.alto * esc * Math.sin(Math.PI * entre(h, h0 * L, h1 * L));
    pos.y += sobe;
    pes.E.y += 0.9 * sobe;
    pes.D.y += 0.9 * sobe;
    c.bEz -= 1.4 * sobe; // the arms lift out with him
    c.bDz += 1.4 * sobe;
  }
  if (t > tFim) {
    const parado = { ...PARADINHA, rola: 0.04 * Math.sin((t - tFim) / lento / 110) };
    c = mistura(c, parado, suave(entre(t, tFim, tFim + 260 * lento)));
  }
  // Landing on the plant foot: the knee gives and springs back (the run's weight, not a stop).
  // (short: it ends as the leg comes through, or the lower hip drives the boot into the grass)
  const pousa = Math.sin(Math.PI * entre(t, tFim - 60 * lento, tFim + 100 * lento));
  c.baixa += ef * (estilo?.pulo ? 0.11 : 0.075) * pousa;
  c.inclina += 0.12 * pousa;
  // The strike, once the shot is known (live, only a moment before it: its wind-up blends in).
  // (two sets: the penalty's, with his own foot within the server's strike; the free finish's)
  const livre = tl.conjunto === "livre";
  const tipo = livre ? tipoDaFinalizacao(tl.lance?.chute, tl.limpo) : tipoDeBatida(tl.lance?.chute);
  const B = livre ? FINALIZACOES[tipo] : BATIDAS[jeito.pe?.[tipo] ?? tipo];
  const wTipo = !tl.lance ? 0 : tl.tTipo == null ? 1 : suave(entre(t, tl.tTipo, tl.tTipo + 120 * lento));
  const armado0 = mistura(ARMADO, B.armado, wTipo);
  const tArma = tl.tArmaFixo ?? Infinity;
  // The forward swing takes ~100 ms (dev's motion review: it was a 30 ms pop): the thigh leads
  // with the knee still bent, the knee whips straight only in the last 40 ms. Live the strike's
  // time comes only 50 ms before it, so the swing aims at the expected strike: no later than
  // tPrevisto, and while the result is late, 50 ms from now (the thigh holds mid-swing for the
  // network's delay; when it comes, the strike is exactly that, so nothing jumps).
  // (a moment before the result came is drawn as it was then, result unknown: the chest's and
  // arms' look back in time must not change once it arrives)
  const sabido = tl.lance && (tl.tTipo == null || t >= tl.tTipo);
  const tAlvo = sabido ? tGolpe : Math.max(tPrevisto, t + 50 * lento);
  const golpe0 = tAlvo - 100 * lento;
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
    // (both windows put the same pose on the ball at tGolpe as before: the thigh's twice as long
    // on each side, the knee's the same 40 ms before it)
    // (a late result's strike blends in from the laces' swing already going, never a snap)
    const P0 = BATIDAS.peito;
    const s = entre(tk, golpe0, tAlvo + 2 * lerp(P0.fimCoxa, B.fimCoxa, wTipo) * lento);
    const sj = suave(entre(tk, tAlvo - 40 * lento, tAlvo + lerp(P0.fimJoelho, B.fimJoelho, wTipo) * lento));
    const G = mistura(P0.golpe, B.golpe, wTipo);
    // turned out only once the knee is nearly straight: turned bent, the shins would cross
    gira = B.gira * wTipo * suave(entre(sj, 0.4, 1));
    c = mistura(c, G, s);
    perna = { coxa: lerp(armado0.coxa * wArma, G.coxa, s), joelho: lerp(armado0.joelho * wArma, G.joelho, sj), w: 1 };
    const f = entre(tk, tGolpe + 70 * lento, tGolpe + 650 * lento);
    if (f > 0) {
      // Follow-through: the leg rises on past the ball (the chip slower, a scoop), comes down a
      // step ahead; the body carries on with a skip on the standing foot.
      c = mistura(c, B.depois, saiRapido(f));
      c.escala = lerp(G.escala, 1, saiRapido(entre(f, 0, 0.35)));
      const sobe = B.macio ? suave(f / 0.3) : saiRapido(f / 0.15);
      // (and down again over ~250 ms, a recovery step ahead, not dropped: dev's motion review)
      perna.coxa = f < (B.macio ? 0.3 : 0.15) ? lerp(G.coxa, B.alto, sobe) : lerp(B.alto, B.solta, suave((f - (B.macio ? 0.3 : 0.15)) / 0.45));
      perna.joelho = lerp(G.joelho, B.joelho, suave(entre(f, 0.1, 0.4)));
      perna.w = 1 - suave(entre(f, 0.3, 0.72));
      gira *= 1 - suave(entre(f, 0.45, 0.8)); // the chapa's foot comes down still turned out
      const ahead = pes.D.clone().addScaledVector(d, B.passo * esc).addScaledVector(new THREE.Vector3(-d.z, 0, d.x), B.fora * esc);
      ahead.y = 0.25 * esc * (1 - suave(entre(f, 0.25, 0.72)));
      pes.E = ahead;
      const hf = entre(f, 0.08, 0.42);
      pulo = ef * B.pulo * esc * Math.sin(Math.PI * hf);
      pes.D.addScaledVector(d, (B.pulo ? 0.22 : 0.08) * esc * suave(hf));
      pes.D.y = pulo;
      // landing the skip: a small squash
      c.escala -= ef * (B.pulo ? 0.03 : 0.01) * Math.sin(Math.PI * entre(f, 0.38, 0.6));
      // standing after it, the trunk settles on a damped spring, then the weight shifts from
      // foot to foot instead of freezing
      const dm = (tk - tGolpe - 0.42 * 580 * lento) / lento;
      if (dm > 0) c.inclina += ef * 0.07 * Math.exp(-dm / 170) * Math.sin(dm / 55);
      c.rola += ef * 0.035 * Math.sin((tk - tGolpe) / lento / 240) * suave(entre(f, 0.7, 1));
    }
  }
  if (!ef) c.escala = 1;
  return { c, pes, pos, perna, gira, pulo, olha, wArma, wTipo, B, tk, tGolpe, r, pl, h, kCorrida };
}

// The overlap (dev, 2026-12-02: in-between states, less robotic): the pelvis and legs move now;
// the chest, the arms and the head a beat behind, so the body bends through every change.
const ATRASO = { peito: 35, bracos: 70 };

// ---- how a kick ends for the keeper (bola-3d.js plays the ball, poseGoleiro his reaction) ----
// Drawn from where the ball arrived: the same in both browsers, no randomness of its own.
const sorteio = (c) => ((((Math.sin(c.x * 12.9898 + c.y * 78.233) * 43758.5453) % 1) + 1) % 1);
export const ALCANCE = 2.4; // m to each side the keeper's dive reaches, gloves out

/**
 * A save he holds on to (catches, does not parry): the ball came at him, within a body's width
 * of where he stands and below the bar's reach. The ball then rides his gloves to the ground.
 */
function encaixa(lance, plano) {
  const c = plano.chegada;
  return lance.resultado === "defesa" && Math.abs(c.x) < 1.3 && c.y < 1.7;
}

/**
 * A howler (frango): a goal he went the right way for and could reach, about one in two of them.
 * He gets his gloves on it and it still goes in.
 */
function frango(lance, plano) {
  if (lance.resultado !== "gol") return false;
  const lado = lance.defesa?.lado;
  const s = lado === "esquerda" ? -1 : lado === "direita" ? 1 : 0;
  const c = plano.chegada;
  return s !== 0 && Math.sign(c.x) === s && Math.abs(c.x) <= ALCANCE + 0.2 && c.y <= 2.0 && sorteio(c) < 0.5;
}

/** The kicker `b` at `t` (ms) of the kick's timeline `tl`. */
export function animarBatedor(b, t, tl, { calmo = false } = {}) {
  const p = b.partes;
  const { lento, d } = tl;
  const ef = calmo ? 0 : 1;
  descansar(b);
  const A = poseDoBatedor(b, t, tl, ef);
  const cP = ef ? poseDoBatedor(b, t - ATRASO.peito * lento, tl, ef).c : A.c;
  const cB = ef ? poseDoBatedor(b, t - ATRASO.bracos * lento, tl, ef).c : A.c;
  const { c, pes, pos, perna, gira, pulo, olha, wArma, wTipo, B, tk, tGolpe } = A;
  const { esc, L } = A.pl;

  pos.addScaledVector(d, (c.avanca + RECUO * wArma) * esc);
  pos.y -= c.baixa * esc;
  if (pulo) pos.y += pulo;
  // weight on the plant: the hips give a little as the standing foot takes him, then come back
  if (ef) pos.y -= 0.03 * esc * Math.sin(Math.PI * prender((tk - (tGolpe - PISA * lento)) / (220 * lento), 0, 1));
  b.grupo.position.copy(pos);
  // Facing the goal the whole way (dev, 2026-11-27: no turn on the last stride); the run comes
  // in on the slight diagonal from where he stands.
  b.grupo.rotation.set(0, Math.atan2(d.x, d.z), 0);
  // The pelvis takes half the lean, all the hips' turn and the roll; the chest the rest of the
  // lean a beat late, and turns against the pelvis on the run (the shoulders against the hips).
  p.corpo.rotation.set(0.5 * c.inclina, c.torce + c.gingado, c.rola);
  p.corpo.scale.set(1 / Math.sqrt(c.escala), c.escala, 1 / Math.sqrt(c.escala));
  // (chest's own turn = where it should face, less where the pelvis already turned it)
  p.peito.rotation.set(cP.inclina - 0.5 * c.inclina, -0.8 * cP.gingado + 0.65 * cP.torce - (c.torce + c.gingado), cP.rola - c.rola);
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
    // (the swing's angles are the leg's against the whole trunk's lean: the pelvis now takes only
    // half of it, so the other half goes on the thigh, the boot on the same arc through the ball)
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, perna.coxa + 0.5 * c.inclina, perna.w);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, perna.joelho, perna.w);
    p.pernaE.rotation.y = -gira; // toes out to his right (-x)
    p.pernaE.rotation.z -= B.abre * gira; // and the hip opened out, clear of the standing leg
  }
  // Boots flat on the grass, but rolling through each stride (off the toes, toes up to land);
  // the kicking one follows the shin as the leg swings, its toes pointed for the laces or up
  // under a chip.
  const rola = (lado) => A.r.passada.entra * pontaDaPassada(A.r.passada[lado]);
  nivelarPe(b, "E", 1 - (perna?.w ?? 0), rola("E"));
  if (perna) p.tornozeloE.rotation.x += B.ponta * perna.w * wTipo;
  nivelarPe(b, "D", 1, rola("D"));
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
    if (lado === "E" && Math.abs(gira) > 0.05) {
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
  // The arms a beat behind the body (they swing from the shoulders, they are not bolted on).
  p.bracoE.rotation.set(cB.bEx, 0, cB.bEz);
  p.bracoD.rotation.set(cB.bDx, 0, cB.bDz);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = cB.cot;
  // The head stays on the ball through the strike, keeping its eyes level against the chest's
  // lean; the hair bobs a beat behind the body.
  const olhar = (B.macio ? 1100 : 600) * lento; // the chip flies longer
  const olhaBola = t >= tGolpe ? 1 - suave(entre(tk, tGolpe + olhar - 400 * lento, tGolpe + olhar)) : 1;
  // (the chip's eyes go up with the ball; up at the keeper when his run says so)
  p.cabeca.rotation.x = lerp(0.28 * wArma, B.olha, t >= tGolpe ? suave(entre(tk, tGolpe, tGolpe + 250 * lento)) : 0) * olhaBola - 0.3 * olha - 0.45 * ef * (p.peito.rotation.x + 0.5 * c.inclina - c.inclina);
  if (ef) {
    const atras = corridaEm(A.pl, Math.max(0, L * A.kCorrida(t - 45 * lento)));
    balancarCabelo(b, (atras.quadril.y - A.r.quadril.y) / esc);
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
  // His own wait (visual-jogador.js jeito): swaying side to side, bouncing on his toes, or set
  // still and low; at his own pace. Two waves out of step, so it never ticks like a metronome.
  const jg = g.jeito ?? {};
  const ritmo = jg.ritmo ?? 1;
  const fase = jg.fase ?? 0;
  const onda = (f) => 0.75 * Math.sin((rel / f) * ritmo + fase) + 0.25 * Math.sin((rel / (f * 0.41)) * ritmo + 2.3 * fase);
  // ...which eases in from the still stance he held while the kick was chosen (dev, 2026-12-03:
  // it began mid-swing, a jump)
  const entra = suave(entre(rel, 0, 450));
  const livre = (1 - agacha) * entra;
  const s = onda(140) * livre;
  const lado = { balanca: 0.2, quica: 0.05, firme: 0.02 }[jg.espera] ?? 0.04;
  const quica = jg.espera === "quica" ? ef * livre * Math.abs(Math.sin((rel / 95) * ritmo + fase)) : 0;
  // (all of it gives way to the crouch as the kicker winds up: the dive starts from one stance)
  const baixo = jg.espera === "firme" ? livre : 0;
  const vai = onda(jg.espera ? 190 : 260) * livre; // -1..1: where his weight is (+: on his left, D); ~1.2 s side to side
  prontoGoleiro(g, s, 1 + ((jg.bracos ?? 1) - 1) * livre);
  const estende = ef * Math.sin(Math.PI * sp);
  p.pernaE.rotation.x = p.pernaD.rotation.x = -0.35 - 0.2 * agacha + 0.2 * estende - 0.3 * baixo;
  p.joelhoE.rotation.x = p.joelhoD.rotation.x = 0.6 + 0.35 * agacha - 0.35 * estende + 0.55 * baixo;
  // the weight on one leg: that knee gives a little, the other straightens
  p.joelhoD.rotation.x += 0.12 * vai * (lado / 0.2);
  p.joelhoE.rotation.x -= 0.12 * vai * (lado / 0.2);
  p.corpo.rotation.x = 0.15 + 0.12 * agacha + 0.18 * baixo;
  p.corpo.rotation.z = -0.06 * vai * (lado / 0.2);
  p.bracoE.rotation.z -= 0.15 * agacha;
  p.bracoD.rotation.z += 0.15 * agacha;
  g.grupo.position.copy(H0);
  g.grupo.position.y += -Math.abs(s) * 0.025 - 0.06 * agacha + 0.07 * estende - 0.13 * baixo + 0.07 * quica;
  g.grupo.position.x += vai * lado;
  // flat-footed while the hop is low; on the toes at its top (and through his bounces)
  for (const l of ["E", "D"]) nivelarPe(g, l, 1 - 0.6 * Math.max(estende, quica));
  acimaDoChao(g);
  return agacha;
}

/**
 * The keeper `g` at `t` (ms): his stance until the strike, then the dive to `tl.alvoGoleiro` on
 * `tl.mergulho`. `bolaEm`: where the ball was kicked from (he faces it); `seguir(k, T)`: the
 * keeper's camera following the dive, if any.
 */
function poseGoleiro(g, t, tl, { calmo = false, bolaEm, seguir = null } = {}) {
  const p = g.partes;
  const { lento } = tl;
  const ef = calmo ? 0 : 1;
  const H0 = new THREE.Vector3(0, GOLEIRO_QUADRIL, 0.35);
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
  // ball arrives (mergulho-3d.js), the fall, the landing.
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
  // In the middle, a ball at his chest (the cavadinha's) is caught against it, on his feet:
  // no leap, no dip; only over his head do the arms go up (dev, 2026-12-04: the ball met
  // the raised gloves a metre above where it came, and looked like it never touched him).
  const peito = fica && alto > 0.35 && alto <= 0.95;
  if (peito) QA.y = H1.y;
  // A gravity arc: the peak is the touch, then straight down, onto his side (or his feet,
  // jumping in the middle), and the landing.
  const yChao = fica ? H1.y : 0.3;
  const chao = chegaAoChao(m, H1.y, QA.y, yChao);
  tl.pouso = fica ? null : chao; // the landing (keeper clock), for the scene's dust (juice-3d.js)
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
    if (peito) alvo = { x: -1.3, z: fora * -0.12, c: -0.55 }; // forward and in: the hands meet in front
    else if (fica) alvo = alto > 0.35 ? { x: -0.25, z: fora * 2.75, c: -0.1 } : { x: -1.35, z: fora * 0.35, c: -0.3 };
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
    if (peito) alvo = { x: -0.4, z: fora * 0.2, j: 0.55 }; // set on his feet, knees soft
    else if (fica) alvo = mistura({ x: -1.3, z: fora * 0.4, j: 2.1 }, { x: -0.45, z: fora * 0.15, j: 0.6 }, prender(alto * 2.5, 0, 1));
    else if (fora === lider) alvo = { x: 0.25, z: fora * 0.12, j: 0.08 };
    else alvo = { x: lerp(-0.2, -0.7, alto), z: fora * 0.05, j: lerp(0.55, 1.1, alto) };
    const solto = { x: 0.1, z: fora * 0.1, j: 0.35 };
    // the load before takeoff bends the knees with the hip's dip (not a plank tipping over on
    // its feet), then the pushing leg drives straight as he flies (dev's motion review)
    const carga = kc * (1 - k);
    const x0 = -0.35 - 0.2 * agacha - 0.35 * carga;
    const j0 = 0.6 + 0.35 * agacha + 0.6 * carga;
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
  // After the landing he reacts to how it went: a catch hugs the ball to his chest, a parried
  // ball turns his head after it, a goal drops his head, a howler puts his hands on his head.
  // Eased in a beat after he lands, on the kick's clock (the same in both browsers).
  const reage = ef * suave(entre(t, chao + 250 * lento, chao + 750 * lento));
  if (reage > 0) {
    const res = tl.lance.resultado;
    const howler = res === "gol" && tl.voo && frango(tl.lance, tl.voo);
    for (const [ombro, cot, fora] of [[p.bracoE, p.cotoveloE, -1], [p.bracoD, p.cotoveloD, 1]]) {
      const alvo = tl.encaixe ? { x: -1.0, z: fora * -0.25, c: -1.7 } : howler ? { x: -2.6, z: fora * 0.5, c: -2.0 } : null;
      if (!alvo) continue;
      ombro.rotation.x = lerp(ombro.rotation.x, alvo.x, reage);
      ombro.rotation.z = lerp(ombro.rotation.z, alvo.z, reage);
      cot.rotation.x = lerp(cot.rotation.x, alvo.c, reage);
    }
    if (res === "gol" && !howler) p.cabeca.rotation.x += 0.45 * reage;
    if (res === "defesa" && !tl.encaixe) p.cabeca.rotation.y += lider * 0.6 * reage;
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

/**
 * The keeper `g` at `t` (ms): his stance until the strike, then the dive (poseGoleiro), with the
 * chest a beat behind the pelvis (dev, 2026-12-02: the overlap): taking off it trails, in the
 * air the body bends through the waist, landing it settles after the hips. `calmo`: no lag.
 */
export function animarGoleiro(g, t, tl, opcoes = {}) {
  if (opcoes.calmo) return poseGoleiro(g, t, tl, opcoes);
  poseGoleiro(g, t - ATRASO_PEITO * tl.lento, tl, { ...opcoes, seguir: null });
  const antes = troncoDe(g);
  poseGoleiro(g, t, tl, opcoes);
  atrasarPeito(g, antes);
}

/** ms the chest trails the pelvis (animarGoleiro, and the Garrincha's men in garrincha-cena.js). */
export const ATRASO_PEITO = 45;

/** How `j`'s pelvis is turned in the world (rad: its own turn plus the whole body's). */
export const troncoDe = (j) => ["x", "y", "z"].map((e) => j.partes.corpo.rotation[e] + j.grupo.rotation[e]);

/**
 * The chest a beat behind the pelvis: half the turn the pelvis made since it was `antes`
 * (troncoDe, ATRASO_PEITO ms ago) held back in the chest (at most ~17°), the head keeping its
 * eyes nearer level. Call it after the pose (descansar resets the chest).
 */
export function atrasarPeito(j, antes) {
  const agora = troncoDe(j);
  const atras = (e) => prender(0.5 * (antes[e] - agora[e]), -0.3, 0.3);
  j.partes.peito.rotation.set(atras(0), atras(1), atras(2));
  j.partes.cabeca.rotation.z -= 0.5 * atras(2);
  acimaDoChao(j);
}

/** The keeper standing at ease in his ready stance; `s` sways it, `abre` spreads the arms. */
export function prontoGoleiro(g, s, abre = 1) {
  const p = g.partes;
  descansar(g);
  p.corpo.rotation.x = 0.15;
  p.pernaE.rotation.set(-0.35, 0, -0.25);
  p.pernaD.rotation.set(-0.35, 0, 0.25);
  p.joelhoE.rotation.x = 0.6;
  p.joelhoD.rotation.x = 0.6;
  p.bracoE.rotation.set(-0.3, 0, (-0.9 - s * 0.08) * abre);
  p.bracoD.rotation.set(-0.3, 0, (0.9 + s * 0.08) * abre);
  p.cotoveloE.rotation.x = -0.5;
  p.cotoveloD.rotation.x = -0.5;
}

export { acimaDoChao, emEntra, encaixa, entre, frango, sorteio, lerp, prender, saiRapido, suave };
