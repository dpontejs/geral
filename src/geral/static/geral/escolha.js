// The team selection's create step (docs/features/mano-selecao.md): my club alone, before the room;
// the room's form comes after, with `htmlMeuTime`. Shared by the 3D games and kept free of
// Three.js: this grid is the page's first screen and must not wait for the 3D (~2 MB) to download.
// The room's live selection, with the kits, is selecao.js, which draws with the same pieces.
export const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const COLUNAS = 3;
const GUARDADO = "geral:time"; // the last team locked: the next room's cursor starts on it

/** The last team I locked, if still one of `times`: the next room's cursor starts on it. */
export function timeGuardado(times) {
  try {
    const t = localStorage.getItem(GUARDADO);
    return times.some((x) => x.slug === t) ? t : null;
  } catch {
    return null;
  }
}
export function guardar(t) {
  try {
    localStorage.setItem(GUARDADO, t);
  } catch {
    /* private mode */
  }
}

const PASSOS = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -COLUNAS, ArrowDown: COLUNAS };
/** Where an arrow key takes the cursor on the grid (wrapping around); null for other keys. */
export function passo(slugs, atual, tecla) {
  const d = PASSOS[tecla];
  if (d === undefined) return null;
  const i = slugs.indexOf(atual);
  return slugs[(i + d + slugs.length) % slugs.length];
}

/** One club's card: real crest, name; `cursor` is "1P" (mine: lit) or "2P" (the other's). */
export function cartao(t, { cursor = null, travado = false, botao = false, anima = "" } = {}) {
  const foco = cursor === "1P";
  const classe = `sl-time${foco ? " foco" : ""}${travado ? " travado" : ""}${anima ? ` ${anima}` : ""}`;
  const dentro = `<img src="${esc(t.escudo)}" alt=""><span>${esc(t.nome)}</span>${cursor ? `<i class="sl-cursor${foco ? "" : " p2"}" data-p="${cursor}"></i>` : ""}`;
  return botao
    ? `<li><button type="button" class="${classe}" data-sl="time" data-valor="${esc(t.slug)}" aria-pressed="${!!cursor}">${dentro}</button></li>`
    : `<li class="${classe}" aria-current="${!!cursor}">${dentro}</li>`;
}
export const escudoGrande = (t) => `<div class="sl-escudo-g"><img src="${esc(t.escudo)}" alt=""></div>`;
export const START = `<span class="sl-start" aria-hidden="true">►</span>`;
export const TECLAS = `<div class="sl-teclas"><span><kbd>◄</kbd><kbd>►</kbd><kbd>▲</kbd><kbd>▼</kbd> mover</span><span><kbd>Enter</kbd> escolher</span><span><kbd>Esc</kbd> trocar</span></div>`;

/** The create step: my club alone, before there is a room (no clock, no rival). */
export function htmlEscolha({ jogo, times, cursor }) {
  const t = times.find((x) => x.slug === cursor) ?? times[0];
  return `<div class="sl" role="region" aria-label="Escolha seu time">
    <header class="sl-faixa"><h2>Escolha seu time</h2><div class="sl-modo">${esc(jogo)}</div><div class="sl-passo">Passo <b>1</b> de 2</div></header>
    <section class="sl-criar">
      <div class="sl-confronto so"><div class="sl-escolhido meu">${escudoGrande(t)}<div><div class="sl-lado">Seu time</div><div class="sl-nome">${esc(t.nome)}</div></div></div></div>
      <div class="sl-painel"><header>Clubes da Geral<span class="sl-estado">Toque duas vezes para confirmar</span></header>
        <ul class="sl-grade">${times.map((x) => cartao(x, { cursor: x.slug === t.slug ? "1P" : null, botao: true, anima: x.slug === t.slug ? "salta" : "" })).join("")}</ul></div>
    </section>
    <footer class="sl-rodape">
      <button type="button" class="sl-btn" data-sl="aleatorio"><span class="sl-dado">?</span> Aleatório</button>${TECLAS}
      <button type="button" class="sl-btn cheio" data-sl="confirmar">${START} Confirmar</button>
    </footer></div>`;
}

/** The room's form, step 2: the club picked, with the way back to the selection. */
export function htmlMeuTime(t) {
  return `<div class="sl-meu"><span class="sl-escudo-p"><img src="${esc(t.escudo)}" alt=""></span><div><small>Seu time</small><b>${esc(t.nome)}</b></div>
    <button type="button" class="sl-btn" data-sl="trocar-time">◄ Trocar time</button></div>`;
}

/**
 * The create step in a container given to `mostrar(el, cursor)`: arrows, a tap or Enter move and
 * confirm; `aoConfirmar(slug)` gets the club (also kept for the next visit, `timeGuardado`).
 */
export function criarEscolha({ jogo, times, aoConfirmar }) {
  let el = null;
  let cursor = null;
  const desenhar = () => {
    el.innerHTML = htmlEscolha({ jogo, times, cursor });
    el.querySelector(`[data-valor="${cursor}"]`)?.focus({ preventScroll: true });
  };
  const confirmar = () => {
    const slug = cursor;
    esconder();
    guardar(slug);
    aoConfirmar(slug);
  };
  function clique(e) {
    const b = e.target.closest("[data-sl]");
    if (!b) return;
    const { sl, valor } = b.dataset;
    if (sl === "time") {
      if (valor === cursor) return confirmar(); // a second tap on the same club confirms it
      cursor = valor;
      desenhar();
    } else if (sl === "confirmar") confirmar();
    else if (sl === "aleatorio") {
      const outros = times.map((t) => t.slug).filter((s) => s !== cursor);
      cursor = outros[Math.floor(Math.random() * outros.length)];
      desenhar();
    }
  }
  function tecla(e) {
    if (e.target.closest("input, textarea, select") || e.altKey || e.ctrlKey || e.metaKey) return;
    const proximo = passo(times.map((t) => t.slug), cursor, e.key);
    if (proximo) {
      e.preventDefault();
      cursor = proximo;
      desenhar();
    } else if (e.key === "Enter" && !e.target.closest("button")) {
      e.preventDefault();
      confirmar();
    }
  }
  function esconder() {
    if (!el) return;
    el.removeEventListener("click", clique);
    document.removeEventListener("keydown", tecla);
    el = null;
  }
  return {
    mostrar(onde, inicial) {
      esconder();
      el = onde;
      cursor = times.some((t) => t.slug === inicial) ? inicial : times[0].slug;
      el.addEventListener("click", clique);
      document.addEventListener("keydown", tecla);
      desenhar();
    },
    esconder,
  };
}
