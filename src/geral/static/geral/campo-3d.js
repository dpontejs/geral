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
function texturaGrama() {
  const N = 256;
  const tela = document.createElement("canvas");
  tela.width = tela.height = N;
  const ctx = tela.getContext("2d");
  const acaso = sorteio(1950);
  // The stripes a touch further apart than the flat ones were: the grain eats some contrast.
  const [esc, cla] = [new THREE.Color(COR.gramado).multiplyScalar(0.94), new THREE.Color(COR.gramado2).multiplyScalar(1.06)];
  ctx.fillStyle = `#${esc.getHexString()}`;
  ctx.fillRect(0, 0, N, N / 2);
  ctx.fillStyle = `#${cla.getHexString()}`;
  ctx.fillRect(0, N / 2, N, N / 2);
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
  return t;
}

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

function montarGramado(cena, anisotropia = 1) {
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
  const mapa = texturaGrama();
  mapa.repeat.set(LARG / (2 * LISTRA), COMP / (2 * LISTRA));
  mapa.anisotropy = anisotropia;
  const grama = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ map: mapa, vertexColors: true }));
  g.add(grama);
  const giz = basico(COR.giz);
  const linha = (x1, z1, x2, z2) => {
    const len = Math.hypot(x2 - x1, z2 - z1);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(0.12, len + 0.12), giz);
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
    const m = new THREE.Mesh(new THREE.RingGeometry(r - 0.06, r + 0.06, 48, 1, ini, comp), giz);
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
}

function grade(pontosU, pontosV, f) {
  // Net as line segments over a (u, v) patch; f(u, v) -> [x, y, z].
  const pos = [];
  for (const u of pontosU) {
    for (let j = 0; j < pontosV.length - 1; j++) pos.push(...f(u, pontosV[j]), ...f(u, pontosV[j + 1]));
  }
  for (const v of pontosV) {
    for (let i = 0; i < pontosU.length - 1; i++) pos.push(...f(pontosU[i], v), ...f(pontosU[i + 1], v));
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  return geo;
}

const passos = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n);

function montarGol(cena) {
  const g = new THREE.Group();
  const branco = lambert(COR.giz);
  const r = 0.06;
  const trave = (x) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, GOL.altura + r, 8), branco);
    m.position.set(x, (GOL.altura + r) / 2, 0);
    return m;
  };
  g.add(trave(-GOL.meia - r), trave(GOL.meia + r));
  const travessao = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 2 * GOL.meia + 4 * r, 8), branco);
  travessao.rotation.z = Math.PI / 2;
  travessao.position.set(0, GOL.altura + r, 0);
  g.add(travessao);
  // Back stanchions and frame, in dark concrete so they read as iron, not as posts.
  const ferro = lambert(COR.concretoEsc);
  for (const x of [-GOL.meia - r, GOL.meia + r]) {
    g.add(caixa(0.05, GOL.altura, 0.05, ferro, x, GOL.altura / 2, -GOL.fundo));
    g.add(caixa(0.05, 0.05, GOL.fundo, ferro, x, GOL.altura, -GOL.fundo / 2));
  }
  const malha = new THREE.LineBasicMaterial({ color: COR.papel, transparent: true, opacity: 0.5 });
  const W = GOL.meia + r;
  const H = GOL.altura + r;
  const D = GOL.fundo;
  const xs = passos(-W, W, 48);
  const ys = passos(0, H, 16);
  const zs = passos(0, -D, 13);
  // The back panel is kept apart: a goal shakes it.
  const fundoGeo = grade(xs, ys, (x, y) => [x, y, -D]);
  const fundo = new THREE.LineSegments(fundoGeo, malha);
  fundo.userData.base = Float32Array.from(fundoGeo.attributes.position.array);
  g.add(fundo);
  g.add(new THREE.LineSegments(grade(xs, zs, (x, z) => [x, H, z]), malha));
  for (const s of [-1, 1]) g.add(new THREE.LineSegments(grade(zs, ys, (z, y) => [s * W, y, z]), malha));
  g.traverse((o) => o.isMesh && (o.castShadow = true));
  cena.add(g);
  return { rede: fundo };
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

// The stadium of a match (dev, 2026-12-02; mano-visual.js estadioDaPartida picks it): shapes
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
};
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
 * Build the stadium `cfg` (mano-visual.js estadioDaPartida; {} for the old one) into `cena`.
 * Returns {grupo, ceu (the sky's lights and fog, for the scene), atualizar(t) (what moves: the
 * flag, the flares, the rain; pure of the clock), descartar()}.
 */
function montarEstadio(cena, cfg = {}) {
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
  const anel = new THREE.Mesh(new THREE.LatheGeometry(pts, 96), new THREE.MeshLambertMaterial({ color: F.concreto, flatShading: true, side: THREE.DoubleSide }));
  anel.scale.set(1, 1, oval);
  anel.position.set(cx, 0, cz);
  g.add(anel);
  const noAnel = (ang, d, h) => new THREE.Vector3(cx + Math.cos(ang) * (R0 + d), h, cz + Math.sin(ang) * (R0 + d) * oval);
  // Behind the goal (the goal line is at z = 0, the bowl's far end from its centre).
  const ATRAS = -Math.PI / 2;
  const festa = cfg.festa && cfg.festa !== "faixas" ? cfg.festa : null;
  const MEIA = 0.3; // rad each side of behind the goal that the home end's show covers
  const naFesta = (ang, h) => festa && Math.abs(Math.atan2(Math.sin(ang - ATRAS), Math.cos(ang - ATRAS))) < MEIA && h < fimPrimeiro;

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
    if (h > topo - 0.5 || naFesta(ang, h)) continue;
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
  // banners on the moat wall behind the goal
  const nomes = cfg.faixas ?? [];
  nomes.slice(0, 4).forEach((texto, i) => {
    // beside the goal, not behind its net: alternating sides, outwards
    const ang = ATRAS + (i % 2 ? 1 : -1) * (0.19 + Math.floor(i / 2) * 0.12);
    const p = noAnel(ang, -0.05, 0.5);
    const f = new THREE.Mesh(new THREE.PlaneGeometry(5.5, 1.0), new THREE.MeshLambertMaterial({ map: texturaFaixa(texto, i % 2 ? [...(cfg.cores ?? ["#efe4cc", "#14231a"])].reverse() : cfg.cores ?? ["#efe4cc", "#14231a"]) }));
    f.position.copy(p);
    f.lookAt(p.x, p.y, p.z + 10);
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
    atualizar: (t) => moveis.forEach((f) => f(t)),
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

export { COR, GOL, MARCA_PENALTI, aplicarCeu, basico, claro, estouro, lambert, montarEstadio, montarGol, montarGramado };
