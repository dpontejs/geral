// Mano a Mano: the penalty / free-kick scene in Three.js (vendored, pinned 0.187.0).
// Low-poly in the Geral palette (lamps on black, concrete, paper, grass), rounded players with soft
// shading and cartoon timing (anticipation, squash and stretch, bursts) on the kick.
// The scoreboard and the buttons are HTML over the canvas, never 3D text.
//
// World: metres. Goal line on z = 0, the mouth from x = -3.66 to 3.66, crossbar at 2.44;
// the pitch runs towards +z. Contract coordinates (0-1000) are the goal as the kicker sees
// it: x = 0 is the kicker's left (world -x), y = 0 the ground, y = 1000 the crossbar.
import * as THREE from "../vendor/three/three.module.js";
import { cameraReplay, planoReplay, relogioReplay, zoomDoChute } from "./mano-camera.js";
import { periodoBarra, pressaBarra } from "./mano-faixa.js";
import { criarFesta, tituloCampeao } from "./mano-festa.js";
import { alturaNoVoo, chegaAoChao, planoMergulho, relogio } from "./mano-mergulho.js";
import { aplicarVisual, criarSombras, descansar, EIXO_Z, GOLEIRO_QUADRIL, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { COR, estouro, GOL, MARCA_PENALTI, montarEstadio, montarGol, montarGramado } from "./campo-3d.js";
import { visual } from "./mano-visual.js";

export { GOL, uniforme };


const DIST_BARREIRA = 9.15;
const VAO_HOMENS = 0.66; // centre to centre of two men in the wall (shoulders are 0.46 m)
// Where a free kick is taken from, by the rules slice's `Posicao.nome`.
export const POSICOES = {
  meia_lua: { x: 0, z: 20.5 },
  entrada_esquerda: { x: -11.5, z: 18.5 },
  entrada_direita: { x: 11.5, z: 18.5 },
};


/** Contract (0-1000, as the kicker sees it) -> world point on the goal plane. */
export function golParaMundo(x, y, z = 0) {
  return new THREE.Vector3(-GOL.meia + (2 * GOL.meia * x) / 1000, (GOL.altura * y) / 1000, z);
}

/** World point on the goal plane -> contract coordinates (not clamped). */
export function mundoParaGol(p) {
  return [((p.x + GOL.meia) / (2 * GOL.meia)) * 1000, (p.y / GOL.altura) * 1000];
}

const LETREIROS = { gol: "GOOOL", defesa: "DEFENDEU", trave: "NA TRAVE", fora: "PRA FORA", barreira: "NA BARREIRA" };

/** The board's sign for a kick: over the crossbar (y past it) is "ISOLOU". */
export function letreiroDoLance(lance) {
  if (lance?.resultado === "fora" && lance.onde?.[1] > 1000) return "ISOLOU";
  return LETREIROS[lance?.resultado] ?? "";
}

export const prender = (v, lo = 0, hi = 1000) => Math.min(hi, Math.max(lo, v));

/** Barrier centre kept so its outer man is at most about one man outside a post. */
/** The span the wall blocks, as the rules count it: x ± n·55, cut at the posts. */
export const vaoDaBarreira = (n, x) => [Math.max(0, x - n * 55), Math.min(1000, x + n * 55)];

/**
 * The draft's good band of the bar for an aim point: narrower near a post or the crossbar.
 * Only an approximation for the draft; slice 4 passes the rules' own band to pedirChute.
 */
export function faixaBoa([x, y]) {
  const perto = Math.max(0, 1 - Math.min(x, 1000 - x) / 250, 1 - (1000 - y) / 250);
  const meia = 170 - 110 * Math.min(1, perto);
  return [500 - meia, 500 + meia];
}

/**
 * The ball's path from `origem` to `destino` (world points). Penalties fly almost straight;
 * free kicks bend by `curva` (-1..1, positive bulges to the kicker's right) and by trajectory.
 */
export function caminho(origem, destino, { trajetoria = null, curva = 0, cavadinha = false } = {}) {
  const meio = origem.clone().lerp(destino, 0.5);
  const chao = new THREE.Vector3(destino.x - origem.x, 0, destino.z - origem.z).normalize();
  const direita = new THREE.Vector3(-chao.z, 0, chao.x); // kicker's right, facing the goal
  const c = meio.clone();
  const pico = (h) => 2 * h - (origem.y + destino.y) / 2; // control y for a peak near h
  if (cavadinha) {
    c.y = pico(Math.max(destino.y + 0.9, 2.3)); // a slow chip, high over the dive
  } else if (!trajetoria) {
    c.y = pico(Math.max(origem.y, destino.y) * 0.75 + 0.12);
  } else if (trajetoria === "rasteira") {
    c.y = Math.max(0.11, pico(destino.y * 0.4 + 0.1));
    c.addScaledVector(direita, curva * 3);
  } else if (trajetoria === "por_cima") {
    c.y = pico(Math.max(3.1, destino.y + 1.2));
    c.addScaledVector(direita, curva * 3.2);
  } else {
    const lado = curva === 0 ? 1 : Math.sign(curva);
    c.y = pico(destino.y * 0.6 + 0.9);
    c.addScaledVector(direita, lado * 2.2 + curva * 1.6);
  }
  return new THREE.QuadraticBezierCurve3(origem.clone(), c, destino.clone());
}

/**
 * Build the scene inside `el`.
 * @param {HTMLElement} el
 * @param {{papel: "batedor"|"goleiro", modo: "penaltis"|"faltas"}} opcoes
 */
export function criarCena(el, { papel = "batedor", modo = "penaltis" } = {}) {
  el.classList.add("mn");
  el.innerHTML = `
    <canvas class="mn-canvas" aria-label="Cena do Mano a Mano"></canvas>
    <div class="mn-cortina"></div>
    <div class="mn-hud"></div>
    <button type="button" class="mn-tela" aria-label="Tela cheia">⛶ tela cheia</button>
    <div class="mn-gire" role="status"><span class="lamp">Gire o celular</span></div>`;
  const canvas = el.querySelector(".mn-canvas");
  // The fade out of the goal's replay and into the next kick (dev, 2026-11-27): the picture goes
  // dark at the replay's end and comes back once the next kick is set (or soon after, anyway).
  const cortina = el.querySelector(".mn-cortina");
  let cortinaRelogio = null;
  function fecharCortina() {
    if (cortina.classList.contains("fechada")) return;
    cortina.classList.add("fechada");
    clearTimeout(cortinaRelogio);
    cortinaRelogio = setTimeout(abrirCortina, 1600);
  }
  function abrirCortina() {
    clearTimeout(cortinaRelogio);
    cortina.classList.remove("fechada");
  }
  const hud = el.querySelector(".mn-hud");
  const botaoTela = el.querySelector(".mn-tela");

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  // Only the players, the ball and the goal cast shadows, from the one sun, over the box.
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const cena = new THREE.Scene();
  cena.background = new THREE.Color(COR.board);
  cena.fog = new THREE.Fog(COR.board, 45, 170);
  cena.add(new THREE.HemisphereLight(0xfff1d0, 0x1a2a1f, 1.4));
  const sol = new THREE.DirectionalLight(0xffe6b0, 1.7);
  sol.position.set(-30, 60, 50);
  sol.target.position.set(0, 0, 10);
  sol.castShadow = true;
  sol.shadow.mapSize.set(1024, 1024);
  Object.assign(sol.shadow.camera, { left: -18, right: 18, top: 18, bottom: -18, near: 40, far: 120 });
  sol.shadow.bias = -0.0005;
  sol.shadow.normalBias = 0.02;
  cena.add(sol, sol.target);
  const contra = new THREE.DirectionalLight(0xd6e2ff, 0.8); // cool, from behind the goal: a rim on the players
  contra.position.set(40, 50, -60);
  cena.add(contra);

  montarGramado(cena, Math.min(8, renderer.capabilities.getMaxAnisotropy()));
  cena.traverse((o) => o.isMesh && (o.receiveShadow = true));
  const { rede } = montarGol(cena);
  montarEstadio(cena);

  const batedor = montarJogador({ camisa: COR.papel, calcao: COR.tinta, meia: COR.papel });
  const goleiro = montarJogador({ camisa: COR.tintaSoft, calcao: COR.tinta, meia: COR.tinta, luvas: COR.papel, cabelo: COR.tinta });
  cena.add(batedor.grupo, goleiro.grupo);
  // The ball: `bola` is placed, squashed and stretched along its flight; its mesh spins inside.
  const bola = new THREE.Group();
  const bolaMalha = new THREE.Mesh(new THREE.IcosahedronGeometry(0.13, 2), new THREE.MeshStandardMaterial({ color: COR.giz, roughness: 0.55, flatShading: true }));
  bolaMalha.castShadow = true;
  bola.add(bolaMalha);
  cena.add(bola);
  // The cartoon bursts: paper lines at the strike, lamp lines at the net on a goal.
  const sombras = criarSombras(cena);
  sombras.bola(bolaMalha);
  sombras.seguir(batedor);
  sombras.seguir(goleiro);
  const estouroChute = estouro(COR.papel, 8);
  const estouroGol = estouro(COR.lamp, 12);
  cena.add(estouroChute, estouroGol);
  const barreiraGrupo = new THREE.Group();
  cena.add(barreiraGrupo);

  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 400);

  // No shake for who asked the system for less motion.
  const calmo = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  // The winners' celebration at the end (mano-festa.js): its own players, dressed here.
  const festa = criarFesta(THREE, {
    cena,
    camera,
    calmo,
    descansar,
    jogador({ papel: p, time, uniforme: u, visual: v }) {
      const j = montarJogador({ camisa: COR.papel, calcao: COR.tinta, meia: COR.papel, luvas: p === "goleiro" ? COR.papel : null });
      sombras.seguir(j);
      aplicarVisual(j, v);
      const kit = uniforme({ time, uniforme: u }, p);
      if (kit) vestirJogador(j, kit, v?.numero ?? null);
      return j;
    },
  });
  const estado = {
    tremor: 0, // the camera's shake (m), set by the goal
    zoom: 1, // the kicker camera's push-in at the strike (mano-camera.js)
    replay: null, // {posicao, olhar}: the goal's replay camera, while it runs
    replayAte: null, // when the next kick's phase begins (page clock): the replay ends before
    papel,
    modo,
    falta: null, // {nome, x, z, barreira: {n, x} | null}
    bolaEm: new THREE.Vector3(0, 0.11, MARCA_PENALTI),
    destruida: false,
    animacao: null, // (t) => void, applied every frame
  };

  // ---- placement ------------------------------------------------------------------------

  function direcaoAoGol() {
    // Unit vector on the ground from the ball to the centre of the goal.
    const d = new THREE.Vector3(-estado.bolaEm.x, 0, -estado.bolaEm.z);
    return d.normalize();
  }

  // A pool of five men, so dragging the wall never rebuilds meshes.
  // Each man has his own fixed look; hands crossed in front, as a wall stands.
  const homens = Array.from({ length: 5 }, (_, i) => {
    const j = montarJogador({ camisa: COR.concretoLt, calcao: COR.tinta, meia: COR.concretoLt });
    aplicarVisual(j, visual("barreira", i));
    j.partes.bracoE.rotation.set(-0.25, 0, 0.3);
    j.partes.bracoD.rotation.set(-0.25, 0, -0.3);
    j.partes.cotoveloE.rotation.set(-1.0, 0, 0);
    j.partes.cotoveloD.rotation.set(-1.0, 0, 0);
    barreiraGrupo.add(j.grupo);
    sombras.seguir(j);
    return j;
  });

  function montarBarreira() {
    const b = estado.falta?.barreira;
    const lugares = b ? barreiraHomens(b) : [];
    homens.forEach((j, i) => {
      const p = lugares[i];
      j.grupo.visible = Boolean(p);
      if (!p) return;
      j.grupo.position.set(p.x, j.quadril, p.z);
      j.grupo.rotation.set(0, Math.atan2(estado.bolaEm.x - p.x, estado.bolaEm.z - p.z), 0);
    });
  }

  /** Where the n men stand: the contract span x ± n·55 seen from the ball, 9.15 m out. */
  function barreiraHomens({ n, x }) {
    const [lo, hi] = vaoDaBarreira(n, x);
    const borda = Math.min(55, (hi - lo) / (2 * n));
    const bola0 = estado.bolaEm;
    const naLinha = (cx) => {
      const alvo = golParaMundo(cx, 0);
      const d = new THREE.Vector3(alvo.x - bola0.x, 0, alvo.z - bola0.z).normalize();
      return new THREE.Vector3(bola0.x + d.x * DIST_BARREIRA, 0, bola0.z + d.z * DIST_BARREIRA);
    };
    let a = naLinha(lo + borda);
    let b = naLinha(hi - borda);
    // Drawing only: the men stand a hand apart, so the wall reads as people, not one block.
    // What it covers is still the rules' span.
    const passo = n > 1 ? a.distanceTo(b) / (n - 1) : 0;
    if (n > 1 && passo < VAO_HOMENS) {
      const meio = a.clone().lerp(b, 0.5);
      const eixo = b.clone().sub(a);
      if (eixo.lengthSq() < 1e-6) eixo.set(1, 0, 0);
      eixo.normalize().multiplyScalar((VAO_HOMENS * (n - 1)) / 2);
      a = meio.clone().sub(eixo);
      b = meio.clone().add(eixo);
    }
    return Array.from({ length: n }, (_, i) => (n === 1 ? a : a.clone().lerp(b, i / (n - 1))));
  }

  function posicionarJogadores() {
    const d = direcaoAoGol();
    const bx = estado.bolaEm.x;
    const bz = estado.bolaEm.z;
    bola.position.copy(estado.bolaEm);
    bola.quaternion.identity();
    bola.scale.set(1, 1, 1);
    bolaMalha.rotation.set(0, 0, 0);
    estouroChute.visible = estouroGol.visible = false;
    estado.tremor = 0;
    // Kicker 2.2 m behind the ball and a little to his left, facing the goal.
    const direita = new THREE.Vector3(-d.z, 0, d.x); // kicker's right on the ground
    batedor.grupo.position.set(bx - d.x * 2.2 - direita.x * 1.1, batedor.quadril, bz - d.z * 2.2 - direita.z * 1.1);
    batedor.grupo.rotation.set(0, Math.atan2(d.x, d.z), 0);
    descansar(batedor);
    rede.geometry.attributes.position.array.set(rede.userData.base);
    rede.geometry.attributes.position.needsUpdate = true;
    goleiro.grupo.position.set(0, GOLEIRO_QUADRIL, 0.35);
    goleiro.grupo.rotation.set(0, Math.atan2(bx, bz) * 0.6, 0);
    prontoGoleiro(goleiro, 0);
  }

  /** The keeper's ready stance (mockup): knees bent, arms out, elbows bent; `s` sways it. */
  function prontoGoleiro(g, s) {
    const p = g.partes;
    descansar(g);
    p.corpo.rotation.x = 0.15;
    p.pernaE.rotation.set(-0.35, 0, -0.25);
    p.pernaD.rotation.set(-0.35, 0, 0.25);
    p.joelhoE.rotation.x = 0.6;
    p.joelhoD.rotation.x = 0.6;
    p.bracoE.rotation.set(-0.3, 0, -0.9 - s * 0.08);
    p.bracoD.rotation.set(-0.3, 0, 0.9 + s * 0.08);
    p.cotoveloE.rotation.x = -0.5;
    p.cotoveloD.rotation.x = -0.5;
  }

  // Horizontal field of view kept at 16:9 values, so a tall window shows more sky, never
  // a squeezed goal.
  const LENTE = {
    batedor: { hfov: 58 },
    goleiro: { hfov: 76 },
    replay: { hfov: 58 },
  };

  function posicionarCamera() {
    const w = el.clientWidth || 16;
    const h = el.clientHeight || 9;
    const aspecto = w / h;
    const hfov = (LENTE[estado.papel].hfov * Math.PI) / 180;
    const vfov = 2 * Math.atan(Math.tan(hfov / 2) / aspecto);
    camera.fov = (Math.max(vfov, (28 * Math.PI) / 180) * 180) / Math.PI;
    camera.aspect = aspecto;
    const bz = estado.bolaEm;
    if (estado.replay) {
      // The goal's replay, from TV's camera behind the goal (mano-camera.js).
      camera.fov = 2 * Math.atan(Math.tan(((LENTE.replay.hfov / 2) * Math.PI) / 180) / aspecto) * (180 / Math.PI);
      camera.position.fromArray(estado.replay.posicao);
      camera.lookAt(new THREE.Vector3().fromArray(estado.replay.olhar));
    } else if (estado.papel === "batedor") {
      const d = direcaoAoGol();
      // Behind the ball and a step to the right, so the kicker never hides the goal.
      camera.position.set(bz.x - d.x * 7 - d.z * 0.6, 2.7, bz.z - d.z * 7 + d.x * 0.6);
      camera.lookAt(bz.x * 0.15, -0.3, 0);
    } else {
      // Inside the goal, back to the net, under the crossbar: the kicker at the spot.
      // A little off-centre, over the keeper's shoulder, so his head never hides the ball.
      camera.position.set(0.5, 2.3, -1.9);
      const olhar = new THREE.Vector3(bz.x * 0.9 + 0.2, 0.1, bz.z);
      const s = estado.seguir;
      if (s) {
        // During the dive the head turns with the body: the post and the ball come in.
        camera.position.x += (s.T.x * 0.3 - 0.5) * s.k;
        olhar.lerp(new THREE.Vector3(s.T.x * 1.1, Math.min(s.T.y, 1.6) * 0.6, 3.2), 0.55 * s.k);
      }
      camera.lookAt(olhar);
    }
    camera.updateProjectionMatrix();
  }

  function ajustar() {
    const w = el.clientWidth;
    const h = el.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    posicionarCamera();
  }

  const observador = new ResizeObserver(ajustar);
  observador.observe(el);

  // ---- fullscreen ----------------------------------------------------------------------

  function emTelaCheia() {
    return document.fullscreenElement === el;
  }
  botaoTela.addEventListener("click", async () => {
    try {
      if (emTelaCheia()) await document.exitFullscreen();
      else {
        await el.requestFullscreen({ navigationUI: "hide" });
        try {
          await screen.orientation?.lock?.("landscape");
        } catch {
          // Desktop browsers refuse orientation locks; the scene works either way.
        }
      }
    } catch {
      // Fullscreen refused (iframe, iOS Safari on iPhone): the 16:9 scene stays in the page.
    }
  });
  const aoTelaCheia = () => {
    botaoTela.textContent = emTelaCheia() ? "✕ sair da tela cheia" : "⛶ tela cheia";
    el.classList.toggle("mn-cheia", emTelaCheia());
    ajustar();
  };
  document.addEventListener("fullscreenchange", aoTelaCheia);

  // ---- loop ------------------------------------------------------------------------------

  function quadro() {
    if (estado.destruida) return;
    try {
      if (estado.animacao) estado.animacao(performance.now());
      sombras.atualizar();
      // The goal's shake: the camera jolts for a moment, then goes back where it was.
      const tremor = calmo ? 0 : estado.tremor;
      // The strike's push-in: a narrower lens for the frame, the camera's own put back after.
      const fov = camera.fov;
      if (estado.zoom !== 1) {
        camera.fov = (2 * Math.atan(Math.tan((fov * Math.PI) / 360) / estado.zoom) * 180) / Math.PI;
        camera.updateProjectionMatrix();
      }
      if (tremor > 0) {
        const t = performance.now();
        const desvio = new THREE.Vector3(Math.sin(t * 0.091) * tremor, Math.cos(t * 0.077) * tremor * 0.7, 0).applyQuaternion(camera.quaternion);
        camera.position.add(desvio);
        renderer.render(cena, camera);
        camera.position.sub(desvio);
      } else renderer.render(cena, camera);
      if (estado.zoom !== 1) {
        camera.fov = fov;
        camera.updateProjectionMatrix();
      }
    } finally {
      requestAnimationFrame(quadro); // one bad frame must not freeze the scene
    }
  }

  function arrumar() {
    estado.seguir = null;
    if (estado.modo === "faltas" && estado.falta) {
      estado.bolaEm.set(estado.falta.x, 0.11, estado.falta.z);
    } else {
      estado.bolaEm.set(0, 0.11, MARCA_PENALTI);
    }
    posicionarJogadores();
    montarBarreira();
    posicionarCamera();
  }

  // ---- HUD: board, hint, actions, bar ----------------------------------------------------

  hud.innerHTML = `
    <div class="mn-placar mn-board">
      <div class="mn-series"></div>
      <div class="mn-prazo lamp" aria-live="off"></div>
    </div>
    <div class="mn-letreiro lamp" aria-live="polite"></div>
    <div class="mn-replay lamp" aria-hidden="true">Replay</div>
    <div class="mn-dica lamp"></div>
    <div class="mn-baixo"><div class="mn-acoes"></div></div>
    <div class="mn-barra mn-board" hidden><div class="mn-celulas"></div></div>`;
  const $ = (sel) => hud.querySelector(sel);
  const dicaEl = $(".mn-dica");
  const acoesEl = $(".mn-acoes");
  const prazoEl = $(".mn-prazo");
  const barraEl = $(".mn-barra");
  const CELULAS = 25;
  $(".mn-celulas").innerHTML = Array.from({ length: CELULAS }, () => "<i></i>").join("");
  const celulas = [...barraEl.querySelectorAll("i")].reverse(); // index 0 at the bottom

  function dica(texto) {
    dicaEl.textContent = texto || "";
  }

  /** The "aim high, faster bar" hint shows once per browser; false the first time. */
  function avisouPressa() {
    try {
      if (localStorage.getItem("mano:pressa")) return true;
      localStorage.setItem("mano:pressa", "1");
    } catch {
      /* no storage: the hint shows every time, which is harmless */
    }
    return false;
  }

  /** Count `segundos` down on the board; calls aoZerar once at zero. Returns a stop(). */
  function contar(segundos, aoZerar) {
    const fim = performance.now() + segundos * 1000;
    let parado = false;
    const tique = () => {
      if (parado) return;
      const falta = Math.max(0, Math.ceil((fim - performance.now()) / 1000));
      prazoEl.textContent = String(falta).padStart(2, "0");
      prazoEl.classList.toggle("mn-urgente", falta <= 3);
      if (falta === 0) {
        parar();
        aoZerar();
      }
    };
    const relogio = setInterval(tique, 100);
    // The first tick waits for the caller to build its controls, even at zero.
    prazoEl.textContent = String(Math.max(0, Math.ceil(segundos))).padStart(2, "0");
    setTimeout(tique, 0);
    function parar() {
      parado = true;
      clearInterval(relogio);
      prazoEl.textContent = "";
    }
    return parar;
  }

  const raio = new THREE.Raycaster();
  function noPlano(ev, plano) {
    const r = canvas.getBoundingClientRect();
    const ndc = new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raio.setFromCamera(ndc, camera);
    return raio.ray.intersectPlane(plano, new THREE.Vector3());
  }
  const PLANO_GOL = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  const PLANO_CHAO = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);

  // The aim: a lamp ring on the goal mouth, drawn over the net.
  const mira = new THREE.Group();
  const miraMat = new THREE.MeshBasicMaterial({ color: COR.lamp, depthTest: false, transparent: true });
  mira.add(new THREE.Mesh(new THREE.RingGeometry(0.17, 0.25, 24), miraMat));
  mira.add(new THREE.Mesh(new THREE.PlaneGeometry(0.05, 0.22), miraMat).translateY(0.34));
  mira.add(new THREE.Mesh(new THREE.PlaneGeometry(0.05, 0.22), miraMat).translateY(-0.34));
  mira.add(new THREE.Mesh(new THREE.PlaneGeometry(0.22, 0.05), miraMat).translateX(0.34));
  mira.add(new THREE.Mesh(new THREE.PlaneGeometry(0.22, 0.05), miraMat).translateX(-0.34));
  mira.renderOrder = 10;
  mira.traverse((o) => (o.renderOrder = 10));
  mira.visible = false;
  cena.add(mira);
  function porMira([x, y]) {
    mira.position.copy(golParaMundo(x, y, 0.06));
  }

  // The dashed path preview of a free kick.
  const previaMat = new THREE.LineDashedMaterial({ color: COR.lamp, dashSize: 0.35, gapSize: 0.25, transparent: true, opacity: 0.85, depthTest: false });
  const previa = new THREE.Line(new THREE.BufferGeometry(), previaMat);
  previa.renderOrder = 9;
  previa.visible = false;
  cena.add(previa);
  function desenharPrevia(alvo, escolha) {
    const pts = caminho(estado.bolaEm, golParaMundo(alvo[0], alvo[1]), escolha).getPoints(40);
    previa.geometry.dispose();
    previa.geometry = new THREE.BufferGeometry().setFromPoints(pts);
    previa.computeLineDistances();
    previa.visible = true;
  }

  function limparControles() {
    acoesEl.innerHTML = "";
    acoesEl.className = "mn-acoes";
    dica("");
    barraEl.hidden = true;
    mira.visible = false;
    previa.visible = false;
  }

  const acaso = (a, b) => a + Math.random() * (b - a);
  const sortear = (lista) => lista[Math.floor(Math.random() * lista.length)];

  let pedidoAtual = null; // the stop() of the pending pedir*, so a new one cancels it
  function comecarPedido(fn) {
    pedidoAtual?.();
    return new Promise((resolve) => {
      const limpar = [];
      let feito = false;
      const terminar = (valor) => {
        if (feito) return;
        feito = true;
        for (const f of limpar) f();
        limparControles();
        pedidoAtual = null;
        resolve(valor);
      };
      pedidoAtual = () => terminar(null);
      // Anything registered after the end (a deadline already at zero) is undone at once.
      const aoFim = (f) => (feito ? f() : limpar.push(f));
      const ouvir = (alvo, tipo, f) => {
        if (feito) return;
        alvo.addEventListener(tipo, f);
        limpar.push(() => alvo.removeEventListener(tipo, f));
      };
      fn({ terminar, aoFim, ouvir, terminado: () => feito });
    });
  }

  /**
   * Kicker's choice. Free kick: trajectory and curve first, then the aim, then the bar.
   * Resolves {alvo: [x, y], barra, trajetoria?, curva?, cavadinha?}; at 10 s, whatever is missing
   * is random. A penalty offers the cavadinha in place of the aim, with its own band.
   */
  function pedirChute({ falta = estado.modo === "faltas", faixa = faixaBoa, faixaCavadinha = () => [420, 580], segundos = 10 } = {}) {
    return comecarPedido(({ terminar, aoFim, ouvir }) => {
      const escolha = falta ? { trajetoria: null, curva: 0 } : {};
      let alvo = null;
      let mirado = false; // only a real aim counts; an untouched one is random at the deadline
      let travado = false;
      let barraLigada = false;
      let barraInicio = 0;
      let barraValor = 500;
      let cavadinha = false;
      const fechar = () =>
        terminar({
          ...(cavadinha ? { cavadinha: true } : {}),
          alvo: alvo && mirado ? alvo.map(Math.round) : [Math.round(acaso(0, 1000)), Math.round(acaso(0, 1000))],
          barra: Math.round(barraLigada ? barraValor : acaso(0, 1000)),
          ...(falta ? { trajetoria: escolha.trajetoria ?? sortear(["rasteira", "por_cima", "pelo_lado"]), curva: Math.round(escolha.curva * 100) / 100 } : {}),
        });
      aoFim(contar(segundos, fechar));

      const mirar = () => {
        acoesEl.innerHTML = falta ? "" : `<button type="button" class="mn-opcao mn-cavadinha">Cavadinha</button>`;
        dica("Mire no gol e clique");
        // The chip replaces the aim: straight to the bar, with its own narrower band.
        if (!falta)
          ouvir(acoesEl, "click", (ev) => {
            if (travado || !ev.target.closest(".mn-cavadinha")) return;
            cavadinha = true;
            alvo = [500, 500];
            mirado = true;
            porMira(alvo);
            travado = true;
            acoesEl.innerHTML = "";
            ligarBarra();
          });
        mira.visible = true;
        alvo = [500, 500];
        porMira(alvo);
        if (falta) desenharPrevia(alvo, escolha);
        ouvir(canvas, "pointermove", (ev) => {
          if (travado) return;
          const p = noPlano(ev, PLANO_GOL);
          if (!p) return;
          const [x, y] = mundoParaGol(p);
          alvo = [prender(x), prender(y)];
          mirado = true;
          porMira(alvo);
          if (falta) desenharPrevia(alvo, escolha);
        });
        ouvir(canvas, "pointerup", (ev) => {
          if (travado) return;
          const p = noPlano(ev, PLANO_GOL);
          if (p) {
            const [x, y] = mundoParaGol(p);
            alvo = [prender(x), prender(y)];
            mirado = true;
            porMira(alvo);
          }
          travado = true;
          ligarBarra();
        });
      };

      const ligarBarra = () => {
        acoesEl.innerHTML = ""; // the cavadinha button goes with the aim
        // One sweep is 1000 ms (30% faster than the first 1300, dev 2026-11-26), and faster still
        // the higher the aim (mano-faixa.js, dev 2026-11-26).
        const periodo = periodoBarra(alvo, cavadinha);
        const apressada = pressaBarra(alvo, cavadinha) > 1;
        barraEl.classList.toggle("mn-rapida", apressada);
        barraEl.style.setProperty("--mn-pisca", `${Math.round(periodo / 2)}ms`);
        if (apressada && !avisouPressa()) dica("Mais alto, barra mais rápida: pare na faixa acesa");
        else dica(cavadinha ? "Cavadinha: pare a barra na faixa acesa" : "Pare a barra na faixa acesa");
        const [lo, hi] = cavadinha ? faixaCavadinha() : faixa(alvo);
        celulas.forEach((c, i) => {
          const v = ((i + 0.5) / CELULAS) * 1000;
          c.className = v >= lo && v <= hi ? "boa" : "";
        });
        barraEl.hidden = false;
        barraLigada = true;
        barraInicio = performance.now();
        let parada = false;
        const rodar = () => {
          if (parada) return;
          const fase = ((performance.now() - barraInicio) / periodo) % 1;
          barraValor = (fase < 0.5 ? fase * 2 : 2 - fase * 2) * 1000;
          const k = Math.min(CELULAS - 1, Math.floor((barraValor / 1000) * CELULAS));
          celulas.forEach((c, i) => c.classList.toggle("on", i === k));
          requestAnimationFrame(rodar);
        };
        aoFim(() => (parada = true));
        requestAnimationFrame(rodar);
        const parar = (ev) => {
          if (ev.type === "keydown" && ev.code !== "Space") return;
          ev.preventDefault?.();
          fechar();
        };
        // The aim's own pointerup is over; the next press stops the bar.
        setTimeout(() => {
          ouvir(canvas, "pointerdown", parar);
          ouvir(barraEl, "pointerdown", parar);
        }, 0);
        ouvir(window, "keydown", parar);
      };

      if (!falta) return mirar();
      dica("Escolha a batida");
      acoesEl.classList.add("mn-acoes-falta");
      acoesEl.innerHTML = `
        <div class="mn-opcoes">
          <button type="button" class="mn-opcao" data-t="rasteira">Rasteira</button>
          <button type="button" class="mn-opcao" data-t="por_cima">Por cima</button>
          <button type="button" class="mn-opcao" data-t="pelo_lado">Pelo lado</button>
        </div>
        <label class="mn-curva"><span class="lamp">Curva</span>
          <input type="range" min="-100" max="100" step="5" value="0" aria-label="Curva">
        </label>
        <button type="button" class="mn-ok" disabled>Mirar ▸</button>`;
      const ok = acoesEl.querySelector(".mn-ok");
      const range = acoesEl.querySelector("input");
      const previaPadrao = () => desenharPrevia([500, 500], escolha);
      ouvir(acoesEl, "click", (ev) => {
        const b = ev.target.closest("[data-t]");
        if (b) {
          escolha.trajetoria = b.dataset.t;
          for (const o of acoesEl.querySelectorAll("[data-t]")) o.setAttribute("aria-pressed", String(o === b));
          ok.disabled = false;
          previaPadrao();
        }
        if (ev.target.closest(".mn-ok") && escolha.trajetoria) mirar();
      });
      ouvir(range, "input", () => {
        escolha.curva = Number(range.value) / 100;
        if (escolha.trajetoria) previaPadrao();
      });
    });
  }

  /** Goalkeeper's choice: three big buttons, laid out as his own camera sees the goal. */
  function pedirDefesa({ segundos = 10 } = {}) {
    return comecarPedido(({ terminar, aoFim, ouvir }) => {
      aoFim(contar(segundos, () => terminar({ lado: sortear(["esquerda", "fica", "direita"]) })));
      // Contract sides are the kicker's; from inside the goal they are mirrored, so the
      // button on the keeper's left sends "direita".
      const espelho = estado.papel === "goleiro";
      const ordem = espelho ? ["direita", "fica", "esquerda"] : ["esquerda", "fica", "direita"];
      const rotulos = ["◀ Esquerda", "Ficar", "Direita ▶"];
      dica("Pra onde você pula?");
      acoesEl.classList.add("mn-acoes-defesa");
      acoesEl.innerHTML = ordem
        .map((lado, i) => `<button type="button" class="mn-opcao mn-grande" data-lado="${lado}">${rotulos[i]}</button>`)
        .join("");
      ouvir(acoesEl, "click", (ev) => {
        const b = ev.target.closest("[data-lado]");
        if (b) terminar({ lado: b.dataset.lado });
      });
      ouvir(window, "keydown", (ev) => {
        const i = { ArrowLeft: 0, ArrowDown: 1, ArrowUp: 1, ArrowRight: 2 }[ev.key];
        if (i === undefined) return;
        ev.preventDefault();
        terminar({ lado: ordem[i] });
      });
    });
  }

  /** Goalkeeper sets the wall: drag it along, +/- men, "pronto". Resolves {n, x}. */
  function pedirBarreira({ segundos = 10, inicial = { n: 3, x: 500 } } = {}) {
    return comecarPedido(({ terminar, aoFim, ouvir }) => {
      if (!estado.falta) api.posicionarFalta({});
      const b = { n: inicial.n, x: prender(inicial.x) };
      const aplicar = () => {
        b.x = Math.round(prender(b.x));
        estado.falta.barreira = { ...b };
        montarBarreira();
        const n = acoesEl.querySelector(".mn-n");
        if (n) n.textContent = b.n;
      };
      aoFim(
        contar(segundos, () => {
          b.n = 2 + Math.floor(Math.random() * 4);
          b.x = acaso(0, 1000);
          aplicar();
          terminar({ ...b });
        }),
      );
      dica("Arraste a barreira");
      acoesEl.classList.add("mn-acoes-barreira");
      acoesEl.innerHTML = `
        <button type="button" class="mn-opcao" data-d="-1" aria-label="Tirar um homem">−</button>
        <span class="mn-n lamp"></span><span class="mn-homens lamp">na barreira</span>
        <button type="button" class="mn-opcao" data-d="1" aria-label="Pôr um homem">+</button>
        <button type="button" class="mn-ok">Pronto</button>`;
      aplicar();
      let arrastando = false;
      const mover = (ev) => {
        if (ev.type === "pointermove" && ev.pointerType !== "mouse" && !arrastando) return;
        const p = noPlano(ev, PLANO_CHAO);
        if (!p) return;
        const o = estado.bolaEm;
        // The ray from the ball through the pointer, carried to the goal line.
        const dz = p.z - o.z;
        if (dz > -0.5) return;
        const xGol = o.x + ((p.x - o.x) * (0 - o.z)) / dz;
        b.x = mundoParaGol(new THREE.Vector3(xGol, 0, 0))[0];
        aplicar();
      };
      ouvir(canvas, "pointerdown", (ev) => {
        arrastando = true;
        mover(ev);
      });
      ouvir(canvas, "pointermove", mover);
      ouvir(window, "pointerup", () => (arrastando = false));
      ouvir(acoesEl, "click", (ev) => {
        const d = ev.target.closest("[data-d]");
        if (d) {
          b.n = Math.min(5, Math.max(2, b.n + Number(d.dataset.d)));
          aplicar();
        }
        if (ev.target.closest(".mn-ok")) terminar({ ...b });
      });
    });
  }

  // ---- board: the shootout lines and the result sign --------------------------------------

  const seriesEl = $(".mn-series");
  const letreiroEl = $(".mn-letreiro");
  /** nomes: [a, b] (a name, or {time, apelido}: the team big, the nickname under it);
   * series: [[...], [...]] with "g" (goal) | "e" (missed); gols: [ga, gb]. */
  function placar({ nomes = ["", ""], series = [[], []], gols = null } = {}) {
    const vagas = Math.max(5, series[0].length, series[1].length);
    const conta = gols ?? series.map((s) => s.filter((v) => v === "g").length);
    seriesEl.innerHTML = [0, 1]
      .map((i) => {
        const bolas = Array.from({ length: vagas }, (_, k) => {
          const v = series[i][k];
          return v === "g" ? '<b class="mn-g">●</b>' : v === "e" ? '<b class="mn-e">✕</b>' : '<b class="mn-a">○</b>';
        }).join("");
        const n = nomes[i];
        const quem =
          n && typeof n === "object" && n.time
            ? `<span class="mn-quem"><span class="lamp mn-time">${escapar(n.time)}</span><span class="lamp mn-apelido">${escapar(n.apelido ?? "")}</span></span>`
            : `<span class="mn-quem lamp">${escapar(typeof n === "object" ? (n?.apelido ?? "") : n)}</span>`;
        return `<div class="mn-fila">${quem}<span class="mn-bolas lamp">${bolas}</span><span class="mn-gols lamp">${conta[i]}</span></div>`;
      })
      .join("");
  }
  const escapar = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function letreiro(texto) {
    letreiroEl.textContent = texto || "";
    letreiroEl.classList.toggle("blink", Boolean(texto));
  }

  // ---- the kick ---------------------------------------------------------------------------
  //
  // Every frame is a pure function of the clock, so a background tab (rAF paused) or a
  // resize never leaves the kick halfway: the next frame, or the closing timer, lands it.
  //
  // Times (ms, performance.now()): t0 call; chute_em the kicker reaches the ball; the
  // strike waits for the result (server: window close, chute_em + 600 ms) - a "paradinha"
  // while the keeper's exit window is open; then ~0.6 s of flight and the outcome.

  const JANELA = 600;
  // The chip flies 550 ms longer; the server holds its result as long (sala.py VOO_CAVADINHA_A_MAIS).
  const VOO = { penaltis: 600, faltas: 800, cavadinha: 1150 };
  const msDeVoo = (lance) => (lance?.chute?.cavadinha ? VOO.cavadinha : VOO[estado.modo]);
  const DEPOIS = 1700;
  const FIM_REPLAY = 220; // ms: the curtain closes over the replay's last moments
  const ouvintesSaida = new Set();
  let ultimo = null; // {lance, modo, falta} of the last kick, for the replay
  let cobrancaAtual = null;

  const lerp = (a, b, k) => a + (b - a) * k;
  const suave = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
  const saiRapido = (k) => 1 - (1 - k) ** 3; // ease-out
  const emEntra = (k) => (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2); // ease-in-out
  const entre = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));

  function planejarVoo(lance) {
    const origem = estado.bolaEm.clone();
    const falta = estado.modo === "faltas";
    const [ox, oy] = lance.onde;
    let destino = golParaMundo(ox, oy);
    destino.y = Math.max(0.11, destino.y);
    if (lance.resultado === "trave") {
      // Snap to the frame: the crossbar if high, else the nearer post.
      if (oy >= 940 && ox > 40 && ox < 960) destino.y = GOL.altura + 0.02;
      else destino.x = Math.sign(destino.x || 1) * (GOL.meia + 0.02);
    }
    const escolha = falta
      ? { trajetoria: lance.chute.trajetoria ?? "por_cima", curva: lance.chute.curva ?? 0 }
      : { cavadinha: Boolean(lance.chute?.cavadinha) };
    const curva = caminho(origem, destino, escolha);
    let fim = 1;
    if (lance.resultado === "barreira") {
      for (let u = 0; u <= 1; u += 0.01) {
        const p = curva.getPoint(u);
        if (Math.hypot(p.x - origem.x, p.z - origem.z) >= DIST_BARREIRA - 0.25) {
          fim = u;
          break;
        }
      }
    }
    const chegada = curva.getPoint(fim);
    if (lance.resultado === "barreira") chegada.y = Math.min(chegada.y, 1.9);
    const tangente = curva.getTangent(fim);
    const velocidade = (curva.getLength() * fim) / (msDeVoo(lance) / 1000);
    return { curva, fim, chegada, tangente, velocidade, origem };
  }

  /** Where the ball is `dt` seconds after it arrives, by outcome. */
  function bolaDepois(plano, resultado, dt) {
    const { chegada: c, tangente: v, velocidade } = plano;
    const p = new THREE.Vector3();
    const queda = (y0, vy) => {
      // Bounces on the grass, losing half its height each time.
      let y = y0 + vy * dt - 4.9 * dt * dt;
      if (y >= 0.11) return y;
      const tChao = (vy + Math.sqrt(vy * vy + 19.6 * Math.max(0, y0 - 0.11))) / 9.8;
      const v2 = Math.max(0, 9.8 * tChao - vy) * 0.45;
      const d2 = dt - tChao;
      return Math.max(0.11, 0.11 + v2 * d2 - 4.9 * d2 * d2);
    };
    if (resultado === "gol") {
      const alcance = Math.min(3, (GOL.fundo - 0.15) / Math.max(0.2, -v.z));
      const k = 1 - Math.exp(-7 * dt);
      p.copy(c).addScaledVector(v, alcance * k);
      p.y = Math.max(0.11, p.y - 4.9 * Math.max(0, dt - 0.25) ** 2);
      return p;
    }
    if (resultado === "fora") {
      p.copy(c).addScaledVector(v, velocidade * Math.min(dt, 0.9));
      p.y = Math.max(0.11, c.y + v.y * velocidade * Math.min(dt, 0.9) - 4.9 * dt * dt);
      return p;
    }
    // Rebounds: off the keeper, the frame or the wall, back towards the pitch.
    const lado = Math.sign(c.x || 0.5);
    const rebote = {
      defesa: [lado * 4.2, 3.2, 9], // off the glove at once: a save is a hit, not a drop
      trave: [c.y > GOL.altura - 0.1 ? lado * 0.6 : -lado * 2.4, c.y > GOL.altura - 0.1 ? 3.2 : 0.8, 8.5],
      barreira: [(Math.random() - 0.5) * 2, 2.6, 0],
    }[resultado];
    if (resultado === "barreira") {
      const volta = plano.origem.clone().sub(c).setY(0).normalize().multiplyScalar(4.5);
      rebote[0] += volta.x;
      rebote[2] = volta.z;
    }
    const k = Math.exp(-0.8 * dt);
    p.set(c.x + rebote[0] * dt * k, queda(c.y, rebote[1]), c.z + rebote[2] * dt * k);
    return p;
  }

  function sacudirRede(plano, resultado, dt) {
    const arr = rede.geometry.attributes.position.array;
    const base = rede.userData.base;
    const alvo = resultado === "gol" ? bolaDepois(plano, "gol", 0.5) : null;
    const amp = alvo && dt > 0.12 ? 0.55 * Math.exp(-3 * (dt - 0.12)) * Math.cos(9 * (dt - 0.12)) : 0;
    for (let i = 0; i < arr.length; i += 3) {
      if (!amp) {
        arr[i + 2] = base[i + 2];
        continue;
      }
      const d2 = (base[i] - alvo.x) ** 2 + (base[i + 1] - alvo.y) ** 2;
      arr[i + 2] = base[i + 2] - amp * Math.exp(-d2 / 1.1);
    }
    rede.geometry.attributes.position.needsUpdate = true;
  }

  function alvoDoGoleiro(lance, plano) {
    const lado = lance.defesa.lado;
    const s = lado === "esquerda" ? -1 : lado === "direita" ? 1 : 0;
    const alcance = lance.defesa.saida ? 3.1 : 2.4;
    if (lance.resultado === "defesa") {
      const c = plano.chegada.clone();
      c.x = prender(c.x, -alcance - 0.3, alcance + 0.3);
      return c;
    }
    if (s === 0) return new THREE.Vector3(0, 2.05, 0.45);
    const bolaDoLado = Math.sign(plano.chegada.x) === s;
    return new THREE.Vector3(s * alcance, bolaDoLado ? Math.min(Math.max(plano.chegada.y, 0.4), 2.1) : 1.0, 0.45);
  }

  // ---- the players' motion ----------------------------------------------------------------
  //
  // Both are pure functions of the kick's clock (no random, no frame dt), so both browsers in
  // a match draw the same frame. `calmo` (prefers-reduced-motion) keeps the motion but drops
  // the cartoon extras: squash and stretch, hops, overshoots and the hair lagging behind.

  /** Every key of `a` blended towards `b` by `w`. */
  const mistura = (a, b, w) => {
    const r = {};
    for (const k in a) r[k] = lerp(a[k], b[k] ?? a[k], w);
    return r;
  };

  // The leg's bones (montarJogador): hip to knee, knee to the boot's centre, the boot's centre
  // over its sole.
  const COXA = 0.42;
  const CANELA = 0.44;
  const SOLA = 0.045;
  const _pe = new THREE.Vector3();
  const arco = (x) => Math.acos(Math.min(1, Math.max(-1, x)));
  /**
   * Two-bone IK in the leg's plane: hip and knee bent so the boot sits at `pe` (world; y = 0 on
   * the grass). The knee only bends forward. Needs the player's matrices up to date.
   */
  function pisar(j, lado, pe) {
    const p = j.partes;
    const quadril = p[`perna${lado}`];
    const joelho = p[`joelho${lado}`];
    _pe.copy(pe);
    _pe.y += SOLA * j.grupo.scale.y;
    p.corpo.worldToLocal(_pe);
    const dy = _pe.y - quadril.position.y;
    const dz = _pe.z - quadril.position.z;
    const D = Math.max(0.05, Math.min(Math.hypot(dy, dz), COXA + CANELA - 1e-4));
    return {
      coxa: Math.atan2(-dz, -dy) - arco((COXA * COXA + D * D - CANELA * CANELA) / (2 * COXA * D)),
      joelho: Math.PI - arco((COXA * COXA + CANELA * CANELA - D * D) / (2 * COXA * CANELA)),
    };
  }

  // The run-up (dev, 2026-11-27): four steps whose feet stay where they land (the hip carries
  // the body over them, no skating), a longer last stride into the plant foot beside the ball.
  const PASSOS = [0.8, 1, 1, 1.15]; // relative lengths: right, left, right, left (the plant)
  const APOIO = 0.2; // m of the hip's travel each side of a planted foot while it bears weight
  // The run's distance over its time: a softer ease-in-out than emEntra, so the first stride is
  // not slow motion; still from 0 to 1.
  const corrida = (k) => lerp(k, emEntra(k), 0.5);

  /** The run's footprints, from where he stands to the plant (once per kick). */
  function planoCorrida(tl) {
    if (tl.plano) return tl.plano;
    const esc = batedor.grupo.scale.x;
    const S = tl.inicio.clone().setY(0);
    const P = tl.plantio.clone().setY(0);
    const u = P.clone().sub(S);
    const L = u.length();
    u.normalize();
    const direita = new THREE.Vector3(-tl.d.z, 0, tl.d.x); // his right, facing the goal
    const C = APOIO * esc;
    const pegada = (x, lado, lateral = 0.1) => S.clone().addScaledVector(u, x).addScaledVector(direita, (lado === "E" ? 1 : -1) * lateral * esc);
    const soma = PASSOS.reduce((a, b) => a + b, 0);
    const total = L + 0.08 * esc;
    let x = 0;
    const xs = PASSOS.map((w) => (x += (total * w) / soma));
    // Each foot: where it stands, from which point of the hip's travel it bears weight
    // (`chega`) and when it lifts (`sai`). The kicking foot (right, E) goes first and ends
    // resting a little behind, lightly on its toes, for the wind-up.
    const pes = {
      E: [
        { pos: pegada(0, "E"), chega: -Infinity, sai: 0 },
        { pos: pegada(xs[0], "E"), chega: xs[0] - C, sai: xs[0] + C },
        { pos: pegada(xs[2], "E"), chega: xs[2] - C, sai: xs[2] + C },
        { pos: pegada(L - 0.22 * esc, "E", 0.14), chega: L, sai: Infinity, leve: true },
      ],
      D: [
        { pos: pegada(0, "D"), chega: -Infinity, sai: C },
        { pos: pegada(xs[1], "D"), chega: xs[1] - C, sai: xs[1] + C },
        { pos: pegada(xs[3], "D"), chega: xs[3] - C, sai: Infinity },
      ],
    };
    tl.plano = { S, P, u, L, esc, pes };
    return tl.plano;
  }

  /** A foot at the hip's travel `h`: {pos, apoio: 0-1 into its stance or -1 in the air}. */
  function peEm(lista, h, esc) {
    for (let i = 0; i < lista.length; i++) {
      const a = lista[i];
      if (h < a.chega) {
        // Swinging from the previous print to this one, lifted in an arc.
        const b = lista[i - 1];
        const s = entre(h, b.sai, a.chega);
        const pos = b.pos.clone().lerp(a.pos, suave(s));
        pos.y = (a.leve ? 0.05 : 0.13) * esc * Math.sin(Math.PI * suave(s)); // eased: no snap of the knee off the grass
        return { pos, apoio: -1 };
      }
      if (h <= a.sai) {
        // The resting toe bears no weight; the plant foot settles to midstance and stays there.
        if (a.leve) return { pos: a.pos.clone(), apoio: -1 };
        const apoio = Number.isFinite(a.sai) ? (h - a.chega) / (a.sai - a.chega) : Math.min(0.5, (h - a.chega) / (2 * APOIO * esc));
        return { pos: a.pos.clone(), apoio };
      }
    }
    return { pos: lista.at(-1).pos.clone(), apoio: 0.5 };
  }

  /** The run's pose at the hip's travel `h` (m): where the hip and both feet are, and the body. */
  function corridaEm(pl, h) {
    const { S, u, L, esc, pes } = pl;
    const E = peEm(pes.E, h, esc);
    const D = peEm(pes.D, h, esc);
    // Lowest over the middle of a stance, highest in the air between steps.
    const desce = Math.max(E.apoio >= 0 ? Math.sin(Math.PI * E.apoio) : 0, D.apoio >= 0 ? Math.sin(Math.PI * D.apoio) : 0);
    const entra = suave(h / (0.35 * esc)); // from standing into the run
    const freia = suave(entre(h, L - 0.6 * esc, L)); // the last stride, slowing into the plant
    const quadril = S.clone().addScaledVector(u, h);
    quadril.y = batedor.quadril - esc * entra * (0.05 + 0.025 * desce);
    // Arms against the legs: each one back while its leg is forward.
    const frente = (pe) => pe.pos.clone().sub(quadril).dot(u) / esc;
    return {
      quadril,
      pes: { E: E.pos, D: D.pos },
      corpo: {
        inclina: entra * (0.2 - 0.14 * freia),
        rola: 0.04 * entra * ((E.apoio >= 0 ? -Math.sin(Math.PI * E.apoio) : 0) + (D.apoio >= 0 ? Math.sin(Math.PI * D.apoio) : 0)),
        bEx: entra * prender(1.5 * frente(E), -0.8, 0.8),
        bDx: entra * prender(1.5 * frente(D), -0.8, 0.8),
        bEz: -0.12,
        bDz: 0.12,
        cot: -0.25 - 0.9 * entra,
        escala: 1,
        avanca: 0,
        baixa: 0,
      },
    };
  }

  // The kicker's body over the kick (ease: each pose blended into the next, never a snap).
  const PARADINHA = { inclina: 0.06, rola: 0, bEx: 0.15, bDx: 0.15, bEz: -0.15, bDz: 0.15, cot: -0.45, escala: 1, avanca: 0, baixa: 0.03 };
  // The wind-up: leaning back and over the plant foot, the free arm wide, the kicking leg cocked.
  const ARMADO = { inclina: -0.28, rola: -0.13, bEx: 0.75, bDx: -0.45, bEz: -0.6, bDz: 1.3, cot: -0.35, escala: 0.95, avanca: -0.06, baixa: 0.07, coxa: 1.0, joelho: 1.95 };
  // The strike, through the ball: over it, the arms swapped, stretched long.
  const GOLPE = { inclina: 0.16, rola: -0.06, bEx: -0.65, bDx: 0.1, bEz: -0.35, bDz: 1.0, cot: -0.4, escala: 1.07, avanca: 0.12, baixa: 0.04, coxa: -1.35, joelho: 0.05 };
  // After: the follow-through lands a step ahead, upright, arms down.
  const DEPOIS_CHUTE = { inclina: 0.06, rola: 0, bEx: 0.1, bDx: 0.1, bEz: -0.18, bDz: 0.18, cot: -0.4, escala: 1, avanca: 0.42, baixa: 0.02 };

  function animarBatedor(t, tl) {
    const b = batedor;
    const p = b.partes;
    const { lento, d } = tl;
    const pl = planoCorrida(tl);
    const { u, L, esc } = pl;
    const ef = calmo ? 0 : 1;
    descansar(b);
    const tAnt = tl.t0 + tl.antecipa;
    const tGolpe = tl.lance ? tl.tGolpe : Infinity;
    // The wind-up's start, kept once it began: a late result may pull tl.tArma earlier, and that
    // must not jump the pose or cut the wind-up short.
    if (tl.tArmaFixo === undefined && t >= tl.tArma) tl.tArmaFixo = Math.max(tl.tArma, tl.tVisto ?? tl.tArma);
    tl.tVisto = t;

    // The run (and before it, a rock back on the spot to get going), then the paradinha.
    const r = corridaEm(pl, L * corrida(entre(t, tAnt, tl.tChute)));
    let c = r.corpo;
    const pes = r.pes;
    const pos = r.quadril;
    if (t < tAnt) {
      const m = Math.sin(Math.PI * suave(entre(t, tl.t0, tAnt)));
      pos.addScaledVector(u, -0.07 * esc * m);
      c = { ...c, inclina: -0.15 * m, baixa: 0.04 * m, bEx: 0.5 * m, bDx: 0.5 * m };
    }
    const fixo = (t - tl.t0) / lento; // ms since the kick began, for the idle sway
    if (t > tl.tChute) {
      const parado = { ...PARADINHA, rola: 0.04 * Math.sin((t - tl.tChute) / lento / 110) };
      c = mistura(c, parado, suave(entre(t, tl.tChute, tl.tChute + 260 * lento)));
    }
    // Facing the goal the whole way (dev, 2026-11-27: no turn on the last stride); the run comes
    // in on the slight diagonal from where he stands.
    const yaw = Math.atan2(d.x, d.z);
    const tArma = tl.tArmaFixo ?? Infinity;
    const golpe0 = tGolpe - 50 * lento;
    // (no wind-up yet: entre() over an infinite window is NaN, which hid the head on the run)
    const wArma = Number.isFinite(tArma) ? suave(entre(Math.min(t, golpe0), tArma, tArma + 200 * lento)) : 0;
    let perna = null; // the kicking leg's own pose, over the IK one: {coxa, joelho, w}
    if (wArma > 0) {
      const armado = { ...ARMADO, inclina: ARMADO.inclina + Math.sin(fixo / 35) * 0.012 };
      c = mistura(c, armado, wArma);
      perna = { coxa: ARMADO.coxa, joelho: ARMADO.joelho, w: wArma };
    }
    let pulo = null;
    if (t >= golpe0) {
      // The strike, at full speed through the ball; the knee snaps straight a beat after the
      // thigh (the whip), just before the contact at tGolpe.
      const s = entre(t, golpe0, tGolpe + 70 * lento);
      const sj = suave(entre(t, golpe0 + 10 * lento, tGolpe + 25 * lento));
      c = mistura(c, GOLPE, s);
      perna = { coxa: lerp(ARMADO.coxa * wArma, GOLPE.coxa, s), joelho: lerp(ARMADO.joelho * wArma, GOLPE.joelho, sj), w: 1 };
      const f = entre(t, tGolpe + 70 * lento, tGolpe + 650 * lento);
      if (f > 0) {
        // Follow-through: the leg rises on past the ball, comes down a step ahead; the body
        // carries on with a skip on the standing foot.
        c = mistura(c, DEPOIS_CHUTE, saiRapido(f));
        c.escala = lerp(GOLPE.escala, 1, saiRapido(entre(f, 0, 0.35)));
        perna.coxa = f < 0.15 ? lerp(GOLPE.coxa, -1.6, saiRapido(f / 0.15)) : lerp(-1.6, -0.5, suave((f - 0.15) / 0.35));
        perna.joelho = lerp(GOLPE.joelho, 0.35, suave(entre(f, 0.1, 0.4)));
        perna.w = 1 - suave(entre(f, 0.3, 0.62));
        const ahead = pes.D.clone().addScaledVector(d, 0.55 * esc).addScaledVector(new THREE.Vector3(-d.z, 0, d.x), 0.2 * esc);
        ahead.y = 0.08 * esc * (1 - suave(entre(f, 0.3, 0.6)));
        pes.E = ahead;
        const hf = entre(f, 0.08, 0.42);
        pulo = ef * 0.06 * esc * Math.sin(Math.PI * hf);
        pes.D.addScaledVector(d, 0.22 * esc * suave(hf));
        pes.D.y = pulo;
        // landing the skip: a small squash
        c.escala -= ef * 0.03 * Math.sin(Math.PI * entre(f, 0.38, 0.6));
      }
    }
    if (calmo) c.escala = 1;

    pos.addScaledVector(d, c.avanca * esc);
    pos.y -= c.baixa * esc;
    if (pulo) pos.y += pulo;
    b.grupo.position.copy(pos);
    b.grupo.rotation.set(0, yaw, 0);
    p.corpo.rotation.set(c.inclina, 0, c.rola);
    p.corpo.scale.set(1 / Math.sqrt(c.escala), c.escala, 1 / Math.sqrt(c.escala));
    b.grupo.updateMatrixWorld(true);
    for (const lado of ["E", "D"]) {
      const ik = pisar(b, lado, pes[lado]);
      p[`perna${lado}`].rotation.x = ik.coxa;
      p[`joelho${lado}`].rotation.x = ik.joelho;
    }
    if (perna) {
      p.pernaE.rotation.x = lerp(p.pernaE.rotation.x, perna.coxa, perna.w);
      p.joelhoE.rotation.x = lerp(p.joelhoE.rotation.x, perna.joelho, perna.w);
    }
    p.bracoE.rotation.set(c.bEx, 0, c.bEz);
    p.bracoD.rotation.set(c.bDx, 0, c.bDz);
    p.cotoveloE.rotation.x = p.cotoveloD.rotation.x = c.cot;
    // The head stays on the ball through the strike; the hair bobs a beat behind the body.
    const olhaBola = t >= tGolpe ? 1 - suave(entre(t, tGolpe + 200 * lento, tGolpe + 600 * lento)) : 1;
    p.cabeca.rotation.x = 0.28 * wArma * olhaBola;
    if (ef) {
      const atras = corridaEm(pl, Math.max(0, L * corrida(entre(t - 45 * lento, tAnt, tl.tChute))));
      balancarCabelo(b, (atras.quadril.y - r.quadril.y) / esc);
    }
  }

  /** The hair lagging the head: `dy` (m) how far the body just went up (+) or down. */
  function balancarCabelo(j, dy) {
    const { calota, extra } = j.cabelo;
    const v = prender(dy * 6, -0.12, 0.12);
    calota.rotation.x = -v * 0.6;
    extra.rotation.x = -v * 1.6;
  }

  /** The keeper's ready stance with the split step: a hop as the kicker winds up, landing low. */
  function goleiroPronto(g, t, tl, H0) {
    const p = g.partes;
    const { lento } = tl;
    const ef = calmo ? 0 : 1;
    const tA = tl.tArmaFixo ?? tl.tArma;
    const sp = entre(t, tA - 60 * lento, tA + 150 * lento);
    const agacha = suave(entre(t, tA + 60 * lento, tA + 220 * lento));
    const rel = (t - tl.t0) / lento;
    const s = Math.sin(rel / 140) * (1 - agacha);
    prontoGoleiro(g, s);
    const estende = ef * Math.sin(Math.PI * sp);
    p.pernaE.rotation.x = p.pernaD.rotation.x = -0.35 - 0.2 * agacha + 0.2 * estende;
    p.joelhoE.rotation.x = p.joelhoD.rotation.x = 0.6 + 0.35 * agacha - 0.35 * estende;
    p.corpo.rotation.x = 0.15 + 0.12 * agacha;
    p.bracoE.rotation.z -= 0.15 * agacha;
    p.bracoD.rotation.z += 0.15 * agacha;
    g.grupo.position.copy(H0);
    g.grupo.position.y += -Math.abs(s) * 0.025 - 0.06 * agacha + 0.07 * estende;
    g.grupo.position.x += Math.sin(rel / 260) * 0.04 * (1 - agacha);
    return agacha;
  }

  function animarGoleiro(t, tl) {
    const g = goleiro;
    const p = g.partes;
    const { lento } = tl;
    const ef = calmo ? 0 : 1;
    const H0 = new THREE.Vector3(0, GOLEIRO_QUADRIL, 0.35);
    // The exit: a step off the line, from the local press or from the result.
    const tSaida = tl.saidaLocal ?? (tl.lance?.defesa?.saida ? tl.tGolpe - 220 * lento : null);
    const passo = tSaida != null ? suave(entre(t, tSaida, tSaida + 200 * lento)) * 0.6 : 0;
    H0.z += passo;
    const tG = tl.tGolpe;
    if (!tl.lance || t < tG - 40 * lento) {
      goleiroPronto(g, t, tl, H0);
      return;
    }
    const m = tl.mergulho;
    t = relogio(t, m); // held still for a save's beat
    // The stance keeps going (sway and all) until he leaves the ground, then the dive starts from it.
    const agacha = goleiroPronto(g, Math.min(t, m.decola), tl, H0);
    const H = g.grupo.position.clone();
    const T = tl.alvoGoleiro;
    const lado = tl.lance.defesa.lado;
    const sx = lado === "esquerda" ? -1 : lado === "direita" ? 1 : 0;
    // The load (a dip and a lean to the side) until takeoff, the flight to full stretch as the
    // ball arrives (mano-mergulho.js), the fall, the landing.
    const kc = suave(entre(t, tG - 40 * lento, m.decola));
    const kd = entre(t, m.decola, m.toque);
    const k = suave(kd);
    if (estado.papel === "goleiro") {
      estado.seguir = { k, T };
      posicionarCamera();
    }
    const pe = new THREE.Vector3(H.x, 0.35, H.z);
    const dir = T.clone().sub(pe);
    dir.z = 0;
    dir.y = Math.max(dir.y, 0.15); // never head-first into the grass
    dir.normalize();
    const fica = Math.abs(dir.x) < 0.35;
    const lider = sx === 0 ? 0 : Math.sign(dir.x); // the side he flies to, -1 = his right (E)
    const alto = prender((T.y - 0.7) / 1.2, 0, 1);
    const QA = T.clone().addScaledVector(dir, -1.15);
    QA.y = Math.max(0.42, QA.y);
    QA.z = T.z;
    const theta = Math.atan2(-dir.x, dir.y);
    const virado = Math.atan2(estado.bolaEm.x, estado.bolaEm.z) * 0.6; // stance facing the ball
    const H1 = H.clone();
    H1.y -= 0.13 * kc; // the load, deep enough to read: down and onto the side he'll go
    H1.x += lider * 0.2 * kc;
    // A gravity arc: the peak is the touch, then straight down, onto his side (or his feet,
    // jumping in the middle), and the landing.
    const yChao = fica ? H1.y : 0.3;
    const chao = chegaAoChao(m, H1.y, QA.y, yChao);
    const q = fica ? 0 : suave(entre(t, m.toque, chao));
    const pouso = entre(t, chao, chao + 270 * lento);
    const queda = -lider * 1.42; // lying on his side, facing the pitch
    g.grupo.rotation.set(0, virado * (1 - k), lerp(lerp(0, 0.15 * -lider, kc), theta, k) * (1 - q) + q * queda);
    // Sideways at a steady speed, as thrown, and carried past the touch, dying out.
    const v = (QA.x - H1.x) / ((m.toque - m.decola) / lento); // m/ms
    const tau = 120;
    const deriva = Math.sign(v) * Math.min(Math.abs(v) * tau, 0.45) * (1 - Math.exp(-Math.max(0, t - m.toque) / lento / tau));
    g.grupo.position.set(
      lerp(H1.x, QA.x, kd) + deriva,
      alturaNoVoo(t, m, H1.y, QA.y, yChao) + ef * 0.035 * Math.sin(Math.PI * pouso) * (1 - fica),
      lerp(H1.z, QA.z, k),
    );
    descansar(g);
    // Squash and stretch: long in the air, squashed against the grass as he lands (his body's
    // x is the vertical when lying on his side); a jump in the middle lands on his feet.
    let estica = 1 + ef * (fica ? 0.08 : 0.14) * Math.sin(Math.PI * kd);
    let achata = 1;
    if (fica) estica -= ef * 0.08 * Math.sin(Math.PI * Math.min(1, pouso * 1.4));
    else achata = 1 - ef * 0.13 * Math.sin(Math.PI * Math.min(1, pouso * 2.2));
    p.corpo.scale.set(achata / Math.sqrt(estica), estica * (2 - achata) ** 0.5, 1 / Math.sqrt(estica));
    // Jumping in the middle, the stretched legs must not sink into the grass.
    if (fica) g.grupo.position.y += (estica - 1) * GOLEIRO_QUADRIL;

    // Arms: reaching for the ball from the first moment (they lead the body). The near arm goes
    // up the side, the far one across the face, both ending past the head towards the ball.
    const a = suave(entre(t, m.decola - 150 * lento, m.toque - 100 * lento));
    for (const [ombro, cot, fora] of [[p.bracoE, p.cotoveloE, -1], [p.bracoD, p.cotoveloD, 1]]) {
      let alvo;
      if (fica) alvo = alto > 0.35 ? { x: -0.25, z: fora * 2.75, c: -0.1 } : { x: -1.35, z: fora * 0.35, c: -0.3 };
      else if (fora === lider) alvo = { x: -0.25, z: fora * (Math.PI - 0.32), c: -0.04 };
      else alvo = { x: -2.75, z: lider * 0.28, c: -0.22 };
      ombro.rotation.set(lerp(-0.3, alvo.x, a), 0, lerp(fora * (0.9 + 0.15 * agacha), alvo.z, a));
      cot.rotation.x = lerp(-0.5, alvo.c, a);
    }
    // Legs: the near one pushed straight, the far one tucked (higher for a high ball); on a jump
    // in the middle both tuck; lying on the grass they relax.
    for (const [perna, joelho, fora] of [[p.pernaE, p.joelhoE, -1], [p.pernaD, p.joelhoD, 1]]) {
      let alvo;
      if (fica) alvo = { x: -0.45, z: fora * 0.15, j: 0.6 };
      else if (fora === lider) alvo = { x: 0.25, z: fora * 0.12, j: 0.08 };
      else alvo = { x: lerp(-0.2, -0.7, alto), z: fora * 0.05, j: lerp(0.55, 1.1, alto) };
      const solto = { x: 0.1, z: fora * 0.1, j: 0.35 };
      const x0 = -0.35 - 0.2 * agacha;
      const j0 = 0.6 + 0.35 * agacha;
      perna.rotation.set(lerp(lerp(x0, alvo.x, k), solto.x, q), 0, lerp(lerp(fora * 0.25, alvo.z, k), solto.z, q));
      joelho.rotation.x = lerp(lerp(j0, alvo.j, k), solto.j, q);
    }
    p.corpo.rotation.set((0.15 + 0.12 * agacha) * (1 - k), 0, 0);
    // The head keeps his eyes nearer level, a beat behind the dive (and the hair a beat more).
    const atras = ef ? suave(entre(t - 60 * lento, m.decola, m.toque)) - k : 0;
    p.cabeca.rotation.z = -0.3 * (theta * k * (1 - q) + q * queda) - (fica ? 0 : 0.5 * theta * atras);
    if (ef) {
      const { calota, extra } = g.cabelo;
      calota.rotation.z = -theta * atras * 0.5;
      extra.rotation.z = -theta * atras * 1.2;
    }
  }

  /** Where the glove nearer the ball is at the touch, for the ball to meet it on a save. */
  function luvaNoToque(tl) {
    // The stance keeps the facing it was given, so put it back; the next frame poses the rest.
    const facing = goleiro.grupo.rotation.clone();
    animarGoleiro(tl.mergulho.toque, tl);
    goleiro.grupo.updateMatrixWorld(true);
    const [e, d] = [goleiro.partes.cotoveloE, goleiro.partes.cotoveloD].map((c) => c.children[1].getWorldPosition(new THREE.Vector3()));
    goleiro.grupo.rotation.copy(facing);
    return e.distanceTo(tl.voo.chegada) < d.distanceTo(tl.voo.chegada) ? e : d;
  }

  function animarBola(t, tl) {
    const { lento } = tl;
    if (!tl.lance || t < tl.tGolpe) {
      bola.position.copy(estado.bolaEm);
      bola.quaternion.identity();
      bola.scale.set(1, 1, 1);
      estouroChute.visible = estouroGol.visible = false;
      estado.tremor = 0;
      return;
    }
    const voo = tl.voo;
    const fimVoo = tl.tGolpe + msDeVoo(tl.lance) * voo.fim * tl.lento;
    // The flash at the strike: paper lines out of the ball, a blink long.
    const kf = entre(t, tl.tGolpe, tl.tGolpe + 170 * lento);
    estouroChute.visible = kf < 1;
    if (kf < 1) {
      estouroChute.position.copy(estado.bolaEm);
      estouroChute.quaternion.copy(camera.quaternion);
      estouroChute.scale.setScalar(0.22 + 0.3 * kf);
      estouroChute.material.opacity = 1 - kf * kf;
    }
    // The ball squashes on the boot for a moment, then flies stretched along its path, the
    // stretch easing as it slows; the flight itself still lands at fimVoo.
    const tSai = tl.tGolpe + Math.min(55 * lento, (fimVoo - tl.tGolpe) * 0.15);
    if (t < tSai) {
      bola.position.copy(estado.bolaEm);
      bola.position.y -= 0.035;
      bola.quaternion.identity();
      bola.scale.set(1.35, 0.68, 1.35);
    } else if (t <= fimVoo) {
      const k = entre(t, tSai, fimVoo);
      const u = k * voo.fim;
      bola.position.copy(voo.curva.getPoint(u));
      // A save: the last stretch bends into the glove (a hand's breadth, not a swerve).
      if (tl.contato) bola.position.addScaledVector(tl.contato.clone().sub(voo.chegada), suave(entre(k, 0.55, 1)));
      bola.quaternion.setFromUnitVectors(EIXO_Z, voo.curva.getTangent(u));
      const e = 1.08 + (tl.lance.chute?.cavadinha ? 0.2 : 0.5) * Math.exp(-4 * k);
      bola.scale.set(1 / Math.sqrt(e), 1 / Math.sqrt(e), e);
      bolaMalha.rotation.x -= 0.5;
      bolaMalha.rotation.y += (lance_curva(tl.lance) || 0.1) * 0.4;
    } else {
      // A save holds the ball in the glove for a beat (the keeper's clock), then it bounces off.
      const dt = Math.max(0, relogio(t, tl.mergulho) - fimVoo) / 1000 / tl.lento;
      bola.quaternion.identity();
      bola.scale.set(1, 1, 1);
      bola.position.copy(bolaDepois(tl.contato ? { ...voo, chegada: tl.contato } : voo, tl.lance.resultado, dt));
      if (dt > 0) bolaMalha.rotation.x -= 0.2 * Math.exp(-dt);
      sacudirRede(voo, tl.lance.resultado, dt);
      if (tl.lance.resultado === "gol") {
        // The goal: lamp lines burst where the ball hits the net, and the picture shakes.
        const kg = entre(dt, 0.1, 0.65);
        estouroGol.visible = kg > 0 && kg < 1;
        if (estouroGol.visible) {
          const dentro = estado.papel === "goleiro"; // the camera is in the net: the burst at the line
          tl.pontoGol ??= dentro ? voo.chegada.clone() : bolaDepois(voo, "gol", 0.5);
          estouroGol.position.copy(tl.pontoGol);
          estouroGol.quaternion.copy(camera.quaternion);
          estouroGol.scale.setScalar((0.35 + 0.95 * saiRapido(kg)) * (dentro ? 0.55 : 1));
          estouroGol.material.opacity = 1 - kg * kg;
        }
        estado.tremor = dt > 0.1 && dt < 0.45 ? 0.1 * ((0.45 - dt) / 0.35) : 0;
      }
    }
    if (!tl.letreiro && !tl.semLetreiro && t >= fimVoo + 80 * tl.lento) {
      tl.letreiro = true;
      letreiro(letreiroDoLance(tl.lance));
    }
  }
  const lance_curva = (lance) => lance?.chute?.curva ?? 0;

  function sairDoReplay() {
    estado.replay = null;
    el.classList.remove("mn-em-replay");
    posicionarCamera();
  }

  function rodarCobranca({ chute_em, lance, lento = 1, replay = false }) {
    cobrancaAtual?.parar();
    if (!replay) estado.replayAte = null; // the next kick's start comes with this kick's result
    posicionarJogadores();
    letreiro("");
    estado.seguir = null;
    posicionarCamera();
    const d = direcaoAoGol();
    const direita = new THREE.Vector3(-d.z, 0, d.x);
    const tl = {
      t0: performance.now(),
      // A late start (or clock skew) still gets a short run-up, never a kick from 2 m away.
      tChute: Math.max(chute_em, performance.now() + 600 * lento),
      tGolpe: Infinity,
      // The cartoon anticipation before the run, and the wind-up held at the ball until the
      // result arrives (the window closes at chute_em + JANELA).
      antecipa: 0,
      tArma: Infinity,
      lance: null,
      lento,
      d,
      inicio: batedor.grupo.position.clone(),
      // the hip at the plant: the kicking (right) foot meets the ball, the other beside it
      plantio: estado.bolaEm.clone().addScaledVector(d, -0.14).addScaledVector(direita, -0.1),
      saidaLocal: null,
      letreiro: false,
    };
    tl.antecipa = Math.min(320 * lento, (tl.tChute - tl.t0) * 0.3);
    tl.tArma = Math.max(tl.tChute, chute_em + (JANELA - 230) * lento);
    let parado = false;
    let resolver;
    const pronto = new Promise((r) => (resolver = r));
    let relogio = null;
    const fechar = () => {
      if (parado) return;
      aplicar(tl.fim + 1); // land the final frame even if rAF never ran
      parar();
      resolver();
    };
    const aplicar = (t) => {
      if (!replay) planejarReplay();
      // The goal's replay: the same pure frames, on a slower clock, from TV's camera.
      const r = relogioReplay(tl.replay, t);
      if (r != null) {
        const k = (r - tl.replay.de) / (tl.replay.ate - tl.replay.de);
        if ((tl.replay.ate - r) * tl.replay.fator < FIM_REPLAY) fecharCortina();
        estado.replay = cameraReplay(tl.voo.chegada.x, k);
        el.classList.add("mn-em-replay");
        estado.zoom = 1;
        animarBatedor(r, tl);
        animarGoleiro(r, tl);
        animarBola(r, tl);
        estado.tremor = 0;
        posicionarCamera();
        return;
      }
      if (estado.replay) {
        // Behind the closed curtain: the live picture without the sign, for the next kick.
        sairDoReplay();
        fecharCortina();
        letreiro("");
        tl.semLetreiro = true;
      }
      animarBatedor(t, tl);
      animarGoleiro(t, tl);
      animarBola(t, tl);
      const fimVoo = tl.lance ? tl.tGolpe + msDeVoo(tl.lance) * tl.voo.fim * tl.lento : Infinity;
      estado.zoom = calmo || replay || estado.papel !== "batedor" ? 1 : zoomDoChute(t, { tGolpe: tl.tGolpe, fimVoo, lento: tl.lento });
    };
    // Once the lance and the next kick's start are both known: a goal gets its replay, the
    // kick's end pushed past it.
    const planejarReplay = () => {
      if (tl.replay !== undefined || !tl.lance || estado.replayAte == null) return;
      const fimVoo = tl.tGolpe + msDeVoo(tl.lance) * tl.voo.fim * tl.lento;
      tl.replay = tl.lance.resultado === "gol" ? planoReplay({ tGolpe: tl.tGolpe, fimVoo, ate: estado.replayAte }) : null;
      if (!tl.replay) return;
      tl.fim = Math.max(tl.fim, tl.replay.inicio + (tl.replay.ate - tl.replay.de) * tl.replay.fator + 50);
      clearTimeout(relogio);
      relogio = setTimeout(fechar, tl.fim - performance.now() + 20);
    };
    function parar() {
      parado = true;
      if (estado.replay) sairDoReplay();
      estado.zoom = 1;
      clearTimeout(relogio);
      for (const f of soltar) f();
      if (estado.animacao === aplicar) estado.animacao = aplicarFinal;
      if (cobrancaAtual === controle) cobrancaAtual = null;
    }
    const aplicarFinal = () => {}; // the scene keeps the last frame until the next kick
    const receber = (l) => {
      if (parado) return;
      // Plan everything first: a malformed lance must not leave a half-set timeline.
      const voo = planejarVoo(l);
      const alvoGoleiro = alvoDoGoleiro(l, voo);
      tl.voo = voo;
      tl.alvoGoleiro = alvoGoleiro;
      tl.lance = l;
      // A result that comes late still gets the whole swing (50 ms) before the ball goes.
      tl.tGolpe = Math.max(chute_em + JANELA * lento, tl.tChute, performance.now() + 50 * lento);
      const lado = l.defesa?.lado ?? "fica";
      tl.mergulho = planoMergulho({
        tGolpe: tl.tGolpe,
        chegada: tl.tGolpe + msDeVoo(l) * voo.fim * lento,
        lento,
        cedo: Boolean(l.chute?.cavadinha) && lado !== "fica" && l.resultado !== "defesa",
        defesa: l.resultado === "defesa",
      });
      tl.contato = l.resultado === "defesa" ? luvaNoToque(tl) : null;
      // A late result never brings the wind-up into the run, at most its last steps.
      tl.tArma = Math.max(tl.t0 + tl.antecipa, tl.tChute - 120 * lento, Math.min(tl.tArma, tl.tGolpe - 230 * lento));
      tl.fim = tl.tGolpe + (msDeVoo(l) * tl.voo.fim + DEPOIS) * lento;
      ultimo = { lance: l, modo: estado.modo, falta: estado.falta ? { ...estado.falta } : null };
      relogio = setTimeout(fechar, tl.fim - performance.now() + 20);
    };
    // The keeper's exit: space, Enter or a tap on the scene, once, from the run-up to the end
    // of the flight.
    const soltar = [];
    if (!replay && estado.papel === "goleiro") {
      const sair = (ev) => {
        if (ev.type === "keydown") {
          if (!["Space", "Enter", "NumpadEnter"].includes(ev.code)) return;
          ev.preventDefault(); // a focused button must not fire, nor fullscreen close
          if (ev.repeat) return;
        }
        const agora = performance.now();
        const fimVoo = tl.lance ? tl.tGolpe + msDeVoo(tl.lance) * tl.voo.fim : Infinity;
        if (tl.saidaLocal != null || agora > fimVoo) return;
        ev.preventDefault?.();
        tl.saidaLocal = agora;
        for (const cb of ouvintesSaida) cb({ ms: Math.round(agora - chute_em) });
      };
      window.addEventListener("keydown", sair);
      canvas.addEventListener("pointerdown", sair);
      soltar.push(() => window.removeEventListener("keydown", sair), () => canvas.removeEventListener("pointerdown", sair));
    }
    estado.animacao = aplicar;
    const controle = { parar: () => (parar(), resolver()) };
    cobrancaAtual = controle;
    // A lost lance (connection closed, W.O.) or a malformed one ends the kick where it is.
    Promise.resolve(lance)
      .then(receber)
      .catch((erro) => {
        console.error("mano: cobrança sem lance", erro);
        controle.parar();
      });
    return pronto;
  }

  /**
   * Run a kick: run-up until `chute_em` (performance.now() clock), strike when `lance` is
   * known (an object, or a Promise of one, as the server sends it at window close).
   * lance: {chute, defesa: {lado, saida}, barreira, onde: [x, y], resultado}.
   */
  function cobrar({ chute_em, lance }) {
    return rodarCobranca({ chute_em, lance });
  }

  /** The last kick again, slower, on the current camera. */
  function replay() {
    if (!ultimo) return Promise.resolve();
    estado.modo = ultimo.modo;
    estado.falta = ultimo.modo === "faltas" && ultimo.falta ? { ...ultimo.falta } : null;
    arrumar();
    const lento = 1.8;
    return rodarCobranca({ chute_em: performance.now() + 700 * lento, lance: ultimo.lance, lento, replay: true });
  }

  /** Back to the set position, sign and controls cleared. */
  function reiniciar() {
    pedidoAtual?.();
    // Mid-replay (a late result): dark at once, then the same fade in as after a whole one.
    if (estado.replay) {
      cortina.classList.add("fechada", "ja");
      void cortina.offsetWidth;
      cortina.classList.remove("ja");
    }
    cobrancaAtual?.parar();
    if (cortina.classList.contains("fechada")) requestAnimationFrame(abrirCortina);
    acabarFesta();
    estado.animacao = null;
    letreiro("");
    arrumar();
  }

  arrumar();
  ajustar();
  requestAnimationFrame(quadro);

  /** Dress the two players: {batedor: {time, uniforme, visual}, goleiro: {...}}. `visual` is
   * the look from mano-visual.js (skin, hair, number...), the same in both browsers; an unknown
   * team keeps the scene's own neutral kits. */
  let vestidos = "";
  function vestir({ batedor: b = null, goleiro: g = null } = {}) {
    const chave = JSON.stringify([b, g]);
    if (chave === vestidos) return;
    vestidos = chave;
    for (const [j, dados, papelDele] of [[batedor, b, "batedor"], [goleiro, g, "goleiro"]]) {
      const v = dados?.visual ?? null;
      aplicarVisual(j, v);
      const kit = uniforme(dados ?? {}, papelDele);
      if (kit) vestirJogador(j, kit, v?.numero ?? (papelDele === "goleiro" ? 1 : null));
    }
    // A new look can change the kicker's height: his feet back on the grass (the keeper's
    // height is his stance's, set by posicionarJogadores and his animation).
    if (!cobrancaAtual) batedor.grupo.position.y = batedor.quadril;
  }

  /**
   * The match is over: the winners lift the cup (mano-festa.js) and the board reads "<TEAM>
   * CAMPEÃO". {time, uniforme, nome, semente: "room:match", goleiro: the keeper's look seed}.
   * Holds at the end; reiniciar() (the rematch) clears it.
   */
  function festejar(dados) {
    abrirCortina();
    pedidoAtual?.();
    cobrancaAtual?.parar();
    dica("");
    barraEl.hidden = true;
    estado.tremor = 0;
    for (const o of [batedor.grupo, goleiro.grupo, bola, barreiraGrupo, estouroChute, estouroGol, mira, previa]) o.visible = false;
    festa.comecar(dados);
    estado.animacao = festa.aplicar;
    el.classList.add("mn-festa"); // the board's line goes down, under the cup
    letreiro(tituloCampeao(dados.nome));
  }
  function acabarFesta() {
    if (!festa.ativa) return;
    festa.parar();
    el.classList.remove("mn-festa");
    for (const o of [batedor.grupo, goleiro.grupo, bola, barreiraGrupo]) o.visible = true;
  }

  const api = {
    vestir,
    festejar,
    get papel() {
      return estado.papel;
    },
    get modo() {
      return estado.modo;
    },
    /**
     * When the next kick's phase begins (page clock): a goal is shown again, slower, before it
     * (mano-camera.js). Sent with the result's state; null or never sent, no replay.
     */
    replayAte(ate) {
      estado.replayAte = ate;
    },
    trocarPapel(novo) {
      estado.papel = novo;
      el.dataset.papel = novo;
      posicionarCamera();
    },
    trocarModo(novo) {
      estado.modo = novo;
      if (novo === "penaltis") estado.falta = null;
      arrumar();
    },
    /** Place a free kick: `nome` from POSICOES, barrier `{n, x}` (contract) or null. */
    posicionarFalta({ nome = "meia_lua", barreira = null } = {}) {
      const p = POSICOES[nome] ?? POSICOES.meia_lua;
      estado.modo = "faltas";
      estado.falta = { nome, x: p.x, z: p.z, barreira };
      arrumar();
    },
    pedirChute,
    pedirDefesa,
    pedirBarreira,
    cobrar,
    replay,
    reiniciar,
    placar,
    letreiro,
    /** A line of lamps under the board (waiting for the other, whose turn it is); "" clears. */
    dica,
    /** cb({ms}) once per kick when the keeper presses space / taps, ms from chute_em. */
    onSaida(cb) {
      ouvintesSaida.add(cb);
      return () => ouvintesSaida.delete(cb);
    },
    destruir() {
      pedidoAtual?.();
      cobrancaAtual?.parar();
      festa.parar();
      if (emTelaCheia()) document.exitFullscreen().catch(() => {});
      cena.traverse((o) => {
        o.geometry?.dispose();
        for (const m of [].concat(o.material ?? [])) {
          m.map?.dispose();
          m.dispose();
        }
      });
      renderer.forceContextLoss();
      estado.destruida = true;
      observador.disconnect();
      document.removeEventListener("fullscreenchange", aoTelaCheia);
      renderer.dispose();
      el.innerHTML = "";
    },
    // internals for the later slices of this file
    _interno: { mira, previa, celulas, THREE, el, hud, cena, camera, renderer, estado, batedor, goleiro, bola, rede, barreiraHomens, montarBarreira, posicionarJogadores, posicionarCamera, arrumar },
  };
  el.dataset.papel = papel;
  return api;
}
