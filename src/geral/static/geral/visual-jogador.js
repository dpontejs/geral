// Mano a Mano: the look of whoever takes each kick, so the kicks read as different players.
// Pure (no DOM, no Three.js): both browsers derive the same look from data both have (the room,
// the match and the kick's count), never from Math.random, so both see the same kicker. Each
// team's keeper keeps one look and the number 1 for the whole match (dev, 2026-11-26).

// Skin tones, light to dark; hair colours, black the most common.
export const PELES = ["#F1C7A1", "#D9A47C", "#B97E55", "#8A5A3C", "#65402A", "#3F2718"];
export const CORES_CABELO = ["#15110E", "#15110E", "#2F1E14", "#4B301C", "#7A5230", "#C9A25B"];
// Hair styles the scene can draw: short, buzz cut, afro, curly high top, bald, mohawk, bun.
export const CABELOS = ["curto", "raspado", "black", "topo", "careca", "moicano", "coque"];
export const NUMEROS = [7, 9, 10, 11, 8, 19, 17, 21, 5, 20, 14, 23];
// Headbands: none most of the time.
const FAIXAS = [null, null, null, null, "#F7F7F2", "#141414"];

// How each kicker runs up (animacao-3d.js; dev, 2026-12-02, from real takers): straight, a
// diagonal, a C-curve, a short clip, Cristiano's stance, Neymar's choppy steps, stop-and-go,
// Bruno Fernandes' hop into the strike, Renê's short slow steps. Each keeper's wait:
// swaying, bouncing on his toes, or set still.
export const CORRIDAS = ["reta", "diagonal", "curva", "curtinha", "cristiano", "neymar", "recomeco", "bruno", "rene"];
export const ESPERAS = ["balanca", "quica", "firme"];

/** FNV-1a, 32 bits. */
function hash(texto) {
  let h = 0x811c9dc5;
  for (const c of String(texto)) {
    h ^= c.codePointAt(0);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h;
}

/** mulberry32: a small seeded generator, [0, 1). */
function gerador(semente) {
  let a = semente >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * The look for kick number `indice` of the match `semente` (e.g. "room:match"): {pele, cabelo,
 * corCabelo, faixa, escala, numero}. Hair style and number step through their lists with the
 * kick, so two kicks in a row never share them. `papel: "goleiro"` is the keeper's fixed look
 * (seed it with the room and the team; `indice` is ignored) and always wears the 1.
 */
export function visual(semente, indice = 0, papel = "batedor") {
  const goleiro = papel === "goleiro";
  const base = hash(`${semente}`);
  const n = goleiro ? 0 : Math.max(0, Math.floor(indice));
  const r = gerador(hash(`${semente}#${n}#${papel}`));
  const escolher = (lista) => lista[Math.floor(r() * lista.length)];
  return {
    pele: escolher(PELES),
    cabelo: CABELOS[(base + n * 3) % CABELOS.length],
    corCabelo: escolher(CORES_CABELO),
    faixa: goleiro ? null : escolher(FAIXAS),
    escala: goleiro ? 1 : Math.round((0.95 + r() * 0.1) * 100) / 100,
    numero: goleiro ? 1 : NUMEROS[((base >>> 8) + n * 5) % NUMEROS.length],
    ...(goleiro ? {} : { jeito: jeito(semente, n) }),
  };
}

const arredonda = (v) => Math.round(v * 1000) / 1000;

/**
 * How the player of kick `indice` moves, cosmetic only (it never touches the strike's time or
 * the ball): the kicker's run-up {corrida, angulo (rad off his usual line), inclina (extra lean),
 * bracos (arm swing), pe: the foot within the server's strike: {peito: peito|bico, chapa:
 * chapa|fora}}; the keeper's (`papel: "goleiro"`, per kick too) wait {espera, bracos, ritmo,
 * fase}; both a `festa` number, which celebration (comemoracao-3d.js). Run-ups and waits step
 * through their lists, so two kicks in a row never share one.
 */
export function jeito(semente, indice = 0, papel = "batedor") {
  const n = Math.max(0, Math.floor(indice));
  const base = hash(`${semente}#jeito#${papel}`);
  const r = gerador(hash(`${semente}#${n}#jeito#${papel}`));
  const entre = (a, b) => arredonda(a + r() * (b - a));
  if (papel === "goleiro") {
    return { espera: ESPERAS[(base + n) % ESPERAS.length], bracos: entre(0.8, 1.25), ritmo: entre(0.8, 1.25), fase: entre(0, 6.28), festa: (base + n) >>> 0 };
  }
  return {
    corrida: CORRIDAS[(base + n * 2) % CORRIDAS.length], // 2 and 9 coprime: every one, never twice in a row
    angulo: entre(-0.3, 0.3),
    inclina: entre(-0.05, 0.1),
    bracos: entre(0.6, 1.3),
    pe: { peito: r() < 0.35 ? "bico" : "peito", chapa: r() < 0.35 ? "fora" : "chapa" },
    // which celebration (comemoracao-3d.js picks it from its lists: one step a kick, never the
    // same twice in a row)
    festa: (base + n * 2) >>> 0,
  };
}

// ---- the stadium of a match (campo-3d.js montarEstadio draws it) ---------------------------

// Shapes after Brazil's grounds (dev, 2026-12-02): the Maracanã's two tiers under a roof edge,
// the Mineirão's steep bowl under a full roof ring, the Arruda open with floodlight towers,
// São Januário small and tight on the pitch, a modern arena roofed all round.
export const FORMAS = ["maracana", "mineirao", "arruda", "sao_januario", "moderno", "frasqueirao", "rei_pele", "aflitos", "fonte_nova"];
// Each club's home ground (dev, 2026-12-03: the match is at the home side's, the one on the
// left, who made the room): Maracanã, São Januário, the Nubank Parque, Frasqueirão, Rei Pelé, Aflitos.
export const ESTADIO_DO_TIME = { flamengo: "maracana", vasco: "sao_januario", palmeiras: "moderno", abc: "frasqueirao", csa: "rei_pele", nautico: "aflitos", bahia: "fonte_nova" };
// Each shape's name on the presentation's board (dev, 2026-12-02: where the match is played).
export const NOMES_ESTADIO = { maracana: "MARACANÃ", mineirao: "MINEIRÃO", arruda: "ARRUDA", sao_januario: "SÃO JANUÁRIO", moderno: "NUBANK PARQUE", frasqueirao: "FRASQUEIRÃO", rei_pele: "REI PELÉ", aflitos: "AFLITOS", fonte_nova: "FONTE NOVA" };
// Each club's two colours, for its fans behind the goal (mosaic, flag, scarves in the crowd).
export const CORES_TIME = {
  flamengo: ["#B3121B", "#141414"],
  vasco: ["#141414", "#F2F2EE"],
  palmeiras: ["#006437", "#F2F2EE"],
  abc: ["#141414", "#F2F2EE"],
  nautico: ["#C60000", "#F2F2EE"],
  csa: ["#1B4B9B", "#F2F2EE"],
  bahia: ["#0057B8", "#D0101A"],
};

/**
 * The stadium of match `semente` ("room:match") between `times` (slugs): {forma, ceu (noite
 * most often, then tarde, then dia), chuva, dono (whose fans fill the stand behind the goal),
 * cores (theirs), festa (a mosaic, a big flag or just banners behind the goal), padrao (the
 * mosaic's design), sinalizadores, corte and tom (how the grass was mown, its shade), torcida (both clubs' main colours, mixed into the crowd),
 * semente (a number for the builder's own draws)}. Pure: both browsers build the same one.
 */
export function estadioDaPartida(semente, times = []) {
  const n = hash(`${semente}#estadio`);
  const r = gerador(n);
  const sorteada = FORMAS[Math.floor(r() * FORMAS.length)];
  const x = r();
  const ceu = x < 0.6 ? "noite" : x < 0.85 ? "tarde" : "dia";
  const chuva = ceu !== "dia" && r() < 0.2;
  const validos = times.filter((t) => CORES_TIME[t]);
  // the home side: the first player's club (the room's maker, on the left), at their ground
  const sorteio = validos.length ? validos[Math.floor(r() * validos.length)] : null;
  const dono = CORES_TIME[times[0]] ? times[0] : sorteio;
  const forma = ESTADIO_DO_TIME[dono] ?? sorteada;
  return {
    forma,
    ceu,
    chuva,
    dono,
    cores: dono ? CORES_TIME[dono] : ["#EFE4CC", "#14231A"],
    festa: ["mosaico", "bandeirao", "faixas"][Math.floor(r() * 3)],
    padrao: ["listras", "xadrez", "faixa", "estrela"][Math.floor(r() * 4)],
    sinalizadores: ceu !== "dia" && r() < 0.45,
    // drawn last, so the stadiums drawn before stay as they were
    corte: (() => {
      const c = r();
      return c < 0.5 ? "listras" : c < 0.75 ? "xadrez" : "diagonal";
    })(),
    tom: ["verde", "viva", "seca", "escura"][Math.floor(r() * 4)],
    torcida: validos.map((t) => CORES_TIME[t][0]),
    semente: n,
  };
}
