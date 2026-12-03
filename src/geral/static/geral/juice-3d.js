// The kick's juice (dev, 2026-12-02), shared by Mano a Mano and Garrincha: the hit-stop on the
// kicker's boot, clods and dust off the grass, the crowd jumping, the post ringing. Cosmetic
// only: the ball, its arrival and the keeper's dive keep their times. Pure functions of the
// clock (ms, performance.now()), so both browsers draw the same frame; tests in
// tests/test_juice_js.py. With `calmo` (prefers-reduced-motion) the extras go: no hit-stop, no
// particles, no shake, the crowd still.
import * as THREE from "../vendor/three/three.module.js";

/** ms the kicker's pose all but stops on the ball, and by when it has caught up again. */
export const PARADA = 50;
export const ALCANCA = 200;

/**
 * The time the kicker's pose is drawn at, for `t` (ms): the clock itself, except just after
 * the strike `tGolpe`, where it crawls (a quarter speed) for PARADA ms and then runs a little
 * fast to be back on it at ALCANCA. Continuous and never going back, `tGolpe` itself is kept:
 * the boot still meets the ball at the strike.
 */
export function tempoDoBatedor(t, tGolpe, { calmo = false, lento = 1 } = {}) {
  if (calmo || !Number.isFinite(tGolpe) || t <= tGolpe) return t;
  const x = (t - tGolpe) / lento;
  if (x >= ALCANCA) return t;
  const lenta = 0.25 * PARADA;
  const y = x < PARADA ? 0.25 * x : lenta + ((x - PARADA) * (ALCANCA - lenta)) / (ALCANCA - PARADA);
  return tGolpe + y * lento;
}

// ---- clods and dust ------------------------------------------------------------------------

const acaso = (semente) => {
  let a = semente >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const GRAMA = [0x2f7d3e, 0x3e9150, 0x245f2f];
const TERRA = [0x6b4f2e, 0x8a6b42];
const POEIRA = [0xe0cfa8, 0xcdb88e];
export const TORROES = 12;

/**
 * The bits a moment throws up, `semente` drawn: `tipo` "chute" (grass and earth off the boot,
 * forward along `[dx, dz]` and up), "pisada" (a little dust at the plant foot) or "queda" (the
 * keeper landing: dust out to the sides). [{v: [vx, vy, vz] m/s, cor, tam (m), vida (ms),
 * poeira (drifts and slows instead of falling)}].
 */
export function torroes(semente, tipo, [dx, dz] = [0, -1]) {
  const r = acaso(semente);
  const s = (a) => (r() - 0.5) * 2 * a;
  const n = tipo === "chute" ? TORROES : tipo === "queda" ? 10 : 6;
  return Array.from({ length: n }, (_, i) => {
    if (tipo === "chute") {
      const terra = i % 3 === 0;
      const vel = 1.2 + r() * 2.2;
      return {
        v: [dx * vel + s(0.9), 1.3 + r() * 1.9, dz * vel + s(0.9)],
        cor: terra ? TERRA[i % 2] : GRAMA[i % 3],
        tam: 0.025 + r() * 0.03,
        vida: 520 + r() * 260,
        poeira: false,
      };
    }
    const a = r() * Math.PI * 2;
    const vel = tipo === "queda" ? 0.8 + r() * 1.0 : 0.25 + r() * 0.35;
    return {
      v: [Math.cos(a) * vel, 0.25 + r() * (tipo === "queda" ? 0.6 : 0.3), Math.sin(a) * vel],
      cor: POEIRA[i % 2],
      tam: (tipo === "queda" ? 0.16 : 0.12) + r() * 0.08,
      vida: 380 + r() * 260,
      poeira: true,
    };
  });
}

/**
 * Where bit `p` is `ms` after it was thrown (relative to where it was thrown from, m) and how
 * much is left of it (0-1: it shrinks away): clods fall and stop on the grass; dust slows,
 * hangs and swells.
 */
export function torraoEm(p, ms) {
  if (ms < 0 || ms >= p.vida) return { pos: [0, 0, 0], resta: 0 };
  const s = ms / 1000;
  const [vx, vy, vz] = p.v;
  if (p.poeira) {
    const k = (1 - Math.exp(-4 * s)) / 4; // slowed by the air
    return { pos: [vx * k, Math.max(0, vy * k), vz * k], resta: 1 - ms / p.vida, cresce: 1 + 2.2 * (ms / p.vida) };
  }
  // falling: until it lands, then it lies still
  const tChao = (2 * vy) / 9.8;
  const ss = Math.min(s, tChao);
  return { pos: [vx * ss, Math.max(0, vy * ss - 4.9 * ss * ss), vz * ss], resta: 1 - Math.max(0, (ms - p.vida * 0.6) / (p.vida * 0.4)), cresce: 1 };
}

/** A soft round puff (white centre, faded edge): the dust's sprite, tinted per instance. */
function texturaPuff() {
  const N = 64;
  const c = document.createElement("canvas");
  c.width = c.height = N;
  const ctx = c.getContext("2d");
  const g = ctx.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N / 2);
  g.addColorStop(0, "rgba(255,255,255,0.75)");
  g.addColorStop(0.5, "rgba(255,255,255,0.32)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, N, N);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/**
 * The scene's bits: one instanced mesh for the clods, one of soft sprites for the dust.
 * `mostrar(t, nuvens, camera)` draws the bursts ({t0, origem: Vector3, semente, tipo, dir}) as
 * of `t`, the dust turned to `camera`.
 */
export function criarTorroes(cena) {
  const MAX = 48;
  const caixas = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0xffffff }), MAX);
  const puffs = new THREE.InstancedMesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.MeshBasicMaterial({ map: texturaPuff(), transparent: true, depthWrite: false }),
    MAX,
  );
  for (const m of [caixas, puffs]) {
    m.frustumCulled = false;
    m.count = 0;
    cena.add(m);
  }
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const e = new THREE.Euler();
  const pos = new THREE.Vector3();
  const sc = new THREE.Vector3();
  const cor = new THREE.Color();
  const cache = new Map();
  return {
    mostrar(t, nuvens = [], camera = null) {
      const n0 = { caixas: 0, puffs: 0 };
      for (const n of nuvens) {
        const chave = `${n.tipo}:${n.semente}:${n.dir?.join(",")}`;
        if (!cache.has(chave)) cache.set(chave, torroes(n.semente, n.tipo, n.dir));
        cache.get(chave).forEach((p, i) => {
          const qual = p.poeira ? "puffs" : "caixas";
          const malha = p.poeira ? puffs : caixas;
          const k = n0[qual];
          if (k >= MAX) return;
          const ms = t - n.t0;
          const { pos: d, resta, cresce } = torraoEm(p, ms);
          if (resta <= 0) return;
          pos.set(n.origem.x + d[0], n.origem.y + d[1] + p.tam / 2, n.origem.z + d[2]);
          if (p.poeira) {
            // swells, then thins away (it can only fade by shrinking: one material for all)
            q.copy(camera ? camera.quaternion : q.identity());
            sc.setScalar(p.tam * cresce * Math.min(1, resta * 2.5));
          } else {
            q.setFromEuler(e.set(ms * 0.012 * (i % 2 ? 1 : -1), i, ms * 0.009));
            sc.setScalar(p.tam * Math.min(1, resta * 1.5));
          }
          m.compose(pos, q, sc);
          malha.setMatrixAt(k, m);
          malha.setColorAt(k, cor.setHex(p.cor));
          n0[qual] = k + 1;
        });
      }
      for (const [qual, malha] of [["caixas", caixas], ["puffs", puffs]]) {
        malha.count = n0[qual];
        malha.instanceMatrix.needsUpdate = true;
        if (malha.instanceColor) malha.instanceColor.needsUpdate = true;
      }
    },
  };
}

// ---- the crowd and the post ----------------------------------------------------------------

const ENVELOPE = {
  // [height (m), up (ms), held until (ms), gone by (ms)]
  gol: [0.32, 160, 1900, 3200],
  defesa: [0.16, 200, 900, 1900],
  trave: [0.12, 120, 500, 1400],
  fora: [0.1, 200, 600, 1500],
  barreira: [0.06, 200, 500, 1200],
};

/** How high the crowd jumps (m) `ms` after the ball arrives with `resultado`. */
export function reacaoDaTorcida(ms, resultado, { calmo = false } = {}) {
  const e = ENVELOPE[resultado];
  if (!e || !(ms > 0)) return 0;
  const [h, sobe, segura, some] = e;
  const k = ms < sobe ? ms / sobe : ms < segura ? 1 : Math.max(0, 1 - (ms - segura) / (some - segura));
  return calmo ? 0 : h * k * k * (3 - 2 * k); // (a whole stand bouncing: none with less motion)
}

/**
 * The post ringing `dt` s after the ball hits it: {desvio (m, the frame's sideways shake),
 * camera (m, the picture's jolt)}; still with `calmo`.
 */
export function tremorDaTrave(dt, { calmo = false } = {}) {
  if (calmo || !(dt >= 0) || dt > 0.6) return { desvio: 0, camera: 0 };
  return { desvio: 0.07 * Math.exp(-7 * dt) * Math.sin(55 * dt), camera: dt < 0.25 ? 0.05 * (1 - dt / 0.25) : 0 };
}

/**
 * The kick's bursts, as `criarTorroes().mostrar` takes them: the clods off the boot at the
 * strike, thrown towards where the ball goes, and a puff at the plant foot just before. Seeded
 * by where the ball goes, so both browsers throw the same ones. [] with `calmo`.
 */
export function nuvensDoChute(tl, bolaEm, { calmo = false } = {}) {
  if (calmo || !tl.voo || !Number.isFinite(tl.tGolpe)) return [];
  const c = tl.voo.chegada;
  const dx = c.x - bolaEm.x;
  const dz = c.z - bolaEm.z;
  const n = Math.hypot(dx, dz) || 1;
  const semente = Math.round(Math.abs(c.x * 1000 + c.y * 37 + bolaEm.z * 11));
  const chao = (v) => new THREE.Vector3(v.x, 0, v.z);
  return [
    { tipo: "chute", t0: tl.tGolpe, origem: chao(bolaEm), semente, dir: [dx / n, dz / n] },
    ...(tl.plantio ? [{ tipo: "pisada", t0: tl.tGolpe - 60 * (tl.lento ?? 1), origem: chao(tl.plantio), semente: semente + 1 }] : []),
  ];
}

/** When the keeper lands (page clock): his pose's `tl.pouso` (his clock) past the save's hold. */
export const quandoCai = (tl) => (tl.pouso ? tl.pouso + (tl.mergulho?.pausa ?? 0) : null);

/** The keeper's landing as a burst, from where he came down. */
export function nuvemDaQueda(tl, ondeCaiu, { calmo = false } = {}) {
  const t0 = quandoCai(tl);
  if (calmo || !t0) return null;
  return { tipo: "queda", t0, origem: new THREE.Vector3(ondeCaiu.x, 0, ondeCaiu.z), semente: Math.round(t0) };
}
