// Figurinha: a lance of the engine (geral/games/figurinha/partida.py Lance) as a script of data the
// 3D scene plays (figurinha-cena.js): keyframes [t (s), x, z] per player, the ball's events and the
// shot. Pure and seeded, so every browser shows the same lance (dev, 2026-12-04: the script as data).
// World of the Mano: goal line z = 0, mouth x from -3.66 to 3.66, the pitch towards +z; the team
// in possession attacks that goal. The attacking keeper stays out of the picture.

const BARREIRA = 9.15; // m from the ball (bola-3d.js DIST_BARREIRA)
const VAO = 0.66; // m between two men in the wall
const MARCA = 11; // the penalty spot
const AREA = 16.5; // the box's edge
const PASSE = 17; // m/s of a pass along the ground
const REACAO = 1.6; // s after the ball arrives: the net, the save, the post
const REACAO_DISPUTA = 0.9; // a shootout's kicks follow each other quickly
const CONDUZ = 4; // m/s carrying the ball before a pass
const CORRE = 5; // m/s average of a run onto a pass (the curve peaks a little above)
const LIVRE = 1.05; // s the scorer has the ball before the shot (the free finish takes 0.9)
// The defenders steer (Reynolds' arrive, offset pursuit and separation) at a fixed step against
// the ball as they saw it a beat late; the attackers follow the drawn move (dev, 2026-12-07).
const PASSO = 0.05;
const REAGE = 0.25; // s of the defenders' reaction
const VZAG = 6.8; // m/s
const AZAG = 10; // m/s² (a turn of pace, not a teleport)
const FOLGA = 1.6; // m the closest defender stands off the ball, goal side
const ESPACO = 1.1; // m nobody walks inside of another

/**
 * Where a script puts a player at `t`: a cubic Hermite through keyframes [t, x, z], each one
 * passed at the mean of the speeds around it (stopping only where the move stops, turns back or
 * starts), so nobody pulls up at every keyframe.
 */
export function posicaoEm(quadros, t) {
  const q = quadros;
  if (t <= q[0][0]) return [q[0][1], q[0][2]];
  for (let i = 1; i < q.length; i++) {
    const [t1, x1, z1] = q[i];
    if (t > t1) continue;
    const [t0, x0, z0] = q[i - 1];
    const h = t1 - t0 || 1;
    const s = (t - t0) / h;
    const [m0, m1] = [tangente(q, i - 1), tangente(q, i)];
    const [a, b, c, d] = [2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s, -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2];
    return [a * x0 + b * h * m0[0] + c * x1 + d * h * m1[0], a * z0 + b * h * m0[1] + c * z1 + d * h * m1[1]];
  }
  const u = q[q.length - 1];
  return [u[1], u[2]];
}

function tangente(q, i) {
  if (i === 0 || i === q.length - 1) return [0, 0];
  const vel = (a, b) => [(b[1] - a[1]) / (b[0] - a[0] || 1), (b[2] - a[2]) / (b[0] - a[0] || 1)];
  const [a, b] = [vel(q[i - 1], q[i]), vel(q[i], q[i + 1])];
  if (Math.hypot(...a) < 0.05 || Math.hypot(...b) < 0.05 || a[0] * b[0] + a[1] * b[1] <= 0) return [0, 0];
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

/**
 * The ball at the feet of `chave` at `t`: a touch ahead on his heading (towards goal while he
 * stands), going out and back a little with each touch. [x, y, z].
 */
function noPe(quadros, t) {
  const [x, z] = posicaoEm(quadros, t);
  const [xa, za] = posicaoEm(quadros, t - 0.05);
  const [xd, zd] = posicaoEm(quadros, t + 0.05);
  const v = [(xd - xa) / 0.1, (zd - za) / 0.1];
  const n = Math.hypot(...v);
  const g = [-x, -z].map((c) => c / (Math.hypot(x, z) || 1));
  const w = Math.min(1, n / 1.5);
  let rumo = [(n ? v[0] / n : 0) * w + g[0] * (1 - w), (n ? v[1] / n : 0) * w + g[1] * (1 - w)];
  const r = Math.hypot(...rumo);
  rumo = r > 0.1 ? rumo.map((c) => c / r) : g;
  const frente = 0.38 + 0.18 * Math.min(1, n / 7) * Math.sin((Math.PI * t) / 0.42) ** 2;
  return [x + rumo[0] * frente, 0.11, z + rumo[1] * frente];
}

/**
 * Where the script puts the ball at `t` (before the shot, whose flight is the scene's): at the
 * feet of whoever has it, rolling from foot to foot on a pass (struck firm, slowing as it comes),
 * or still on its spot for a set piece. [x, y, z].
 */
export function bolaEm(r, t) {
  return bolaDe(Object.fromEntries(r.jogadores.map((j) => [j.chave, j.quadros])), r.bola, t);
}

function bolaDe(quadros, eventos, t) {
  let ev = eventos[0];
  for (const e of eventos) if (e.t <= t) ev = e;
  if (ev.tipo === "parada") return [ev.x, 0.11, ev.z];
  if (ev.tipo === "com") return noPe(quadros[ev.quem], t);
  const k = Math.max(0, Math.min(1, (t - ev.t) / ev.dur));
  if (k >= 1) return noPe(quadros[ev.para], t);
  const a = noPe(quadros[ev.de], ev.t);
  const b = noPe(quadros[ev.para], ev.t + ev.dur);
  const u = 1 - (1 - k) ** 1.4;
  const longe = Math.hypot(b[0] - a[0], b[2] - a[2]);
  return [a[0] + (b[0] - a[0]) * u, 0.11 + Math.sin(Math.PI * k) * Math.min(0.25, longe * 0.012), a[2] + (b[2] - a[2]) * u];
}

/** A small seeded generator (mulberry32 over a string hash): the same seed, the same lance. */
export function gerador(semente) {
  let h = 1779033703 ^ String(semente).length;
  for (const c of String(semente)) h = Math.imul(h ^ c.charCodeAt(0), 3432918353) | 0;
  let a = (h = (h << 13) | (h >>> 19)) >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const SETOR = { ATA: "ataque", MEI: "meio", ZAG: "defesa", LAT: "defesa", GOL: "defesa" };

/** The players on the pitch: [{chave, id, carta, slot}], empty slots left out. A player is his
 * side and slot (`chave`, "ataque:2"): the same card can be on both teams, or twice in one. */
function emCampo(time, cartas, lado) {
  return time.map((e, slot) => (e && cartas[e.carta] ? { chave: `${lado}:${slot}`, id: e.carta, carta: cartas[e.carta], slot } : null)).filter(Boolean);
}

/** Spread `n` men across the width around `centro`, `vao` apart, with a little jitter. */
function espalhar(n, centro, vao, rnd) {
  return Array.from({ length: n }, (_, i) => centro + (i - (n - 1) / 2) * vao + (rnd() - 0.5) * 2);
}

/** Starting spots of the attackers (no keeper) by sector, facing the goal at z = 0. */
function postosDoAtaque(jogadores, rnd) {
  const faixas = { ataque: [14, 19], meio: [23, 29], defesa: [33, 39] };
  const postos = {};
  for (const setor of Object.keys(faixas)) {
    const do_setor = jogadores.filter((j) => SETOR[j.carta.posicao] === setor);
    const xs = espalhar(do_setor.length, (rnd() - 0.5) * 6, 9, rnd);
    do_setor.forEach((j, i) => {
      const [z0, z1] = faixas[setor];
      postos[j.chave] = [xs[i], z0 + rnd() * (z1 - z0)];
    });
  }
  return postos;
}

/** Starting spots of the defenders (no keeper): between the ball and the goal. */
function postosDaDefesa(jogadores, rnd) {
  const faixas = { defesa: [8, 13], meio: [17, 23], ataque: [30, 36] };
  const postos = {};
  for (const setor of Object.keys(faixas)) {
    const do_setor = jogadores.filter((j) => SETOR[j.carta.posicao] === setor);
    const xs = espalhar(do_setor.length, (rnd() - 0.5) * 4, setor === "defesa" ? 7 : 10, rnd);
    do_setor.forEach((j, i) => {
      const [z0, z1] = faixas[setor];
      postos[j.chave] = [xs[i], z0 + rnd() * (z1 - z0)];
    });
  }
  return postos;
}

/** Where the ball goes (contract 0–1000 of the goal mouth) and the keeper's side for `tipo`. */
function finalizacao(tipo, rnd) {
  const lado = rnd() < 0.5 ? -1 : 1;
  const canto = (dentro) => (lado < 0 ? dentro : 1000 - dentro);
  if (tipo === "trave") return { alvo: [lado < 0 ? 0 : 1000, Math.round(250 + rnd() * 550)], goleiro: lado };
  if (tipo === "defesa") {
    const x = Math.round(canto(250 + rnd() * 130)); // within the dive's reach
    return { alvo: [x, Math.round(150 + rnd() * 450)], goleiro: x < 400 ? -1 : x > 600 ? 1 : 0 };
  }
  const x = Math.round(canto(80 + rnd() * 170));
  const enganado = rnd() < 0.6; // the keeper goes the wrong way, or goes late
  return { alvo: [x, Math.round(100 + rnd() * 600)], goleiro: enganado ? -lado : lado };
}

/**
 * The script of `lance` between `ataque` (the team in possession) and `defesa`, both
 * [Escalado|null] × 5 with slot 0 the keeper. `cartas`: id -> card (the estado's). `semente`: the
 * same for every browser (room, game, round, match, lance).
 */
export function roteiro(lance, ataque, defesa, cartas, semente) {
  const rnd = gerador(semente);
  const doAtaque = emCampo(ataque, cartas, "ataque");
  // the attacking keeper stays out of the picture, unless he is the one who shoots (an ability's
  // lance) or the team has nobody else
  const linhaDoAtaque = doAtaque.filter((j) => j.slot !== 0);
  const goleiroDoAtaque = doAtaque.find((j) => j.slot === 0);
  let atacantes = goleiroDoAtaque && (goleiroDoAtaque.id === lance.autor || !linhaDoAtaque.length) ? doAtaque : linhaDoAtaque;
  let defensores = emCampo(defesa, cartas, "defesa");
  // the keeper: slot 0's card, whatever its position; an empty slot 0: the first defender goes back
  const goleiro = defensores.find((j) => j.slot === 0) ?? defensores[0] ?? null;
  const autor = atacantes.find((j) => j.id === lance.autor) ?? atacantes.find((j) => j.carta.posicao === "ATA") ?? atacantes[0] ?? null;
  if (lance.disputa) {
    // a shootout's kick: the others wait at the centre circle, out of the picture
    atacantes = autor ? [autor] : [];
    defensores = goleiro ? [goleiro] : [];
  }
  const linha = defensores.filter((j) => j !== goleiro);
  const posA = postosDoAtaque(atacantes, rnd);
  const posD = postosDaDefesa(linha, rnd);
  const quadros = {}; // id -> [[t, x, z]]
  for (const j of atacantes) quadros[j.chave] = [[0, ...(posA[j.chave] ?? [0, 16])]];
  for (const j of linha) quadros[j.chave] = [[0, ...posD[j.chave]]];
  if (goleiro) quadros[goleiro.chave] = [[0, 0, 0.8]];
  const bola = [];
  const fim = finalizacao(lance.tipo, rnd);
  let tChute;
  let de = autor?.chave ?? null;
  let curva = 0;
  let durChute = 0.55 + rnd() * 0.15;

  if (lance.origem === "penalti" || lance.origem === "falta") {
    const penalti = lance.origem === "penalti";
    const ponto = penalti ? [0, MARCA] : [Math.round((rnd() - 0.5) * 20 * 10) / 10, Math.round((18 + rnd() * 6) * 10) / 10];
    bola.push({ t: 0, tipo: "parada", x: ponto[0], z: ponto[1] });
    tChute = 1.6; // the Mano's run-up (figurinha-cena.js PASSOS_PARADA)
    if (autor) quadros[autor.chave] = [[0, ponto[0] - 1.6, ponto[1] + 3.2], [tChute, ponto[0] - 0.35, ponto[1] + 0.25]];
    if (penalti) {
      // everyone else at the edge of the box, waiting for the rebound
      const fora = [...atacantes.filter((j) => j !== autor), ...linha];
      const xs = espalhar(fora.length, 0, 3.2, rnd);
      fora.forEach((j, i) => (quadros[j.chave] = [[0, xs[i], AREA + 1 + rnd() * 2.5]]));
    } else {
      // the wall: 2-3 defenders 9.15 m from the ball on its line to the goal, the rest in the box
      const n = Math.min(linha.length, 2 + Math.floor(rnd() * 2));
      const d = Math.hypot(ponto[0], ponto[1]);
      const ux = -ponto[0] / d;
      const uz = -ponto[1] / d;
      const centro = [ponto[0] + ux * BARREIRA, ponto[1] + uz * BARREIRA];
      linha.forEach((j, i) => {
        if (i < n) {
          const s = (i - (n - 1) / 2) * VAO;
          const p = [centro[0] - uz * s, centro[1] + ux * s];
          // a man at s from the centre is still ~9.15 m from the ball (s ≤ 0.7 m)
          quadros[j.chave] = [[0, ...p]];
        } else quadros[j.chave] = [[0, (rnd() - 0.5) * 12, 4 + rnd() * 3]];
      });
      atacantes.filter((j) => j !== autor).forEach((j) => (quadros[j.chave] = [[0, (rnd() - 0.5) * 14, 5 + rnd() * 3.5]]));
      curva = Math.round((rnd() < 0.5 ? -1 : 1) * (0.4 + rnd() * 0.4) * 100) / 100;
      durChute = 0.8;
    }
  } else {
    // the move: one or two passes between team-mates, the last to the scorer, who shoots
    const outros = atacantes.filter((j) => j !== autor).sort((a, b) => (a.carta.posicao === "MEI" ? -1 : 0) - (b.carta.posicao === "MEI" ? -1 : 0));
    const cadeia = [...outros.slice(0, Math.min(outros.length, 1 + Math.floor(rnd() * 2))), autor].filter(Boolean);
    let t = 0;
    let com = cadeia[0];
    bola.push({ t: 0, tipo: "com", quem: com.chave });
    let onde = quadros[com.chave][0].slice(1);
    for (const prox of cadeia.slice(1)) {
      const conduz = 0.5 + rnd() * 0.4;
      const antes = onde;
      onde = [onde[0] + (rnd() - 0.5) * 2, onde[1] - CONDUZ * conduz];
      t += conduz;
      quadros[com.chave].push([t, ...onde]);
      // the passer goes on a few steps and pulls up (he does not stop dead on the pass)
      const ida = [onde[0] - antes[0], onde[1] - antes[1]].map((c) => c / (dist(onde, antes) || 1));
      quadros[com.chave].push([t + 0.8, onde[0] + ida[0] * 1.8, onde[1] + ida[1] * 1.8]);
      const [px, pz] = quadros[prox.chave][0].slice(1);
      let recebe = [px + (rnd() - 0.5) * 3, Math.max(AREA - 2, pz - 4 - rnd() * 3)];
      // no further than he can run before the ball gets there
      const alcance = CORRE * (t + Math.max(0.35, dist(onde, recebe) / PASSE));
      const corrida = dist([px, pz], recebe);
      if (corrida > alcance) recebe = [px + ((recebe[0] - px) * alcance) / corrida, pz + ((recebe[1] - pz) * alcance) / corrida];
      const dur = Math.max(0.35, dist(onde, recebe) / PASSE);
      bola.push({ t, tipo: "passe", de: com.chave, para: prox.chave, dur: Math.round(dur * 100) / 100 });
      t += Math.round(dur * 100) / 100;
      // the run onto the pass starts when it has to, at a footballer's pace
      const sai = t - Math.max(0.6, dist([px, pz], recebe) / CORRE);
      if (sai > 0.05) quadros[prox.chave].push([sai, px, pz]);
      quadros[prox.chave].push([t, ...recebe]);
      bola.push({ t, tipo: "com", quem: prox.chave });
      com = prox;
      onde = recebe;
    }
    // the scorer carries it into shooting range, long enough for the free finish to take over
    const chuteEm = [Math.max(-9, Math.min(9, onde[0] * 0.7)), Math.max(9, Math.min(11 + rnd() * 7, onde[1] - 2))];
    t += Math.max(LIVRE, dist(onde, chuteEm) / 7);
    quadros[com.chave].push([t, ...chuteEm]);
    // the others make a run forward into space
    for (const j of atacantes) {
      if (quadros[j.chave].length > 1) continue;
      const [x, z] = quadros[j.chave][0].slice(1);
      quadros[j.chave].push([0.3 + rnd() * 0.6, x, z], [t - rnd() * 0.3, x + (rnd() - 0.5) * 4, Math.max(6, z - 2 - rnd() * 4)]);
    }
    tChute = t;
    de = com.chave;
    defender(linha, posD, quadros, bola, tChute + durChute + REACAO); // to the lance's end: nobody freezes
  }
  const r3 = (v) => Math.round(v * 1000) / 1000;
  const jogadores = [
    ...atacantes.map((j) => ({ chave: j.chave, id: j.id, lado: "ataque", goleiro: false })),
    ...defensores.map((j) => ({ chave: j.chave, id: j.id, lado: "defesa", goleiro: j === goleiro })),
  ].map((j) => ({ ...j, quadros: quadros[j.chave].map(([t, x, z]) => [r3(t), r3(x), r3(z)]) }));
  return {
    origem: lance.origem,
    resultado: lance.tipo,
    minuto: lance.minuto,
    autor: autor?.id ?? null,
    duracao: r3(tChute + durChute + (lance.disputa ? REACAO_DISPUTA : REACAO)),
    jogadores,
    bola: bola.map((e) => ({ ...e, t: r3(e.t) })),
    chute: { de, t: r3(tChute), alvo: fim.alvo, dur: r3(durChute), curva },
    goleiro: goleiro ? { chave: goleiro.chave, lado: fim.goleiro, t: r3(tChute + durChute * 0.3) } : null,
  };
}

/**
 * The defenders through a move: each steers (arrive, with a top speed and acceleration) to his
 * spot against the ball as he saw it REAGE s ago: the closest to it presses, goal side; the
 * others hold a line between it and the goal, shifting across with it, and pick up the nearest
 * runner; nobody walks through anybody. Keyframes every 0.1 s into `quadros`.
 */
function defender(linha, posD, quadros, bola, ate) {
  if (!linha.length) return;
  const todos = { ...quadros };
  const ve = {};
  const pos = {};
  for (const j of linha) {
    pos[j.chave] = [...posD[j.chave]];
    ve[j.chave] = [0, 0];
    quadros[j.chave] = [[0, ...pos[j.chave]]];
  }
  const outros = Object.keys(todos).filter((k) => !(k in pos));
  for (const j of linha) {
    // drawn on top of an attacker: a step off him to start with
    for (const k of outros) {
      const o = posicaoEm(todos[k], 0);
      const p = pos[j.chave];
      const e = dist(p, o);
      if (e < ESPACO) {
        const u = e > 1e-6 ? [(p[0] - o[0]) / e, (p[1] - o[1]) / e] : [0, -1];
        pos[j.chave] = [o[0] + u[0] * ESPACO, o[1] + u[1] * ESPACO];
      }
    }
    quadros[j.chave] = [[0, ...pos[j.chave]]];
  }
  let quem = null;
  const b0 = bolaDe(todos, bola, 0);
  for (let i = 1; i * PASSO <= ate + 1e-9; i++) {
    const t = i * PASSO;
    const [bx, , bz] = bolaDe(todos, bola, Math.max(0, t - REAGE));
    const b = [bx, bz];
    const gol = [-bx, -bz].map((c) => c / (Math.hypot(bx, bz) || 1));
    // the presser: the closest to the ball, kept unless another is clearly closer
    // (a man already beaten, behind the ball, counts as further: the next one steps out)
    const custo = (j) => dist(pos[j.chave], b) + (Math.hypot(...pos[j.chave]) > Math.hypot(...b) ? 7 : 0);
    const perto = [...linha].sort((a, c) => custo(a) - custo(c))[0];
    if (!quem || custo(perto) < custo(quem) - 1.5) quem = perto;
    const corredores = outros.map((k) => posicaoEm(todos[k], t)).filter((p) => dist(p, b) > 3);
    for (const j of linha) {
      const p = pos[j.chave];
      let alvo;
      if (j === quem) {
        // he reads the ball where it is going, not where he saw it
        const [ax, , az] = bolaDe(todos, bola, t + REAGE);
        const g = [-ax, -az].map((c) => c / (Math.hypot(ax, az) || 1));
        alvo = [ax + g[0] * FOLGA, Math.max(1.2, az + g[1] * FOLGA)];
      } else {
        // the line drops and shifts across with the ball
        const casa = posD[j.chave];
        const zona = [casa[0] + (b[0] - casa[0]) * 0.45, Math.max(4, Math.min(casa[1] - (b0[2] - b[1]) * 0.25, b[1] - 4))];
        const c = corredores.sort((u, w) => dist(u, zona) - dist(w, zona))[0];
        alvo = c && dist(c, zona) < 7 ? [(zona[0] + c[0]) / 2, Math.min(zona[1], c[1] - 1.5)] : zona;
        alvo[1] = Math.max(1.5, alvo[1]);
      }
      const falta = [alvo[0] - p[0], alvo[1] - p[1]];
      const d = Math.hypot(...falta) || 1;
      let quer = falta.map((c) => (c / d) * VZAG * Math.min(1, d / 2.5));
      if (j === quem) {
        // offset pursuit: he runs with the ball and closes the gap to his spot
        const [cx, , cz] = bolaDe(todos, bola, t + REAGE + 0.1);
        const [ax, , az] = bolaDe(todos, bola, t + REAGE);
        quer = [(cx - ax) / 0.1 + falta[0] * 3, (cz - az) / 0.1 + falta[1] * 3];
      }
      // separation from everyone near
      const vizinhos = [...outros.map((k) => posicaoEm(todos[k], t)), ...linha.filter((o) => o !== j).map((o) => pos[o.chave])];
      for (const o of vizinhos) {
        const e = dist(p, o);
        if (e < ESPACO * 1.6) {
          const f = (ESPACO * 1.6 - e) * 6;
          quer[0] += ((p[0] - o[0]) / (e || 1)) * f;
          quer[1] += ((p[1] - o[1]) / (e || 1)) * f;
        }
      }
      const v = ve[j.chave];
      const dv = [quer[0] - v[0], quer[1] - v[1]];
      const n = Math.hypot(...dv);
      const k = n > AZAG * PASSO ? (AZAG * PASSO) / n : 1;
      v[0] += dv[0] * k;
      v[1] += dv[1] * k;
      const vn = Math.hypot(...v);
      if (vn > VZAG) v.forEach((_, c) => (v[c] *= VZAG / vn));
      p[0] += v[0] * PASSO;
      p[1] += v[1] * PASSO;
      for (const o of vizinhos) {
        // and never through anybody: pushed out to arm's length
        const e = dist(p, o);
        if (e < 0.9) {
          const u = e > 1e-6 ? [(p[0] - o[0]) / e, (p[1] - o[1]) / e] : [1, 0];
          p[0] = o[0] + u[0] * 0.9;
          p[1] = o[1] + u[1] * 0.9;
        }
      }
      if (i % 2 === 0) quadros[j.chave].push([t, ...p]);
    }
  }
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
