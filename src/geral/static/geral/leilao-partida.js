// Leilão: a match of the round on screen, as a list of its goals and best moments.
import { esc, narracao } from "/static/geral/figurinha-ui.js";
import { lancesDoLeilao } from "/static/geral/leilao-ui.js";

const LEITURA_MS = 5000; // time to read the list before the page says it saw the match
let relogio = null; // {chave, id}

export function largarPartida() {
  clearTimeout(relogio?.id);
  relogio = null;
}

/** Shows match `r` in `el` and calls `aoFim(chave)` once it was seen. */
export function assistirPartida(el, { est, r, chave, nome, carta, aoFim }) {
  const mostra = new Set([...r.lances.filter((l) => l.tipo === "gol"), ...lancesDoLeilao(r.lances)]);
  const lances = r.lances.filter((l) => mostra.has(l)).sort((x, y) => x.minuto - y.minuto);
  el.innerHTML = `<div class="ticket fg-painel"><h2>${esc(nome(r.a))} ${r.placar[0]} × ${r.placar[1]} ${esc(nome(r.b))}</h2>
    <ol class="fg-lances">${lances.map((l) => `<li class="${l.tipo === "gol" ? "gol" : ""}">${l.autor ? `<span class="fg-mini">${carta(est.cartas[l.autor])}</span>` : ""}<div><b>${l.tipo === "gol" ? "GOL" : l.tipo === "trave" ? "TRAVE" : "DEFESA"} · ${esc(nome(l.time === 0 ? r.a : r.b))}</b><span>${esc(narracao(l, est.cartas))}</span></div></li>`).join("")}</ol>
    ${r.penaltis ? `<p>Pênaltis: ${r.penaltis[0]} × ${r.penaltis[1]}</p>` : ""}
    <p><b>${esc(nome(r.vencedor === 0 ? r.a : r.b))} venceu.</b></p></div>`;
  if (relogio?.chave === chave) return;
  largarPartida();
  relogio = { chave, id: setTimeout(() => aoFim(chave), LEITURA_MS) };
}
