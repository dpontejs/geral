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

function montarEstadio(cena) {
  // The old bowl: an oval of concrete terraces around the pitch, the Geral at the bottom,
  // a moat, two tiers and the roof edge with yellow lamp rigs.
  const g = new THREE.Group();
  const cx = 0;
  const cz = 52.5;
  const perfil = [
    [0, -1.5],
    [0, 0.9], // wall of the moat
    [1.2, 0.9],
    [1.2, 0.2], // the Geral, standing, nearly at pitch level
    [5, 0.6],
    [5, 2.4],
  ];
  let r = 5;
  let y = 2.4;
  for (let i = 0; i < 16; i++) {
    r += 1.1;
    perfil.push([r, y]);
    y += 0.75;
    perfil.push([r, y]);
  }
  perfil.push([r + 0.6, y], [r + 0.6, y + 2.2], [r + 1.5, y + 2.2]); // balcony of the upper tier
  for (let i = 0; i < 14; i++) {
    r += 1.1;
    perfil.push([r, y + 2.2 + i * 0.85]);
    perfil.push([r, y + 2.2 + (i + 1) * 0.85]);
  }
  const topo = y + 2.2 + 14 * 0.85;
  perfil.push([r + 2, topo], [r + 2, topo + 3], [r - 6, topo + 4.5], [r - 6, topo + 4]); // roof lip
  const R0 = 46;
  const pts = perfil.map(([d, h]) => new THREE.Vector2(R0 + d, h));
  const lathe = new THREE.LatheGeometry(pts, 96);
  const anel = new THREE.Mesh(lathe, new THREE.MeshLambertMaterial({ color: 0x55524c, flatShading: true, side: THREE.DoubleSide }));
  anel.scale.set(1, 1, 1.42);
  anel.position.set(cx, 0, cz);
  g.add(anel);

  // The crowd: small paper/concrete/ink blocks on the steps, a few lamps' worth of light.
  const cores = [0x6d6a63, 0x5a5751, 0x45433e, 0x34322e, 0x8a8172, 0x2b2a26, 0xa89d84];
  const n = 14000;
  const povo = new THREE.InstancedMesh(new THREE.BoxGeometry(0.34, 0.5, 0.28), lambert(0xffffff), n);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const sc = new THREE.Vector3(1, 1, 1);
  const cor = new THREE.Color();
  let k = 0;
  const degraus = [];
  for (const [d, h] of perfil.slice(6)) degraus.push([d, h]);
  while (k < n) {
    const ang = Math.random() * Math.PI * 2;
    const i = Math.floor(Math.random() * (degraus.length / 2 - 1)) * 2 + 1;
    const [d, h] = degraus[i];
    if (h > topo - 0.5) continue;
    const rr = R0 + d + 0.25 + Math.random() * 0.6;
    const p = new THREE.Vector3(cx + Math.cos(ang) * rr, h + 0.31, cz + Math.sin(ang) * rr * 1.42);
    sc.set(1, 0.85 + Math.random() * 0.35, 1);
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -ang + Math.PI / 2);
    m.compose(p, q, sc);
    povo.setMatrixAt(k, m);
    // The rows by the pitch catch the floodlights; the top ones fade into the night.
    povo.setColorAt(k, cor.setHex(cores[Math.floor(Math.random() * cores.length)]).multiplyScalar(1.25 - 0.6 * (h / topo)));
    k++;
  }
  g.add(povo);
  // Lamp rigs on the roof edge: grids of yellow bulbs, as the old board.
  // One instanced mesh for every bulb keeps the draw calls down on phones.
  const angulos = [0.35, 1.2, 1.95, 2.8, 3.5, 4.3, 5.1, 5.9];
  // The bulbs and their halos skip the fog: a lamp at night reads from any distance.
  const bulbos = new THREE.InstancedMesh(new THREE.BoxGeometry(0.6, 0.6, 0.2), new THREE.MeshBasicMaterial({ color: COR.lamp, fog: false }), angulos.length * 24);
  const placa = basico(0x16150f);
  const halo = new THREE.SpriteMaterial({ map: texturaHalo(), color: 0xffd36a, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false });
  let nb = 0;
  for (const ang of angulos) {
    const rr = R0 + r - 3;
    const rig = new THREE.Group();
    rig.add(caixa(7.6, 3.2, 0.3, placa, 0, 0, 0.2));
    rig.position.set(cx + Math.cos(ang) * rr, topo + 6.5, cz + Math.sin(ang) * rr * 1.42);
    rig.lookAt(0, 0, 52.5);
    rig.updateMatrixWorld();
    for (let i = 0; i < 8; i++) {
      for (let j = 0; j < 3; j++) {
        m.makeTranslation(-3.15 + i * 0.9, -0.9 + j * 0.9, 0).premultiply(rig.matrixWorld);
        bulbos.setMatrixAt(nb++, m);
      }
    }
    g.add(rig);
    // A fake bloom: one soft additive sprite in front of each rig (no post-processing pass).
    const s = new THREE.Sprite(halo);
    s.position.set(0, 0, 3).applyMatrix4(rig.matrixWorld);
    s.scale.set(26, 15, 1);
    s.renderOrder = 2;
    g.add(s);
  }
  g.add(bulbos);
  cena.add(g);
}

export { COR, GOL, MARCA_PENALTI, basico, claro, estouro, lambert, montarEstadio, montarGol, montarGramado };
