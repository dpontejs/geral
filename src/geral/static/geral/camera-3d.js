// Mano a Mano: the camera's timing, pure so node can test it (tests/test_mano_camera_js.py).
// The push-in at the strike (dev, 2026-11-27) and TV's shot of the celebration (2026-12-02).
// Times are on the page's performance.now() clock, like the scene's timeline.

const entre = (t, a, b) => (b === a ? (t >= b ? 1 : 0) : Math.min(1, Math.max(0, (t - a) / (b - a))));
const suave = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));

/** How far the kicker's camera pushes in on the goal at the strike (1 = no zoom). */
export const ZOOM_CHUTE = 1.1;

/**
 * The kicker's camera zoom at `t`: in from just before the strike, held while the ball flies
 * and the sign comes up, then back out. 1 until the lance is known (tGolpe is Infinity).
 */
export function zoomDoChute(t, { tGolpe, fimVoo, lento = 1 }) {
  if (!Number.isFinite(tGolpe)) return 1;
  const entra = suave(entre(t, tGolpe - 120 * lento, tGolpe + 250 * lento));
  const sai = suave(entre(t, fimVoo + 700 * lento, fimVoo + 1500 * lento));
  return 1 + (ZOOM_CHUTE - 1) * entra * (1 - sai);
}

/** ms after the ball lands that the result's sign comes up (both scenes). */
export const LETREIRO_APOS = 80;

/**
 * Whether the board keeps the old score at `t`: while the kick `tl` ({fimVoo, lento}) is
 * running and its sign has not come up (fimVoo is Infinity until the lance is known), so a
 * goal never shows on the board before the ball is in. No kick running: it updates at once.
 */
export const segurarPlacar = (t, tl) => Boolean(tl) && t < tl.fimVoo + LETREIRO_APOS * (tl.lento ?? 1);

// The celebration (dev, 2026-12-02: it took the place of the goal's replay): after the result's
// sign and the shake, TV's shot of whoever celebrates, done before the next kick's phase.
export const COMEMORA_MS = 2600;
const ESPERA = 350; // after the landing: the sign and the shake first
const MARGEM = 200; // done this long before the next kick's phase

/**
 * When the celebration runs: {inicio, fim} (page time), from just after the ball lands
 * (`fimVoo`) to COMEMORA_MS later, or to the next kick's phase (`ate`) less a margin; null when
 * that leaves too little to be worth it. With no next kick known (a draft), the whole of it.
 */
export function planoComemoracao({ fimVoo, ate }) {
  if (!Number.isFinite(fimVoo)) return null;
  const inicio = fimVoo + ESPERA;
  const fim = Math.min(inicio + COMEMORA_MS, ate != null && Number.isFinite(ate) ? ate - MARGEM : Infinity);
  return fim - inicio >= 800 ? { inicio, fim } : null;
}

/**
 * TV's shot of the celebration: a few metres in front of whoever celebrates at `[x, z]` (world),
 * facing `[fx, fz]`, a little to his left, aimed at his chest; `k` (0-1) through it: it eases in.
 */
export function cameraDaComemoracao([x, z], [fx, fz], k = 0) {
  const lx = -fz; // his left
  const lz = fx;
  // a step back and the aim at his chest: his head stays under the score board (dev, 2026-12-03)
  const d = 5.4 - 0.6 * k;
  return { posicao: [x + fx * d + lx * 1.5, 1.75 - 0.1 * k, z + fz * d + lz * 1.5], olhar: [x, 1.5, z] };
}

// The match's presentation (dev, 2026-12-02: the stadium and who plays whom, before the first
// turn): the camera flies from high over the pitch round the home end and down to the game's.
const VOO_APRESENTA = {
  posicao: [
    [34, 30, 46],
    [-30, 22, 40],
    [-14, 6, 30],
  ],
  olhar: [
    [0, 8, -24],
    [0, 5, -18],
    [0, 1.5, -2],
  ],
};
const bezier = (pts, s) => {
  const [a, b, c, d] = pts;
  const u = 1 - s;
  return a.map((_, i) => u * u * u * a[i] + 3 * u * u * s * b[i] + 3 * u * s * s * c[i] + s * s * s * d[i]);
};

/**
 * The presentation's camera at `k` (0-1 through it): {posicao, olhar}, from high over the pitch
 * looking at the home end, round and down, easing onto `fim` (the game's camera) at k = 1.
 */
export function cameraDaApresentacao(k, fim) {
  // ease in and out, cubic: the speed in the middle, a long soft landing (close to the kicker
  // a metre is a lot of screen: dev's motion review)
  k = Math.min(1, Math.max(0, k));
  const s = k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
  if (s >= 1) return { posicao: [...fim.posicao], olhar: [...fim.olhar] };
  return {
    posicao: bezier([...VOO_APRESENTA.posicao, fim.posicao], s),
    olhar: bezier([...VOO_APRESENTA.olhar, fim.olhar], s),
  };
}

/**
 * The presentation's board: each side's crest, team and nickname (`lados`: [{escudo, nome,
 * apelido}, ...]) and, under them, where the match is played (`estadio`, its name).
 */
export function htmlDaApresentacao(lados, estadio = "") {
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const lado = (l) => `<div class="mn-ap-lado">${l.escudo ? `<img src="${esc(l.escudo)}" alt="">` : ""}<span class="lamp mn-ap-time">${esc(l.nome)}</span><span class="lamp mn-ap-apelido">${esc(l.apelido)}</span></div>`;
  const onde = estadio ? `<span class="lamp mn-ap-estadio">${esc(estadio)}</span>` : "";
  return `<div class="mn-ap-times">${lado(lados[0] ?? {})}<span class="lamp mn-ap-x">×</span>${lado(lados[1] ?? {})}</div>${onde}`;
}
