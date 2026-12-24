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

/** The lances worth the wait: at most `max` (docs/features/leilao.md: the match must not break the
 * auction's pace), goals first and always the last one, then an ability, the post, a save. */
export const MAX_LANCES = 2;
export function lancesDoLeilao(lances, max = MAX_LANCES) {
  const peso = (l) => (l.tipo === "gol" ? 0 : l.habilidade ? 1 : l.tipo === "trave" ? 2 : 3);
  const gols = lances.filter((l) => l.tipo === "gol");
  const ultimo = gols.length ? [gols.at(-1)] : [];
  const resto = lances.filter((l) => l !== ultimo[0]).sort((x, y) => peso(x) - peso(y));
  const escolhidos = new Set([...ultimo, ...resto].slice(0, max));
  return lances.filter((l) => escolhidos.has(l)).sort((x, y) => x.minuto - y.minuto);
}
