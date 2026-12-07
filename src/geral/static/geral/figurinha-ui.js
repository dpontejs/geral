// Figurinha: the pure pieces of its screens (no DOM, no network), shared by figurinha.js and run
// by the tests with node. The sticker is the "A · álbum antigo" of the mockups (dev, 2026-12-04).

export const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const ESTRELA = 8; // forca_do_time.py ESTRELA
const ORIGEM = { jogada: "", falta: "de falta", penalti: "de pênalti" };

/** "Edson (Edson Felipe da Cruz)" -> "Edson": the name printed on the sticker. */
export const nomeCurto = (nome) => String(nome ?? "").split(" (")[0];

/** The sticker's album number: stable for a card, 1–999. */
export function numeroDaFigurinha(id) {
  let h = 0;
  for (const c of String(id)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return (h % 999) + 1;
}

/**
 * A sticker's HTML. `foto`: the portrait's data URL (retrato-3d.js), or none (no WebGL: the
 * club's colour alone). `funde`: the "2/3 → ★2" tag of a copy that would fuse. `cor`: the photo's
 * background, the club's (retrato-3d.js corDoClube).
 */
export function cartaHtml(carta, { estrelas = 1, foto = null, funde = "", cor = "" } = {}) {
  const lenda = carta.epoca === "lenda";
  const forca = Math.min(99, carta.forca + ESTRELA * (estrelas - 1));
  const hab = carta.habilidade?.texto;
  const classes = ["fg-carta", `fg-${esc(carta.clube)}`, lenda ? "fg-lenda" : "", estrelas > 1 ? "fg-brilho" : ""].filter(Boolean).join(" ");
  return (
    `<div class="${classes}" data-carta="${esc(carta.id)}"${/^#[0-9a-f]{3,8}$/i.test(cor) ? ` style="--cor:${cor}"` : ""}>` +
    `<div class="fg-foto">${foto ? `<img src="${esc(foto)}" alt="">` : ""}</div>` +
    `<span class="fg-no">Nº ${String(numeroDaFigurinha(carta.id)).padStart(3, "0")}</span>` +
    `<img class="fg-esc" src="/static/geral/escudos-16bit/${esc(carta.clube)}.png" alt="">` +
    (lenda ? '<span class="fg-faixa">LENDA</span>' : "") +
    (funde ? `<span class="fg-funde">${esc(funde)}</span>` : "") +
    `<div class="fg-nome">${esc(nomeCurto(carta.nome))}</div>` +
    `<div class="fg-meta"><span>${esc(carta.posicao)} <span class="fg-estrelas" aria-label="${estrelas} estrela${estrelas > 1 ? "s" : ""}">${"★".repeat(estrelas)}</span></span><span class="fg-forca">${forca}</span></div>` +
    (hab ? `<div class="fg-hab">${esc(hab)}</div>` : "") +
    "</div>"
  );
}

/** One line for a lance: "Zico, 37': gol de falta." (cards by id, from the estado's `cartas`). */
export function narracao(lance, cartas) {
  const quem = lance.autor && cartas[lance.autor] ? `${nomeCurto(cartas[lance.autor].nome)}, ` : "";
  const goleiro = lance.goleiro && cartas[lance.goleiro] ? nomeCurto(cartas[lance.goleiro].nome) : "";
  const origem = ORIGEM[lance.origem] ?? "";
  let fim;
  if (lance.tipo === "gol") fim = `gol${origem ? ` ${origem}` : ""}`;
  else if (lance.tipo === "trave") fim = `${lance.origem === "jogada" ? "chute" : origem.replace("de ", "")} na trave`;
  else fim = goleiro ? `${goleiro} defende` : "defendida";
  return `${quem}${lance.minuto}': ${fim}.`;
}

/**
 * The chemistry tags under the pitch: each club with 3+ cards (lit, +4 each: forca_do_time.py)
 * and the legends n/3. `nomes`: club slug -> name.
 */
export function selos(time, cartas, nomes = {}) {
  const em = time.filter(Boolean).map((e) => cartas[e.carta]).filter(Boolean);
  const porClube = {};
  for (const c of em) porClube[c.clube] = (porClube[c.clube] ?? 0) + 1;
  const lista = Object.entries(porClube)
    .filter(([, n]) => n >= 2)
    .sort((a, b) => b[1] - a[1])
    .map(([clube, n]) => ({ clube, texto: `${(nomes[clube] ?? clube).toUpperCase()} ×${n}${n >= 3 ? " · +4 ENTROSADO" : ""}`, aceso: n >= 3 }));
  const lendas = em.filter((c) => c.epoca === "lenda").length;
  lista.push({ texto: `LENDAS ${Math.min(lendas, 3)}/3`, aceso: lendas >= 3 });
  return lista;
}

/** The tag for a shop card the table already holds two of: buying it fuses (mesa.py _fundir). */
export function fundeCom(mesa, id) {
  const todos = [...(mesa.time ?? []), ...(mesa.banco ?? [])].filter((e) => e && e.carta === id);
  const conta = (n) => todos.filter((e) => e.estrelas === n).length;
  if (conta(1) < 2) return "";
  return conta(2) >= 2 ? "2/3 → ★3" : "2/3 → ★2";
}

/**
 * What the page does when its events stream drops, from three answers: the room's page status,
 * whether it now shows the súmula, and the events URL's status with our token. A gone token (403:
 * left from another tab, a stale storage) asks for a nickname again instead of reloading forever.
 */
export function depoisDaQueda({ pagina, sumula, token }) {
  if (pagina === 404) return "fechou";
  if (sumula) return "sumula";
  if (pagina >= 200 && pagina < 300 && token === 403) return "entrar";
  return "reconectar";
}

const FOCAVEIS = { vaga: /^(time|banco),[0-9]$/, acao: /^[a-z_]+$/, comprar: /^[0-9]$/ };

/** The selector that finds the focused control again after a redraw (`dataset` of the control),
 * or null. Only the values the page itself writes pass, so the selector is always valid. */
export function seletorDoFoco(dataset) {
  for (const [chave, padrao] of Object.entries(FOCAVEIS)) {
    if (dataset?.[chave] != null) return padrao.test(dataset[chave]) ? `[data-${chave}="${dataset[chave]}"]` : null;
  }
  return null;
}

const ENTRADA_MS = 1000; // the lances start a beat after the results open (the scene loads)

/** The page-clock time (performance.now() ms) the round's lances started, from the server's clock:
 * the results opened at `aberto` (sala.py; not the deadline, which a shootout elsewhere makes
 * longer); `recebido` is when this page got the `estado`. A page that reloads in the middle joins
 * the lance on screen, the same in every browser. */
export function inicioDosLances({ aberto, agora }, recebido) {
  return recebido - (Date.parse(agora) - Date.parse(aberto)) + ENTRADA_MS;
}

/** The lances on screen: every goal (a 3 × 6 shows nine), then the abilities, the post and the
 * saves up to MAX_LANCES, in minute order. sala.py prazo_da_partida gives a long one its time. */
export const MAX_LANCES = 4; // the round's moments on screen (mockup 4, dev 2026-12-04)
export function lancesNaTela(lances) {
  const peso = (l) => (l.habilidade ? 1 : l.tipo === "trave" ? 2 : 3);
  const gols = lances.filter((l) => l.tipo === "gol");
  const outros = lances.filter((l) => l.tipo !== "gol").sort((x, y) => peso(x) - peso(y));
  return [...gols, ...outros.slice(0, Math.max(0, MAX_LANCES - gols.length))].sort((x, y) => x.minuto - y.minuto);
}

/** The score just before `lance` (an element of `lances`, in minute order): by position, so two
 * goals in the same minute count one after the other. */
export function placarAntes(lances, lance) {
  const gols = [0, 0];
  for (const l of lances.slice(0, lances.indexOf(lance))) if (l.tipo === "gol") gols[l.time] += 1;
  return gols;
}
