// Leilão: the pure pieces of its screens (no DOM, no network), run by the tests with node.

export const VEREDITO = { china: "Negócio da China!", justo: "Preço justo.", caro: "Pagou caro!" };

/** The team's slot a card plays in (elenco.py vaga_de). */
export const vagaDa = (c) => (c.posicao === "ZAG" || c.posicao === "LAT" ? "DEF" : c.posicao);

/** What player `i` is doing in the sale on screen. */
export function situacao({ fase, lote, jogadores }, i) {
  const j = jogadores[i];
  if (j.vidas <= 0) return "eliminado";
  if (lote?.lider === i) return fase === "vendido" ? "levou" : "maior lance";
  if (j.saiu) return "saiu";
  if (lote?.fora.includes(i)) return "fora desta";
  return fase === "vendido" ? "" : "na disputa";
}

/** The shootout as lances of the scene: each kick a penalty, only the kicker and the keeper.
 * `sorte`: the match's own dice (roteiro-lance.js gerador), the same in every browser. */
export const cobrancasDe = (r, sorte) =>
  (r.cobrancas ?? []).map((c, k) => ({
    minuto: null,
    time: c.time,
    tipo: c.gol ? "gol" : c.habilidade || sorte() < 0.75 ? "defesa" : "trave",
    origem: "penalti",
    autor: c.autor,
    goleiro: c.goleiro,
    habilidade: c.habilidade,
    disputa: true,
    k,
  }));
