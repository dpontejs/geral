// Figurinha: the round's lances in 3D (docs/features/figurinha.md, "Lances em 3D"). Both teams on
// the pitch, each in its own kit; every lance is a script of data (roteiro-lance.js) played here on
// the shared stage (palco-3d.js) with the Garrincha's run and marking and the Mano's ball, net and
// rebounds. A TV camera from the side follows the ball (dev, 2026-12-04).
import * as THREE from "../vendor/three/three.module.js";
import { animarBatedor, animarGoleiro } from "./animacao-3d.js";
import { correr, marcar } from "./animacao-drible-3d.js";
import { alvoDoGoleiro, criarBola, encaixa, planejarVoo, porBola, sacudirRede } from "./bola-3d.js";
import { aplicarVisual, criarSombras, descansar, montarJogador as montarCapsulas, podarBonecos, uniforme, vestirJogador } from "./boneco-3d.js";
import { corpoLigado, pedirCorpoNovo } from "./corpo-novo.js";
import { criarFesta, tituloCampeao } from "./festa-3d.js";
import { planoMergulho } from "./mergulho-3d.js";
import { criarPalco } from "./palco-3d.js";
import { bolaEm as bolaDoRoteiro, posicaoEm } from "./roteiro-lance.js";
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
const GIRO = 9; // rad/s a man turns at most (no snapping round in a frame)
const TOQUE = 0.42; // s of a pass's or a first touch's leg swing, the ball leaving at 60% of it
const RAIO = 0.11; // m, the ball's
const TORNOZELO = 0.05; // m, a standing man's ankle off the grass
const _pe = new THREE.Vector3();

/** The angle from `a` to `b` the short way round. */
const volta = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));

/**
 * A touch of the right foot laid over the run's pose, `k` 0-1 through it: the leg back, then
 * through the ball and on; `forte` 1 for a pass, less for a first touch.
 */
function tocarNaBola(j, k, forte) {
  const p = j.partes;
  const atras = 0.55 * Math.sin(Math.PI * prender(k / 0.5, 0, 1));
  const frente = -1.05 * Math.sin(Math.PI * prender((k - 0.4) / 0.6, 0, 1));
  const w = Math.sin(Math.PI * k);
  p.pernaD.rotation.x += (forte * (atras + frente) - p.pernaD.rotation.x) * w;
  p.joelhoD.rotation.x += (Math.max(0.15, 1.3 * atras * forte) - p.joelhoD.rotation.x) * w;
  p.corpo.rotation.x += 0.1 * forte * w;
}

/**
 * Build the scene inside `el`. `aoLance(i, roteiro)` is told when a lance starts (the page puts the
 * score, the scorer's sticker and the line over it).
 */
// The dolls kept for the lances; past this, the oldest out of sight are let go (podarBonecos).
const TETO_BONECOS = 24;

export function criarCena(el, { aoLance = () => {}, aoDesfecho = () => {}, corpoNovo = corpoLigado() } = {}) {
  // with CORPO_NOVO, the modelled body; its shirt atlas at 512 px (the camera stays far)
  const montarJogador = (cores) => {
    const j = montarCapsulas(cores);
    if (corpoNovo) pedirCorpoNovo(j, { molde: 512 });
    return j;
  };
  const palco = criarPalco(el, {
    novo: corpoNovo,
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
    if (bonecos.has(chave)) {
      const b = bonecos.get(chave);
      bonecos.delete(chave); // to the end: the most recently used
      bonecos.set(chave, b);
      return b;
    }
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
    podarBonecos(bonecos, TETO_BONECOS, (v) => v.j);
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
      b.yaw = null;
      it.elenco[p.chave] = b;
    }
    it.tl = planejarChute(it, inicio + it.ini * 1000);
    letreiroEl.textContent = "";
    letreiroEl.classList.remove("on");
    rede.geometry.attributes.position.array.set(rede.userData.base);
    rede.geometry.attributes.position.needsUpdate = true;
    aoLance(i, it.roteiro);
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
    const bolaEm = new THREE.Vector3(...bolaDoRoteiro(r, ch.t));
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
      const esquerda = e.distanceTo(voo.chegada) < dd.distanceTo(voo.chegada);
      tl.contato = esquerda ? e : dd;
      tl.luva = (esquerda ? g.j.partes.cotoveloE : g.j.partes.cotoveloD).children[1]; // a catch rides it
      tl.encaixe = encaixa(lance, voo);
    }
    return tl;
  }

  const bolaEm = (it, t) => new THREE.Vector3(...bolaDoRoteiro(it.roteiro, t));
  // the ball rolls along the grass as it goes (turned about the axis across its way)
  const rolou = { onde: null, eixo: new THREE.Vector3(), q: new THREE.Quaternion() };
  function rolar(bola) {
    const b = bolaObj.bola;
    if (rolou.onde) {
      const dx = bola.x - rolou.onde.x;
      const dz = bola.z - rolou.onde.z;
      const n = Math.hypot(dx, dz);
      if (n > 1e-4 && n < 2) {
        rolou.q.setFromAxisAngle(rolou.eixo.set(dz / n, 0, -dx / n), n / RAIO);
        b.quaternion.premultiply(rolou.q);
      }
    }
    rolou.onde = bola.clone();
  }

  function pose(it, t, bola, agora) {
    const r = it.roteiro;
    const tl = it.tl;
    const dt = Math.min(0.05, (agora - antes) / 1000);
    const passes = r.bola.filter((e) => e.tipo === "passe");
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
      b.dist += v * dt;
      const vel = Math.min(1, v / CORRIDA);
      const paraBola = Math.atan2(bola.x - x, bola.z - z);
      // where he faces: where he runs, the ball when he is slow (a defender sooner, side on and
      // shuffling), and a man the ball is coming to opens up to it in the pass's last half second
      let quer = vel > PARADO ? Math.atan2(x - xa, z - za) : paraBola;
      if (p.lado === "defesa" && v < 2.5) quer = paraBola;
      const vem = passes.find((e) => e.para === p.chave && t > e.t + e.dur - 0.5 && t < e.t + e.dur + 0.2);
      if (vem) quer += prender(volta(quer, paraBola), -1.2, 1.2);
      b.yaw = b.yaw == null ? quer : b.yaw + prender(volta(b.yaw, quer), -GIRO * dt, GIRO * dt);
      let queda = 0;
      let baixa = 0;
      if (vel > PARADO) queda = correr(j, b.dist, vel, { calmo });
      else if (p.lado === "defesa") baixa = marcar(j, agora, { calmo }).baixa;
      else descansar(j);
      // the pass off his foot, and the first touch of the man it comes to
      const passa = passes.find((e) => e.de === p.chave && Math.abs(t - e.t) < TOQUE);
      if (passa) tocarNaBola(j, prender((t - passa.t) / TOQUE + 0.6, 0, 1), 1);
      else if (vem) tocarNaBola(j, prender((t - vem.t - vem.dur) / TOQUE + 0.6, 0, 1), 0.45);
      j.grupo.position.set(x, j.quadril + queda - baixa, z);
      j.grupo.rotation.y = b.yaw;
      if (baixa) {
        // marcar's crouch on the grass: the lowest of ankles and toes where a standing man's are
        j.grupo.updateMatrixWorld(true);
        const y = Math.min(...["tornozeloE", "tornozeloD"].flatMap((k) => [0, 0.13].map((dz) => _pe.set(0, 0, dz).applyMatrix4(j.partes[k].matrixWorld).y)));
        j.grupo.position.y += TORNOZELO * j.grupo.scale.y - y;
      }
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
        let posou = false;
        if (agora >= tl.tGolpe) {
          rolou.onde = null;
          porBola(bolaObj, agora, tl, { bolaEm: tl.bolaEm, fimVoo: tl.fimVoo, calmo });
          bola = bolaObj.bola.position.clone();
        } else if (r.origem === "jogada" && agora >= tl.t0) {
          // the free finish: the ball half a stride ahead of him towards goal as he runs onto it
          // (handed over from the script's), on the spot he strikes it as he winds up
          pose(it, t, bolaObj.bola.position.clone(), agora);
          posou = true;
          const corpo = it.elenco[r.chute.de].j.grupo.position;
          const frente = new THREE.Vector3(corpo.x, 0.11, corpo.z).addScaledVector(tl.d, 0.5);
          bola = bolaEm(it, t).lerp(frente, suave(prender((agora - tl.t0) / 200, 0, 1)));
          bola.lerp(tl.bolaEm, suave(prender((agora - tl.tGolpe + 450) / 330, 0, 1)));
          bolaObj.bola.position.copy(bola);
          rolar(bola);
        } else {
          bola = bolaEm(it, t);
          bolaObj.bola.position.copy(bola);
          rolar(bola);
        }
        if (!posou) pose(it, t, bola, agora);
        if (agora > tl.fimVoo) {
          sacudirRede(rede, tl.voo, r.resultado, (agora - tl.fimVoo) / 1000, { calmo });
          if (!letreiroEl.classList.contains("on")) {
            letreiroEl.textContent = LETREIROS[r.resultado] ?? "";
            letreiroEl.classList.add("on");
            aoDesfecho(i);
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
    _interno: { palco, bonecos, lista: () => lista, bola: bolaObj },
  };
}
