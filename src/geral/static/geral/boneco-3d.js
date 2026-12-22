// The shared 3D players: the rounded cartoon rig, hair and skin (visual-jogador.js), the clubs'
// kits and the number on the back, and the contact shadows that keep everyone on the grass.
import * as THREE from "../vendor/three/three.module.js";
import { COR, claro } from "./campo-3d.js";
import { caracterizar } from "./idolos-3d.js";
import { ESTAMPAS_HISTORICAS, HISTORICOS } from "./uniformes-historicos.js";

// ---------------------------------------------------------------------------------------
// Players: rounded, in real proportions (dev, 2026-11-26, mockup "A · arredondado"): a capsule
// torso, cylinder shorts, a sphere head with hair, capsule limbs on hip/knee and shoulder/elbow
// pivots, soft shading. Faceless. The group's origin is the hip, so a dive is a translation plus
// a roll around the hip; `corpo` stretches along the body in the cartoon dive.

const QUADRIL = 0.95; // hip height of a standing player at scale 1
const GOLEIRO_QUADRIL = 0.88; // the keeper's, knees bent in his ready stance
const CINTURA = 0.22; // the waist, over the hip: where the chest turns apart from the pelvis
const EIXO_Z = new THREE.Vector3(0, 0, 1);
const padrao = (cor) => new THREE.MeshStandardMaterial({ color: cor, roughness: 0.75, metalness: 0 });

// The torso's capsule wraps its texture once around (CapsuleGeometry: u = 0 on -x, the chest
// (+z) at u = 0.25, the back at 0.75; v from the bottom). The chest and back panels are
// FRENTE_U wide each side of their centre; the rest is the sides, under the sleeves.
const FRENTE_U = 0.18;
const TELA_CAMISA = 512;
// The number in the site's display face (base.html.j2 loads it), the condensed block of a real
// kit; "Arial Black" fell back to whatever the system had, and looked off.
const FONTE_NUMERO = '"Big Shoulders Display", "Arial Narrow", Impact, sans-serif'; // the number stays crisp in the kicker camera's push-in

let GEO = null;
function geometrias() {
  if (GEO) return GEO;
  const cap = (r, l, seg = 10) => new THREE.CapsuleGeometry(r, l, 4, seg);
  // A cap of hair: the top of a sphere down to `ate` (radians from the crown).
  const calota = (r, ate) => new THREE.SphereGeometry(r, 24, 10, 0, Math.PI * 2, 0, ate);
  const bota = cap(0.045, 0.14, 8).rotateX(Math.PI / 2);
  GEO = {
    tronco: cap(0.19, 0.32, 16),
    calcao: new THREE.CylinderGeometry(0.2, 0.22, 0.2, 14),
    pescoco: new THREE.CylinderGeometry(0.055, 0.065, 0.1, 8),
    cabeca: new THREE.SphereGeometry(0.13, 16, 12),
    coxa: cap(0.075, 0.27),
    canela: cap(0.065, 0.29),
    bota,
    braco: cap(0.06, 0.17),
    ante: cap(0.05, 0.17),
    mao: new THREE.SphereGeometry(0.05, 10, 8),
    luva: new THREE.SphereGeometry(0.075, 10, 8),
    faixa: new THREE.TorusGeometry(0.128, 0.016, 6, 20).rotateX(Math.PI / 2),
    // hair: the cap on the head and, for some styles, one extra piece
    curto: calota(0.136, Math.PI / 1.85),
    raspado: calota(0.1335, Math.PI / 2.2),
    black: new THREE.SphereGeometry(0.175, 14, 10),
    // a mohawk: a crest along the crown, from the forehead to the nape (an arc in the y-z plane)
    moicano: new THREE.TorusGeometry(0.124, 0.034, 8, 20, Math.PI * 0.72).rotateY(Math.PI / 2).rotateX(-0.2),
    coque: new THREE.SphereGeometry(0.055, 10, 8),
  };
  return GEO;
}

// Each style: the cap's geometry, its offset, scale and tilt on the head, and the extra piece.
// The caps tip back (`inc`, radians), so the hairline sits high on the forehead and low on the
// nape, never a straight band all round (that read as a helmet, or with a high top, a hat).
// (the caps follow the head's ellipsoid, a few mm over it, so they still cover it tipped)
const CURTO = { calota: "curto", pos: [0, 0, -0.006], esc: [0.93, 1.07, 1.03], inc: -0.42 };
const RASPADO = { calota: "raspado", pos: [0, 0, -0.004], esc: [0.95, 1.07, 1.02], inc: -0.36 };
const ESTILOS = {
  curto: CURTO,
  raspado: RASPADO,
  black: { calota: "black", pos: [0, 0.055, -0.05], esc: [1, 0.9, 0.9], inc: 0 },
  // a high top: the short cap drawn up tall, one smooth dome (a separate block on top read as a hat)
  topo: { ...CURTO, pos: [0, 0.004, -0.01], esc: [1.0, 1.42, 1.06], inc: -0.22 },
  careca: null,
  moicano: { ...RASPADO, extra: ["moicano", [0, 0, -0.006], [0.5, 1.08, 1.04]] },
  coque: { ...CURTO, extra: ["coque", [0, 0.07, -0.14], [1, 1, 1]] },
};

function montarJogador({ camisa, calcao, meia, luvas = null, cabelo = COR.tinta }) {
  const G = geometrias();
  const grupo = new THREE.Group();
  const corpo = new THREE.Group(); // everything hangs from the hip (y = 0 here)
  grupo.add(corpo);
  // One material per piece of the kit: vestirJogador() swaps colours and maps. `camisa` is the
  // torso (its own canvas: chest, back with the number, sides); `lado` the sleeves.
  const mats = {
    camisa: padrao(camisa),
    lado: padrao(camisa),
    calcao: padrao(calcao),
    meia: padrao(meia),
    pele: padrao(COR.pele),
    cabelo: padrao(cabelo),
    faixa: padrao(COR.giz),
  };
  // Only the big pieces cast shadows (torso, shorts, head, legs): fewer draw calls on phones.
  const add = (pai, geo, mat, x = 0, y = 0, z = 0, s = null, sombra = false) => {
    const m = new THREE.Mesh(geo, mat);
    m.position.set(x, y, z);
    if (s) m.scale.set(...s);
    m.castShadow = sombra;
    pai.add(m);
    return m;
  };
  // The chest turns on the waist, apart from the pelvis (`corpo`: the shorts and the legs): the
  // shoulders against the hips on the run and through the kick (dev, 2026-12-02: less wooden).
  const peito = new THREE.Group();
  peito.position.y = CINTURA;
  corpo.add(peito);
  const tronco = add(peito, G.tronco, mats.camisa, 0, 0.37 - CINTURA, 0, [1.18, 1, 0.72], true);
  add(corpo, G.calcao, mats.calcao, 0, 0.02, 0, [1, 1, 0.75], true);
  add(peito, G.pescoco, mats.pele, 0, 0.72 - CINTURA, 0);
  const cabeca = new THREE.Group();
  cabeca.position.set(0, 0.87 - CINTURA, 0);
  peito.add(cabeca);
  add(cabeca, G.cabeca, mats.pele, 0, 0, 0, [0.92, 1.05, 1], true);
  const calota = add(cabeca, G.curto, mats.cabelo, ...ESTILOS.curto.pos, ESTILOS.curto.esc);
  const extra = add(cabeca, G.coque, mats.cabelo);
  extra.visible = false;
  const faixa = add(cabeca, G.faixa, mats.faixa, 0, 0.045, -0.005, [0.93, 1, 1.03]);
  faixa.rotation.x = -0.12;
  faixa.visible = false;
  // boots and gloves are in `mats` too, so whoever disposes a player frees them all
  const botas = (mats.botas = padrao(COR.tinta));
  if (luvas) mats.luvas = padrao(luvas);
  const perna = (x) => {
    const quadril = new THREE.Group();
    quadril.position.set(x, -0.04, 0);
    corpo.add(quadril);
    add(quadril, G.coxa, mats.pele, 0, -0.21, 0, null, true);
    const joelho = new THREE.Group();
    joelho.position.y = -0.42;
    quadril.add(joelho);
    add(joelho, G.canela, mats.meia, 0, -0.21, 0, null, true);
    // the ankle: the animations keep a planted boot flat and point the kicking one
    const tornozelo = new THREE.Group();
    tornozelo.position.y = -0.44;
    joelho.add(tornozelo);
    add(tornozelo, G.bota, botas, 0, 0, 0.06, [1.1, 1, 1]);
    return { quadril, joelho, tornozelo };
  };
  const braco = (x) => {
    const ombro = new THREE.Group();
    ombro.position.set(x, 0.6 - CINTURA, 0);
    peito.add(ombro);
    add(ombro, G.braco, mats.lado, 0, -0.145, 0);
    const cotovelo = new THREE.Group();
    cotovelo.position.y = -0.29;
    ombro.add(cotovelo);
    // A keeper's long sleeves and gloves.
    add(cotovelo, G.ante, luvas ? mats.lado : mats.pele, 0, -0.135, 0);
    add(cotovelo, luvas ? G.luva : G.mao, luvas ? mats.luvas : mats.pele, 0, -0.3, 0);
    return { ombro, cotovelo };
  };
  // pernaE/bracoE on -x: the player's right (he faces +z); the kicking leg is pernaE.
  const pE = perna(-0.1);
  const pD = perna(0.1);
  const bE = braco(-0.23);
  const bD = braco(0.23);
  const partes = {
    corpo,
    peito,
    tronco,
    cabeca,
    pernaE: pE.quadril,
    pernaD: pD.quadril,
    joelhoE: pE.joelho,
    joelhoD: pD.joelho,
    tornozeloE: pE.tornozelo,
    tornozeloD: pD.tornozelo,
    bracoE: bE.ombro,
    bracoD: bD.ombro,
    cotoveloE: bE.cotovelo,
    cotoveloD: bD.cotovelo,
  };
  grupo.position.y = QUADRIL;
  const j = { grupo, partes, mats, cabelo: { calota, extra, faixa, inc: CURTO.inc }, quadril: QUADRIL, tela: null, mapa: null };
  descansar(j);
  return j;
}

const ARTICULACOES = ["corpo", "peito", "pernaE", "pernaD", "joelhoE", "joelhoD", "tornozeloE", "tornozeloD", "bracoE", "bracoD", "cotoveloE", "cotoveloD"];

/** Standing at ease: every joint straight but the elbows, arms a little off the torso. */
function descansar(j) {
  const p = j.partes;
  for (const k of ARTICULACOES) p[k].rotation.set(0, 0, 0);
  p.corpo.scale.set(1, 1, 1);
  p.cabeca.rotation.set(0, 0, 0);
  j.cabelo.calota.rotation.set(j.cabelo.inc ?? 0, 0, 0);
  j.cabelo.extra.rotation.set(0, 0, 0);
  p.bracoE.rotation.z = -0.12;
  p.bracoD.rotation.z = 0.12;
  p.cotoveloE.rotation.x = -0.25;
  p.cotoveloD.rotation.x = -0.25;
}

/** A player's look ({pele, cabelo, corCabelo, faixa, escala}, visual-jogador.js; an idol's, with `idolo`
 * and the `nome` for his shirt, idolos.js). */
function aplicarVisual(j, v) {
  j.jeito = v?.jeito ?? null; // how he moves (visual-jogador.js jeito): animacao-3d.js reads it
  j.nome = v?.nome ?? null; // on his back, over the number (corpo-novo.js)
  caracterizar(j, v?.idolo);
  if (!v) return;
  j.mats.pele.color.set(v.pele);
  j.mats.cabelo.color.set(v.corCabelo);
  const { calota, extra, faixa } = j.cabelo;
  const e = ESTILOS[v.cabelo] ?? null;
  calota.visible = Boolean(e);
  j.cabelo.inc = 0;
  extra.visible = Boolean(e?.extra);
  if (e) {
    calota.geometry = GEO[e.calota];
    calota.position.set(...e.pos);
    calota.scale.set(...e.esc);
    j.cabelo.inc = e.inc;
    calota.rotation.x = e.inc;
    if (e.extra) {
      const [geo, pos, esc] = e.extra;
      extra.geometry = GEO[geo];
      extra.position.set(...pos);
      extra.scale.set(...esc);
    }
  }
  // A headband sits over short hair only; an afro or a high top would swallow it.
  faixa.visible = Boolean(v.faixa) && ["curto", "raspado", "careca", "moicano", "coque"].includes(v.cabelo);
  if (v.faixa) j.mats.faixa.color.set(v.faixa);
  j.quadril = QUADRIL * (v.escala ?? 1);
  j.grupo.scale.setScalar(v.escala ?? 1);
}

// ---------------------------------------------------------------------------------------
// Kits: each club's pattern on the shirt's chest and back (small canvas textures), the sides
// and sleeves plain or wrapped by the same hoops, plain shorts and socks; the club's 16-bit
// crest on the chest (dev, 2026-12-02; before, no crests: docs/features/identidade-visual-times.md). Two players of the same team: the one who joined
// second wears the away kit ("fora"). Keepers wear their club's usual goalkeeper colour (dev,
// 2026-11-26): Flamengo yellow, Vasco orange, Palmeiras sky blue, Náutico black, CSA yellow
// and blue; ABC's is a guess (green), no source found.

const BRANCO = "#FFFFFF";
const PRETO = "#141414";
const KIT_COR = { flamengo: "#B3121B", vasco: PRETO, palmeiras: "#006437", abc: PRETO, nautico: "#C60000", csa: "#1B4B9B", bahia: "#0057B8" };
const VERMELHO_BAHIA = "#D0101A";

/** Shirt patterns, drawn in a w×h box; x runs left to right as you look at that panel. */
const ESTAMPAS = {
  // horizontal hoops, `cores` repeating from the collar down; `fio`, a thread between them
  aros: (g, { cores, n, fio }, w, h) => {
    for (let i = 0; i < n; i++) (g.fillStyle = cores[i % cores.length]), g.fillRect(0, (h * i) / n, w, h / n + 1);
    if (fio) for (let i = 1; i < n; i++) (g.fillStyle = fio), g.fillRect(0, h * (i / n - 0.007), w, h * 0.014);
  },
  // vertical stripes, the same
  listras: (g, { cores, n, fio }, w, h) => {
    for (let i = 0; i < n; i++) (g.fillStyle = cores[i % cores.length]), g.fillRect((w * i) / n, 0, w / n + 1, h);
    if (fio) for (let i = 1; i < n; i++) (g.fillStyle = fio), g.fillRect(w * (i / n - 0.009), 0, w * 0.018, h);
  },
  // a sash from the wearer's left shoulder to his right hip, under the crest as on the real shirt:
  // on the chest from your top right to your bottom left, on the back (`costas`) from your top left;
  // `borda`, a thread along it
  faixa: (g, { base, cor, borda, costas = false }, w, h) => {
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);
    const banda = (tinta, folga) => {
      g.fillStyle = tinta;
      g.beginPath();
      for (const [x, y] of [[-folga, 0.1], [0.3 + folga, 0.1], [1 + folga, 0.9], [0.7 - folga, 0.9]]) g.lineTo((costas ? x : 1 - x) * w, y * h);
      g.closePath();
      g.fill();
    };
    if (borda) banda(borda, 0.02);
    banda(cor, 0);
  },
  // plain, with an optional band of a detail colour across the chest
  liso: (g, { base, cor = base, peito = false }, w, h) => {
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);
    g.fillStyle = cor;
    if (peito) g.fillRect(0, h * 0.3, w, h * 0.12);
  },
  // white with a band of hoops across the chest
  peito: (g, { base, cores }, w, h) => {
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);
    cores.forEach((c, i) => ((g.fillStyle = c), g.fillRect(0, h * (0.28 + i * 0.07), w, h * 0.07 + 1)));
  },
  ...ESTAMPAS_HISTORICAS,
};

// `camisa`: the chest's pattern (the back mirrors a sash); `lado`: sides and sleeves, a colour
// or "estampa" for the same pattern wrapping around (hoops).
const UNIFORMES = {
  flamengo: {
    casa: { camisa: ["aros", { cores: [KIT_COR.flamengo, PRETO], n: 8 }], lado: "estampa", calcao: BRANCO, meia: PRETO },
    fora: { camisa: ["peito", { base: BRANCO, cores: [KIT_COR.flamengo, PRETO, KIT_COR.flamengo] }], lado: BRANCO, calcao: BRANCO, meia: BRANCO },
  },
  vasco: {
    casa: { camisa: ["faixa", { base: BRANCO, cor: PRETO }], lado: BRANCO, calcao: PRETO, meia: BRANCO },
    fora: { camisa: ["faixa", { base: PRETO, cor: BRANCO }], lado: PRETO, calcao: BRANCO, meia: PRETO },
  },
  palmeiras: {
    casa: { camisa: ["liso", { base: KIT_COR.palmeiras }], lado: KIT_COR.palmeiras, calcao: BRANCO, meia: KIT_COR.palmeiras },
    fora: { camisa: ["liso", { base: BRANCO }], lado: BRANCO, calcao: KIT_COR.palmeiras, meia: BRANCO },
  },
  abc: {
    // home: black and white vertical stripes; away: all white (dev, 2026-11-26)
    casa: { camisa: ["listras", { cores: [PRETO, BRANCO], n: 7 }], lado: BRANCO, calcao: PRETO, meia: BRANCO },
    fora: { camisa: ["liso", { base: BRANCO }], lado: BRANCO, calcao: BRANCO, meia: BRANCO },
  },
  nautico: {
    // the numbers are blue on both (dev, 2026-12-02)
    casa: { camisa: ["listras", { cores: [KIT_COR.nautico, BRANCO], n: 7 }], lado: KIT_COR.nautico, calcao: BRANCO, meia: KIT_COR.nautico, numero: "#2350C8" },
    fora: { camisa: ["liso", { base: BRANCO, cor: KIT_COR.nautico, peito: true }], lado: BRANCO, calcao: KIT_COR.nautico, meia: BRANCO, numero: "#2350C8" },
  },
  csa: {
    casa: { camisa: ["listras", { cores: [KIT_COR.csa, BRANCO], n: 7 }], lado: KIT_COR.csa, calcao: KIT_COR.csa, meia: BRANCO },
    fora: { camisa: ["liso", { base: BRANCO, cor: KIT_COR.csa, peito: true }], lado: BRANCO, calcao: BRANCO, meia: KIT_COR.csa },
  },
  bahia: {
    // Claude's draft (2026-12-11), for the owner to check on /revisao/times: home white with a
    // blue-and-red band and blue shorts; away the blue-and-red stripes
    casa: { camisa: ["peito", { base: BRANCO, cores: [KIT_COR.bahia, VERMELHO_BAHIA] }], lado: BRANCO, calcao: KIT_COR.bahia, meia: BRANCO, numero: KIT_COR.bahia },
    // away: blue and red stripes, white shorts and socks (the real one's white pinstripes are
    // too thin for the doll; dev, 2026-12-11)
    fora: { camisa: ["listras", { cores: [KIT_COR.bahia, VERMELHO_BAHIA], n: 9 }], lado: KIT_COR.bahia, calcao: BRANCO, meia: BRANCO },
  },
};
// Each club's keeper: the shirt's colour, a band across the chest, the shorts.
const GOLEIROS = {
  flamengo: { base: "#F2C200", cor: PRETO, calcao: PRETO },
  vasco: { base: "#F07A1A", cor: PRETO, calcao: PRETO },
  palmeiras: { base: "#6EC1E4", cor: BRANCO, calcao: "#2C6E9B" },
  abc: { base: "#2E9B4A", cor: BRANCO, calcao: PRETO },
  nautico: { base: "#1E1E1E", cor: KIT_COR.nautico, calcao: "#1E1E1E" },
  csa: { base: "#F2C200", cor: KIT_COR.csa, calcao: KIT_COR.csa },
  bahia: { base: "#1F8A4C", cor: BRANCO, calcao: PRETO },
};

const texturas = new Map();
/** A small cached 64×64 texture of one pattern: a hooped kit's sleeves. */
function textura(chave, [estampa, params]) {
  if (!texturas.has(chave)) {
    const tela = document.createElement("canvas");
    tela.width = tela.height = 64;
    ESTAMPAS[estampa](tela.getContext("2d"), params, 64, 64);
    const t = new THREE.CanvasTexture(tela);
    t.colorSpace = THREE.SRGBColorSpace;
    t.magFilter = THREE.NearestFilter;
    t.minFilter = THREE.NearestFilter;
    t.generateMipmaps = false;
    texturas.set(chave, t);
  }
  return texturas.get(chave);
}

/**
 * The kit for `{time, uniforme}` in a role: {camisa: [estampa, params] for the chest, costas:
 * the same for the back (a sash mirrored), lado: colour or Texture (hoops) for the sides and
 * sleeves, aros: true when the sides take the chest's hoops, calcao, meia} (colours as CSS).
 */
function uniforme({ time, uniforme: lado = "casa" } = {}, papel = "batedor") {
  if (!UNIFORMES[time]) return null;
  if (papel === "goleiro") {
    const { base, cor, calcao } = GOLEIROS[time];
    // the band across the chest only: the back is plain under the 1
    return { camisa: ["liso", { base, cor, peito: true }], costas: ["liso", { base }], lado: base, calcao, meia: base, escudo: time };
  }
  const { meias, calcoes, ...historico } = (lado?.startsWith(`${time}-`) && HISTORICOS[lado]) || {};
  const kit = historico.camisa ? historico : UNIFORMES[time][lado === "fora" ? "fora" : "casa"];
  const [estampa, params] = kit.camisa;
  // The back: a sash (or halves) mirrored, what is only on the chest left out (plain under the
  // number), else the same.
  const costas =
    estampa === "faixa" || estampa === "metades"
      ? [estampa, { ...params, costas: true }]
      : ["peito", "chevron", "lanca", "cruzada"].includes(estampa) || params.peito
        ? ["liso", { base: params.base }]
        : kit.camisa;
  const aros = kit.lado === "estampa";
  if (historico.camisa) {
    const meia = meias ? textura(`${lado}:meia`, meias) : kit.meia;
    const calcao = calcoes ? textura(`${lado}:calcao`, calcoes) : kit.calcao;
    return { numero: null, escudo: time, costas, ...kit, lado: aros ? textura(lado, kit.camisa) : kit.lado, aros, meia, calcao };
  }
  return { camisa: kit.camisa, costas, lado: aros ? textura(`${time}:${lado}`, kit.camisa) : kit.lado, aros, calcao: kit.calcao, meia: kit.meia, numero: kit.numero ?? null, escudo: time };
}

/**
 * Paint a player's torso canvas: the sides plain (or the hoops all round), the chest and the
 * back panels with the club's pattern, the number big on the back.
 */
function pintarCamisa(tela, kit, numero) {
  const g = tela.getContext("2d");
  const W = tela.width;
  const H = tela.height;
  g.setTransform(1, 0, 0, 1, 0, 0);
  if (kit.aros) ESTAMPAS[kit.camisa[0]](g, kit.camisa[1], W, H);
  else {
    g.fillStyle = typeof kit.lado === "string" ? kit.lado : BRANCO;
    g.fillRect(0, 0, W, H);
  }
  const largura = 2 * FRENTE_U * W;
  for (const [centro, [estampa, params]] of [[0.25, kit.camisa], [0.75, kit.costas]]) {
    g.save();
    g.translate(centro * W - largura / 2, 0);
    g.beginPath();
    g.rect(0, 0, largura, H);
    g.clip();
    ESTAMPAS[estampa](g, params, largura, H);
    g.restore();
  }
  // The crest on the wearer's left breast (your right, on the chest panel), its pixels kept sharp
  // and drawn narrow like the digits (the canvas stretches 1.6× round the torso).
  const escudo = kit.escudo && escudoCarregado(kit.escudo);
  if (escudo) {
    const alto = H * 0.15;
    g.save();
    g.imageSmoothingEnabled = false;
    const [lw, lh] = medidas(kit.escudo, escudo).map((m, i) => m * alto * (i ? 1 : 0.62));
    const [ex, ey] = kit.escudoEm ? [kit.escudoEm[0] - 0.5, kit.escudoEm[1] * H + lh / 2] : [0.15, H * 0.35];
    g.drawImage(escudo, 0.25 * W + largura * ex - lw / 2, ey - lh, lw, lh);
    g.restore();
  }
  if (!numero) return;
  const [estampa, params] = kit.costas;
  const fundo = params.base ?? (estampa === "aros" ? params.cores[0] : params.cores[1]);
  const escuro = claro(fundo);
  g.save();
  g.translate(0.75 * W, H * 0.47);
  // The canvas wraps the whole torso (~1.1 m round, 0.7 m tall): its pixels land 1.6× wider
  // than tall, so the digits are drawn narrow to come out upright on the back.
  g.scale(0.62, 1);
  g.font = `900 ${Math.round(H * 0.4)}px ${FONTE_NUMERO}`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.lineJoin = "round";
  g.lineWidth = H * 0.035;
  g.strokeStyle = kit.contorno ?? (kit.numero || escuro ? BRANCO : PRETO);
  g.fillStyle = kit.numero ?? (escuro ? PRETO : BRANCO);
  g.strokeText(String(numero), 0, 0, (largura * 0.9) / 0.62);
  g.fillText(String(numero), 0, 0, (largura * 0.9) / 0.62);
  g.restore();
}

function vestir(mat, tinta) {
  const mapa = typeof tinta === "string" ? null : tinta;
  if (mat.map !== mapa) {
    mat.map = mapa;
    mat.needsUpdate = true;
  }
  mat.color.set(mapa ? 0xffffff : tinta);
}

// The 16-bit crests (static/geral/escudos-16bit/), loaded once each; a shirt painted before its
// crest came is painted again when it does.
const escudos = new Map();
/** A crest's [width, height] over a club crest's: those are 48 px squares, the old shirts' emblems
 * (historicos/) are cut to the drawing, any size, at 38 px a crest. */
const medidas = (nome, img) => [img.naturalWidth, img.naturalHeight].map((l) => l / (nome.startsWith("historicos/") ? 38 : 48));
function escudoCarregado(time) {
  const e = escudos.get(time);
  return e?.complete && e.naturalWidth ? e : null;
}
function carregarEscudo(time) {
  if (!escudos.has(time)) {
    const img = new Image();
    img.src = new URL(`./escudos-16bit/${time}.png`, import.meta.url).href;
    escudos.set(time, img);
  }
  const img = escudos.get(time);
  return img.complete ? Promise.resolve() : new Promise((r) => ["load", "error"].forEach((e) => img.addEventListener(e, r, { once: true }))); // a mark that fails does not hold the others
}

/** Let a player go: off the scene, his own textures and materials freed (geometries are shared). */
function largarJogador(j) {
  j.largado = true; // corpo-novo.js will not dress him if the model arrives later
  j.sombraVista = true; // and the contact shadows drop him (criarSombras)
  j.grupo.removeFromParent();
  j.mapa?.dispose();
  j.molde?.mapa?.dispose();
  for (const m of Object.values(j.mats)) m.dispose();
}

/**
 * Keep at most `teto` players in a cache (a Map, least recently used first): let the oldest out
 * of sight go. A cache that only grows ends up holding a canvas texture per player on the GPU.
 */
function podarBonecos(cache, teto, jogadorDe = (v) => v) {
  for (const [chave, v] of cache) {
    if (cache.size <= teto) return;
    const j = jogadorDe(v);
    if (j.grupo.visible) continue;
    largarJogador(j);
    cache.delete(chave);
  }
}

/** The capsule torso's shirt and, on the new body (corpo-novo.js), its atlas. */
function pintar(j, kit, numero) {
  pintarCamisa(j.tela, kit, numero);
  j.mapa.needsUpdate = true;
  j.molde?.pintar(kit, numero);
}

/** Dress a player: the kit (from uniforme()), the crest on his chest and the number on his back. */
function vestirJogador(j, kit, numero = null) {
  if (!j.tela) {
    j.tela = document.createElement("canvas");
    j.tela.width = j.tela.height = TELA_CAMISA;
    j.mapa = new THREE.CanvasTexture(j.tela);
    j.mapa.colorSpace = THREE.SRGBColorSpace;
    j.mapa.anisotropy = 4;
  }
  pintar(j, kit, numero);
  // The face may still be loading: paint the number again once it is in (if he still wears it).
  const fonte = `900 40px ${FONTE_NUMERO}`;
  const vestido = (j.vestido = [kit, numero]);
  if (numero && document.fonts && !document.fonts.check(fonte))
    document.fonts.load(fonte).then(() => {
      if (j.vestido !== vestido) return;
      pintar(j, kit, numero);
    });
  const marcas = [kit.escudo, ...(kit.patrocinios ?? []).map(([nome]) => nome)].filter((m) => m && !escudoCarregado(m));
  if (marcas.length && typeof Image !== "undefined")
    Promise.all(marcas.map(carregarEscudo)).then(() => {
      if (j.vestido !== vestido) return;
      pintar(j, kit, numero);
    });
  vestir(j.mats.camisa, j.molde?.mapa ?? j.mapa); // the new body (corpo-novo.js) wears its own atlas
  for (const peca of ["lado", "calcao", "meia"]) vestir(j.mats[peca], kit[peca]);
}

// ---------------------------------------------------------------------------------------
// The grass: the pieces that can touch it, each a point in its joint's frame and the piece's
// radius around it (the boot's toe and heel, knees, hands, elbows, shoulders, head, body).
const CONTATOS = [
  ...["E", "D"].flatMap((l) => [
    [`tornozelo${l}`, [0, 0, 0.13], 0.045],
    [`tornozelo${l}`, [0, 0, -0.01], 0.045],
    [`joelho${l}`, [0, 0, 0], 0.075],
    [`cotovelo${l}`, [0, -0.3, 0], 0.075],
    [`cotovelo${l}`, [0, 0, 0], 0.06],
    [`braco${l}`, [0, 0, 0], 0.08],
  ]),
  ["cabeca", [0, 0, 0], 0.14],
  ["corpo", [0, 0.02, 0], 0.2],
  ["peito", [0, 0.37 - CINTURA, 0], 0.2],
];
const _ponto = new THREE.Vector3();

/** The height of `j`'s lowest piece over the grass (m; below zero, it is in it). Needs the world matrices. */
function alturaDoChao(j) {
  const s = j.grupo.scale.y;
  let menor = Infinity;
  for (const [parte, ponto, raio] of CONTATOS) {
    _ponto.set(...ponto).applyMatrix4(j.partes[parte].matrixWorld);
    menor = Math.min(menor, _ponto.y - raio * s);
  }
  return menor;
}

// ---------------------------------------------------------------------------------------
// Contact shadows: they keep everyone on the grass.

const PE = new THREE.Vector3(0, -0.44, 0.06); // the sole, in the knee's frame
const TRONCO = new THREE.Vector3(0, 0.3, 0); // the middle of the torso, in the hip's frame

/**
 * Soft dark blobs on the grass under each foot, under the body and under the ball: one
 * instanced quad and a tiny shader, one draw call. They follow whatever the animation did
 * (read from the world matrices once a frame), fading and spreading as a part leaves the ground.
 */
function criarSombras(cena) {
  const MAX = 64;
  const geo = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
  const forca = new THREE.InstancedBufferAttribute(new Float32Array(MAX), 1);
  forca.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute("forca", forca);
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    vertexShader: `attribute float forca; varying vec2 vUv; varying float vForca;
      void main() { vUv = uv; vForca = forca; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }`,
    fragmentShader: `varying vec2 vUv; varying float vForca;
      void main() { float r = length(vUv - 0.5) * 2.0; float a = 1.0 - smoothstep(0.2, 1.0, r);
        gl_FragColor = vec4(0.0, 0.03, 0.01, a * vForca); }`,
  });
  const malha = new THREE.InstancedMesh(geo, mat, MAX);
  malha.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  malha.frustumCulled = false;
  malha.renderOrder = 1; // over the lines, under the players' transparent bits
  malha.count = 0;
  cena.add(malha);
  const jogadores = new Set();
  let bola = null;
  const [m, p, q, e, eixo] = [new THREE.Matrix4(), new THREE.Vector3(), new THREE.Quaternion(), new THREE.Vector3(), new THREE.Vector3()];
  const Y = new THREE.Vector3(0, 1, 0);
  let n = 0;
  const marcar = (x, z, sx, sz, ang, f) => {
    if (n >= MAX || f <= 0.01) return;
    q.setFromAxisAngle(Y, ang);
    m.compose(p.set(x, 0.02, z), q, e.set(sx, 1, sz));
    malha.setMatrixAt(n, m);
    forca.array[n++] = f;
  };
  const presente = (o) => {
    for (; o; o = o.parent) {
      if (!o.visible) return false;
      if (o === cena) return true;
    }
    return false;
  };
  const sat = (v) => Math.min(1, Math.max(0, v));
  return {
    seguir(j) {
      jogadores.add(j);
    },
    bola(o) {
      bola = o;
    },
    atualizar() {
      n = 0;
      for (const j of jogadores) {
        if (!presente(j.grupo)) {
          if (j.sombraVista && !j.grupo.parent) jogadores.delete(j); // a celebration's, gone
          continue;
        }
        j.sombraVista = true;
        j.grupo.updateMatrixWorld(true);
        const s = j.grupo.scale.y;
        for (const joelho of [j.partes.joelhoE, j.partes.joelhoD]) {
          p.copy(PE).applyMatrix4(joelho.matrixWorld);
          const h = Math.max(0, p.y - 0.05);
          const r = 0.34 * s * (1 + h * 1.2);
          marcar(p.x, p.z, r, r * 1.25, j.grupo.rotation.y, 0.8 * sat(1 - h / 0.5));
        }
        // The body: an ellipse along the torso's lean, darker the closer it is (a dive).
        const corpo = j.partes.corpo.matrixWorld;
        p.copy(TRONCO).applyMatrix4(corpo);
        const h = Math.max(0, p.y - 0.25);
        eixo.setFromMatrixColumn(corpo, 1);
        const deitado = Math.hypot(eixo.x, eixo.z) / Math.max(1e-6, eixo.length());
        const [x, z] = [p.x, p.z];
        const r = 0.62 * s * (1 + h * 0.35);
        marcar(x, z, r * (1 + deitado * 1.3), r, Math.atan2(-eixo.z, eixo.x), 0.55 * sat(1 - h / 1.8));
      }
      if (bola && presente(bola)) {
        bola.getWorldPosition(p);
        const h = Math.max(0, p.y - 0.13);
        const r = 0.36 * (1 + h * 0.6);
        marcar(p.x, p.z, r, r, 0, 0.7 * sat(1 - h / 2.5));
      }
      malha.count = n;
      malha.instanceMatrix.needsUpdate = true;
      forca.needsUpdate = true;
    },
  };
}

export { BRANCO, EIXO_Z, ESTAMPAS, FONTE_NUMERO, GOLEIRO_QUADRIL, PRETO, QUADRIL, alturaDoChao, escudoCarregado, largarJogador, medidas, podarBonecos, aplicarVisual, criarSombras, descansar, montarJogador, uniforme, vestirJogador };
