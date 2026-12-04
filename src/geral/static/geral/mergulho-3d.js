// The keeper's dive timed from the ball: full stretch as it gets there, a gravity arc around
// it, a held beat on a save. Pure functions of the clock (ms, performance.now()), so both
// browsers in a match, and the replay, draw the same frame.

export const AR = 420; // ms from takeoff to full stretch, a real dive's
export const PAUSA = 70; // ms the save holds keeper and ball at the touch (hit-stop)
export const REACAO = 180; // ms after the strike a keeper who guessed leaves the ground
const G2 = 4.9e-6 * 1.4; // half of a cartoon gravity (1.4 g), m/ms²: the fall snaps

/**
 * The dive's moments: decola (takeoff), toque (full stretch: the ball arrives at `chegada`),
 * pausa (the save's hold). `cedo`: he went early to a side (against a chip), down before it
 * comes, as in real life.
 */
export function planoMergulho({ tGolpe, chegada, lento = 1, cedo = false, defesa = false }) {
  const toque = cedo ? Math.min(chegada, tGolpe + (REACAO + AR) * lento) : chegada;
  const decola = Math.min(toque - 60 * lento, Math.max(tGolpe + 40 * lento, toque - AR * lento));
  return { decola, toque, pausa: defesa ? PAUSA * lento : 0, lento };
}

/** The clock the keeper and the ball see: still for the save's hold, then on again. */
export const relogio = (t, m) => (t < m.toque ? t : t < m.toque + m.pausa ? m.toque : t - m.pausa);

/** Speed (m/ms, downwards) and half-gravity of the fall after the touch. */
function queda(m, y0, yPico) {
  const D = (m.toque - m.decola) / m.lento;
  if (yPico > y0) return { v: 0, h: Math.max(G2, (yPico - y0) / D ** 2) };
  return { v: (2 * (y0 - yPico)) / D, h: G2 };
}

/** When the hip, past the touch, reaches `yChao` (ms, keeper's clock). */
export function chegaAoChao(m, y0, yPico, yChao) {
  const { v, h } = queda(m, y0, yPico);
  const dt = (-v + Math.sqrt(v * v + 4 * h * Math.max(0, yPico - yChao))) / (2 * h);
  return m.toque + dt * m.lento;
}

/**
 * The hip's height: up from `y0` to `yPico` at the touch on a gravity arc (or, for a low ball,
 * dropping all the way), then down to `yChao`, never hanging at the top.
 */
export function alturaNoVoo(t, m, y0, yPico, yChao) {
  if (t <= m.decola) return y0;
  if (t < m.toque) {
    const resta = (m.toque - t) / (m.toque - m.decola);
    if (yPico > y0) return yPico - (yPico - y0) * resta ** 2;
    const s = 1 - resta;
    return y0 - (y0 - yPico) * s * s;
  }
  if (t >= chegaAoChao(m, y0, yPico, yChao)) return yChao;
  const { v, h } = queda(m, y0, yPico);
  const dt = (t - m.toque) / m.lento;
  return Math.max(yChao, yPico - v * dt - h * dt * dt);
}
