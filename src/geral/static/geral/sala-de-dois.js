// The live room of a duel where each one picks a trio of idols (Linha de Passe, Futebol de Botão):
// my seat, the server, the screens before the match and the events, the same in every such game.
// The game calls `abrirSala(jogo)` once and draws the rest from `est`, the room as the server last
// told it (games/sala_de_dois.py foto): every `estado` is the whole room, so a reload or a
// reconnect rebuilds the screen. My token stays in localStorage (`<chave>:<id>`).
//
// One page is one room, so its state lives here, exported: who imports it reads it live.
import { criarCaixa, erroAssistir, HTML_PEDIDO, htmlAssistir, htmlEntrePartidas } from "./arquibancada.js";
import { criarEscolha, esc, htmlCodigo, htmlQuadro, placaCodigo, placaTime, timeGuardado, TROCAR } from "./escolha.js";
import { depoisDaQueda } from "./figurinha-ui.js";

export const $ = (s, el = document) => el.querySelector(s);
const raiz = $("[data-sala]");
const PUBLICA = Boolean(raiz.dataset.publica); // joining needs no approval
const QUER_ASSISTIR = new URLSearchParams(location.search).has("assistir");
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
export const palco = document.getElementById("palco");
const sairBox = document.getElementById("lp-sair-box");
export const APRESENTACAO_S = 5; // sala_de_dois.py APRESENTACAO
const PRIVADA_TXT = "Sala privada: só entra quem tem o link ou o código, e o anfitrião aprova.";
const PUBLICA_TXT = "Sala pública: aparece nas salas abertas e qualquer um entra.";
const ERROS = {
  "nickname must have 2 to 16 characters": "O apelido precisa ter de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não pode. Escolha outro.",
  "nickname belongs to an account": "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.",
  "nickname already in the room": "Esse apelido já está na sala. Escolha outro.",
  "too many rooms, try later": "Muitas salas criadas daqui agora. Tente de novo daqui a pouco.",
  "someone is already asking": "Alguém já pediu para entrar nesta sala. Espere um pouco e tente de novo.",
  "not your idol": "Um dos ídolos não está mais liberado. Escolha de novo.",
  "the other player left": "O rival já saiu da sala.",
};
// late, or a second tap: the `estado` on screen already tells what happened
const CALADOS = new Set(["another turn", "time is up", "already ready"]);

/**
 * The game, given to `abrirSala`: `nome`, `chave` (of the storage and the API), `pagina` (its slug),
 * `textos` {resumo, nota, convite, zap, comeca}, `placa` (the create screen's board) or `times`
 * (the club is picked first, and is the board), `desenhar()` (from the selection on), `alerta(t)`;
 * and maybe `erros`, `calados`, `eventos`, `segurar(d, em)` (true: the game will hand this `estado`
 * to `receber` itself, later) and `aoCair()`.
 */
let jogo = null;
let API = "";
let PAGINA = "";
let chat = null;
let arquibancada = null;
export let SALA = raiz.dataset.sala;

// ---- my seat in the room -----------------------------------------------------------------------
export const guardar = (chave, valor) => {
  try {
    if (valor === null) localStorage.removeItem(chave);
    else localStorage.setItem(chave, JSON.stringify(valor));
  } catch {
    /* private mode: this tab still plays */
  }
};
export const ler = (chave) => {
  try {
    return JSON.parse(localStorage.getItem(chave));
  } catch {
    return null;
  }
};
let eu = null; // {jogador, token, espectador?}
function sentar(lugar) {
  eu = lugar;
  guardar(`${jogo.chave}:${SALA}`, eu);
}
function esquecer() {
  chat.mostrar(false);
  guardar(`${jogo.chave}:${SALA}`, null);
}

// ---- server --------------------------------------------------------------------------------------
async function postar(caminho, corpo) {
  try {
    const r = await fetch(`${API}${caminho}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    return { status: r.status, dados: r.status === 204 ? null : await r.json().catch(() => null) };
  } catch {
    return { status: 0, dados: null };
  }
}
export async function acao(tipo, dados = {}) {
  if (!eu) return { status: 0, dados: null };
  const r = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo, ...dados });
  if (r.status === 403 || r.status === 404) caiu();
  return r;
}
/** `acao`, again when the room asked for a breath (429: two actions too close). */
export async function insistir(tipo, dados) {
  let r = await acao(tipo, dados);
  for (let i = 0; r.status === 429 && i < 3; i++) {
    await new Promise((ok) => setTimeout(ok, 320));
    r = await acao(tipo, dados);
  }
  return r;
}
export let ocupado = false;
/** A move of mine: one at a time (a double tap sends one). True when it went; what was refused is told on the screen. */
export async function jogar(tipo, dados = {}) {
  if (ocupado) return false;
  ocupado = true;
  try {
    const r = await insistir(tipo, dados);
    const erro = r.dados?.erro ?? "";
    if (r.status !== 204 && !CALADOS.has(erro)) recado(ERROS[erro] ?? (r.status ? "Agora não dá." : "Sem conexão. Tente de novo."));
    return r.status === 204;
  } finally {
    ocupado = false;
  }
}

// ---- the room as the server last told it ---------------------------------------------------------
export let est = null;
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
export let tela = ""; // criar | entrar | assistir | pedido | espera | trio | jogo | arquibancada | aviso
export const restam = () => (est?.prazo ? Math.max(0, (Date.parse(est.prazo) - Date.parse(est.agora) - (performance.now() - recebido)) / 1000) : 0);
export const assistindo = () => Boolean(est?.espectador);
export const nome = (i) => est?.jogadores?.[i]?.apelido ?? "";
/** On my left, me; in the stands, the room's first player. */
export const euNaTela = () => est.voce ?? 0;
export const rival = () => est.jogadores?.[1 - euNaTela()];

/** Changes a node only when its HTML does: the focus and the taps under way stay. */
export function por(el, html) {
  if (el.__html === html) return false;
  el.innerHTML = el.__html = html;
  return true;
}
export const texto = (el, t) => el.textContent !== t && (el.textContent = t);
export const falar = (t) => texto(document.getElementById("lp-fala"), t);
export const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
/** A whole new screen in the stage. */
export function mostrar(qual, html) {
  tela = qual;
  sairBox.hidden = !est || qual === "aviso" || est.fase === "pedido" || est.fase === "espectador_pedido";
  return por(palco, html);
}
/** A line for the person, where the screen on has room for it. */
export function recado(t) {
  const p = $(".lp-recado, .pr-erro", palco);
  if (!p) return;
  p.textContent = t;
  p.hidden = !t;
}

// ---- before the match: create, join, waiting, notices ----------------------------------------------
const chips = (grupo, itens, marcado) => Object.entries(itens).map(([v, r]) => `<button class="chip" type="button" data-${grupo}="${v}" aria-pressed="${v === marcado}">${r}</button>`).join("");
const marcado = (grupo) => $(`[data-${grupo}][aria-pressed="true"]`, palco)?.dataset[grupo];
const CAMPO_APELIDO = `<label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>`;
export const ERRO = '<p class="pr-erro" role="alert" hidden></p>';

/** A form that sends once at a time: `enviar(form)` answers with the error to show, or nothing. */
function aoEnviar(form, enviar) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = $("[type=submit]", form);
    if (botao.disabled) return;
    botao.disabled = true;
    const erro = await enviar(form);
    if (!erro) return;
    botao.disabled = false;
    recado(erro);
  });
}

// the club comes alone, before the room's form (as in the 3D games): only where the game has clubs
let meuTime = null;
function telaEscolha() {
  mostrar("escolha", `<div id="lp-escolha"></div>${htmlCodigo(jogo.pagina)}`);
  criarEscolha({ jogo: `${jogo.nome} · Nova sala`, times: jogo.times, aoConfirmar: (slug) => ((meuTime = slug), telaCriar()) }).mostrar($("#lp-escolha"), meuTime ?? timeGuardado(jogo.times));
}

function telaCriar() {
  if (jogo.times && !meuTime) return telaEscolha();
  mostrar(
    "criar",
    htmlQuadro({
      form: "lp-criar",
      titulo: "Nova sala",
      modo: jogo.nome,
      passo: jogo.times ? 2 : "",
      placa: jogo.times ? placaTime(jogo.times.find((t) => t.slug === meuTime)) : jogo.placa,
      cabeca: "Como vai ser",
      corpo: `<p>${jogo.textos.resumo}</p>
      ${CAMPO_APELIDO}
      <fieldset class="campo-f"><legend>Jogar</legend><div class="chips">${chips("contra", { amigo: "Online", bot: "Contra o bot" }, "amigo")}</div></fieldset>
      <fieldset class="campo-f" id="lp-nivel" hidden><legend>Dificuldade</legend><div class="chips">${chips("nivel", { facil: "Fácil", medio: "Médio", dificil: "Difícil" }, "medio")}</div></fieldset>
      <fieldset class="campo-f" id="lp-tipo"><legend>Quem entra</legend><div class="chips">${chips("tipo", { privada: "Só com o link", publica: "Sala pública" }, "privada")}</div>
        <p class="fine">Privada: só com o link ou o código, e você aprova quem entra. Pública: aparece nas salas abertas e qualquer um entra.</p></fieldset>
      <p class="fine">${jogo.textos.nota}</p>${ERRO}`,
      rodape: `${jogo.times ? TROCAR : ""}<button class="sl-btn cheio" type="submit">Criar sala</button>`,
    }) + htmlCodigo(jogo.pagina),
  );
  const form = $("#lp-criar");
  form.addEventListener("click", (e) => {
    if (e.target.closest('[data-sl="trocar-time"]')) return telaEscolha();
    const b = e.target.closest(".chip");
    if (!b) return;
    for (const c of b.parentElement.children) c.setAttribute("aria-pressed", String(c === b));
    $("#lp-nivel").hidden = marcado("contra") !== "bot";
    $("#lp-tipo").hidden = marcado("contra") === "bot";
  });
  aoEnviar(form, async () => {
    const bot = marcado("contra") === "bot";
    const publica = !bot && marcado("tipo") === "publica";
    const { status, dados } = await postar("/salas", { apelido: form.apelido.value.trim(), time: meuTime ?? undefined, bot: bot ? marcado("nivel") : null, publica });
    if (status !== 201) return ERROS[dados?.erro] ?? "Não deu para criar a sala. Tente de novo.";
    // the page is now the room's, with no reload: the token stays here even with the storage blocked
    SALA = dados.id;
    sentar({ jogador: dados.jogador, token: dados.token });
    document.querySelectorAll("[data-salas-abertas]").forEach((el) => el.remove());
    history.replaceState(null, "", `${PAGINA}/s/${SALA}`);
    conectar();
  });
}

const FECHOU = ["A sala acabou", "Essa sala já fechou. Crie outra e chame alguém de novo."];
function telaEntrar(motivo = "") {
  mostrar(
    "entrar",
    htmlQuadro({
      form: "lp-entrar",
      titulo: "Entrar na sala",
      modo: jogo.nome,
      placa: placaCodigo(SALA),
      cabeca: "Quem é você",
      corpo: `<p>${motivo ? `${esc(motivo)} ` : ""}${PUBLICA ? "Sala pública: escolha um apelido e entre." : `${jogo.textos.convite} Escolha um apelido e peça para entrar: quem criou a sala aceita.`}</p>
      <p>${jogo.textos.regra}</p>${CAMPO_APELIDO}${ERRO}`,
      rodape: `<button class="sl-btn cheio" type="submit">${PUBLICA ? "Entrar" : "Pedir para entrar"}</button>`,
    }),
  );
  aoEnviar($("#lp-entrar"), async (form) => {
    // the club is picked in the room: here, only where its cursor starts
    const time = (jogo.times && timeGuardado(jogo.times)) ?? undefined;
    const { status, dados } = await postar(`/salas/${SALA}/entrar`, { apelido: form.apelido.value.trim(), time });
    if (status === 200) return void (sentar({ jogador: dados.jogador, token: dados.token }), conectar());
    if (status === 404) return void aviso(...FECHOU);
    if (dados?.erro === "room is full") return void telaAssistir("A sala já tem dois jogadores. Dá para assistir da arquibancada.");
    return ERROS[dados?.erro] ?? "Não deu para entrar. Tente de novo.";
  });
}

function telaAssistir(nota = "") {
  mostrar("assistir", htmlAssistir({ publica: PUBLICA, nota, modo: jogo.nome, sala: SALA }));
  aoEnviar($("#mn-assistir"), async () => {
    const { status, dados } = await postar(`/salas/${SALA}/assistir`, { apelido: $("#mn-apelido").value.trim() });
    if (status === 200) return void (sentar({ jogador: dados.espectador, token: dados.token, espectador: true }), conectar());
    if (status === 404) return void aviso(...FECHOU);
    if (dados?.erro === "too many spectators") return void aviso("Arquibancada lotada", "Já tem 20 pessoas assistindo essa partida.");
    return erroAssistir(dados);
  });
}

function aviso(titulo, corpo) {
  pararFonte();
  arquibancada.mostrar(null);
  mostrar("aviso", htmlQuadro({ papel: "alert", titulo: "Aviso", modo: jogo.nome, cabeca: titulo, corpo: `<p>${esc(corpo)}</p>`, rodape: `<a class="sl-btn cheio" href="${PAGINA}">Nova sala</a>` }));
}

function telaEspera() {
  const link = `${PUBLICO}${PAGINA}/s/${SALA}?de=convite`;
  const zap = `https://wa.me/?text=${encodeURIComponent(`${jogo.textos.zap} ${link}`)}`;
  const p = est.pedido;
  const pedido = p
    ? `<div class="mn-pedido" role="group" aria-label="Pedido para entrar"><p><b>${esc(p.apelido)}</b> pede para entrar.</p>
        <div class="acoes"><button class="btn lamp-btn" type="button" data-acao="aceitar">Aceitar</button><button class="btn secondary" type="button" data-acao="recusar">Recusar</button></div></div>`
    : "";
  if (p) falar(`${p.apelido} pede para entrar.`);
  mostrar(
    "espera",
    htmlQuadro({
      titulo: "Esperando",
      modo: jogo.nome,
      placa: placaCodigo(SALA),
      cabeca: "Chame o rival",
      corpo: `<p>Mande o link, ou passe o código: quando a outra pessoa entrar, ${jogo.textos.comeca}.</p>
      <div class="link"><code>${esc(link)}</code></div>${pedido}
      <p class="fine">${est.publica ? PUBLICA_TXT : "Só entra quem tem o link ou o código, e você aprova."} Deixe esta página aberta.</p>${ERRO}`,
      rodape: `<a class="sl-btn" href="${zap}" target="_blank" rel="noopener">Mandar no Zap</a><button class="sl-btn cheio" type="button" data-copiar="${esc(link)}">Copiar link</button>`,
    }),
  );
}

const telaPedido = () =>
  mostrar(
    "pedido",
    htmlQuadro({
      papel: "status",
      titulo: "Pedido enviado",
      modo: jogo.nome,
      placa: placaCodigo(SALA),
      cabeca: "Esperando a resposta",
      corpo: `<p>Você pediu para entrar como <b>${esc(est.apelido)}</b>. Agora é com <b>${esc(est.anfitriao)}</b>: quando aceitar, ${jogo.textos.comeca}.</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>`,
    }),
  );

// ---- the end -----------------------------------------------------------------------------------------
/** The end's buttons: the rematch, the súmula and a new room. */
export function htmlDepois() {
  const { revanche } = est;
  let de_novo = "";
  if (!assistindo()) {
    const o = rival();
    if (o.saiu) de_novo = `<p>${esc(o.apelido)} saiu da sala.</p>`;
    else if (revanche.voce) de_novo = `<p>Esperando ${esc(o.apelido)} topar a revanche.</p>`;
    else de_novo = `${revanche.outro && !o.bot ? `<p><b>${esc(o.apelido)}</b> quer revanche!</p>` : ""}<div class="lp-b"><button class="btn sim" type="button" data-acao="revanche">Revanche</button></div>`;
  }
  return `${de_novo}<div class="lp-b"><a class="btn secondary" href="${PAGINA}/s/${esc(est.sumula)}" target="_blank" rel="noopener">Súmula</a><button class="btn secondary" type="button" data-acao="nova">Nova sala</button></div>`;
}
/** What the match paid (`ref`: `<game>/<súmula>`), over the end's sheet. */
export function mostrarGanho(folha, ref) {
  if (assistindo()) return;
  folha.dataset.ganho = ref;
  import("./ganho.js").then((g) => g.mostrarGanho(folha, ref));
}
/** The rival's connection is down, in the middle of the match. */
export function rivalCaiu() {
  const o = rival();
  return est.fase !== "fim" && o && !o.presente ? `${o.apelido} caiu. Se não voltar em 30 segundos, perde por W.O.` : "";
}

palco.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b || b.disabled) return;
  if (b.dataset.copiar) {
    try {
      await navigator.clipboard.writeText(b.dataset.copiar);
      b.textContent = "Copiado";
    } catch {
      /* the link is on screen */
    }
    return;
  }
  const tipo = b.dataset.acao;
  if (tipo === "nova") sair();
  else if (["aceitar", "recusar", "revanche"].includes(tipo)) jogar(tipo);
});

async function sair() {
  if (!eu?.espectador) await insistir("sair"); // unheard, the rival would wait 30 s for the W.O.
  esquecer();
  location.href = PAGINA;
}
document.getElementById("lp-sair").addEventListener("click", (e) => {
  const emJogo = est && !assistindo() && !["espera", "fim"].includes(est.fase);
  if (emJogo && !geral.confirmado(e.currentTarget, "Sair é W.O. Toque de novo")) return;
  sair();
});

// ---- events ------------------------------------------------------------------------------------------------
function render() {
  const { fase } = est;
  if (fase === "pedido") return telaPedido();
  if (fase === "espectador_pedido") return mostrar("pedido", HTML_PEDIDO);
  if (fase === "espera") return assistindo() ? mostrar("arquibancada", htmlEntrePartidas("Esperando o rival", "A partida começa quando a segunda pessoa entrar.")) : telaEspera();
  if (fase === "selecao" && assistindo()) return mostrar("arquibancada", htmlEntrePartidas("Escolha dos ídolos", jogo.textos.escolhendo));
  jogo.desenhar();
}

let tentativas = 0;
/** The room is now `d`, which arrived at `em` (performance.now()). */
export function receber(d, em = performance.now()) {
  est = d;
  recebido = em;
  const contraBot = d.jogadores?.some((j) => j.bot);
  tipoDaSala(contraBot ? "Partida contra o bot." : d.publica ? PUBLICA_TXT : PRIVADA_TXT);
  arquibancada.mostrar(d);
  chat.mostrar(!["pedido", "espectador_pedido"].includes(d.fase) && (!contraBot || Boolean(d.espectadores?.length)));
  render();
}
const EVENTOS = {
  chat: (d) => chat.receber(d),
  recusado() {
    const plateia = eu?.espectador;
    esquecer();
    if (plateia) aviso("Pedido recusado", "Os jogadores preferiram jogar sem plateia desta vez.");
    else aviso("Pedido recusado", "Quem criou a sala não aceitou desta vez. Crie a sua sala e chame alguém.");
  },
  estado(d) {
    tentativas = 0;
    if (!jogo.segurar?.(d, performance.now())) receber(d);
  },
};
const tipoDaSala = (t) => texto(document.getElementById("lp-tipo-sala"), t);

function conectar() {
  pararFonte();
  if (!est) mostrar("conectando", htmlQuadro({ papel: "status", titulo: "Conectando", modo: jogo.nome, placa: placaCodigo(SALA), cabeca: "Só um instante", corpo: "<p>Entrando na sala.</p>" }));
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  for (const [tipo, tratar] of Object.entries({ ...EVENTOS, ...jogo.eventos })) fonte.addEventListener(tipo, (e) => tratar(JSON.parse(e.data)));
  fonte.onerror = () => {
    jogo.aoCair?.();
    jogo.alerta("A conexão caiu. Reconectando…");
    if (fonte?.readyState === EventSource.CLOSED) caiu();
  };
}
function pararFonte() {
  fonte?.close();
  fonte = null;
}

/** The events URL's status with my token (200 or 403), its stream cut at once. */
async function meuToken() {
  const corte = new AbortController();
  try {
    return (await fetch(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu?.token ?? "")}`, { signal: corte.signal })).status;
  } catch {
    return 0;
  } finally {
    corte.abort();
  }
}
let checando = false;
/** The stream dropped: the room closed or ended (súmula), my seat is gone, or the network blinked. */
async function caiu() {
  if (checando || tela === "aviso") return;
  checando = true;
  pararFonte();
  let resposta = { pagina: 0, sumula: false, token: 0 };
  try {
    const r = await fetch(`${PAGINA}/s/${SALA}`, { cache: "no-store" });
    resposta = { pagina: r.status, sumula: /id="lp-sumula"/.test(await r.text()), token: await meuToken() };
  } catch {
    // offline: try again later
  }
  checando = false;
  const passo = depoisDaQueda(resposta);
  if (passo === "fechou") return esquecer(), aviso(...FECHOU);
  if (passo === "sumula") return esquecer(), location.reload();
  if (passo === "entrar") {
    const plateia = eu?.espectador;
    esquecer();
    eu = est = null;
    arquibancada.mostrar(null);
    return plateia ? telaAssistir("Seu lugar na arquibancada caiu.") : telaEntrar("Seu lugar na sala caiu. Entre de novo.");
  }
  setTimeout(() => tela !== "aviso" && eu && conectar(), Math.min(30000, 1000 * 2 ** tentativas++));
}

/** Starts the page for this game: creating a room, joining it, or back to my seat. */
export function abrirSala(config) {
  jogo = config;
  API = `/api/jogos/${jogo.chave}`;
  PAGINA = `/jogos/${jogo.pagina}`;
  Object.assign(ERROS, jogo.erros);
  for (const erro of jogo.calados ?? []) CALADOS.add(erro);
  chat = geralChat({ enviar: async (t) => (await acao("chat", { texto: t })).status, souEu: (id) => id === eu?.jogador });
  sairBox.closest(".credit").before($(".chat")); // under the game where the screen is narrow (linha.css)
  arquibancada = criarCaixa(palco, acao);
  eu = SALA ? ler(`${jogo.chave}:${SALA}`) : null;
  tipoDaSala(!SALA ? "Sala privada por padrão: só entra quem tem o link ou o código." : PUBLICA ? PUBLICA_TXT : PRIVADA_TXT);
  if (!SALA) telaCriar();
  else if (eu) conectar();
  else if (QUER_ASSISTIR || raiz.dataset.cheia) telaAssistir();
  else telaEntrar();
}
