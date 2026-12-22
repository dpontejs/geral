// The ingressos a finished match paid (docs/features/ingressos.md): a small paper ticket under the
// end of each game, and the balance at the top of the site goes up at once. The page asks the
// ledger by the match's key (`jogo/partida`), so the amount is the one paid, never a guess.
const NOMES = { "craque-do-dia": "Craque do dia", "onde-jogou": "Onde jogou?", "quem-e": "Quem é?", "velha-do-dia": "Velha do dia" };
const SOLOS = { carreira: "Carreira completa", "7a0": "Campanha completa" };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const plural = (n) => (n === 1 ? "ingresso" : "ingressos");
const TICKET = '<svg viewBox="0 0 24 16" width="40" height="27" aria-hidden="true" fill="currentColor"><path d="M0 0h24v5a3 3 0 0 0 0 6v5H0v-5a3 3 0 0 0 0-6z"/></svg>';

/** The ticket's html for a receipt, or "" when there is nothing to tell (an abandoned match). */
export function htmlGanho(r, jogo) {
  const etiqueta = (classe, canhoto, titulo, texto) =>
    `<aside class="ganho${classe}" role="status"><div class="canhoto">${canhoto}</div><div class="corpo"><b>${esc(titulo)}</b><span>${texto}</span></div></aside>`;
  if (!r.conta) {
    const titulo = NOMES[jogo] ? `O desafio de hoje vale ${r.vale}` : `${SOLOS[jogo] ?? "Partida online"} vale ${r.vale}`;
    return etiqueta(" convite", TICKET, titulo, `<a href="/conta/criar">Crie uma conta</a> e ganhe ingressos jogando: troque por camisas na Loja.`);
  }
  const hoje = `Hoje: ${r.hoje} ${plural(r.hoje)}.`;
  if (r.valor > 0) {
    const canhoto = `+${r.valor}<small>${plural(r.valor)}</small>`;
    if (NOMES[jogo]) return etiqueta("", canhoto, NOMES[jogo], `Jogos do dia hoje: ${r.do_dia} de ${r.teto_do_dia}.`);
    if (SOLOS[jogo]) return etiqueta("", canhoto, SOLOS[jogo], hoje);
    if (r.titulo && !r.partida) return etiqueta("", canhoto, "Campeão do torneio", `O título vale ${r.titulo}. ${hoje}`);
    const [participar, vencer] = r.paga.length ? r.paga : [r.partida, 0];
    const cheia = r.partida === participar + vencer; // a W.O. pays no bonus
    if (!r.online) return etiqueta("", canhoto, "Contra o bot", `Online vale ${participar}, e mais ${vencer} se vencer. ${hoje}`);
    if (r.titulo) return etiqueta("", canhoto, "Campeão da sala", `${r.partida} da partida e ${r.titulo} do título. ${hoje}`);
    if (r.venceu && cheia) return etiqueta("", canhoto, "Vitória online", `${participar} da partida e ${vencer} da vitória. ${hoje}`);
    return etiqueta("", canhoto, r.venceu ? "Vitória online" : "Partida online", hoje);
  }
  if (r.motivo === "do_dia") return etiqueta(" zero", "0", "Jogos do dia completos", `Eles já deram os ${r.teto_do_dia} de hoje. Partidas online ainda valem.`);
  if (r.motivo === "desistiu") return etiqueta(" zero", "0", "Você desistiu", "Acertando ou errando, só ganha ingresso quem vai até o fim.");
  if (r.motivo === "treino" && NOMES[jogo]) return etiqueta(" zero", "0", "Não contou", "Só o desafio de hoje, jogado com a conta aberta, vale ingresso.");
  return "";
}

const feitos = new Map(); // ref -> the ticket's html: a screen drawn again gets it back at once

/** Puts the notice before `antes` (once per match) and raises the balance at the top. */
export async function mostrarGanho(antes, ref) {
  if (!antes || antes.parentElement?.querySelector(`.ganho[data-ref="${CSS.escape(ref)}"]`)) return;
  if (feitos.has(ref)) {
    antes.insertAdjacentHTML("beforebegin", feitos.get(ref));
    return;
  }
  feitos.set(ref, ""); // asking already: a redraw meanwhile waits for the answer
  const jogo = ref.split("/")[0];
  let r = null;
  for (const espera of [0, 1500]) { // a room pays right after its end: ask again once if too soon
    if (espera) await new Promise((ok) => setTimeout(ok, espera));
    try {
      const resposta = await fetch(`/api/conta/ganho?ref=${encodeURIComponent(ref)}`, { cache: "no-store" });
      if (!resposta.ok) return feitos.delete(ref);
      r = await resposta.json();
    } catch {
      feitos.delete(ref); // the next redraw asks again
      return; // no notice is better than a wrong one
    }
    if (!r.conta || r.motivo !== "treino" || NOMES[jogo]) break;
  }
  const html = htmlGanho(r, jogo).replace("<aside", `<aside data-ref="${esc(ref)}"`);
  feitos.set(ref, html);
  if (!html) return;
  if (!antes.isConnected) antes = document.querySelector(`[data-ganho="${CSS.escape(ref)}"]`); // redrawn
  antes?.insertAdjacentHTML("beforebegin", html.replace('class="ganho', 'class="ganho chega'));
  const saldo = document.querySelector(".conta-link .saldo");
  const numero = saldo && [...saldo.childNodes].find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
  if (r.conta && numero && Number(numero.textContent) < r.saldo) { // only a gain the page has not counted
    saldo.insertAdjacentHTML("beforeend", `<span class="saldo-mais" aria-hidden="true">+${r.saldo - Number(numero.textContent)}</span>`);
    numero.textContent = r.saldo;
  }
}
