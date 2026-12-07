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
  const marcar = (alvo, t, folga) => {
    // the closest defenders close on the man with the ball, from the goal side
    const perto = [...linha].sort((a, b) => dist(posD[a.chave], alvo) - dist(posD[b.chave], alvo)).slice(0, 2);
    perto.forEach((j, i) => quadros[j.chave].push([t, alvo[0] + (i ? 2.2 : -0.8), Math.max(1.5, alvo[1] - folga - i * 1.5)]));
  };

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
      onde = [onde[0] + (rnd() - 0.5) * 2, onde[1] - 3 * conduz];
      t += conduz;
      quadros[com.chave].push([t, ...onde]);
      marcar(onde, t, 2.5);
      const [px, pz] = quadros[prox.chave][0].slice(1);
      const recebe = [px + (rnd() - 0.5) * 3, Math.max(AREA - 2, pz - 4 - rnd() * 3)];
      const dur = Math.max(0.35, dist(onde, recebe) / PASSE);
      bola.push({ t, tipo: "passe", de: com.chave, para: prox.chave, dur: Math.round(dur * 100) / 100 });
      t += dur;
      quadros[prox.chave].push([t, ...recebe]);
      bola.push({ t, tipo: "com", quem: prox.chave });
      com = prox;
      onde = recebe;
    }
    // the scorer carries it into shooting range
    const chuteEm = [Math.max(-9, Math.min(9, onde[0] * 0.7)), 11 + rnd() * 7];
    const carrega = Math.max(0.4, dist(onde, chuteEm) / 7);
    t += carrega;
    quadros[com.chave].push([t, ...chuteEm]);
    marcar(chuteEm, t, 1.4);
    tChute = t;
    de = com.chave;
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

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
