// The stage every 3D game of the Geral stands on (Mano a Mano, Garrincha, Figurinha): the canvas
// and its HUD, the renderer, the sky and its three lights, the pitch, the goal, the clods, the
// stadium (swapped per match), the camera, the resize, the fullscreen button, the fade curtain
// and the frame loop. A game builds its own players, ball and shots on top of it (a Facade over
// Three.js: docs/features/figurinha.md, slice 0).
import * as THREE from "../vendor/three/three.module.js";
import { aplicarCeu, COR, montarEstadio, montarGol, montarGramado } from "./campo-3d.js";
import { criarTorroes } from "./juice-3d.js";

/**
 * Build the stage inside `el`.
 * @param {HTMLElement} el
 * @param {{classes?: string[], rotulo: string, neblina?: [number, number],
 *   sol?: {posicao: number[], alvo: number[], mapa: number, caixa: object}, ceuZ?: number}} opcoes
 *   `sol`: where the one shadow-casting sun stands and the box its shadow map covers.
 */
export function criarPalco(
  el,
  {
    classes = ["mn"],
    rotulo,
    neblina = [45, 170],
    sol: s = { posicao: [-30, 60, 50], alvo: [0, 0, 10], mapa: 1024, caixa: { left: -18, right: 18, top: 18, bottom: -18, near: 40, far: 120 } },
    ceuZ = 0,
    novo = false, // CORPO_NOVO's scene: neutral tone mapping, grass in relief, a crowd that does not flicker
  },
) {
  el.classList.add(...classes);
  el.innerHTML = `
    <canvas class="mn-canvas" aria-label="${rotulo}"></canvas>
    <div class="mn-cortina"></div>
    <div class="mn-hud"></div>
    <button type="button" class="mn-tela" aria-label="Tela cheia">⛶ tela cheia</button>
    <div class="mn-gire" role="status"><span class="lamp">Gire o celular</span></div>`;
  const canvas = el.querySelector(".mn-canvas");
  // The fade between moments (dev, 2026-11-27): dark at the end of one, back once the next is set
  // (or soon after, anyway).
  const cortinaEl = el.querySelector(".mn-cortina");
  let cortinaRelogio = null;
  const cortina = {
    el: cortinaEl,
    fechar() {
      if (cortinaEl.classList.contains("fechada")) return;
      cortinaEl.classList.add("fechada");
      clearTimeout(cortinaRelogio);
      cortinaRelogio = setTimeout(cortina.abrir, 1600);
    },
    abrir() {
      clearTimeout(cortinaRelogio);
      cortinaEl.classList.remove("fechada");
    },
    /** A cut: dark at once, then the fade in. */
    piscar() {
      cortinaEl.classList.add("fechada", "ja");
      void cortinaEl.offsetWidth;
      cortinaEl.classList.remove("ja");
      requestAnimationFrame(cortina.abrir);
    },
  };
  const hud = el.querySelector(".mn-hud");
  const botaoTela = el.querySelector(".mn-tela");
  botaoTela.hidden = !document.fullscreenEnabled;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  // Only the players, the ball and the goal cast shadows, from the one sun.
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  // Khronos PBR Neutral: highlights roll off instead of clipping, base colours (the kits) kept
  if (novo) renderer.toneMapping = THREE.NeutralToneMapping;
  const cena = new THREE.Scene();
  cena.background = new THREE.Color(COR.board);
  cena.fog = new THREE.Fog(COR.board, ...neblina);
  const hemi = new THREE.HemisphereLight(0xfff1d0, 0x1a2a1f, 1.4);
  cena.add(hemi);
  const sol = new THREE.DirectionalLight(0xffe6b0, 1.7);
  sol.position.set(...s.posicao);
  sol.target.position.set(...s.alvo);
  sol.castShadow = true;
  sol.shadow.mapSize.set(s.mapa, s.mapa);
  Object.assign(sol.shadow.camera, s.caixa);
  sol.shadow.bias = -0.0005;
  sol.shadow.normalBias = 0.02;
  cena.add(sol, sol.target);
  const contra = new THREE.DirectionalLight(0xd6e2ff, 0.8); // cool, from behind the goal: a rim on the players
  contra.position.set(40, 50, -60);
  cena.add(contra);

  const anisotropia = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const gramado = montarGramado(cena, anisotropia, { relevo: novo });
  cena.traverse((o) => o.isMesh && (o.receiveShadow = true));
  const { rede, gol: golMalha } = montarGol(cena, anisotropia);
  const torroes = criarTorroes(cena);
  // The stadium: the old one until the match's comes (visual-jogador.js estadioDaPartida).
  let estadio = montarEstadio(cena, {}, { suave: novo });
  let estadioChave = "{}";
  function trocarEstadio(cfg = {}) {
    const chave = JSON.stringify(cfg);
    if (chave === estadioChave) return;
    estadioChave = chave;
    estadio.descartar();
    estadio = montarEstadio(cena, cfg, { suave: novo });
    gramado.vestir(cfg);
    aplicarCeu(cena, { hemi, sol, contra }, estadio.ceu, ceuZ);
  }

  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 400);

  // ---- resize --------------------------------------------------------------------------------
  let posicionar = () => {};
  function ajustar() {
    const w = el.clientWidth;
    const h = el.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    posicionar();
  }
  const observador = new ResizeObserver(ajustar);
  observador.observe(el);

  // ---- fullscreen ----------------------------------------------------------------------------
  const emTelaCheia = () => document.fullscreenElement === el;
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

  // ---- loop ----------------------------------------------------------------------------------
  let destruido = false;
  /** Run `passo(agora)` every frame until `destruir`; one bad frame must not freeze the scene. */
  function rodar(passo) {
    function quadro() {
      if (destruido) return;
      try {
        passo(performance.now());
      } finally {
        requestAnimationFrame(quadro);
      }
    }
    requestAnimationFrame(quadro);
  }

  /** Render one frame: `zoom` narrows the lens (the strike's push-in), `tremor` jolts the
   * camera (the goal's shake); both are put back after. */
  function desenhar({ zoom = 1, tremor = 0 } = {}) {
    const fov = camera.fov;
    if (zoom !== 1) {
      camera.fov = (2 * Math.atan(Math.tan((fov * Math.PI) / 360) / zoom) * 180) / Math.PI;
      camera.updateProjectionMatrix();
    }
    if (tremor > 0) {
      const t = performance.now();
      const desvio = new THREE.Vector3(Math.sin(t * 0.091) * tremor, Math.cos(t * 0.077) * tremor * 0.7, 0).applyQuaternion(camera.quaternion);
      camera.position.add(desvio);
      renderer.render(cena, camera);
      camera.position.sub(desvio);
    } else renderer.render(cena, camera);
    if (zoom !== 1) {
      camera.fov = fov;
      camera.updateProjectionMatrix();
    }
  }

  return {
    el,
    canvas,
    hud,
    cortina,
    renderer,
    cena,
    camera,
    luzes: { hemi, sol, contra },
    anisotropia,
    gramado,
    rede,
    golMalha,
    torroes,
    /** The stadium on stage now (it changes with `trocarEstadio`). */
    estadio: () => estadio,
    trocarEstadio,
    emTelaCheia,
    /** What to redo when the size changes (the game's camera); `ajustar` runs it now. */
    aoAjustar(fn) {
      posicionar = fn;
    },
    ajustar,
    rodar,
    desenhar,
    /** Free the GPU and the page: the game stops its own timers first. */
    destruir() {
      if (emTelaCheia()) document.exitFullscreen().catch(() => {});
      cena.traverse((o) => {
        o.geometry?.dispose();
        for (const m of [].concat(o.material ?? [])) {
          m.map?.dispose();
          m.dispose();
        }
      });
      renderer.forceContextLoss();
      destruido = true;
      observador.disconnect();
      document.removeEventListener("fullscreenchange", aoTelaCheia);
      renderer.dispose();
      el.innerHTML = "";
    },
  };
}
