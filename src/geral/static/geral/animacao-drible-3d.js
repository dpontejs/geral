// Garrincha: the dribble's motion, in the cartoon style of the shared players (animacao-3d.js):
// the run with the ball, waiting with it under the sole, the cut to each side and the nutmeg,
// the tackle on each side (a slide), the defender on his feet, the ball won and the attacker
// tumbling. Pure functions of the clock (no random, no frame dt), so both browsers in a match
// draw the same frame; `calmo` (prefers-reduced-motion) keeps the motion and drops the extras:
// squash and stretch, bounces, overshoots, the tumble's roll.
//
// The choreography (where everyone and the ball are) is plain {x, z} maths, no Three.js, so node
// can test it (tests/test_garrincha_drible_js.py). World: metres, the goal line on z = 0, the
// attacker runs towards -z. Sides are the attacker's, as the rules say: "esquerda" is world -x.
import { descansar } from "./boneco-3d.js";
import { entre, lerp, saiRapido, suave } from "./animacao-3d.js";

export const DRIBLE_MS = 2500; // a duel on screen (sala.py DRIBLE)
export const CHEGADA_MS = 1300; // the run from the last duel (or midfield) to the next man
export const ARRUMAR_MS = 1300; // the last touches setting the ball for the shot

/**
 * When the choice's buttons come up in phase `fase` that began at `inicio` (ms): once the run
 * to the man (or the setting of the ball) is over and the camera has settled (dev, 2026-12-02:
 * never over the animation). The deadline itself does not move.
 */
/**
 * How far the ball follows its own path instead of the attacker's foot at `t` (0-1): it leaves
 * the foot over 150 ms up to `de` and comes back over 150 ms from `ate`.
 */
export function pesoBolaSolta(t, { de, ate }) {
  // (a stolen ball is never handed back: `ate` is Infinity, and Infinity - Infinity is NaN)
  const devolve = Number.isFinite(ate) ? suave(entre(t, ate, ate + 150)) : 0;
  return suave(entre(t, de - 150, de)) * (1 - devolve);
}

export function quandoPedir(fase, inicio) {
  if (fase === "duelo") return inicio + CHEGADA_MS + 200;
  if (fase === "chute") return inicio + ARRUMAR_MS + 300;
  return inicio;
}
export const PASSADA = 0.95; // m per step at full speed
export const INICIO = { x: 0, z: 37 }; // where a possession starts (the stadium hides midfield)
export const ZAGUEIROS = [
  { x: 0, z: 31 },
  { x: 0, z: 22 },
];
export const MARCA_CHUTE = 16; // z of the ball for the shot (regras.py COBERTURA is for a ball 16 m out)
export const ESPERA = 3.2; // m in front of the man where the attacker waits with the ball
const CONTATO = 1.0; // ms into the duel (×1000) when the feet meet
const LADO = { esquerda: -1, direita: 1 };

export const LETREIROS_DUELO = { rouba: "ROUBOU", apertado: "PASSOU", limpo: "DRIBLOU", estilo: "CANETA!" };

// The feint (dev, 2026-12-02: the "Finta" button; the rule's "caneta" underneath): which one
// is played is drawn per duel, the same in both browsers. It only changes the animation.
export const FINTAS = ["caneta", "chapeu", "lambreta"];
export const LETREIROS_FINTA = { caneta: "CANETA!", chapeu: "CHAPÉU!", lambreta: "LAMBRETA!" };

/** The feint of duel `i` of possession `chave` (FNV-1a of the two). */
export function fintaDo(chave, i) {
  let h = 0x811c9dc5;
  for (const c of `${chave}#finta#${i}`) h = Math.imul(h ^ c.charCodeAt(0), 0x01000193) >>> 0;
  return FINTAS[h % FINTAS.length];
}

/** The ball's height over a flick: from the ground at `de` up to `alto` and down at `ate` (ms). */
const arco = (de, ate, alto, y0 = 0.11, y1 = 0.11) => (t) => {
  if (t <= de || t >= ate) return t <= de ? y0 : y1;
  const u = (t - de) / (ate - de);
  // a parabola through y0, the top `alto`, y1
  const c = alto - (y0 + y1) / 2;
  return y0 + (y1 - y0) * u + 4 * c * u * (1 - u);
};

// ---- paths -----------------------------------------------------------------------------------

/**
 * A path through keys [{t, x, z}] (t in ms, increasing): cubic Hermite, still at both ends and
 * smooth through the middle keys. Returns (t) => {x, z}, held at the ends.
 */
export function trajeto(chaves) {
  const n = chaves.length;
  const tang = chaves.map((c, i) => {
    if (i === 0 || i === n - 1 || c.parado) return { x: 0, z: 0 };
    const a = chaves[i - 1];
    const b = chaves[i + 1];
    const dt = b.t - a.t;
    return { x: (b.x - a.x) / dt, z: (b.z - a.z) / dt };
  });
  return (t) => {
    if (t <= chaves[0].t) return { x: chaves[0].x, z: chaves[0].z };
    if (t >= chaves[n - 1].t) return { x: chaves[n - 1].x, z: chaves[n - 1].z };
    let i = 0;
    while (t > chaves[i + 1].t) i++;
    const a = chaves[i];
    const b = chaves[i + 1];
    const h = b.t - a.t;
    const s = (t - a.t) / h;
    const s2 = s * s;
    const s3 = s2 * s;
    const [h00, h10, h01, h11] = [2 * s3 - 3 * s2 + 1, s3 - 2 * s2 + s, -2 * s3 + 3 * s2, s3 - s2];
    return {
      x: h00 * a.x + h10 * h * tang[i].x + h01 * b.x + h11 * h * tang[i + 1].x,
      z: h00 * a.z + h10 * h * tang[i].z + h01 * b.z + h11 * h * tang[i + 1].z,
    };
  };
}

/** Metres travelled along `f` from `t0` to `t` (sampled, so the same in every browser). */
export function percorrido(f, t0, t, passo = 40) {
  let d = 0;
  let a = f(t0);
  for (let u = t0 + passo; u < t + passo; u += passo) {
    const b = f(Math.min(u, t));
    d += Math.hypot(b.x - a.x, b.z - a.z);
    a = b;
  }
  return d;
}

/** Speed (m/s) and heading (yaw, 0 = facing +z) of `f` at `t`. */
export function rumo(f, t, yawParado = Math.PI) {
  const a = f(t - 60);
  const b = f(t + 60);
  const v = Math.hypot(b.x - a.x, b.z - a.z) / 0.12;
  return { v, yaw: v < 0.3 ? yawParado : Math.atan2(b.x - a.x, b.z - a.z) };
}

/** Where the attacker waits in front of man `i`, coming from `de`. */
export function espera(i, de) {
  const z = ZAGUEIROS[i];
  return { x: lerp(de.x, z.x, 0.5), z: z.z + ESPERA };
}

/** The run to the next man: from `de` (midfield or the last duel's end) to his waiting spot. */
export function planoChegada(i, de) {
  const w = espera(i, de);
  const meio = { t: CHEGADA_MS * 0.55, x: lerp(de.x, w.x, 0.6), z: lerp(de.z, w.z, 0.62) };
  return { atacante: trajeto([{ t: 0, ...de }, meio, { t: CHEGADA_MS, ...w }]), fim: w };
}

/**
 * One duel: the attacker from his waiting spot `de` against man `i`, with its `passagem`.
 * Returns {atacante, bola, zagueiro: paths (t ms from the duel's start), quedas: {atacante,
 * zagueiro: when each goes down, if he does}, fim: the attacker's spot at the end, bolaSolta:
 * the ball is not at the attacker's feet from that time on}.
 */
export function planoDuelo(i, de, { drible, bote, passagem }, finta = "caneta") {
  const zg = ZAGUEIROS[i];
  const s = LADO[drible] ?? 0; // the cut's side (0: the nutmeg)
  const sb = LADO[bote] ?? 0; // the tackle's side (0: on his feet)
  const C = CONTATO * 1000;
  const perto = { t: 650, x: lerp(de.x, zg.x, 0.6), z: zg.z + 1.5 };
  const a = [{ t: 0, ...de }, perto];
  const z = [{ t: 0, ...zg }];
  let bola = null;
  const quedas = {};
  const botes = {}; // when a man lunges on his feet (garrincha-cena.js: boteEmPe)
  let fim;
  let bolaSolta = null;
  let alturaBola = null; // a flick's ball off the ground (chapéu, lambreta): t -> y
  let toque = null; // when the flick leaves the foot
  let matar = null; // the defender chesting the flick down: {de, ate}
  const pegaBola = 1400;
  const levanta = s === 0 && finta !== "caneta";
  if (passagem === "limpo" || passagem === "apertado") {
    const largo = passagem === "limpo" ? 1.35 : 0.95;
    a.push({ t: C + 150, x: zg.x + s * largo, z: zg.z });
    fim = { x: zg.x + s * (largo - 0.3), z: zg.z - (passagem === "limpo" ? 2.8 : 2.2) };
    a.push({ t: 2100, ...fim }, { t: DRIBLE_MS, ...fim });
    if (passagem === "limpo") {
      // the slide into the empty side, then back up
      z.push({ t: 700, ...zg }, { t: C + 150, x: zg.x + sb * 1.4, z: zg.z + 0.35, parado: true }, { t: DRIBLE_MS, x: zg.x + sb * 1.4, z: zg.z + 0.35 });
      quedas.zagueiro = 700;
    } else {
      // on his feet, shuffling into the cut: shoulder to shoulder
      z.push({ t: 600, ...zg }, { t: C + 100, x: zg.x + s * 0.55, z: zg.z }, { t: DRIBLE_MS, x: zg.x + s * 0.45, z: zg.z - 0.4 });
    }
  } else if (passagem === "estilo" && levanta) {
    // the chapéu or the lambreta over a man who committed (lunging on his feet, as for the
    // nutmeg): the ball up over his head, the attacker round him, collecting it behind
    const volta = sb === 0 ? 1 : -sb;
    a.push({ t: C + 150, x: zg.x + volta * 1.0, z: zg.z + 0.1 });
    fim = { x: zg.x + volta * 0.25, z: zg.z - 2.6 };
    a.push({ t: 2050, ...fim }, { t: DRIBLE_MS, ...fim });
    const bote = { x: zg.x + sb * 0.45, z: zg.z + 0.3 };
    z.push({ t: 700, ...zg }, { t: 875, ...bote, parado: true }, { t: 1100, ...bote, parado: true }, { t: 1400, x: bote.x - sb * 0.15, z: bote.z - 0.25 }, { t: DRIBLE_MS, x: bote.x - sb * 0.15, z: bote.z - 0.3 });
    botes.zagueiro = 700;
    toque = finta === "lambreta" ? C - 260 : C - 200;
    // the lambreta's ball is rolled up behind him first: it leaves from his heel
    const pe = finta === "lambreta" ? { t: toque, x: perto.x, z: perto.z + 0.35 } : { t: toque, x: lerp(de.x, zg.x, 0.7), z: zg.z + 1.15 };
    const cai = { t: 1500, x: zg.x - volta * 0.1, z: zg.z - 1.5 };
    bola = trajeto([{ t: 0, ...de }, { t: pe.t - 150, x: lerp(de.x, pe.x, 0.8), z: pe.z + 0.6 }, pe, cai, { t: 2050, x: fim.x, z: fim.z - 0.4 }, { t: DRIBLE_MS, x: fim.x, z: fim.z - 0.45 }]);
    const sobe = arco(pe.t, cai.t, finta === "lambreta" ? 2.7 : 2.4);
    const quica = arco(cai.t, cai.t + 320, 0.45);
    alturaBola = (t) => (t < cai.t ? sobe(t) : quica(t));
    bolaSolta = { de: pe.t, ate: 2050 };
  } else if (passagem === "estilo") {
    // the nutmeg past a man who committed: the ball through, the attacker round the other side
    const volta = sb === 0 ? 1 : -sb;
    a.push({ t: C + 150, x: zg.x + volta * 1.0, z: zg.z + 0.1 });
    fim = { x: zg.x + volta * 0.25, z: zg.z - 2.6 };
    a.push({ t: 2050, ...fim }, { t: DRIBLE_MS, ...fim });
    // the tackle on his feet (dev, 2026-12-02: no slide): a lunge to the side, legs wide, and
    // the ball goes through them; he turns to watch it go and comes back up
    const bote = { x: zg.x + sb * 0.45, z: zg.z + 0.3 };
    z.push({ t: 700, ...zg }, { t: 875, ...bote, parado: true }, { t: 1100, ...bote, parado: true }, { t: 1400, x: bote.x - sb * 0.15, z: bote.z - 0.25 }, { t: DRIBLE_MS, x: bote.x - sb * 0.15, z: bote.z - 0.3 });
    botes.zagueiro = 700;
    const pe = { t: C - 180, x: zg.x + sb * 0.1, z: zg.z + 1.0 };
    const entrePernas = { t: C + 60, x: bote.x, z: zg.z - 0.1 };
    bola = trajeto([{ t: 0, ...de }, { t: pe.t - 150, x: lerp(de.x, pe.x, 0.8), z: pe.z + 0.6 }, pe, entrePernas, { t: 1500, x: zg.x + sb * 0.2, z: zg.z - 2.0 }, { t: 2050, x: fim.x, z: fim.z - 0.4 }, { t: DRIBLE_MS, x: fim.x, z: fim.z - 0.45 }]);
    bolaSolta = { de: pe.t, ate: 2050 };
  } else {
    // rouba: the attacker loses it
    const ladoRoubo = sb; // the slide knocks the ball back upfield, away from the attacker
    if (sb !== 0) {
      // a tackle on the cut's side: the slide takes ball and man
      // he goes over the slide and lands beyond it, never on top of the man
      a.push({ t: C + 120, x: zg.x + s * 1.55, z: zg.z + 0.2 }, { t: 1700, x: zg.x + s * 2.1, z: zg.z - 1.9, parado: true });
      fim = { x: zg.x + s * 2.1, z: zg.z - 1.9 };
      a.push({ t: DRIBLE_MS, ...fim });
      z.push({ t: 700, ...zg }, { t: C + 150, x: zg.x + sb * 0.95, z: zg.z + 0.6, parado: true }, { t: DRIBLE_MS, x: zg.x + sb * 0.95, z: zg.z + 0.6 });
      quedas.zagueiro = 700;
      quedas.atacante = C + 60;
      const toque = { t: C, x: zg.x + s * 1.05, z: zg.z + 0.55 };
      bola = trajeto([{ t: 0, ...de }, { t: 650, x: perto.x, z: perto.z - 0.5 }, { ...toque, parado: true }, { t: 1700, x: zg.x - ladoRoubo * 0.6, z: zg.z + 2.2 }, { t: DRIBLE_MS, x: zg.x - ladoRoubo * 0.8, z: zg.z + 2.9 }]);
    } else if (levanta) {
      // on his feet against the flick: he stays tall, takes it on his chest, drops it to his
      // feet and goes (dev, 2026-12-02)
      a.push({ t: C + 200, x: zg.x + 0.15, z: zg.z + 0.9, parado: true });
      fim = { x: zg.x + 0.15, z: zg.z + 1.0 };
      a.push({ t: DRIBLE_MS, ...fim });
      z.push({ t: 1350, ...zg, parado: true }, { t: 2100, x: zg.x - 0.6, z: zg.z - 0.8 }, { t: DRIBLE_MS, x: zg.x - 0.7, z: zg.z - 1.0 });
      toque = finta === "lambreta" ? C - 260 : C - 200;
      const pe = finta === "lambreta" ? { t: toque, x: perto.x, z: perto.z + 0.35 } : { t: toque, x: zg.x + 0.05, z: zg.z + 1.15 };
      const peito = { t: 1180, x: zg.x, z: zg.z + 0.22 };
      bola = trajeto([{ t: 0, ...de }, { t: pe.t - 150, x: lerp(de.x, pe.x, 0.8), z: pe.z + 0.7 }, pe, { ...peito, parado: true }, { t: 1400, x: zg.x, z: zg.z + 0.32, parado: true }, { t: 2100, x: zg.x - 0.9, z: zg.z - 1.5 }, { t: DRIBLE_MS, x: zg.x - 1.0, z: zg.z - 1.75 }]);
      const sobe = arco(pe.t, peito.t, 1.75, 0.11, 1.3);
      const desce = arco(peito.t, 1400, 1.35, 1.3, 0.11);
      alturaBola = (t) => (t < peito.t ? sobe(t) : desce(t));
      matar = { de: peito.t - 250, ate: 1450 };
    } else {
      // on his feet against the nutmeg: the legs close, the ball stops on his shins
      a.push({ t: C + 200, x: zg.x + 0.15, z: zg.z + 0.9, parado: true });
      fim = { x: zg.x + 0.15, z: zg.z + 1.0 };
      a.push({ t: DRIBLE_MS, ...fim });
      z.push({ t: 1350, ...zg, parado: true }, { t: 2100, x: zg.x - 0.6, z: zg.z - 0.8 }, { t: DRIBLE_MS, x: zg.x - 0.7, z: zg.z - 1.0 });
      const pe = { t: C - 80, x: zg.x + 0.05, z: zg.z + 0.32 };
      bola = trajeto([{ t: 0, ...de }, { t: pe.t - 150, x: lerp(de.x, pe.x, 0.8), z: pe.z + 0.7 }, { ...pe, parado: true }, { t: 1350, x: pe.x, z: pe.z - 0.05, parado: true }, { t: 2100, x: zg.x - 0.9, z: zg.z - 1.5 }, { t: DRIBLE_MS, x: zg.x - 1.0, z: zg.z - 1.75 }]);
    }
    bolaSolta = { de: C - 80, ate: Infinity };
  }
  if (!z.at(-1) || z.at(-1).t < DRIBLE_MS) z.push({ t: DRIBLE_MS, ...(z.at(-1) ?? zg) });
  const atacante = trajeto(a);
  return { atacante, bola, zagueiro: trajeto(z), quedas, botes, fim, bolaSolta, lados: { s, sb }, pegaBola, finta: s === 0 ? finta : null, alturaBola, toque, matar };
}

/**
 * After the 2nd duel, a free finish (dev, 2026-12-04: no penalty's spot): from `de` he brakes
 * with the ball under control a stride ahead (`pe`), at least 2 m short of `marca`, where he
 * strikes it on the run once both have chosen.
 */
export function planoArrumar(de) {
  const marca = { x: lerp(de.x, 0, 0.45), z: MARCA_CHUTE };
  const d = norm({ x: marca.x - de.x, z: marca.z - de.z });
  const longe = Math.hypot(marca.x - de.x, marca.z - de.z);
  const atras = Math.max(2.6, longe - 0.8); // where he stops, back from the spot
  const parado = { x: marca.x - d.x * atras, z: marca.z - d.z * atras };
  const pe = { x: parado.x + d.x * 0.6, z: parado.z + d.z * 0.6 };
  const atacante = trajeto([{ t: 0, ...de }, { t: ARRUMAR_MS * 0.6, x: lerp(de.x, parado.x, 0.85), z: lerp(de.z, parado.z, 0.85) }, { t: ARRUMAR_MS, ...parado }]);
  const bola = trajeto([{ t: 0, x: de.x + d.x * 0.5, z: de.z + d.z * 0.5 }, { t: ARRUMAR_MS * 0.6, x: lerp(de.x, pe.x, 0.85), z: lerp(de.z, pe.z, 0.85) }, { t: ARRUMAR_MS, ...pe }]);
  return { atacante, bola, marca, parado, pe };
}

const norm = (v) => {
  const n = Math.hypot(v.x, v.z) || 1;
  return { x: v.x / n, z: v.z / n };
};

/**
 * The ball at the attacker's feet while he runs: ahead of him on his heading, out after each
 * touch and back as he catches it (one touch every two steps). `dist` m run, `vel` 0-1.
 */
export function bolaNoPe(dist, vel) {
  const fase = (dist / (2 * PASSADA)) % 1;
  return 0.42 + vel * 0.55 * Math.sin(Math.PI * fase);
}

// ---- poses -----------------------------------------------------------------------------------

/**
 * Running: `dist` m along (the stride's phase), `vel` 0-1 (0: standing). Arms against legs, the
 * knee folding on the way forward, a lean into the run and a bounce off each step.
 * Returns the hip's drop (m) for the caller to apply.
 */
export function correr(j, dist, vel, { calmo = false } = {}) {
  const p = j.partes;
  descansar(j);
  const th = (Math.PI * dist) / PASSADA;
  const A = 0.75 * vel;
  const sE = -A * Math.sin(th);
  p.pernaE.rotation.x = sE;
  p.pernaD.rotation.x = -sE;
  p.joelhoE.rotation.x = 0.15 + 1.15 * vel * Math.max(0, Math.cos(th));
  p.joelhoD.rotation.x = 0.15 + 1.15 * vel * Math.max(0, -Math.cos(th));
  p.bracoE.rotation.set(-sE * 0.9, 0, -0.18);
  p.bracoD.rotation.set(sE * 0.9, 0, 0.18);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = -0.3 - 1.0 * vel;
  p.corpo.rotation.x = 0.2 * vel;
  p.corpo.rotation.z = 0.05 * vel * Math.sin(th);
  const salto = calmo ? 0 : Math.abs(Math.sin(th));
  if (!calmo) {
    const e = 1 + 0.03 * vel * (salto - 0.5);
    p.corpo.scale.set(1 / Math.sqrt(e), e, 1 / Math.sqrt(e));
  }
  return j.grupo.scale.y * (0.03 * vel - 0.045 * vel * salto);
}

/** Waiting with the ball (the choice's seconds): weight rocking side to side, the sole on it. */
export function gingar(j, t, { calmo = false } = {}) {
  const p = j.partes;
  descansar(j);
  const w = Math.sin(t / 430);
  const amp = calmo ? 0.4 : 1;
  p.corpo.rotation.x = 0.16;
  p.corpo.rotation.z = 0.06 * w * amp;
  p.pernaE.rotation.set(-0.25 - 0.18 * Math.max(0, w) * amp, 0, -0.12);
  p.pernaD.rotation.set(-0.05, 0, 0.14);
  p.joelhoE.rotation.x = 0.45;
  p.joelhoD.rotation.x = 0.4;
  p.bracoE.rotation.set(0.1, 0, -0.35 - 0.06 * w * amp);
  p.bracoD.rotation.set(0.1, 0, 0.35 - 0.06 * w * amp);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = -0.6;
  // the ball rolled a little side to side under the right sole (his right is -x of his own)
  return { lado: -0.1 - 0.1 * Math.max(0, w) * amp, frente: 0.42 };
}

/** A defender waiting: low, side on, arms out, a shuffle. Returns his sideways sway (m). */
export function marcar(j, t, { calmo = false } = {}) {
  const p = j.partes;
  descansar(j);
  const w = Math.sin(t / 380);
  p.corpo.rotation.x = 0.32;
  p.pernaE.rotation.set(-0.5, 0, -0.28);
  p.pernaD.rotation.set(-0.5, 0, 0.28);
  p.joelhoE.rotation.x = p.joelhoD.rotation.x = 0.85;
  p.bracoE.rotation.set(-0.2, 0, -0.7);
  p.bracoD.rotation.set(-0.2, 0, 0.7);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = -0.5;
  return { sway: (calmo ? 0.03 : 0.07) * w, baixa: 0.13 * j.grupo.scale.y };
}

/**
 * The cut: a feint the other way, then the lean into side `s` (-1/1), at `k` 0-1 of the move.
 * Laid over the run's pose. `s` = 0 is the nutmeg: a quick poke of the right foot.
 */
export function driblar(j, k, s, { calmo = false } = {}) {
  const p = j.partes;
  const ef = calmo ? 0.5 : 1;
  if (s === 0) {
    const poke = Math.sin(Math.PI * entre(k, 0.25, 0.6));
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, -0.9, poke);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, 0.25, poke);
    p.corpo.rotation.x += 0.12 * poke;
    return;
  }
  const finta = Math.sin(Math.PI * entre(k, 0, 0.35));
  const corte = suave(entre(k, 0.3, 0.65)) * (1 - suave(entre(k, 0.8, 1)));
  // corpo.z > 0 leans to his right; facing the goal, his right is "direita" (s = 1)
  p.corpo.rotation.z += ef * (-s * 0.32 * finta + s * 0.38 * corte);
  p.corpo.rotation.x += 0.1 * corte;
  // the outside of the foot pushes the ball: the leg on the cut's far side swings across
  const perna = s > 0 ? p.pernaD : p.pernaE;
  perna.rotation.z = -s * 0.5 * Math.sin(Math.PI * entre(k, 0.35, 0.7));
  // arms out for balance, the far one high
  p.bracoE.rotation.z = -0.3 - (s < 0 ? 0.2 : 0.7) * corte * ef;
  p.bracoD.rotation.z = 0.3 + (s > 0 ? 0.2 : 0.7) * corte * ef;
}

/**
 * The slide tackle on side `s`: `k` 0-1 into the slide (down onto the hip, the near leg long),
 * `g` 0-1 getting back up. Returns {altura: the hip's height, yaw: the turn to the side}.
 */
export function carrinho(j, k, g, s, { calmo = false } = {}) {
  const p = j.partes;
  descansar(j);
  const kk = calmo ? suave(k) : saiRapido(k);
  const w = kk * (1 - suave(g));
  // sitting back onto one hip (not lying flat: a slide, not a push-up), rolled onto his side
  p.corpo.rotation.x = lerp(0.3, -0.85, w);
  p.corpo.rotation.z = s * 0.35 * w;
  // the leg that reaches: the one on the slide's side, long on the grass; the other folded under
  const longa = s > 0 ? "D" : "E";
  const curta = s > 0 ? "E" : "D";
  const fora = (l) => (l === "D" ? 1 : -1);
  p[`perna${longa}`].rotation.set(lerp(-0.4, -0.62, w), 0, fora(longa) * lerp(0.2, 0.1, w));
  p[`joelho${longa}`].rotation.x = lerp(0.8, 0.05, w);
  p[`perna${curta}`].rotation.set(lerp(-0.4, -0.15, w), 0, fora(curta) * lerp(0.2, 0.35, w));
  p[`joelho${curta}`].rotation.x = lerp(0.8, 1.7, w);
  // one hand down behind on the grass, the other up for balance
  p[`braco${curta}`].rotation.set(lerp(-0.2, 1.35, w), 0, fora(curta) * lerp(0.6, 0.5, w));
  p[`braco${longa}`].rotation.set(lerp(-0.2, -1.1, w), 0, fora(longa) * lerp(0.6, 0.9, w));
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = lerp(-0.5, -0.3, w);
  p.cabeca.rotation.x = 0.35 * w; // eyes on the ball
  // the thump on the grass: a squash as the hip lands
  if (!calmo) {
    const bate = Math.sin(Math.PI * entre(k, 0.45, 0.8)) * (1 - g);
    const e = 1 - 0.1 * bate;
    p.corpo.scale.set(1 / Math.sqrt(e), e, 1 / Math.sqrt(e));
  }
  return { altura: lerp(j.quadril - 0.12 * j.grupo.scale.y, 0.3, w), yaw: s * 1.15 * w };
}

/**
 * The tackle on his feet on side `s` (the nutmeg's victim): a side lunge (dev's motion review:
 * not a slide). `k` 0-1 into it: the near leg steps out wide and bends, the far one stays long,
 * the hips drop, the trunk leans in a little; the feet wide apart leave the gap the ball goes
 * through. `g` 0-1 back to his stance. Returns {altura: the hip's height}.
 */
export function boteEmPe(j, k, g, s, { calmo = false } = {}) {
  const p = j.partes;
  marcar(j, 0, { calmo: true });
  const kk = calmo ? suave(k) : saiRapido(k);
  const w = kk * (1 - suave(g));
  const perto = s > 0 ? "D" : "E";
  const longe = s > 0 ? "E" : "D";
  const fora = (l) => (l === "D" ? 1 : -1);
  p.corpo.rotation.x = lerp(0.32, 0.4, w); // over the ball, ~23°, no more
  p.corpo.rotation.z = -s * 0.12 * w; // the weight onto the bent leg
  p[`perna${perto}`].rotation.set(lerp(-0.5, -0.45, w), 0, fora(perto) * lerp(0.28, 0.8, w));
  p[`joelho${perto}`].rotation.x = lerp(0.85, 1.2, w);
  p[`perna${longe}`].rotation.set(lerp(-0.5, -0.2, w), 0, fora(longe) * lerp(0.28, 0.4, w));
  p[`joelho${longe}`].rotation.x = lerp(0.85, 0.15, w);
  // the near arm reaches down for the ball, the far one out for balance
  p[`braco${perto}`].rotation.set(lerp(-0.2, -0.9, w), 0, fora(perto) * lerp(0.7, 0.4, w));
  p[`braco${longe}`].rotation.set(lerp(-0.2, 0.2, w), 0, fora(longe) * lerp(0.7, 1.1, w));
  p.cabeca.rotation.x = 0.35 * w; // eyes on the ball going through
  return { altura: j.quadril - lerp(0.13, 0.3, w) * j.grupo.scale.y };
}

/**
 * The defender on his feet in the duel: jockeying low, `aperto` 0-1 the shoulder into the
 * attacker on side `s`; `fecha` 0-1 the knees together against the nutmeg, `toca` 0-1 the poke
 * that takes the ball.
 */
export function dePe(j, t, { s = 0, aperto = 0, fecha = 0, toca = 0, calmo = false } = {}) {
  const p = j.partes;
  marcar(j, t, { calmo });
  const ef = calmo ? 0.5 : 1;
  const bump = Math.sin(Math.PI * aperto);
  // facing the attacker (he looks to +z), side s (world) is his -s; corpo.z > 0 leans to -x
  p.corpo.rotation.z = -s * 0.3 * bump * ef;
  p.bracoE.rotation.z = -0.7 + (s > 0 ? -0.5 : 0.3) * bump;
  p.bracoD.rotation.z = 0.7 + (s < 0 ? 0.5 : -0.3) * bump;
  p.pernaE.rotation.z = lerp(-0.28, 0.06, fecha);
  p.pernaD.rotation.z = lerp(0.28, -0.06, fecha);
  p.joelhoE.rotation.x = p.joelhoD.rotation.x = lerp(0.85, 1.05, fecha);
  if (toca > 0) {
    const k = Math.sin(Math.PI * toca);
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, -1.0, k);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, 0.3, k);
  }
}

/**
 * The flick, `k` 0-1 through it: the chapéu scoops the ball up with the toe (the leg forward
 * and high, the body back); the lambreta holds it between the feet and the heel throws it up
 * behind, over his head (the back leg folded high, the body forward). Over the run's pose.
 */
export function fintar(j, k, tipo, { calmo = false } = {}) {
  const p = j.partes;
  const w = Math.sin(Math.PI * k) * (calmo ? 0.6 : 1);
  if (tipo === "chapeu") {
    p.pernaD.rotation.x = lerp(p.pernaD.rotation.x, -1.25, w);
    p.joelhoD.rotation.x = lerp(p.joelhoD.rotation.x, 0.35, w);
    p.corpo.rotation.x -= 0.2 * w;
  } else if (tipo === "lambreta") {
    p.pernaD.rotation.x = lerp(p.pernaD.rotation.x, 0.6, w);
    p.joelhoD.rotation.x = lerp(p.joelhoD.rotation.x, 2.1, w);
    p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, -0.15, w);
    p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, 0.35, w);
    p.corpo.rotation.x += 0.28 * w;
  } else return;
  p.bracoE.rotation.z = lerp(p.bracoE.rotation.z, -0.85, w);
  p.bracoD.rotation.z = lerp(p.bracoD.rotation.z, 0.85, w);
}

/** The defender taking a flick on his chest, `k` 0-1: tall, chest out and back, arms open. */
export function matarNoPeito(j, t, k, { calmo = false } = {}) {
  const p = j.partes;
  marcar(j, t, { calmo });
  const w = Math.sin(Math.PI * Math.min(1, k * 1.15)) * (calmo ? 0.6 : 1);
  p.corpo.rotation.x = lerp(p.corpo.rotation.x, -0.32, w);
  p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, 0.25, w);
  p.joelhoD.rotation.x = lerp(p.joelhoD.rotation.x, 0.25, w);
  p.bracoE.rotation.set(lerp(p.bracoE.rotation.x, 0.35, w), 0, lerp(p.bracoE.rotation.z, -0.75, w));
  p.bracoD.rotation.set(lerp(p.bracoD.rotation.x, 0.35, w), 0, lerp(p.bracoD.rotation.z, 0.75, w));
  p.cabeca.rotation.x = 0.4 * w; // eyes down on it
}

/** The shoulder bump felt by the attacker: a roll away from side `s`'s man and back. */
export function trombar(j, aperto, s, { calmo = false } = {}) {
  const bump = Math.sin(Math.PI * aperto) * (calmo ? 0.5 : 1);
  // the man is on his -s side: pushed towards s
  j.partes.corpo.rotation.z += s * 0.28 * bump;
  j.partes.bracoE.rotation.z -= 0.4 * bump;
  j.partes.bracoD.rotation.z += 0.4 * bump;
}

/**
 * The attacker going down over the slide: `k` 0-1 from the trip to lying face down, arms out.
 * Returns the hip's height.
 */
export function tombar(j, k, { calmo = false } = {}) {
  const p = j.partes;
  descansar(j);
  const q = calmo ? suave(k) : saiRapido(k);
  const voa = suave(entre(k, 0, 0.45));
  p.corpo.rotation.x = lerp(0.2, 1.45, q);
  p.pernaE.rotation.x = lerp(0, 0.6, voa);
  p.pernaD.rotation.x = lerp(-0.4, 0.3, voa);
  p.joelhoE.rotation.x = lerp(0.3, 0.9, voa);
  p.joelhoD.rotation.x = 0.4;
  p.bracoE.rotation.set(lerp(0, -2.4, voa), 0, -0.5);
  p.bracoD.rotation.set(lerp(0, -2.4, voa), 0, 0.5);
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = -0.15;
  // the cartoon bounce when the chest lands
  const pula = calmo ? 0 : 0.08 * Math.sin(Math.PI * entre(k, 0.55, 0.85));
  return lerp(j.quadril, 0.3, q) + pula;
}

/** The attacker stopped by the closed legs: hands on the head. `k` 0-1. */
export function lamentar(j, k) {
  const p = j.partes;
  descansar(j);
  const w = suave(k);
  p.corpo.rotation.x = lerp(0.15, -0.08, w);
  p.bracoE.rotation.set(lerp(0, -2.5, w), 0, lerp(-0.12, -0.55, w));
  p.bracoD.rotation.set(lerp(0, -2.5, w), 0, lerp(0.12, 0.55, w));
  p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = lerp(-0.25, -2.1, w);
  p.cabeca.rotation.x = -0.2 * w;
}
