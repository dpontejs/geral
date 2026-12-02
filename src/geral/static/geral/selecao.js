// The team selection, PES / Winning Eleven style (docs/features/mano-selecao.md), shared by the
// Mano a Mano and the Garrincha. The room's `estado` in phase `selecao` says where each cursor is,
// what each locked and who is ready; this draws it and sends my moves. Home (the host) on the
// left, away on the right; my cursor is yellow, the other's paper. Then the kit, with the match's
// own player turning in it (boneco-3d.js, only imported).
import * as THREE from "../vendor/three/three.module.js";
import { aplicarVisual, descansar, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { visual } from "./mano-visual.js";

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

  function tecla(e) {
    if (!ativo || e.target.closest("input, textarea, select") || e.altKey || e.ctrlKey || e.metaKey) return;
    const meu = lados()[eu()];
    if (est.selecao.etapa === "time") {
      const slugs = times.map((t) => t.slug);
      const i = slugs.indexOf(cursorDe(eu()));
      const passo = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -COLUNAS, ArrowDown: COLUNAS }[e.key];
      if (passo !== undefined) {
        e.preventDefault();
        if (!meu.time) mover(slugs[(i + passo + slugs.length) % slugs.length]);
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
    else if (sl === "kit") vestir(valor);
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
      <div class="sl-escudo-g"><img src="${esc(ESCUDO[slug])}" alt=""></div>
      <div><div class="sl-lado">${ladoNome(i)}</div><div class="sl-nome">${esc(NOME[slug])}</div>
        <div class="sl-quem">${tag(i)}${esc(quem(i))}</div></div></div>`;
  }
  const confronto = (compacto) =>
    `<section class="sl-confronto${compacto ? " compacto" : ""}" aria-label="Confronto">${escolhido(0)}<div class="sl-vs" aria-hidden="true">VS</div>${escolhido(1)}</section>`;

  function grade(i) {
    const lado = lados()[i];
    const meu = i === eu() && !lado.time;
    const cursor = cursorDe(i);
    return `<ul class="sl-grade${lado.time ? " sl-travado" : ""}">${times
      .map((t) => {
        const foco = t.slug === cursor;
        const classe = `sl-time${foco ? " foco" : ""}${lado.time === t.slug ? " travado" : ""}`;
        const dentro = `<img src="${esc(t.escudo)}" alt=""><span>${esc(t.nome)}</span>${foco ? `<i class="sl-cursor${i === eu() ? "" : " p2"}" data-p="${i + 1}P"></i>` : ""}`;
        return meu
          ? `<li><button type="button" class="${classe}" data-sl="time" data-valor="${t.slug}" aria-pressed="${foco}">${dentro}</button></li>`
          : `<li class="${classe}" aria-current="${foco}">${dentro}</li>`;
      })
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
        <div class="sl-teclas"><span><kbd>◄</kbd><kbd>►</kbd><kbd>▲</kbd><kbd>▼</kbd> mover</span><span><kbd>Enter</kbd> escolher</span><span><kbd>Esc</kbd> trocar</span></div>
        ${meu.time ? `<button type="button" class="sl-btn" data-sl="trocar">Trocar</button>` : `<button type="button" class="sl-btn cheio" data-sl="confirmar">Confirmar</button>`}
      </footer>`;
  }

  function kits(i) {
    const lado = lados()[i];
    const meu = i === eu() && !lado.pronto;
    const bloqueado = i === eu() ? est.selecao.bloqueado : null;
    return `<div class="sl-kits" role="group" aria-label="Uniforme">${["casa", "fora"]
      .map((u) => {
        const foco = u === lado.uniforme;
        const [nome, camisa] = KITS[u];
        const dentro = `<i class="sl-amostra" style="background:${amostra(lado.time, u)}"></i><div>${nome}<small>${camisa}</small></div>${foco ? `<i class="sl-cursor${i === eu() ? "" : " p2"}"></i>` : ""}`;
        const classe = `sl-kit${foco ? " foco" : ""}`;
        const travado = u === bloqueado ? ' aria-disabled="true" title="O outro já veste essa"' : "";
        return meu
          ? `<button type="button" class="${classe}" data-sl="kit" data-valor="${u}" aria-pressed="${foco}"${travado}>${dentro}</button>`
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
        <div class="sl-pronto"><i class="sl-lampada${pronto ? " acesa" : ""}"></i> ${pronto ? "Pronto" : "Escolhendo"}</div></div>`;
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
    cena.add(new THREE.HemisphereLight(0xdfe8ff, 0x1a2a55, 1.6));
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
