// The shirts to play in (docs/features/uniforme-nos-jogos.md): today's two kits, the historical
// ones the account has and, as shadows, the ones still to come out of the shop's boxes. A strip of
// photos (uniformes/<id>.webp), free of Three.js: the Mano a Mano and the Garrincha show it in the
// room's selection (selecao.js), the Figurinha in its form. The server checks whose each one is.
import { esc } from "./escolha.js";

const V = new URL(import.meta.url).search; // the deploy's version, from the import map
const HOJE = { casa: "Titular", fora: "Reserva" };
const GUARDADA = "geral:camisa:"; // + club: the last shirt played in

let dados = null; // {conta, minhas, pecas}; no `pecas` for a visitor
let pedido = null;
/** Asks for the collection once per page; `aoChegar` is called when it is in. */
export function pedirColecao(aoChegar) {
  pedido ??= fetch("/api/colecao", { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .catch(() => null)
    .then((d) => (dados = d));
  pedido.then((d) => d && aoChegar());
}

const pecasDe = (time) => (dados?.pecas ?? []).filter((p) => p.clube === time);
const tenho = (id) => Boolean(dados?.minhas.includes(id));

/** What I may wear for this club, in the strip's order. */
export const minhasCamisas = (time) => ["casa", "fora", ...pecasDe(time).filter((p) => tenho(p.id)).map((p) => p.id)];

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

/** The strip. `uso`: the shirt on; `bloqueada`: the one the other wears (same club); `parada`: no
 * more changes. Each button carries data-sl="kit" and data-valor. */
export function htmlCamisas({ time, uso, bloqueada = null, parada = false }) {
  const botao = (id, nome, nota, raridade = "") => {
    const presa = parada || id === bloqueada;
    const porque = id === bloqueada ? "O outro já veste essa" : nota;
    return `<li><button type="button" class="sl-camisa ${raridade}${id === uso ? " foco" : ""}" data-sl="kit" data-valor="${esc(id)}" aria-pressed="${id === uso}"${presa ? ' aria-disabled="true"' : ""}>${foto(id in HOJE ? `${time}-${id}` : id)}<b>${esc(nome)}</b><small>${esc(porque)}</small></button></li>`;
  };
  const pecas = pecasDe(time);
  const minhas = pecas.filter((p) => tenho(p.id)).map((p) => botao(p.id, p.nome, p.ano, p.raridade));
  const faltam = pecas
    .filter((p) => !tenho(p.id))
    .map((p) => `<li><a class="sl-camisa falta ${p.raridade}" href="/loja" target="_blank" title="Sai nas caixas da loja">${foto(p.id)}<b>${esc(p.nome)}</b><small>${p.ano}, falta</small></a></li>`);
  const convite = dados && !dados.conta ? `<li><a class="sl-camisa convite" href="/loja" target="_blank"><b>Camisas históricas</b><small>Com uma conta grátis, as que você ganhar na loja aparecem aqui.</small></a></li>` : "";
  return `<ul class="sl-camisas" aria-label="Camisas">${botao("casa", HOJE.casa, "Atual")}${botao("fora", HOJE.fora, "Atual")}${minhas.join("")}${faltam.join("")}${convite}</ul>`;
}

/** Puts back the strip's scroll after a redraw, with the shirt on in sight. */
export function rolarCamisas(ul, antes) {
  if (!ul) return;
  if (antes !== null) ul.scrollLeft = antes;
  const uso = ul.querySelector(".foco");
  if (!uso) return;
  const [a, b] = [uso.offsetLeft - 16, uso.offsetLeft + uso.offsetWidth + 16];
  if (a < ul.scrollLeft) ul.scrollLeft = a;
  else if (b > ul.scrollLeft + ul.clientWidth) ul.scrollLeft = b - ul.clientWidth;
}
