// The idols (docs/features/idolos.md): each club's five, as data over the one shared doll, drawn from
// photos (sources: ~/geral-uniformes/idolos). Pure (no DOM, no Three.js), like visual-jogador.js.
//
// A look: `pele`, `cor` (hair; `sobrancelha` when the brows differ), `escala` (height over the
// doll's 1.78 m), and pieces for idolos-3d.js: `cabelo`, and `barba`: shells over the head. A shell
// is given at five bearings [forehead, temple, ear, behind the ear, nape]: from `topo` to `fim`
// (degrees down from the crown), `alto` cm thick (`cocuruto` at the crown), `cacho` [how much it
// curls, how fine], `cai` cm of loose hair hanging, `aba` the edge's taper (degrees), `meia` how
// far round it goes each side of the face (radians; all round when left out).

const RASPADO = { fim: [50, 58, 84, 112, 122], alto: [0.25, 0.25, 0.2, 0.2, 0.2], aba: 4 };
const CURTO = { fim: [50, 60, 86, 116, 126], alto: [1.3, 1.2, 0.8, 0.9, 0.9], cocuruto: 1.5, cacho: [0.25, 12] };
const ENTRADAS = { fim: [42, 40, 86, 116, 128], alto: [1.0, 0.9, 0.6, 0.8, 0.8], cocuruto: 1.1, cacho: [0.25, 12] };
const CRESPO = { fim: [48, 56, 90, 116, 126], alto: [0.9, 0.8, 0.6, 0.7, 0.7], cocuruto: 1.1, cacho: [0.35, 34] };
const TOPETE = { fim: [42, 48, 86, 114, 124], alto: [2.4, 1.3, 0.5, 0.6, 0.6], cocuruto: 1.7, cacho: [0.3, 12] };
const black = (v) => ({ fim: [48, 58, 96, 122, 132], alto: [v * 0.8, v * 0.95, v, v, v], cocuruto: v, cacho: [0.12, 34], aba: 9 });
const BIGODE = { topo: [112.5, 113, 178, 178, 178], fim: [118.5, 119.5, 178, 178, 178], alto: [0.3, 0.15, 0, 0, 0], aba: 2.5, meia: 0.4 };
const BARBICHA = { topo: [133, 142, 178, 178, 178], fim: [150, 152, 178, 178, 178], alto: [0.3, 0.1, 0, 0, 0], aba: 6, meia: 0.26 };
const CAVANHAQUE = { topo: [124, 150, 178, 178, 178], fim: [152, 156, 178, 178, 178], alto: [0.25, 0.1, 0, 0, 0], aba: 5, meia: 0.6 };
const BARBA = { topo: [121, 112, 88, 178, 178], fim: [156, 154, 146, 178, 178], alto: [0.35, 0.35, 0.25, 0, 0], aba: 5, meia: 1.65, cacho: [0.3, 40] };
const RALA = { topo: [120, 112, 92, 178, 178], fim: [156, 154, 146, 178, 178], alto: [0.12, 0.12, 0.1, 0, 0], aba: 5, meia: 1.65 };

// `festa`: how he celebrates a goal (comemoracao-3d.js), from a text or a photo of his; without a
// source, left out: the kick's own.
// `numero`: the ones marked (?) have no source, only the usual shirt of his position.
export const IDOLOS = {
  "flamengo-zico": { nome: "ZICO", numero: 10, festa: "alto", escala: 0.97, pele: "#D9A47C", cor: "#4A2E1B", cabelo: { fim: [50, 62, 104, 128, 140], alto: [2.0, 2.2, 1.7, 2.2, 2.2], cocuruto: 2.2, cai: [0, 0, 1.5, 7, 8], cacho: [0.4, 16] } },
  "flamengo-junior": { nome: "JÚNIOR", numero: 5, festa: "garoto", escala: 0.98, pele: "#B9794F", cor: "#1C1410", cabelo: black(3.2), barba: [BARBA, BIGODE] },
  "flamengo-gabigol": { nome: "GABIGOL", numero: 9, festa: "muque", escala: 1, pele: "#A9785A", cor: "#D5D2C6", sobrancelha: "#1C1512", cabelo: { fim: [46, 50, 80, 112, 122], alto: [1.4, 0.8, 0.25, 0.3, 0.3], cocuruto: 1.5, cacho: [0.4, 26] }, barba: [BARBA, BIGODE], corBarba: "#1C1512" },
  "flamengo-adriano": { nome: "ADRIANO", numero: 10, escala: 1.05, pele: "#9A6844", cor: "#2A1B13", cabelo: RASPADO, barba: [CAVANHAQUE], corBarba: "#5E3D28" },
  "flamengo-petkovic": { nome: "PETKOVIĆ", numero: 10, festa: "aviao", escala: 0.98, pele: "#DDA283", cor: "#3A2A1F", cabelo: { fim: [46, 52, 92, 120, 132], alto: [1.8, 1.3, 1.0, 1.2, 1.2], cocuruto: 1.7, cacho: [0.3, 11] } },

  "vasco-dinamite": { nome: "DINAMITE", numero: 10, festa: "aviao", escala: 1.04, pele: "#C98F66", cor: "#241710", cabelo: { fim: [52, 66, 106, 130, 142], alto: [2.8, 3.2, 3.0, 3.2, 3.0], cocuruto: 3.0, cai: [0, 0, 3, 8, 9], cacho: [0.6, 20] } },
  "vasco-romario": { nome: "ROMÁRIO", numero: 11, escala: 0.94, pele: "#8F5E40", cor: "#17110E", cabelo: { ...CRESPO, alto: [0.6, 0.5, 0.4, 0.4, 0.4], cocuruto: 0.7 } },
  "vasco-edmundo": { nome: "EDMUNDO", numero: 10, festa: "vassoura", escala: 0.99, pele: "#D9A47C", cor: "#17110D", cabelo: ENTRADAS, barba: [RALA], corBarba: "#A87C5E" },
  "vasco-juninho": { nome: "JUNINHO", numero: 8, escala: 1, pele: "#DFAE92", cor: "#2F231C", cabelo: { fim: [56, 62, 92, 120, 132], alto: [1.7, 1.5, 1.0, 1.2, 1.2], cocuruto: 1.8, cacho: [0.35, 13] } }, // (?)
  "vasco-maurogalvao": { nome: "MAURO GALVÃO", numero: 4, escala: 1.01, pele: "#D6A07E", cor: "#1D1613", cabelo: { fim: [44, 48, 94, 122, 134], alto: [2.0, 1.6, 1.2, 1.6, 1.6], cocuruto: 2.0, cacho: [0.45, 15] } }, // (?)

  "palmeiras-ademir": { nome: "ADEMIR DA GUIA", numero: 10, escala: 1.01, pele: "#DDA880", cor: "#C08A4E", cabelo: { fim: [46, 56, 100, 118, 128], alto: [1.2, 1.2, 0.8, 1.0, 1.0], cocuruto: 1.4, cacho: [0.35, 34] } },
  "palmeiras-evair": { nome: "EVAIR", numero: 9, festa: "aviao", escala: 1.03, pele: "#CF9870", cor: "#1C1410", cabelo: { ...CURTO, fim: [44, 50, 88, 118, 130] } },
  "palmeiras-dudu": { nome: "DUDU", numero: 7, escala: 0.94, pele: "#B07D5C", cor: "#1A1716", cabelo: { ...TOPETE, alto: [1.7, 0.9, 0.2, 0.25, 0.25], cocuruto: 1.5 } },
  "palmeiras-alex": { nome: "ALEX", numero: 10, escala: 0.99, pele: "#C5966F", cor: "#4A3A2E", cabelo: RASPADO },
  "palmeiras-veiga": { nome: "RAPHAEL VEIGA", numero: 23, escala: 1, pele: "#D3A585", cor: "#181412", cabelo: { ...TOPETE, alto: [2.0, 1.3, 0.5, 0.6, 0.6] } },

  "bahia-bobo": { nome: "BOBÔ", numero: 8, escala: 0.98, pele: "#E0AE88", cor: "#3A2417", cabelo: { ...CURTO, fim: [50, 62, 96, 124, 136], alto: [1.8, 1.6, 1.2, 1.5, 1.5], cocuruto: 1.9 } },
  "bahia-beijoca": { nome: "BEIJOCA", numero: 9, festa: "beijinhos", escala: 1, pele: "#C98F72", cor: "#2A1D18", cabelo: { fim: [54, 64, 108, 130, 142], alto: [1.6, 1.8, 1.6, 2.0, 2.0], cocuruto: 1.7, cai: [0, 0, 3, 9, 10], cacho: [0.45, 13] }, barba: [BIGODE, BARBICHA] },
  "bahia-raudinei": { nome: "RAUDINEI", numero: 15, festa: "ceu", escala: 1.02, pele: "#C08F74", cor: "#1E1511", cabelo: { fim: [54, 60, 92, 120, 130], alto: [1.7, 1.6, 0.9, 1.1, 1.1], cocuruto: 1.8, cacho: [0.5, 15] }, barba: [BIGODE] },
  "bahia-charles": { nome: "CHARLES", numero: 9, escala: 1, pele: "#9C6A4C", cor: "#15100D", cabelo: { fim: [46, 52, 92, 118, 128], alto: [2.6, 2.0, 1.2, 1.4, 1.4], cocuruto: 2.7, cacho: [0.3, 30] } }, // (?)
  "bahia-marceloramos": { nome: "MARCELO RAMOS", numero: 9, escala: 1, pele: "#C08560", cor: "#17110E", cabelo: CRESPO }, // (?)

  "nautico-kuki": { nome: "KUKI", numero: 11, escala: 0.94, pele: "#A87450", cor: "#14100D", cabelo: TOPETE },
  "nautico-bita": { nome: "BITA", numero: 9, escala: 0.99, pele: "#DDB094", cor: "#2F251D", cabelo: { fim: [46, 52, 88, 118, 128], alto: [2.2, 1.6, 0.8, 1.0, 1.0], cocuruto: 2.2, cacho: [0.35, 14] } }, // (?)
  "nautico-jorgemendonca": { nome: "J. MENDONÇA", numero: 8, escala: 1, pele: "#6E4128", cor: "#2A2019", cabelo: black(6.5) }, // (?)
  "nautico-acosta": { nome: "ACOSTA", numero: 9, escala: 1.05, pele: "#A9745C", cor: "#1C1410", cabelo: RASPADO, barba: [RALA], corBarba: "#7C5140" }, // (?)
  "nautico-jeancarlos": { nome: "JEAN CARLOS", numero: 10, escala: 0.99, pele: "#DBB09A", cor: "#14100E", cabelo: TOPETE },

  "csa-jacozinho": { nome: "JACOZINHO", numero: 11, escala: 0.91, pele: "#B97A58", cor: "#15100D", cabelo: { fim: [48, 56, 92, 118, 128], alto: [1.6, 1.4, 1.0, 1.2, 1.2], cocuruto: 1.9, cacho: [0.5, 24] } }, // (?)
  "csa-dida": { nome: "DIDA", numero: 10, festa: "punhos", escala: 0.98, pele: "#8A5A3E", cor: "#15100D", cabelo: { ...CRESPO, alto: [1.7, 1.4, 0.8, 0.9, 0.9], cocuruto: 1.9 } }, // (?)
  "csa-catanha": { nome: "CATANHA", numero: 9, festa: "gaivota", escala: 1, pele: "#7A4328", cor: "#1C120D", cabelo: RASPADO }, // (?)
  "csa-peu": { nome: "PEU", numero: 8, escala: 0.98, pele: "#7D5038", cor: "#1E1511", cabelo: black(3.8), barba: [BIGODE] }, // (?)
  "csa-didira": { nome: "DIDIRA", numero: 7, festa: "coracao", escala: 0.98, pele: "#8A5F48", cor: "#17110E", cabelo: RASPADO }, // (?)

  "abc-alberi": { nome: "ALBERI", numero: 10, escala: 1.02, pele: "#5A3824", cor: "#110D0B", cabelo: black(3.6) },
  "abc-marinho": { nome: "MARINHO", numero: 6, escala: 1, pele: "#DDA880", cor: "#D8AE5A", cabelo: { fim: [46, 60, 108, 130, 140], alto: [1.5, 1.8, 1.7, 1.9, 1.8], cocuruto: 1.5, cai: [0, 2, 9, 12, 12], cacho: [0.3, 9] } },
  "abc-wallyson": { nome: "WALLYSON", numero: 11, escala: 1, pele: "#9A6B50", cor: "#17110E", cabelo: { ...TOPETE, cocuruto: 2.2, cacho: [0.55, 18] } },
  "abc-danilo": { nome: "D. MENEZES", numero: 10, escala: 1, pele: "#8E6244", cor: "#15110E", cabelo: { ...black(3.0), fim: [46, 50, 96, 122, 132] } },
  "abc-sergioalves": { nome: "SÉRGIO ALVES", numero: 9, escala: 0.98, pele: "#C89478", cor: "#1E1612", cabelo: { fim: [52, 58, 94, 122, 132], alto: [2.4, 2.0, 1.2, 1.4, 1.4], cocuruto: 2.4, cacho: [0.4, 13] } }, // (?)
};

/**
 * The look (visual-jogador.js `visual`) of an idol taking a kick: his own, with how he runs up
 * from `base`, the look the kick would have had, and its celebration when he has none of his own. Null for an id that is nobody's.
 */
export function visualDoIdolo(id, base) {
  if (!Object.hasOwn(IDOLOS, id)) return null;
  const { nome, numero, escala, pele, cor, sobrancelha = cor, festa } = IDOLOS[id];
  const jeito = festa ? { ...base?.jeito, festa } : base?.jeito;
  return { ...base, jeito, idolo: id, nome, numero, escala, pele, corCabelo: sobrancelha, cabelo: "careca", faixa: null };
}

export const VAGAS = 5; // a club's kickers, in order (games/idolos.py)

/** The look of turn number `n` (0 is the first one of that side): the idol whose place it is in
 * `ordem` (ids), starting over after the fifth; in a place left empty, `base`, the usual one. */
export const batedor = (ordem, n, base) => visualDoIdolo(ordem?.[n % VAGAS], base) ?? base;
