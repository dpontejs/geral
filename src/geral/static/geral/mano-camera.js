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
 * facing `[fx, fz]`, a little to his left, at chest height; `k` (0-1) through it: it eases in.
 */
export function cameraDaComemoracao([x, z], [fx, fz], k = 0) {
  const lx = -fz; // his left
  const lz = fx;
  const d = 4.4 - 0.7 * k;
  return { posicao: [x + fx * d + lx * 1.4, 1.6 - 0.15 * k, z + fz * d + lz * 1.4], olhar: [x, 1, z] };
}
