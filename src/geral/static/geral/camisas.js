// The shirts to play in (docs/features/uniforme-nos-jogos.md): today's two kits and the historical
// ones the account has; with none of the club, one card leads to the shop. A strip of
// photos (uniformes/<id>.webp), free of Three.js: the Mano a Mano and the Garrincha show it in the
// room's selection (selecao.js), the Figurinha in its form. The server checks whose each one is.
import { esc } from "./escolha.js";
import { VAGAS } from "./idolos.js";

const V = new URL(import.meta.url).search; // the deploy's version, from the import map
const HOJE = { casa: "Titular", fora: "Reserva" };
const GUARDADA = "geral:camisa:"; // + club: the last shirt played in

let dados = null; // {conta, pecas, idolos: mine}; null too when the site has no accounts
let pedido = null;
/** Asks for the collection once per page; `aoChegar` is called when it is in, or failed. */
export function pedirColecao(aoChegar) {
  pedido ??= fetch("/api/colecao", { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .catch(() => null)
    .then((d) => (dados = d));
  pedido.then(aoChegar);
}

const pecasDe = (time) => (dados?.pecas ?? []).filter((p) => p.clube === time);

/** What I may wear for this club, in the strip's order. */
export const minhasCamisas = (time) => ["casa", "fora", ...pecasDe(time).map((p) => p.id)];

/** The last shirt played in with this club, if still mine; else the first kit. */
export function camisaGuardada(time) {
  try {
    const u = localStorage.getItem(GUARDADA + time);
    return minhasCamisas(time).includes(u) ? u : "casa";
  } catch {
    return "casa";
  }
}
export function guardarCamisa(time, u) {
  try {
    localStorage.setItem(GUARDADA + time, u);
  } catch {
    /* private mode */
  }
}

/** A kit's name; `peca` ({nome, ano}) comes with the room's `estado` for the historical ones. */
export const nomeDaCamisa = (u, peca) => HOJE[u] ?? (peca ? `${peca.nome}, ${peca.ano}` : "");

const foto = (id) => `<img src="/static/geral/uniformes/${esc(id)}.webp${V}" alt="" width="300" height="280">`;

/** The strip. `bot`: it dresses the bot, with my shirts of its club. `uso`: the shirt on; `bloqueada`: the one the other wears (same club); `parada`: no
 * more changes. Each button carries data-sl="kit" and data-valor. */
export function htmlCamisas({ time, uso, bloqueada = null, parada = false, bot = false }) {
  const botao = (id, nome, nota, raridade = "") => {
    const presa = parada || id === bloqueada;
    const porque = id === bloqueada ? (bot ? "Você já veste essa" : "O outro já veste essa") : nota;
    return `<li><button type="button" class="sl-camisa ${raridade}${id === uso ? " foco" : ""}" data-sl="kit"${bot ? ' data-bot="1"' : ""} data-valor="${esc(id)}" aria-pressed="${id === uso}"${presa ? ' aria-disabled="true"' : ""}>${foto(id in HOJE ? `${time}-${id}` : id)}<b>${esc(nome)}</b><small>${esc(porque)}</small></button></li>`;
  };
  const minhas = pecasDe(time).map((p) => botao(p.id, p.nome, p.ano, p.raridade));
  const convite = dados && !minhas.length && !bot ? `<li><a class="sl-camisa convite" href="/loja" target="_blank"><b>Camisas históricas</b><small>${dados.conta ? "As que você ganhar na loja aparecem aqui." : "Com uma conta grátis, as que você ganhar na loja aparecem aqui."}</small></a></li>` : "";
  return carrossel(`${botao("casa", HOJE.casa, "Atual")}${botao("fora", HOJE.fora, "Atual")}${minhas.join("")}${convite}`, bot ? "Camisas do bot" : "Camisas");
}

// ---- the idols who take my kicks (docs/features/idolos.md) -----------------------------------
const ORDEM = "geral:idolos:"; // + club: the last order played in, as JSON

const idolosDe = (time) => (dados?.idolos ?? []).filter((i) => i.clube === time);
/** The site has accounts, and so the shop. */
export const temLoja = () => dados !== null;
export const temIdolos = (time) => idolosDe(time).length > 0;

/** The last order with this club, of the ones still mine; who never chose has all of them in. */
export function ordemGuardada(time) {
  const meus = idolosDe(time).map((i) => i.id);
  try {
    const ordem = JSON.parse(localStorage.getItem(ORDEM + time));
    return Array.isArray(ordem) ? ordem.filter((id) => meus.includes(id)) : meus;
  } catch {
    return meus;
  }
}
export function guardarOrdem(time, ordem) {
  try {
    localStorage.setItem(ORDEM + time, JSON.stringify(ordem));
  } catch {
    /* private mode */
  }
}

/** A tap on an idol: he kicks first; if he already did, he goes to the bench. */
export const mudarOrdem = (ordem, id) => (ordem[0] === id ? ordem.slice(1) : [id, ...ordem.filter((o) => o !== id)]);

/** The strip of my idols of this club: who kicks, in order, then the bench, then the places left
 * to anyone. `vez`: what the game calls a turn. Buttons carry data-sl="idolo" and data-valor. */
export function htmlIdolos({ time, ordem, vez, parada = false }) {
  const meus = Object.fromEntries(idolosDe(time).map((i) => [i.id, i]));
  const fila = [...ordem.filter((id) => meus[id]), ...Object.keys(meus).filter((id) => !ordem.includes(id))];
  const cartoes = fila.map((id) => {
    const n = ordem.indexOf(id);
    return `<li><button type="button" class="sl-camisa ${meus[id].raridade}${n < 0 ? " banco" : ""}" data-sl="idolo" data-valor="${esc(id)}" aria-pressed="${n >= 0}"${parada ? ' aria-disabled="true"' : ""}><img src="/static/geral/idolos/${esc(id)}.webp${V}" alt="" width="300" height="280"><b>${esc(meus[id].nome)}</b><small>${n < 0 ? "No banco" : `${n + 1}ª ${vez}`}</small></button></li>`;
  });
  for (let n = fila.length; fila.length && n < VAGAS; n++) cartoes.push(`<li><div class="sl-camisa vago"><i aria-hidden="true">${n + 1}</i><b>Comum</b><small>${n + 1}ª ${vez}</small></div></li>`);
  if (!fila.length) cartoes.push(`<li><a class="sl-camisa convite" href="/loja/idolos" target="_blank"><b>Ídolos</b><small>${dados?.conta ? "Os que você ganhar na loja" : "Com uma conta grátis, os que você ganhar na loja"} batem as suas ${vez}s.</small></a></li>`);
  return carrossel(cartoes.join(""), "Ídolos");
}

const seta = (d, rotulo, sinal) => `<button type="button" class="sl-seta" data-rola="${d}" aria-label="${rotulo}">${sinal}</button>`;
const carrossel = (itens, nome) => `<div class="sl-carrossel">${seta(-1, "Anteriores", "◄")}<ul class="sl-camisas" aria-label="${nome}">${itens}</ul>${seta(1, "Mais", "►")}</div>`;

/** Puts back the strip's scroll after a redraw; with `mostrar`, the shirt on comes in sight. */
export function rolarCamisas(ul, antes, mostrar) {
  if (!ul) return;
  medir(ul);
  if (antes !== null) ul.scrollLeft = antes;
  const uso = mostrar && ul.querySelector(".foco");
  if (uso) {
    const [a, b] = [uso.offsetLeft - BORDA, uso.offsetLeft + uso.offsetWidth + BORDA];
    if (a < ul.scrollLeft) ul.scrollLeft = a;
    else if (b > ul.scrollLeft + ul.clientWidth) ul.scrollLeft = b - ul.clientWidth;
  }
  setas(ul);
}

// ---- the carousel: only whole shirts in sight, and an arrow beside them for each side with more ----
const [CARTAO, MENOR, VAO, BORDA] = [116, 88, 12, 10]; // px; the gap and the edge as in selecao.css
/** Fits a whole number of shirts between the arrows (none, when all of them fit). */
function medir(ul) {
  const caixa = ul.parentElement;
  const n = ul.children.length + (ul.querySelector(".convite") ? 1 : 0); // the card to the shop is two wide
  caixa.classList.toggle("rola", n * (CARTAO + VAO) - VAO + 2 * BORDA > caixa.clientWidth);
  const largura = ul.clientWidth - 2 * BORDA + VAO;
  const cabem = Math.max(1, Math.floor(largura / (MENOR + VAO)));
  const cartao = caixa.classList.contains("rola") ? largura / cabem - VAO : CARTAO;
  caixa.style.setProperty("--cartao", `${cartao}px`);
}
function setas(ul) {
  const [antes, depois] = ul.parentElement.querySelectorAll(".sl-seta");
  antes.disabled = ul.scrollLeft < 8;
  depois.disabled = ul.scrollLeft + ul.clientWidth > ul.scrollWidth - 8;
}
if (typeof document !== "undefined") {
  document.addEventListener("click", (e) => {
    const seta = e.target.closest?.("[data-rola]");
    if (!seta) return;
    const ul = seta.parentElement.querySelector(".sl-camisas");
    const calmo = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pagina = ul.clientWidth - 2 * BORDA + VAO; // the shirts in sight
    ul.scrollBy({ left: Number(seta.dataset.rola) * pagina, behavior: calmo ? "auto" : "smooth" });
  });
  const olhar = (alvo) => alvo.matches?.(".sl-camisas") && setas(alvo);
  document.addEventListener("scroll", (e) => olhar(e.target), true); // scroll does not bubble
  globalThis.addEventListener?.("resize", () => document.querySelectorAll(".sl-camisas").forEach((ul) => (medir(ul), setas(ul))));
}
