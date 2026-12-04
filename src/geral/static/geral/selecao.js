// The team selection (docs/features/mano-selecao.md), in the Geral's own 16-bit look
// (docs/features/selecao-geral-rascunho.html), shared by the Mano a Mano and the Garrincha.
// Two screens: the create step (`criarEscolha`: my club alone, before the room; the room's form
// comes after, with `htmlMeuTime`) and the room's live one (`criarSelecao`): the room's `estado`
// in phase `selecao` says where each cursor is, what each locked and who is ready; this draws it
// and sends my moves. Home (the host) on the left, away on the right; my cursor lights the card
// yellow, the other's is a dashed frame. Then the kit, with the match's own player turning in it
// (boneco-3d.js, only imported).
import * as THREE from "../vendor/three/three.module.js";
import { aplicarVisual, descansar, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { visual } from "./visual-jogador.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const COLUNAS = 3;
const KITS = { casa: ["Titular", "Camisa 1"], fora: ["Reserva", "Camisa 2"] };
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
function guardar(t) {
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
function cartao(t, { cursor = null, travado = false, botao = false, anima = "" } = {}) {
  const foco = cursor === "1P";
  const classe = `sl-time${foco ? " foco" : ""}${travado ? " travado" : ""}${anima ? ` ${anima}` : ""}`;
  const dentro = `<img src="${esc(t.escudo)}" alt=""><span>${esc(t.nome)}</span>${cursor ? `<i class="sl-cursor${foco ? "" : " p2"}" data-p="${cursor}"></i>` : ""}`;
  return botao
    ? `<li><button type="button" class="${classe}" data-sl="time" data-valor="${esc(t.slug)}" aria-pressed="${!!cursor}">${dentro}</button></li>`
    : `<li class="${classe}" aria-current="${!!cursor}">${dentro}</li>`;
}
const escudoGrande = (t) => `<div class="sl-escudo-g"><img src="${esc(t.escudo)}" alt=""></div>`;
const START = `<span class="sl-start" aria-hidden="true">►</span>`;
const TECLAS = `<div class="sl-teclas"><span><kbd>◄</kbd><kbd>►</kbd><kbd>▲</kbd><kbd>▼</kbd> mover</span><span><kbd>Enter</kbd> escolher</span><span><kbd>Esc</kbd> trocar</span></div>`;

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

/** A shirt swatch (CSS background) of a kit, from boneco-3d.js's own patterns. */
function amostra(time, lado) {
  const kit = uniforme({ time, uniforme: lado });
  if (!kit) return "#888";
  const [estampa, p] = kit.camisa;
  const faixas = (cores, passo) => cores.map((c, i) => `${c} ${i * passo}px ${(i + 1) * passo}px`).join(", ");
  if (estampa === "aros") return `repeating-linear-gradient(${faixas(p.cores, 6)})`;
  if (estampa === "listras") return `repeating-linear-gradient(90deg, ${faixas(p.cores, 6)})`;
  if (estampa === "faixa") return `linear-gradient(135deg, ${p.base} 40%, ${p.cor} 40% 58%, ${p.base} 58%)`;
  if (estampa === "peito") return `linear-gradient(${p.base} 30%, ${p.cores.map((c, i) => `${c} ${30 + i * 7}% ${37 + i * 7}%`).join(", ")}, ${p.base} 0)`;
  if (p.peito) return `linear-gradient(${p.base} 30%, ${p.cor} 30% 42%, ${p.base} 42%)`;
  return p.base;
}

/**
 * The selection screen in `el`. `times`: [{slug, nome, escudo}] (the template's, Team.logo);
 * `acao(tipo, dados)`: the game's action, resolving to the HTTP status; `restam()`: seconds left.
 */
export function criarSelecao({ el, jogo, sala, times, acao, restam }) {
  const NOME = Object.fromEntries(times.map((t) => [t.slug, t.nome]));
  const ESCUDO = Object.fromEntries(times.map((t) => [t.slug, t.escudo]));
  let est = null;
  let ativo = false;
  let meuCursor = null; // my cursor, ahead of the server while I move it
  let enviando = false;
  let enviado = null; // the last cursor the server took
  let relogio = null;
  const previas = [null, null];
  let girando = 0;
  let antes = { cursor: null, travado: null }; // my cursor and lock on the last render

  const eu = () => est.voce;
  const lados = () => est.selecao.lados;
  const cursorDe = (i) => (i === eu() && meuCursor && !lados()[i].time ? meuCursor : lados()[i].cursor);
  const quem = (i) => est.jogadores[i]?.apelido ?? "";

  // ---- sending ----------------------------------------------------------------------------
  async function enviar(tipo, dados = {}) {
    let status = await acao(tipo, dados);
    for (let i = 0; status === 429 && i < 3; i++) {
      await new Promise((r) => setTimeout(r, 350));
      status = await acao(tipo, dados);
    }
    return status;
  }
  // The cursor goes live at most every ~0.1 s: the latest position wins.
  async function mandarCursor() {
    if (enviando) return;
    enviando = true;
    while (ativo && meuCursor && meuCursor !== enviado && !lados()[eu()].time) {
      const alvo = meuCursor;
      const status = await acao("cursor", { time: alvo });
      if (status === 204) enviado = alvo;
      else if (status !== 429) break;
      await new Promise((r) => setTimeout(r, 110));
    }
    enviando = false;
  }

  // ---- my moves -----------------------------------------------------------------------------
  function mover(slug) {
    if (!ativo || est.selecao.etapa !== "time" || lados()[eu()].time) return;
    meuCursor = slug;
    desenhar();
    mandarCursor();
  }
  const confirmar = (slug = cursorDe(eu())) => {
    guardar(slug);
    meuCursor = enviado = null;
    return enviar("time", { time: slug });
  };
  const destravar = () => enviar("time", { time: null });
  function aleatorio() {
    const outros = times.map((t) => t.slug).filter((s) => s !== cursorDe(eu()));
    const slug = outros[Math.floor(Math.random() * outros.length)];
    meuCursor = slug;
    desenhar();
    confirmar(slug);
  }
  function vestir(lado) {
    const meu = lados()[eu()];
    if (meu.pronto || lado === est.selecao.bloqueado || lado === meu.uniforme) return;
    enviar("uniforme", { uniforme: lado });
  }
  // the bot's kit is picked by who plays against it, not on the same club's kit
  const bloqueadoDoBot = (bot) => (lados()[eu()].time === bot.time ? lados()[eu()].uniforme : null);
  function vestirBot(u) {
    const bot = lados()[1 - eu()];
    if (lados()[eu()].pronto || u === bloqueadoDoBot(bot) || u === bot.uniforme) return;
    enviar("uniforme", { uniforme: u, do_bot: true });
  }

  function tecla(e) {
    if (!ativo || e.target.closest("input, textarea, select") || e.altKey || e.ctrlKey || e.metaKey) return;
    const meu = lados()[eu()];
    if (est.selecao.etapa === "time") {
      const proximo = passo(times.map((t) => t.slug), cursorDe(eu()), e.key);
      if (proximo) {
        e.preventDefault();
        if (!meu.time) mover(proximo);
      } else if (e.key === "Enter" && !e.target.closest("button")) {
        e.preventDefault();
        if (!meu.time) confirmar();
      } else if (e.key === "Escape" && meu.time) destravar();
      return;
    }
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      vestir(e.key === "ArrowLeft" ? "casa" : "fora");
    } else if (e.key === "Enter" && !e.target.closest("button")) {
      e.preventDefault();
      if (!meu.pronto) enviar("pronto");
    } else if (e.key === "Escape") destravar();
  }

  el.addEventListener("click", (e) => {
    if (!ativo) return;
    const b = e.target.closest("[data-sl]");
    if (!b || b.disabled || b.getAttribute("aria-disabled") === "true") return;
    const { sl, valor } = b.dataset;
    if (sl === "time") {
      if (valor === cursorDe(eu())) confirmar(valor); // a second tap on the same club locks it
      else mover(valor);
    } else if (sl === "confirmar") confirmar();
    else if (sl === "trocar" || sl === "voltar") destravar();
    else if (sl === "aleatorio") aleatorio();
    else if (sl === "kit") (b.dataset.bot ? vestirBot(valor) : vestir(valor));
    else if (sl === "pronto") enviar("pronto");
  });

  // ---- drawing ------------------------------------------------------------------------------
  const tag = (i) => `<span class="sl-tag${i === 1 ? " p2" : ""}">${i + 1}P</span>`;
  const ladoNome = (i) => (i === 0 ? "Casa" : "Fora");

  function faixa(titulo) {
    return `<header class="sl-faixa"><h2>${titulo}</h2>
      <div class="sl-modo">${esc(jogo)} · Sala ${esc(sala().toUpperCase())}</div>
      <div class="sl-relogio" aria-hidden="true">Tempo <b>${Math.ceil(restam())}</b></div></header>`;
  }

  function escolhido(i) {
    const slug = lados()[i].time || cursorDe(i);
    return `<div class="sl-escolhido ${i === 0 ? "casa" : "fora"}">
      ${escudoGrande({ escudo: ESCUDO[slug] })}
      <div><div class="sl-lado">${ladoNome(i)}</div><div class="sl-nome">${esc(NOME[slug])}</div>
        <div class="sl-quem">${tag(i)}${esc(quem(i))}</div></div></div>`;
  }
  const confronto = (compacto) =>
    `<section class="sl-confronto${compacto ? " compacto" : ""}" aria-label="Confronto">${escolhido(0)}<div class="sl-vs" aria-hidden="true">X</div>${escolhido(1)}</section>`;

  function grade(i) {
    const lado = lados()[i];
    const meu = i === eu() && !lado.time;
    const cursor = cursorDe(i);
    const marca = i === eu() ? "1P" : "2P";
    // my card jumps when my cursor moved, and flashes when the team was just locked: once each
    const anima = (t) => (i !== eu() ? "" : lado.time === t.slug ? (antes.travado !== lado.time ? "trava" : "") : t.slug === cursor && antes.cursor !== cursor ? "salta" : "");
    return `<ul class="sl-grade${lado.time ? " sl-travado" : ""}">${times
      .map((t) => cartao(t, { cursor: t.slug === cursor ? marca : null, travado: lado.time === t.slug, botao: meu, anima: anima(t) }))
      .join("")}</ul>`;
  }

  function estadoTime(i) {
    const lado = lados()[i];
    if (lado.bot) return ["Pronto", true];
    return lado.time ? ["Escolhido", true] : ["Escolhendo…", false];
  }

  function telaTime() {
    const o = 1 - eu();
    const meu = lados()[eu()];
    const painel = (i) => {
      const [texto, ok] = estadoTime(i);
      return `<div class="sl-painel${i === eu() ? "" : " outro"}"><header>${tag(i)} ${ladoNome(i)} · ${esc(quem(i))}<span class="sl-estado${ok ? " ok" : ""}">${texto}</span></header>${grade(i)}</div>`;
    };
    const [texto] = estadoTime(o);
    return `${faixa("Escolha o time")}${confronto(false)}
      <section class="sl-grades">${painel(0)}${painel(1)}</section>
      <section class="sl-rival sl-painel"><header>${tag(o)} ${esc(quem(o))} · ${texto}</header>${grade(o)}</section>
      <footer class="sl-rodape">
        <button type="button" class="sl-btn" data-sl="aleatorio"${meu.time ? " disabled" : ""}><span class="sl-dado">?</span> Aleatório</button>
        ${TECLAS}
        ${meu.time ? `<button type="button" class="sl-btn" data-sl="trocar">Trocar</button>` : `<button type="button" class="sl-btn cheio" data-sl="confirmar">${START} Confirmar</button>`}
      </footer>`;
  }

  function kits(i) {
    const lado = lados()[i];
    const doBot = lado.bot && !lados()[eu()].pronto; // the bot's kit: mine to pick
    const meu = (i === eu() && !lado.pronto) || doBot;
    const bloqueado = i === eu() ? est.selecao.bloqueado : doBot ? bloqueadoDoBot(lado) : null;
    return `<div class="sl-kits" role="group" aria-label="Uniforme">${["casa", "fora"]
      .map((u) => {
        const foco = u === lado.uniforme;
        const aceso = foco && i === eu(); // the other's pick is only the dashed frame
        const [nome, camisa] = KITS[u];
        const dentro = `<i class="sl-amostra" style="background:${amostra(lado.time, u)}"></i><div>${nome}<small>${camisa}</small></div>${foco ? `<i class="sl-cursor${i === eu() ? "" : " p2"}"></i>` : ""}`;
        const classe = `sl-kit${aceso ? " foco" : ""}`;
        const travado = u === bloqueado ? ' aria-disabled="true" title="O outro já veste essa"' : "";
        return meu
          ? `<button type="button" class="${classe}" data-sl="kit" data-valor="${u}"${doBot ? ' data-bot="1"' : ""} aria-pressed="${foco}"${travado}>${dentro}</button>`
          : `<div class="${classe}"${travado}>${dentro}</div>`;
      })
      .join("")}</div>`;
  }

  function telaUniforme() {
    const meu = lados()[eu()];
    const painel = (i) => {
      const lado = lados()[i];
      const pronto = lado.pronto;
      return `<div class="sl-painel"><header>${tag(i)} ${esc(quem(i))} · ${esc(NOME[lado.time])}<span class="sl-estado${pronto ? " ok" : ""}">${pronto ? "Pronto" : "Escolhendo…"}</span></header>
        <div class="sl-boneco" data-lado="${i}"><span class="sl-qual">${KITS[lado.uniforme]?.[0] ?? ""}</span></div>
        ${kits(i)}
        <div class="sl-pronto${pronto ? " aceso" : ""}"><i class="sl-lampada${pronto ? " acesa" : ""}"></i> ${pronto ? "Pronto" : "Escolhendo"}</div></div>`;
    };
    return `${faixa("Uniforme")}${confronto(true)}
      <section class="sl-vestiario">${painel(0)}${painel(1)}</section>
      <footer class="sl-rodape">
        <button type="button" class="sl-btn" data-sl="voltar">◄ Time</button>
        <div class="sl-teclas"><span><kbd>◄</kbd><kbd>►</kbd> titular / reserva</span><span><kbd>Enter</kbd> pronto</span></div>
        <button type="button" class="sl-btn cheio" data-sl="pronto"${meu.pronto ? " disabled" : ""}>${meu.pronto ? "Esperando" : "Pronto"}</button>
      </footer>`;
  }

  function desenhar() {
    const uniformes = est.selecao.etapa === "uniforme";
    const html = `<div class="sl" role="region" aria-label="Seleção de times">${uniformes ? telaUniforme() : telaTime()}</div>`;
    antes = { cursor: cursorDe(eu()), travado: lados()[eu()].time };
    if (el.__html === html) return;
    const foco = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset : null;
    el.innerHTML = el.__html = html;
    if (foco?.sl) el.querySelector(`[data-sl="${foco.sl}"]${foco.valor ? `[data-valor="${foco.valor}"]` : ""}`)?.focus();
    if (uniformes) montarPrevias();
    else soltarPrevias();
  }

  // ---- the kit preview: the match's player, standing, turning slowly ------------------------
  function previa(i) {
    if (previas[i]) return previas[i];
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    const cena = new THREE.Scene();
    cena.add(new THREE.HemisphereLight(0xfff6e0, 0x0e3320, 1.6)); // sky over the grass he stands on
    const sol = new THREE.DirectionalLight(0xffffff, 2.2);
    sol.position.set(2, 4, 3);
    cena.add(sol);
    const chao = new THREE.Mesh(new THREE.CircleGeometry(0.62, 40), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.35 }));
    chao.rotation.x = -Math.PI / 2;
    cena.add(chao);
    const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
    camera.position.set(0, 1.15, 4.4);
    camera.lookAt(0, 0.92, 0);
    previas[i] = { renderer, cena, camera, jogador: null, chave: "" };
    return previas[i];
  }

  function montarPrevias() {
    for (const caixa of el.querySelectorAll(".sl-boneco")) {
      const i = Number(caixa.dataset.lado);
      const lado = lados()[i];
      const p = previa(i);
      caixa.prepend(p.renderer.domElement);
      const chave = `${lado.time}:${lado.uniforme}`;
      if (p.chave === chave) continue;
      if (p.jogador) p.cena.remove(p.jogador.grupo);
      const j = montarJogador({ camisa: "#EFE4CC", calcao: "#0B0B0A", meia: "#EFE4CC" });
      const v = visual(`${sala()}:${est.partida}:${i}`, 0);
      aplicarVisual(j, v);
      vestirJogador(j, uniforme({ time: lado.time, uniforme: lado.uniforme }), v.numero);
      descansar(j);
      p.cena.add(j.grupo);
      p.jogador = j;
      p.chave = chave;
    }
    if (!girando) girando = requestAnimationFrame(girar);
  }

  function girar(t) {
    girando = 0;
    if (!ativo || est.selecao?.etapa !== "uniforme") return;
    const parado = matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (const [i, p] of previas.entries()) {
      if (!p?.jogador) continue;
      const { width, height } = p.renderer.domElement.parentElement?.getBoundingClientRect() ?? {};
      if (!width || !height) continue;
      p.renderer.setSize(width, height, false);
      p.camera.aspect = width / height;
      p.camera.updateProjectionMatrix();
      p.jogador.grupo.rotation.y = parado ? (i === 0 ? -0.5 : 0.5) : t / 1600 + i * Math.PI;
      p.renderer.render(p.cena, p.camera);
    }
    girando = requestAnimationFrame(girar);
  }

  function soltarPrevias() {
    if (girando) cancelAnimationFrame(girando);
    girando = 0;
    for (const [i, p] of previas.entries()) {
      if (!p) continue;
      p.renderer.dispose();
      p.renderer.forceContextLoss();
      p.renderer.domElement.remove();
      previas[i] = null;
    }
  }

  return {
    /** Draws the room's `estado` (phase `selecao`). */
    mostrar(novo) {
      const voltouAoTime = est?.selecao?.etapa === "uniforme" && novo.selecao.etapa === "time";
      est = novo;
      if (!ativo) {
        ativo = true;
        meuCursor = enviado = null;
        document.addEventListener("keydown", tecla);
        relogio = setInterval(() => {
          const b = el.querySelector(".sl-relogio b");
          if (b) b.textContent = Math.ceil(restam());
        }, 250);
      }
      if (voltouAoTime || lados()[eu()].time) meuCursor = null;
      desenhar();
    },
    /** Leaves the screen (the match began, or the room ended): frees the previews. */
    esconder() {
      if (!ativo) return;
      ativo = false;
      document.removeEventListener("keydown", tecla);
      clearInterval(relogio);
      soltarPrevias();
      el.__html = "";
    },
  };
}
