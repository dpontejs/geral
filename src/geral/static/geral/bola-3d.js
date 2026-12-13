// The shared ball (Mano a Mano and Garrincha): its mesh, its flight to the goal and what it does
// after (in the net, saved, off the frame, wide), and the net shaking on a goal. Taken out of
// mano-cena.js without changing a pixel. World: metres, goal line on z = 0 (campo-3d.js).
// Contract coordinates (0-1000) are the goal as the kicker sees it: x = 0 is his left (world
// -x), y = 0 the ground, y = 1000 the crossbar.
import * as THREE from "../vendor/three/three.module.js";
import { ALCANCE, encaixa, entre, frango, NO_PE, prender, sorteio, suave } from "./animacao-3d.js";

export { encaixa, frango }; // the scenes take them with the ball
import { EIXO_Z } from "./boneco-3d.js";
import { COR, folgaDaRede, fundoDaRede, GOL } from "./campo-3d.js";
import { relogio } from "./mergulho-3d.js";

export const DIST_BARREIRA = 9.15;

/** Contract (0-1000, as the kicker sees it) -> world point on the goal plane. */
export function golParaMundo(x, y, z = 0) {
  return new THREE.Vector3(-GOL.meia + (2 * GOL.meia * x) / 1000, (GOL.altura * y) / 1000, z);
}

/** World point on the goal plane -> contract coordinates (not clamped). */
export function mundoParaGol(p) {
  return [((p.x + GOL.meia) / (2 * GOL.meia)) * 1000, (p.y / GOL.altura) * 1000];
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

/** The ball: `bola` is placed, squashed and stretched along its flight; `malha` spins inside. */
export function criarBola() {
  const bola = new THREE.Group();
  // Dark patches round the icosahedron's twelve corners (a classic ball): the spin reads.
  const geo = new THREE.IcosahedronGeometry(0.13, 2);
  const cantos = new THREE.IcosahedronGeometry(1, 0);
  const pos = geo.attributes.position;
  const quinas = [];
  for (let i = 0; i < cantos.attributes.position.count; i++) quinas.push(new THREE.Vector3().fromBufferAttribute(cantos.attributes.position, i).normalize());
  const cores = new Float32Array(pos.count * 3);
  const [a, b, c, centro] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  for (let f = 0; f < pos.count; f += 3) {
    centro.addVectors(a.fromBufferAttribute(pos, f), b.fromBufferAttribute(pos, f + 1)).add(c.fromBufferAttribute(pos, f + 2)).normalize();
    const gomo = quinas.some((q) => q.dot(centro) > 0.95);
    for (let k = 0; k < 3; k++) cores.set(gomo ? [0.12, 0.12, 0.13] : [1, 1, 1], (f + k) * 3);
  }
  geo.setAttribute("color", new THREE.BufferAttribute(cores, 3));
  const malha = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: COR.giz, roughness: 0.55, flatShading: true, vertexColors: true }));
  malha.castShadow = true;
  bola.add(malha);
  return { bola, malha };
}

/**
 * The flight of `lance` ({onde, resultado, chute}) from `origem` (world), `ms` long: the curve,
 * how much of it is flown (a wall stops it), where and how fast it arrives. `zParede`: the wall
 * stands on that z (the Garrincha's men by the line), not DIST_BARREIRA from the ball.
 */
export function planejarVoo(lance, origem, { falta = false, ms, zParede = null }) {
  origem = origem.clone();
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
      if (zParede != null ? p.z <= zParede : Math.hypot(p.x - origem.x, p.z - origem.z) >= DIST_BARREIRA - 0.25) {
        fim = u;
        break;
      }
    }
  }
  const chegada = curva.getPoint(fim);
  if (lance.resultado === "barreira") chegada.y = Math.min(chegada.y, 1.9);
  const tangente = curva.getTangent(fim);
  const velocidade = (curva.getLength() * fim) / (ms / 1000);
  return { curva, fim, chegada, tangente, velocidade, origem };
}

/** Where the ball is `dt` seconds after it arrives, by outcome. */
export function bolaDepois(plano, resultado, dt, calmo = false) {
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
  if (resultado === "gol") return bolaNaRede(plano, dt, calmo).bola;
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
    // which way off the wall: drawn from where the ball hit it, the same in both browsers
    barreira: [sorteio(c) * 2 - 1, 2.6, 0],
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

// A goal in the net (dev, 2026-12-02: the net gives): the ball flies on to the back panel,
// pushes a pocket into it (out and back, a beat), then drops inside, riding the net all along.
const RAIO = 0.13;
const BOLSO = 0.09; // s to the pocket's deepest

/** When (s after arriving) and where (its centre) a goal's ball meets the back of the net. */
export function naRede(plano) {
  const { chegada: c, tangente: v, velocidade } = plano;
  const fundo = fundoDaRede(c.x, c.y) + RAIO;
  const s = Math.max(0, c.z - fundo) / Math.max(0.2, -v.z);
  const ponto = c.clone().addScaledVector(v, s);
  // where the net is free to give: a corner's ball is guided off the side net into the back
  ponto.x = prender(ponto.x, -GOL.meia + 0.5, GOL.meia - 0.5);
  ponto.y = prender(ponto.y, 0.11, GOL.altura - 0.4); // a grounder stays down: the net gives less there
  ponto.z = fundoDaRede(ponto.x, ponto.y) + RAIO;
  // the harder it comes, the deeper the pocket
  return { toque: s / Math.max(1, velocidade), ponto, fundo: prender(velocidade * 0.03, 0.3, 0.7) };
}

/**
 * The goal's ball `dt` s after arriving ({bola, centro: [x, y], fundo}): `centro` is where the
 * net is pushed and `fundo` how far, the ball riding it; before it reaches the net, a straight
 * line from where the flight landed. With `calmo` the pocket is shallower.
 */
function bolaNaRede(plano, dt, calmo = false) {
  const { toque, ponto, fundo: forca } = naRede(plano);
  const A = forca * (calmo ? 0.4 : 1);
  if (dt <= toque) {
    const k = toque > 0 ? dt / toque : 1;
    return { bola: plano.chegada.clone().lerp(ponto, k), centro: [ponto.x, ponto.y], fundo: 0 };
  }
  const tau = dt - toque;
  const v = plano.tangente;
  // It slides on a little along the net, then gravity takes it to the bottom (one small bounce).
  const deslize = (1 - Math.exp(-tau / 0.12)) * 0.12 * plano.velocidade * 0.1;
  const x = prender(ponto.x + v.x * deslize, -GOL.meia + RAIO, GOL.meia - RAIO);
  let y = ponto.y + v.y * deslize - 4.9 * tau * tau;
  if (y < 0.11) {
    const tChao = Math.sqrt(Math.max(0, ponto.y - 0.11) / 4.9);
    const d = tau - tChao;
    const sobe = 9.8 * tChao * 0.3;
    y = Math.max(0.11, 0.11 + sobe * d - 4.9 * d * d);
  }
  y = Math.min(y, GOL.altura - RAIO);
  const fundo = A * (tau / BOLSO) * Math.exp(1 - tau / BOLSO);
  // the net is tied to the frame: near it, it gives less, and so does the ball
  return { bola: new THREE.Vector3(x, y, fundoDaRede(x, y) + RAIO - fundo * folgaDaRede(x, y, RAIO)), centro: [x, y], fundo };
}

/** The net (montarGol's `rede`) `dt` s after the ball arrives: a goal's pocket, else at rest. */
export function sacudirRede(rede, plano, resultado, dt, { calmo = false } = {}) {
  const arr = rede.geometry.attributes.position.array;
  const base = rede.userData.base;
  const folga = rede.geometry.userData.folga;
  const { centro, fundo } = resultado === "gol" ? bolaNaRede(plano, dt, calmo) : { fundo: 0 };
  if (!fundo) arr.set(base);
  else {
    const [cx, cy] = centro;
    const cz = fundoDaRede(cx, cy);
    for (let i = 0; i < arr.length; i += 3) {
      const d2 = (base[i] - cx) ** 2 + (base[i + 1] - cy) ** 2 + (base[i + 2] - cz) ** 2;
      const k = fundo * folga[i / 3] * Math.exp(-d2 / 0.6);
      // the cords gather into the pocket: it reads head-on too, from the kicker's camera
      arr[i] = base[i] + (cx - base[i]) * 0.5 * k;
      arr[i + 1] = base[i + 1] + (cy - base[i + 1]) * 0.5 * k;
      arr[i + 2] = base[i + 2] - k;
    }
  }
  rede.geometry.attributes.position.needsUpdate = true;
}

/** Where the keeper dives to for `lance` (its `defesa.lado`) on the flight `plano`. */
export function alvoDoGoleiro(lance, plano) {
  const lado = lance.defesa.lado;
  const s = lado === "esquerda" ? -1 : lado === "direita" ? 1 : 0;
  const alcance = ALCANCE;
  if (lance.resultado === "defesa" || frango(lance, plano)) {
    const c = plano.chegada.clone();
    c.x = prender(c.x, -alcance - 0.3, alcance + 0.3);
    return c;
  }
  if (s === 0) return new THREE.Vector3(0, 2.05, 0.45);
  const bolaDoLado = Math.sign(plano.chegada.x) === s;
  return new THREE.Vector3(s * alcance, bolaDoLado ? Math.min(Math.max(plano.chegada.y, 0.4), 2.1) : 1.0, 0.45);
}

const GIRO = 9; // rad over the flight: a turn and a half, slow enough to read (a real one blurs)

/**
 * The ball's spin (its mesh's Euler x, y, z) `k` (0-1) through the flight and `dt` s after it
 * lands: topspin on a drive, backspin on a chip, sidespin with the bend; after, it rolls on a
 * little and stops. Pure, so no frame rate shows in it.
 */
export function giroDaBola(lance, k, dt = 0) {
  const sentido = lance?.chute?.cavadinha ? 0.6 : -1;
  const lado = (lance?.chute?.curva ?? 0.15) * 0.6;
  const depois = 2.5 * (1 - Math.exp(-2 * Math.max(0, dt)));
  return [sentido * (GIRO * k + depois), 0, lado * (GIRO * k + depois * 0.3)];
}

// The spin in the world's frame: the mesh undoes the group's turn along the flight (that
// turn jumps at release and landing, and rolls the ball over the arc's top).
const eulerGiro = new THREE.Euler();
const qGiro = new THREE.Quaternion();
function girar(malha, bola, lance, k, dt) {
  bola.updateMatrix();
  qGiro.setFromEuler(eulerGiro.set(...(lance ? giroDaBola(lance, k, dt) : [0, 0, 0])));
  malha.quaternion.copy(bola.quaternion).invert().multiply(qGiro);
}

/**
 * The ball `{bola, malha}` at `t` (ms) of a kick's timeline `tl` ({lance, tGolpe, voo, lento,
 * contato, mergulho}), kicked from `bolaEm` and arriving at `fimVoo`. Returns the phase it is
 * in ("antes" the strike, "golpe" on the boot, "voo", "depois") and, after, the seconds since
 * it arrived on the keeper's clock (`dt`), for the caller's net, bursts and shake.
 */
export function porBola({ bola, malha }, t, tl, { bolaEm, fimVoo, calmo = false }) {
  if (!tl.lance || t < tl.tGolpe) {
    bola.position.copy(bolaEm);
    bola.quaternion.identity();
    girar(malha, bola, null, 0, 0);
    bola.scale.set(1, 1, 1);
    return { fase: "antes" };
  }
  const { voo, lento } = tl;
  // The ball squashes on the boot for a moment, then flies stretched along its path, the
  // stretch easing as it slows; the flight itself still lands at fimVoo.
  const tSai = tl.tGolpe + Math.min(NO_PE * lento, (fimVoo - tl.tGolpe) * 0.15);
  if (t < tSai) {
    bola.position.copy(bolaEm);
    bola.quaternion.identity();
    girar(malha, bola, null, 0, 0);
    // (less motion asked: no squash; the same moment on the boot)
    const e = calmo ? 0 : Math.sin(Math.PI * Math.min(1, (t - tl.tGolpe) / Math.max(1, tSai - tl.tGolpe)));
    bola.position.y -= 0.035 * e;
    bola.scale.set(1 + 0.35 * e, 1 - 0.32 * e, 1 + 0.35 * e);
    return { fase: "golpe" };
  }
  if (t <= fimVoo) {
    const k = entre(t, tSai, fimVoo);
    const u = k * voo.fim;
    bola.position.copy(voo.curva.getPoint(u));
    // A save: the last stretch bends into the glove (a hand's breadth, not a swerve); a chip
    // drops into his arms from its top, in front of his face, not through his head.
    const encaixe = Boolean(tl.contato && tl.lance.chute?.cavadinha);
    if (tl.contato) bola.position.addScaledVector(tl.contato.clone().sub(voo.chegada), suave(entre(k, encaixe ? 0.25 : 0.55, 1)));
    // a howler: it brushes the glove at the end and dips under it (or over a low one)
    else if (frango(tl.lance, voo)) bola.position.y += (voo.chegada.y > 0.5 ? -0.12 : 0.1) * Math.sin(Math.PI * entre(k, 0.85, 1));
    bola.quaternion.setFromUnitVectors(EIXO_Z, voo.curva.getTangent(u));
    const e = calmo ? 1 : 1.08 + (tl.lance.chute?.cavadinha ? 0.2 : 0.5) * Math.exp(-4 * k);
    bola.scale.set(1 / Math.sqrt(e), 1 / Math.sqrt(e), e);
    girar(malha, bola, tl.lance, k, 0);
    return { fase: "voo" };
  }
  // A save holds the ball in the glove for a beat (the keeper's clock), then it bounces off; a
  // chip caught in the middle stays in his hands (dev, 2026-12-04), and so does a ball he
  // catches (encaixa): it rides the glove (`tl.luva`, when the scene gave it) as he lands.
  const dt = Math.max(0, relogio(t, tl.mergulho) - fimVoo) / 1000 / tl.lento;
  if (tl.contato && (tl.lance.chute?.cavadinha || tl.encaixe)) {
    bola.quaternion.identity();
    bola.scale.set(1, 1, 1);
    if (tl.luva) tl.luva.getWorldPosition(bola.position);
    else bola.position.copy(tl.contato);
    girar(malha, bola, null, 0, 0);
    return { fase: "depois", dt };
  }
  bola.quaternion.identity();
  bola.scale.set(1, 1, 1);
  bola.position.copy(bolaDepois(tl.contato ? { ...voo, chegada: tl.contato } : voo, tl.lance.resultado, dt, calmo));
  girar(malha, bola, tl.lance, 1, dt);
  return { fase: "depois", dt };
}
