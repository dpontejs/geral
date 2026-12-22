// The room's team selection (docs/features/mano-selecao.md), in the Geral's own 16-bit look
// (docs/features/selecao-geral-rascunho.html), shared by the Mano a Mano and the Garrincha; the
// create step, before the room, is escolha.js. The room's `estado` in phase `selecao` says where
// each cursor is, what each locked and who is ready; this draws it and sends my moves. Home (the
// host) on the left, away on the right; my cursor lights the card yellow, the other's is a dashed
// frame. Then the kit, with the match's own player turning in it (boneco-3d.js, only imported).
import * as THREE from "../vendor/three/three.module.js";
import { aplicarVisual, descansar, largarJogador, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { adiantarCorpo, corpoLigado, pedirCorpoNovo } from "./corpo-novo.js";
import { camisaGuardada, guardarCamisa, guardarOrdem, htmlCamisas, htmlIdolos, minhasCamisas, mudarOrdem, nomeDaCamisa, ordemGuardada, pedirColecao, rolarCamisas, temLoja } from "./camisas.js";
import { cartao, esc, escudoGrande, guardar, passo, START, TECLAS } from "./escolha.js";
import { batedor } from "./idolos.js";
import { visual } from "./visual-jogador.js";

/**
 * The selection screen in `el`. `times`: [{slug, nome, escudo}] (the template's, Team.logo);
 * `acao(tipo, dados)`: the game's action, resolving to the HTTP status; `restam()`: seconds left.
 */
export function criarSelecao({ el, jogo, sala, times, acao, restam }) {
  const NOME = Object.fromEntries(times.map((t) => [t.slug, t.nome]));
  const ESCUDO = Object.fromEntries(times.map((t) => [t.slug, t.escudo]));
  // with the 3D itself, before any screen here: against the bot the kit is the first one
  if (corpoLigado()) adiantarCorpo();
  let est = null;
  let ativo = false;
  let colecao = false; // the answer about my shirts is in
  let vestida = false; // `vestirGuardada` ran for this kit step
  let pedida = null; // the last shirt I asked for
  let pedidaDoBot = null; // and for the bot
  let ordem = null; // my idols as I left them, ahead of the server (null: as the server has them)
  let mandando = Promise.resolve(); // the order on its way: "pronto" waits for it
  let aba = "camisa"; // my locker's open tab: the shirts or the idols
  let meuCursor = null; // my cursor, ahead of the server while I move it
  let enviando = false;
  let enviado = null; // the last cursor the server took
  let relogio = null;
  const previas = [null, null];
  let girando = 0;
  let antes = { cursor: null, travado: null }; // my cursor and lock on the last render

  const vez = jogo === "Garrincha" ? "posse" : "cobrança";
  const eu = () => est.voce;
  const minhaOrdem = () => ordem ?? est.jogadores[eu()].idolos ?? [];
  const lados = () => est.selecao.lados;
  const cursorDe = (i) => (i === eu() && meuCursor && !lados()[i].time ? meuCursor : lados()[i].cursor);
  const quem = (i) => est.jogadores[i]?.apelido ?? "";

  // ---- sending ----------------------------------------------------------------------------
  async function enviar(tipo, dados = {}, vale = () => true) {
    let status = await acao(tipo, dados);
    for (let i = 0; status === 429 && i < 3; i++) {
      await new Promise((r) => setTimeout(r, 350));
      if (!vale()) break;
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
    guardarCamisa(meu.time, lado);
    pedida = lado;
    enviar("uniforme", { uniforme: lado }, () => pedida === lado); // a newer pick drops this one
  }
  /** Each time the kit step opens, once: the shirt I last played in with this club, and the one
   * I had put on the bot. */
  function vestirGuardada() {
    if (!ativo || !colecao || vestida) return;
    vestida = true;
    vestir(camisaGuardada(lados()[eu()].time));
    escalar(ordemGuardada(lados()[eu()].time));
    const bot = lados()[1 - eu()];
    if (bot.bot && minhasCamisas(bot.time).includes(pedidaDoBot)) vestirBot(pedidaDoBot);
  }
  function escalar(nova) {
    if (lados()[eu()].pronto || String(nova) === String(minhaOrdem())) return;
    ordem = nova;
    mandando = enviar("idolos", { ordem: nova }, () => ordem === nova).then((status) => {
      if (status !== 204 && ordem === nova) ordem = null; // refused: back to what the server has
    });
  }
  const ficarPronto = () => mandando.then(() => enviar("pronto"));
  // the bot's kit is picked by who plays against it, not on the same club's kit
  const bloqueadoDoBot = (bot) => (lados()[eu()].time === bot.time ? lados()[eu()].uniforme : null);
  function vestirBot(u) {
    const bot = lados()[1 - eu()];
    if (lados()[eu()].pronto || u === bloqueadoDoBot(bot) || u === bot.uniforme) return;
    pedidaDoBot = u;
    enviar("uniforme", { uniforme: u, do_bot: true }, () => pedidaDoBot === u);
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
      const bot = e.target.closest("[data-bot]") && lados()[1 - eu()]; // the focus is on its strip
      const [quem, presa] = bot ? [bot, bloqueadoDoBot(bot)] : [meu, est.selecao.bloqueado];
      const proxima = passo(minhasCamisas(quem.time).filter((u) => u !== presa), quem.uniforme, e.key);
      if (bot) vestirBot(proxima);
      else vestir(proxima);
    } else if (e.key === "Enter" && !e.target.closest("button, a")) {
      e.preventDefault();
      if (!meu.pronto) ficarPronto();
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
    else if (sl === "pronto") ficarPronto();
    else if (sl === "aba") {
      aba = valor;
      desenhar();
    } else if (sl === "idolo") {
      escalar(mudarOrdem(minhaOrdem(), valor));
      guardarOrdem(lados()[eu()].time, minhaOrdem());
      desenhar();
    }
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

  /** My shirts and, against the bot, its own: the same collection dresses both. */
  function armarios() {
    const meu = lados()[eu()];
    const bot = lados()[1 - eu()].bot ? lados()[1 - eu()] : null;
    const botao = (id, nome) => `<button type="button" data-sl="aba" data-valor="${id}" aria-pressed="${aba === id}">${nome}</button>`;
    const faixa =
      aba === "idolos"
        ? htmlIdolos({ time: meu.time, ordem: minhaOrdem(), vez, parada: meu.pronto })
        : htmlCamisas({ time: meu.time, uso: meu.uniforme, bloqueada: est.selecao.bloqueado, parada: meu.pronto });
    const cabeca = temLoja() ? `<div class="sl-abas">${botao("camisa", "Camisa")}${botao("idolos", "Ídolos")}</div>` : bot ? "<header>Sua camisa</header>" : "";
    const minha = `<section class="sl-armario" aria-label="Sua camisa e seus ídolos">${cabeca}${faixa}</section>`;
    if (!bot) return minha;
    const dele = `<section class="sl-armario do-bot" aria-label="Camisa do bot"><header>Camisa do bot</header>${htmlCamisas({ time: bot.time, uso: bot.uniforme, bloqueada: bloqueadoDoBot(bot), parada: meu.pronto, bot: true })}</section>`;
    return `<div class="sl-armarios">${eu() === 0 ? minha + dele : dele + minha}</div>`;
  }

  /** The look of side `i`'s first kicker: his idol, or anyone. */
  const primeiro = (i) => batedor(i === eu() ? minhaOrdem() : est.jogadores[i].idolos, 0, visual(`${sala()}:${est.partida}:${i}`, 0));

  function telaUniforme() {
    const meu = lados()[eu()];
    const painel = (i) => {
      const lado = lados()[i];
      const pronto = lado.pronto;
      const { idolo, nome } = primeiro(i);
      const qual = idolo ? `1ª ${vez}: ${nome}` : nomeDaCamisa(lado.uniforme, lado.peca);
      return `<div class="sl-painel"><header>${tag(i)} ${esc(quem(i))} · ${esc(NOME[lado.time])}<span class="sl-estado${pronto ? " ok" : ""}">${pronto ? "Pronto" : "Escolhendo…"}</span></header>
        <div class="sl-boneco" data-lado="${i}"><span class="sl-qual">${esc(qual)}</span></div>
        <div class="sl-pronto${pronto ? " aceso" : ""}"><i class="sl-lampada${pronto ? " acesa" : ""}"></i> ${pronto ? "Pronto" : "Escolhendo"}</div></div>`;
    };
    return `${faixa("Uniforme")}${confronto(true)}
      <section class="sl-vestiario">${painel(0)}${painel(1)}</section>
      ${armarios()}
      <footer class="sl-rodape">
        <button type="button" class="sl-btn" data-sl="voltar">◄ Time</button>
        <div class="sl-teclas"><span><kbd>◄</kbd><kbd>►</kbd> camisa</span><span><kbd>Enter</kbd> pronto</span></div>
        <button type="button" class="sl-btn cheio" data-sl="pronto"${meu.pronto ? " disabled" : ""}>${meu.pronto ? "Esperando" : "Pronto"}</button>
      </footer>`;
  }

  function desenhar() {
    const uniformes = est.selecao.etapa === "uniforme";
    const html = `<div class="sl" role="region" aria-label="Seleção de times">${uniformes ? telaUniforme() : telaTime()}</div>`;
    const outraAba = antes.aba !== aba;
    antes = { ...antes, aba, cursor: cursorDe(eu()), travado: lados()[eu()].time };
    if (el.__html === html) return;
    const foco = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset : null;
    const TIRAS = [".sl-armario:not(.do-bot) .sl-camisas", ".do-bot .sl-camisas"]; // mine, the bot's
    const rolagem = TIRAS.map((s) => el.querySelector(s)?.scrollLeft ?? null);
    if (outraAba) rolagem[0] = null;
    el.innerHTML = el.__html = html;
    const uso = [eu(), 1 - eu()].map((i) => lados()[i].uniforme);
    TIRAS.forEach((s, i) => rolarCamisas(el.querySelector(s), rolagem[i], rolagem[i] === null || uso[i] !== antes.uso?.[i]));
    antes.uso = uso;
    if (foco?.sl) el.querySelector(`[data-sl="${foco.sl}"]${foco.bot ? "[data-bot]" : ":not([data-bot])"}${foco.valor ? `[data-valor="${foco.valor}"]` : ""}`)?.focus();
    if (uniformes) montarPrevias();
    else soltarPrevias();
  }

  function atualizar() {
    if (est.selecao.etapa === "uniforme") vestirGuardada();
    else {
      vestida = false;
      ordem = null;
    }
    desenhar();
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
      const v = primeiro(i);
      const chave = `${lado.time}:${lado.uniforme}:${v.idolo ?? ""}`;
      if (p.chave === chave) continue;
      if (p.jogador) largarJogador(p.jogador);
      const j = montarJogador({ camisa: "#EFE4CC", calcao: "#0B0B0A", meia: "#EFE4CC" });
      if (corpoLigado()) {
        pedirCorpoNovo(j); // the match's body: only its shadow until it loads
        j.grupo.visible = false;
        adiantarCorpo().then(() => (j.grupo.visible = true)); // the capsules, if it never does
      }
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
      if (p.jogador) largarJogador(p.jogador);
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
        pedirColecao(() => {
          colecao = true;
          if (ativo) atualizar();
        });
        document.addEventListener("keydown", tecla);
        relogio = setInterval(() => {
          const b = el.querySelector(".sl-relogio b");
          if (b) b.textContent = Math.ceil(restam());
        }, 250);
      }
      if (voltouAoTime || lados()[eu()].time) meuCursor = null;
      atualizar();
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
