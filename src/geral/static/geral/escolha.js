// The team selection's create step (docs/features/mano-selecao.md): my club alone, before the room;
// the
// room's form comes after, in the same frame (`htmlQuadro`). Shared by the 3D games and kept free of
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
      ${placaTime(t)}
      <div class="sl-painel"><header>Clubes da Geral<span class="sl-estado">Toque duas vezes para confirmar</span></header>
        <ul class="sl-grade">${times.map((x) => cartao(x, { cursor: x.slug === t.slug ? "1P" : null, botao: true, anima: x.slug === t.slug ? "salta" : "" })).join("")}</ul></div>
    </section>
    <footer class="sl-rodape">
      <button type="button" class="sl-btn" data-sl="aleatorio"><span class="sl-dado">?</span> Aleatório</button>${TECLAS}
      <button type="button" class="sl-btn cheio" data-sl="confirmar">${START} Confirmar</button>
    </footer></div>`;
}

/** The scoreboard at the left of a frame: my club, or the room's code to pass on. */
export const placaTime = (t) =>
  `<div class="sl-confronto so"><div class="sl-escolhido meu">${escudoGrande(t)}<div><div class="sl-lado">Seu time</div><div class="sl-nome">${esc(t.nome)}</div></div></div></div>`;
export const placaCodigo = (sala) =>
  `<div class="sl-confronto so"><div class="sl-codigo"><div class="sl-lado">Código da sala</div><div class="sl-nome">${esc(sala.toUpperCase())}</div></div></div>`;
export const TROCAR = `<button type="button" class="sl-btn" data-sl="trocar-time">◄ Time</button>`;

/**
 * The frame of every screen before the match (docs/features/mano-selecao.md): the lamp strip, the
 * scoreboard at the left (`placa`), the paper at the right and the buttons at the foot. `form`: its
 * id, when the frame is a form; `papel`: its ARIA role, when it announces something.
 */
export function htmlQuadro({ titulo, modo, passo = "", placa = "", cabeca, corpo, rodape = "", form = "", papel = "" }) {
  const tag = form ? "form" : "div";
  return `<${tag} class="sl sl-quadro"${form ? ` id="${form}"` : ""}${papel ? ` role="${papel}"` : ""}>
    <header class="sl-faixa"><h2>${esc(titulo)}</h2><div class="sl-modo">${esc(modo)}</div>${passo ? `<div class="sl-passo">Passo <b>${passo}</b> de 2</div>` : ""}</header>
    <section class="sl-criar${placa ? "" : " so"}">${placa}<div class="sl-painel"><header><h3>${esc(cabeca)}</h3></header><div class="ticket sl-corpo">${corpo}</div></div></section>
    ${rodape ? `<footer class="sl-rodape">${rodape}</footer>` : ""}</${tag}>`;
}
/** "Tem um código?": the way into a friend's room, under the frame. */
export const htmlCodigo = (jogo) => `<form class="sl sl-tem-codigo" method="get" action="/jogos/${jogo}/entrar">
    <div><h2>Tem um código?</h2><p>Te passaram o código da sala? Digite e entre.</p></div>
    <input name="codigo" maxlength="9" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="K7M2QX" aria-label="Código da sala"><button class="sl-btn" type="submit">Entrar</button>
  </form>`;

/**
 * The create step in a container given to `mostrar(el, cursor)`: arrows, a tap or Enter move and
 * confirm; `aoConfirmar(slug)` gets the club (also kept for the next visit, `timeGuardado`), and
 * `aoDesenhar(slug)`, where the cursor is each time the frame is drawn.
 */
export function criarEscolha({ jogo, times, aoConfirmar, aoDesenhar = () => {} }) {
  let el = null;
  let cursor = null;
  const desenhar = () => {
    el.innerHTML = htmlEscolha({ jogo, times, cursor });
    el.querySelector(`[data-valor="${cursor}"]`)?.focus({ preventScroll: true });
    aoDesenhar(cursor);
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
