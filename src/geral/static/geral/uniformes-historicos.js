// The historical kits (approved by the dev, 2026-12-21; research and sources: ~/geral-uniformes),
// as data for boneco-3d.js `uniforme()`: no maker's mark; sponsors only where they
// are part of the memory (dev, 2026-12-21). Pure: no Three.js here.
//
// Each kit is like the club's own (boneco-3d.js UNIFORMES): `camisa` [pattern, params], `lado`
// the sleeves ("estampa": the chest's pattern), `calcao`, `meia`, `numero`; and what only the
// modelled body shows (corpo-novo.js): `gola` and `punho` colours, `mangas` each sleeve's
// pattern, `meias` [pattern of the socks], `detalhes` painted over the chest.

const W = "#F6F6F2";
const K = "#141414";
const R = "#C4161C";
const cheio = (g, cor, w, h) => ((g.fillStyle = cor), g.fillRect(0, 0, w, h));
const traco = (g, cor, pontos) => {
  g.fillStyle = cor;
  g.beginPath();
  for (const p of pontos) g.lineTo(...p);
  g.closePath();
  g.fill();
};
const elipse = (g, x, y, rx, ry) => (g.beginPath(), g.ellipse(x, y, rx, ry, 0, 0, 7), g.fill());

const CONTINENTES = [
  [[3, 9], [14, 5], [28, 6], [31, 12], [25, 17], [22, 21], [17, 22], [20, 27], [24, 29], [17, 27], [12, 20], [11, 14], [4, 13]],
  [[33, 2], [42, 3], [39, 9], [35, 10]],
  [[25, 29], [31, 30], [38, 35], [35, 42], [30, 52], [28, 50], [27, 40], [23, 34]],
  [[46, 21], [55, 20], [60, 24], [65, 29], [61, 33], [59, 42], [54, 45], [51, 36], [50, 31], [44, 29], [43, 25]],
  [[45, 18], [44, 13], [50, 8], [56, 5], [70, 3], [85, 5], [97, 8], [92, 13], [86, 19], [82, 25], [79, 31], [76, 25], [71, 30], [68, 24], [62, 23], [58, 19], [52, 18]],
  [[82, 38], [90, 35], [95, 41], [90, 46], [82, 44]],
];

/** Patterns only these kits use, drawn in a w×h box like the club's own (ESTAMPAS). */
export const ESTAMPAS_HISTORICAS = {
  // four big quarters
  quadros: (g, { base, cor }, w, h) => {
    cheio(g, base, w, h);
    g.fillStyle = cor;
    g.fillRect(0, 0, w / 2, h / 2);
    g.fillRect(w / 2, h / 2, w / 2, h / 2);
  },
  // `n` thin stripes over a base, each `larg` of its slot
  finas: (g, { base, cor, n, larg }, w, h) => {
    cheio(g, base, w, h);
    g.fillStyle = cor;
    for (let i = 0; i < n; i++) g.fillRect((w * (i + 0.5 - larg / 2)) / n, 0, (w * larg) / n, h);
  },
  // bands across: [top, height, colour], as fractions of the box
  faixas: (g, { base, faixas }, w, h) => {
    cheio(g, base, w, h);
    for (const [y, alto, cor] of faixas) (g.fillStyle = cor), g.fillRect(0, y * h, w, alto * h);
  },
  // the same, down: [left, width, colour]
  colunas: (g, { base, colunas }, w, h) => {
    cheio(g, base, w, h);
    for (const [x, larg, cor] of colunas) (g.fillStyle = cor), g.fillRect(x * w, 0, larg * w, h);
  },
  metades: (g, { cores, costas = false }, w, h) => {
    cheio(g, cores[costas ? 1 : 0], w, h);
    g.fillStyle = cores[costas ? 0 : 1];
    g.fillRect(w / 2, 0, w / 2, h);
  },
  // tone on tone: small diamonds
  tom: (g, { base, cor }, w, h) => {
    cheio(g, base, w, h);
    const l = w / 22;
    for (let y = 0, j = 0; y < h + l; y += l * 1.5, j++)
      for (let x = j % 2 ? l * 1.5 : 0; x < w + l; x += l * 3) traco(g, cor, [[x, y - l * 0.7], [x + l * 0.7, y], [x, y + l * 0.7], [x - l * 0.7, y]]);
  },
  ondas: (g, { base, cor }, w, h) => {
    cheio(g, base, w, h);
    g.strokeStyle = cor;
    g.lineWidth = w / 90;
    for (let y = 0; y < h + 20; y += h / 22) {
      g.beginPath();
      for (let x = 0; x <= w; x += w / 40) g.lineTo(x, y + Math.sin((x / w) * 9 + y / 90) * (h / 45));
      g.stroke();
    }
  },
  // a world map across the chest
  mapa: (g, { base, cor }, w, h) => {
    cheio(g, base, w, h);
    for (const terra of CONTINENTES) traco(g, cor, terra.map(([x, y]) => [(x / 100) * w, h * (0.32 + y / 110)]));
  },
  // a cross over the whole front; `filete`, a thin one inside it
  cruzada: (g, { base, cor, filete }, w, h) => {
    cheio(g, base, w, h);
    g.fillStyle = cor;
    g.fillRect(w * 0.39, 0, w * 0.22, h);
    g.fillRect(0, h * 0.36, w, h * 0.17);
    if (!filete) return;
    g.fillStyle = filete;
    g.fillRect(w * 0.475, h * 0.17, w * 0.05, h * 0.55);
    g.fillRect(w * 0.27, h * 0.425, w * 0.46, h * 0.04);
  },
  // little squares scattered from the top down
  mosaico: (g, { base, cores }, w, h) => {
    cheio(g, base, w, h);
    const l = w / 16;
    for (let j = 0; j * l < h; j++)
      for (let i = 0; i < 16; i++) {
        const k = (i * 7 + j * 11 + i * j * 3) % 13; // scattered, but the same for everyone
        if (k < 7) (g.fillStyle = cores[k % cores.length]), g.fillRect(i * l, j * l, l + 1, l + 1);
      }
  },
  // two bands in a V, the inner over the outer
  chevron: (g, { base, cor, borda }, w, h) => {
    cheio(g, base, w, h);
    const v = (a, b, c) => traco(g, c, [[0, a * h], [w / 2, (a + 0.14) * h], [w, a * h], [w, b * h], [w / 2, (b + 0.14) * h], [0, b * h]]);
    v(0.11, 0.36, borda);
    v(0.135, 0.335, cor);
  },
  // a spear up the middle
  lanca: (g, { base, cor }, w, h) => {
    cheio(g, base, w, h);
    g.fillStyle = cor;
    g.fillRect(w * 0.485, h * 0.4, w * 0.03, h * 0.6);
    traco(g, cor, [[w / 2, h * 0.24], [w * 0.56, h * 0.36], [w / 2, h * 0.43], [w * 0.44, h * 0.36]]);
  },
};

/** What is painted over the chest, in the same box, under the collar. */
export const DETALHES = {
  // the side panels
  lados: (g, { cor }, w, h) => {
    for (const s of [0, 1]) traco(g, cor, [[0, 0.3], [0.2, 0.42], [0.23, 0.6], [0.2, 0.8], [0.26, 1], [0, 1]].map(([x, y]) => [(s ? 1 - x : x) * w, y * h]));
  },
  ombros: (g, { cor }, w, h) => {
    for (const s of [0, 1]) traco(g, cor, [[0, 0], [0.3, 0], [0.17, 0.16], [0, 0.36]].map(([x, y]) => [(s ? 1 - x : x) * w, y * h]));
  },
  // oil running down from the collar, and climbing the hem
  oleo: (g, { cor }, w, h) => {
    g.fillStyle = cor;
    g.fillRect(w * 0.3, 0, w * 0.4, h * 0.13);
    for (const [x, ate, larg] of [[0.33, 0.24, 0.05], [0.41, 0.17, 0.04], [0.49, 0.22, 0.045], [0.58, 0.3, 0.04], [0.66, 0.2, 0.05]]) {
      g.fillRect((x - larg / 2) * w, h * 0.1, larg * w, (ate - 0.1) * h);
      elipse(g, x * w, ate * h, larg * w * 0.62, larg * w * 0.8);
    }
    for (const [x, y, a, b] of [[0.1, 0.86, 0.2, 0.17], [0.27, 0.95, 0.12, 0.1], [0.92, 0.84, 0.2, 0.2], [0.75, 0.97, 0.12, 0.08], [0.15, 0.66, 0.09, 0.05], [0.88, 0.6, 0.1, 0.04]]) elipse(g, x * w, y * h, a * w, b * h);
  },
  // the shoulders' yoke, from the collar to the sleeves
  jugo: (g, { cor }, w, h) => {
    for (const s of [0, 1]) traco(g, cor, [[0, 0], [0.42, 0], [0.4, 0.12], [0.33, 0.17], [0, 0.21]].map(([x, y]) => [(s ? 1 - x : x) * w, y * h]));
  },
  barra: (g, { cor }, w, h) => ((g.fillStyle = cor), g.fillRect(0, h * 0.95, w, h * 0.05)),
  // the collar's front: a filled V, or the two flaps of a polo
  gola_v: (g, { cor }, w, h) => traco(g, cor, [[w * 0.39, h * 0.1], [w * 0.61, h * 0.1], [w / 2, h * 0.3]]),
  polo: (g, { cor }, w, h) => {
    for (const s of [-1, 1]) {
      const p = [[0.01, 0.17], [0.1, 0.08], [0.19, 0.02], [0.235, 0.09], [0.13, 0.25]].map(([x, y]) => [w / 2 + s * x * w, y * h]);
      traco(g, cor, p);
      g.strokeStyle = "rgba(0,0,0,.45)";
      g.lineWidth = w / 130;
      g.stroke();
    }
  },
  // the wearer's right chest: 1983's golden ball
  bola: (g, { cor }, w, h) => {
    const [x, y, r] = [w * 0.33, h * 0.34, w * 0.055];
    g.fillStyle = cor;
    elipse(g, x, y, r, r);
    g.fillStyle = g.strokeStyle = K;
    g.lineWidth = r * 0.13;
    g.stroke();
    const quina = (raio, i) => [x + raio * Math.sin((i * 2 * Math.PI) / 5), y - raio * Math.cos((i * 2 * Math.PI) / 5)];
    traco(g, K, [0, 1, 2, 3, 4].map((i) => quina(r * 0.4, i)));
    for (let i = 0; i < 5; i++) {
      g.beginPath();
      g.moveTo(...quina(r * 0.4, i));
      g.lineTo(...quina(r, i));
      g.stroke();
    }
  },
};

const duas = (manga) => [manga, manga];
const liso = (base) => ["liso", { base }];
/** One colour from collar to cuffs, unless told otherwise. */
const lisa = (cor, resto) => ({ camisa: liso(cor), lado: cor, gola: cor, punho: cor, calcao: cor, meia: cor, ...resto });
const faixas = (base, ...f) => ["faixas", { base, faixas: f }];
const CELESTE = "#4FA9CC";
const AROS_FLA = ["aros", { cores: [R, K], n: 6 }];
// shorts seen from the front: black and red down each side
const LATERAIS_FLA = ["colunas", { base: W, colunas: [[0, 0.09, K], [0.12, 0.05, R], [0.83, 0.05, R], [0.91, 0.09, K]] }];

const NA_CRUZ = [0.5, 0.445]; // the crest where the big cross meets

/** id (club-year, or with a word when a year has two) → the kit. */
export const HISTORICOS = {
  "flamengo-1912": { camisa: ["quadros", { base: R, cor: K }], lado: R, gola: K, punho: K, calcao: W, meia: K, numero: W, contorno: K, escudo: null },
  "flamengo-1913": { camisa: ["aros", { cores: [R, K], n: 10, fio: W }], lado: "estampa", gola: K, punho: K, calcao: W, meia: K, escudo: null },
  // the white of the world title: red shoulders, black and red sleeves (dev, 2026-12-21; the replica
  // Zico wears in the 45-year launch)
  "flamengo-1981": lisa(W, { mangas: duas(faixas(W, [0, 0.36, K], [0.36, 0.38, R])), calcoes: LATERAIS_FLA, meia: K, meias: AROS_FLA, numero: R, escudo: "historicos/flamengo-1981", detalhes: [["jugo", { cor: R }]], detalhesCostas: [["jugo", { cor: R }]] }),
  "flamengo-1983": { camisa: ["aros", { cores: [K, R], n: 5 }], lado: "estampa", gola: R, punho: R, calcao: W, meia: K, meias: AROS_FLA, escudo: "historicos/flamengo-1983", detalhes: [["polo", { cor: R }], ["bola", { cor: "#F2B01E" }]] },
  "flamengo-1995": { camisa: ["aros", { cores: [R, K], n: 9 }], lado: "estampa", gola: R, punho: K, calcao: W, meia: K, meias: AROS_FLA, escudo: "historicos/flamengo-1983", escudoEm: [0.67, 0.264], patrocinios: [["historicos/patrocinios/lubrigol", 0.5, 0.387, 0.52]] },
  "flamengo-1996": { camisa: ["aros", { cores: [R, K], n: 9 }], lado: "estampa", gola: R, punho: K, calcao: W, meia: K, meias: AROS_FLA, escudo: "historicos/flamengo-1983", escudoEm: [0.67, 0.264], patrocinios: [["historicos/patrocinios/posto-geral", 0.5, 0.272, 0.11], ["historicos/patrocinios/lubrigol", 0.5, 0.387, 0.52]], detalhes: [["polo", { cor: R }]] },
  "flamengo-2002": lisa(R, { gola: K, numero: K, escudo: "historicos/flamengo-2002", detalhes: [["lados", { cor: K }]], detalhesCostas: [["lados", { cor: K }]] }),
  "flamengo-2008": { camisa: ["aros", { cores: [K, R], n: 12 }], lado: "estampa", gola: K, punho: "#F3CF73", calcao: W, meia: K, meias: AROS_FLA, numero: W, contorno: K, escudo: "historicos/flamengo-2008", detalhes: [["gola_v", { cor: "#F3CF73" }], ["barra", { cor: "#F3CF73" }]], detalhesCostas: [["barra", { cor: "#F3CF73" }]] },
  "flamengo-2010": { camisa: ["aros", { cores: ["#1F3E8F", "#E9B824"], n: 8 }], lado: "estampa", gola: "#1F3E8F", punho: "#1F3E8F", calcao: "#1F3E8F", meia: W, escudo: "historicos/flamengo-2010" },
  "flamengo-2017": lisa("#F2C200", { mangas: duas(["mosaico", { base: "#F2C200", cores: ["#1B3A8C", "#4F86D9", W] }]), gola: "#1B3A8C", punho: "#1B3A8C", numero: "#1B3A8C", escudo: "historicos/flamengo-2017" }),
  "flamengo-2019": lisa("#33353D", { numero: "#D6F000", contorno: K, escudo: "historicos/flamengo-2019" }),
  "flamengo-2025": { camisa: liso(W), lado: K, mangas: duas(["finas", { base: K, cor: R, n: 7, larg: 0.4 }]), gola: R, punho: K, calcao: K, meia: W, meias: faixas(W, [0, 0.2, R]), numero: K, escudo: "historicos/flamengo-2025", detalhes: [["lados", { cor: K }]], detalhesCostas: [["lados", { cor: K }]] },

  "vasco-1923": lisa(K, { gola: W, punho: W, calcao: W, escudo: "historicos/vasco-1923", detalhes: [["polo", { cor: W }]] }),
  "vasco-1998": { camisa: ["faixa", { base: W, cor: K, borda: R }], costas: liso(W), lado: W, gola: K, punho: K, calcao: W, meia: W, escudo: "historicos/vasco-1998" },
  "vasco-2000": { camisa: ["faixa", { base: W, cor: K, borda: R }], costas: liso(W), lado: W, gola: W, punho: W, calcao: W, meia: W, escudo: "historicos/vasco-2000", patrocinios: [["historicos/patrocinios/tv-geral", 0.33, 0.33, 0.16]] },
  "vasco-2003": lisa(K, { numero: "#C9A227", contorno: K, escudo: "historicos/vasco-2003" }),
  "vasco-2010": lisa(W, { camisa: ["cruzada", { base: W, cor: "#C8102E", filete: W }], gola: "#C8102E", punho: "#C8102E", numero: "#C8102E", escudo: "historicos/vasco-2010", escudoEm: NA_CRUZ }),
  "vasco-2012": lisa("#1F4E9C", { camisa: ["cruzada", { base: "#1F4E9C", cor: W }], gola: W, calcao: W, meia: W, escudo: "historicos/vasco-2010", escudoEm: NA_CRUZ }),
  "vasco-2013": lisa("#FAEFD0", { camisa: ["mapa", { base: "#FAEFD0", cor: "#EFD3A2" }], costas: liso("#FAEFD0"), gola: K, calcao: "#1C1C1C", meia: "#1C1C1C", escudo: "historicos/vasco-2013", detalhes: [["polo", { cor: K }]] }),
  "vasco-2015": lisa(K, { camisa: ["faixa", { base: K, cor: "#26262A", borda: "#C9A227" }], costas: liso(K), gola: "#D9C08A", punho: "#D9C08A", numero: "#D9C08A", contorno: K, escudo: "historicos/vasco-2015" }),
  "vasco-2019": lisa(W, { gola: K, punho: K, calcao: K, meia: K, escudo: "historicos/vasco-2019", detalhes: [["polo", { cor: K }]] }),

  "palmeiras-1915": lisa("#1E6B3A", { gola: W, punho: W, calcao: W, meias: faixas("#1E6B3A", [0, 0.2, W]), escudo: "historicos/palmeiras-1915" }),
  "palmeiras-1954": lisa("#2A5CAA", { gola: W, calcao: W, escudo: "historicos/palmeiras-1954" }),
  "palmeiras-1965": lisa("#F6D21B", { gola: "#1E8B4A", punho: "#1E8B4A", calcao: "#1B5FAA", meia: W, numero: "#1E8B4A", escudo: "historicos/palmeiras-1965" }),
  "palmeiras-1972": lisa("#006000", { gola: W, punho: W, calcao: W, detalhes: [["polo", { cor: W }]] }),
  "palmeiras-1993": { camisa: ["finas", { base: "#1F5C3A", cor: W, n: 9, larg: 0.22 }], lado: "estampa", gola: W, punho: "#1F5C3A", calcao: W, meia: W, costas: liso("#1F5C3A"), detalhes: [["polo", { cor: W }]], patrocinios: [["historicos/patrocinios/parmagol-faixa", 0.5, 0.52, 0.58]] },
  "palmeiras-1999": { camisa: ["finas", { base: "#1E6B3A", cor: "#2F8A50", n: 13, larg: 0.3 }], lado: "#1E6B3A", gola: W, punho: W, calcao: W, meia: "#1E6B3A", escudoEm: [0.5, 0.33], patrocinios: [["historicos/patrocinios/parmagol", 0.5, 0.52, 0.5]] },
  "palmeiras-2007": lisa("#A8D524", { gola: "#2E8B4A", punho: "#2E8B4A", calcao: "#2E8B4A", meia: "#003000", numero: "#003000" }),
  "palmeiras-2017": lisa("#0F3D26", { gola: "#D9B56A", punho: "#D9B56A", numero: "#D9B56A", contorno: K, escudo: "historicos/palmeiras-2017" }),

  "bahia-1931": lisa(W, { punho: "#0B3C8C", calcao: "#0B3C8C", meia: "#D0202E", numero: "#0B3C8C", escudo: null }),
  "bahia-1934": lisa("#0B3C8C", { camisa: faixas("#0B3C8C", [0.42, 0.06, W], [0.48, 0.05, "#D0202E"], [0.53, 0.06, W]), mangas: duas(faixas("#0B3C8C", [0.48, 0.2, W], [0.68, 0.1, "#D0202E"])), gola: "#D0202E", calcao: W, escudo: null }),
  "bahia-1959": lisa(W, { gola: "#0B3C8C", calcao: "#0B3C8C", meia: "#8D9196", numero: "#0B3C8C", escudo: null }),
  "bahia-1988": { camisa: ["listras", { cores: ["#0B3C8C", "#D0202E"], n: 9, fio: W }], lado: "estampa", gola: W, punho: W, calcao: "#0B3C8C", meia: W, escudo: "historicos/bahia-1988", patrocinios: [["historicos/patrocinios/toca-bola", 0.5, 0.54, 0.56]], detalhes: [["polo", { cor: W }]] },
  "bahia-2019": { camisa: ["listras", { cores: ["#0B4FB3", "#D0202E"], n: 7, fio: W }], lado: "#0B4FB3", gola: W, punho: W, calcao: "#0B4FB3", meia: "#D0202E", detalhes: [["oleo", { cor: K }]], detalhesCostas: [["oleo", { cor: K }]] },
  "bahia-2022": lisa("#D3205F", { gola: "#14283F", calcao: W, numero: "#FBE3EA", contorno: "#7A1038", escudo: "historicos/bahia-2022", detalhes: [["jugo", { cor: "#14283F" }]], detalhesCostas: [["jugo", { cor: "#14283F" }]] }),
  "bahia-2026": lisa("#14283F", { camisa: ["tom", { base: "#14283F", cor: "#0C1A2C" }], gola: "#D9BC74", numero: "#D9BC74", contorno: K, escudo: "historicos/bahia-2026", detalhes: [["lados", { cor: "#D9BC74" }]], detalhesCostas: [["lados", { cor: "#D9BC74" }]] }),

  "nautico-1967": { camisa: ["listras", { cores: [R, W], n: 9 }], lado: R, gola: W, punho: W, calcao: W, meia: R, escudo: "historicos/nautico-1967" },
  "nautico-1972": { camisa: ["listras", { cores: [R, W], n: 15 }], lado: "estampa", gola: R, punho: R, calcao: W, meia: R, escudo: "historicos/nautico-1972" },
  "nautico-1997": { camisa: ["listras", { cores: ["#F00000", W], n: 9 }], lado: "estampa", gola: W, punho: W, calcao: W, meia: "#F00000", detalhes: [["polo", { cor: W }]], escudo: "historicos/nautico-1997" },
  "nautico-2005": lisa("#D8142A", { camisa: ["finas", { base: "#D8142A", cor: W, n: 9, larg: 0.07 }], gola: W, punho: W, calcao: W, escudo: "historicos/nautico-1997", escudoEm: [0.5, 0.33] }),
  "nautico-2012": lisa("#6CCDB8", { camisa: ["chevron", { base: "#6CCDB8", cor: W, borda: "#D8232A" }], gola: W, punho: "#D8232A", numero: "#D8232A", meias: faixas("#6CCDB8", [0, 0.2, "#D8232A"]), escudo: "historicos/nautico-2012" }),
  "nautico-2015": { camisa: ["listras", { cores: ["#C4163F", "#8E1038"], n: 7 }], lado: "#8E1038", gola: "#C4163F", punho: "#C4163F", calcao: "#C4163F", meia: "#C4163F", numero: W, contorno: "#5A0A24" },
  "nautico-2019": lisa("#6B1A2C", { gola: "#D5D5D8", numero: "#D5D5D8", contorno: K, escudo: "historicos/nautico-2019" }),
  "nautico-2022": { camisa: ["listras", { cores: [W, "#F00000"], n: 7 }], lado: W, mangas: duas(faixas(W, [0.45, 0.2, "#F00000"])), gola: "#F00000", punho: W, calcao: W, meia: "#F00000" },
  "nautico-2025": { camisa: ["metades", { cores: ["#FF0000", W] }], lado: W, mangas: [liso("#FF0000"), liso(W)], gola: "#FF0000", punho: W, calcao: W, meia: "#FF0000", numero: K, escudo: "historicos/nautico-2025" },

  "csa-1994": { camisa: ["listras", { cores: [CELESTE, W], n: 7 }], lado: CELESTE, gola: W, punho: W, calcao: W, meia: CELESTE, meias: faixas(CELESTE, [0, 0.2, W]), numero: "#1C5FA8", escudo: "historicos/csa-1994", patrocinios: [["historicos/patrocinios/kigolaco", 0.5, 0.53, 1]], detalhes: [["polo", { cor: W }]] },
  "csa-1999": lisa("#0000E0", { gola: W, punho: "#1E90FF", detalhes: [["polo", { cor: W }]], escudo: "historicos/csa-1994" }),
  "csa-2019": lisa("#1A1A1C", { camisa: ["lanca", { base: "#1A1A1C", cor: "#1F3FE0" }], gola: "#1F3FE0", punho: "#1F3FE0", numero: "#1F3FE0", detalhes: [["polo", { cor: K }]] }),
  "csa-2021": { camisa: ["finas", { base: "#E3BE2E", cor: "#C99A00", n: 6, larg: 0.5 }], lado: "#0000E0", gola: "#0000E0", punho: "#0000E0", calcao: "#0000E0", meia: "#0000E0", numero: "#0000E0" },
  "csa-2022": lisa(W, { camisa: ["tom", { base: W, cor: "#E6E6E2" }], gola: "#1F55C8", punho: "#1F55C8", numero: "#1F55C8", detalhes: [["jugo", { cor: "#1F55C8" }]], detalhesCostas: [["jugo", { cor: "#1F55C8" }]] }),
  "csa-2024": { camisa: ["aros", { cores: ["#0000E0", W], n: 5 }], lado: W, gola: W, punho: "#0000E0", calcao: W, meia: "#0000E0", detalhes: [["polo", { cor: W }]] },
  "csa-2025": { camisa: ["listras", { cores: ["#1230C8", W], n: 5 }], lado: "#1230C8", gola: "#1230C8", punho: "#1230C8", calcao: "#1230C8", meia: "#1230C8" },

  "abc-1915": lisa(W, { camisa: faixas(W, [0.44, 0.13, K]), gola: K, calcao: K, meia: K, escudo: null }),
  "abc-2001": { camisa: ["listras", { cores: [K, W], n: 5 }], lado: K, gola: K, punho: K, calcao: K, meia: K, escudo: "historicos/abc-2004", patrocinios: [["historicos/patrocinios/bala-gols", 0.5, 0.53, 0.5]], detalhes: [["polo", { cor: K }]] },
  "abc-2004": lisa(W, { lado: K, gola: K, punho: "#F9C10A", calcao: K, detalhes: [["ombros", { cor: K }]], escudo: "historicos/abc-2004" }),
  "abc-2009": lisa(W, { camisa: ["finas", { base: W, cor: "#BDBDBD", n: 6, larg: 0.55 }], costas: liso(W), lado: K, punho: W, detalhes: [["lados", { cor: K }], ["ombros", { cor: K }]], detalhesCostas: [["lados", { cor: K }], ["ombros", { cor: K }]], escudo: "historicos/abc-2004" }),
  "abc-2010": lisa("#F9C10A", { camisa: faixas("#F9C10A", ...[2, 3, 4, 5, 6, 7].map((i) => [i / 8, 0.012, K])), costas: liso("#F9C10A"), gola: K, calcao: K, numero: K, escudo: "historicos/abc-2004" }),
  "abc-2010-listrada": { camisa: ["listras", { cores: [K, W], n: 9 }], lado: K, gola: W, punho: W, calcao: K, meia: K, escudo: "historicos/abc-2004" },
  "abc-2013": { camisa: ["listras", { cores: ["#2A5C88", K], n: 7 }], lado: "#2A5C88", gola: K, punho: K, calcao: K, meia: K, numero: W, contorno: K },
  "abc-2021": lisa(W, { camisa: ["finas", { base: W, cor: "#A8A8A8", n: 11, larg: 0.22 }], gola: K, calcao: K }),
  "abc-2023": lisa("#4B1D9E", { camisa: ["ondas", { base: "#4B1D9E", cor: "#6233BC" }], gola: W, punho: W, calcao: K }),
  "abc-2024-excursao": lisa(W, { camisa: ["mapa", { base: W, cor: "#C9C9C9" }], gola: K, calcao: K }),
  "abc-2024-consciencia": lisa("#241A1E", { camisa: ["tom", { base: "#241A1E", cor: "#5A4A50" }], gola: "#9A9A9A", punho: K, calcao: K, meia: K }),
};
