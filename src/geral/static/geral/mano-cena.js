// Mano a Mano: the penalty / free-kick scene in Three.js (vendored, pinned 0.187.0).
// Low-poly in the Geral palette (lamps on black, concrete, paper, grass), rounded players with soft
// shading and cartoon timing (anticipation, squash and stretch, bursts) on the kick.
// The scoreboard and the buttons are HTML over the canvas, never 3D text.
//
// World: metres. Goal line on z = 0, the mouth from x = -3.66 to 3.66, crossbar at 2.44;
// the pitch runs towards +z. Contract coordinates (0-1000) are the goal as the kicker sees
// it: x = 0 is the kicker's left (world -x), y = 0 the ground, y = 1000 the crossbar.
import * as THREE from "../vendor/three/three.module.js";
import { animarBatedor as moverBatedor, animarGoleiro as moverGoleiro, entre, lerp, prender, prontoGoleiro, saiRapido, suave } from "./animacao-3d.js";
import { cameraReplay, planoReplay, relogioReplay, zoomDoChute } from "./mano-camera.js";
import { periodoBarra, pressaBarra } from "./mano-faixa.js";
import { criarFesta, tituloCampeao } from "./mano-festa.js";
import { planoMergulho, relogio } from "./mano-mergulho.js";
import { aplicarVisual, criarSombras, descansar, EIXO_Z, GOLEIRO_QUADRIL, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { COR, estouro, GOL, MARCA_PENALTI, montarEstadio, montarGol, montarGramado } from "./campo-3d.js";
import { visual } from "./mano-visual.js";

export { GOL, prender, uniforme };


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
  botaoTela.hidden = !document.fullscreenEnabled;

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
    <div class="mn-dica lamp" aria-live="polite"></div>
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
        acoesEl.innerHTML = falta ? "" : `<button type="button" class="mn-opcao mn-cavadinha">Cavadinha<small>bola no meio</small></button>`;
        dica(matchMedia("(pointer: coarse)").matches ? "Toque no gol pra mirar" : "Mire no gol e clique");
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

  // ---- the players' motion (animacao-3d.js) -----------------------------------------------

  const animarBatedor = (t, tl) => moverBatedor(batedor, t, tl, { calmo });
  const seguirMergulho = (k, T) => {
    estado.seguir = { k, T };
    posicionarCamera();
  };
  const animarGoleiro = (t, tl) =>
    moverGoleiro(goleiro, t, tl, { calmo, bolaEm: estado.bolaEm, seguir: estado.papel === "goleiro" ? seguirMergulho : null });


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
        dica("");
        for (const cb of ouvintesSaida) cb({ ms: Math.round(agora - chute_em) });
      };
      // taught in the rules, but it changes the save: said again while it counts
      dica(matchMedia("(pointer: coarse)").matches ? "Toque na tela na hora do chute!" : "Espaço na hora do chute!");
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
