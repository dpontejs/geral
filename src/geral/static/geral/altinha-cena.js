// The Altinha's scene (docs/features/altinha.md, slice 3): the circle on the beach, the ball and the
// ring that closes on it. No rule of the game lives here: the page says who is in the circle and what
// happens (a ball sent, a touch and how good, a fall and why, a feint, who may be chosen) and the
// scene draws it. The maths is in altinha-ui.js, the players' motion in animacao-altinha-3d.js and
// the beach in praia-3d.js; the dolls, the ball, the shadows and the dust are the Mano's.
import * as THREE from "../vendor/three/three.module.js";
import { entre, lerp, suave } from "./animacao-3d.js";
import { daqui, encosto, giro, parado, passo, pesoDoGolpe, posar } from "./animacao-altinha-3d.js";
import * as ui from "./altinha-ui.js";
import { criarBola } from "./bola-3d.js";
import { aplicarVisual, criarSombras, largarJogador, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { capturar, festejar } from "./comemoracao-3d.js";
import { pedirCorpoNovo } from "./corpo-novo.js";
import { visualDoIdolo } from "./idolos.js";
import { criarTorroes } from "./juice-3d.js";
import { montarPraia } from "./praia-3d.js";

const RASTROS = { matador: 0xff6a1f, cobrador: 0x5fd3ff, driblador: 0xc58bff, folclorico: 0xff7ab8, maestro: 0xbff3ff, perfeito: 0xd9ff5c };
const [AMARELO, BRANCO, CIANO] = [0xffc21a, 0xffffff, 0x8fe9ff];
const ARMADOS = { paredao: "Protegido", folclorico: "Círculo escondido" };
const RASTRO = 12;
const PERTO = { pe: ui.FRENTE, coxa: 0.42, peito: 0.36, cabeca: 0.3 }; // m from the ball he waits for, by the part it asks for
const JUNTAS = ["corpo", "peito", "cabeca", "pernaE", "pernaD", "joelhoE", "joelhoD", "tornozeloE", "tornozeloD", "bracoE", "bracoD", "cotoveloE", "cotoveloD"];
const ICONES = {
  escudo: '<svg viewBox="0 0 16 18" aria-label="protegido"><path d="M8 1l6 2v5c0 4-2.600 7-6 9-3.400-2-6-5-6-9V3z"/></svg>',
  raio: '<svg viewBox="0 0 14 18" aria-label="especial armado"><path d="M8 1L2 10h4l-1 7 7-10H8z"/></svg>',
  manso: '<svg viewBox="0 0 22 18" aria-label="a próxima vem mansa"><path d="M2 7c3-4 6-4 9 0s6 4 9 0M2 14c3-4 6-4 9 0s6 4 9 0" fill="none"/></svg>',
};
const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

/**
 * The scene inside `el`. `agora`: the page's clock (ms), the one its rules run on, so a pause stops
 * both. `aoEscolher(i)`: a name was pressed while choosing.
 */
export function criarCena(el, { agora = () => performance.now(), aoEscolher = () => {}, calmo = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false } = {}) {
  el.classList.add("al-cena");
  el.innerHTML = `<canvas aria-label="Roda de altinha na praia"></canvas>
    <svg class="al-aro" aria-hidden="true"><g><circle class="al-janela"/><circle class="al-marca-peito"/><circle class="al-marca-efeito"/><circle class="al-borda"/><circle class="al-fecha"/><circle class="al-borda-alvo"/><circle class="al-alvo"/></g></svg>
    <div class="al-nomes"></div><div class="al-nota" aria-hidden="true"></div><div class="al-ritmo" aria-hidden="true"></div>
    <div class="al-letreiro" aria-hidden="true"><b></b><p></p><div class="al-regua"><i></i><s></s><u></u></div></div>`;
  const [canvas, svg, nomesEl, notaEl, ritmoEl, letreiroEl] = el.children;
  const [janelaEl, marcaPeito, marcaEfeito, borda, fecha, bordaAlvo, alvoEl] = svg.querySelectorAll("circle");
  const aroG = svg.firstElementChild;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  let densidade = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(densidade);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.NeutralToneMapping; // as the Mano's: the kits keep their colours
  renderer.info.autoReset = false; // counted by the frame, the shadows' pass too
  const cena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(ui.FOV, 1, 0.1, 260);
  let praia = montarPraia(cena, { calmo });
  let qualPraia = "rio";
  const sombras = criarSombras(cena);
  const poeira = criarTorroes(cena);
  const { bola, malha: bolaMalha } = criarBola();
  bolaMalha.castShadow = false; // one shadow, right under it: where it will come down
  cena.add(bola);
  sombras.bola(bola);

  // the ball's tail, and the marks on the sand: one instanced mesh each
  const cauda = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(ui.RAIO_BOLA, 1), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.42, depthWrite: false }), RASTRO);
  const marcas = new THREE.InstancedMesh(new THREE.RingGeometry(0.4, 0.51, 40).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.95, depthWrite: false, toneMapped: false }), 16);
  for (const m of [cauda, marcas]) {
    m.frustumCulled = false;
    m.count = 0;
    m.setColorAt(0, new THREE.Color(BRANCO));
    cena.add(m);
  }
  const bolhaGeo = new THREE.SphereGeometry(1, 24, 16);
  const bolhaMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    vertexShader: "varying float vB; void main() { vec4 p = modelViewMatrix * vec4(position, 1.0); vB = 1.0 - abs(dot(normalize(normalMatrix * normal), normalize(-p.xyz))); gl_Position = projectionMatrix * p; }",
    fragmentShader: "varying float vB; void main() { gl_FragColor = vec4(0.75, 0.95, 1.0, 0.06 + 0.7 * pow(vB, 2.5)); }",
  });

  let jogs = []; // by the game's index
  let eu = 0;
  let cam = { x: 0, y: 4, z: 8, f: 0.4 };
  let [w, h] = [0, 0];
  let lance = null; // what the ball is doing, see bolaEm
  let vento = { alvo: 0, forca: 0, dir: [1, 0], desde: 0 };
  let escolha = null; // {alvos, t0, ms}
  let vitoria = null; // {i, t0, antes}
  let nuvens = [];
  let soco = -1e9; // the picture's little punch on a perfect touch
  let notaAte = 0;
  let letreiroAte = 0;
  let ritmoAte = 0;
  const _bola = [0, 0, 0];
  const _p = new THREE.Vector3(), _v = new THREE.Vector3(), _v2 = new THREE.Vector3();
  const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _s = new THREE.Vector3(), _cor = new THREE.Color();

  // ---- the ball ------------------------------------------------------------------------------
  // `lance`: {modo: "voo" | "ar" | "chao", desde, antes: the one before (until `desde`), ...}
  function bolaEm(t, o = _bola, l = lance) {
    if (!l) return ((o[0] = 0), (o[1] = -5), (o[2] = 0), o);
    if (t < l.desde && l.antes) return bolaEm(t, o, l.antes);
    if (l.modo === "voo") {
      ui.bolaNoVoo(l.voo, t - l.t0, o);
      // brought to the part that will meet it, once the tap said which
      if (l.traz) o[1] += l.traz.sobe * suave(entre(t, l.traz.de, l.traz.ate));
      return o;
    }
    return ui.bolaNoAr(Math.max(0, t - l.desde), l.de, l.col, l.ruim, o);
  }
  /** The next thing the ball does, from `desde` on; the one before runs until then. */
  function novoLance(l) {
    if (lance?.antes) lance.antes.antes = null;
    lance = { ...l, antes: lance };
  }

  // ---- the players ---------------------------------------------------------------------------
  /** Where he works the ball at his column: it in front of him, a hand to the side of the boot he uses (you turn to it). */
  function posto(J, longe = ui.FRENTE) {
    const bolaXZ = J.col;
    const yaw = J.voce ? Math.PI - 1.3 * J.lado : J.lugar.yaw;
    const [fx, fz] = [Math.sin(yaw), Math.cos(yaw)];
    return parado(bolaXZ[0] - longe * fx + 0.09 * J.lado * fz, bolaXZ[1] - longe * fz - 0.09 * J.lado * fx, yaw);
  }
  const frente = (J) => (J.voce ? [J.lado, 0] : [Math.sin(J.lugar.yaw), Math.cos(J.lugar.yaw)]); // away from his feet
  /** You open your body to where the ball comes from, x = `de`. */
  function abrir(J, de) {
    if (!J.voce) return;
    J.lado = de < J.lugar.x ? -1 : 1;
    J.perna = J.lado > 0 ? "E" : "D";
    J.col = ui.coluna(J.lugar, true, J.lado);
  }
  function andar(J, para, t0, dur) {
    J.passo = { de: daqui(passo(J.passo, agora(), J.corpo)), para, t0, dur };
  }
  /** From the pose he is in now into the next, over `ms`: no event makes anybody jump. */
  function fundir(J, ms, t = agora()) {
    J.foto.pos.copy(J.j.grupo.position);
    JUNTAS.forEach((k, i) => J.foto.juntas[i].copy(J.j.partes[k].quaternion));
    Object.assign(J.foto, { t0: t, ms });
  }

  function montar(d, i) {
    const j = montarJogador({ camisa: 0xffffff, calcao: 0x111111, meia: 0xffffff });
    pedirCorpoNovo(j);
    const v = visualDoIdolo(d.idolo, { pele: "#8a5a3a", cabelo: "curto", corCabelo: "#1a1210", numero: 10 }) ?? d.visual;
    aplicarVisual(j, v);
    vestirJogador(j, uniforme({ time: d.time, uniforme: d.uniforme ?? "casa" }), v.numero);
    // barefoot on the sand: the socks and the boots in his skin
    j.mats.meia.map = null;
    j.mats.meia.color.set(v.pele);
    j.mats.botas.color.set(v.pele);
    cena.add(j.grupo);
    sombras.seguir(j);
    const nome = document.createElement("button");
    nome.type = "button";
    nome.className = "al-nome";
    nome.disabled = true;
    nome.addEventListener("click", (e) => {
      e.stopPropagation();
      aoEscolher(i);
    });
    nomesEl.append(nome);
    return {
      j, i, el: nome, nome: d.nome, vidas: d.vidas, total: d.vidas, voce: i === eu, lado: 1, perna: "E", fase: i * 1.7,
      corpo: { x: 0, z: 0, yaw: 0, pes: { E: [0, 0, 0, 0], D: [0, 0, 0, 0] } },
      golpe: null, noAr: { parte: "pe", lado: "E", tc: 0, bola: [0, 0, 0] },
      foto: { t0: 0, ms: 0, pos: new THREE.Vector3(), juntas: JUNTAS.map(() => new THREE.Quaternion()) },
      humor: { torto: 0, cabisbaixo: 0, acena: 0, senta: 0, palma: 0, pronto: 0 },
      torto: -1e9, triste: null, fora: null, olha: null, volta: null, armado: null, bolha: null,
    };
  }

  /** The model came in: bare soles, and only the pieces that make the shape cast a shadow. */
  function arrumar(J) {
    if (J.arrumado || !J.j.molde) return;
    J.arrumado = true;
    J.j.grupo.traverse((o) => {
      if (!o.isMesh) return;
      const peca = o.userData.peca;
      if (peca === "sola") o.material = J.j.mats.botas;
      if (peca) o.castShadow = ["camisa", "calcao", "meia", "pele", "botas", "rosto", "mao"].includes(peca);
    });
  }

  function escreverNome(J) {
    const { voce, nome, vidas, total, el: b } = J;
    const vivas = `<span class="al-vidas" aria-label="${vidas} de ${total} vidas">${"<i>♥</i>".repeat(vidas)}${"<s>♥</s>".repeat(Math.max(0, total - vidas))}</span>`;
    const icone = J.armado ? { paredao: ICONES.escudo, maestro: ICONES.manso }[J.armado] ?? ICONES.raio : "";
    const tecla = J.tecla ? `<kbd>${J.tecla}</kbd>` : "";
    b.innerHTML = `${tecla}<b>${esc(voce ? "Você" : nome)}${icone}</b>${vidas > 0 ? vivas : '<span class="al-vidas al-saiu">fora</span>'}`;
    b.classList.toggle("fora", vidas <= 0);
    b.classList.toggle("eu", voce);
  }

  function porNomes() {
    if (!jogs.length || !w) return;
    const ordem = daRoda();
    const tam = ordem.map((J) => [J.el.offsetWidth, J.el.offsetHeight]);
    ui.rotulos(cam, ordem.map((J) => J.lugar), tam, w, h).forEach(([x, y], k) => {
      ordem[k].el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    });
  }
  /** The players from your seat on. */
  const daRoda = () => jogs.map((_, k) => jogs[(eu + k) % jogs.length]);

  /** Who is in the circle: `jogadores` [{nome, idolo, time, uniforme, vidas}] in the game's order; you, `eu`; on which
   * beach (praia-3d.js NOMES_PRAIAS): the server says, so everybody plays on the same. */
  function entrar({ jogadores, eu: meu = 0, praia: onde = "rio" }) {
    if (onde !== qualPraia) {
      praia.descartar();
      praia = montarPraia(cena, { calmo, qual: onde });
      qualPraia = onde;
    }
    for (const J of jogs) {
      J.j.grupo.traverse((o) => o.skeleton?.dispose()); // the bones' textures, one a piece
      largarJogador(J.j);
      J.bolha?.removeFromParent();
      J.el.remove();
    }
    eu = meu;
    lance = escolha = vitoria = null;
    nuvens = [];
    letreiroAte = 0;
    notaEl.classList.remove("on");
    ritmoEl.classList.remove("on");
    ventar(0);
    jogs = jogadores.map(montar);
    daRoda().forEach((J, k) => (J.tecla = k || null));
    jogs.forEach(escreverNome);
    sentar();
    sujo = true;
  }

  /** Everybody to his seat for this picture's shape. */
  function sentar() {
    if (!jogs.length || !w) return;
    const lugs = ui.lugares(jogs.length, w / h);
    cam = ui.enquadrar(lugs, w, h, { baixo: jogs[eu].el.offsetHeight + 4 });
    daRoda().forEach((J, k) => {
      // the picture grew or shrank and the seats are the same: nobody moves in the middle of a play
      if (J.lugar && Math.hypot(J.lugar.x - lugs[k].x, J.lugar.z - lugs[k].z) < 1e-6) return;
      J.lugar = lugs[k];
      J.col = ui.coluna(J.lugar, J.voce, J.lado);
      const casa = parado(J.lugar.x, J.lugar.z, J.lugar.yaw);
      J.passo = { de: casa, para: casa, t0: 0, dur: 1 };
    });
    const raio = Math.max(...lugs.map((l) => Math.hypot(l.x, l.z)));
    praia.enquadrar((w / 2) / ui.projetar(cam, [0, 1, 0], w, h)[2], raio, (w / h) * Math.tan((ui.FOV * Math.PI) / 360));
    porNomes();
  }

  // ---- what happens --------------------------------------------------------------------------
  /** `i` gets the ball to start again: from the sand (or from nowhere) up to his keep-ups. */
  function entregar(i) {
    const t = agora();
    const J = jogs[i];
    const de = lance ? [...bolaEm(t + 120, [0, 0, 0])] : [J.col[0], 1.7, J.col[1]];
    // whoever stands by it scoops it up
    const perto = lance && jogs.find((o) => Math.hypot(o.corpo.x - de[0], o.corpo.z - de[2]) < 1);
    if (perto) {
      fundir(perto, 100, t);
      perto.golpe = { parte: "pe", lado: perto.perna, tc: t + 120, subida: 120, bola: de, segue: [0, 0.25, 0] };
    }
    novoLance({ modo: "ar", i, desde: t + 120, de, col: J.col, ruim: false });
    andar(J, posto(J), t + (perto === J ? 200 : 0), 420);
    letreiroAte = 0;
  }

  /**
   * A ball sent: {numero, de, para, duracao_ms, folga_ms, vento: -1 | 0 | 1, qualidade, especial,
   * mansa, janelas: {peito, efeito}, ms, the margins of the harder controls}. `para` is who it seems to go to; `desviar` tells the truth of a feint later. `desde`: when
   * (the page's clock), for one that arrives late.
   */
  function lancar({ numero = 0, de, para, duracao_ms: T, folga_ms: folga, vento: v = 0, qualidade = "bom", especial = null, mansa = false, janelas = {}, desde = agora() }) {
    const [A, B] = [jogs[de], jogs[para]];
    const sai = Math.min(140, 0.2 * T);
    abrir(B, A.lugar.x);
    if (!lance || lance.i !== de) novoLance({ modo: "ar", i: de, desde: desde - 900, de: [A.col[0], 0.9, A.col[1]], col: A.col, ruim: false });
    const onde = [...bolaEm(desde + sai, [0, 0, 0])];
    const voo = ui.planejar({ de: onde, para: B.col, T, folga, altura: ui.alturaDaBola(numero), especial, vento: v, rola: frente(B), volta: A.voce && (B.lugar.x - A.lugar.x) * A.lado < 0 ? [0, -0.5] : [0, 0] });
    novoLance({ modo: "voo", i: para, de, t0: desde, desde: desde + sai, voo, folga, janelas, numero, especial, qualidade, mansa, caiu: false });
    escolha = null;
    marcarEscolha();
    letreiroAte = 0;
    // the pass: eyes on who gets it, the boot through the ball, the body turning after it
    const [dx, dz] = [B.lugar.x - A.lugar.x, B.lugar.z - A.lugar.z];
    const n = Math.hypot(dx, dz) || 1;
    const rumo = Math.atan2(dx, dz);
    const centro = A.lugar.yaw;
    const vira = centro + Math.max(-0.8, Math.min(0.8, giro(centro, rumo)));
    fundir(A, sai * 0.8, desde);
    const parte = ui.parteDoCorpo(onde[1]);
    A.golpe = { parte, lado: ladoDoToque(A, onde), tc: desde + sai, subida: sai, descida: 400, bola: onde, rumo: A.corpo.yaw + 0.6 * giro(A.corpo.yaw, rumo), segue: [(0.32 * dx) / n, 0.26, (0.32 * dz) / n] };
    A.volta = null;
    A.olha = { i: para, ate: desde + Math.min(520, 0.6 * T) };
    andar(A, parado(A.lugar.x, A.lugar.z, vira), desde + sai + 90, 460);
    if (parte === "pe") levantarAreia(A, desde + sai);
    receber(B, desde + sai * 0.5, Math.min(560, 0.55 * T));
    if (v) {
      ventar(1, [(-v * dx) / n, (-v * dz) / n]); // with the flight it gets there sooner; against it, later
    } else ventar(0);
    if (especial) dizer(A, ui.GRITOS[especial], "golpe", 900);
  }
  const ladoDoToque = (J, b) => (J.voce ? J.perna : (b[0] - J.corpo.x) * Math.cos(J.corpo.yaw) - (b[2] - J.corpo.z) * Math.sin(J.corpo.yaw) > 0.02 ? "D" : "E");

  function receber(J, t0, dur) {
    const { voo, t0: t } = lance;
    andar(J, posto(J, PERTO[ui.parteDoCorpo(voo.h)]), t0, dur);
    fundir(J, 160);
    J.golpe = { parte: ui.parteDoCorpo(voo.h), lado: J.perna, tc: t + voo.T, espera: true, bola: [J.col[0], voo.h, J.col[1]] };
  }

  /** The feint shows: the ball in the air turns to `para`. */
  function desviar({ para, especial = "driblador" }) {
    if (lance?.modo !== "voo") return;
    const t = agora();
    const bobo = jogs[lance.i];
    abrir(jogs[para], jogs[lance.de].lugar.x);
    lance.voo = ui.virar(lance.voo, jogs[para].col, t - lance.t0, frente(jogs[para]));
    Object.assign(lance, { i: para, especial });
    if (bobo.i !== para && bobo.i !== lance.de) {
      fundir(bobo, 160);
      bobo.golpe = null;
      bobo.torto = t;
    }
    receber(jogs[para], t, Math.min(380, lance.t0 + lance.voo.T - t));
    dizer(jogs[lance.de], ui.GRITOS.driblador, "golpe", 900);
  }

  /** The place to try trick `parte` from, the ball at his column: beside it, his back to it, under it. */
  function postoDoTruque(J, parte) {
    const [bx, bz] = J.col;
    // the side the ball is on, seen from his seat
    const [dx, dz] = J.voce ? [J.lado, 0] : [Math.sin(J.lugar.yaw), Math.cos(J.lugar.yaw)];
    if (parte === "calcanhar") return parado(bx - 0.44 * dx, bz - 0.44 * dz, Math.atan2(-dx, -dz));
    // sideways to it: on his left when he works with the right boot
    const yaw = J.voce ? J.lugar.yaw : J.lugar.yaw - Math.PI / 2;
    const longe = parte === "letra" ? 0.34 : 0.3;
    const [fx, fz] = parte === "letra" ? [Math.sin(yaw), Math.cos(yaw)] : [0, 0];
    return parado(bx - longe * dx + 0.16 * fx, bz - longe * dz + 0.16 * fz, yaw);
  }
  /** The boot of a trick: it comes from behind the other leg; the shoulder, the one by the ball. */
  function ladoDoTruque(J, parte) {
    if (parte === "calcanhar") return J.voce ? (J.lado > 0 ? "D" : "E") : "E";
    const naEsquerda = J.voce ? J.lado < 0 : true;
    return (parte === "letra") === naEsquerda ? "E" : "D";
  }

  /** `jogador` touched the ball: `dominio` "simples" | "peito" | "efeito", `qualidade` as it came out. */
  function toque({ jogador, qualidade, erro_ms = 0, dominio = "simples" }) {
    if (lance?.modo !== "voo") return;
    const t = agora();
    const J = jogs[jogador];
    const { parte, tc: quando, sobe } = ui.encontro(lance.voo, t - lance.t0, dominio, ui.truque(lance.numero, jogador, erro_ms));
    const tc = lance.t0 + quando;
    lance.traz = { sobe, de: t, ate: tc };
    const de = [...bolaEm(tc, [0, 0, 0])];
    const ruim = qualidade === "facil";
    const efeito = dominio === "efeito";
    fundir(J, (tc - t) * 0.9);
    J.golpe = { parte, lado: efeito ? ladoDoTruque(J, parte) : J.perna, tc, subida: tc - t, descida: efeito ? 380 : 260, bola: de };
    if (efeito) {
      const alvo = postoDoTruque(J, parte);
      if (parte === "letra") J.golpe.rumo = alvo.yaw + (J.golpe.lado === "E" ? 0.9 : -0.9);
      andar(J, alvo, t, tc - t);
      J.volta = { em: tc + 240 };
    } else andar(J, posto(J), tc + 60, 380);
    novoLance({ modo: "ar", i: jogador, desde: tc, de, col: J.col, ruim, qualidade });
    if (ruim) J.torto = tc;
    if (parte === "pe") levantarAreia(J, tc);
    dizer(J, efeito ? ui.TRUQUES[parte][2] : dominio === "peito" ? "De peito!" : ui.NOTAS[qualidade], efeito ? "efeito" : dominio === "peito" ? "peito" : qualidade, efeito ? 1200 : 850, de);
    if (qualidade === "perfeito") soco = t;
    ventar(0);
  }

  /**
   * The ball fell: the engine's `Queda` ({jogador, de, motivo, erro_ms, qualidade, especial, segurou}),
   * with `vidas` he has left and `folga_ms`.
   */
  function queda({ jogador, de, motivo, erro_ms = null, qualidade, especial, segurou, vidas, folga_ms: folga, dominio = "simples" }) {
    const t = agora();
    const J = jogs[jogador];
    J.vidas = vidas;
    J.armado = segurou ? null : J.armado;
    const chao = lance?.modo === "voo" ? Math.max(t, lance.t0 + ui.cai(lance.voo)) : t;
    if (lance?.modo === "voo") lance.caiu = true;
    fundir(J, 110);
    // he swung at it and it was not there
    const tentou = dominio === "efeito" ? ui.truque(lance?.numero ?? 0, jogador, erro_ms ?? 0) : dominio === "peito" ? "peito" : "pe";
    J.golpe = { parte: tentou, lado: dominio === "efeito" ? ladoDoTruque(J, tentou) : J.perna, tc: t + 130, subida: 130, bola: [J.col[0], { pe: 0.62, peito: 1.35, letra: 0.42, calcanhar: 0.7, ombro: 1.5 }[tentou], J.col[1]], segue: [0, 0.2, 0] };
    if (dominio === "efeito") andar(J, postoDoTruque(J, tentou), t, 130);
    J.triste = segurou ? null : { de: chao + 120, ate: chao + 1500 };
    if (vidas <= 0) J.fora = chao;
    escreverNome(J);
    porNomes();
    nuvens.push({ tipo: "queda", t0: chao, origem: new THREE.Vector3(J.col[0], 0.02, J.col[1]), semente: 1 + (jogador % 5) });
    const meu = J.voce;
    const { titulo, quanto, golpe } = ui.porque({ motivo, erro_ms, qualidade, especial, segurou, dominio }, { nome: J.nome, de: jogs[de].voce ? "você" : jogs[de].nome, meu });
    letreiroEl.querySelector("b").textContent = titulo;
    letreiroEl.querySelector("p").textContent = [quanto, dominio === "simples" && golpe].filter(Boolean).join(": ") + ".";
    // the ruler: the green stretch that counted, and where the tap came
    const regua = letreiroEl.querySelector(".al-regua");
    regua.hidden = erro_ms === null;
    const escala = Math.max(550, Math.abs(erro_ms ?? 0));
    regua.style.setProperty("--folga", `${(100 * folga) / escala}%`);
    regua.style.setProperty("--erro", `${50 + (50 * (erro_ms ?? 0)) / escala}%`);
    letreiroEl.className = `al-letreiro on${meu ? " meu" : ""}${segurou ? " segurou" : ""}`;
    letreiroAte = t + 3000;
    ceder();
    andar(J, posto(J), chao + 1500, 380);
    ventar(0);
  }

  /** The names where the sign is give way to it while it is up. */
  function ceder() {
    const [topo, fundo] = [nomesEl.getBoundingClientRect().top, letreiroEl.offsetHeight + 4];
    const meio = letreiroEl.querySelector("p").getBoundingClientRect();
    for (const J of jogs) {
      const n = J.el.getBoundingClientRect();
      J.el.classList.toggle("cede", letreiroAte !== null && n.top - topo < fundo && n.right > meio.left && n.left < meio.right);
    }
  }

  /** Yours to choose: `alvos` (indices) for `ms`; `null`, nothing to choose. */
  function mirar(alvos, ms = 1600) {
    escolha = alvos && { alvos, t0: agora(), ms };
    marcarEscolha();
  }
  function marcarEscolha() {
    for (const J of jogs) {
      const pode = Boolean(escolha?.alvos.includes(J.i));
      J.el.disabled = !pode;
      J.el.classList.toggle("alvo", pode);
    }
    el.classList.toggle("al-mirando", Boolean(escolha));
  }
  /** Who may be chosen nearest to (x, y), px in the scene: a finger is wide, the player is not. */
  function quemEm(x, y) {
    let [melhor, menor] = [null, Math.max(70, 0.13 * w)];
    for (const i of escolha?.alvos ?? []) {
      const [e, t, d, b] = ui.caixa(cam, jogs[i].lugar, w, h);
      const longe = Math.hypot(Math.max(e - x, 0, x - d), Math.max(t - y, 0, y - b)) + 0.2 * Math.abs(x - (e + d) / 2);
      if (longe < menor) [melhor, menor] = [i, longe];
    }
    return melhor;
  }

  /** `i` armed the special of `estilo`, or (null) took it back or used it. */
  function armar(i, estilo) {
    const J = jogs[i];
    if (J.armado === estilo) return;
    J.armado = estilo;
    if (estilo) dizer(J, ARMADOS[estilo] ?? ui.GRITOS[estilo], "golpe", 900);
    escreverNome(J);
    porNomes();
    sujo = true;
  }

  /** The game got harder: a short word over the beach. */
  function acelerar(ritmo) {
    ritmoEl.innerHTML = `Ritmo ${ritmo}<small>O verde encolheu</small>`;
    ritmoEl.classList.remove("on");
    void ritmoEl.offsetWidth;
    ritmoEl.classList.add("on");
    ritmoAte = agora() + 1300;
  }

  /** The last one standing. */
  function vencer(i) {
    const t = agora();
    vitoria = { i, t0: t, antes: capturar(jogs[i].j), base: [jogs[i].corpo.x, jogs[i].corpo.z] };
    lance = escolha = null;
    marcarEscolha();
    letreiroEl.querySelector("b").textContent = jogs[i].voce ? "A roda é sua!" : `${jogs[i].nome} venceu`;
    letreiroEl.querySelector("p").textContent = "";
    letreiroEl.querySelector(".al-regua").hidden = true;
    letreiroEl.className = "al-letreiro on festa";
    letreiroAte = Infinity;
  }

  function ventar(alvo, dir = vento.dir) {
    vento = { alvo, forca: vento.forca, dir, de: vento.forca, desde: agora() };
  }
  function levantarAreia(J, t0) {
    const pe = J.passo.para.pes.D;
    nuvens.push({ tipo: "pisada", t0, origem: new THREE.Vector3(pe[0], 0.01, pe[1]), semente: 6 + (J.i % 8) });
  }
  /** A word by a player: how good his touch was, or his special. */
  function dizer(J, texto, tom, ms, onde = null) {
    const [x, y, e] = ui.projetar(cam, onde ?? [J.lugar.x, 1.3, J.lugar.z], w, h);
    notaEl.textContent = texto;
    notaEl.className = `al-nota ${J.voce ? "meu " : ""}${tom}`;
    void notaEl.offsetWidth; // the animation again
    notaEl.classList.add("on");
    const [lw, lh] = [notaEl.offsetWidth, notaEl.offsetHeight];
    // beside the ball, on the side with room, never over his face
    const dir = J.voce ? J.lado > 0 === Boolean(onde) : x < w / 2;
    notaEl.style.left = `${Math.max(4, Math.min(w - lw - 4, dir ? x + 0.42 * e : x - 0.42 * e - lw))}px`;
    notaEl.style.top = `${Math.max(4, Math.min(h - lh - 4, y - lh / 2))}px`;
    if (Math.abs(notaEl.offsetLeft + lw / 2 - x) < lw / 2 + 0.25 * e) {
      // no room beside the ball (a phone): on his other side, low, where there is only sand
      const [px, py, pe] = ui.projetar(cam, [J.lugar.x, 0.6, J.lugar.z], w, h);
      notaEl.style.left = `${Math.max(4, Math.min(w - lw - 4, dir ? px - 0.3 * pe - lw : px + 0.3 * pe))}px`;
      notaEl.style.top = `${py - lh / 2}px`;
    }
    notaAte = agora() + ms;
  }

  // ---- the frame -----------------------------------------------------------------------------
  function humorDe(J, t) {
    const o = J.humor;
    o.torto = calmo ? 0 : 0.75 * (1 - suave(entre(t, J.torto, J.torto + 620))) * entre(t, J.torto - 40, J.torto + 60);
    o.cabisbaixo = J.triste ? suave(entre(t, J.triste.de, J.triste.de + 260)) * (1 - suave(entre(t, J.triste.ate - 300, J.triste.ate))) : 0;
    o.pronto = lance?.modo === "voo" && lance.i === J.i ? suave(entre(t, lance.t0, lance.t0 + 300)) : 0;
    o.acena = o.senta = o.palma = 0;
    if (J.fora !== null) {
      const ms = t - J.fora;
      o.acena = suave(entre(ms, 1450, 1700)) * (1 - suave(entre(ms, 2900, 3150)));
      o.senta = suave(entre(ms, 3150, 3900));
      // from the sand, he claps now and then
      o.palma = o.senta === 1 && !o.acena && (vitoria || Math.sin(ms / 1900 + J.fase) > 0.8) ? 1 : 0;
      if (o.senta) o.cabisbaixo = 0;
    }
    return o;
  }

  /** The strike he is in at `t`: the one an event gave him, else the keep-ups'. */
  function golpeDe(J, t) {
    const g = J.golpe;
    if (g && (g.espera ? lance?.modo === "voo" && lance.i === J.i : t < g.tc + (g.descida ?? 260))) return g;
    J.golpe = null;
    if (lance?.modo !== "ar" || lance.i !== J.i || t < lance.desde) return null;
    const ms = t - lance.desde;
    let k = ui.toqueNoAr(ms);
    if (ms - ui.horaDoToque(k) > 260 || k === 0) k++;
    const n = J.noAr;
    n.lado = J.voce ? J.perna : k % 2 ? "E" : "D";
    n.tc = lance.desde + ui.horaDoToque(k);
    const p = ui.pontoDoToque(k, lance.col, lance.ruim);
    n.bola[0] = p[0];
    n.bola[1] = p[1];
    n.bola[2] = p[2];
    return n;
  }

  function porJogador(J, t) {
    if (J.volta && t >= J.volta.em) {
      // the trick done, back to the ball in front of him
      J.volta = null;
      if (lance?.i === J.i && lance.modo === "ar") andar(J, posto(J), t, 330);
    }
    const corpo = passo(J.passo, t, J.corpo);
    let olho = _bola;
    if (J.olha && t < J.olha.ate) {
      const { lugar } = jogs[J.olha.i];
      olho = J.olho ??= [0, 1.5, 0];
      olho[0] = lugar.x;
      olho[2] = lugar.z;
    } else if (!lance) olho = J.olho0 ??= [0, 1.4, 0];
    posar(J.j, t, { corpo, olho, golpe: golpeDe(J, t), humor: humorDe(J, t), fase: J.fase, calmo });
    const k = entre(t, J.foto.t0, J.foto.t0 + J.foto.ms);
    if (k < 1 && J.foto.ms) {
      const f = suave(k);
      J.j.grupo.position.lerpVectors(J.foto.pos, J.j.grupo.position, f);
      JUNTAS.forEach((n, i) => J.j.partes[n].quaternion.slerpQuaternions(J.foto.juntas[i], _q.copy(J.j.partes[n].quaternion), f));
    }
  }

  function porMarcas(t) {
    let n = 0;
    const marcar = (J, cor, esc) => {
      _m.compose(_p.set(J.corpo.x, 0.024, J.corpo.z), _q.identity(), _s.set(esc, 1, esc));
      marcas.setMatrixAt(n, _m);
      marcas.setColorAt(n++, _cor.setHex(cor));
    };
    const pulsa = calmo ? 1 : 1 + 0.08 * Math.sin(t / 130);
    if (escolha) for (const i of escolha.alvos) marcar(jogs[i], AMARELO, 1.12 * pulsa);
    else if (lance?.modo === "voo" && t < lance.t0 + ui.cai(lance.voo)) marcar(jogs[lance.i], BRANCO, 1);
    for (const J of jogs) if (J.armado) marcar(J, RASTROS[J.armado] ?? CIANO, 1.45 * pulsa);
    marcas.count = n;
    marcas.instanceMatrix.needsUpdate = marcas.instanceColor.needsUpdate = true;
    for (const J of jogs) {
      if (J.armado === "paredao" && !J.bolha) cena.add((J.bolha = new THREE.Mesh(bolhaGeo, bolhaMat)));
      if (!J.bolha) continue;
      J.bolha.visible = J.armado === "paredao";
      J.bolha.position.set(J.corpo.x, 0.95, J.corpo.z);
      J.bolha.scale.set(0.72 * pulsa, 1.12, 0.72 * pulsa);
    }
  }

  function porCauda(t) {
    const cor = lance?.modo === "voo" && t > lance.desde ? RASTROS[lance.especial ?? (lance.mansa ? "maestro" : lance.qualidade)] : null;
    let n = 0;
    if (cor && !calmo) {
      const p = porCauda.p;
      for (let k = 1; k <= RASTRO; k++) {
        const q = t - k * (lance.especial === "matador" ? 17 : 13);
        if (q < lance.desde || q > lance.t0 + lance.voo.T) continue;
        bolaEm(q, p);
        _m.compose(_p.fromArray(p), _q.identity(), _s.setScalar((lance.especial === "matador" ? 1.25 : 0.85) * (1 - k / (RASTRO + 1))));
        cauda.setMatrixAt(n, _m);
        cauda.setColorAt(n++, _cor.setHex(cor));
      }
    }
    cauda.count = n;
    cauda.instanceMatrix.needsUpdate = cauda.instanceColor.needsUpdate = true;
  }
  porCauda.p = [0, 0, 0];

  let aroModo = "";
  function porAro(t) {
    let modo = "";
    if (lance?.modo === "voo" && lance.i === eu && !lance.caiu && t < lance.t0 + lance.voo.T + lance.folga) {
      const a = ui.aro(t - lance.t0, lance.voo.T, lance.folga, lance.especial, calmo);
      modo = a.some ? "some" : a.pode ? "pode" : "espera";
      const [x, y, e] = ui.projetar(cam, [jogs[eu].col[0], lance.voo.h, jogs[eu].col[1]], w, h);
      const base = Math.max(21, 0.25 * e);
      // the green band: its width is the window of this very ball
      const j = base * ui.janela(lance.folga);
      janelaEl.setAttribute("r", (base + j) / 2);
      janelaEl.setAttribute("stroke-width", j - base);
      const marcaP = base * ui.janela(lance.janelas.peito ?? 0);
      const marcaE = base * ui.janela(lance.janelas.efeito ?? 0);
      marcaPeito.setAttribute("r", marcaP);
      marcaEfeito.setAttribute("r", marcaE);
      const falta = Math.abs(t - lance.t0 - lance.voo.T);
      if (a.pode && falta <= lance.janelas.efeito) modo += " efeito";
      else if (a.pode && falta <= lance.janelas.peito) modo += " peito";
      aroG.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
      const r = (base * a.r).toFixed(1);
      borda.setAttribute("r", r);
      fecha.setAttribute("r", r);
      bordaAlvo.setAttribute("r", base);
      alvoEl.setAttribute("r", base);
      porAro.agora = { x, y, r: +r, base, janela: j, peito: marcaP, efeito: marcaE, pode: a.pode, some: a.some };
    } else if (escolha) {
      // the time to choose, running out round the ball
      const k = 1 - entre(t, escolha.t0, escolha.t0 + escolha.ms);
      modo = k < 0.3 ? "acaba" : "tempo";
      const [x, y, e] = ui.projetar(cam, _bola, w, h);
      const r = Math.max(19, 0.23 * e);
      aroG.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(-90)`);
      for (const c of [borda, fecha]) c.setAttribute("r", r);
      fecha.setAttribute("stroke-dasharray", `${(2 * Math.PI * r * k).toFixed(1)} 999`);
      porAro.agora = null;
    } else porAro.agora = null;
    if (modo === aroModo) return;
    if (modo !== "tempo" && modo !== "acaba") fecha.removeAttribute("stroke-dasharray");
    aroModo = modo;
    svg.setAttribute("class", `al-aro ${modo}`);
  }

  function porCamera(t) {
    let { x, y, z, f } = cam;
    if (vitoria) {
      const J = jogs[vitoria.i];
      const k = calmo ? 1 : suave(entre(t, vitoria.t0 + 150, vitoria.t0 + 1300));
      const d = w < h ? 5.4 : 4.6;
      const g = J.j.grupo.position;
      [x, y, z, f] = [lerp(x, g.x, k), lerp(y, 1.95, k), lerp(z, g.z + d, k), lerp(f, 0.1, k)];
      // whoever the camera goes by on its way
      for (const o of jogs) o.j.grupo.visible = o === J || o.corpo.z < z - 3.7;
    }
    camera.position.set(x, y, z);
    camera.rotation.set(-f, 0, 0);
    const k = calmo ? 0 : Math.max(0, 1 - (t - soco) / 220);
    const zoom = 1 + 0.022 * k * k;
    if (camera.zoom !== zoom) {
      camera.zoom = zoom;
      camera.updateProjectionMatrix();
    }
  }

  const _ant = [0, 0, 0];
  let tAnt = 0;
  let sujo = true; // something changed with the clock stopped
  function desenhar(t = agora()) {
    if (!jogs.length || !w) return;
    bolaEm(t);
    // it spins the way it goes: backwards off the boot, forwards on the sand
    const [dx, dy, dz] = [_bola[0] - _ant[0], _bola[1] - _ant[1], _bola[2] - _ant[2]];
    const anda = Math.hypot(dx, dz);
    if (t > tAnt && Math.hypot(dx, dy, dz) < 1.2) {
      const chao = _bola[1] < 0.2;
      const quanto = lance?.modo === "voo" ? (anda / ui.RAIO_BOLA) * (chao ? 1 : -0.55) * (lance.especial === "matador" ? 1.7 : 1) : (t - tAnt) * -0.007;
      _v.set(anda > 1e-4 ? dz : 1, 0, anda > 1e-4 ? -dx : 0).normalize();
      if (lance?.especial === "cobrador") _v.set(0, 1, 0);
      bolaMalha.quaternion.premultiply(_q.setFromAxisAngle(_v, lance?.especial === "cobrador" ? 0.03 * (t - tAnt) : quanto));
    }
    tAnt = t;
    _ant[0] = _bola[0];
    _ant[1] = _bola[1];
    _ant[2] = _bola[2];
    bola.position.fromArray(_bola);
    bola.visible = Boolean(lance);
    for (const J of jogs) {
      arrumar(J);
      if (vitoria?.i === J.i) festejar({ quem: J.j, antes: vitoria.antes, resultado: "gol", festa: "muque", ms: t - vitoria.t0, base: vitoria.base, frente: [0, 1], calmo });
      else porJogador(J, t);
    }
    vento.forca = lerp(vento.de ?? 0, vento.alvo, suave(entre(t, vento.desde, vento.desde + (vento.alvo ? 260 : 900))));
    praia.atualizar(t, vento.forca, vento.dir);
    porMarcas(t);
    porCauda(t);
    porCamera(t);
    porAro(t);
    sombras.atualizar();
    if (nuvens.length > 8) nuvens = nuvens.slice(-8);
    poeira.mostrar(t, calmo ? [] : nuvens, camera);
    if (ritmoAte && t > ritmoAte) ritmoEl.classList.remove("on"), (ritmoAte = 0);
    if (notaAte && t > notaAte) notaEl.classList.remove("on"), (notaAte = 0);
    if (letreiroAte !== null && t > letreiroAte) letreiroEl.classList.remove("on"), (letreiroAte = null), ceder();
    el.classList.toggle("al-festa", Boolean(vitoria));
    renderer.info.reset();
    renderer.render(cena, camera);
  }

  // ---- the size, the loop ----------------------------------------------------------------------
  function ajustar() {
    const [lw, lh] = [el.clientWidth, el.clientHeight];
    if (!lw || !lh || (lw === w && lh === h)) return;
    [w, h] = [lw, lh];
    renderer.setSize(w, h, false);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    sentar();
    sujo = true;
  }
  const observador = new ResizeObserver(ajustar);
  observador.observe(el);
  ajustar();
  document.fonts?.ready.then(porNomes);

  let vivo = true;
  let [quadros, desde] = [0, 0];
  function quadro() {
    if (!vivo) return;
    requestAnimationFrame(quadro);
    const t = agora();
    if (t === tAnt && !sujo && jogs.every((J) => J.arrumado)) return; // paused: the picture is there
    sujo = false;
    desenhar(t);
    // a phone that does not keep up draws fewer pixels, not fewer frames
    const r = performance.now();
    if (++quadros === 50) {
      if (desde && (r - desde) / 50 > 24 && densidade > 1) renderer.setPixelRatio((densidade = Math.max(1, densidade - 0.35)));
      [quadros, desde] = [0, r];
    }
  }
  requestAnimationFrame(quadro);

  return {
    entrar, entregar, lancar, desviar, toque, queda, mirar, quemEm, armar, acelerar, vencer, desenhar,
    ocupado: () => jogs.some((J) => !J.j.molde),
    /** For the checks: what is on the picture now, and how far the piece that struck last is from the ball. */
    medir() {
      const t = agora();
      const cx = (n) => {
        const [a, b] = [n.getBoundingClientRect(), el.getBoundingClientRect()];
        return [a.left - b.left, a.top - b.top, a.right - b.left, a.bottom - b.top];
      };
      const ponto = (n, raio) => {
        n.getWorldPosition(_v);
        const [x, y, e] = ui.projetar(cam, _v.toArray(), w, h);
        return [x - raio * e, y - raio * e, x + raio * e, y + raio * e];
      };
      const une = (a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
      const [bx, by, be] = ui.projetar(cam, bolaEm(t), w, h);
      return {
        w, h, bola: [bx, by, ui.RAIO_BOLA * be], mundo: [..._bola], aro: porAro.agora ?? null,
        jogadores: jogs.map((J) => {
          const p = J.j.partes;
          return {
            i: J.i, nome: cx(J.el), rosto: ponto(p.cabeca, 0.15),
            corpo: [p.peito, p.tornozeloE, p.tornozeloD, p.joelhoE, p.joelhoD].reduce((s, n) => une(s, ponto(n, 0.12)), ponto(p.cabeca, 0.16)),
            tronco: une(ponto(p.cabeca, 0.14), ponto(p.corpo, 0.19)),
            pes: ["E", "D"].map((l) => p[`tornozelo${l}`].getWorldPosition(_v).toArray()),
            plantado: ["E", "D"].map((l) => J.corpo.pes[l][3] === 0),
          };
        }),
        marcos: praia.marcos().map(({ nome, a, b }) => {
          const [p, q] = [ui.projetar(cam, a, w, h), ui.projetar(cam, b, w, h)];
          return { nome, caixa: [p[0], q[1], q[0], p[1]] };
        }),
        gpu: { chamadas: renderer.info.render.calls, triangulos: renderer.info.render.triangles, texturas: renderer.info.memory.textures, geometrias: renderer.info.memory.geometries },
      };
    },
    /** m between the ball and the piece that strikes it, in the very frame of `jogador`'s touch. */
    distanciaDoToque(jogador) {
      const J = jogs[jogador];
      const g = J.golpe && !J.golpe.espera ? J.golpe : golpeDe(J, agora());
      if (!g) return null;
      const t = g.tc;
      bolaEm(t);
      porJogador(J, t);
      const d = encosto(J.j, g.parte, g.lado, _v2, g.bola[1] < 0.3).distanceTo(_v.fromArray(bolaEm(t)));
      return { parte: g.parte, altura: g.bola[1], m: d, peso: pesoDoGolpe(g, t) };
    },
    destruir() {
      vivo = false;
      observador.disconnect();
      renderer.dispose();
    },
  };
}
