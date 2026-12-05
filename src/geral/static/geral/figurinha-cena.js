// Figurinha: the round's lances in 3D (docs/features/figurinha.md, "Lances em 3D"). Both teams on
// the pitch, each in its own kit; every lance is a script of data (roteiro-lance.js) played here on
// the shared stage (palco-3d.js) with the Garrincha's run and marking and the Mano's ball, net and
// rebounds. A TV camera from the side follows the ball (dev, 2026-12-04).
import * as THREE from "../vendor/three/three.module.js";
import { animarBatedor, animarGoleiro } from "./animacao-3d.js";
import { correr, marcar } from "./animacao-drible-3d.js";
import { alvoDoGoleiro, criarBola, planejarVoo, porBola, sacudirRede } from "./bola-3d.js";
import { aplicarVisual, criarSombras, descansar, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { criarFesta, tituloCampeao } from "./festa-3d.js";
import { planoMergulho } from "./mergulho-3d.js";
import { criarPalco } from "./palco-3d.js";
import { visual } from "./visual-jogador.js";

const NUMERO = { GOL: 1, ZAG: 4, LAT: 2, MEI: 8, ATA: 9 }; // the back's number by position
const LETREIROS = { gol: "GOOOL", defesa: "DEFENDEU", trave: "NA TRAVE" };
const CORRIDA = 6.5; // m/s counted as a full run
const PARADO = 0.08; // under this share of a run, a man stands (or marks)

// The strike (dev, 2026-12-04): a move ends in the Garrincha's free finish, on the run; a free
// kick or a penalty in the Mano a Mano's run-up and strike. Both keepers dive as the Mano's.
const PASSOS_LIVRE = 900; // ms before the strike the free finish takes the scorer over
const PASSOS_PARADA = 1500; // ms of the set piece's run-up
const LADOS = { "-1": "esquerda", 1: "direita", 0: "fica" };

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
  function boneco(quem, id, kit, goleiro) {
    const chave = `${kit[0]}:${kit[1]}:${goleiro ? "g" : "j"}:${quem}:${id}`;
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

  // ---- the champion lifts the cup at the end (festa-3d.js, as in the Mano and the Garrincha) ----
  const festa = criarFesta(THREE, {
    cena,
    camera,
    calmo,
    descansar,
    jogador({ papel, time, uniforme: u, visual: v }) {
      const j = montarJogador({ camisa: 0xffffff, calcao: 0x111111, meia: 0xffffff, luvas: papel === "goleiro" ? 0xffffff : null });
      sombras.seguir(j);
      aplicarVisual(j, v);
      const roupa = uniforme({ time, uniforme: u }, papel);
      if (roupa) vestirJogador(j, roupa, v?.numero ?? null);
      return j;
    },
  });
  /** {time: kit slug, uniforme: "casa" | "fora", nome, semente}: the lances stop, the cup goes up. */
  function festejar({ time, uniforme: u = "casa", nome, semente }) {
    lista = [];
    acabou = null;
    for (const b of bonecos.values()) b.j.grupo.visible = false;
    bolaObj.bola.visible = false;
    festa.comecar({ time, uniforme: u, semente, goleiro: `${semente}:goleiro` });
    letreiroEl.textContent = tituloCampeao(nome);
    letreiroEl.classList.add("on", "fg-letreiro-festa");
  }

  // ---- the lances on the clock ----
  let lista = []; // [{roteiro, kits: {ataque, defesa}, ini (s from the start), elenco: {id: boneco}, tl}]
  let inicio = 0; // performance.now() of the first lance
  let atual = -1;
  let acabou = null;
  let antes = 0;

  /** Play `itens` = [{roteiro, kits: {ataque: [slug, lado], defesa: [...]}}] from `desde` (page clock). */
  function tocar(itens, { desde = performance.now(), cartas: c = {} } = {}) {
    cartas = c;
    let ini = 0;
    lista = itens.map((it) => {
      const item = { ...it, ini, elenco: {}, tl: null };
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
      const b = boneco(p.chave, p.id, it.kits[p.lado], p.goleiro);
      b.j.grupo.visible = true;
      b.dist = 0;
      it.elenco[p.chave] = b;
    }
    it.tl = planejarChute(it, inicio + it.ini * 1000);
    letreiroEl.textContent = "";
    letreiroEl.classList.remove("on");
    rede.geometry.attributes.position.array.set(rede.userData.base);
    rede.geometry.attributes.position.needsUpdate = true;
    aoLance(i, it.roteiro);
  }

  /** The foot of a player at `t` (the ball at his feet, a step ahead of him). */
  function pe(it, chave, t) {
    const p = it.roteiro.jogadores.find((j) => j.chave === chave);
    if (!p) return new THREE.Vector3(0, 0.11, 11);
    const [x, z] = posicaoEm(p.quadros, t);
    const [xa, za] = posicaoEm(p.quadros, t - 0.05);
    const dx = x - xa;
    const dz = z - za;
    const n = Math.hypot(dx, dz);
    const f = n > 0.001 ? 0.45 / n : 0;
    return new THREE.Vector3(x + dx * f, 0.11, z + dz * f - (n > 0.001 ? 0 : 0.4));
  }

  /**
   * The strike's timeline (animacao-3d.js `tl`, page clock in ms) for lance `it`: the scorer's run
   * and strike, the ball's flight (bola-3d.js) and the keeper's dive (mergulho-3d.js).
   */
  function planejarChute(it, base) {
    const r = it.roteiro;
    const ch = r.chute;
    const parada = r.origem !== "jogada";
    const tGolpe = base + ch.t * 1000;
    const t0 = parada ? base : tGolpe - PASSOS_LIVRE;
    const bolaEm = pe(it, ch.de, ch.t);
    const d = new THREE.Vector3(-bolaEm.x, 0, -bolaEm.z).normalize();
    const direita = new THREE.Vector3(-d.z, 0, d.x);
    const [xi, zi] = posicaoEm(r.jogadores.find((j) => j.chave === ch.de).quadros, (t0 - base) / 1000);
    const lance = {
      onde: ch.alvo,
      resultado: r.resultado,
      chute: { alvo: ch.alvo, curva: ch.curva, trajetoria: r.origem === "falta" ? "curva" : undefined, barra: 500 },
      defesa: { lado: LADOS[r.goleiro?.lado ?? 0] },
    };
    const ms = ch.dur * 1000;
    const voo = planejarVoo(lance, bolaEm, { falta: r.origem === "falta", ms });
    const autor = it.elenco[ch.de].j;
    const tl = {
      t0,
      tChute: tGolpe - (parada ? 600 : 250),
      tGolpe,
      tPrevisto: tGolpe,
      antecipa: Math.min(320, (tGolpe - t0) * 0.2),
      tArma: tGolpe - 230,
      tTipo: t0,
      lance,
      lento: 1,
      d,
      inicio: new THREE.Vector3(xi, autor.quadril, zi),
      plantio: bolaEm.clone().addScaledVector(d, -0.14).addScaledVector(direita, -0.1),
      voo,
      bolaEm,
      fimVoo: tGolpe + ms * voo.fim,
      ...(parada ? {} : { conjunto: "livre", limpo: true, pe: bolaEm.clone() }),
    };
    tl.alvoGoleiro = alvoDoGoleiro(lance, voo);
    tl.mergulho = planoMergulho({ tGolpe, chegada: tl.fimVoo, lento: 1, defesa: r.resultado === "defesa" });
    const g = r.goleiro && it.elenco[r.goleiro.chave];
    if (g && r.resultado === "defesa") {
      // the ball meets the glove nearer it at the touch (the Garrincha's luvaNoToque)
      const rot = g.j.grupo.rotation.clone();
      animarGoleiro(g.j, tl.mergulho.toque, tl, { bolaEm });
      g.j.grupo.updateMatrixWorld(true);
      const [e, dd] = [g.j.partes.cotoveloE, g.j.partes.cotoveloD].map((c) => c.children[1].getWorldPosition(new THREE.Vector3()));
      g.j.grupo.rotation.copy(rot);
      tl.contato = e.distanceTo(voo.chegada) < dd.distanceTo(voo.chegada) ? e : dd;
    }
    return tl;
  }

  function bolaEm(it, t) {
    const r = it.roteiro;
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
    const tl = it.tl;
    for (const p of r.jogadores) {
      const b = it.elenco[p.chave];
      const j = b.j;
      if (p.goleiro) {
        animarGoleiro(j, agora, tl, { calmo, bolaEm: tl.bolaEm });
        continue;
      }
      if (p.chave === r.chute.de && agora >= tl.t0) {
        animarBatedor(j, agora, tl, { calmo });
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
  seguir(new THREE.Vector3(0, 0.6, 18), 1); // the TV's view from the start, never the stage's default

  function passo(agora) {
    const t0 = (agora - inicio) / 1000;
    if (festa.ativa) festa.aplicar(agora);
    else if (lista.length) {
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
        const r = it.roteiro;
        const tl = it.tl;
        let bola;
        if (agora >= tl.tGolpe) {
          porBola(bolaObj, agora, tl, { bolaEm: tl.bolaEm, fimVoo: tl.fimVoo, calmo });
          bola = bolaObj.bola.position.clone();
        } else {
          bola = bolaEm(it, t);
          bolaObj.bola.position.copy(bola);
        }
        pose(it, t, bola, agora);
        if (agora > tl.fimVoo) {
          sacudirRede(rede, tl.voo, r.resultado, (agora - tl.fimVoo) / 1000, { calmo });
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
    festejar,
    destruir() {
      acabou = null;
      festa.parar();
      palco.destruir();
    },
    _interno: { palco, bonecos, lista: () => lista },
  };
}
