// The celebrations after a kick (dev, 2026-12-02: they took the place of the goal's replay):
// the scorer's after a goal, the keeper's after a save or a miss, the kicker's lament. Pure
// functions of the time since it began (ms), so both browsers draw the same frame; which one
// comes from each kick's jeito (visual-jogador.js). Key poses with eased in-betweens, the chest
// and the arms a beat behind the hips, as animacao-3d.js. `calmo` (less motion asked): the same
// poses, no jumps, no wobble.
import { alturaDoChao, descansar } from "./boneco-3d.js";

export const FESTAS_GOL = ["aviao", "soco", "joelhada", "orelha", "costas"];
// (the idols' own, DOS_IDOLOS below, are only theirs: idolos.js `festa`)
export const FESTAS_DEFESA = ["levanta", "grita", "aqui"];
export const FESTAS_ALIVIO = ["alivio", "ufa"];

const entre = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
const suave = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
const lerp = (a, b, k) => a + (b - a) * k;
const onda = (ms, periodo, fase = 0) => Math.sin((ms / periodo) * 2 * Math.PI + fase);

/** Who celebrates a result: the kicker after a goal, else the keeper. */
export const quemComemora = (resultado) => (resultado === "gol" ? "batedor" : "goleiro");

// A pose: the trunk (corpo: pelvis, peito: chest), the head, each leg (thigh x forward -, z
// out, knee), each arm (x forward/up -, y twist, z out, elbow). Unset keys stay at rest.
const REPOUSO = { vira: 0, cx: 0, cz: 0, px: 0, py: 0, pz: 0, cab: 0, caby: 0, cabz: 0, pEx: 0, pEz: -0.06, pDx: 0, pDz: 0.06, jE: 0, jD: 0, bEx: 0, bEy: 0, bEz: -0.12, bDx: 0, bDy: 0, bDz: 0.12, kE: -0.25, kD: -0.25 };
const mistura = (a, b, w) => {
  const r = { ...a };
  for (const k in b) r[k] = lerp(a[k] ?? REPOUSO[k], b[k], w);
  return r;
};
/** Through key poses `[ms, pose]` at `ms`, each eased into the next. */
function chaves(lista, ms) {
  let p = { ...REPOUSO, ...lista[0][1] };
  for (let i = 1; i < lista.length; i++) p = mistura(p, lista[i][1], suave(entre(ms, lista[i - 1][0], lista[i][0])));
  return p;
}

/** Knees bent to drop the hip `h` m with the feet under it (thigh and shin ~0.43 m each). */
const agacha = (h) => {
  const a = Math.acos(Math.min(1, Math.max(-1, (0.86 - h) / 0.86)));
  return { pEx: -a, pDx: -a, jE: 2 * a, jD: 2 * a };
};

/** A run on the spot's legs and arms at `ms` (the scene moves the body): `passo` ms a stride. */
function correndo(ms, passo = 320, forca = 1) {
  const s = onda(ms, 2 * passo);
  return { pEx: -0.75 * s * forca, pDx: 0.75 * s * forca, jE: 0.35 + 0.8 * Math.max(0, s) * forca, jD: 0.35 + 0.8 * Math.max(0, -s) * forca, bEx: 0.7 * s * forca, bDx: -0.7 * s * forca, kE: -1.2, kD: -1.2, cx: 0.18 };
}

// The keeper's way up off the grass after his dive (dev's motion review: not a plank lifted
// on a string): onto knees and gloves, up onto one knee, standing; LEVANTA ms in all.
const LEVANTA = 900;
const levantando = (ms) =>
  chaves(
    [
      // on hands and knees: the trunk along the grass, the thighs straight down, the arms too
      [0, { cx: 1.3, cab: -0.6, pEx: -1.3, pDx: -1.3, jE: 1.57, jD: 1.57, bEx: -1.3, bDx: -1.3, bEz: -0.2, bDz: 0.2, kE: 0, kD: 0 }],
      [250, { cx: 1.3, cab: -0.6, pEx: -1.3, pDx: -1.3, jE: 1.57, jD: 1.57, bEx: -1.3, bDx: -1.3, bEz: -0.2, bDz: 0.2, kE: 0, kD: 0 }],
      // up on one knee: the front thigh level, its shin down; the other knee on the grass
      [450, { cx: 0.15, cab: -0.1, pEx: -1.6, jE: 1.57, pDx: -0.15, jD: 1.57, bEx: -1.0, kE: -0.6, bDx: 0.1, kD: -0.3 }],
      [600, { cx: 0.15, cab: -0.1, pEx: -1.6, jE: 1.57, pDx: -0.15, jD: 1.57, bEx: -1.0, kE: -0.6, bDx: 0.1, kD: -0.3 }],
      [LEVANTA, { ...agacha(0.06), cx: 0.1 }],
    ],
    ms,
  );
/** A keeper's celebration: the way up, then its beat `f(ms since standing)`. */
const goleiro = (f) => (ms, calmo) => {
  if (ms < LEVANTA) return { pose: levantando(ms), anda: 0, ar: 0 };
  const o = f(ms - LEVANTA, calmo);
  return { ...o, pose: mistura(levantando(LEVANTA), { ...REPOUSO, ...o.pose }, suave(entre(ms, LEVANTA, LEVANTA + 150))) };
};
/** The knees giving a little, on and on (a hold that breathes, never a statue). */
const vivo = (ms, calmo, amp = 0.03, periodo = 450) => agacha(calmo ? 0.01 : amp * (0.6 + 0.4 * onda(ms, periodo)));

// Each celebration: key poses and the cycles on top, how far it carries him (`anda`, m towards
// the camera) and how high he leaves the grass (`ar`, m: a leap; the feet are put on the grass
// by the scene otherwise, comemoracao-3d.js festejar).
// The idols' own (docs/features/idolos.md): each one from a text or a photo of his, only after a goal.
const DOS_IDOLOS = {
  // both arms up in a V, running at the crowd: Zico, as in his statue
  alto: (ms, calmo) => {
    const fim = suave(entre(ms, 1900, 2300));
    const v = calmo ? 0 : 0.14 * onda(ms, 520);
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 300, 1 - fim) }, vivo(ms, calmo), fim);
    const sobe = suave(entre(ms, 0, 450));
    Object.assign(pose, mistura(pose, { bEx: -0.3, bDx: -0.3, bEz: -2.62 - v, bDz: 2.62 + v, kE: -0.2, kD: -0.2, cab: -0.25, cx: 0.05 }, sobe));
    return { pose, anda: 3.0 * suave(entre(ms, 150, 2300)), ar: 0 };
  },
  // running and jumping like a boy: a leap every other stride, the arms thrown up with it
  garoto: (ms, calmo) => {
    const c = Math.max(0, ms - 250) % 620;
    const pulo = ms < 250 || ms > 2730 ? 0 : Math.sin(Math.PI * entre(c, 120, 520));
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 310, 0.8) }, { pEx: -0.9, pDx: 0.35, jE: 1.3, jD: 0.9, bEx: -2.7, bDx: -2.7, bEz: -0.5, bDz: 0.5, kE: -0.4, kD: -0.4, cab: -0.25, cx: 0 }, calmo ? 0.5 : pulo);
    return { pose, anda: 2.8 * suave(entre(ms, 0, 2600)), ar: calmo ? 0 : 0.26 * pulo };
  },
  // two strides and he stops: both arms out and bent, the fists over the elbows, squeezing
  muque: (ms, calmo) => {
    const para = suave(entre(ms, 450, 800));
    const aperta = calmo ? 0 : 0.5 + 0.5 * onda(ms - 800, 620);
    const forte = { ...agacha(0.05), pEz: -0.2, pDz: 0.2, bEx: -1.55, bEz: -1.4, kE: -2.05 - 0.3 * aperta, bDx: -1.55, bDz: 1.4, kD: -2.05 - 0.3 * aperta, px: -0.08 - 0.05 * aperta, cab: 0.1 };
    return { pose: mistura({ ...REPOUSO, ...correndo(ms, 300) }, forte, para), anda: 1.1 * suave(entre(ms, 0, 750)), ar: 0 };
  },
  // the "dança da vassoura": off he goes swaying the hips, the arms shaking in front of him
  vassoura: (ms, calmo) => {
    const s = calmo ? 0.4 * onda(ms, 900) : onda(ms, 560);
    const entra = suave(entre(ms, 0, 300));
    const danca = { cz: 0.34 * s, pz: -0.5 * s, py: 0.32 * s, cabz: 0.12 * s, pEx: -0.3 - 0.25 * s, jE: 0.6 + 0.4 * s, pDx: -0.3 + 0.25 * s, jD: 0.6 - 0.4 * s, bEx: -0.95 + 0.5 * s, bDx: -0.95 - 0.5 * s, bEz: -0.3, bDz: 0.3, kE: -1.35, kD: -1.35 };
    return { pose: mistura(REPOUSO, danca, entra), anda: 1.3 * suave(entre(ms, 100, 2600)), ar: 0 };
  },
  // a jog, then kisses to the crowd: a hand to the mouth and thrown open, one side then the other
  beijinhos: (ms, calmo) => {
    const para = suave(entre(ms, 350, 650));
    const c = Math.max(0, ms - 550);
    const f = c % 800;
    const boca = suave(entre(f, 0, 220)) * (1 - suave(entre(f, 330, 520)));
    const joga = suave(entre(f, 330, 520)) * (1 - suave(entre(f, 660, 800)));
    const lado = Math.floor(c / 800) % 2 ? "D" : "E";
    const s = lado === "D" ? -1 : 1;
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 320, 0.8) }, vivo(ms, calmo, 0.025, 800), para);
    const beija = { [`b${lado}x`]: -1.62, [`b${lado}y`]: 0.9 * s, [`b${lado}z`]: -0.2 * s, [`k${lado}`]: -1.86, cab: 0.08 };
    const abre = { [`b${lado}x`]: -1.35, [`b${lado}y`]: 0, [`b${lado}z`]: -0.85 * s, [`k${lado}`]: -0.15, caby: -0.25 * s, cab: -0.12, py: -0.12 * s };
    return { pose: mistura(mistura(pose, beija, boca), abre, joga), anda: 0.9 * suave(entre(ms, 0, 650)), ar: 0 };
  },
  // he stops, opens his arms and looks at the sky, swaying as he breathes
  ceu: (ms, calmo) => {
    const para = suave(entre(ms, 500, 1000));
    const s = calmo ? 0 : onda(ms, 1500);
    const abre = { ...vivo(ms, calmo, 0.02, 1500), cx: -0.12, px: -0.16 - 0.03 * s, cab: -0.6, bEx: -0.35, bEz: -1.5 - 0.06 * s, bDx: -0.35, bDz: 1.5 + 0.06 * s, kE: -0.15, kD: -0.15 };
    return { pose: mistura({ ...REPOUSO, ...correndo(ms, 320, 0.9) }, abre, para), anda: 1.4 * suave(entre(ms, 0, 950)), ar: 0 };
  },
  // both fists up, elbows a little bent, shaking them as he jogs to the crowd
  punhos: (ms, calmo) => {
    const fim = suave(entre(ms, 1500, 1900));
    const bate = calmo ? 0 : Math.max(0, onda(ms, 440));
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 330, 0.8 * (1 - fim)) }, vivo(ms, calmo, 0.04, 440), fim);
    const alto = { bEx: -2.65 + 0.3 * bate, bEz: -0.45, kE: -0.7 - 0.4 * bate, bDx: -2.65 + 0.3 * bate, bDz: 0.45, kD: -0.7 - 0.4 * bate, cab: -0.2, cx: 0.05 };
    return { pose: mistura(pose, alto, suave(entre(ms, 0, 400))), anda: 1.9 * suave(entre(ms, 100, 1900)), ar: 0 };
  },
  // the gull: leaning forward, the arms beating wide and slow, the elbows a beat late
  gaivota: (ms, calmo) => {
    const s = onda(ms, calmo ? 1600 : 880);
    const depois = onda(ms - 130, calmo ? 1600 : 880);
    const forca = calmo ? 0.5 : 1;
    const asas = { cx: 0.24, cab: -0.3, bEx: 0.05, bEz: -1.5 - 0.5 * s * forca, bDx: 0.05, bDz: 1.5 + 0.5 * s * forca, kE: -0.35 + 0.25 * depois * forca, kD: -0.35 + 0.25 * depois * forca };
    const fim = suave(entre(ms, 2100, 2500));
    const pose = mistura(mistura({ ...REPOUSO, ...correndo(ms, 340, 0.8 * (1 - fim)) }, vivo(ms, calmo), fim), asas, suave(entre(ms, 0, 350)));
    if (!calmo) pose.cz = 0.12 * onda(ms, 1760);
    return { pose, anda: 2.8 * suave(entre(ms, 150, 2500)), ar: 0 };
  },
  // a heart made with both hands under his chin, held out to the stands
  coracao: (ms, calmo) => {
    const para = suave(entre(ms, 500, 900));
    const s = calmo ? 0 : onda(ms, 900);
    const maos = { ...vivo(ms, calmo, 0.02, 900), bEx: -1.21 - 0.05 * s, bEy: 0.83, bEz: -0.21, kE: -1.54, bDx: -1.21 - 0.05 * s, bDy: -0.83, bDz: 0.21, kD: -1.54, cabz: 0.1 * s, pz: 0.05 * s };
    return { pose: mistura({ ...REPOUSO, ...correndo(ms, 320, 0.9) }, maos, para), anda: 1.3 * suave(entre(ms, 0, 850)), ar: 0 };
  },
};

const FESTAS = {
  ...DOS_IDOLOS,
  // the aeroplane: arms out like wings (swept back, elbows soft, tilting against the bank),
  // running at the camera; slowing, both arms go up for the finish, still swaying
  aviao: (ms, calmo) => {
    const fim = suave(entre(ms, 1900, 2300));
    const banca = calmo ? 0 : 0.28 * onda(ms, 1100) * (1 - fim);
    const asas = { bEx: 0.2, bDx: 0.2, bEz: -1.45 - 0.2 * banca, bDz: 1.45 - 0.2 * banca, kE: -0.18, kD: -0.18 };
    const alto = { bEx: -0.35, bDx: -0.35, bEz: -2.35, bDz: 2.35, kE: -0.3, kD: -0.3, cab: -0.3 };
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 300, 1 - fim), ...asas, cab: -0.15 }, { ...vivo(ms, calmo), ...alto }, fim);
    pose.cz = banca + (calmo ? 0 : 0.06 * onda(ms, 900) * fim);
    pose.pz = -0.4 * pose.cz;
    return { pose, anda: 3.2 * suave(entre(ms, 150, 2300)), ar: 0 };
  },
  // the leap with the fist at the sky, then the pumps: a bent arm pulled down hard three times,
  // knees giving and the chest forward each time (the shout), then on, a little slower
  soco: (ms, calmo) => {
    const pose = chaves(
      [
        [0, { ...agacha(0.05) }],
        [320, { ...agacha(0.2), cx: 0.35, bEx: 0.4, bDx: 0.4, kE: -1.4, kD: -1.4 }],
        [560, { cx: -0.2, px: -0.15, cab: -0.45, bEx: -2.95, bEz: -0.2, kE: -0.15, bDx: 0.3, bDz: 0.5, kD: -1.6 }],
        [850, { ...agacha(0.06), cab: -0.3, bEx: -2.3, bEz: -0.25, kE: -1.5, bDx: 0.2, bDz: 0.45, kD: -1.5 }],
      ],
      ms,
    );
    if (ms > 850) {
      // down in 100 ms, up in 150: three pumps, then every 500 ms
      const c = ms - 850;
      const periodo = c < 870 ? 290 : 520;
      const f = (c < 870 ? c : c - 870) % periodo;
      // 100 ms down, held 40 at the bottom, 150 back up
      const baixa = f < 100 ? suave(f / 100) : f < 140 ? 1 : 1 - suave((f - 140) / 150);
      const forca = c < 870 ? 1 : 0.7;
      pose.bEx = lerp(-2.5, -0.9, baixa * forca);
      pose.kE = lerp(-1.4, -1.6, baixa * forca);
      pose.px += 0.17 * baixa * forca;
      Object.assign(pose, mistura(pose, agacha(0.06 + 0.07 * baixa * forca), 1));
    }
    const ar = calmo ? 0 : 0.32 * Math.sin(Math.PI * entre(ms, 440, 800));
    return { pose, anda: 0.4 * suave(entre(ms, 350, 800)), ar };
  },
  // three strides, down onto the knees (200 ms) and the slide: 2.5 m, easing out, leaning back,
  // the arms rising into a V; on his knees, the V pumping and the head shouting
  joelhada: (ms, calmo) => {
    const desce = suave(entre(ms, 650, 850));
    const joelhos = { pEx: 0.05, pDx: 0.05, jE: 1.65, jD: 1.65, pEz: -0.18, pDz: 0.18, cx: -0.5, px: -0.15, cab: -0.35, bEx: -2.5, bEz: -0.7, bDx: -2.5, bDz: 0.7, kE: -0.2, kD: -0.2 };
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 280) }, joelhos, desce);
    if (ms > 1500 && !calmo) {
      const v = 0.25 * onda(ms - 1500, 600);
      pose.bEz -= v;
      pose.bDz += v;
      pose.cab -= 0.12 * Math.abs(onda(ms - 1500, 600));
    }
    const slide = 1 - (1 - entre(ms, 800, 1500)) ** 2;
    // (sliding across the shot a little, 30° off the camera's line, so it reads)
    return { pose, anda: 1.6 * suave(entre(ms, 0, 800)) * (1 - desce) + (1.6 + 2.2 * slide) * desce, lado: 1.25 * slide * desce, ar: 0 };
  },
  // a jog to the crowd, then the hand cupped at the ear (elbow up and out, the hand by the
  // head, not on it), head tilted into it, nodding to the noise
  orelha: (ms, calmo) => {
    const para = suave(entre(ms, 950, 1250));
    const ouve = { cz: -0.12, pz: -0.08, cabz: 0.22, caby: 0.25, bEx: -1.35, bEz: -1.05, kE: -2.25, bDx: -0.3, bDz: 1.15, kD: -0.3, ...vivo(ms, calmo, 0.025, 700) };
    const pose = mistura({ ...REPOUSO, ...correndo(ms, 330, 0.8) }, ouve, para);
    if (!calmo) pose.cz += 0.05 * onda(ms, 700) * para;
    return { pose, anda: 1.3 * suave(entre(ms, 150, 1100)), ar: 0 };
  },
  // back to the camera, thumbs over his shoulders at the name and the number (hands just
  // above the shoulders, elbows down and forward), the head turned back over one shoulder,
  // jabbing the thumbs and swaying the hips
  costas: (ms, calmo) => {
    const pose = chaves(
      [
        [0, {}],
        [450, { vira: Math.PI }],
        [800, { vira: Math.PI, bEx: -1.0, bEz: -0.45, kE: -2.7, bDx: -1.0, bDz: 0.45, kD: -2.7, caby: 0.55, cab: -0.1, px: -0.1 }],
      ],
      ms,
    );
    if (ms > 800 && !calmo) {
      const jab = 0.17 * Math.max(0, onda(ms - 800, 250));
      pose.bEx += jab;
      pose.bDx += jab;
      pose.cz = 0.07 * onda(ms - 800, 900);
    }
    Object.assign(pose, mistura(pose, vivo(ms, calmo), entre(ms, 800, 1000)));
    return { pose, anda: 0.3 * suave(entre(ms, 0, 450)), ar: 0, vira: pose.vira };
  },

  // the keeper: both fists up, pumping hard, knees bouncing
  levanta: goleiro((ms, calmo) => {
    const pose = chaves([[0, {}], [250, { cab: -0.4, bEx: -2.4, kE: -1.6, bDx: -2.4, kD: -1.6, bEz: -0.55, bDz: 0.55 }]], ms);
    const bate = ms > 250 ? Math.max(0, onda(ms - 250, 420)) : 0;
    pose.bEx += 0.9 * bate;
    pose.bDx += 0.9 * bate;
    pose.kE -= 0.5 * bate;
    pose.kD -= 0.5 * bate;
    return { pose: { ...pose, ...vivo(ms, calmo, 0.04, 420) }, anda: 0, ar: 0 };
  }),
  // leaning at the kicker, shouting, the arm thrown out at him twice (the elbow snapping
  // straight), turned a little so the arm reads
  grita: goleiro((ms, calmo) => {
    const lanca = (c) => (c < 0 ? 0 : c < 120 ? suave(c / 120) : 1 - suave((c - 300) / 200));
    const k = Math.max(lanca(ms - 150), lanca(ms - 650));
    const pose = { ...vivo(ms, calmo, 0.06, 500), cx: 0.35, px: 0.12, cab: -0.25, bEx: lerp(0.15, -2.0, k), bEz: -0.15, kE: lerp(-0.5, 0, k), bDx: 0.2, bDz: 0.35, kD: -0.4 };
    return { pose, anda: 0.25 * suave(entre(ms, 0, 400)), ar: 0, vira: 0.45 };
  }),
  // the gloves clapped three times in front of his chest, then one arm pointing down at the
  // grass before him, jabbing: not here
  aqui: goleiro((ms, calmo) => {
    // 1: the gloves together at the chest, held a beat at each clap
    const palma = suave(entre(1 - Math.abs(onda(ms, 360)), 0.3, 0.8)) * (1 - suave(entre(ms, 540, 680)));
    const bate = { bEx: -0.7, kE: -0.9, kD: -0.9, bDx: -0.7, bEz: lerp(0.15, 0.75, palma), bDz: lerp(-0.15, -0.75, palma) };
    // one arm straight, 45° down and out to the side; the other at rest
    const aponta = { cx: 0.17, cab: 0.3, bEx: -0.78, bEz: -0.5, kE: 0, bDx: 0, bDz: 0.15, kD: -0.3 };
    const pose = mistura({ ...REPOUSO, ...bate }, aponta, suave(entre(ms, 600, 800)));
    if (ms > 800) pose.bEx -= 0.26 * Math.max(0, onda(ms - 800, 400));
    return { pose: { ...pose, ...vivo(ms, calmo) }, anda: 0, ar: 0 };
  }),
  // the ball went wide: both gloves to the top of his head, the head back, breathing out
  // (the hands measured on the rig: a glove's width off the head, elbows forward)
  alivio: goleiro((ms, calmo) => {
    const solta = suave(entre(ms, 0, 500));
    const respira = calmo ? 0 : onda(ms, 1400);
    const maos = { bEx: -2.3, bEz: 0.1, kE: -1.65, bDx: -2.3, bDz: -0.1, kD: -1.65 };
    const pose = mistura({ ...REPOUSO, ...agacha(0.02) }, { ...agacha(0.02 + 0.015 * respira), ...maos, cab: -0.3, px: -0.04 + 0.03 * respira }, solta);
    return { pose, anda: 0, ar: 0 };
  }),
  // a short "yes" once standing: the fist from head height to the hip in 180 ms, crouching and
  // folding over it; again 600 ms later
  ufa: goleiro((ms, calmo) => {
    // up in 150 ms, pulled down to the hip in 180 (crouching, folding over it), then low
    const golpe = (c) => {
      if (c < 0 || c > 900) return { u: 0, d: 0 };
      if (c < 150) return { u: suave(c / 150), d: 0 };
      const x = entre(c, 150, 330);
      return { u: 1 - suave(x), d: Math.sin(Math.PI * entre(c, 150, 600)) };
    };
    const a = golpe(ms - 100);
    const b = golpe(ms - 700);
    const u = Math.max(a.u, 0.85 * b.u);
    const k = Math.max(a.d, 0.85 * b.d);
    const pose = { ...agacha(0.02 + 0.15 * k), px: 0.3 * k, cab: 0.15 * k, bEx: lerp(0.2, -2.4, u), bEz: -0.3, kE: lerp(-1.0, -1.2, u), bDz: 0.25 };
    return { pose: mistura(pose, vivo(ms, calmo), entre(ms, 1300, 1500) * 0.5), anda: 0, ar: 0 };
  }),
  // the kicker's lament: both hands on his head, a slow sag
  lamento: (ms, calmo) => {
    const pose = chaves(
      [
        [0, {}],
        [500, { cx: -0.1, cab: -0.25, bEx: -2.4, bEz: -0.75, kE: -2.3, bDx: -2.4, bDz: 0.75, kD: -2.3 }],
        [1600, { ...agacha(0.06), cx: 0.2, cab: 0.3, bEx: -2.3, bEz: -0.7, kE: -2.4, bDx: -2.3, bDz: 0.7, kD: -2.4 }],
      ],
      ms,
    );
    return { pose: mistura(pose, vivo(ms, calmo, 0.06, 900), entre(ms, 1600, 1900)), anda: 0, ar: 0 };
  },
};

/** Every celebration's name (and the lament): what comemorar() draws. */
export const COMEMORACOES = Object.keys(FESTAS);

/**
 * `j` in celebration `tipo` at `ms` since it began (over his rest pose; the scene blends it in
 * from the kick's last frame, moves him and puts his feet on the grass). Returns {anda: m
 * towards the camera, ar: m off the grass (a leap), vira: rad turned from facing the camera}.
 */
export function comemorar(j, tipo, ms, { calmo = false } = {}) {
  const f = FESTAS[tipo] ?? FESTAS.soco;
  // the overlap: the chest and the arms take the pose a beat late
  const o = f(ms, calmo);
  const { anda, lado = 0, ar = 0, vira = 0 } = o;
  const pose = { ...REPOUSO, ...o.pose };
  const atras = calmo ? pose : { ...REPOUSO, ...f(Math.max(0, ms - 60), calmo).pose };
  descansar(j);
  const p = j.partes;
  p.corpo.rotation.set(pose.cx, 0, pose.cz);
  p.peito.rotation.set(pose.px + 0.5 * (atras.cx - pose.cx), pose.py, pose.pz + 0.5 * (atras.cz - pose.cz));
  p.cabeca.rotation.set(pose.cab, pose.caby, pose.cabz);
  p.pernaE.rotation.set(pose.pEx, 0, pose.pEz);
  p.pernaD.rotation.set(pose.pDx, 0, pose.pDz);
  p.joelhoE.rotation.x = pose.jE;
  p.joelhoD.rotation.x = pose.jD;
  p.bracoE.rotation.set(atras.bEx, atras.bEy, atras.bEz);
  p.bracoD.rotation.set(atras.bDx, atras.bDy, atras.bDz);
  p.cotoveloE.rotation.x = atras.kE;
  p.cotoveloD.rotation.x = atras.kD;
  return { anda, lado, ar: calmo ? 0 : Math.max(0, ar), vira };
}

// ---- in the scene: from the kick's last frame into the celebration -------------------------

const JUNTAS = ["corpo", "peito", "cabeca", "pernaE", "pernaD", "joelhoE", "joelhoD", "tornozeloE", "tornozeloD", "bracoE", "bracoD", "cotoveloE", "cotoveloD"];

/** `j`'s pose as it is (the kick's frame), to blend the celebration in from. */
export function capturar(j) {
  return { pos: j.grupo.position.clone(), rot: j.grupo.rotation.clone(), juntas: JUNTAS.map((k) => j.partes[k].rotation.clone()) };
}

const angulo = (a, b, w) => a + (Math.atan2(Math.sin(b - a), Math.cos(b - a)) * w);
/** `j` between the captured pose `A` (w 0) and how it is now (w 1). */
function entreCom(j, A, w) {
  if (w >= 1) return;
  JUNTAS.forEach((k, i) => {
    const r = j.partes[k].rotation;
    const a = A.juntas[i];
    r.set(lerp(a.x, r.x, w), lerp(a.y, r.y, w), lerp(a.z, r.z, w));
  });
  const g = j.grupo;
  g.position.lerpVectors(A.pos, g.position, w);
  g.rotation.set(lerp(A.rot.x, g.rotation.x, w), angulo(A.rot.y, g.rotation.y, w), lerp(A.rot.z, g.rotation.z, w));
}

/** `j` standing on the grass whatever his knees do: his lowest piece on it, `ar` m over it. */
function noChao(j, ar = 0) {
  j.grupo.updateMatrixWorld(true);
  j.grupo.position.y += ar - alturaDoChao(j);
}

/** Which celebration a result and a jeito's `festa` give: a number, or an idol's own by its name. */
export function festaDe(resultado, festa = 0) {
  if (resultado === "gol" && Object.hasOwn(FESTAS, festa)) return festa;
  const n = Math.abs(Math.floor(festa)) || 0;
  if (resultado === "gol") return FESTAS_GOL[n % FESTAS_GOL.length];
  return resultado === "defesa" ? FESTAS_DEFESA[n % FESTAS_DEFESA.length] : FESTAS_ALIVIO[n % FESTAS_ALIVIO.length];
}

/**
 * The celebration at `ms` since it began: `quem` (who celebrates) from `antes` (capturar() of
 * his kick's frame now) into it, starting at `base` ([x, z], where the kick left him), facing
 * `frente` ([fx, fz], the camera's side), carried by it; `outro` (the kicker, after a save or a
 * miss) laments where he stands. Returns {alvo: [x, z] where he is, for TV's shot}.
 */
export function festejar({ quem, outro = null, antesOutro = null, antes, resultado, festa = 0, ms, base, frente, calmo = false }) {
  const o = comemorar(quem, festaDe(resultado, festa), ms, { calmo });
  // (`lado`: to his left, facing the camera)
  const x = base[0] + frente[0] * o.anda + frente[1] * o.lado;
  const z = base[1] + frente[1] * o.anda - frente[0] * o.lado;
  quem.grupo.position.set(x, quem.quadril, z);
  quem.grupo.rotation.set(0, Math.atan2(frente[0], frente[1]) + o.vira, 0);
  // the kick's last frame blended out (the keeper's way up is its own pose), then the feet
  // on the grass
  entreCom(quem, antes, suave(entre(ms, 0, resultado === "gol" ? 380 : 250)));
  noChao(quem, o.ar * suave(entre(ms, 0, 380)));
  if (outro && antesOutro) {
    comemorar(outro, "lamento", ms, { calmo });
    outro.grupo.position.y = outro.quadril;
    entreCom(outro, antesOutro, suave(entre(ms, 0, 500)));
    noChao(outro, 0);
  }
  return { alvo: [x, z] };
}
