// Garrincha: the run to goal in Three.js (vendored, pinned 0.187.0), on the shared 3D pieces:
// the set (campo-3d.js), the players (boneco-3d.js), the kick and the keeper (animacao-3d.js),
// the dribble (animacao-drible-3d.js) and the ball (bola-3d.js). The board and the buttons are
// HTML over the canvas, the Mano a Mano's (mano.css).
//
// The page tells the scene the possession's moment (`mostrar`): the duels so far, the phase and
// when it began, the finish's lance and `chute_em`, all on this page's performance.now() clock.
// Every frame is a pure function of that and the clock, so both browsers draw the same frame,
// a reload lands mid-move, and a background tab never leaves a duel halfway.
//
// The camera moves (dev, 2026-12-02): in a duel each player sees from behind his own man (the
// attacker low, as the Mano's kicker; the defender higher and to the side, so his man does not
// hide the attacker); between duels it rises high behind the run; the finish is the Mano a
// Mano's (the attacker behind the ball, the defender from inside the goal); then TV's shot of
// the celebration (mano-camera.js, comemoracao-3d.js). With less motion asked, the camera cuts.
import * as THREE from "../vendor/three/three.module.js";
import { acimaDoChao, animarBatedor, animarGoleiro, ATRASO_PEITO, atrasarPeito, entre, lerp, prender, prontoGoleiro, saiRapido, suave, troncoDe } from "./animacao-3d.js";
import { capturar, festejar as comemorarJogador } from "./comemoracao-3d.js";
import {
  ARRUMAR_MS,
  CHEGADA_MS,
  quandoPedir,
  pesoBolaSolta,
  fintaDo,
  fintar,
  LETREIROS_FINTA,
  matarNoPeito,
  DRIBLE_MS,
  INICIO,
  LETREIROS_DUELO,
  ZAGUEIROS,
  bolaNoPe,
  boteEmPe,
  carrinho,
  correr,
  dePe,
  driblar,
  gingar,
  lamentar,
  marcar,
  percorrido,
  planoArrumar,
  planoChegada,
  planoDuelo,
  rumo,
  tombar,
  trombar,
} from "./animacao-drible-3d.js";
import { alvoDoGoleiro, criarBola, golParaMundo, mundoParaGol, naRede, planejarVoo, porBola, sacudirRede } from "./bola-3d.js";
import { aplicarVisual, criarSombras, descansar, GOLEIRO_QUADRIL, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { aplicarCeu, COR, estouro, montarEstadio, montarGol, montarGramado } from "./campo-3d.js";
import { cameraDaApresentacao, cameraDaComemoracao, htmlDaApresentacao, planoComemoracao, segurarPlacar, zoomDoChute } from "./mano-camera.js";
import { CELULAS, celulaBoa, celulaDaBarra, periodoBarra, pressaBarra } from "./mano-faixa.js";
import { criarFesta, tituloCampeao } from "./mano-festa.js";
import { planoMergulho } from "./mano-mergulho.js";
import { criarTorroes, nuvemDaQueda, quandoCai, nuvensDoChute, reacaoDaTorcida, tempoDoBatedor, tremorDaTrave } from "./juice-3d.js";

const VOO = 600; // the ball's flight (sala.py VOO)
const CORRIDA = 2500; // from both locked to the strike (sala.py CORRIDA)
const FIM_FESTA = 220; // ms: the curtain closes over the celebration's last moments

const LETREIROS = { gol: "GOOOL", defesa: "DEFENDEU", trave: "NA TRAVE", fora: "PRA FORA", barreira: "BLOQUEADO" };
// The men in front of the finish (regras.py zagueiros_no_chute): {x, d}, d metres off the line.

/** The man a blocked shot hits: the one whose stretch is nearest where it was going. */
export const zagueiroAtingido = (bloqueio, onde) => bloqueio.reduce((a, z) => (Math.abs(z.x - onde[0]) < Math.abs(a.x - onde[0]) ? z : a));

/** The board's sign for a finish: over the crossbar (y past it) is "ISOLOU". */
export function letreiroDoLance(lance) {
  if (lance?.resultado === "fora" && lance.onde?.[1] > 1000) return "ISOLOU";
  return LETREIROS[lance?.resultado] ?? "";
}

/** The board's sign for a duel's passagem. */
export const letreiroDoDuelo = (passagem, finta = null) => (passagem === "estilo" && LETREIROS_FINTA[finta]) || (LETREIROS_DUELO[passagem] ?? "");

const misturar = (a, b, k) => ({ pos: a.pos.map((v, i) => lerp(v, b.pos[i], k)), olha: a.olha.map((v, i) => lerp(v, b.olha[i], k)), hfov: lerp(a.hfov, b.hfov, k) });

// ---- the cameras: {pos, olha, hfov}, pure --------------------------------------------------
/** Behind the attacker, low, looking down the pitch to the goal. */
export const camAtacante = (a) => ({ pos: [a.x + 1.0, 2.5, a.z + 5.8], olha: [a.x * 0.3 - 0.4, 0.8, a.z - 12], hfov: 66 });
/** Behind the defender's man, higher and to his side, looking at the attacker. */
export const camDefensor = (z, a) => ({ pos: [z.x + 1.8, 3.4, z.z - 6.2], olha: [lerp(z.x, a.x, 0.6), 0.9, lerp(z.z, a.z, 0.6)], hfov: 64 });
/**
 * High over the run: for the attacker from behind him, the next man and the goal ahead; for the
 * defender from behind his men (the goal's side), the attacker coming at them.
 */
export const camAlta = (a, papel = "atacante") =>
  papel === "atacante"
    ? { pos: [a.x * 0.5, 9.5, a.z + 13], olha: [a.x * 0.3, 0, a.z - 10], hfov: 62 }
    : { pos: [a.x * 0.5, 9.5, a.z - 14], olha: [a.x * 0.3, 0, a.z + 9], hfov: 62 };
/** The stands behind the goal (docs/features/espectador.md): one seat, as the Mano a Mano's. */
const ASSENTO = [1.4, 8.5, -17];
/**
 * The spectator's camera on the run: from the seat, on the attacker, the lens closing in as he
 * is farther (a run from midfield is 60 m off: the binoculars).
 */
export function camEspectador(a) {
  const longe = Math.hypot(a.x - ASSENTO[0], a.z - ASSENTO[2]);
  const hfov = Math.min(60, Math.max(22, (2 * Math.atan(16 / longe) * 180) / Math.PI));
  return { pos: [...ASSENTO], olha: [a.x * 0.7, 0.8, a.z], hfov };
}
/**
 * The attacker's camera on the free finish (dev, 2026-12-04): higher and further back than the
 * penalty's, behind the ball `b` he runs onto, so he, the ball ahead of him and the goal are in.
 */
export function camConducao(b) {
  const n = Math.hypot(b.x, b.z) || 1;
  const d = { x: -b.x / n, z: -b.z / n };
  return { pos: [b.x - d.x * 9 - d.z * 0.8, 4.2, b.z - d.z * 9 + d.x * 0.8], olha: [b.x * 0.4, 0.2, b.z * 0.35], hfov: 60 };
}
/** The finish, as the Mano a Mano: behind the ball, inside the goal, or from the stands. */
export function camFinal(papel, b) {
  if (papel === "espectador") return { pos: [...ASSENTO], olha: [b.x * 0.5, 0.2, b.z * 0.55], hfov: 60 };
  if (papel === "atacante") {
    const n = Math.hypot(b.x, b.z) || 1;
    const d = { x: -b.x / n, z: -b.z / n };
    return { pos: [b.x - d.x * 7 - d.z * 0.6, 2.7, b.z - d.z * 7 + d.x * 0.6], olha: [b.x * 0.15, -0.3, 0], hfov: 58 };
  }
  return { pos: [0.5, 2.3, -1.9], olha: [b.x * 0.9 + 0.2, 0.1, b.z], hfov: 76 };
}

/**
 * The camera `c` ({pos, olha}) as drawn: in the finish the defender's (the keeper's) head turns
 * with his dive, `seguir` {k, T} (as the Mano a Mano's). Pure: `fase`, `papel` and `tv` (TV's
 * shot of the celebration) say whether the turn applies.
 */
export function comporCamera(c, { papel, fase, seguir = null, tv = false }) {
  const pos = [...c.pos];
  let olha = [...c.olha];
  // only in the finish: a turn left over from an earlier one once aimed the duels at the goal
  if (!tv && seguir && papel === "defensor" && fase === "resultado") {
    const { k, T } = seguir;
    pos[0] += (T.x * 0.3 - 0.5) * k;
    const alvo = [T.x * 1.1, Math.min(T.y, 1.6) * 0.6, 3.2];
    olha = olha.map((v, i) => lerp(v, alvo[i], 0.55 * k));
  }
  return { pos, olha };
}

/**
 * The possession as plans, from the duels already played: where each duel and run starts and
 * ends. `duelos` [{drible, bote, passagem}].
 */
export function roteiro(duelos, chave = "") {
  const chegadas = [];
  const planos = [];
  let de = INICIO;
  for (let i = 0; i < 2; i++) {
    const c = planoChegada(i, de);
    chegadas.push(c);
    if (!duelos[i]) break;
    const d = planoDuelo(i, c.fim, duelos[i], fintaDo(chave, i));
    planos.push(d);
    de = d.fim;
  }
  return { chegadas, planos, arrumar: planos.length === 2 ? planoArrumar(planos[1].fim) : null };
}

/**
 * Build the scene inside `el`. `papel`: "atacante" | "defensor" | "espectador" (the camera's side).
 */
export function criarCena(el, { papel = "atacante" } = {}) {
  el.classList.add("mn", "gr");
  el.innerHTML = `
    <canvas class="mn-canvas" aria-label="Cena do Garrincha"></canvas>
    <div class="mn-cortina"></div>
    <div class="mn-hud"></div>
    <button type="button" class="mn-tela" aria-label="Tela cheia">⛶ tela cheia</button>
    <div class="mn-gire" role="status"><span class="lamp">Gire o celular</span></div>`;
  const canvas = el.querySelector(".mn-canvas");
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
  /** A cut: dark at once, then the fade in. */
  function piscarCortina() {
    cortina.classList.add("fechada", "ja");
    void cortina.offsetWidth;
    cortina.classList.remove("ja");
    requestAnimationFrame(abrirCortina);
  }
  const hud = el.querySelector(".mn-hud");
  const botaoTela = el.querySelector(".mn-tela");
  botaoTela.hidden = !document.fullscreenEnabled;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const cena = new THREE.Scene();
  cena.background = new THREE.Color(COR.board);
  cena.fog = new THREE.Fog(COR.board, 55, 180);
  const hemi = new THREE.HemisphereLight(0xfff1d0, 0x1a2a1f, 1.4);
  cena.add(hemi);
  const sol = new THREE.DirectionalLight(0xffe6b0, 1.7);
  sol.position.set(-30, 60, 57);
  sol.target.position.set(0, 0, 17);
  sol.castShadow = true;
  // the whole run, goal to midfield, in the sun's shadow map
  sol.shadow.mapSize.set(2048, 2048);
  Object.assign(sol.shadow.camera, { left: -22, right: 22, top: 26, bottom: -26, near: 30, far: 130 });
  sol.shadow.bias = -0.0005;
  sol.shadow.normalBias = 0.02;
  cena.add(sol, sol.target);
  const contra = new THREE.DirectionalLight(0xd6e2ff, 0.8);
  contra.position.set(40, 50, -60);
  cena.add(contra);

  const anisotropia = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const gramado = montarGramado(cena, anisotropia);
  cena.traverse((o) => o.isMesh && (o.receiveShadow = true));
  const { rede, gol: golMalha } = montarGol(cena, anisotropia);
  const torroes = criarTorroes(cena);
  // The stadium: the old one until the match's comes (mano-visual.js estadioDaPartida).
  let estadio = montarEstadio(cena);
  let estadioChave = "{}";
  function trocarEstadio(cfg = {}) {
    const chave = JSON.stringify(cfg);
    if (chave === estadioChave) return;
    estadioChave = chave;
    estadio.descartar();
    estadio = montarEstadio(cena, cfg);
    gramado.vestir(cfg);
    aplicarCeu(cena, { hemi, sol, contra }, estadio.ceu, 10);
  }

  const atacante = montarJogador({ camisa: COR.papel, calcao: COR.tinta, meia: COR.papel });
  const zagueiros = ZAGUEIROS.map(() => montarJogador({ camisa: COR.tintaSoft, calcao: COR.tinta, meia: COR.tintaSoft }));
  const goleiro = montarJogador({ camisa: COR.tintaSoft, calcao: COR.tinta, meia: COR.tinta, luvas: COR.papel, cabelo: COR.tinta });
  for (const j of [atacante, ...zagueiros]) j.grupo.rotation.order = "YXZ"; // the turn, then the lean
  cena.add(atacante.grupo, goleiro.grupo, ...zagueiros.map((z) => z.grupo));
  const bolaObj = criarBola();
  const { bola, malha: bolaMalha } = bolaObj;
  cena.add(bola);
  const sombras = criarSombras(cena);
  sombras.bola(bolaMalha);
  for (const j of [atacante, goleiro, ...zagueiros]) sombras.seguir(j);
  const bloqueadores = [0, 1].map(() => montarJogador({ camisa: COR.tintaSoft, calcao: COR.tinta, meia: COR.tintaSoft }));
  for (const j of bloqueadores) {
    j.grupo.visible = false;
    cena.add(j.grupo);
    sombras.seguir(j);
  }
  const estouroChute = estouro(COR.papel, 8);
  const estouroGol = estouro(COR.lamp, 12);
  cena.add(estouroChute, estouroGol);

  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 400);
  const calmo = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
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
    papel,
    m: null, // the possession's moment, from mostrar()
    rot: null, // roteiro(m.duelos)
    tl: null, // the finish's timeline
    cam: camAlta(INICIO),
    tremor: 0,
    zoom: 1,
    tv: null, // {posicao, olhar}: TV's shot of the celebration (mano-camera.js)
    seguir: null,
    letreiro: "", // the sign the current moment put up
    animacao: null,
    destruida: false,
  };

  // ---- camera ------------------------------------------------------------------------------
  function posicionarCamera() {
    const w = el.clientWidth || 16;
    const h = el.clientHeight || 9;
    const aspecto = w / h;
    const c = estado.tv ? { pos: estado.tv.posicao, olha: estado.tv.olhar, hfov: 50 } : estado.cam;
    const hfov = (c.hfov * Math.PI) / 180;
    const vfov = 2 * Math.atan(Math.tan(hfov / 2) / aspecto);
    // (the stands' binoculars may go narrower than a player's floor of 28°)
    const piso = estado.papel === "espectador" && !estado.tv ? 10 : 28;
    camera.fov = (Math.max(vfov, (piso * Math.PI) / 180) * 180) / Math.PI;
    camera.aspect = aspecto;
    const final = comporCamera(c, { papel: estado.papel, fase: estado.m?.fase, seguir: estado.seguir, tv: Boolean(estado.tv) });
    camera.position.fromArray(final.pos);
    camera.lookAt(new THREE.Vector3().fromArray(final.olha));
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

  // ---- fullscreen --------------------------------------------------------------------------
  const emTelaCheia = () => document.fullscreenElement === el;
  botaoTela.addEventListener("click", async () => {
    try {
      if (emTelaCheia()) await document.exitFullscreen();
      else {
        await el.requestFullscreen({ navigationUI: "hide" });
        try {
          await screen.orientation?.lock?.("landscape");
        } catch {
          // desktop browsers refuse orientation locks
        }
      }
    } catch {
      // fullscreen refused (iframe, iOS Safari): the 16:9 scene stays in the page
    }
  });
  const aoTelaCheia = () => {
    botaoTela.textContent = emTelaCheia() ? "✕ sair da tela cheia" : "⛶ tela cheia";
    el.classList.toggle("mn-cheia", emTelaCheia());
    ajustar();
  };
  document.addEventListener("fullscreenchange", aoTelaCheia);

  // ---- loop --------------------------------------------------------------------------------
  function quadro() {
    if (estado.destruida) return;
    try {
      if (estado.animacao) estado.animacao(performance.now());
      const agora = performance.now();
      const r = estado.reacao;
      estadio.atualizar(agora, r ? reacaoDaTorcida(agora - r.t0, r.resultado, { calmo }) : 0); // the flag, the flares, the rain, the crowd
      torroes.mostrar(agora, estado.nuvens, camera);
      soltarPlacar();
      sombras.atualizar();
      const tremor = calmo ? 0 : estado.tremor;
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
      requestAnimationFrame(quadro);
    }
  }

  // ---- the players on the clock --------------------------------------------------------------
  const ANDAR = 6.5; // m/s counted as a full run
  const yawCorrida = (yaw) => Math.PI + prender(((yaw - Math.PI + 3 * Math.PI) % (2 * Math.PI)) - Math.PI, -0.55, 0.55);

  /** The attacker running along `f` at `t` (ms of its plan), the ball at his feet. */
  function correndoComBola(f, t, { bolaLivre = null, ginga = null } = {}) {
    const p = f(t);
    const { v, yaw } = rumo(f, t);
    const vel = prender(v / ANDAR, 0, 1);
    const dist = percorrido(f, 0, t);
    const yawA = yawCorrida(yaw);
    let cai = 0;
    let ladoBola = 0;
    let frente;
    if (ginga != null && vel < 0.05) {
      const g = gingar(atacante, ginga, { calmo });
      ladoBola = g.lado;
      frente = g.frente;
    } else {
      cai = correr(atacante, dist, vel, { calmo });
      frente = bolaNoPe(dist, vel);
    }
    atacante.grupo.position.set(p.x, atacante.quadril - cai, p.z);
    atacante.grupo.rotation.set(0, yawA, 0);
    // the ball: ahead on his heading (his right is -x in his own frame: world +x facing the goal)
    const pe = {
      x: p.x + Math.sin(yawA) * frente - Math.cos(yawA) * ladoBola,
      z: p.z + Math.cos(yawA) * frente + Math.sin(yawA) * ladoBola,
    };
    const b = bolaLivre ? { x: lerp(pe.x, bolaLivre.p.x, bolaLivre.w), z: lerp(pe.z, bolaLivre.p.z, bolaLivre.w) } : pe;
    porBolaNoChao(b, yawA, dist, bolaLivre ? lerp(0.11, bolaLivre.y, bolaLivre.w) : 0.11);
    return { p, yaw: yawA, dist };
  }

  function porBolaNoChao(b, yaw, rolou, y = 0.11) {
    bola.position.set(b.x, y, b.z);
    bola.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
    bola.scale.set(1, 1, 1);
    bolaMalha.rotation.set(-rolou / 0.13, 0, 0);
  }

  /** A defender waiting at his spot `z` (facing the attacker). */
  function zagueiroEsperando(j, z, t) {
    const m = marcar(j, t, { calmo });
    j.grupo.position.set(z.x + m.sway, j.quadril - m.baixa, z.z);
    j.grupo.rotation.set(0, 0, 0);
  }

  /** Defender `i` in his duel's plan `d`, at `t` ms of it (held at its end afterwards). */
  function zagueiroNoDuelo(i, d, t) {
    const j = zagueiros[i];
    const p = d.zagueiro(t);
    const { s, sb } = d.lados;
    const quando = d.quedas.zagueiro;
    let altura = j.quadril;
    let yaw = 0;
    if (quando != null) {
      const k = entre(t, quando, quando + 450);
      const g = entre(t, 1750, 2450);
      if (k <= 0) {
        const m = marcar(j, t, { calmo });
        altura -= m.baixa;
      } else {
        const c = carrinho(j, k, g, sb, { calmo });
        altura = c.altura;
        yaw = c.yaw;
      }
    } else if (d.botes?.zagueiro != null) {
      // the nutmeg past his lunge, on his feet: legs wide, the ball through them
      const b = boteEmPe(j, entre(t, d.botes.zagueiro, d.botes.zagueiro + 175), entre(t, 1100, 1400), sb, { calmo });
      altura = b.altura;
    } else if (s === 0) {
      // on his feet against the nutmeg: the knees close, the ball stops, he takes it away
      if (d.matar) matarNoPeito(j, t, entre(t, d.matar.de, d.matar.ate), { calmo });
      else dePe(j, t, { fecha: suave(entre(t, 700, 920)), toca: entre(t, 1250, 1650), calmo });
      altura -= 0.13 * j.grupo.scale.y;
      if (t > 1350) {
        const r = rumo(d.zagueiro, t, 0);
        const vel = prender(r.v / ANDAR, 0, 1);
        if (vel > 0.05) {
          const cai = correr(j, percorrido(d.zagueiro, 1350, t), vel, { calmo });
          altura = j.quadril - cai;
          yaw = r.yaw;
        }
      }
    } else {
      dePe(j, t, { s, aperto: entre(t, 820, 1350), calmo });
      altura -= 0.13 * j.grupo.scale.y;
    }
    j.grupo.position.set(p.x, altura, p.z);
    j.grupo.rotation.set(0, yaw, 0);
  }

  /** The attacker in his duel's plan `d`, at `t` ms. */
  function atacanteNoDuelo(d, t) {
    const sol = d.bolaSolta;
    let bolaLivre = null;
    if (sol && d.bola) {
      const w = pesoBolaSolta(t, sol);
      if (w > 0) bolaLivre = { p: d.bola(t), y: d.alturaBola?.(t) ?? 0.11, w };
    }
    const r = correndoComBola(d.atacante, t, { bolaLivre, ginga: t > 2200 ? t : null });
    const { s } = d.lados;
    if (d.toque != null) {
      if (t > d.toque - 260 && t < d.toque + 200) fintar(atacante, entre(t, d.toque - 260, d.toque + 200), d.finta, { calmo });
    } else if (t < 1150 && t > 600) driblar(atacante, entre(t, 650, 1150), s, { calmo });
    if (d.quedas.atacante != null && t >= d.quedas.atacante) {
      // over the slide: down on his chest, the yaw kept from the cut
      const k = entre(t, d.quedas.atacante, d.quedas.atacante + 650);
      atacante.grupo.position.y = tombar(atacante, k, { calmo });
    } else if (s === 0 && d.lados.sb === 0) {
      // stopped by the closed legs: hands on the head
      if (t > 1200) {
        lamentar(atacante, entre(t, 1250, 1850));
        atacante.grupo.position.y = atacante.quadril;
      }
    } else if (d.lados.sb === 0) trombar(atacante, entre(t, 820, 1350), s, { calmo });
    return r;
  }

  function goleiroParado(t) {
    prontoGoleiro(goleiro, Math.sin(t / 140) * 0.5);
    goleiro.grupo.position.set(0, GOLEIRO_QUADRIL, 0.35);
    const b = bola.position;
    goleiro.grupo.rotation.set(0, Math.atan2(b.x, b.z) * 0.6, 0);
  }

  /** The cameras blended for this moment: `k` 0 = the high one, 1 = the player's own. */
  function camDoDuelo(i, a, k) {
    if (estado.papel === "espectador") return camEspectador(a); // the stands don't fly about
    const propria = estado.papel === "atacante" ? camAtacante(a) : camDefensor(ZAGUEIROS[i], a);
    return misturar(camAlta(a, estado.papel), propria, calmo ? 1 : k);
  }

  // ---- the moment ----------------------------------------------------------------------------
  /**
   * Every frame: the scene at `t`, with the men's chests a beat behind their pelvises (the
   * overlap, dev 2026-12-02): drawn ATRASO_PEITO ms earlier first to see how they were turned.
   * Pure of the clock still. The kicker in the finish has his own (animarBatedor).
   */
  function aplicarComAtraso(t) {
    if (calmo) return aplicar(t);
    const homens = estado.m?.fase === "resultado" ? zagueiros : [atacante, ...zagueiros];
    aplicar(t - ATRASO_PEITO);
    const antes = homens.map(troncoDe);
    aplicar(t);
    homens.forEach((j, i) => atrasarPeito(j, antes[i]));
  }

  function aplicar(t) {
    const m = estado.m;
    if (!m) return;
    const rot = estado.rot;
    const rel = t - m.inicio;
    estado.seguir = null; // the finish sets it again, frame by frame
    estado.tremor = 0;
    estado.zoom = 1;
    estouroChute.visible = estouroGol.visible = false;
    // the men whose duels are over stand where their duel left them
    rot.planos.forEach((d, i) => {
      if (!(m.fase === "drible" && i === rot.planos.length - 1)) zagueiroNoDuelo(i, d, DRIBLE_MS);
    });
    for (let i = rot.planos.length; i < 2; i++) zagueiroEsperando(zagueiros[i], ZAGUEIROS[i], t + i * 500);
    if (m.fase === "duelo") {
      const i = rot.planos.length;
      const c = rot.chegadas[i];
      const r = correndoComBola(c.atacante, rel, { ginga: rel > CHEGADA_MS ? rel : null });
      goleiroParado(t);
      estado.cam = camDoDuelo(i, r.p, suave(entre(rel, 250, CHEGADA_MS + 200)));
    } else if (m.fase === "drible") {
      const i = rot.planos.length - 1;
      const d = rot.planos[i];
      zagueiroNoDuelo(i, d, rel);
      const r = atacanteNoDuelo(d, rel);
      goleiroParado(t);
      // the follow cam, then (when the run goes on) up for the next stretch
      const continua = m.duelos.at(-1)?.passagem !== "rouba";
      // the ball lost: the camera stays where the duel was, not on the man going down
      const ate = continua ? rel : Math.min(rel, 950);
      const agora = d.atacante(ate);
      const atras = d.atacante(Math.max(0, ate - 220));
      const segue = { x: (agora.x + atras.x) / 2, z: (agora.z + atras.z) / 2 };
      estado.cam = camDoDuelo(i, segue, continua ? 1 - suave(entre(rel, 1800, DRIBLE_MS)) : 1);
      if (rel >= 1150 && !estado.letreiro) mostrarLetreiro(letreiroDoDuelo(m.duelos.at(-1)?.passagem, d.finta));
    } else if (m.fase === "chute" && rot.arrumar) {
      const a = rot.arrumar;
      const p = a.atacante(rel);
      const { v } = rumo(a.atacante, rel);
      const vel = prender(v / ANDAR, 0, 1);
      if (vel > 0.04) {
        const cai = correr(atacante, percorrido(a.atacante, 0, rel), vel, { calmo });
        atacante.grupo.position.set(p.x, atacante.quadril - cai, p.z);
      } else {
        descansar(atacante);
        atacante.grupo.position.set(p.x, atacante.quadril, p.z);
      }
      atacante.grupo.rotation.set(0, Math.atan2(-a.marca.x, -a.marca.z), 0);
      const b = a.bola(rel);
      porBolaNoChao(b, Math.PI, percorrido(a.bola, 0, rel));
      goleiroParado(t);
      // (the attacker's camera behind the ball at his feet: he runs onto it from there)
      const fim = estado.papel === "atacante" ? camConducao(a.pe) : camFinal(estado.papel, a.marca);
      const alta = camAlta(p, estado.papel);
      if (estado.papel === "espectador") estado.cam = misturar(camEspectador(p), fim, calmo ? 1 : suave(entre(rel, 200, ARRUMAR_MS + 300)));
      else if (estado.papel === "atacante") estado.cam = misturar(alta, fim, calmo ? 1 : suave(entre(rel, 200, ARRUMAR_MS + 300)));
      else {
        // the defender goes into his goal by a cut (flying there would cross the net)
        const dentro = calmo || rel >= 750;
        if (dentro && estado.corteGol === false) piscarCortina();
        estado.corteGol = dentro;
        estado.cam = dentro ? fim : alta;
      }
    } else if (m.fase === "resultado" && estado.tl) {
      chutar(t);
    }
    porBloqueio(m, rot.arrumar?.marca);
    posicionarCamera();
  }

  /** The men in front of the finish, standing on the line from the ball to their stretch. */
  function porBloqueio(m, marca) {
    const lista = marca && (m.fase === "chute" || m.fase === "resultado") ? m.bloqueio ?? [] : [];
    bloqueadores.forEach((j, i) => {
      const z = lista[i];
      j.grupo.visible = Boolean(z);
      if (!z) return;
      const k = (marca.z - z.d) / marca.z;
      const x = marca.x + (golParaMundo(z.x, 0).x - marca.x) * k;
      descansar(j);
      j.grupo.position.set(x, j.quadril, z.d);
      j.grupo.rotation.set(0, Math.atan2(marca.x - x, marca.z - z.d), 0);
    });
  }

  // ---- the finish: the Mano a Mano's kick, from where the ball was set ------------------------
  function planejarFinal() {
    const m = estado.m;
    const a = estado.rot.arrumar;
    if (!a || !m.lance || m.chute_em == null) return null;
    const bolaEm = new THREE.Vector3(a.marca.x, 0.11, a.marca.z);
    const d = new THREE.Vector3(-bolaEm.x, 0, -bolaEm.z).normalize();
    const direita = new THREE.Vector3(-d.z, 0, d.x);
    const tGolpe = m.chute_em;
    const t0 = tGolpe - CORRIDA;
    const tChute = tGolpe - 250;
    const parede = m.lance.resultado === "barreira" && m.bloqueio?.length ? zagueiroAtingido(m.bloqueio, m.lance.onde).d + 0.25 : null;
    const voo = planejarVoo(m.lance, bolaEm, { ms: VOO, zParede: parede });
    const tl = {
      t0,
      tChute,
      tGolpe,
      tPrevisto: tGolpe,
      antecipa: Math.min(320, (tChute - t0) * 0.3),
      tArma: tGolpe - 230,
      lance: m.lance,
      lento: 1,
      d,
      // the free finish (animacao-3d.js FINALIZACOES): from where he stopped with the ball at
      // his feet (`pe`), pushed on and struck as he runs onto it at the spot
      conjunto: "livre",
      limpo: m.limpo !== false,
      pe: a.pe,
      inicio: new THREE.Vector3(a.parado.x, atacante.quadril, a.parado.z),
      plantio: bolaEm.clone().addScaledVector(d, -0.14).addScaledVector(direita, -0.1),
      voo,
      alvoGoleiro: alvoDoGoleiro(m.lance, voo),
      bolaEm,
    };
    tl.mergulho = planoMergulho({ tGolpe, chegada: tGolpe + VOO * voo.fim, lento: 1, defesa: m.lance.resultado === "defesa" });
    tl.contato = m.lance.resultado === "defesa" ? luvaNoToque(tl) : null;
    tl.fimVoo = tGolpe + VOO * voo.fim;
    return tl;
  }

  const seguirMergulho = (k, T) => (estado.seguir = { k, T });
  const moverGoleiro = (t, tl) => animarGoleiro(goleiro, t, tl, { calmo, bolaEm: tl.bolaEm, seguir: estado.papel === "defensor" ? seguirMergulho : null });

  /** Where the glove nearer the ball is at the touch, for the ball to meet it on a save. */
  function luvaNoToque(tl) {
    const facing = goleiro.grupo.rotation.clone();
    moverGoleiro(tl.mergulho.toque, tl);
    goleiro.grupo.updateMatrixWorld(true);
    const [e, d] = [goleiro.partes.cotoveloE, goleiro.partes.cotoveloD].map((c) => c.children[1].getWorldPosition(new THREE.Vector3()));
    goleiro.grupo.rotation.copy(facing);
    return e.distanceTo(tl.voo.chegada) < d.distanceTo(tl.voo.chegada) ? e : d;
  }

  /**
   * The celebration (dev, 2026-12-02: in the goal's replay's place), as the Mano a Mano's: the
   * scorer after a goal, the keeper after a save or a miss (the attacker lamenting), from where
   * the finish left them (comemoracao-3d.js), on TV's shot (mano-camera.js).
   */
  function comemorarNaCena(t, tl, festa) {
    const res = tl.lance.resultado;
    const gol = res === "gol";
    const quem = gol ? atacante : goleiro;
    const outro = gol ? null : atacante;
    if (!tl.base || tl.base.inicio !== festa.inicio) {
      animarBatedor(atacante, festa.inicio, tl, { calmo });
      moverGoleiro(festa.inicio, tl);
      tl.base = { inicio: festa.inicio, xz: [quem.grupo.position.x, quem.grupo.position.z] };
      animarBatedor(atacante, t, tl, { calmo });
      moverGoleiro(t, tl);
    }
    const ms = t - festa.inicio; // (on past its end until the cut: never a frozen pose)
    const frente = gol ? [1, 0] : [0, 1];
    const { alvo } = comemorarJogador({ quem, outro, antes: capturar(quem), antesOutro: outro && capturar(outro), resultado: res, festa: quem.jeito?.festa ?? 0, ms, base: tl.base.xz, frente, calmo });
    acimaDoChao(quem);
    estado.tv = cameraDaComemoracao(alvo, frente, calmo ? 0 : suave(ms / (festa.fim - festa.inicio)));
    el.classList.add("mn-na-tv");
    estado.zoom = 1;
    estado.tremor = 0;
    if (festa.fim - t < FIM_FESTA) fecharCortina();
  }

  function chutar(tAgora) {
    const tl = estado.tl;
    const t = tAgora;
    // the attacker's camera rides along behind the ball he pushes on, to the spot
    const conduz = tl.pe ? 1 - (1 - entre(t, tl.t0 + 120, tl.tGolpe - 30)) ** 2 : 1;
    const segue = tl.pe ? { x: lerp(tl.pe.x, tl.bolaEm.x, conduz), z: lerp(tl.pe.z, tl.bolaEm.z, conduz) } : tl.bolaEm;
    estado.cam = estado.papel === "atacante" ? camConducao(segue) : camFinal(estado.papel, tl.bolaEm);
    estado.seguir = null;
    animarBatedor(atacante, tempoDoBatedor(t, tl.tGolpe, { calmo }), tl, { calmo }); // with the hit-stop
    moverGoleiro(t, tl);
    const pose = porBola(bolaObj, t, tl, { bolaEm: tl.bolaEm, fimVoo: tl.fimVoo, calmo });
    if (pose.fase === "antes" && tl.pe) {
      // the push from his feet, rolling on and slowing, at the spot as the boot comes through
      porBolaNoChao(segue, Math.atan2(tl.d.x, tl.d.z), Math.hypot(segue.x - tl.pe.x, segue.z - tl.pe.z));
    }
    if (pose.fase !== "antes") {
      const kf = entre(t, tl.tGolpe, tl.tGolpe + 170);
      estouroChute.visible = kf < 1;
      if (kf < 1) {
        estouroChute.position.copy(tl.bolaEm);
        estouroChute.quaternion.copy(camera.quaternion);
        estouroChute.scale.setScalar(0.22 + 0.3 * kf);
        estouroChute.material.opacity = 1 - kf * kf;
      }
    }
    if (pose.fase !== "antes" && !tl.nuvens) estado.nuvens = tl.nuvens = nuvensDoChute(tl, tl.bolaEm, { calmo });
    if (pose.fase === "depois") {
      const { dt } = pose;
      sacudirRede(rede, tl.voo, tl.lance.resultado, dt, { calmo });
      estado.reacao ??= { t0: tl.fimVoo, resultado: tl.lance.resultado };
      if (!tl.caiu && quandoCai(tl) && t >= quandoCai(tl)) {
        tl.caiu = true;
        const q = nuvemDaQueda(tl, goleiro.grupo.position, { calmo });
        if (q) tl.nuvens.push(q);
      }
      if (tl.lance.resultado === "trave") {
        const tr = tremorDaTrave(dt, { calmo });
        golMalha.position.x = tr.desvio;
        estado.tremor = tr.camera;
        const kt = entre(dt, 0, 0.35);
        estouroGol.visible = !calmo && kt < 1; // (less motion: the shake and the burst go)
        if (estouroGol.visible) {
          estouroGol.position.copy(tl.voo.chegada);
          estouroGol.quaternion.copy(camera.quaternion);
          estouroGol.scale.setScalar(0.25 + 0.5 * saiRapido(kt));
          estouroGol.material.opacity = 1 - kt * kt;
        }
      }
      if (tl.lance.resultado === "gol") {
        const kg = entre(dt, 0.1, 0.65);
        estouroGol.visible = kg > 0 && kg < 1;
        if (estouroGol.visible) {
          const dentro = estado.papel === "defensor";
          const ponto = dentro ? tl.voo.chegada : naRede(tl.voo).ponto;
          estouroGol.position.copy(ponto);
          estouroGol.quaternion.copy(camera.quaternion);
          estouroGol.scale.setScalar((0.35 + 0.95 * saiRapido(kg)) * (dentro ? 0.55 : 1));
          estouroGol.material.opacity = 1 - kg * kg;
        }
        estado.tremor = dt > 0.1 && dt < 0.45 ? 0.1 * ((0.45 - dt) / 0.35) : 0;
      }
    } else sacudirRede(rede, tl.voo, "fora", 0);
    if (!tl.semLetreiro && t >= tl.fimVoo + 80) {
      if (!estado.letreiro) mostrarLetreiro(letreiroDoLance(tl.lance));
    }
    if (!calmo && estado.papel === "atacante") estado.zoom = zoomDoChute(t, { tGolpe: tl.tGolpe, fimVoo: tl.fimVoo });
    // after the sign and the shake, the celebration, done before the next possession
    const festa = planoComemoracao({ fimVoo: tl.fimVoo, ate: estado.m?.ate });
    if (festa && t >= festa.inicio) comemorarNaCena(t, tl, festa);
    else if (estado.tv) {
      estado.tv = null;
      el.classList.remove("mn-na-tv");
    }
  }

  // ---- HUD: board, hint, actions, bar --------------------------------------------------------
  hud.innerHTML = `
    <div class="mn-placar mn-board">
      <div class="mn-series"></div>
      <div class="mn-prazo lamp" aria-live="off"></div>
    </div>
    <div class="mn-letreiro lamp" aria-live="polite"></div>
    <div class="mn-apresenta mn-board" aria-live="polite"></div>
    <div class="mn-dica lamp" aria-live="polite"></div>
    <div class="gr-limpo lamp" hidden>Chegou limpo! Faixa maior</div>
    <div class="mn-baixo"><div class="mn-acoes"></div></div>
    <div class="mn-barra mn-board" hidden><div class="mn-celulas"></div></div>`;
  const $ = (sel) => hud.querySelector(sel);
  const dicaEl = $(".mn-dica");
  const acoesEl = $(".mn-acoes");
  const prazoEl = $(".mn-prazo");
  const barraEl = $(".mn-barra");
  const limpoEl = $(".gr-limpo");
  const seriesEl = $(".mn-series");
  const letreiroEl = $(".mn-letreiro");
  $(".mn-celulas").innerHTML = Array.from({ length: CELULAS }, () => "<i></i>").join("");
  const celulas = [...barraEl.querySelectorAll("i")].reverse(); // index 0 at the bottom
  const escapar = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  const dica = (texto) => (dicaEl.textContent = texto || "");
  function letreiro(texto) {
    letreiroEl.textContent = texto || "";
    letreiroEl.classList.remove("blink");
    void letreiroEl.offsetWidth; // a new sign blinks again
    letreiroEl.classList.toggle("blink", Boolean(texto));
  }
  function mostrarLetreiro(texto) {
    estado.letreiro = texto;
    letreiro(texto);
  }

  /** nomes: [{time, apelido} | name, ...]; series [[bool...], [bool...]] per possession; gols. */
  // A new score waits for the kick's sign (mano-camera.js): the goal is not on the board
  // while the ball is still in the air. quadro() lets it through.
  let placarPendente = null;
  function placar(dados) {
    placarPendente = dados ?? {};
    soltarPlacar();
  }
  function soltarPlacar() {
    if (!placarPendente || segurarPlacar(performance.now(), estado.tl)) return;
    desenharPlacar(placarPendente);
    placarPendente = null;
  }
  function desenharPlacar({ nomes = ["", ""], series = [[], []], gols = null } = {}) {
    const vagas = Math.max(5, series[0].length, series[1].length);
    const conta = gols ?? series.map((s) => s.filter(Boolean).length);
    seriesEl.innerHTML = [0, 1]
      .map((i) => {
        const bolas = Array.from({ length: vagas }, (_, k) => {
          const v = series[i][k];
          return v === true ? '<b class="mn-g">●</b>' : v === false ? '<b class="mn-e">✕</b>' : '<b class="mn-a">○</b>';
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
  const PLANO_GOL = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  function noGol(ev) {
    const r = canvas.getBoundingClientRect();
    const ndc = new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raio.setFromCamera(ndc, camera);
    return raio.ray.intersectPlane(PLANO_GOL, new THREE.Vector3());
  }

  // The aim: a lamp ring on the goal mouth, drawn over the net.
  const mira = new THREE.Group();
  const miraMat = new THREE.MeshBasicMaterial({ color: COR.lamp, depthTest: false, transparent: true });
  mira.add(new THREE.Mesh(new THREE.RingGeometry(0.17, 0.25, 24), miraMat));
  for (const [w, h, x, y] of [[0.05, 0.22, 0, 0.34], [0.05, 0.22, 0, -0.34], [0.22, 0.05, 0.34, 0], [0.22, 0.05, -0.34, 0]]) {
    mira.add(new THREE.Mesh(new THREE.PlaneGeometry(w, h), miraMat).translateX(x).translateY(y));
  }
  mira.traverse((o) => (o.renderOrder = 10));
  mira.visible = false;
  cena.add(mira);
  const porMira = ([x, y]) => mira.position.copy(golParaMundo(x, y, 0.06));

  function limparControles() {
    acoesEl.innerHTML = "";
    acoesEl.className = "mn-acoes";
    dica("");
    barraEl.hidden = true;
    barraEl.classList.remove("gr-com-limpo");
    limpoEl.hidden = true;
    mira.visible = false;
  }

  const acaso = (a, b) => a + Math.random() * (b - a);
  const sortear = (lista) => lista[Math.floor(Math.random() * lista.length)];

  let pedidoAtual = null;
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
      const aoFim = (f) => (feito ? f() : limpar.push(f));
      const ouvir = (alvo, tipo, f) => {
        if (feito) return;
        alvo.addEventListener(tipo, f);
        limpar.push(() => alvo.removeEventListener(tipo, f));
      };
      fn({ terminar, aoFim, ouvir });
    });
  }

  /** Runs `f` once the phase's animation is over (quandoPedir); the clock already runs. */
  function depoisDaAnimacao({ aoFim }, f) {
    const m = estado.m;
    const espera = m ? quandoPedir(m.fase, m.inicio) - performance.now() : 0;
    if (espera <= 0) return f();
    const id = setTimeout(f, espera);
    aoFim(() => clearTimeout(id));
  }

  /** Three big buttons in screen order, the arrow keys too; `opcoes` [[valor, rótulo]] x3. */
  function tresBotoes({ terminar, ouvir }, chaveDado, opcoes, pergunta) {
    dica(pergunta);
    acoesEl.classList.add("mn-acoes-defesa");
    acoesEl.innerHTML = opcoes.map(([valor, rotulo]) => `<button type="button" class="mn-opcao mn-grande" data-v="${valor}">${rotulo}</button>`).join("");
    ouvir(acoesEl, "click", (ev) => {
      const b = ev.target.closest("[data-v]");
      if (b) terminar({ [chaveDado]: b.dataset.v });
    });
    ouvir(window, "keydown", (ev) => {
      const i = { ArrowLeft: 0, ArrowDown: 1, ArrowUp: 1, ArrowRight: 2 }[ev.key];
      if (i === undefined) return;
      ev.preventDefault();
      terminar({ [chaveDado]: opcoes[i][0] });
    });
  }

  /**
   * The duel's choice: the attacker's dribble or the defender's tackle. Sides are the
   * attacker's; the defender faces him, so his buttons are mirrored (his left sends "direita").
   */
  function pedirDuelo({ segundos = 10 } = {}) {
    return comecarPedido((ctx) => {
      if (estado.papel === "atacante") {
        ctx.aoFim(contar(segundos, () => ctx.terminar({ drible: sortear(["esquerda", "direita", "caneta"]) })));
        depoisDaAnimacao(ctx, () => tresBotoes(ctx, "drible", [["esquerda", "◀ Esquerda"], ["caneta", "Finta"], ["direita", "Direita ▶"]], "Pra onde você leva a bola?"));
      } else {
        ctx.aoFim(contar(segundos, () => ctx.terminar({ bote: sortear(["esquerda", "direita", "de_pe"]) })));
        depoisDaAnimacao(ctx, () => tresBotoes(ctx, "bote", [["direita", "◀ Bote"], ["de_pe", "De pé"], ["esquerda", "Bote ▶"]], "Bote em que lado, ou fica de pé?"));
      }
    });
  }

  /**
   * The shot: aim on the goal, then stop the bar. `faixa(alvo)` the good band [lo, hi]; `limpo`
   * shows that the clean run widened it. Resolves {alvo: [x, y], barra}.
   */
  function pedirChute({ faixa, limpo = false, segundos = 10 }) {
    return comecarPedido(({ terminar, aoFim, ouvir }) => {
      let alvo = [500, 500];
      let mirado = false;
      let travado = false;
      let barraLigada = false;
      let barraValor = 500;
      const fechar = () =>
        terminar({
          alvo: mirado ? alvo.map(Math.round) : [Math.round(acaso(0, 1000)), Math.round(acaso(0, 1000))],
          barra: Math.round(barraLigada ? celulaDaBarra(barraValor).valor : acaso(0, 1000)),
        });
      aoFim(contar(segundos, fechar));
      const mirar = (ev) => {
        const p = noGol(ev);
        if (!p) return;
        const [x, y] = mundoParaGol(p);
        alvo = [prender(x), prender(y)];
        mirado = true;
        porMira(alvo);
      };
      // the aim comes up once the ball is set (the clock already runs)
      depoisDaAnimacao({ aoFim }, () => {
        limpoEl.hidden = !limpo;
        dica(matchMedia("(pointer: coarse)").matches ? "Toque no gol pra mirar" : "Mire no gol e clique");
        mira.visible = true;
        porMira(alvo);
        ouvir(canvas, "pointermove", (ev) => !travado && mirar(ev));
        ouvir(canvas, "pointerup", (ev) => {
          if (travado) return;
          mirar(ev);
          travado = true;
          ligarBarra();
        });
      });
      const ligarBarra = () => {
        const periodo = periodoBarra(alvo);
        barraEl.classList.toggle("mn-rapida", pressaBarra(alvo) > 1);
        barraEl.classList.toggle("gr-com-limpo", limpo);
        barraEl.style.setProperty("--mn-pisca", `${Math.round(periodo / 2)}ms`);
        dica("Pare a barra na faixa acesa");
        const banda = faixa(alvo);
        celulas.forEach((c, i) => (c.className = celulaBoa(i, banda) ? "boa" : ""));
        barraEl.hidden = false;
        barraLigada = true;
        const inicio = performance.now();
        let parada = false;
        const rodar = () => {
          if (parada) return;
          const f = ((performance.now() - inicio) / periodo) % 1;
          barraValor = (f < 0.5 ? f * 2 : 2 - f * 2) * 1000;
          const k = celulaDaBarra(barraValor).indice;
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
        setTimeout(() => {
          ouvir(canvas, "pointerdown", parar);
          ouvir(barraEl, "pointerdown", parar);
        }, 0);
        ouvir(window, "keydown", parar);
      };
    });
  }

  /** The keeper's side, from inside the goal: mirrored, as the Mano a Mano's. */
  function pedirDefesa({ segundos = 10 } = {}) {
    return comecarPedido((ctx) => {
      ctx.aoFim(contar(segundos, () => ctx.terminar({ lado: sortear(["esquerda", "fica", "direita"]) })));
      depoisDaAnimacao(ctx, () => tresBotoes(ctx, "lado", [["direita", "◀ Esquerda"], ["fica", "Ficar"], ["esquerda", "Direita ▶"]], "Pra onde o goleiro pula?"));
    });
  }

  // ---- api -----------------------------------------------------------------------------------
  /**
   * The possession's moment: {chave, papel, duelos, fase, inicio, chute_em, lance, ate}. Times
   * on this page's clock: `inicio` when the phase began, `chute_em` the strike, `ate` the next
   * possession (the celebration ends before it). A new `chave` is a new possession: a cut.
   */
  function mostrar(m) {
    sairDaApresentacao();
    const nova = !estado.m || estado.m.chave !== m.chave;
    const outraFase = nova || estado.m.fase !== m.fase || estado.m.duelos.length !== m.duelos.length;
    if (nova && estado.m) piscarCortina();
    if (outraFase) {
      mostrarLetreiro("");
      estado.tv = null;
      el.classList.remove("mn-na-tv");
      rede.geometry.attributes.position.array.set(rede.userData.base);
      rede.geometry.attributes.position.needsUpdate = true;
      estado.reacao = null;
      estado.nuvens = [];
      golMalha.position.x = 0;
    }
    if (outraFase) estado.corteGol = null; // a cut seen from its start blinks, a reload does not
    if (estado.corteGol === null && m.fase === "chute" && performance.now() - m.inicio < 750) estado.corteGol = false;
    estado.papel = m.papel;
    el.dataset.papel = m.papel;
    estado.m = m;
    estado.rot = roteiro(m.duelos, m.chave);
    if (m.fase === "resultado" && (outraFase || !estado.tl)) estado.tl = planejarFinal();
    if (m.fase !== "resultado") estado.tl = null;
    estado.animacao = aplicarComAtraso;
    aplicarComAtraso(performance.now());
  }

  /** Dress everyone: {atacante, zagueiros: [a, b], goleiro, bloqueio: [a, b]}, each {time, uniforme, visual, numero}. */
  let vestidos = "";
  function vestir(dados) {
    const chave = JSON.stringify(dados);
    if (chave === vestidos) return;
    vestidos = chave;
    const lista = [[atacante, dados.atacante, "batedor"], [zagueiros[0], dados.zagueiros?.[0], "batedor"], [zagueiros[1], dados.zagueiros?.[1], "batedor"], [goleiro, dados.goleiro, "goleiro"], ...bloqueadores.map((j, i) => [j, dados.bloqueio?.[i], "batedor"])];
    for (const [j, d, p] of lista) {
      if (!d) continue;
      aplicarVisual(j, d.visual);
      const kit = uniforme(d, p);
      if (kit) vestirJogador(j, kit, d.numero ?? d.visual?.numero ?? (p === "goleiro" ? 1 : null));
    }
  }

  function festejar(dados) {
    abrirCortina();
    pedidoAtual?.();
    dica("");
    barraEl.hidden = true;
    estado.tremor = 0;
    estado.zoom = 1;
    estado.tv = null;
    el.classList.remove("mn-na-tv");
    for (const o of [atacante.grupo, goleiro.grupo, bola, estouroChute, estouroGol, mira, ...zagueiros.map((z) => z.grupo), ...bloqueadores.map((z) => z.grupo)]) o.visible = false;
    festa.comecar(dados);
    estado.animacao = festa.aplicar;
    el.classList.add("mn-festa");
    letreiro(tituloCampeao(dados.nome));
  }
  function acabarFesta() {
    if (!festa.ativa) return;
    festa.parar();
    el.classList.remove("mn-festa");
    for (const o of [atacante.grupo, goleiro.grupo, bola, ...zagueiros.map((z) => z.grupo)]) o.visible = true;
  }

  /** Back to the start of a possession: choices, sign and celebration cleared. */
  /**
   * The match's presentation (dev, 2026-12-02), as the Mano a Mano's: `inicio` to `ate`, the
   * camera flying round the stadium down to the first possession's (mano-camera.js), the board
   * with both crests, teams and nicknames (`lados`). Less motion asked: no flight, the board.
   */
  function apresentar({ inicio, ate, lados, estadio = "", papel = estado.papel }) {
    if (estado.apresenta?.inicio === inicio) return;
    estado.apresenta = { inicio, ate };
    // the first possession's side (the server says who attacks first): the flight lands on it
    estado.papel = papel;
    el.dataset.papel = papel;
    el.querySelector(".mn-apresenta").innerHTML = htmlDaApresentacao(lados, estadio);
    letreiro("");
    mostrarParado();
    const fim = camDoDuelo(0, INICIO, 0);
    estado.animacao = (t) => {
      const a = estado.apresenta;
      if (!a) return;
      const k = entre(t, a.inicio, a.ate);
      // the board in from 0.2 s, out by 4 s (the goal clear for the last of the flight), on
      // the same clock as the camera
      const ver = suave(entre(k, 0.04, 0.09)) * (1 - suave(entre(k, 0.74, 0.8)));
      el.querySelector(".mn-apresenta").style.opacity = ver;
      el.classList.toggle("mn-apresentando", ver > 0);
      if (k >= 1) return sairDaApresentacao();
      if (calmo) return; // less motion asked: the first possession's camera, only the board
      const c = cameraDaApresentacao(k, { posicao: fim.pos, olhar: fim.olha });
      estado.cam = { pos: c.posicao, olha: c.olhar, hfov: fim.hfov };
      posicionarCamera();
    };
    estado.animacao(performance.now());
  }
  function sairDaApresentacao() {
    if (!estado.apresenta) return;
    estado.apresenta = null;
    el.classList.remove("mn-apresentando");
  }

  function reiniciar() {
    pedidoAtual?.();
    sairDaApresentacao();
    acabarFesta();
    estado.m = null;
    estado.tl = null;
    estado.tv = null;
    el.classList.remove("mn-na-tv");
    letreiro("");
    estado.animacao = null;
    mostrarParado();
  }

  /** Everyone at the possession's start, still (before the first `mostrar`). */
  function mostrarParado() {
    estado.rot = roteiro([]);
    correndoComBola(estado.rot.chegadas[0].atacante, 0);
    zagueiros.forEach((z, i) => zagueiroEsperando(z, ZAGUEIROS[i], 0));
    goleiroParado(0);
    estado.cam = camDoDuelo(0, INICIO, 0);
    posicionarCamera();
  }

  mostrarParado();
  ajustar();
  requestAnimationFrame(quadro);

  const api = {
    mostrar,
    apresentar,
    vestir,
    /** The match's stadium (mano-visual.js estadioDaPartida, plus `faixas`); the same one is kept. */
    estadio: trocarEstadio,
    festejar,
    reiniciar,
    placar,
    letreiro,
    dica,
    pedirDuelo,
    pedirChute,
    pedirDefesa,
    /** Close a choice still on screen (the server moved on): its promise resolves null. */
    cancelar() {
      pedidoAtual?.();
    },
    get papel() {
      return estado.papel;
    },
    destruir() {
      pedidoAtual?.();
      festa.parar();
      if (emTelaCheia()) document.exitFullscreen().catch(() => {});
      cena.traverse((o) => {
        o.geometry?.dispose();
        for (const mat of [].concat(o.material ?? [])) {
          mat.map?.dispose();
          mat.dispose();
        }
      });
      renderer.forceContextLoss();
      estado.destruida = true;
      observador.disconnect();
      document.removeEventListener("fullscreenchange", aoTelaCheia);
      renderer.dispose();
      el.innerHTML = "";
    },
    _interno: { THREE, cena, camera, renderer, estado, atacante, zagueiros, goleiro, bola, aplicar, posicionarCamera },
  };
  el.dataset.papel = papel;
  return api;
}
