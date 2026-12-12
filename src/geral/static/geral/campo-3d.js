// The shared 3D set (Mano a Mano and the Geral's other 3D games): the palette, the pitch,
// the goal and its net, the concrete bowl with its crowd and lamp rigs, the cartoon burst.
// World: metres. Goal line on z = 0, the mouth from x = -3.66 to 3.66, crossbar at 2.44;
// the pitch runs towards +z.
import * as THREE from "../vendor/three/three.module.js";

const COR = {
  board: 0x0b0b0a,
  lamp: 0xffc21a,
  concreto: 0x8e8b84,
  concretoLt: 0xb9b5ac,
  concretoEsc: 0x4a4843,
  papel: 0xefe4cc,
  gramado: 0x1f7a3d,
  gramado2: 0x248a46,
  tinta: 0x14231a,
  tintaSoft: 0x3f3c36,
  giz: 0xf1f5ec,
  pele: 0xa47450,
};

const GOL = { meia: 3.66, altura: 2.44, fundo: 2.0 };
const MARCA_PENALTI = 11;

const lambert = (cor) => new THREE.MeshLambertMaterial({ color: cor, flatShading: true });
const basico = (cor) => new THREE.MeshBasicMaterial({ color: cor });

/** Light colour? (for the number: dark on light shirts, light on dark ones). */
function claro(css) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(css.slice(i, i + 2), 16) / 255);
  return 0.299 * r + 0.587 * g + 0.114 * b > 0.55;
}

// ---------------------------------------------------------------------------------------
// The set: pitch, goal and net, the old concrete bowl with its crowd and lamp rigs.

function caixa(w, h, d, mat, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  m.position.set(x, y, z);
  return m;
}

/**
 * A cartoon burst: `n` short rays around a unit circle, flat, drawn over everything. The caller
 * places it, turns it to the camera, scales it and fades it (`material.opacity`).
 */
function estouro(cor, n) {
  const pos = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2 + 0.2;
    const [c, s] = [Math.cos(a), Math.sin(a)];
    const [px, py] = [-s * 0.07, c * 0.07]; // half the ray's width, across it
    const p = (r, k) => [c * r + px * k, s * r + py * k, 0];
    pos.push(...p(1, -1), ...p(1.7, -1), ...p(1.7, 1), ...p(1, -1), ...p(1.7, 1), ...p(1, 1));
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: cor, transparent: true, depthTest: false, side: THREE.DoubleSide }));
  m.renderOrder = 11;
  m.visible = false;
  return m;
}

/** A small seeded generator (mulberry32): the same grass on every load and in both browsers. */
function sorteio(semente) {
  let a = semente >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// The grass is one plane: a canvas tile of two mowing stripes (10.5 m) with blades and grain
// painted in, repeated over the pitch, times vertex colours for the big, slow variation (worn
// patches, damp ones, a darker edge by the stands), so the tile never reads as a pattern.
const LISTRA = 5.25;
function texturaGrama(corte = "listras") {
  const N = 256;
  const tela = document.createElement("canvas");
  tela.width = tela.height = N;
  const ctx = tela.getContext("2d");
  const acaso = sorteio(1950);
  // The stripes a touch further apart than the flat ones were: the grain eats some contrast.
  const [esc, cla] = [new THREE.Color(COR.gramado).multiplyScalar(0.94), new THREE.Color(COR.gramado2).multiplyScalar(1.06)];
  ctx.fillStyle = `#${esc.getHexString()}`;
  ctx.fillRect(0, 0, N, N);
  ctx.fillStyle = `#${cla.getHexString()}`;
  if (corte === "xadrez") {
    // mown both ways: the squares where the two passes lean the same way
    ctx.fillRect(0, N / 2, N / 2, N / 2);
    ctx.fillRect(N / 2, 0, N / 2, N / 2);
  } else ctx.fillRect(0, N / 2, N, N / 2);
  // Blades: short strokes along the mowing, a shade either way of their stripe.
  for (let i = 0; i < 9000; i++) {
    const x = acaso() * N;
    const y = acaso() * N;
    const claro = acaso() < 0.5;
    ctx.fillStyle = claro ? "rgba(190,235,150,0.06)" : "rgba(0,30,10,0.09)";
    ctx.fillRect(x, y, 1, 1 + acaso() * 2);
  }
  // Grain: one random tint per pixel, small.
  const img = ctx.getImageData(0, 0, N, N);
  for (let i = 0; i < img.data.length; i += 4) {
    const k = 1 + (acaso() - 0.5) * 0.07;
    img.data[i] *= k;
    img.data[i + 1] *= k;
    img.data[i + 2] *= k;
  }
  ctx.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(tela);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  // the plane's uv are in tiles (metres / 2 LISTRA), so a turn keeps the stripes square
  t.center.set(0, 0);
  if (corte === "diagonal") t.rotation = Math.PI / 4;
  return t;
}

// The wear of the game, painted on the grass (dev, 2026-12-02): around the spot, the run-ups'
// stud marks, the plant foot's scuffs, divots with their clod beside; on the goal line, where
// keepers pace and dive, scrapes along it. Seeded by the match: a new pitch, new marks.
const MARCAS = { spot: [4.6, 4.6, 0, MARCA_PENALTI + 0.9, 256, 256], linha: [8.4, 1.8, 0, 0.75, 512, 110] };

function pintarMarcas(ctx, w, h, onde, acaso) {
  const [lw, lh] = MARCAS[onde];
  const px = w / lw; // px per metre
  // canvas: x across (world x), top towards the goal (world -z)
  const P = (x, z) => [(x + lw / 2) * px, (z + lh / 2) * px];
  const terra = (a) => `rgba(92,70,42,${a})`;
  const mancha = (x, z, rx, rz, a) => {
    const [cx, cy] = P(x, z);
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rx * px);
    g.addColorStop(0, terra(a));
    g.addColorStop(1, terra(0));
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(1, rz / rx);
    ctx.translate(-cx, -cy);
    ctx.fillStyle = g;
    ctx.fillRect(cx - rx * px, cy - rx * px, 2 * rx * px, 2 * rx * px);
    ctx.restore();
  };
  // A boot's print: six studs (four under the ball of the foot, two at the heel), turned `a`.
  const pegada = (x, z, a, forca) => {
    const [cx, cy] = P(x, z);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(a);
    ctx.fillStyle = `rgba(48,36,22,${0.24 + 0.28 * forca})`;
    for (const [sx, sy] of [[-0.035, -0.1], [0.035, -0.1], [-0.04, -0.04], [0.04, -0.04], [-0.03, 0.09], [0.03, 0.09]]) {
      ctx.beginPath();
      ctx.arc(sx * px, sy * px, Math.max(1, 0.014 * px), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  };
  // A divot: a torn crescent of earth, the clod of turf flipped beside it.
  const tufo = (x, z, a, tam) => {
    const [cx, cy] = P(x, z);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(a);
    ctx.fillStyle = "rgba(70,50,28,0.85)";
    ctx.beginPath();
    ctx.ellipse(0, 0, tam * 0.5 * px, tam * 0.22 * px, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(26,92,44,0.95)";
    ctx.beginPath();
    ctx.ellipse(tam * 0.15 * px, -tam * 0.5 * px, tam * 0.3 * px, tam * 0.16 * px, 0.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };
  const risco = (x, z, comp, a, larg) => {
    const [cx, cy] = P(x, z);
    ctx.strokeStyle = terra(0.32);
    ctx.lineWidth = larg * px;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(a) * comp * px, cy + Math.sin(a) * comp * px);
    ctx.stroke();
  };
  const s = (a) => (acaso() - 0.5) * 2 * a;
  if (onde === "spot") {
    const z0 = -0.9; // the spot, in the patch's own z (its centre is 0.9 m behind it)
    mancha(0, z0 + 0.35, 1.25, 1.6, 0.22);
    mancha(s(0.2), z0, 0.45, 0.4, 0.35);
    // Run-ups from both sides, each a trail of prints coming in at an angle.
    for (let r = 0; r < 4; r++) {
      const lado = r % 2 ? 1 : -1;
      const ang = lado * (0.25 + acaso() * 0.45);
      for (let k = 0; k < 4; k++) {
        const d = 0.45 + k * 0.42 + s(0.05);
        pegada(-lado * 0.18 + Math.sin(ang) * d + s(0.04), z0 + 0.15 + Math.cos(ang) * d, -ang + s(0.15), 1 - k / 6);
      }
    }
    // The plant foot, beside the ball, either side: scuffed hard, some of it torn.
    for (let i = 0; i < 5; i++) {
      const lado = acaso() < 0.65 ? -1 : 1;
      pegada(lado * (0.22 + s(0.06)), z0 + 0.04 + s(0.12), s(0.35), 1);
      risco(lado * (0.22 + s(0.05)), z0 + 0.1 + s(0.1), 0.08 + acaso() * 0.1, -Math.PI / 2 + s(0.4), 0.025);
    }
    for (let i = 0; i < 3; i++) tufo(s(0.6), z0 + 0.1 + acaso() * 1.4, s(1.2), 0.1 + acaso() * 0.06);
  } else {
    mancha(0, 0, 3.2, 0.7, 0.3);
    // The keeper's line: scrapes along it, studs where he set and pushed off.
    for (let i = 0; i < 14; i++) risco(s(2.6), -0.55 + acaso() * 0.5, 0.15 + acaso() * 0.35, s(0.2) + (acaso() < 0.5 ? 0 : Math.PI), 0.03);
    for (let i = 0; i < 14; i++) pegada(s(2.8), -0.45 + acaso() * 0.6, s(0.6), acaso());
    for (let i = 0; i < 3; i++) tufo(s(2.4), -0.2 + acaso() * 0.6, s(1.5), 0.1 + acaso() * 0.05);
  }
}

/** The chalk's grain: a little broken, a little uneven, along the line (v) and across it (u). */
function texturaCal() {
  const acaso = sorteio(1904);
  const t = tela(16, 128, (ctx, w, h) => {
    const img = ctx.createImageData(w, h);
    for (let i = 0; i < img.data.length; i += 4) {
      const v = 225 + acaso() * 30;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
      img.data[i + 3] = 255 * (acaso() < 0.12 ? 0.55 : 0.85 + acaso() * 0.15);
    }
    ctx.putImageData(img, 0, 0);
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

// The grass's shade by the match (estadioDaPartida's `tom`): a multiplier over the map.
const TOM_GRAMA = { verde: [1, 1, 1], viva: [0.94, 1.06, 0.94], seca: [1.07, 1.01, 0.86], escura: [0.88, 0.93, 0.9] };

/** Smooth value noise in [0, 1] over the plane, a few octaves (for the vertex colours). */
function ruido(semente) {
  const acaso = sorteio(semente);
  const T = 64;
  const tab = Float32Array.from({ length: T * T }, acaso);
  const v = (i, j) => tab[(((j % T) + T) % T) * T + (((i % T) + T) % T)];
  const suave = (t) => t * t * (3 - 2 * t);
  const um = (x, y) => {
    const [i, j] = [Math.floor(x), Math.floor(y)];
    const [fx, fy] = [suave(x - i), suave(y - j)];
    const a = v(i, j) + (v(i + 1, j) - v(i, j)) * fx;
    const b = v(i, j + 1) + (v(i + 1, j + 1) - v(i, j + 1)) * fx;
    return a + (b - a) * fy;
  };
  return (x, y) => um(x, y) * 0.55 + um(x * 2.3 + 17, y * 2.3 + 5) * 0.3 + um(x * 5.1 + 3, y * 5.1 + 29) * 0.15;
}

/**
 * The grass's relief (CORPO_NOVO's scene): a normal map of tufts, one canvas for every pitch.
 * Tufts a hand wide, not blades: finer, they would shimmer far off (each one under a pixel).
 */
let RELEVO_GRAMA = null;
function relevoDaGrama(anisotropia) {
  if (RELEVO_GRAMA) return RELEVO_GRAMA;
  const N = 256;
  const tela = document.createElement("canvas");
  tela.width = tela.height = N;
  const g = tela.getContext("2d");
  const alt = new Float32Array(N * N);
  const r = sorteio(0x9a55);
  for (let i = 0; i < 900; i++) {
    // a tuft: a soft bump, a little longer down the cut than across
    const [cx, cy, raio] = [r() * N, r() * N, 3 + r() * 5];
    for (let y = -12; y <= 12; y++)
      for (let x = -8; x <= 8; x++) {
        const d = (x / raio) ** 2 + (y / (raio * 1.5)) ** 2;
        if (d < 1) alt[((Math.floor(cy + y) + N) % N) * N + ((Math.floor(cx + x) + N) % N)] += (1 - d) ** 2;
      }
  }
  const img = g.createImageData(N, N);
  const h = (x, y) => alt[((y + N) % N) * N + ((x + N) % N)];
  for (let y = 0; y < N; y++)
    for (let x = 0; x < N; x++) {
      const dx = (h(x + 1, y) - h(x - 1, y)) * 1.2;
      const dy = (h(x, y + 1) - h(x, y - 1)) * 1.2;
      const l = Math.hypot(dx, dy, 1);
      const i = (y * N + x) * 4;
      img.data[i] = ((-dx / l) * 0.5 + 0.5) * 255;
      img.data[i + 1] = ((dy / l) * 0.5 + 0.5) * 255;
      img.data[i + 2] = ((1 / l) * 0.5 + 0.5) * 255;
      img.data[i + 3] = 255;
    }
  g.putImageData(img, 0, 0);
  RELEVO_GRAMA = new THREE.CanvasTexture(tela);
  RELEVO_GRAMA.wrapS = RELEVO_GRAMA.wrapT = THREE.RepeatWrapping;
  RELEVO_GRAMA.repeat.set(24, 24); // per tile of two stripes: a tuft every ~10 cm
  RELEVO_GRAMA.anisotropy = anisotropia;
  return RELEVO_GRAMA;
}

/** The pitch; `relevo`: the grass's normal map (CORPO_NOVO's scene). */
function montarGramado(cena, anisotropia = 1, { relevo = false } = {}) {
  const g = new THREE.Group();
  const [Z0, LARG, COMP] = [-8, 84, 24 * LISTRA]; // from behind the goal to past the far end
  const geo = new THREE.PlaneGeometry(LARG, COMP, 56, 80).rotateX(-Math.PI / 2).translate(0, 0, Z0 + COMP / 2);
  const pos = geo.attributes.position;
  const cores = new Float32Array(pos.count * 3);
  const manchas = ruido(7);
  // The bare, sandy patches where the game is played: a multiplier (linear) that turns the
  // grass's green into a dry olive.
  const gasto = new THREE.Color().setRGB(16, 1.2, 1.6);
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const z = pos.getZ(i);
    const n = manchas(x / 9, z / 9);
    c.setScalar(0.88 + n * 0.22);
    // Worn: the goalmouth and the spot, like any pitch at the end of a season.
    const boca = Math.exp(-((x / 4.2) ** 2) - ((z - 2.2) / 3) ** 2);
    const marca = Math.exp(-((x / 1.3) ** 2) - ((z - MARCA_PENALTI) / 1.6) ** 2);
    const meio = Math.exp(-((x / 6) ** 2) - ((z - 52.5) / 6) ** 2) * 0.5;
    c.lerp(gasto, Math.min(0.22, (boca * 0.22 + marca * 0.2 + meio * 0.16) * (0.6 + n * 0.8)));
    // Darker past the lines, where the floodlights reach less.
    const fora = Math.max(0, Math.abs(x) - 34, -z, z - 105);
    c.multiplyScalar(1 - Math.min(0.3, fora * 0.045));
    c.toArray(cores, i * 3);
  }
  geo.setAttribute("color", new THREE.BufferAttribute(cores, 3));
  // uv in tiles of two stripes, in metres: a turned map (the diagonal cut) stays square
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) uv.setXY(i, pos.getX(i) / (2 * LISTRA), -pos.getZ(i) / (2 * LISTRA));
  const material = new THREE.MeshLambertMaterial({ vertexColors: true });
  if (relevo && typeof document !== "undefined") {
    material.normalMap = relevoDaGrama(anisotropia);
    material.normalScale.set(0.6, 0.6);
  }
  const grama = new THREE.Mesh(geo, material);
  g.add(grama);
  // The marks of the game: decals just over the grass, under the chalk.
  const marcas = Object.entries(MARCAS).map(([onde, [lw, lh, x, z]]) => {
    const m = new THREE.Mesh(
      new THREE.PlaneGeometry(lw, lh),
      new THREE.MeshLambertMaterial({ transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1 }),
    );
    m.rotation.x = -Math.PI / 2;
    m.position.set(x, 0.006, z);
    m.userData.onde = onde;
    m.renderOrder = -1; // before the chalk
    g.add(m);
    return m;
  });
  const giz = new THREE.MeshBasicMaterial({ color: COR.giz, map: texturaCal(), transparent: true });
  const comprido = (geo, len) => {
    const uv = geo.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, (uv.getY(i) * len) / 1.2);
    return geo;
  };
  const linha = (x1, z1, x2, z2) => {
    const len = Math.hypot(x2 - x1, z2 - z1);
    const m = new THREE.Mesh(comprido(new THREE.PlaneGeometry(0.12, len + 0.12), len), giz);
    m.rotation.x = -Math.PI / 2;
    m.rotation.z = Math.atan2(x2 - x1, z2 - z1);
    m.position.set((x1 + x2) / 2, 0.012, (z1 + z2) / 2);
    g.add(m);
  };
  linha(-34, 0, 34, 0);
  linha(-34, 0, -34, 105);
  linha(34, 0, 34, 105);
  linha(-34, 52.5, 34, 52.5);
  linha(-20.16, 0, -20.16, 16.5);
  linha(20.16, 0, 20.16, 16.5);
  linha(-20.16, 16.5, 20.16, 16.5);
  linha(-9.16, 0, -9.16, 5.5);
  linha(9.16, 0, 9.16, 5.5);
  linha(-9.16, 5.5, 9.16, 5.5);
  const arco = (cx, cz, r, ini, comp) => {
    const anel = new THREE.RingGeometry(r - 0.06, r + 0.06, 48, 1, ini, comp);
    const uv = anel.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, (uv.getX(i) * 2 * r) / 0.6, (uv.getY(i) * 2 * r) / 0.6);
    const m = new THREE.Mesh(anel, giz);
    m.rotation.x = -Math.PI / 2;
    m.position.set(cx, 0.012, cz);
    g.add(m);
  };
  const a = Math.asin(5.5 / 9.15);
  arco(0, MARCA_PENALTI, 9.15, Math.PI + a, Math.PI - 2 * a);
  arco(0, 52.5, 9.15, 0, Math.PI * 2);
  const marca = new THREE.Mesh(new THREE.CircleGeometry(0.14, 12), giz);
  marca.rotation.x = -Math.PI / 2;
  marca.position.set(0, 0.013, MARCA_PENALTI);
  g.add(marca);
  cena.add(g);
  /** Dress the pitch for a match (`cfg`: estadioDaPartida's corte, tom, chuva, semente). */
  function vestir(cfg = {}) {
    material.map?.dispose();
    material.map = texturaGrama(cfg.corte);
    material.map.anisotropy = anisotropia;
    const tom = TOM_GRAMA[cfg.tom] ?? TOM_GRAMA.verde;
    material.color.setRGB(...tom.map((c) => c * (cfg.chuva ? 0.88 : 1)));
    material.needsUpdate = true;
    for (const m of marcas) {
      const [, , , , w, h] = MARCAS[m.userData.onde];
      const acaso = sorteio((cfg.semente ?? 1950) + (m.userData.onde === "spot" ? 1 : 2));
      m.material.map?.dispose();
      m.material.map = tela(w, h, (ctx) => pintarMarcas(ctx, w, h, m.userData.onde, acaso));
      m.material.map.anisotropy = anisotropia;
      m.material.needsUpdate = true;
    }
  }
  vestir();
  return { vestir };
}

const passos = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n);

// The net hangs off the frame (dev, 2026-12-02: a net you can see, that gives): a belly at the
// back, the roof sagging, the sides bowing out, every edge on the frame. One indexed mesh of
// four panels, a cord texture over it, its knots pushed by bola-3d.js sacudirRede.
const TRAVE = 0.06; // the posts' radius
const BARRIGA = { fundo: 0.14, teto: 0.1, lado: 0.08 };
const MALHA = 0.12; // m between knots
const meioSeno = (a, b, x) => Math.sin((Math.PI * (x - a)) / (b - a));

/** z of the hanging back panel at (x, y): -GOL.fundo on the frame, a little more in the middle. */
function fundoDaRede(x, y) {
  const W = GOL.meia + TRAVE;
  const H = GOL.altura + TRAVE;
  const dentro = Math.abs(x) < W && y > 0 && y < H;
  return -GOL.fundo - (dentro ? BARRIGA.fundo * meioSeno(-W, W, x) * meioSeno(0, H, y) : 0);
}

// How free a knot is to give, 0 on the frame (where it is tied) to 1 a hand's span off it.
const FOLGA = 0.3;
const solto = (e) => {
  const k = Math.min(1, Math.max(0, e / FOLGA));
  return k * k * (3 - 2 * k);
};

/**
 * How far the back panel's knot at (x, y) can be pushed (0 on the frame, 1 well inside it);
 * `margem` m nearer the frame (a ball covers more than its centre).
 */
function folgaDaRede(x, y, margem = 0) {
  const W = GOL.meia + TRAVE;
  const H = GOL.altura + TRAVE;
  return solto(Math.min(W - Math.abs(x), y, H - y) - margem);
}

/**
 * The net's geometry: positions in world metres (the knots' rest), uv in cells, and in
 * `userData.folga` how free each knot is (folgaDaRede's 0-1, for its own panel's edges).
 */
function geometriaDaRede() {
  const W = GOL.meia + TRAVE;
  const H = GOL.altura + TRAVE;
  const D = GOL.fundo;
  const pos = [];
  const uv = [];
  const idx = [];
  const folga = [];
  // A patch over (a, b), na x nb cells; f(a, b) -> [x, y, z], uv in metres / MALHA; its
  // edges are on the frame.
  const painel = (as, bs, f) => {
    const n0 = pos.length / 3;
    const [a0, a1, b0, b1] = [as[0], as.at(-1), bs[0], bs.at(-1)];
    for (const b of bs) for (const a of as) {
      pos.push(...f(a, b));
      uv.push(a / MALHA, b / MALHA);
      folga.push(solto(Math.min(Math.abs(a - a0), Math.abs(a1 - a), Math.abs(b - b0), Math.abs(b1 - b))));
    }
    const na = as.length;
    for (let j = 0; j < bs.length - 1; j++) {
      for (let i = 0; i < na - 1; i++) {
        const k = n0 + j * na + i;
        idx.push(k, k + 1, k + na, k + 1, k + na + 1, k + na);
      }
    }
  };
  const xs = passos(-W, W, 48);
  const ys = passos(0, H, 16);
  const zs = passos(0, -D, 13);
  painel(xs, ys, (x, y) => [x, y, fundoDaRede(x, y)]);
  painel(xs, zs, (x, z) => [x, H - BARRIGA.teto * meioSeno(-W, W, x) * meioSeno(0, -D, z), z]);
  for (const s of [-1, 1]) painel(zs, ys, (z, y) => [s * (W + BARRIGA.lado * meioSeno(0, -D, z) * meioSeno(0, H, y)), y, z]);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geo.setIndex(idx);
  geo.userData.folga = Float32Array.from(folga);
  return geo;
}

/** One cell of the net: the cord on its edges, a knot where they cross, the rest see-through. */
function texturaRede(anisotropia) {
  const N = 64;
  const t = tela(N, N, (ctx) => {
      ctx.fillStyle = "rgba(255,255,255,0.95)";
      const c = 3; // half the cord, px (cartoon thick: it has to read from the spot)
      ctx.fillRect(0, 0, N, c);
      ctx.fillRect(0, N - c, N, c);
      ctx.fillRect(0, 0, c, N);
      ctx.fillRect(N - c, 0, c, N);
      for (const [x, y] of [[0, 0], [N, 0], [0, N], [N, N]]) {
        ctx.beginPath();
        ctx.arc(x, y, c * 1.8, 0, Math.PI * 2);
        ctx.fill();
      }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = anisotropia;
  return t;
}

function montarGol(cena, anisotropia = 1) {
  const g = new THREE.Group();
  const branco = new THREE.MeshLambertMaterial({ color: COR.giz });
  const r = TRAVE;
  // Round, smooth posts (16 sides), the crossbar meeting them in a rounded corner.
  const trave = (x) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, GOL.altura, 16), branco);
    m.position.set(x, GOL.altura / 2, 0);
    return m;
  };
  g.add(trave(-GOL.meia - r), trave(GOL.meia + r));
  const travessao = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 2 * GOL.meia + 2 * r, 16), branco);
  travessao.rotation.z = Math.PI / 2;
  travessao.position.set(0, GOL.altura + r, 0);
  g.add(travessao);
  for (const x of [-GOL.meia - r, GOL.meia + r]) {
    const canto = new THREE.Mesh(new THREE.SphereGeometry(r, 16, 8), branco);
    canto.position.set(x, GOL.altura + r, 0);
    g.add(canto);
  }
  // The iron at the back: stanchions, the top bars and the ground frame the net is pegged to.
  const ferro = lambert(COR.concretoEsc);
  const W = GOL.meia + r;
  for (const x of [-W, W]) {
    g.add(caixa(0.05, GOL.altura, 0.05, ferro, x, GOL.altura / 2, -GOL.fundo));
    g.add(caixa(0.05, 0.05, GOL.fundo, ferro, x, GOL.altura + r, -GOL.fundo / 2));
    g.add(caixa(0.04, 0.04, GOL.fundo, ferro, x, 0.02, -GOL.fundo / 2));
  }
  g.add(caixa(2 * W, 0.04, 0.04, ferro, 0, 0.02, -GOL.fundo));
  g.add(caixa(2 * W, 0.05, 0.05, ferro, 0, GOL.altura + r, -GOL.fundo));
  g.traverse((o) => o.isMesh && (o.castShadow = true));
  const geo = geometriaDaRede();
  const rede = new THREE.Mesh(
    geo,
    new THREE.MeshBasicMaterial({ color: COR.papel, map: texturaRede(anisotropia), transparent: true, depthWrite: false, side: THREE.DoubleSide }),
  );
  rede.userData.base = Float32Array.from(geo.attributes.position.array);
  rede.renderOrder = 1;
  g.add(rede);
  cena.add(g);
  return { rede, gol: g };
}

/** A radial glow (white centre, soft falloff) for the lamps' halos. */
function texturaHalo() {
  const N = 64;
  const tela = document.createElement("canvas");
  tela.width = tela.height = N;
  const ctx = tela.getContext("2d");
  const grad = ctx.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N / 2);
  grad.addColorStop(0, "rgba(255,255,255,0.85)");
  grad.addColorStop(0.18, "rgba(255,255,255,0.45)");
  grad.addColorStop(0.5, "rgba(255,255,255,0.12)");
  grad.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, N, N);
  const t = new THREE.CanvasTexture(tela);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// The stadium of a match (dev, 2026-12-02; visual-jogador.js estadioDaPartida picks it): shapes
// after Brazil's grounds, each a lathed bowl of terraces (the Geral at the bottom, behind a
// moat), its roof and its lights; the sky; the crowd, with the clubs' colours in it; behind the
// goal, the home fans' mosaic, big flag or banners, flares, the lamp board, maybe rain. With no
// choice, the old Maracanã at night, as it always was. Every draw is seeded: both browsers see
// the same crowd.
const FORMA = {
  maracana: { R0: 46, oval: 1.42, aneis: [[16, 1.1, 0.75], [14, 1.1, 0.85]], teto: "borda", luzes: "teto", concreto: 0x55524c },
  mineirao: { R0: 44, oval: 1.36, aneis: [[24, 1.0, 0.9]], teto: "anel", luzes: "teto", concreto: 0x4b4945 },
  arruda: { R0: 45, oval: 1.45, aneis: [[20, 1.15, 0.8]], teto: "nenhum", luzes: "torres", concreto: 0x6a665e },
  sao_januario: { R0: 39, oval: 1.55, aneis: [[13, 1.0, 0.72]], teto: "nenhum", luzes: "torres", concreto: 0x7a746a },
  moderno: { R0: 42, oval: 1.4, aneis: [[14, 0.95, 0.72], [13, 0.95, 0.88]], teto: "anel", luzes: "teto", concreto: 0x3e4046 },
  // (dev, 2026-12-03, from photos on Wikimedia Commons) the Frasqueirão: four low straight stands
  // close to the pitch, white steps, the ABC crest painted big on the side, towers, flats round it
  frasqueirao: { R0: 38.5, oval: 1.5, aneis: [[12, 0.9, 0.6]], teto: "nenhum", luzes: "torres", concreto: 0xd6d2c8, quadrado: 4, pintura: "escudo", predios: true },
  // the Rei Pelé (Trapichão): an open oval with a running track round the pitch
  rei_pele: { R0: 47.5, oval: 1.37, aneis: [[16, 1.05, 0.72]], teto: "nenhum", luzes: "torres", concreto: 0x8a8378, pista: true },
  // the Aflitos: straight stands right on the pitch, painted red, NÁUTICO in white across the
  // side one with white stripes either side; floodlight poles and tall flats all round
  // the Fonte Nova: a modern arena, two tiers in light concrete under a ring of roof (Claude's
  // draft, 2026-12-11, without the open end towards the lake)
  fonte_nova: { R0: 43, oval: 1.38, aneis: [[15, 0.95, 0.74], [14, 0.95, 0.9]], teto: "anel", luzes: "teto", concreto: 0xcfd3d6 },
  aflitos: { R0: 38, oval: 1.52, aneis: [[14, 0.88, 0.62]], teto: "nenhum", luzes: "torres", concreto: 0xb23a30, quadrado: 4, pintura: "nome", predios: true },
};
// Stands straight along the sides (F.quadrado: a superellipse's power) instead of an oval: how
// far out the ring reaches at angle `ang`, as a factor of the oval's radius.
const quina = (F, ang) => {
  const n = F.quadrado ?? 2;
  return n === 2 ? 1 : (Math.abs(Math.cos(ang)) ** n + Math.abs(Math.sin(ang)) ** n) ** (-1 / n);
};

/** The painting on the side stand (F.pintura), drawn on `c` (w×h, the tier's slope). */
function pintarArquibancada(ctx, w, h, tipo, escudo) {
  if (tipo === "nome") {
    ctx.fillStyle = "#B23A30";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#F4EEE6";
    // the white stripes, rising to the middle from both ends
    for (const lado of [-1, 1]) {
      for (let i = 0; i < 3; i++) {
        ctx.save();
        ctx.translate(w / 2 + lado * w * 0.36, h * (0.32 + i * 0.16));
        ctx.rotate(lado * -0.12);
        ctx.fillRect(-w * 0.13, -h * 0.045, w * 0.26, h * 0.09);
        ctx.restore();
      }
    }
    ctx.font = `bold ${Math.round(h * 0.62)}px "Big Shoulders Display", "Arial Narrow", Impact, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("NÁUTICO", w / 2, h * 0.55, w * 0.5);
  } else {
    // white steps with black ones between, the crest in the middle
    ctx.fillStyle = "#E4E0D8";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#1A1A1A";
    for (let i = 0; i < 6; i++) ctx.fillRect(0, h * (0.08 + i * 0.16), w, h * 0.07);
    if (escudo?.complete && escudo.naturalWidth) {
      ctx.imageSmoothingEnabled = false;
      const a = h * 0.92;
      ctx.drawImage(escudo, w * 0.3 - (a * 0.45) / 2, h * 0.04, a * 0.45, a);
    }
  }
}
// Each sky: the background (and a gradient dome for daylight), the fog, the three lights
// (hemisphere, key, rim: colour and strength) and how much the lamps glow.
const CEU = {
  noite: { fundo: 0x0b0b0a, neblina: [0x0b0b0a, 45, 170], hemi: [0xfff1d0, 0x1a2a1f, 1.4], sol: [0xffe6b0, 1.7], contra: [0xd6e2ff, 0.8], brilho: 1 },
  tarde: { fundo: 0x3a2c3c, neblina: [0x6a4a4e, 60, 220], hemi: [0xffd9ae, 0x2a2a20, 1.5], sol: [0xffb878, 2.0], contra: [0xa4b0ff, 0.7], brilho: 0.7, degrade: ["#1d1b36", "#5d3a5c", "#e0804a", "#ffcf8a"] },
  dia: { fundo: 0x9fc6e6, neblina: [0xb9d0e2, 80, 260], hemi: [0xffffff, 0x3b5a3a, 1.9], sol: [0xfff4e0, 2.3], contra: [0xdfe8ff, 0.9], brilho: 0.25, degrade: ["#4f8fcb", "#8fbde3", "#dfeaf0"] },
};

/** A canvas texture, `w` x `h`, drawn by `pinta(ctx)`. */
function tela(w, h, pinta) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  pinta(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/** The mosaic's design at `u` (across, 0-1) and `v` (up the stand, 0-1): 0 the first colour, 1 the second. */
function desenhoDoMosaico(padrao, u, v) {
  if (padrao === "listras") return Math.floor(u * 9) % 2;
  if (padrao === "xadrez") return (Math.floor(u * 8) + Math.floor(v * 4)) % 2;
  if (padrao === "faixa") return v > 0.36 && v < 0.64 ? 1 : 0;
  // a big star in the middle
  const x = (u - 0.5) * 2.4;
  const y = (v - 0.5) * 2;
  const ang = Math.atan2(y, x);
  const raio = Math.hypot(x, y);
  const borda = 0.42 + 0.48 * (0.5 + 0.5 * Math.cos(5 * (ang + Math.PI / 2)));
  return raio < borda ? 1 : 0;
}

/** The home fans' big flag: their two colours in the design `padrao`. */
function texturaMosaico([a, b], padrao) {
  return tela(512, 256, (ctx, w, h) => {
    ctx.fillStyle = a;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = b;
    if (padrao === "listras") for (let x = 0; x < w; x += 64) ctx.fillRect(x, 0, 32, h);
    else if (padrao === "xadrez") {
      // (braced: an unbraced inner `if` took every `else` below as its own)
      for (let x = 0; x < w; x += 64) for (let y = 0; y < h; y += 64) if (((x + y) / 64) % 2 === 0) ctx.fillRect(x, y, 64, 64);
    }
    else if (padrao === "faixa") ctx.fillRect(0, h * 0.36, w, h * 0.28);
    // (narrow bands all the way down: the kicker's camera sees only the flag's lower part)
    else if (padrao === "bandeirao") for (let y = h / 16; y < h; y += h / 5) ctx.fillRect(0, y, w, h / 12);
    else {
      // a big star in the middle
      ctx.beginPath();
      for (let i = 0; i < 10; i++) {
        const r = i % 2 ? 46 : 112;
        const ang = -Math.PI / 2 + (i * Math.PI) / 5;
        ctx.lineTo(w / 2 + r * Math.cos(ang), h / 2 + r * Math.sin(ang));
      }
      ctx.fill();
    }
    // the cards the fans hold: a grain of small squares, a few out of line
    ctx.globalAlpha = 0.18;
    ctx.fillStyle = "#000";
    for (let x = 0; x < w; x += 8) for (let y = 0; y < h; y += 8) if ((x * 7 + y * 13) % 5 === 0) ctx.fillRect(x, y, 8, 1);
  });
}

/** A banner on the moat wall: `texto` in the club's colours. */
function texturaFaixa(texto, [fundo, letra]) {
  return tela(256, 48, (ctx, w, h) => {
    ctx.fillStyle = fundo;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = letra;
    let px = 34;
    do ctx.font = `bold ${px--}px "Big Shoulders Display", "Arial Narrow", Impact, sans-serif`;
    while (ctx.measureText(texto).width > w - 20 && px > 12);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(texto, w / 2, h / 2 + 2);
  });
}

// The advertising boards round the pitch (dev, 2026-12-03): invented local businesses, none a
// real brand, in the Geral's colours. One texture holds them all, a row each.
const PATROCINIOS = [
  ["PASTEL DO SEU ZÉ", "#14231A", "#FFC21A"],
  ["RÁDIO GERAL · AM 1950", "#0B0B0A", "#EFE4CC"],
  ["CAFÉ ARQUIBANCADA", "#EFE4CC", "#14231A"],
  ["TINTAS BARRACÃO", "#A3271F", "#EFE4CC"],
  ["GUARANÁ VÁRZEA", "#1F7A3D", "#FFC21A"],
  ["AUTOPEÇAS PÊNALTI", "#FFC21A", "#0B0B0A"],
  ["PADARIA BOLA CHEIA", "#3F3C36", "#EFE4CC"],
  ["SORVETES DA GERAL", "#0B0B0A", "#FFC21A"],
];
function texturaPatrocinios() {
  const [W, H] = [512, 64];
  return tela(W, H * PATROCINIOS.length, (ctx) => {
    PATROCINIOS.forEach(([texto, fundo, letra], i) => {
      ctx.fillStyle = fundo;
      ctx.fillRect(0, i * H, W, H);
      ctx.fillStyle = letra;
      let px = 44;
      do ctx.font = `bold ${px--}px "Big Shoulders Display", "Arial Narrow", Impact, sans-serif`;
      while (ctx.measureText(texto).width > W - 40 && px > 14);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(texto, W / 2, i * H + H / 2 + 2);
    });
  });
}

/** The lamp board: a grid of yellow bulbs spelling GERAL on black (the old scoreboard). */
function texturaPlacar() {
  return tela(256, 64, (ctx, w, h) => {
    ctx.fillStyle = "#0b0b0a";
    ctx.fillRect(0, 0, w, h);
    const m = document.createElement("canvas");
    m.width = w;
    m.height = h;
    const mc = m.getContext("2d");
    mc.fillStyle = "#fff";
    mc.font = 'bold 54px "Big Shoulders Display", "Arial Narrow", Impact, sans-serif';
    mc.textAlign = "center";
    mc.textBaseline = "middle";
    mc.fillText("GERAL", w / 2, h / 2 + 3);
    const dados = mc.getImageData(0, 0, w, h).data;
    for (let y = 2; y < h; y += 5)
      for (let x = 2; x < w; x += 5) {
        const aceso = dados[(y * w + x) * 4] > 128;
        ctx.fillStyle = aceso ? "#ffc21a" : "#2a2416";
        ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
      }
  });
}

/** A gradient dome for a daylight sky (`cores`: top to horizon). */
function cupula(cores) {
  const mat = new THREE.MeshBasicMaterial({
    map: tela(4, 256, (ctx, w, h) => {
      const g = ctx.createLinearGradient(0, 0, 0, h);
      cores.forEach((c, i) => g.addColorStop(i / (cores.length - 1), c));
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }),
    side: THREE.BackSide,
    fog: false,
    depthWrite: false,
  });
  const m = new THREE.Mesh(new THREE.SphereGeometry(320, 24, 16, 0, Math.PI * 2, 0, Math.PI / 2), mat);
  m.renderOrder = -1;
  return m;
}

/**
 * Build the stadium `cfg` (visual-jogador.js estadioDaPartida; {} for the old one) into `cena`.
 * Returns {grupo, ceu (the sky's lights and fog, for the scene), atualizar(t) (what moves: the
 * flag, the flares, the rain; pure of the clock), descartar()}.
 */
/** The stadium for `cfg`; `suave`: the crowd fades to its own average far off (no shimmer). */
function montarEstadio(cena, cfg = {}, { suave = false } = {}) {
  const F = FORMA[cfg.forma] ?? FORMA.maracana;
  const ceu = CEU[cfg.ceu] ?? CEU.noite;
  const r = sorteio(cfg.semente ?? 52);
  const g = new THREE.Group();
  const cx = 0;
  const cz = 52.5;
  const { R0, oval } = F;
  // The profile: the moat's wall, the Geral standing nearly at pitch level, then the tiers
  // (a balcony between two), then the roof.
  const perfil = [
    [0, -1.5],
    [0, 0.9],
    [1.2, 0.9],
    [1.2, 0.2],
    [5, 0.6],
    [5, 2.4],
  ];
  let dist = 5;
  let y = 2.4;
  let fimPrimeiro = 0;
  F.aneis.forEach(([n, passo, alto], a) => {
    if (a > 0) {
      perfil.push([dist + 0.6, y], [dist + 0.6, y + 2.2], [dist + 1.5, y + 2.2]);
      y += 2.2;
    }
    for (let i = 0; i < n; i++) {
      dist += passo;
      perfil.push([dist, y]);
      y += alto;
      perfil.push([dist, y]);
    }
    if (a === 0) fimPrimeiro = y;
  });
  const topo = y;
  if (F.teto === "borda") perfil.push([dist + 2, topo], [dist + 2, topo + 3], [dist - 6, topo + 4.5], [dist - 6, topo + 4]);
  else if (F.teto === "anel") perfil.push([dist + 2, topo], [dist + 2, topo + 6], [dist - 16, topo + 8], [dist - 16, topo + 7.3]);
  else perfil.push([dist + 1.5, topo], [dist + 1.5, topo + 1.2]);
  const pts = perfil.map(([d, h]) => new THREE.Vector2(R0 + d, h));
  const casca = new THREE.LatheGeometry(pts, 96);
  if (F.quadrado) {
    // straight sides: each vertex pushed out along its angle (noAnel does the same)
    const pos = casca.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const k = quina(F, Math.atan2(pos.getZ(i), pos.getX(i)));
      pos.setXYZ(i, pos.getX(i) * k, pos.getY(i), pos.getZ(i) * k);
    }
    casca.computeVertexNormals();
  }
  const anel = new THREE.Mesh(casca, new THREE.MeshLambertMaterial({ color: F.concreto, flatShading: true, side: THREE.DoubleSide }));
  anel.scale.set(1, 1, oval);
  anel.position.set(cx, 0, cz);
  g.add(anel);
  const noAnel = (ang, d, h) => {
    const k = quina(F, ang);
    return new THREE.Vector3(cx + Math.cos(ang) * (R0 + d) * k, h, cz + Math.sin(ang) * (R0 + d) * oval * k);
  };
  // Behind the goal (the goal line is at z = 0, the bowl's far end from its centre).
  const ATRAS = -Math.PI / 2;
  const festa = cfg.festa && cfg.festa !== "faixas" ? cfg.festa : null;
  const MEIA = 0.3; // rad each side of behind the goal that the home end's show covers
  const naFesta = (ang, h) => festa && Math.abs(Math.atan2(Math.sin(ang - ATRAS), Math.cos(ang - ATRAS))) < MEIA && h < fimPrimeiro;
  // the painted side stand (F.pintura) is left bare, as in the photos, on the side at angle 0
  const PINTA = 0.42;
  const naPintura = (ang, h) => F.pintura && Math.abs(Math.atan2(Math.sin(ang), Math.cos(ang))) < PINTA && h < fimPrimeiro;

  // The crowd: small blocks on the steps, the clubs' colours among the paper, concrete and ink;
  // behind the goal mostly the home side's.
  const base = [0x6d6a63, 0x5a5751, 0x45433e, 0x34322e, 0x8a8172, 0x2b2a26, 0xa89d84];
  const deles = (cfg.torcida ?? []).map((c) => new THREE.Color(c).getHex());
  const casa = (cfg.cores ?? []).map((c) => new THREE.Color(c).getHex());
  const n = 14000;
  const mosaico = festa === "mosaico";
  // (the mosaic's fans stand in a full grid: a row of cards on every step of the home end)
  const degrausDoMosaico = mosaico ? perfil.slice(6).filter((_, i) => i % 2 === 1).filter(([, h]) => h < fimPrimeiro) : [];
  const porDegrau = mosaico ? Math.ceil((2 * MEIA * (R0 + 12)) / 0.42) : 0;
  const nMosaico = degrausDoMosaico.length * porDegrau;
  const povo = new THREE.InstancedMesh(new THREE.BoxGeometry(0.34, 0.5, 0.28), lambert(0xffffff), n + nMosaico);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const sc = new THREE.Vector3(1, 1, 1);
  const cor = new THREE.Color();
  const degraus = perfil.slice(6);
  let k = 0;
  for (let tentativa = 0; k < n && tentativa < n * 4; tentativa++) {
    const ang = r() * Math.PI * 2;
    const i = Math.floor(r() * (degraus.length / 2 - 1)) * 2 + 1;
    const [d, h] = degraus[i];
    if (h > topo - 0.5 || naFesta(ang, h) || naPintura(ang, h)) continue;
    const p = noAnel(ang, d + 0.25 + r() * 0.6, h + 0.31);
    sc.set(1, 0.85 + r() * 0.35, 1);
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -ang + Math.PI / 2);
    m.compose(p, q, sc);
    povo.setMatrixAt(k, m);
    const atras = Math.abs(Math.atan2(Math.sin(ang - ATRAS), Math.cos(ang - ATRAS))) < 0.9;
    const x = r();
    const hex = atras && casa.length && x < 0.55 ? casa[Math.floor(r() * casa.length)] : deles.length && x < 0.25 ? deles[Math.floor(r() * deles.length)] : base[Math.floor(r() * base.length)];
    // the rows by the pitch catch the floodlights; the top ones fade into the night
    povo.setColorAt(k, cor.setHex(hex).multiplyScalar(1.25 - 0.6 * (h / topo)));
    k++;
  }
  // the mosaic: each fan's card the design's colour where he stands
  const [c1, c2] = (cfg.cores ?? ["#efe4cc", "#14231a"]).map((c) => new THREE.Color(c));
  degrausDoMosaico.forEach(([d, h], fila) => {
    for (let i = 0; i < porDegrau; i++) {
      const u = (i + 0.5) / porDegrau;
      const ang = ATRAS + (u - 0.5) * 2 * MEIA;
      const p = noAnel(ang, d + 0.55, h + 0.31);
      sc.set(1.15, 0.95, 1);
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -ang + Math.PI / 2);
      m.compose(p, q, sc);
      povo.setMatrixAt(k, m);
      const v = (h - 2.4) / (fimPrimeiro - 2.4);
      // a card or two out of place, as in any real one
      const lado = r() < 0.04 ? 1 - desenhoDoMosaico(cfg.padrao, u, v) : desenhoDoMosaico(cfg.padrao, u, v);
      povo.setColorAt(k++, cor.copy(lado ? c2 : c1).multiplyScalar(0.95 + 0.1 * r()));
    }
  });
  povo.count = k;
  g.add(povo);
  // The crowd jumps (juice-3d.js reacaoDaTorcida): each fan on his own beat, moved in the
  // vertex shader, so 14 000 of them cost two numbers a frame.
  const fases = sorteio(0x70c1da);
  povo.geometry.setAttribute("aFase", new THREE.InstancedBufferAttribute(Float32Array.from({ length: n + nMosaico }, () => fases() * 6.283), 1));
  const pulos = { uPulo: { value: 0 }, uT: { value: 0 } };
  // (CORPO_NOVO's scene) far off, each fan is under a pixel and the random colours flicker as
  // the camera moves: they fade into the crowd's average colour with the distance
  const media = new THREE.Color();
  if (suave && povo.instanceColor) {
    const a = povo.instanceColor.array;
    for (let i = 0; i < k * 3; i += 3) media.r += a[i] / k, media.g += a[i + 1] / k, media.b += a[i + 2] / k;
  }
  povo.material.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, pulos, { uMedia: { value: media } });
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nattribute float aFase;\nuniform float uPulo;\nuniform float uT;\nvarying float vProf;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\ntransformed.y += uPulo * abs(sin(uT * 0.0105 + aFase)) / 0.85;")
      .replace("#include <project_vertex>", "#include <project_vertex>\nvProf = -mvPosition.z;");
    if (suave)
      sh.fragmentShader = sh.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform vec3 uMedia;\nvarying float vProf;")
        .replace("#include <color_fragment>", "#include <color_fragment>\ndiffuseColor.rgb = mix(diffuseColor.rgb, uMedia, 0.75 * smoothstep(30.0, 90.0, vProf));");
  };

  // The lights: rigs on the roof's edge, or four towers at the corners. One instanced mesh for
  // every bulb keeps the draw calls down on phones; they and their halos skip the fog.
  const torres = F.luzes === "torres";
  const angulos = torres ? [0.75, 2.39, 3.9, 5.53] : [0.35, 1.2, 1.95, 2.8, 3.5, 4.3, 5.1, 5.9];
  const bulbos = new THREE.InstancedMesh(new THREE.BoxGeometry(0.6, 0.6, 0.2), new THREE.MeshBasicMaterial({ color: COR.lamp, fog: false }), angulos.length * 24);
  const placa = basico(0x16150f);
  const halo = new THREE.SpriteMaterial({ map: texturaHalo(), color: 0xffd36a, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false, opacity: ceu.brilho });
  let nb = 0;
  for (const ang of angulos) {
    const rig = new THREE.Group();
    rig.add(caixa(7.6, 3.2, 0.3, placa, 0, 0, 0.2));
    if (torres) {
      const base = noAnel(ang, dist + 6, 0);
      rig.position.set(base.x, topo + 14, base.z);
      g.add(caixa(1.2, topo + 14, 1.2, lambert(0x3a3833), base.x, (topo + 14) / 2, base.z));
    } else rig.position.copy(noAnel(ang, dist - 3, topo + (F.teto === "anel" ? 9 : 6.5)));
    rig.lookAt(0, 0, 30);
    rig.updateMatrixWorld();
    for (let i = 0; i < 8; i++) {
      for (let j = 0; j < 3; j++) {
        m.makeTranslation(-3.15 + i * 0.9, -0.9 + j * 0.9, 0).premultiply(rig.matrixWorld);
        bulbos.setMatrixAt(nb++, m);
      }
    }
    g.add(rig);
    // a fake bloom: one soft additive sprite in front of each rig (no post-processing pass)
    const s = new THREE.Sprite(halo);
    s.position.set(0, 0, 3).applyMatrix4(rig.matrixWorld);
    s.scale.set(26, 15, 1);
    s.renderOrder = 2;
    g.add(s);
  }
  bulbos.count = nb;
  g.add(bulbos);

  // The running track round the pitch (F.pista): a dirt band from behind the goal's net out to
  // the boards.
  if (F.pista) {
    const pos = [];
    const N = 120;
    for (let i = 0; i < N; i++) {
      const [a0, a1] = [(i / N) * Math.PI * 2, ((i + 1) / N) * Math.PI * 2];
      const [i0, i1, o0, o1] = [noAnel(a0, -6.5, 0.008), noAnel(a1, -6.5, 0.008), noAnel(a0, -0.9, 0.008), noAnel(a1, -0.9, 0.008)];
      pos.push(...i0.toArray(), ...o0.toArray(), ...o1.toArray(), ...i0.toArray(), ...o1.toArray(), ...i1.toArray());
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.computeVertexNormals();
    const pista = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: 0x8c5a3a, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -1 }));
    pista.receiveShadow = true;
    g.add(pista);
  }
  // The painted side stand (F.pintura): the first tier's slope at angle 0, in the club's paint.
  if (F.pintura) {
    const a = noAnel(0, 5, 2.4);
    const b = noAnel(0, F.aneis[0][0] * F.aneis[0][1] + 5, fimPrimeiro);
    const largo = 2 * (R0 + 5) * quina(F, 0) * Math.tan(PINTA) * 0.95;
    const inclinado = Math.hypot(b.x - a.x, b.y - a.y);
    const textura = tela(1024, 256, (ctx, w, h) => pintarArquibancada(ctx, w, h, F.pintura, null));
    const quadro = new THREE.Mesh(new THREE.PlaneGeometry(largo, inclinado), new THREE.MeshLambertMaterial({ map: textura }));
    // lying on the steps' noses (a little off them), facing the pitch (-x), leaning back
    const alfa = Math.atan2(b.y - a.y, b.x - a.x);
    quadro.position.set((a.x + b.x) / 2 - 0.4 * Math.sin(alfa), (a.y + b.y) / 2 + 0.4 * Math.cos(alfa), (a.z + b.z) / 2);
    quadro.rotation.set(0, -Math.PI / 2, 0);
    quadro.rotateX(-(Math.PI / 2 - alfa));
    g.add(quadro);
    if (F.pintura === "escudo") {
      const img = new Image();
      img.onload = () => {
        pintarArquibancada(textura.image.getContext("2d"), 1024, 256, "escudo", img);
        textura.needsUpdate = true;
      };
      img.src = new URL("./escudos-16bit/abc.png", import.meta.url).href;
    }
  }
  // Flats round the ground (F.predios), as in Recife and Natal: pale towers past the stands.
  if (F.predios) {
    const rp = sorteio((cfg.semente ?? 52) + 23);
    const cores = [0xd8d2c4, 0xe6e1d6, 0xc9c2b2, 0xb7b0a2, 0xd9b9a0];
    for (let i = 0; i < 16; i++) {
      const ang = (i / 16) * Math.PI * 2 + rp() * 0.25;
      const p = noAnel(ang, dist + 14 + rp() * 22, 0);
      const alto = 22 + rp() * 30;
      const [w, d] = [8 + rp() * 8, 8 + rp() * 6];
      const predio = caixa(w, alto, d, lambert(cores[i % cores.length]), p.x, alto / 2, p.z);
      predio.rotation.y = rp() * Math.PI;
      g.add(predio);
    }
  }

  // Behind the goal: the lamp board over the stand, and the home fans' show.
  const fundo = noAnel(ATRAS, dist + 1, topo + (F.teto === "nenhum" ? 6 : 1));
  const painel = new THREE.Mesh(new THREE.PlaneGeometry(16, 4), new THREE.MeshBasicMaterial({ map: texturaPlacar(), fog: false }));
  painel.position.copy(fundo);
  painel.position.z += 3;
  if (F.teto === "nenhum") g.add(caixa(0.8, fundo.y, 0.8, lambert(0x2a2925), fundo.x, fundo.y / 2, fundo.z));
  g.add(painel);
  const moveis = [];
  const meioDoAnel = (h) => {
    // the first tier's slope behind the goal: its middle, its angle, its length
    const a = noAnel(ATRAS, 5, 2.4);
    const b = noAnel(ATRAS, 5 + (fimPrimeiro - 2.4) * (F.aneis[0][1] / F.aneis[0][2]), fimPrimeiro);
    return { meio: a.clone().lerp(b, 0.5).setY((2.4 + fimPrimeiro) / 2 + h), inclina: Math.atan2(fimPrimeiro - 2.4, a.distanceTo(new THREE.Vector3(b.x, a.y, b.z))), comprimento: a.distanceTo(b) };
  };
  if (festa === "bandeirao") {
    const { meio, inclina, comprimento } = meioDoAnel(2.0);
    const largura = 2 * MEIA * (R0 + 10) * 0.72;
    const geo = new THREE.PlaneGeometry(largura, comprimento, 24, 8);
    // (bands across it, whatever the mosaic's design: on a flat colour the wave would not show)
    const pano = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ map: texturaMosaico(cfg.cores ?? ["#efe4cc", "#14231a"], "bandeirao"), side: THREE.DoubleSide }));
    pano.position.copy(meio);
    pano.rotation.x = -(Math.PI / 2 - inclina);
    g.add(pano);
    // passed over heads: a slow wave running through the cloth
    const base = geo.attributes.position.array.slice();
    moveis.push((t) => {
      const arr = geo.attributes.position.array;
      // the sides held still (pinned), the wave in between, ~2.8 s a swell
      for (let i = 0; i < arr.length; i += 3) arr[i + 2] = base[i + 2] + 0.55 * Math.sin(Math.PI * (base[i] / largura + 0.5)) * Math.sin(base[i] * 0.25 + t / 450) * Math.cos(base[i + 1] * 0.3 + t / 700);
      geo.attributes.position.needsUpdate = true;
    });
  }
  // The advertising boards: one band following the moat wall's oval, 0.6 m in front of it,
  // a board every ~6 m (each a row of the texture), drawn in one call.
  {
    const ALTO = 0.85;
    const passo = 6 / (R0 - 0.6);
    const n = Math.round((Math.PI * 2) / passo);
    const primeiro = Math.floor(sorteio((cfg.semente ?? 52) + 11)() * PATROCINIOS.length); // (its own draw: the rest of the stadium stays)
    const pos = [];
    const uv = [];
    for (let i = 0; i < n; i++) {
      const [a0, a1] = [(i / n) * Math.PI * 2, ((i + 1) / n) * Math.PI * 2];
      const [p0, p1] = [noAnel(a0, -0.6, 0), noAnel(a1, -0.6, 0)];
      const k = (primeiro + i) % PATROCINIOS.length;
      const [v0, v1] = [1 - (k + 1) / PATROCINIOS.length, 1 - k / PATROCINIOS.length];
      // two triangles; u along the angle reads left to right from inside the bowl
      pos.push(p0.x, 0, p0.z, p1.x, 0, p1.z, p1.x, ALTO, p1.z, p0.x, 0, p0.z, p1.x, ALTO, p1.z, p0.x, ALTO, p0.z);
      uv.push(0, v0, 1, v0, 1, v1, 0, v0, 1, v1, 0, v1);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    const mapa = texturaPatrocinios();
    mapa.anisotropy = 4;
    g.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: mapa, side: THREE.FrontSide, color: new THREE.Color(0.92, 0.92, 0.92) })));
  }
  // The fans' banners, hung on the stand's front rail behind the goal (above the boards).
  const nomes = cfg.faixas ?? [];
  nomes.slice(0, 4).forEach((texto, i) => {
    // beside the goal, not behind its net: alternating sides, outwards, 6 m apart on the rail
    // (a fixed angle overlapped them in the small grounds)
    const lado = i % 2 ? 1 : -1;
    let ang = ATRAS + lado * 0.19;
    for (let k = 0; k < Math.floor(i / 2); k++) {
      const antes = noAnel(ang, 4.6, 1.45);
      while (noAnel(ang, 4.6, 1.45).distanceTo(antes) < 6) ang += lado * 0.005;
    }
    const p = noAnel(ang, 4.6, 1.45);
    // along the rail: facing +z only fits right behind the goal, the oval cut the side ones
    const [de, ate] = [noAnel(ang - 0.01, 4.6, 1.45), noAnel(ang + 0.01, 4.6, 1.45)];
    const f = new THREE.Mesh(new THREE.PlaneGeometry(5.5, 1.0), new THREE.MeshLambertMaterial({ map: texturaFaixa(texto, i % 2 ? [...(cfg.cores ?? ["#efe4cc", "#14231a"])].reverse() : cfg.cores ?? ["#efe4cc", "#14231a"]) }));
    f.position.copy(p);
    f.rotation.y = Math.atan2(de.z - ate.z, ate.x - de.x);
    g.add(f);
  });
  // flares: red light flickering in the home end (smooth, each its own phase)
  if (cfg.sinalizadores) {
    const fogo = new THREE.SpriteMaterial({ map: texturaHalo(), color: 0xff4a1a, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false });
    // (in the front rows, a step in front of the fans, so the kicker's camera sees them)
    const brilho = new THREE.SpriteMaterial({ map: texturaHalo(), color: 0xff3a10, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false, opacity: 0.35 });
    for (let i = 0; i < 6; i++) {
      const ang = ATRAS + (r() - 0.5) * 0.8;
      const fila = 1 + Math.floor(r() * 4);
      const p = noAnel(ang, 5 + fila * F.aneis[0][1] - 0.3, 2.4 + fila * F.aneis[0][2] + 0.9);
      p.z += 0.4;
      const s = new THREE.Sprite(fogo);
      const luz = new THREE.Sprite(brilho);
      luz.position.copy(p);
      luz.scale.setScalar(9);
      g.add(luz);
      s.position.copy(p);
      const fase = r() * 6.28;
      g.add(s);
      moveis.push((t) => {
        const tremula = 0.75 + 0.25 * Math.sin(t / 47 + fase) * Math.sin(t / 113 + fase * 2);
        s.scale.setScalar(2.6 * tremula);
      });
    }
  }
  // rain: streaks falling through the lights over the box (pure of the clock)
  if (cfg.chuva) {
    const N = 700;
    const pos = new Float32Array(N * 6);
    const sementes = Array.from({ length: N }, () => [r() * 30 - 15, r() * 30 - 8, r()]);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const linhas = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0xdde6ee, transparent: true, opacity: 0.5 }));
    linhas.frustumCulled = false;
    g.add(linhas);
    moveis.push((t) => {
      sementes.forEach(([x, z, f], i) => {
        const yy = 14 - ((t / 1000) * 9 + f * 14) % 14;
        pos.set([x, yy, z, x + 0.09, yy + 0.6, z], i * 6); // (slanted ~9°)
      });
      geo.attributes.position.needsUpdate = true;
    });
  }
  // a daylight sky's dome
  if (ceu.degrade) g.add(cupula(ceu.degrade));
  cena.add(g);
  return {
    grupo: g,
    ceu,
    /** What moves at `t`: the flag, the flares, the rain; the crowd `pulo` m off its feet. */
    atualizar: (t, pulo = 0) => {
      moveis.forEach((f) => f(t));
      pulos.uPulo.value = pulo;
      pulos.uT.value = t;
    },
    descartar() {
      cena.remove(g);
      g.traverse((o) => {
        o.geometry?.dispose();
        for (const mt of [o.material].flat()) {
          mt?.map?.dispose();
          mt?.dispose();
        }
      });
    },
  };
}

/** The scene's sky from a stadium's `ceu`: background, fog and the three lights. */
function aplicarCeu(cena, { hemi, sol, contra }, ceu, folga = 0) {
  cena.background = new THREE.Color(ceu.fundo);
  // (`folga`: m more of clear air, for a scene whose camera sees further)
  cena.fog = new THREE.Fog(ceu.neblina[0], ceu.neblina[1] + folga, ceu.neblina[2] + folga);
  hemi.color.setHex(ceu.hemi[0]);
  hemi.groundColor.setHex(ceu.hemi[1]);
  hemi.intensity = ceu.hemi[2];
  sol.color.setHex(ceu.sol[0]);
  sol.intensity = ceu.sol[1];
  contra.color.setHex(ceu.contra[0]);
  contra.intensity = ceu.contra[1];
}

export { COR, GOL, MARCA_PENALTI, aplicarCeu, basico, claro, estouro, folgaDaRede, fundoDaRede, geometriaDaRede, lambert, montarEstadio, montarGol, montarGramado };
