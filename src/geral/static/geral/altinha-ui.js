// Altinha: the scene's plain maths (docs/features/altinha.md), no DOM and no Three.js, so node can
// test it (tests/test_altinha_ui_js.py): the seats round the circle, the camera that fits them,
// where the names go, the ball's flight, the keep-ups, the closing ring and why a ball fell.
// World: metres, the sand on y = 0, the sea to -z; you stand at +z with your back to the camera.
// Times are ms.

export const RAIO_BOLA = 0.13; // bola-3d.js criarBola
export const ALTURA = 1.95; // of a player with his hair, and a little air
const entre = (t, a, b) => (b === a ? (t >= b ? 1 : 0) : Math.min(1, Math.max(0, (t - a) / (b - a))));
const suave = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
const lerp = (a, b, k) => a + (b - a) * k;

// ---- the circle ----------------------------------------------------------------------------

/**
 * The seats, `[{x, z, yaw}]`, seat 0 (you) at the bottom and the others clockwise from your left,
 * everyone facing the middle. Wide on a wide screen, deep on a tall one. With an even circle
 * somebody is right across: you two step aside, so nobody hides anybody.
 */
export function lugares(n, aspecto) {
  const r = 1.75 + 0.165 * n;
  const largo = aspecto >= 1;
  const [rx, rz] = largo ? [r * (1.25 + 0.05 * n), r * 0.95] : [r * 0.95, r * (1.08 + 0.015 * n)];
  // even steps along the oval as the camera sees it (half as deep): even gaps on the screen
  const passos = 360;
  const andado = [0];
  for (let i = 1; i <= passos; i++) {
    const [a, b] = [(2 * Math.PI * (i - 1)) / passos, (2 * Math.PI * i) / passos];
    andado.push(andado[i - 1] + Math.hypot(rx * (Math.sin(b) - Math.sin(a)), 0.5 * rz * (Math.cos(b) - Math.cos(a))));
  }
  return Array.from({ length: n }, (_, i) => {
    const a = (2 * Math.PI * andado.findIndex((d) => d >= (andado[passos] * i) / n - 1e-9)) / passos;
    let x = -rx * Math.sin(a);
    const z = rz * Math.cos(a);
    if (n % 2 === 0) x += i === 0 ? (largo ? -0.75 : n === 2 ? -0.55 : -0.35) : 2 * i === n ? (largo ? (n > 6 ? 0.55 : 0.8) : n === 2 ? 0.7 : 0.5) : 0;
    // the crowded circles stack two on each side: the near one steps in, towards you
    if (n > 6 && (i === 1 || i === n - 1)) x *= n === 7 ? (largo ? 0.66 : 0.56) : largo ? 1 : 0.8;
    return { x, z, yaw: Math.atan2(-x, -z) };
  });
}

export const FRENTE = 0.54; // m from a player to the ball he works
/**
 * Where a player's ball comes down and is kept up: in front of him; yours beside you, on the `lado`
 * it comes from (-1 left, 1 right), so your back never hides it.
 */
export function coluna({ x, z, yaw }, eu = false, lado = 1) {
  return eu ? [x + 0.72 * lado, z + 0.02] : [x + FRENTE * Math.sin(yaw), z + FRENTE * Math.cos(yaw)];
}

// ---- the camera ----------------------------------------------------------------------------

export const FOV = 48; // degrees, vertical

/**
 * `p` [x, y, z] on a `w`×`h` px picture by camera `c` ({x, y, z, f}: `f`, radians it looks down):
 * [px, py, px per metre there].
 */
export function projetar(c, [x, y, z], w, h) {
  const [dy, dz, s, k] = [y - c.y, z - c.z, Math.sin(c.f), Math.cos(c.f)];
  const e = h / 2 / Math.tan((FOV * Math.PI) / 360) / (-dy * s - dz * k);
  return [w / 2 + (x - c.x) * e, h / 2 - (dy * k - dz * s) * e, e];
}

/** The nearest camera that holds every seat: `topo` (0-1) of the picture for the sky, `baixo` px under your feet for your name. */
export function enquadrar(lugs, w, h, { topo = 0.2, baixo = 46 } = {}) {
  const z0 = lugs[0].z;
  const c = { x: 0, y: 0, z: 0, f: 0 };
  const alto = 0.62 + 0.12 * entre(0.85 - w / h, 0, 0.4); // a tall picture is looked at from higher
  for (let d = 4.6; d < 30; d += 0.05) {
    c.z = z0 + d;
    c.y = alto * d + 0.55;
    let [a, b] = [0, 1.2];
    for (let i = 0; i < 24; i++) {
      c.f = (a + b) / 2;
      if (projetar(c, [0, 0, z0 + 0.15], w, h)[1] > h - baixo) a = c.f;
      else b = c.f;
    }
    const cabe = lugs.every((l) => {
      const [x, y, e] = projetar(c, [l.x, ALTURA, l.z], w, h);
      return x - 0.62 * e > 4 && x + 0.62 * e < w - 4 && y > h * topo;
    });
    if (cabe) break;
  }
  return c;
}

/** The box ([left, top, right, bottom], px) a player standing at a seat takes on the picture. */
export function caixa(c, { x, z }, w, h, meia = 0.36) {
  const [px, topo, e] = projetar(c, [x, ALTURA, z], w, h);
  return [px - meia * e, topo, px + meia * e, projetar(c, [x, 0, z], w, h)[1] + 0.06 * e];
}

/** How much two boxes overlap (px²). */
export const cruza = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));

/**
 * Where each name goes, `[[left, top], ...]`: over the head, else higher, else at the feet, the
 * first place that touches nobody and no other name; yours under your feet. `tam`:
 * each name's [width, height] in px.
 */
export function rotulos(c, lugs, tam, w, h) {
  const corpos = lugs.map((l) => caixa(c, l, w, h, 0.48)); // with the room to lean and turn
  const postos = [];
  const caixas = [];
  // yours first (it has one place), then from the back: the near ones have room to give way
  const ordem = lugs.map((_, i) => i).sort((a, b) => (a && b ? lugs[a].z - lugs[b].z : a - b));
  for (const i of ordem) {
    const [lw, lh] = tam[i];
    const [e, t, d, b] = corpos[i];
    const meio = (e + d) / 2;
    const lugar = (x, y) => [Math.min(w - lw - 3, Math.max(3, x)), Math.min(h - lh - 2, Math.max(2, y))];
    const acima = [0, 0.5, 1, 1.5].flatMap((k) => [0, -0.35, 0.35].map((s) => lugar(meio - lw / 2 + s * lw, t - lh - 0.12 * (b - t) - 3 - k * lh)));
    const lados = [lugar(e - lw - 2, b - lh), lugar(d + 2, b - lh)];
    const opcoes = i === 0 ? [lugar(meio - lw / 2, b)] : [...acima, lugar(meio - lw / 2, b + 1), ...lados];
    const custo = ([x, y]) => {
      const cx = [x, y, x + lw, y + lh];
      return corpos.reduce((s, o) => s + cruza(cx, o), 0) + caixas.reduce((s, o) => s + 3 * cruza(cx, o), 0);
    };
    const melhor = opcoes.reduce((m, o) => (custo(o) < custo(m) - 0.5 ? o : m));
    postos[i] = melhor;
    caixas.push([melhor[0], melhor[1], melhor[0] + lw, melhor[1] + lh]);
  }
  return postos;
}

// ---- the ball ------------------------------------------------------------------------------

export const GOLPE_MS = 80; // from the tap to the body on the ball
export const SOBRA_MS = 100; // after the margin, until a ball nobody touched is on the sand
const QUEDA_MS = 260; // which takes it this long at least, however small the margin
const saida = (T) => Math.min(140, 0.2 * T); // the kick that sends it, inside the flight's time
export const VIRA_MS = 260; // a feint's turn

/** How high the ball is when the ring closes, each its own: within reach of the thigh and the chest. */
export const alturaDaBola = (numero) => [1.22, 1.34, 1.18, 1.3, 1.26][(((numero * 3) % 5) + 5) % 5];

/** The part that meets a ball at height `y`. */
export const parteDoCorpo = (y) => (y > 1.62 ? "cabeca" : y > 1.2 ? "peito" : y > 0.86 ? "coxa" : "pe");

// The tricks: the ball's height each may meet it at, and its shout.
export const TRUQUES = {
  letra: [0.34, 0.5, "De letra!"],
  calcanhar: [0.62, 0.8, "De calcanhar!"],
  ombro: [1.36, 1.56, "De ombro!"],
};
/**
 * The trick of ball `numero` for `jogador` tapped `erro` ms off: drawn from the ball, among the ones
 * within its reach (a ball still high asks for the shoulder, a low one for a foot). The same on every screen.
 */
export function truque(numero, jogador = 0, erro = 0) {
  const cabem = erro < -45 ? ["ombro"] : erro > 25 ? ["letra", "calcanhar"] : Object.keys(TRUQUES);
  return cabem[(numero + Math.floor(numero / 3) + 2 * jogador) % cabem.length];
}

/**
 * When and where a control tapped `t` ms into the flight meets the ball: {parte, tc (ms of the
 * flight), sobe: m the ball is lifted by then}. He lets it come down to the part he chose; one that
 * is already under it is brought to it, little by little.
 */
export function encontro(voo, t, dominio, qual) {
  const y0 = bolaNoVoo(voo, t + GOLPE_MS)[1];
  const parte = dominio === "efeito" ? qual : dominio === "peito" ? "peito" : y0 > 0.8 ? "coxa" : "pe";
  const [baixo, alto] = TRUQUES[parte] ?? { peito: [0.88, 1.42], coxa: [0.88, 1.14], pe: [RAIO_BOLA, 0.8] }[parte];
  const [cedo, tarde] = { efeito: [150, 300], peito: [130, 230], simples: [GOLPE_MS, 230] }[dominio];
  let tc = t + cedo;
  while (tc < t + tarde && bolaNoVoo(voo, tc)[1] > alto) tc += 5;
  const y = bolaNoVoo(voo, tc)[1];
  return { parte, tc, sobe: Math.min(alto, Math.max(baixo, y)) - y };
}

/**
 * A flight: from `de` [x, y, z] to the column `para` [x, z], `T` ms long and `folga` ms of margin;
 * `altura`, where the ring closes; `rola` [x, z], which way it rolls once on the sand; `volta` [x, z],
 * how far (m) it goes round whoever sends it, when he stands in its way. `virar` turns it to another column (the feint).
 */
export function planejar({ de, para, T, folga, altura, especial = null, vento = 0, rola = [0, 0], volta = [0, 0] }) {
  const s = saida(T);
  const tv = (T - s) / 1000;
  const A = Math.min(1.25, Math.max(0.42, 0.95 * tv)) * (especial === "matador" ? 0.6 : 1);
  const h = altura;
  const v = Math.max(0.6, (4 * A - (h - de[1])) / tv); // m/s down when the ring closes
  const fim = Math.max(QUEDA_MS, folga + SOBRA_MS) / 1000;
  return { de: [...de], para: [...para], antes: null, vira: 0, saida: s, T, A, h, v, fim, c: (v * fim - (h - RAIO_BOLA)) / (fim * fim), especial, vento, rola: [...rola], volta: [...volta], expo: 1.8 };
}

/** The feint, `t` ms into the flight: from where it seemed to go to `para`. */
export function virar(voo, para, t, rola = voo.rola) {
  return { ...voo, antes: voo.para, para: [...para], vira: t, rola: [...rola] };
}

/** The bounces on the sand, `s` seconds after it lands: [height over the sand, how far it rolled 0-1]. */
export function quique(s) {
  let y = 0;
  let t = s;
  for (const v of [2.5, 1.3, 0.6]) {
    const dura = (2 * v) / 9.8;
    if (t < dura) {
      y = v * t - 4.9 * t * t;
      break;
    }
    t -= dura;
  }
  return [y, 1 - Math.exp(-2.2 * s)];
}

/** Where the ball is `t` ms after the launch, into `o` [x, y, z]: the flight, past the ring, the sand. */
export function bolaNoVoo(voo, t, o = [0, 0, 0]) {
  const { de, para, antes, T, A, h, v, fim, c } = voo;
  const u = entre(t, voo.saida, T);
  const s = 1 - (1 - u) ** voo.expo;
  const k = antes ? suave(entre(t, voo.vira, voo.vira + VIRA_MS)) : 1;
  const alvoX = antes ? lerp(antes[0], para[0], k) : para[0];
  const alvoZ = antes ? lerp(antes[1], para[1], k) : para[1];
  o[0] = lerp(de[0], alvoX, s);
  o[2] = lerp(de[2], alvoZ, s);
  // across the flight: the wind's push and the taker's curl, both gone at the end
  const dx = alvoX - de[0];
  const dz = alvoZ - de[2];
  const n = Math.hypot(dx, dz) || 1;
  const lado = voo.vento * 0.3 * Math.sin(Math.PI * u) + (voo.especial === "cobrador" ? 0.5 * Math.sin(2 * Math.PI * u) * (1 - 0.4 * u) : 0);
  o[0] += (-dz / n) * lado;
  o[2] += (dx / n) * lado;
  const contorna = Math.sin(Math.PI * entre(u, 0, 0.5)) ** 2;
  o[0] += voo.volta[0] * contorna;
  o[2] += voo.volta[1] * contorna;
  if (t <= T) o[1] = lerp(de[1], h, u) + 4 * A * u * (1 - u);
  else {
    const d = (t - T) / 1000;
    if (d < fim) o[1] = Math.max(RAIO_BOLA, h - v * d + c * d * d);
    else {
      const [y, andou] = quique(d - fim);
      o[1] = RAIO_BOLA + y;
      o[0] += voo.rola[0] * 0.3 * andou;
      o[2] += voo.rola[1] * 0.3 * andou;
    }
  }
  return o;
}

/** ms after the launch when a ball nobody touches lands. */
export const cai = (voo) => voo.T + voo.fim * 1000;

export const PRIMEIRO_MS = 640; // from the control to the first keep-up
export const PASSO_MS = 540; // then one each
const ALTO_PE = 0.5; // the ball's height on the boot

/** Which keep-up is the last one hit `ms` after the control: 0 is the control itself. */
export const toqueNoAr = (ms) => (ms < PRIMEIRO_MS ? 0 : 1 + Math.floor((ms - PRIMEIRO_MS) / PASSO_MS));
/** When keep-up `k` is hit, ms after the control. */
export const horaDoToque = (k) => (k <= 0 ? 0 : PRIMEIRO_MS + (k - 1) * PASSO_MS);
/** Where keep-up `k` is hit round the column [x, z]: a poor control wanders. */
export function pontoDoToque(k, col, ruim) {
  const e = ruim ? 0.13 : 0.035;
  return [col[0] + e * Math.sin(k * 2.4), ALTO_PE + (ruim ? 0.05 * Math.sin(k * 1.7) : 0), col[1] + 0.6 * e * Math.cos(k * 2.4)];
}
/** The ball kept up, `ms` after the control at `de` [x, y, z], over column `col`. */
export function bolaNoAr(ms, de, col, ruim = false, o = [0, 0, 0]) {
  const k = toqueNoAr(ms);
  const a = k ? pontoDoToque(k, col, ruim) : de;
  const b = pontoDoToque(k + 1, col, ruim);
  const u = entre(ms, horaDoToque(k), horaDoToque(k + 1));
  const alto = k ? 0.42 : Math.max(0.3, 0.62 - 0.25 * (de[1] - ALTO_PE));
  o[0] = lerp(a[0], b[0], u);
  o[1] = lerp(a[1], b[1], u) + 4 * alto * u * (1 - u);
  o[2] = lerp(a[2], b[2], u);
  return o;
}

// ---- the ring ------------------------------------------------------------------------------

const ABRE = 3.4; // of its radius, a second before the ball
/** The ring's radius when a tap starts to count: from there to the target, the window as it is. */
export const janela = (folga) => 1 + (ABRE * folga) / 1000;

/**
 * The closing ring `t` ms into a flight of `T`: {r: its radius over the target's, pode: whether a
 * tap counts, some: hidden by the folclórico}. The cobrador's breathes, to fool the eye.
 */
export function aro(t, T, folga, especial = null, calmo = false) {
  const resta = (T - t) / 1000;
  let r = resta > 0 ? 1 + ABRE * resta : 1 + 1.5 * resta;
  if (especial === "cobrador") r += (calmo ? 0.2 : 0.42) * Math.sin(t / 59) * Math.min(1, Math.max(0, resta * 3));
  return { r: Math.max(0.45, r), pode: Math.abs(T - t) <= folga, some: especial === "folclorico" && t > 0.35 * T };
}

// ---- words ---------------------------------------------------------------------------------

export const DOMINIOS = { peito: ["Tentou de peito", "de peito o tempo é menor"], efeito: ["Tentou de efeito", "de efeito é quase na hora certa"] };
export const NOTAS = { perfeito: "Perfeito", bom: "Boa", facil: "Na canela" };
export const GRITOS = { matador: "Bomba", driblador: "Finta", folclorico: "Cadê o círculo?", cobrador: "Com efeito", maestro: "Mansinha", paredao: "Segurou" };
const GOLPES = { matador: (de) => `era uma bomba de ${de}`, cobrador: (de) => `era uma bola com efeito de ${de}`, folclorico: (de) => `${de} sumiu com o círculo`, driblador: (de) => `foi uma finta de ${de}` };
export const segundos = (ms) => `${(Math.abs(ms) / 1000).toFixed(2).replace(".", ",")} s`;

/**
 * Why a ball fell: {titulo, quanto, golpe}. `de` is who sent it; `meu`: the one who dropped it
 * is reading.
 */
export function porque({ motivo, erro_ms, qualidade, especial, segurou = false, dominio = "simples" }, { nome, de, meu }) {
  const titulo = segurou ? "Segurou!" : meu ? { cedo: "Cedo!", tarde: "Tarde!", sem_toque: "Não tocou!" }[motivo] : `${nome} deixou cair`;
  const quem = meu ? "Você tocou" : "Tocou";
  const [tentou, menor] = DOMINIOS[dominio] ?? [];
  const quanto = tentou ? `${tentou} e tocou ${segundos(erro_ms)} ${motivo === "cedo" ? "antes" : "depois"}: ${menor}` : motivo === "sem_toque" ? (meu ? "A bola passou e você não tocou" : "Nem tocou na bola") : `${quem} ${segundos(erro_ms)} ${motivo === "cedo" ? "antes" : "depois"} da hora`;
  return { titulo, quanto, golpe: GOLPES[especial]?.(de) ?? (qualidade === "perfeito" ? `era uma bola venenosa de ${de}` : "") };
}
