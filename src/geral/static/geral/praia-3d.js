// The Altinha's beaches (docs/features/altinha.md), stylised, under the same toned-down light as the
// Mano's players: Rio, with its hills, and Natal, with the Morro do Careca and the Forte dos Reis
// Magos. What they share: sand with footprints, the sea's bands and foam running up it, clouds,
// parasols, chairs, bathers, coconut trees and a flag in the wind; `PRAIAS` is what changes.
// All made by code; what does not move is one mesh, painted by vertex. Behind the circle it is all
// paler and lower in contrast than the ball, on purpose.
import * as THREE from "../vendor/three/three.module.js";
import { mergeGeometries } from "../vendor/three/addons/utils/BufferGeometryUtils.js";

const BEIRA = -11.5; // z where the sea meets the sand

const sorteio = (semente) => {
  let a = semente;
  return () => {
    a = (a * 16807) % 2147483647;
    return a / 2147483647;
  };
};

/** `geo` moved, turned and scaled, painted in one colour (or `cor(x, y, z)`), ready to merge. */
function peca(geo, cor, [x, y, z] = [0, 0, 0], [rx, ry, rz] = [0, 0, 0], esc = 1) {
  const g = geo.index ? geo.toNonIndexed() : geo;
  g.deleteAttribute("uv");
  const tinta = new THREE.Color();
  const pos = g.attributes.position;
  const cores = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i += 3) {
    // one colour a facet, taken at its middle
    const meio = (eixo) => (pos.getComponent(i, eixo) + pos.getComponent(i + 1, eixo) + pos.getComponent(i + 2, eixo)) / 3;
    tinta.set(typeof cor === "function" ? cor(meio(0), meio(1), meio(2)) : cor);
    for (let k = 0; k < 3; k++) tinta.toArray(cores, (i + k) * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(cores, 3));
  const e = Array.isArray(esc) ? esc : [esc, esc, esc];
  g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(...e)));
  g.computeVertexNormals(); // flat: the facets are the style
  return g;
}

// ---- the sand --------------------------------------------------------------------------------

/** The sand's texture: grain, wind ripples and, `pisada`, the footprints of a circle that has played. */
function texturaAreia(pisada, cor) {
  const N = 1024;
  const t = document.createElement("canvas");
  t.width = t.height = N;
  const g = t.getContext("2d");
  const r = sorteio(pisada ? 77 : 41);
  g.fillStyle = cor;
  g.fillRect(0, 0, N, N);
  for (let i = 0; i < 90; i++) {
    const [x, y, s] = [r() * N, r() * N, 40 + r() * 130];
    const m = g.createRadialGradient(x, y, 0, x, y, s);
    const c = r() < 0.5 ? "255,236,190" : "205,166,104";
    m.addColorStop(0, `rgba(${c},.16)`);
    m.addColorStop(1, `rgba(${c},0)`);
    g.fillStyle = m;
    g.fillRect(x - s, y - s, 2 * s, 2 * s);
  }
  if (pisada) {
    // each print: the heel and the sole, dark inside, the far rim lit
    for (let i = 0; i < 260; i++) {
      const a = r() * 6.28;
      const d = N * (0.1 + 0.36 * Math.sqrt(r()));
      g.save();
      g.translate(N / 2 + d * Math.cos(a), N / 2 + d * Math.sin(a));
      g.rotate(r() * 6.28);
      for (const [cor, dx] of [["rgba(255,241,205,.55)", 2], ["rgba(168,124,68,.34)", 0]]) {
        g.fillStyle = cor;
        g.beginPath();
        g.ellipse(dx, -6 + dx, 5, 9, 0, 0, 6.3);
        g.ellipse(dx, 9 + dx, 4, 5, 0, 0, 6.3);
        g.fill();
      }
      g.restore();
    }
  }
  for (let i = 0; i < 9000; i++) {
    g.fillStyle = r() < 0.5 ? "rgba(150,108,58,.22)" : "rgba(255,246,220,.3)";
    g.fillRect(r() * N, r() * N, 1.6, 1.6);
  }
  const mapa = new THREE.CanvasTexture(t);
  mapa.colorSpace = THREE.SRGBColorSpace;
  mapa.wrapS = mapa.wrapT = THREE.RepeatWrapping;
  mapa.anisotropy = 4;
  return mapa;
}

// ---- the sea ---------------------------------------------------------------------------------

const MAR_VERTICE = `varying vec3 vP; void main() { vec4 p = modelMatrix * vec4(position, 1.0); vP = p.xyz; gl_Position = projectionMatrix * viewMatrix * p; }`;
const MAR_FRAGMENTO = `
varying vec3 vP; uniform float t; uniform vec3 longe, raso, meio, fundo;
float beira(float x, float k) { return ${BEIRA.toFixed(1)} + 0.45 * sin(x * 0.21 + 1.3) + 0.22 * sin(x * 0.63 - k * 0.3) + 0.75 * sin(k * 0.55 + 0.35 * sin(x * 0.12)); }
void main() {
  float d = beira(vP.x, t) - vP.z;                 // m out to sea from where the water is now
  if (d < -1.6) discard;
  vec3 areia = vec3(0.60, 0.42, 0.22);             // wet sand, where the last wave has been
  if (d < 0.0) { gl_FragColor = vec4(areia, 0.42 * smoothstep(-1.6, -0.1, d)); }
  else {
    vec3 c = mix(raso, meio, smoothstep(0.0, 6.0, d));
    c = mix(c, fundo, smoothstep(6.0, 45.0, d));
    // three rows of breakers rolling in, each a lit back and a white lip in pieces
    float onda = d + 1.6 * t * 0.55 + 0.7 * sin(vP.x * 0.17 + t * 0.12);
    float f = fract(onda / 5.5);
    float perto = smoothstep(1.2, 3.0, d) * (1.0 - smoothstep(13.0, 24.0, d));
    c = mix(c, raso * 1.12, 0.55 * perto * smoothstep(0.35, 0.02, f));
    float trecho = smoothstep(-0.35, 0.25, sin(vP.x * 0.33 + floor(onda / 5.5) * 2.1) + 0.35 * sin(vP.x * 1.3));
    c = mix(c, vec3(0.95), perto * trecho * step(f, 0.085 + 0.03 * sin(vP.x * 2.1)));
    // glints far out
    float g = sin(vP.x * 0.5 + 2.0 * sin(vP.z * 0.35 + t * 0.4)) * sin(vP.z * 1.1 - t * 0.7);
    c += 0.07 * smoothstep(0.86, 0.98, g) * smoothstep(8.0, 20.0, d);
    // the foam on the sand: a scalloped white lip and a thin second line behind it
    float renda = 0.34 + 0.13 * sin(vP.x * 2.3 + t * 0.4) + 0.08 * sin(vP.x * 5.1);
    c = mix(c, vec3(0.97), max(step(d, renda), 0.75 * step(abs(d - renda - 0.55), 0.06)));
    c = mix(c, longe, smoothstep(30.0, 130.0, -vP.z));
    gl_FragColor = vec4(c, 1.0);
  }
  #include <colorspace_fragment>
}`;

// ---- Rio ---------------------------------------------------------------------------------------

const NEBLINA = new THREE.Color("#CFE6E4");

/** The hills' height at (x, z): the Sugarloaf on the left, two brothers on the right, a range behind. */
function altura(x, z) {
  const morro = (cx, cz, lx, lz, h, p) => h * Math.max(0, 1 - ((x - cx) / lx) ** 2 - ((z - cz) / lz) ** 2) ** p;
  const pedra = 1 + 0.07 * Math.sin(x * 1.1 + z * 0.7) + 0.05 * Math.sin(x * 2.3 - z * 1.7);
  return (
    pedra *
    Math.max(
      morro(-31, -84, 9.5, 11, 17, 0.55),
      morro(-46, -88, 15, 12, 8.5, 0.7),
      morro(-19, -86, 10, 9, 5.5, 0.7),
      morro(27, -86, 9, 10, 14.5, 0.62),
      morro(37, -90, 11, 10, 11, 0.62),
      morro(56, -92, 22, 12, 7, 0.75),
      morro(4, -98, 26, 9, 3.6, 0.8),
      morro(-74, -94, 26, 12, 7, 0.8),
      morro(84, -96, 26, 12, 5, 0.8),
    )
  );
}

function montarMorros() {
  const geo = new THREE.PlaneGeometry(200, 34, 150, 20).rotateX(-Math.PI / 2).translate(0, 0, -88);
  const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) p.setY(i, altura(p.getX(i), p.getZ(i)) - 0.15);
  const [mata, claro, pedra] = ["#4C8A62", "#6FA668", "#8E9384"].map((c) => new THREE.Color(c));
  const c = new THREE.Color();
  return peca(geo, (x, y, z) => {
    const ingreme = Math.hypot(altura(x + 0.6, z) - altura(x - 0.6, z), altura(x, z + 0.6) - altura(x, z - 0.6)) / 1.2;
    c.lerpColors(claro, mata, 0.5 + 0.5 * Math.sin(x * 0.9 + z * 1.3));
    return c.lerp(pedra, Math.min(0.85, Math.max(0, (ingreme - 1.5) * 0.7))).lerp(NEBLINA, 0.26);
  });
}

/** The avenue's buildings along the bay, small and pale. */
function montarOrla() {
  const r = sorteio(9);
  const cores = ["#F0E2C6", "#E8CDB0", "#DDE5DF", "#EBD9C9", "#CFDAD8"];
  const g = [];
  for (let x = 6; x < 78; x += 1.5 + r() * 1.1) {
    const h = 1.3 + r() * 2.6;
    g.push(peca(new THREE.BoxGeometry(1.3 + r() * 0.7, h, 1.4), cores[Math.floor(r() * 5)], [x, h / 2, -72 - x * 0.05 + r()]));
  }
  g.push(peca(new THREE.BoxGeometry(80, 0.3, 1.2), "#EAD9AE", [44, 0.1, -70.5])); // their strip of sand
  return g;
}

/** A parasol with its chair, at (x, z): gores in two colours, leaning `inclina`. */
function guardaSol(x, z, [a, b], inclina, giro, cadeira = true) {
  const g = [];
  const topo = 2.15;
  const M = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(0.02, 0, inclina)).setPosition(x, 0, z);
  const poe = (p) => (p.applyMatrix4(M), p.computeVertexNormals(), g.push(p));
  poe(peca(new THREE.CylinderGeometry(0.025, 0.025, topo, 5), "#F4F1E6", [0, topo / 2, 0]));
  poe(peca(new THREE.ConeGeometry(1.25, 0.5, 8, 1, true), (px, _, pz) => (Math.floor(((Math.atan2(px, pz) / Math.PI + 1) * 4 + 0.001) % 8) % 2 ? a : b), [0, topo, 0]));
  if (cadeira) {
    const C = new THREE.Matrix4().makeRotationY(giro).setPosition(x + 0.7, 0, z + 0.35);
    for (const p of [
      peca(new THREE.BoxGeometry(0.55, 0.05, 0.5), a, [0, 0.28, 0]),
      peca(new THREE.BoxGeometry(0.55, 0.65, 0.05), b, [0, 0.58, -0.33], [-0.35, 0, 0]),
      ...[-0.25, 0.25].map((s) => peca(new THREE.BoxGeometry(0.04, 0.3, 0.5), "#F4F1E6", [s, 0.14, 0])),
    ]) {
      p.applyMatrix4(C);
      p.computeVertexNormals();
      g.push(p);
    }
  }
  return g;
}

/** Somebody far off: legs, trunk, head and an arm; in the water, only from the waist up. */
function banhista(x, z, pele, roupa, { y = 0, giro = 0, braco = 0.3 } = {}) {
  const M = new THREE.Matrix4().makeRotationY(giro).setPosition(x, y, z);
  return [
    peca(new THREE.BoxGeometry(0.13, 0.8, 0.14), pele, [-0.1, 0.4, 0.05]),
    peca(new THREE.BoxGeometry(0.13, 0.8, 0.14), pele, [0.1, 0.4, -0.08]),
    peca(new THREE.CylinderGeometry(0.17, 0.19, 0.28, 7), roupa, [0, 0.88, 0], [0, 0, 0], [1, 1, 0.7]),
    peca(new THREE.CylinderGeometry(0.22, 0.17, 0.5, 7), pele, [0, 1.22, 0], [0, 0, 0], [1, 1, 0.65]),
    peca(new THREE.IcosahedronGeometry(0.13, 1), (_, py) => (py > 0.03 ? "#2A1C14" : pele), [0, 1.62, 0]),
    peca(new THREE.BoxGeometry(0.08, 0.6, 0.08), pele, [-0.27, 1.18, 0], [0, 0, -0.18]),
    peca(new THREE.BoxGeometry(0.08, 0.6, 0.08), pele, [0.27 + 0.2 * Math.max(0, braco - 1), 1.18 + 0.2 * Math.max(0, braco - 1), 0], [0, 0, braco]),
  ].map((p) => (p.applyMatrix4(M), p.computeVertexNormals(), p));
}

/** What stands on any of the beaches: parasols in the place's `cores` and bathers. */
function montarBeira([a, b, c]) {
  const branco = "#F8F1E0";
  return [
    ...guardaSol(-7.6, -7.4, [a, branco], 0.1, 0.4),
    ...guardaSol(6.4, -8.3, [b, branco], -0.12, -0.3),
    ...guardaSol(-17.5, -7.6, ["#F2B134", branco], 0.06, 0.1, false),
    ...guardaSol(11.8, -6.8, [a, "#F2B134"], -0.08, -0.6),
    ...guardaSol(-13.2, -8.6, [c, branco], 0.08, 0.5),
    ...banhista(-14.6, -10.2, "#8A5A3C", "#2E86AB", { giro: 0.5 }),
    ...banhista(13.7, -10.6, "#D9A47C", "#E2574C", { giro: 1.4 }),
    ...banhista(14.5, -10.7, "#65402A", "#F2B134", { giro: -1.5, braco: 1.2 }),
    ...banhista(4.6, -10.9, "#B97E55", "#3E9E6B", { giro: 1.6 }),
    ...banhista(-9.8, -10.3, "#D9A47C", "#7A4B8C", { giro: -1.2 }),
    ...banhista(-1.2, -17, "#B97E55", "#E2574C", { y: -0.95, braco: 2.6 }),
    ...banhista(6.6, -19, "#8A5A3C", "#F2B134", { y: -1, braco: 0.4 }),
    ...banhista(-11.5, -18, "#D9A47C", "#2E86AB", { y: -0.95, braco: 2.4 }),
  ];
}

/** Rio's background: the hills, the avenue, a sailing boat and the islands' rocks. */
const fundoDoRio = () => [
  montarMorros(),
  ...montarOrla(),
  peca(new THREE.BoxGeometry(2.4, 0.4, 0.8), "#F4F1E6", [-9, 0.2, -52]),
  peca(new THREE.ConeGeometry(1.1, 3.6, 3), "#F8F1E0", [-8.8, 2.3, -52], [0, 0.5, 0], [1, 1, 0.12]),
  peca(new THREE.IcosahedronGeometry(1.5, 1), "#8FA596", [13, 0, -58], [0, 0, 0], [1.6, 0.7, 1]),
];

// ---- Natal -------------------------------------------------------------------------------------
// From photographs (Wikimedia Commons, Morro do Careca and Forte dos Reis Magos), as a reference
// only. The two stand kilometres apart: side by side here is the drawing's licence.

const NEVOA_NATAL = new THREE.Color("#DDEEE8");
const entre = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
const suave = (k) => k * k * (3 - 2 * k);
/** Through [x, y] points, eased. */
const contorno = (pts, x) => {
  const i = pts.findIndex(([a]) => x < a);
  if (i <= 0) return pts[i ? pts.length - 1 : 0][1];
  const [[xa, ya], [xb, yb]] = [pts[i - 1], pts[i]];
  return ya + (yb - ya) * suave(entre(x, xa, xb));
};
// the ridge, from the headland's cliff (left) to the village: the tall hump, the dip where the bald
// strip starts, the second hump
const CRISTA = [[-31, 0], [-29, 1.8], [-24, 3.5], [-16, 4], [-10, 5], [-4, 7.4], [1, 9.4], [5, 8.9], [11.5, 8.5], [15, 8], [21, 6.6], [27, 4], [33, 2.2], [36, 0]];

/** The Morro do Careca, its foot on z = 0 facing us: the green dune and the wide pale strip down it. */
function montarCareca() {
  const geo = new THREE.PlaneGeometry(67, 14, 150, 22).rotateX(-Math.PI / 2).translate(2.5, 0, -7);
  const p = geo.attributes.position;
  const sobe = (z) => suave(entre(-z, 0, 9)) * (1 - 0.7 * suave(entre(-z, 9.5, 14)));
  /** How far (m) a point is inside the strip: it falls to the left, wide at the top. */
  const faixa = (x, z) => {
    const alto = entre(-z, 0, 9);
    const meio = 1.4 + 7 * alto ** 1.15;
    return 2.5 + 1.6 * alto + 0.35 * Math.sin(z * 2.3) + 0.2 * Math.sin(z * 5.1 + 1) - Math.abs(x - meio);
  };
  for (let i = 0; i < p.count; i++) {
    const [x, z] = [p.getX(i), p.getZ(i)];
    const mata = 0.34 * Math.sin(x * 2.1 + z * 1.7) * Math.sin(x * 0.9 - z * 2.6) + 0.2 * Math.sin(x * 4.3 + z * 3.1);
    const careca = entre(faixa(x, z), -0.3, 0.5);
    p.setY(i, Math.max(-0.2, contorno(CRISTA, x) * sobe(z) + mata * (1 - careca) * entre(-z, 0.3, 2) - 0.35 * careca * entre(-z, 1, 3)) - 0.05);
  }
  const [verde, escuro, areia, sombra, falesia] = ["#33703E", "#22552F", "#FFFFFF", "#FFF3DA", "#D9A56E"].map((c) => new THREE.Color(c));
  const c = new THREE.Color();
  return peca(geo, (x, y, z) => {
    if (faixa(x, z) > 0) return c.lerpColors(sombra, areia, 0.5 + 0.5 * Math.sin(x * 1.7 + z * 0.9));
    // the little bald patch up by the top, and the headland's red cliffs
    if (Math.hypot((x - 4.4) / 2.3, (z + 8.7) / 0.8) < 1) return c.copy(sombra);
    if (x < -17.5 && x > -28.5 && y < 2.6 + 0.4 * Math.sin(x * 2) && y > 0.25) return c.lerpColors(falesia, sombra, 0.5 + 0.5 * Math.sin(x * 2.9));
    return c.lerpColors(verde, escuro, 0.5 + 0.5 * Math.sin(x * 1.9 + z * 2.3) * Math.cos(x * 0.7)).lerp(NEVOA_NATAL, 0.08);
  });
}

/** The village at the dune's foot, on the right: low houses, white and tile. */
function montarVila() {
  const r = sorteio(31);
  const g = [];
  for (let x = 16; x < 32; x += 1.5 + r()) {
    const [l, h] = [1 + r() * 0.8, 0.6 + r() * 0.7];
    g.push(peca(new THREE.BoxGeometry(l, h, 1), "#FBF5E8", [x, h / 2, 0.6]), peca(new THREE.CylinderGeometry(0.1, l * 0.72, 0.4, 4), "#C4653F", [x, h + 0.2, 0.6], [0, Math.PI / 4, 0]));
  }
  return g;
}

/** The Forte dos Reis Magos: a low white star on the reef, the tiled quarters round its chapel, the footbridge. */
function montarForte() {
  const g = [];
  const estrela = (fora, dentro, alto, y, cor) => {
    const f = new THREE.Shape();
    for (let i = 0; i < 5; i++) {
      // each point a bastion: blunt at the end, not a needle
      const a = (i / 5) * 2 * Math.PI + Math.PI / 2;
      for (const [d, da] of [[fora, -0.13], [fora, 0.13], [dentro, 0.42], [dentro, Math.PI * 0.4 - 0.42]]) f.lineTo(d * Math.cos(a + da), d * Math.sin(a + da));
    }
    return peca(new THREE.ExtrudeGeometry(f, { depth: alto, bevelEnabled: false }).rotateX(-Math.PI / 2), cor, [0, y, 0]);
  };
  g.push(estrela(9.4, 6.6, 0.5, 0, "#8C7B66"));
  // whitewash, stained by the tide at the foot
  g.push(estrela(8.4, 5.7, 1.9, 0.5, (x, y) => (y < 0.7 ? "#D8D2C2" : "#FFFDF4")));
  g.push(peca(new THREE.CylinderGeometry(3.7, 5, 1.05, 5), "#C2603B", [0, 2.85, 0], [0, Math.PI, 0]));
  g.push(peca(new THREE.CylinderGeometry(2.6, 2.6, 0.12, 5), "#8E4A30", [0, 3.36, 0], [0, Math.PI, 0]));
  // the chapel's white lantern and its pyramid
  g.push(peca(new THREE.BoxGeometry(1.9, 1.7, 1.9), "#FFFDF4", [0, 3.9, 0], [0, 0.3, 0]));
  g.push(peca(new THREE.ConeGeometry(1.55, 1.25, 4), "#E9E2D0", [0, 5.35, 0], [0, 0.3 + Math.PI / 4, 0]));
  g.push(peca(new THREE.BoxGeometry(0.5, 0.75, 0.1), "#5A4A3A", [0.28, 3.95, 0.93], [0, 0.3, 0]));
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * 2 * Math.PI + Math.PI / 2;
    const [x, z] = [7.7 * Math.cos(a), -7.7 * Math.sin(a)];
    g.push(peca(new THREE.CylinderGeometry(0.5, 0.42, 1.1, 7), "#FFFDF4", [x, 2.9, z]), peca(new THREE.ConeGeometry(0.62, 0.65, 7), "#D9D0BC", [x, 3.75, z]));
  }
  // the footbridge to the land, off to the right, and the reef it all stands on
  g.push(peca(new THREE.BoxGeometry(34, 0.3, 1.1), "#EFE6D2", [23, 1.0, 3.2], [0, -0.1, 0]));
  for (let k = 0; k < 11; k++) g.push(peca(new THREE.BoxGeometry(0.4, 1, 0.9), "#B9AD97", [9 + k * 3, 0.4, 1.8 + k * 0.3]));
  const r = sorteio(17);
  for (let k = 0; k < 26; k++) {
    const x = -19 + k * 1.5 + r();
    g.push(peca(new THREE.IcosahedronGeometry(0.75 + r() * 0.5, 0), r() < 0.5 ? "#6E5F4E" : "#85745F", [x, 0.02, 5.6 + 1.6 * Math.sin(k * 0.7)], [0, r() * 3, 0], [1.7, 0.42, 1]));
    if (k % 2) g.push(peca(new THREE.BoxGeometry(2.6, 0.06, 0.3), "#FFFFFF", [x, 0.12, 6.9 + 1.6 * Math.sin(k * 0.7)]));
  }
  return g;
}

/** A jangada: the log raft, its bent mast and the big triangular sail full of wind. */
function jangada(x, z, vela, s = 1) {
  const f = new THREE.Shape([[0, 0.3], [0.1, 3.7], [-0.35, 2.6], [-1.9, 0.95]].map((q) => new THREE.Vector2(...q)));
  return [
    peca(new THREE.BoxGeometry(3, 0.22, 0.95), "#C98B4A", [x, 0.16, z], [0, 0.12, 0], s),
    peca(new THREE.BoxGeometry(2.4, 0.12, 0.8), "#2C6FA8", [x, 0.34 * s, z], [0, 0.12, 0], s),
    peca(new THREE.CylinderGeometry(0.05, 0.07, 3.7, 5), "#8A6236", [x + 0.35 * s, 1.95 * s, z], [0, 0, 0.02], s),
    peca(new THREE.ShapeGeometry(f), vela, [x + 0.3 * s, 0.25 * s, z + 0.03], [0, 0.12, 0], s),
  ];
}

/** Pale low dunes with a little green, all along the horizon on the right. */
function montarDunas() {
  const geo = new THREE.PlaneGeometry(130, 10, 90, 5).rotateX(-Math.PI / 2).translate(52, 0, -104);
  const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const [x, z] = [p.getX(i), p.getZ(i)];
    p.setY(i, (1.5 + 1.1 * Math.sin(x * 0.13) + 0.7 * Math.sin(x * 0.31 + 1)) * Math.sin(Math.PI * entre(z, -109, -99)) * entre(x, 40, 58) - 0.05);
  }
  return peca(geo, (x, y, z) => (Math.sin(x * 0.37) + Math.sin(x * 0.9 + z) > 0.95 ? "#8FB27E" : "#F2E2BE"));
}

const fundoDeNatal = () => [montarDunas(), ...jangada(-7.5, -35, "#FFF8E6", 0.8), ...jangada(3.4, -30, "#F6B92B", 0.62), ...jangada(-22, -33, "#FFF8E6", 0.75)];

/** What changes from a beach to the other. `marcos`: the landmarks that follow the picture's shape. */
const PRAIAS = {
  rio: {
    areia: "#EBCB8F",
    mar: [[0.27, 0.66, 0.62], [0.055, 0.4, 0.45], [0.03, 0.25, 0.36], "#9FD0D6"],
    ceu: ["#3E9CCB", "#86C9DF", "#DDEFE6"],
    sol: [0xfff0cf, 2.35],
    neblina: NEBLINA,
    guardaSois: ["#E2574C", "#2E86AB", "#3E9E6B"],
    fundo: fundoDoRio,
  },
  natal: {
    areia: "#F1D9A6",
    mar: [[0.4, 0.8, 0.7], [0.1, 0.58, 0.56], [0.04, 0.4, 0.5], "#A9DCDC"],
    ceu: ["#2F97D6", "#7FCBE8", "#E6F4EA"],
    sol: [0xfff4d8, 2.55],
    neblina: NEVOA_NATAL,
    guardaSois: ["#2B62B5", "#F08A24", "#2B62B5"],
    fundo: fundoDeNatal,
    marcos: { careca: () => [montarCareca(), ...montarVila()], forte: montarForte },
  },
};
export const NOMES_PRAIAS = Object.keys(PRAIAS);

// ---- the sky ---------------------------------------------------------------------------------

function pintarCeu([alto, meio, baixo]) {
  const t = document.createElement("canvas");
  t.width = 8;
  t.height = 256;
  const g = t.getContext("2d");
  const d = g.createLinearGradient(0, 0, 0, 256);
  d.addColorStop(0, alto);
  d.addColorStop(0.55, meio);
  d.addColorStop(1, baixo);
  g.fillStyle = d;
  g.fillRect(0, 0, 8, 256);
  return emSrgb(t);
}
const emSrgb = (t) => {
  const m = new THREE.CanvasTexture(t);
  m.colorSpace = THREE.SRGBColorSpace;
  return m;
};

/** A strip of cartoon clouds: round heaps on a flat foot, lit on top. */
function pintarNuvens() {
  const [W, H] = [2048, 256];
  const t = document.createElement("canvas");
  t.width = W;
  t.height = H;
  const g = t.getContext("2d");
  const r = sorteio(23);
  for (let i = 0; i < 9; i++) {
    const [cx, base, esc] = [W * ((i + 0.3 + 0.4 * r()) / 9), 110 + r() * 110, 0.5 + r() * 0.6];
    const bolas = Array.from({ length: 6 }, (_, k) => [(k - 2.5) * 27 * esc, (22 + 24 * Math.sin((Math.PI * (k + 0.6)) / 6.2) * (0.7 + 0.5 * r())) * esc]);
    for (const [cor, dy, k] of [["#C6E0E6", 0, 1], ["#FFFFFF", -5 * esc, 0.93]]) {
      g.save();
      g.beginPath();
      g.rect(cx - 200, 0, 400, base + dy * 0.6);
      g.clip();
      g.fillStyle = cor;
      g.beginPath();
      for (const [x, s] of bolas) g.moveTo(cx + x + s, base), g.arc(cx + x, base - s * 0.25 + dy, s * k, 0, 6.3);
      g.fill();
      g.restore();
    }
  }
  const m = emSrgb(t);
  m.wrapS = THREE.RepeatWrapping;
  return m;
}

// ---- the coconut trees and the flag --------------------------------------------------------------

/** A coconut tree: {grupo, copa}: the trunk bends from its foot, the crown a little more. */
function coqueiro(material, alto, curva, semente) {
  const r = sorteio(semente);
  const grupo = new THREE.Group();
  const eixo = new THREE.QuadraticBezierCurve3(new THREE.Vector3(), new THREE.Vector3(curva * 0.2, alto * 0.55, 0), new THREE.Vector3(curva, alto, 0));
  const tronco = [];
  for (let i = 0; i < 9; i++) {
    const a = eixo.getPoint(i / 9);
    const b = eixo.getPoint((i + 1) / 9);
    const g = new THREE.CylinderGeometry(0.115 - i * 0.004, 0.15 - i * 0.006, a.distanceTo(b) * 1.04, 7);
    tronco.push(peca(g, i % 2 ? "#8B6A44" : "#9C7A52", a.clone().lerp(b, 0.5).toArray(), [0, 0, -Math.atan2(b.x - a.x, b.y - a.y)]));
  }
  const folhas = [];
  for (let i = 0; i < 11; i++) {
    const longo = 1.75 + r() * 0.5;
    const g = new THREE.PlaneGeometry(0.62, longo, 2, 6).rotateX(-Math.PI / 2).translate(0, 0, longo / 2);
    const p = g.attributes.position;
    const cai = 0.3 + r() * 0.35;
    for (let k = 0; k < p.count; k++) {
      const z = p.getZ(k) / longo;
      const x = p.getX(k);
      const serra = Math.round(z * 6) % 2 ? 0.62 : 1; // the edge in teeth
      p.setXYZ(k, x * Math.sin(Math.PI * Math.min(1, 0.12 + z * 0.9)) * serra, 0.55 * z - (cai + 0.9) * z * z - Math.abs(x) * 0.5, p.getZ(k) * (1 - 0.12 * z));
    }
    folhas.push(peca(g, i % 3 ? "#3C8B4C" : "#59A655", [0, 0, 0], [0, (i / 11) * 6.28 + r() * 0.3, 0]));
  }
  for (let i = 0; i < 4; i++) folhas.push(peca(new THREE.IcosahedronGeometry(0.12, 0), "#7A5A2C", [0.16 * Math.cos(i * 1.6), -0.12, 0.16 * Math.sin(i * 1.6)]));
  const malha = new THREE.Mesh(mergeGeometries(tronco), material);
  const copa = new THREE.Mesh(mergeGeometries(folhas), material);
  copa.position.set(curva, alto, 0);
  grupo.add(malha, copa);
  return { grupo, copa, fase: r() * 6 };
}

const RAJADAS = 26;

/**
 * The beach `qual` (NOMES_PRAIAS) in `cena`. Returns {enquadrar(meia, raio, abre): the trees, the flag
 * and the landmarks at the sides of a picture `meia` m wide each way at the circle and `abre` m a
 * metre further, atualizar(t, vento, [dx, dz]), descartar()}: `vento` 0-1, how strong it blows now
 * and to where. `calmo`: the sea, the clouds and the sand in the air stay still.
 */
export function montarPraia(palco, { calmo = false, qual = "rio" } = {}) {
  const P = PRAIAS[qual] ?? PRAIAS.rio;
  const cena = new THREE.Group(); // all of it, to leave together (`descartar`)
  palco.add(cena);
  palco.background = pintarCeu(P.ceu);
  palco.fog = new THREE.Fog(P.neblina, 40, 160);
  const hemi = new THREE.HemisphereLight(0xfff4e0, 0xc9a870, 1.75);
  const sol = new THREE.DirectionalLight(...P.sol);
  sol.position.set(-9, 15, 9);
  sol.castShadow = true;
  sol.shadow.mapSize.set(1024, 1024);
  Object.assign(sol.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 4, far: 36 });
  sol.shadow.bias = -0.0005;
  sol.shadow.normalBias = 0.02;
  const contra = new THREE.DirectionalLight(0xd6eeff, 0.7); // off the sea: a rim on the players
  contra.position.set(10, 9, -20);
  cena.add(hemi, sol, sol.target, contra);

  const chao = new THREE.Mesh(new THREE.PlaneGeometry(150, 44).rotateX(-Math.PI / 2).translate(0, 0, 4), new THREE.MeshLambertMaterial({ map: texturaAreia(false, P.areia) }));
  chao.material.map.repeat.set(15, 4.4);
  const roda = new THREE.Mesh(new THREE.CircleGeometry(1, 48).rotateX(-Math.PI / 2), new THREE.MeshLambertMaterial({ map: texturaAreia(true, P.areia) }));
  roda.position.y = 0.004;
  roda.receiveShadow = chao.receiveShadow = true;
  // the trampled patch melts into the rest
  const alfa = new THREE.BufferAttribute(new Float32Array(roda.geometry.attributes.position.count * 4).fill(1), 4);
  for (let i = 1; i < alfa.count; i++) alfa.setW(i, 0);
  roda.geometry.setAttribute("color", alfa);
  Object.assign(roda.material, { vertexColors: true, transparent: true, depthWrite: false });
  cena.add(chao, roda);

  const [raso, meio, fundo] = P.mar.slice(0, 3).map((c) => ({ value: new THREE.Vector3(...c) }));
  const cores = { raso, meio, fundo, longe: { value: new THREE.Color(P.mar[3]) } };
  const mar = new THREE.Mesh(
    new THREE.PlaneGeometry(320, 130).rotateX(-Math.PI / 2).translate(0, 0.012, BEIRA + 3.4 - 65),
    new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, ...cores }, vertexShader: MAR_VERTICE, fragmentShader: MAR_FRAGMENTO }),
  );
  cena.add(mar);
  const pintado = new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true, side: THREE.DoubleSide, fog: false });
  cena.add(new THREE.Mesh(mergeGeometries([...montarBeira(P.guardaSois), ...P.fundo()]), pintado));
  const clara = new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true, side: THREE.DoubleSide, fog: false, color: new THREE.Color(1.3, 1.36, 1.5) }); // white stays white under the tone mapping
  const marcos = Object.fromEntries(Object.entries(P.marcos ?? {}).map(([nome, f]) => [nome, new THREE.Mesh(mergeGeometries(f()), clara)]));
  for (const m of Object.values(marcos)) cena.add(m);

  const nuvens = new THREE.Mesh(new THREE.PlaneGeometry(300, 30), new THREE.MeshBasicMaterial({ map: pintarNuvens(), transparent: true, depthWrite: false, fog: false }));
  nuvens.position.set(0, 15, -125);
  nuvens.renderOrder = -1;
  cena.add(nuvens);

  const tinta = new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true, side: THREE.DoubleSide });
  const coqueiros = [coqueiro(tinta, 4.3, 0.9, 5), coqueiro(tinta, 3.5, -0.7, 8), coqueiro(tinta, 5.0, -1.1, 12)];
  for (const c of coqueiros) cena.add(c.grupo);

  // the lifeguards' flag: the wind to be read at a glance
  const mastro = new THREE.Group();
  const haste = new THREE.Mesh(peca(new THREE.CylinderGeometry(0.03, 0.04, 3.1, 6), "#F8F1E0", [0, 1.55, 0]), tinta);
  const pano = new THREE.Mesh(new THREE.PlaneGeometry(1.15, 0.72, 10, 3).translate(0.575, 0, 0), new THREE.MeshLambertMaterial({ side: THREE.DoubleSide, vertexColors: true }));
  const base = Float32Array.from(pano.geometry.attributes.position.array);
  const pintura = new Float32Array(base.length);
  const [verm, amar] = [new THREE.Color("#D9412F"), new THREE.Color("#F6B92B")];
  for (let i = 0; i < base.length / 3; i++) (base[3 * i + 1] > 0 ? verm : amar).toArray(pintura, 3 * i);
  pano.geometry.setAttribute("color", new THREE.BufferAttribute(pintura, 3));
  pano.position.y = 2.7;
  pano.castShadow = false;
  mastro.add(haste, pano);
  cena.add(mastro);

  // sand blown low across the circle
  const areiaNoAr = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xfffaf0, transparent: true, opacity: 0.8, depthWrite: false }), RAJADAS);
  areiaNoAr.frustumCulled = false;
  areiaNoAr.count = 0;
  cena.add(areiaNoAr);
  const [m, q, p, e, Y] = [new THREE.Matrix4(), new THREE.Quaternion(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(0, 1, 0)];

  return {
    /** The landmarks' boxes in the world (the dune's: its bald strip), for the checks. */
    marcos: () =>
      Object.entries(marcos).map(([nome, m]) => {
        const [a, b] = nome === "careca" ? [[-1, 0, 0], [12, 9, 0]] : [[-8.5, 0, 0], [8.5, 5.8, 0]];
        return { nome, a: a.map((v, i) => v * m.scale.x + m.position.getComponent(i)), b: b.map((v, i) => v * m.scale.x + m.position.getComponent(i)) };
      }),
    descartar() {
      cena.removeFromParent();
      palco.background.dispose();
      cena.traverse((o) => {
        o.geometry?.dispose();
        o.material?.map?.dispose();
        o.material?.dispose();
        o.shadow?.map?.dispose();
      });
    },
    enquadrar(meia, raio, abre) {
      if (marcos.careca) {
        // both whole on a wide picture; on a tall one the dune comes first and the fort shrinks
        const cabe = 82 * abre;
        const k = Math.min(1, Math.max(0.62, cabe / 42));
        marcos.careca.scale.setScalar(k);
        marcos.careca.position.set(Math.max(-36, -0.62 * cabe + 0.5), 0, -68);
        const f = Math.min(1, Math.max(0.66, cabe / 56));
        marcos.forte.scale.setScalar(f);
        const alto = abre < 0.45; // taller than wide
        marcos.forte.position.set(alto ? 72 * abre * 0.52 : abre < 0.95 ? 36 : 33, 0, alto ? -66 : -54);
      }
      roda.scale.set(raio * 1.5, 1, raio * 1.35);
      const lado = Math.max(3.6, meia);
      coqueiros[0].grupo.position.set(-lado * 1.32 - 0.6, 0, -4.6);
      coqueiros[1].grupo.position.set(-lado * 1.32 - 2.3, 0, -6.2);
      coqueiros[2].grupo.position.set(lado * 1.5 + 0.9, 0, -5.6);
      mastro.position.set(lado * 1.2 + 0.1, 0, -4.9);
    },
    atualizar(t, vento, [dx, dz]) {
      const s = calmo ? 0 : t / 1000;
      mar.material.uniforms.t.value = s;
      nuvens.material.map.offset.x = s * 0.0006;
      // the trees lean the way the wind goes, and shake with it
      const lado = dx < 0 ? -1 : 1;
      for (const c of coqueiros) {
        const treme = calmo ? 0 : Math.sin(s * (1.3 + 4.2 * vento) + c.fase) * (0.012 + 0.03 * vento);
        c.grupo.rotation.z = -lado * 0.13 * vento + treme;
        c.copa.rotation.z = -lado * 0.34 * vento + 2.2 * treme;
        c.copa.rotation.y = calmo ? 0 : 0.05 * Math.sin(s * (0.9 + 5 * vento) + c.fase);
      }
      // slack along the pole, or out on the wind
      pano.rotation.y = Math.atan2(-dz, dx);
      const pos = pano.geometry.attributes.position;
      const solto = 0.16 + 0.84 * vento;
      for (let i = 0; i < pos.count; i++) {
        const x = base[3 * i];
        const bate = calmo ? 0.4 : Math.sin(x * 5.5 - s * (3 + 9 * vento));
        pos.setXYZ(i, x * solto, base[3 * i + 1] - x * (1 - solto) * 0.85, x * 0.16 * bate * (0.4 + 0.6 * vento));
      }
      pos.needsUpdate = true;
      areiaNoAr.count = calmo || vento < 0.05 ? 0 : RAJADAS;
      if (areiaNoAr.count) {
        q.setFromAxisAngle(Y, Math.atan2(-dz, dx));
        for (let i = 0; i < RAJADAS; i++) {
          const f = (s * (0.55 + 0.25 * ((i * 0.37) % 1)) + i * 0.618) % 1;
          const ao = (f - 0.5) * 13;
          const de = (((i * 0.381) % 1) - 0.5) * 9;
          p.set(dx * ao - dz * de, 0.06 + 0.5 * ((i * 0.27) % 1), dz * ao + dx * de);
          m.compose(p, q, e.set(0.9 + 0.7 * ((i * 0.53) % 1), 1, 0.05 * vento * Math.sin(Math.PI * f)));
          areiaNoAr.setMatrixAt(i, m);
        }
        areiaNoAr.instanceMatrix.needsUpdate = true;
      }
    },
  };
}
