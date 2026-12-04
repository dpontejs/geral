// Figurinha: the round's lances in 3D (docs/features/figurinha.md, "Lances em 3D"). Both teams on
// the pitch, each in its own kit; every lance is a script of data (roteiro-lance.js) played here on
// the shared stage (palco-3d.js) with the Garrincha's run and marking and the Mano's ball, net and
// rebounds. A TV camera from the side follows the ball (dev, 2026-12-04).
import * as THREE from "../vendor/three/three.module.js";
import { prontoGoleiro } from "./animacao-3d.js";
import { correr, marcar } from "./animacao-drible-3d.js";
import { bolaDepois, criarBola, planejarVoo, sacudirRede } from "./bola-3d.js";
import { aplicarVisual, criarSombras, descansar, GOLEIRO_QUADRIL, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { criarPalco } from "./palco-3d.js";
import { visual } from "./visual-jogador.js";

const NUMERO = { GOL: 1, ZAG: 4, LAT: 2, MEI: 8, ATA: 9 }; // the back's number by position
const LETREIROS = { gol: "GOOOL", defesa: "DEFENDEU", trave: "NA TRAVE" };
const CORRIDA = 6.5; // m/s counted as a full run
const PARADO = 0.08; // under this share of a run, a man stands (or marks)

const suave = (k) => k * k * (3 - 2 * k);
const prender = (v, a, b) => Math.max(a, Math.min(b, v));

/** Where a script puts a player at `t`: eased between keyframes [t, x, z]. */
export function posicaoEm(quadros, t) {
  if (t <= quadros[0][0]) return [quadros[0][1], quadros[0][2]];
  for (let i = 1; i < quadros.length; i++) {
    const [t1, x1, z1] = quadros[i];
    const [t0, x0, z0] = quadros[i - 1];
    if (t <= t1) {
      const k = suave((t - t0) / (t1 - t0 || 1));
      return [x0 + (x1 - x0) * k, z0 + (z1 - z0) * k];
    }
  }
  const u = quadros[quadros.length - 1];
  return [u[1], u[2]];
}

/**
 * Build the scene inside `el`. `aoLance(i, roteiro)` is told when a lance starts (the page puts the
 * score, the scorer's sticker and the line over it).
 */
export function criarCena(el, { aoLance = () => {} } = {}) {
  const palco = criarPalco(el, {
    classes: ["mn", "fg-cena"],
    rotulo: "Lances da rodada do Figurinha",
    neblina: [70, 220],
    sol: { posicao: [-30, 60, 57], alvo: [0, 0, 17], mapa: 2048, caixa: { left: -26, right: 26, top: 30, bottom: -30, near: 30, far: 140 } },
    ceuZ: 10,
  });
  const { cena, camera, hud, rede } = palco;
  const calmo = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  hud.insertAdjacentHTML("beforeend", '<div class="fg-letreiro lamp" aria-live="polite"></div>');
  const letreiroEl = hud.querySelector(".fg-letreiro");
  const sombras = criarSombras(cena);
  const bolaObj = criarBola();
  cena.add(bolaObj.bola);
  sombras.bola(bolaObj.malha);

  // ---- the players: one doll per card and kit, made on demand, hidden when out of a lance ----
  const bonecos = new Map();
  let cartas = {};
  function boneco(id, kit, goleiro) {
    const chave = `${kit[0]}:${kit[1]}:${goleiro ? "g" : "j"}:${id}`;
    if (bonecos.has(chave)) return bonecos.get(chave);
    const papel = goleiro ? "goleiro" : "batedor";
    const j = montarJogador({ camisa: 0xffffff, calcao: 0x111111, meia: 0xffffff, luvas: goleiro ? 0xffffff : null });
    aplicarVisual(j, visual(id, 0, papel));
    const roupa = uniforme({ time: kit[0], uniforme: kit[1] }, papel);
    const carta = cartas[id];
    if (roupa) vestirJogador(j, roupa, goleiro ? 1 : NUMERO[carta?.posicao] ?? 7);
    j.grupo.rotation.order = "YXZ";
    j.grupo.visible = false;
    cena.add(j.grupo);
    sombras.seguir(j);
    const b = { j, dist: 0 };
    bonecos.set(chave, b);
    return b;
  }

  // ---- the lances on the clock ----
  let lista = []; // [{roteiro, kits: {ataque, defesa}, ini (s from the start), elenco: {id: boneco}, plano}]
  let inicio = 0; // performance.now() of the first lance
  let atual = -1;
  let acabou = null;
  let antes = 0;

  /** Play `itens` = [{roteiro, kits: {ataque: [slug, lado], defesa: [...]}}] from `desde` (page clock). */
  function tocar(itens, { desde = performance.now(), cartas: c = {} } = {}) {
    cartas = c;
    let ini = 0;
    lista = itens.map((it) => {
      const item = { ...it, ini, elenco: {}, plano: null };
      ini += it.roteiro.duracao;
      return item;
    });
    inicio = desde;
    atual = -1;
    return new Promise((resolve) => (acabou = resolve));
  }

  /** The next lance now (the page's "Pular"). */
  function pular() {
    const agora = (performance.now() - inicio) / 1000;
    const prox = lista.find((it) => it.ini > agora);
    inicio -= ((prox ? prox.ini : lista.length ? lista[lista.length - 1].ini + lista[lista.length - 1].roteiro.duracao : 0) - agora) * 1000;
  }

  function entrar(i) {
    for (const b of bonecos.values()) b.j.grupo.visible = false;
    const it = lista[i];
    for (const p of it.roteiro.jogadores) {
      const b = boneco(p.id, it.kits[p.lado], p.goleiro);
      b.j.grupo.visible = true;
      b.dist = 0;
      it.elenco[p.id] = b;
    }
    it.plano = null;
    letreiroEl.textContent = "";
    letreiroEl.classList.remove("on");
    rede.geometry.attributes.position.array.set(rede.userData.base);
    rede.geometry.attributes.position.needsUpdate = true;
    aoLance(i, it.roteiro);
  }

  /** The foot of a player at `t` (the ball at his feet, a step ahead of him). */
  function pe(it, id, t) {
    const p = it.roteiro.jogadores.find((j) => j.id === id);
    if (!p) return new THREE.Vector3(0, 0.11, 11);
    const [x, z] = posicaoEm(p.quadros, t);
    const [xa, za] = posicaoEm(p.quadros, t - 0.05);
    const dx = x - xa;
    const dz = z - za;
    const n = Math.hypot(dx, dz);
    const f = n > 0.001 ? 0.45 / n : 0;
    return new THREE.Vector3(x + dx * f, 0.11, z + dz * f - (n > 0.001 ? 0 : 0.4));
  }

  function bolaEm(it, t) {
    const r = it.roteiro;
    const ch = r.chute;
    if (t >= ch.t) {
      if (!it.plano) {
        const lance = { onde: ch.alvo, resultado: r.resultado, chute: { curva: ch.curva, trajetoria: r.origem === "falta" ? "curva" : null } };
        it.plano = planejarVoo(lance, pe(it, ch.de, ch.t), { falta: r.origem === "falta", ms: ch.dur * 1000 });
      }
      const k = (t - ch.t) / ch.dur;
      if (k < 1) return it.plano.curva.getPoint(k * it.plano.fim);
      return bolaDepois(it.plano, r.resultado, t - ch.t - ch.dur, calmo);
    }
    let ev = r.bola[0];
    for (const e of r.bola) if (e.t <= t) ev = e;
    if (ev.tipo === "parada") return new THREE.Vector3(ev.x, 0.11, ev.z);
    if (ev.tipo === "com") return pe(it, ev.quem, t);
    const k = prender((t - ev.t) / ev.dur, 0, 1);
    const p = pe(it, ev.de, ev.t).lerp(pe(it, ev.para, ev.t + ev.dur), k);
    p.y = 0.11 + Math.sin(Math.PI * k) * 0.18;
    return p;
  }

  function pose(it, t, bola, agora) {
    const r = it.roteiro;
    for (const p of r.jogadores) {
      const b = it.elenco[p.id];
      const j = b.j;
      if (p.goleiro) {
        descansar(j);
        const g = r.goleiro;
        let x = prender(bola.x * 0.22, -2.4, 2.4);
        j.grupo.rotation.set(0, 0, 0);
        prontoGoleiro(j, 1);
        let y = GOLEIRO_QUADRIL;
        if (g && t > g.t) {
          // the dive to his side (or up, staying central): out over half a second, then down
          const k = suave(prender((t - g.t) / 0.5, 0, 1));
          x += g.lado * 1.9 * k;
          j.grupo.rotation.z = -g.lado * 1.2 * k;
          y += 0.45 * Math.sin(Math.PI * Math.min(1, k * 1.1)) - (g.lado ? 0.5 * k : 0);
        }
        j.grupo.position.set(x, y, 0.8);
        continue;
      }
      const [x, z] = posicaoEm(p.quadros, t);
      const [xa, za] = posicaoEm(p.quadros, Math.max(0, t - 0.04));
      const v = Math.hypot(x - xa, z - za) / 0.04;
      b.dist += v * Math.min(0.05, (agora - antes) / 1000);
      const vel = Math.min(1, v / CORRIDA);
      let queda = 0;
      if (vel > PARADO) queda = correr(j, b.dist, vel, { calmo });
      else if (p.lado === "defesa") marcar(j, agora, { calmo });
      else descansar(j);
      j.grupo.position.set(x, j.quadril + queda, z);
      j.grupo.rotation.y = vel > PARADO ? Math.atan2(x - xa, z - za) : Math.atan2(bola.x - x, bola.z - z);
    }
  }

  // the TV camera: from the side of the pitch, a little ahead, following the ball (smoothed)
  const alvoCam = new THREE.Vector3(0, 0.6, 18);
  const quer = new THREE.Vector3();
  function seguir(bola, k = 0.08) {
    quer.set(bola.x * 0.6, 0.6, Math.max(6, bola.z * 0.85));
    alvoCam.lerp(quer, k);
    camera.position.set(alvoCam.x + 17, 8.5, alvoCam.z + 3);
    camera.lookAt(alvoCam);
  }

  palco.aoAjustar(() => {
    camera.aspect = (el.clientWidth || 16) / (el.clientHeight || 9);
    camera.updateProjectionMatrix();
  });

  function passo(agora) {
    const t0 = (agora - inicio) / 1000;
    if (lista.length) {
      let i = lista.findIndex((it) => t0 >= it.ini && t0 < it.ini + it.roteiro.duracao);
      if (i < 0 && t0 >= lista[lista.length - 1].ini + lista[lista.length - 1].roteiro.duracao) {
        i = lista.length - 1;
        acabou?.();
        acabou = null;
      }
      if (i >= 0) {
        const it = lista[i];
        if (i !== atual) {
          atual = i;
          entrar(i);
          seguir(bolaEm(it, 0), 1);
        }
        const t = Math.min(t0 - it.ini, it.roteiro.duracao);
        const bola = bolaEm(it, t);
        bolaObj.bola.position.copy(bola);
        pose(it, t, bola, agora);
        const r = it.roteiro;
        if (it.plano && t > r.chute.t + r.chute.dur) {
          sacudirRede(rede, it.plano, r.resultado, t - r.chute.t - r.chute.dur, { calmo });
          if (!letreiroEl.classList.contains("on")) {
            letreiroEl.textContent = LETREIROS[r.resultado] ?? "";
            letreiroEl.classList.add("on");
          }
        }
        seguir(bola);
      }
    }
    antes = agora;
    sombras.atualizar();
    palco.desenhar();
  }
  palco.rodar(passo);
  palco.ajustar();

  return {
    tocar,
    pular,
    destruir() {
      acabou = null;
      palco.destruir();
    },
    _interno: { palco, bonecos, lista: () => lista },
  };
}
