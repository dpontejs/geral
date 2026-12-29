// Linha de Passe: the live room (docs/features/linha-de-passe.md). The server owns the rules, the
// clock and the answers; every `estado` is the whole room (games/linha/sala.py foto), so a reload
// or a reconnect rebuilds the screen from it. My token stays in localStorage (`linha:<id>`).
//
// The match is one screen that is never redrawn while it lasts: its nodes stay and only what
// changed is patched, so an `estado` never wipes what I am typing, nor takes the focus (and the
// phone's keyboard with it).
import { criarCaixa, erroAssistir, HTML_PEDIDO, htmlAssistir, htmlEntrePartidas } from "/static/geral/arquibancada.js";
import { esc, htmlCodigo, htmlQuadro, placaCodigo } from "/static/geral/escolha.js";
import { depoisDaQueda } from "/static/geral/figurinha-ui.js";
import { anosDe, avisoDaVez, buscar, clubesGastos, curto, escalar, ESTILOS, estilosDe, foiWo, indice, maiorPalavra, nos, opcoes, partes, serviam, textoRecusa, tocar, trioValido } from "/static/geral/linha-ui.js";

const raiz = document.getElementById("linha");
const API = "/api/jogos/linha";
const PAGINA = "/jogos/linha-de-passe";
const JOGO = "Linha de Passe";
const V = new URL(import.meta.url).search; // the deploy's version, for the photos
let SALA = raiz.dataset.sala;
const PUBLICA = !!raiz.dataset.publica; // joining needs no approval
const QUER_ASSISTIR = new URLSearchParams(location.search).has("assistir");
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const palco = document.getElementById("palco");
const sairBox = document.getElementById("lp-sair-box");
const IDOLOS = JSON.parse(document.getElementById("lp-idolos").textContent);
const IDOLO = Object.fromEntries(IDOLOS.map((i) => [i.id, i]));
const $ = (s, el = document) => el.querySelector(s);
const COM_MOUSE = matchMedia("(hover: hover) and (pointer: fine)");
const VAR_S = 8; // sala.py VAR
const APRESENTACAO_S = 5; // sala_de_dois.py APRESENTACAO
const PRIVADA_TXT = "Sala privada: só entra quem tem o link ou o código, e o anfitrião aprova.";
const PUBLICA_TXT = "Sala pública: aparece nas salas abertas e qualquer um entra.";
const ERROS = {
  "nickname must have 2 to 16 characters": "O apelido precisa ter de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não pode. Escolha outro.",
  "nickname belongs to an account": "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.",
  "nickname already in the room": "Esse apelido já está na sala. Escolha outro.",
  "too many rooms, try later": "Muitas salas criadas daqui agora. Tente de novo daqui a pouco.",
  "someone is already asking": "Alguém já pediu para entrar nesta sala. Espere um pouco e tente de novo.",
  "already refused": "Esse nome já foi recusado nesta vez. Tente outro.",
  "nobody to swap for": "Não há por quem trocar agora. A ajuda continua com você.",
  "club not allowed now (esgotado)": "Esse clube já valeu 3 vezes nesta linha.",
  "not your idol": "Um dos ídolos não está mais liberado. Escolha de novo.",
  "the other player left": "O rival já saiu da sala.",
};
// late, or a second tap: the `estado` on screen already tells what happened
const CALADOS = new Set(["another turn", "time is up", "already ready", "already used", "one request a turn", "nothing to tell"]);

// ---- my seat in the room -----------------------------------------------------------------------
const guardar = (chave, valor) => {
  try {
    if (valor === null) localStorage.removeItem(chave);
    else localStorage.setItem(chave, JSON.stringify(valor));
  } catch {
    /* private mode: this tab still plays */
  }
};
const ler = (chave) => {
  try {
    return JSON.parse(localStorage.getItem(chave));
  } catch {
    return null;
  }
};
const TRIO = "geral:trio:linha"; // the last trio played with, in this browser
let eu = SALA ? ler(`linha:${SALA}`) : null; // {jogador, token, espectador?}
function sentar(lugar) {
  eu = lugar;
  guardar(`linha:${SALA}`, eu);
}
function esquecer() {
  chat.mostrar(false);
  guardar(`linha:${SALA}`, null);
}
const chat = geralChat({ enviar: async (texto) => (await acao("chat", { texto })).status, souEu: (id) => id === eu?.jogador });
sairBox.closest(".credit").before($(".chat")); // under the game where the screen is narrow (linha.css)

// ---- server --------------------------------------------------------------------------------------
async function postar(caminho, corpo) {
  try {
    const r = await fetch(`${API}${caminho}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    return { status: r.status, dados: r.status === 204 ? null : await r.json().catch(() => null) };
  } catch {
    return { status: 0, dados: null };
  }
}
async function acao(tipo, dados = {}) {
  if (!eu) return { status: 0, dados: null };
  const r = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo, ...dados });
  if (r.status === 403 || r.status === 404) caiu();
  return r;
}
let ocupado = false;
/** A move of mine: one at a time (a double tap sends one), again when the room asked for a breath
 * (429). True when it went; what was refused is told on the screen. */
async function jogar(tipo, dados = {}) {
  if (ocupado) return false;
  ocupado = true;
  try {
    let r = await acao(tipo, dados);
    for (let i = 0; r.status === 429 && i < 3; i++) {
      await new Promise((ok) => setTimeout(ok, 320));
      r = await acao(tipo, dados);
    }
    const erro = r.dados?.erro ?? "";
    if (r.status !== 204 && !CALADOS.has(erro)) recado(ERROS[erro] ?? (r.status ? "Agora não dá." : "Sem conexão. Tente de novo."));
    return r.status === 204;
  } finally {
    ocupado = false;
  }
}

// ---- the room as the server last told it ---------------------------------------------------------
let est = null;
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
let tela = ""; // criar | entrar | assistir | pedido | espera | trio | jogo | arquibancada | aviso
const restam = () => (est?.prazo ? Math.max(0, (Date.parse(est.prazo) - Date.parse(est.agora) - (performance.now() - recebido)) / 1000) : 0);
const assistindo = () => Boolean(est?.espectador);
const nome = (i) => est?.jogadores?.[i]?.apelido ?? "";
/** On my left, me; in the stands, the room's first player. */
const euNaTela = () => est.voce ?? 0;
const rival = () => est.jogadores?.[1 - euNaTela()];
const minhaVez = () => est?.fase === "vez" && est.papel === "responde";

/** Changes a node only when its HTML does: the focus and the taps under way stay. */
function por(el, html) {
  if (el.__html === html) return false;
  el.innerHTML = el.__html = html;
  return true;
}
const texto = (el, t) => el.textContent !== t && (el.textContent = t);
const falar = (t) => texto(document.getElementById("lp-fala"), t);
const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
/** A whole new screen in the stage. */
function mostrar(qual, html) {
  tela = qual;
  sairBox.hidden = !est || qual === "aviso" || est.fase === "pedido" || est.fase === "espectador_pedido";
  return por(palco, html);
}
/** A line for the person, where the screen on has room for it. */
function recado(t) {
  const p = $(".lp-recado, .pr-erro", palco);
  if (!p) return;
  p.textContent = t;
  p.hidden = !t;
}

// ---- before the match: create, join, waiting, notices ----------------------------------------------
const chips = (grupo, itens, marcado) => Object.entries(itens).map(([v, r]) => `<button class="chip" type="button" data-${grupo}="${v}" aria-pressed="${v === marcado}">${r}</button>`).join("");
const marcado = (grupo) => $(`[data-${grupo}][aria-pressed="true"]`, palco)?.dataset[grupo];
const CAMPO_APELIDO = `<label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>`;
const ERRO = '<p class="pr-erro" role="alert" hidden></p>';
const EXEMPLO = `<div class="sl-confronto so lp-exemplo"><div class="sl-codigo"><div class="sl-lado">Quem jogou com</div><div class="sl-nome">Zico?</div><div class="sl-lado">Flamengo · 1980</div><div class="sl-nome">Nunes</div></div></div>`;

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

function telaCriar() {
  mostrar(
    "criar",
    htmlQuadro({
      form: "lp-criar",
      titulo: "Nova sala",
      modo: JOGO,
      placa: EXEMPLO,
      cabeca: "Como vai ser",
      corpo: `<p>Sai um jogador, e você responde com outro que esteve no mesmo clube no mesmo ano. Quem deixa o tempo acabar perde uma vida.</p>
      ${CAMPO_APELIDO}
      <fieldset class="campo-f"><legend>Jogar</legend><div class="chips">${chips("contra", { amigo: "Online", bot: "Contra o bot" }, "amigo")}</div></fieldset>
      <fieldset class="campo-f" id="lp-nivel" hidden><legend>Dificuldade</legend><div class="chips">${chips("nivel", { facil: "Fácil", medio: "Médio", dificil: "Difícil" }, "medio")}</div></fieldset>
      <fieldset class="campo-f" id="lp-tipo"><legend>Quem entra</legend><div class="chips">${chips("tipo", { privada: "Só com o link", publica: "Sala pública" }, "privada")}</div>
        <p class="fine">Privada: só com o link ou o código, e você aprova quem entra. Pública: aparece nas salas abertas e qualquer um entra.</p></fieldset>
      <p class="fine">São 3 vidas para cada um e 25 segundos por resposta. Na sala, cada um escolhe três ídolos para ajudar.</p>${ERRO}`,
      rodape: '<button class="sl-btn cheio" type="submit">Criar sala</button>',
    }) + htmlCodigo("linha-de-passe"),
  );
  const form = $("#lp-criar");
  form.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    for (const c of b.parentElement.children) c.setAttribute("aria-pressed", String(c === b));
    $("#lp-nivel").hidden = marcado("contra") !== "bot";
    $("#lp-tipo").hidden = marcado("contra") === "bot";
  });
  aoEnviar(form, async () => {
    const bot = marcado("contra") === "bot";
    const publica = !bot && marcado("tipo") === "publica";
    const { status, dados } = await postar("/salas", { apelido: form.apelido.value.trim(), bot: bot ? marcado("nivel") : null, publica });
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
      modo: JOGO,
      placa: placaCodigo(SALA),
      cabeca: "Quem é você",
      corpo: `<p>${motivo ? `${esc(motivo)} ` : ""}${PUBLICA ? "Sala pública: escolha um apelido e entre." : "Te chamaram para uma Linha de Passe. Escolha um apelido e peça para entrar: quem criou a sala aceita."}</p>
      <p>Sai um jogador, e você responde com outro que esteve no mesmo clube no mesmo ano.</p>${CAMPO_APELIDO}${ERRO}`,
      rodape: `<button class="sl-btn cheio" type="submit">${PUBLICA ? "Entrar" : "Pedir para entrar"}</button>`,
    }),
  );
  aoEnviar($("#lp-entrar"), async (form) => {
    const { status, dados } = await postar(`/salas/${SALA}/entrar`, { apelido: form.apelido.value.trim() });
    if (status === 200) return void (sentar({ jogador: dados.jogador, token: dados.token }), conectar());
    if (status === 404) return void aviso(...FECHOU);
    if (dados?.erro === "room is full") return void telaAssistir("A sala já tem dois jogadores. Dá para assistir da arquibancada.");
    return ERROS[dados?.erro] ?? "Não deu para entrar. Tente de novo.";
  });
}

function telaAssistir(nota = "") {
  mostrar("assistir", htmlAssistir({ publica: PUBLICA, nota, modo: JOGO, sala: SALA }));
  aoEnviar($("#mn-assistir"), async () => {
    const { status, dados } = await postar(`/salas/${SALA}/assistir`, { apelido: $("#mn-apelido").value.trim() });
    if (status === 200) return void (sentar({ jogador: dados.espectador, token: dados.token, espectador: true }), conectar());
    if (status === 404) return void aviso(...FECHOU);
    if (dados?.erro === "too many spectators") return void aviso("Arquibancada lotada", "Já tem 20 pessoas assistindo essa partida.");
    return erroAssistir(dados);
  });
}
const arquibancada = criarCaixa(palco, acao);

function aviso(titulo, corpo) {
  pararFonte();
  arquibancada.mostrar(null);
  mostrar("aviso", htmlQuadro({ papel: "alert", titulo: "Aviso", modo: JOGO, cabeca: titulo, corpo: `<p>${esc(corpo)}</p>`, rodape: `<a class="sl-btn cheio" href="${PAGINA}">Nova sala</a>` }));
}

function telaEspera() {
  const link = `${PUBLICO}${PAGINA}/s/${SALA}?de=convite`;
  const zap = `https://wa.me/?text=${encodeURIComponent(`Quem jogou com quem? Bora uma Linha de Passe na Geral: ${link}`)}`;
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
      modo: JOGO,
      placa: placaCodigo(SALA),
      cabeca: "Chame o rival",
      corpo: `<p>Mande o link, ou passe o código: quando a outra pessoa entrar, cada um escolhe três ídolos e a linha começa.</p>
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
      modo: JOGO,
      placa: placaCodigo(SALA),
      cabeca: "Esperando a resposta",
      corpo: `<p>Você pediu para entrar como <b>${esc(est.apelido)}</b>. Agora é com <b>${esc(est.anfitriao)}</b>: quando aceitar, cada um escolhe três ídolos e a linha começa.</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>`,
    }),
  );

// ---- the trio: one of each style ---------------------------------------------------------------------
let minha = null; // the ids of my collection; null while it is asked for
let trio = [];
let trioDe = 0; // the match the trio on screen is for
const busto = (i) => `<img class="busto" src="/static/geral/idolos/${esc(i.id)}.webp${V}" alt="" width="300" height="280" style="--cor:${esc(i.cor)}">`;
const estilo = (e) => ESTILOS[e][0];

async function pedirColecao() {
  let ids = [];
  try {
    const r = await fetch("/api/colecao", { cache: "no-store" }); // 404 without accounts
    if (r.ok) ids = (await r.json()).idolos.map((i) => i.id);
  } catch {
    /* the week's are enough to play */
  }
  minha = new Set(ids);
}

function telaTrio() {
  const s = est.selecao;
  if (tela !== "trio" || trioDe !== est.partida) {
    trioDe = est.partida;
    trio = [];
    mostrar(
      "trio",
      htmlQuadro({
        titulo: "Seu trio",
        modo: JOGO,
        placa: '<div class="board lp-trio"></div>',
        cabeca: "Um de cada estilo",
        corpo: `<div class="lp-idolos"></div>${ERRO}`,
        rodape: '<span class="lp-rival"></span><button class="sl-btn cheio" type="button" data-acao="pronto">Pronto</button>',
      }),
    );
    $(".sl-faixa").insertAdjacentHTML("beforeend", '<div class="sl-relogio"><span>Tempo</span><b></b></div>');
    falar("Escolha seu trio de ídolos: um de cada estilo.");
    palco.scrollIntoView({ block: "start", behavior: suave() });
    const abrir = () => {
      trio = trioValido(ler(TRIO), IDOLOS, s.semana, minha);
      if (tela === "trio" && est?.selecao) desenharTrio();
    };
    if (minha) abrir();
    else pedirColecao().then(abrir);
  }
  desenharTrio();
}

function desenharTrio() {
  const s = est.selecao;
  if (s.escolha) trio = s.escolha; // sent (also after a reload)
  const pronto = s.lados[est.voce].pronto;
  const dono = minha ?? new Set();
  const vaga = (t) => {
    if (!t) return '<div class="lp-vaga"><span class="lp-vazio"></span><p>Falta um ídolo de outro estilo.</p></div>';
    const i = IDOLO[t.id];
    const dois = estilosDe(i, dono);
    const escolha =
      dois.length > 1
        ? `<div class="lp-dois" role="group" aria-label="Estilo de ${esc(i.nome)}">${dois.map((e) => `<button type="button" data-estilo="${e}" data-idolo="${esc(i.id)}" aria-pressed="${e === t.estilo}"${pronto ? " disabled" : ""}>${estilo(e)}</button>`).join("")}</div>`
        : `<i>${estilo(t.estilo)}</i>`;
    return `<div class="lp-vaga">${busto(i)}<div><b>${esc(i.nome)}</b>${escolha}<p>${ESTILOS[t.estilo][1]}</p></div></div>`;
  };
  patch($(".lp-trio"), [0, 1, 2].map((n) => vaga(trio[n])).join(""));
  if (minha) {
    const { minhas, semana } = opcoes(IDOLOS, s.semana, minha);
    const cartao = (i) => {
      const uso = trio.find((t) => t.id === i.id);
      const dois = estilosDe(i, minha).length > 1;
      return `<li>${dois ? '<span class="lp-dois-tag">2 estilos</span>' : ""}<button type="button" class="idolo${uso ? " on" : ""}" data-idolo="${esc(i.id)}" aria-pressed="${Boolean(uso)}"${pronto ? " disabled" : ""}>${busto(i)}<span><b>${esc(i.nome)}</b><small>${estilo(uso?.estilo ?? i.estilos[0])}</small></span></button></li>`;
    };
    const lista = (titulo, itens, classe) => (itens.length ? `<h4>${titulo}</h4><ul class="${classe}">${itens.map(cartao).join("")}</ul>` : "");
    patch(
      $(".lp-idolos"),
      `${lista("Da sua coleção", minhas, "lp-minhas")}${lista("Ídolos da semana", semana, "lp-semana")}<p>${minhas.length ? "Os da semana trocam na segunda-feira. Os seus ficam com você." : "Todo mundo pode usar os da semana. Eles trocam na segunda-feira."}</p>`,
    );
  } else por($(".lp-idolos"), "<p>Buscando os seus ídolos.</p>");
  const outro = rival();
  texto($(".lp-rival"), outro.bot ? "O bot joga sem ídolos" : s.lados[1 - est.voce].pronto ? `${outro.apelido} já escolheu` : `${outro.apelido} está escolhendo`);
  const botao = $('[data-acao="pronto"]', palco);
  botao.disabled = pronto || trio.length < 3;
  texto(botao, pronto ? "Esperando" : "Pronto");
}
/** `por` for a list of controls: the scroll of its lists and the focused control come back. */
function patch(el, html) {
  const rolagem = $(".lp-minhas", el)?.scrollTop ?? 0;
  const { idolo, estilo: e } = (el.contains(document.activeElement) && document.activeElement.dataset) || {};
  if (!por(el, html)) return;
  const minhas = $(".lp-minhas", el);
  if (minhas) minhas.scrollTop = rolagem;
  if (idolo) $(`[data-idolo="${CSS.escape(idolo)}"]${e ? `[data-estilo="${e}"]` : ""}`, el)?.focus({ preventScroll: true });
}
async function mandarTrio() {
  if (trio.length < 3 || est.selecao?.lados[est.voce].pronto) return;
  guardar(TRIO, trio);
  if (!(await jogar("estilos", { idolos: trio })) && est?.selecao) desenharTrio();
}

// ---- the search (players, and the VAR's clubs) ---------------------------------------------------------
const dados = {}; // "jogadores" | "clubes" -> the list ready to search, or its promise
function carregar(qual) {
  dados[qual] ??= fetch(`${API}/${qual}`)
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
    .then((linhas) => (dados[qual] = indice(linhas)))
    .catch(() => {
      delete dados[qual]; // the next letter typed asks again
      return null;
    });
  return dados[qual];
}

/** The combobox's pattern over an input and its list: arrows, Enter and Esc, or a tap. The focus
 * never leaves the input. `aoEscolher(item)`; Enter takes the lit one (the first, to begin with). */
function criarBusca({ campo, lista, nada, qual, aoEscolher }) {
  let achados = [];
  let ativo = 0;
  const fechar = () => {
    achados = [];
    desenhar();
  };
  function desenhar() {
    por(lista, achados.map((a, i) => `<li role="option" id="${lista.id}-${i}" aria-selected="${i === ativo}">${esc(a.nome)}<span>${esc(a.nota)}</span></li>`).join(""));
    lista.hidden = !achados.length;
    campo.setAttribute("aria-expanded", String(achados.length > 0));
    if (achados.length) {
      campo.setAttribute("aria-activedescendant", `${lista.id}-${ativo}`);
      lista.children[ativo].scrollIntoView({ block: "nearest" });
    } else campo.removeAttribute("aria-activedescendant");
  }
  function procurar() {
    const pedido = campo.value.trim();
    const base = carregar(qual);
    if (!Array.isArray(base)) {
      base.then((ok) => (ok ? campo.isConnected && procurar() : texto(nada, "Não deu para carregar a lista. Confira a internet.")));
      return texto(nada, "Carregando a lista.");
    }
    achados = pedido.length < 2 ? [] : buscar(base, pedido);
    ativo = 0;
    texto(nada, pedido.length >= 2 && !achados.length ? "Nenhum nome assim." : "");
    desenhar();
  }
  function escolher(i) {
    const item = achados[i];
    if (!item) return;
    fechar();
    aoEscolher(item);
  }
  campo.addEventListener("input", procurar);
  campo.addEventListener("focus", () => carregar(qual));
  campo.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!achados.length) return procurar();
      ativo = (ativo + (e.key === "ArrowDown" ? 1 : -1) + achados.length) % achados.length;
      desenhar();
    } else if (e.key === "Enter") {
      e.preventDefault();
      escolher(ativo);
    } else if (e.key === "Escape" && achados.length) {
      e.preventDefault();
      fechar();
    }
  });
  lista.addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (li) escolher([...lista.children].indexOf(li));
  });
  return { fechar };
}
const combobox = (id, rotulo) => `<input id="${id}" type="text" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="${id}-lista" ${rotulo} autocomplete="off" autocorrect="off" autocapitalize="words" spellcheck="false" enterkeyhint="send" maxlength="60">
  <ul class="lp-lista" id="${id}-lista" role="listbox" aria-label="Sugestões" hidden></ul><p class="lp-nada" id="${id}-nada" role="status"></p>`;

// ---- the match --------------------------------------------------------------------------------------------
let campo = null; // the answer's input, the same node for the whole match
let busca = null;
let enviado = null; // {id, nome, vez, visto}: the last answer sent in this turn
let vezVista = 0; // the turn already announced
let varDe = ""; // the refusal on screen
let clubeVar = null; // the club picked in it

function montarJogo() {
  mostrar(
    "jogo",
    `<div class="lp"><div class="lp-alerta" role="status"></div>
    <ol class="lp-fila" aria-label="A linha até aqui"></ol>
    <div class="board lp-placar">
      <div class="pj-lado"></div><div class="pj-meio"><span class="lamp"></span><span class="rot"></span></div><div class="pj-lado fora"></div>
      <div class="pj-relogio" aria-hidden="true"><i></i></div>
      <div class="lp-j"><span class="rot"></span><span class="lamp"></span><p></p><p class="lp-nota"></p></div>
    </div>
    <section class="lp-r" aria-label="Resposta"><div class="lp-caso"></div>
      <form class="lp-campo"><label for="lp-nome"></label>${combobox("lp-nome", 'placeholder="Nome do jogador"')}</form>
      <div class="lp-recusa"></div><p class="lp-recado" role="alert" hidden></p></section>
    <section class="lp-a" aria-label="Seus ídolos"></section></div>`,
  );
  campo = $("#lp-nome");
  enviado = null;
  vezVista = 0;
  $(".lp-campo").addEventListener("submit", (e) => e.preventDefault());
  busca = criarBusca({ campo, lista: $("#lp-nome-lista"), nada: $("#lp-nome-nada"), qual: "jogadores", aoEscolher: (j) => responder(j.id, j.nome) });
  carregar("jogadores"); // while the presentation is on
  palco.scrollIntoView({ block: "start", behavior: suave() }); // the game fills the screen
}

function responder(id, nome_) {
  if (!minhaVez()) return recado("Espere a sua vez para responder.");
  if (ocupado) return;
  recado("");
  campo.value = nome_;
  enviado = { id, nome: nome_, vez: est.vez };
  jogar("resposta", { vez: est.vez, jogador: id });
}
/** The answer I sent was judged: refused, it stays, selected, so the next name is typed over it;
 * with the turn over, it leaves the field. What was typed since is never touched. */
function conferirEnviado() {
  if (!enviado) return;
  const aqui = campo.value === enviado.nome;
  if (est.vez !== enviado.vez || ["travou", "fim"].includes(est.fase)) {
    if (aqui) campo.value = "";
    enviado = null;
  } else if (!enviado.visto && est.recusa?.jogador.id === enviado.id) {
    enviado.visto = true;
    if (aqui && document.activeElement === campo) campo.select();
  }
}

const vidas = (n) => `<span class="pj-vidas" role="img" aria-label="${n} de 3 vidas">${"♥".repeat(n)}<s>${"♥".repeat(3 - n)}</s></span>`;
const lado = (i) => `<div><span class="lamp">${esc(nome(i))}</span>${vidas(est.vidas[i])}</div>`;
const com = (j) => `<b>${esc(curto(j.nome))}</b>`;
const quemServia = (q) => (q.serviam.length ? `<p>Serviam: ${serviam(q.serviam).map((s) => `<b>${esc(s.nome)}</b> (${esc(s.clube)})${s.depois}`).join("")}</p>` : "");
const passes = (n) => (n ? `A linha teve ${n} ${n === 1 ? "passe" : "passes"}.` : "A linha não chegou a andar.");

/** The board's big line: [above it, in the lamps, below it]. */
function letreiro() {
  const { fase, queda } = est;
  if (fase === "apresentacao") return ["Vai começar", `${nome(euNaTela())} x ${nome(1 - euNaTela())}`, "3 vidas para cada um, 25 segundos por resposta"];
  if (fase === "fim") return ["Resultado", est.vencedor == null ? "Sem vencedor" : `${nome(est.vencedor)} venceu`, ""];
  const alvo = fase === "travou" ? queda.contra : est.atual;
  const { curto: grande, resto } = partes(alvo.nome);
  const gastos = clubesGastos(est.clubes);
  const de = [resto, anosDe(alvo), gastos].filter(Boolean).join(" · ");
  if (fase === "travou") return [`${queda.jogador === est.voce ? "Você" : nome(queda.jogador)} travou em`, grande, de];
  if (fase === "var") return ["VAR em análise. Quem jogou com", grande, de];
  return [minhaVez() ? "Sua vez. Quem jogou com" : `Vez de ${nome(est.da_vez)}. Quem jogou com`, grande, de];
}

/** What stops the line, above the field: the VAR, a fall, the presentation, the end. */
function htmlCaso() {
  const { fase, queda, voce } = est;
  const v = est.var;
  if (fase === "apresentacao") return `<h2>Quem jogou com quem?</h2><p>Sai um jogador, e você responde com outro que esteve no mesmo clube no mesmo ano.</p>`;
  if (fase === "var") {
    const pergunta = `${com(v.jogador)} jogou com ${com(v.contra)} no clube <b>${esc(v.clube)}</b>`;
    const parado = `parado em ${Math.ceil(est.restante)} segundos`;
    if (est.papel === "julga")
      return `<h2>${esc(nome(v.por))} pediu o VAR</h2><p>Diz que ${pergunta}. Os nossos dados não têm isso. Você confirma?</p>
        <div class="lp-b"><button class="btn sim" type="button" data-acao="var_voto" data-aceita="1">Foi mesmo</button><button class="btn secondary" type="button" data-acao="var_voto">Não foi</button></div>
        <p class="lp-fino">O relógio de ${esc(nome(v.por))} está ${parado}. Se o tempo do VAR acabar, vale o que está nos dados.</p>`;
    return `<h2>${v.por === voce ? "Você pediu o VAR" : `${esc(nome(v.por))} pediu o VAR`}</h2><p>${pergunta}? Quem diz é ${esc(nome(1 - v.por))}. O relógio está ${parado}.</p>`;
  }
  if (fase === "travou") {
    const eu_ = queda.jogador === voce;
    const perda = queda.segurou ? `O paredão segurou: ${eu_ ? "você" : esc(nome(queda.jogador))} não perdeu a vida.` : `${eu_ ? "Você" : esc(nome(queda.jogador))} perdeu uma vida.`;
    const visto = est.prontos[voce];
    const botao = assistindo() ? "" : `<div class="lp-b"><button class="btn sim" type="button" data-acao="pronto"${visto ? " disabled" : ""}>${visto ? `Esperando ${esc(rival().apelido)}` : "Próxima linha"}</button></div>`;
    return `<h2>${queda.segurou ? "O paredão segurou" : "O tempo acabou"}</h2>${quemServia(queda)}<p>${passes(queda.passes)} ${perda}</p>${botao}<p class="lp-fino" aria-hidden="true">A próxima linha começa sozinha em <span class="lp-conta"></span>.</p>`;
  }
  if (fase === "fim") return htmlFim();
  if (assistindo()) return `<h2>Você está na arquibancada</h2><p>Nome errado custa até 5 segundos. Quem deixa o tempo acabar perde uma vida.</p>`;
  if (est.dica && minhaVez())
    return `<h2>O folclórico soprou</h2><p>Só um destes jogou com ${com(est.atual)}:</p><div class="lp-b lp-dica">${est.dica.map((j) => `<button class="btn secondary" type="button" data-acao="dica" data-id="${esc(j.id)}" data-nome="${esc(j.nome)}">${esc(curto(j.nome))}<small>${anosDe(j)}</small></button>`).join("")}</div>`;
  return "";
}
function htmlFim() {
  const { vencedor, queda, voce, revanche } = est;
  const perdeu = 1 - vencedor;
  const titulo = vencedor == null ? "Fim de jogo" : vencedor === voce ? "Você venceu!" : assistindo() ? `${esc(nome(vencedor))} venceu` : "Dessa vez não deu";
  const motivo = foiWo(est) ? `<p>${perdeu === voce ? "Você" : esc(nome(perdeu))} saiu da partida: vitória por W.O.</p>` : queda ? `<p>${queda.jogador === voce ? "Você" : esc(nome(queda.jogador))} travou em ${com(queda.contra)}. ${passes(queda.passes)}</p>${quemServia(queda)}` : "";
  let de_novo = "";
  if (!assistindo()) {
    const o = rival();
    if (o.saiu) de_novo = `<p>${esc(o.apelido)} saiu da sala.</p>`;
    else if (revanche.voce) de_novo = `<p>Esperando ${esc(o.apelido)} topar a revanche.</p>`;
    else de_novo = `${revanche.outro && !o.bot ? `<p><b>${esc(o.apelido)}</b> quer revanche!</p>` : ""}<div class="lp-b"><button class="btn sim" type="button" data-acao="revanche">Revanche</button></div>`;
  }
  return `<h2>${titulo}</h2>${motivo}${de_novo}<div class="lp-b"><a class="btn secondary" href="${PAGINA}/s/${esc(est.sumula)}" target="_blank" rel="noopener">Súmula</a><button class="btn secondary" type="button" data-acao="nova">Nova sala</button></div>`;
}

/** Under the field: why the name was refused and, for a missing link, the VAR. */
function desenharRecusa() {
  const caixa = $(".lp-recusa");
  const r = minhaVez() ? est.recusa : null;
  const chave = r ? `${est.vez}:${r.jogador.id}:${r.motivo}` : "";
  const semElo = r?.motivo === "sem_elo";
  const html = !r
    ? ""
    : `<p class="lp-e">${esc(textoRecusa(r, est.atual, rival().apelido))}</p>${
        semElo && est.pode_var
          ? `<div class="lp-var" role="group" aria-label="VAR"><h2><label for="lp-clube">Tem certeza? Chame o VAR</label></h2>
        <p class="lp-fino">Diga em que clube os dois jogaram. ${esc(rival().apelido)} confirma ou não, com o seu relógio parado.</p>
        ${combobox("lp-clube", 'placeholder="Nome do clube"')}
        <div class="lp-b"><button class="btn sim" type="button" data-acao="var" disabled>Pedir o VAR</button><button class="btn secondary" type="button" data-acao="outro">Tentar outro nome</button></div></div>`
          : semElo && rival().bot // nobody to judge: one tap, and the turn goes on
            ? `<div class="lp-b">${est.pode_avisar ? '<button class="btn secondary" type="button" data-acao="avisar">Avisar que está errado</button>' : '<p class="lp-fino">Anotado, obrigado.</p>'}</div>`
            : ""
      }`;
  if (!por(caixa, html)) return;
  if (r) falar(varDe === chave ? "Anotado, obrigado." : caixa.firstElementChild.textContent);
  varDe = chave;
  clubeVar = null;
  const clube = $("#lp-clube");
  if (!clube) return;
  const pedir = $('[data-acao="var"]', caixa);
  criarBusca({
    campo: clube,
    lista: $("#lp-clube-lista"),
    nada: $("#lp-clube-nada"),
    qual: "clubes",
    aoEscolher: (c) => {
      clube.value = c.nome;
      clubeVar = c;
      pedir.disabled = false;
      pedir.focus({ preventScroll: true });
      pedir.scrollIntoView({ block: "nearest" });
    },
  });
  clube.addEventListener("input", () => {
    clubeVar = null; // another text is another club
    pedir.disabled = true;
  });
}

/** The three helps: the buttons stay, only their state changes. */
function desenharAjudas() {
  const caixa = $(".lp-a");
  const ajudas = est.fase === "fim" || est.papel === "julga" ? [] : (est.ajudas ?? []);
  por(caixa, ajudas.map((a) => `<button type="button" class="idolo" data-acao="ajuda" data-idolo="${esc(a.id)}">${busto(IDOLO[a.id] ?? { id: a.id, cor: "var(--turf)" })}<span><b>${esc(IDOLO[a.id]?.nome ?? "")}</b><small>${estilo(a.estilo)}</small></span><span class="faz"></span></button>`).join(""));
  ajudas.forEach((a, i) => {
    const b = caixa.children[i];
    b.classList.toggle("gasto", a.gasta);
    b.setAttribute("aria-disabled", String(a.gasta || !minhaVez()));
    texto($(".faz", b), a.gasta ? "Já entrou." : ESTILOS[a.estilo][1]);
  });
}

function desenharFila() {
  const linha = est.fase === "apresentacao" || est.fase === "fim" ? [] : nos(est.linha);
  const fim = linha.pop();
  const antes = linha.slice(-3);
  const fila = $(".lp-fila");
  fila.hidden = !fim;
  fila.style.setProperty("--n", antes.length);
  por(fila, fim ? `${antes.map((n) => `<li><small>${esc(n.elo)}</small><span class="no">${esc(n.nome)}</span></li>`).join("")}<li class="fim"><small>${esc(fim.elo)}</small></li>` : "");
}

/** Says a new turn once: who answered what, and whose turn it is. */
function anunciar() {
  const chave = est.fase === "vez" ? est.vez : est.fase;
  if (vezVista === chave) return false;
  vezVista = chave;
  if (est.fase === "vez") {
    const p = est.linha.at(-1);
    const veio = p.por != null && p.por !== est.voce && p.clube ? `${nome(p.por)} respondeu ${curto(p.jogador.nome)}, ${p.clube}. ` : "";
    falar(`${veio}${avisoDaVez(est)} ${minhaVez() ? "Sua vez" : `Vez de ${nome(est.da_vez)}`}: quem jogou com ${curto(est.atual.nome)}?`);
  } else falar($(".lp-caso").innerText.replace(/\s+/g, " "));
  return true;
}

function telaJogo() {
  if (tela !== "jogo" || !campo?.isConnected) montarJogo();
  conferirEnviado();
  const { fase } = est;
  const i = euNaTela();
  const [a, b] = palco.querySelectorAll(".pj-lado");
  por(a, lado(i));
  por(b, lado(1 - i));
  texto($(".pj-meio .rot"), { var: "VAR", fim: "" }[fase] ?? "segundos");
  const [acima, grande, abaixo] = letreiro();
  const j = $(".lp-j");
  texto($(".rot", j), acima);
  texto($(".lamp", j), grande);
  j.style.setProperty("--letras", Math.max(5, maiorPalavra(grande)));
  texto($("p", j), abaixo);
  texto($(".lp-nota"), fase === "vez" ? avisoDaVez(est) : "");
  desenharFila();
  por($(".lp-caso"), htmlCaso());
  // the field stays while someone types in it, or has the phone's keyboard open on it
  const digitando = document.activeElement === campo && (campo.value !== "" || !COM_MOUSE.matches);
  const form = $(".lp-campo");
  form.hidden = assistindo() || fase === "fim" || (fase !== "vez" && !digitando);
  texto($("label", form), fase !== "vez" || minhaVez() ? "Quem jogou com ele?" : `Vez de ${nome(est.da_vez)}. Depois é você`);
  desenharRecusa();
  desenharAjudas();
  const nova = anunciar();
  if (nova) recado("");
  // a mouse and nothing focused: ready to type (on a phone, only a tap opens the keyboard)
  if (nova && minhaVez() && document.activeElement === document.body && !$("dialog[open]") && COM_MOUSE.matches) campo.focus({ preventScroll: true });
  if (fase === "fim" && !assistindo()) {
    const folha = $(".lp-r");
    folha.dataset.ganho = `linha/${est.sumula}`;
    import("/static/geral/ganho.js").then((g) => g.mostrarGanho(folha, `linha/${est.sumula}`));
  }
  const o = rival();
  const caiuAlguem = fase !== "fim" && o && !o.presente ? `${o.apelido} caiu. Se não voltar em 30 segundos, perde por W.O.` : "";
  alerta(caiuAlguem);
  relogio();
}
function alerta(t) {
  const el = $(".lp-alerta", palco);
  if (el) por(el, t ? `<p class="mn-alerta">${esc(t)}</p>` : "");
}

/** The clock, between two `estado`s: by the server's hours, and silent for who listens. */
function relogio() {
  if (tela === "trio" && est?.selecao) {
    const s = restam();
    texto($(".sl-relogio b"), String(Math.ceil(s)));
    // time is nearly up with the trio chosen: it goes, or the server would pick another
    if (s < 1.2 && minha && trio.length === 3 && !est.selecao.lados[est.voce].pronto) mandarTrio();
    return;
  }
  if (tela !== "jogo" || !est) return;
  const { fase } = est;
  const s = restam();
  const total = { vez: est.total, var: VAR_S, apresentacao: APRESENTACAO_S }[fase];
  const n = $(".pj-meio .lamp");
  texto(n, fase === "fim" ? "FIM" : total ? String(Math.ceil(s)) : "0");
  n.classList.toggle("blink", minhaVez() && s > 0 && s <= 5);
  $(".pj-relogio i").style.width = `${total ? Math.min(100, (100 * s) / total) : 0}%`;
  const conta = $(".lp-conta");
  if (conta) texto(conta, `${Math.ceil(s)} s`);
}
setInterval(relogio, 100);

/** The phone's keyboard over the page: the board shrinks and goes to the top, with the field and
 * the names under it. */
function teclado() {
  const lp = $(".lp", palco);
  if (!lp) return;
  const vv = window.visualViewport;
  const aberto = Boolean(vv && vv.height < 560 && $(".lp-r").contains(document.activeElement) && document.activeElement.tagName === "INPUT");
  if (lp.classList.contains("teclando") === aberto) return;
  lp.classList.toggle("teclando", aberto);
  document.body.classList.toggle("lp-teclando", aberto); // the chat's button would cover the names
  if (aberto) $(".lp-placar").scrollIntoView({ block: "start" });
}
window.visualViewport?.addEventListener("resize", teclado);
palco.addEventListener("focusin", teclado);

// ---- moves -----------------------------------------------------------------------------------------------
// a tap on a button or a name keeps the field's focus, and the phone's keyboard open
palco.addEventListener("mousedown", (e) => {
  // (.lp-recusa: the second tap of two, when the button is already gone)
  if (document.activeElement?.closest(".lp-r") && !e.target.closest("input, label") && e.target.closest("button, li[role=option], .lp-recusa")) e.preventDefault();
});
let ultimoToque = 0;
palco.addEventListener(
  "click",
  (e) => {
    if (tela !== "jogo" || !e.target.closest("button, li[role=option]")) return;
    // what was under the finger moved after the first tap: the second one is not for the new thing
    if (e.timeStamp - ultimoToque < 400) e.stopPropagation(), e.preventDefault();
    else ultimoToque = e.timeStamp;
  },
  true,
);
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
  if (tela === "trio" && b.dataset.idolo) {
    trio = b.dataset.estilo ? escalar(trio, b.dataset.idolo, b.dataset.estilo) : tocar(trio, IDOLO[b.dataset.idolo], minha);
    recado("");
    return desenharTrio();
  }
  const tipo = b.dataset.acao;
  if (!tipo) return;
  if (tipo === "pronto" && tela === "trio") return mandarTrio();
  if (tipo === "dica") return responder(b.dataset.id, b.dataset.nome);
  if (tipo === "nova") return sair();
  if (tipo === "outro") {
    por($(".lp-recusa"), "");
    // the same refusal would bring the VAR back: this `estado` has been read
    est.recusa = null;
    return campo.focus(), campo.select();
  }
  if (tipo === "ajuda") {
    if (b.classList.contains("gasto")) return;
    if (!minhaVez()) return recado("Os ídolos entram na sua vez.");
    recado("");
    return jogar("ajuda", { vez: est.vez, idolo: b.dataset.idolo });
  }
  if (tipo === "var") {
    const r = est.recusa;
    if (!clubeVar || !r) return;
    return jogar("var", { vez: est.vez, jogador: r.jogador.id, clube: clubeVar.id });
  }
  if (tipo === "avisar") return avisar(b);
  if (tipo === "var_voto") return jogar("var_voto", { vez: est.vez, aceita: Boolean(b.dataset.aceita) });
  jogar(tipo); // aceitar, recusar, pronto, revanche
});

/** Against the bot: the refusal is wrong. Outside `jogar`, so the next answer never waits for it. */
async function avisar(botao) {
  if (botao.getAttribute("aria-disabled") === "true") return;
  botao.setAttribute("aria-disabled", "true"); // `disabled` would take the focus from the field
  const dados_ = { vez: est.vez, jogador: est.recusa.jogador.id };
  let r = await acao("avisar", dados_);
  if (r.status === 429) {
    await new Promise((ok) => setTimeout(ok, 320));
    r = await acao("avisar", dados_);
  }
  if (r.status !== 204) botao.removeAttribute("aria-disabled"); // to try again
}

async function sair() {
  if (!eu?.espectador) await acao("sair");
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
  if (fase === "selecao") return assistindo() ? mostrar("arquibancada", htmlEntrePartidas("Escolha dos ídolos", "Cada um está escolhendo três ídolos. A partida começa já.")) : telaTrio();
  telaJogo();
}

let tentativas = 0;
const EVENTOS = {
  chat: (d) => chat.receber(d),
  recusado() {
    const plateia = eu?.espectador;
    esquecer();
    if (plateia) aviso("Pedido recusado", "Os jogadores preferiram jogar sem plateia desta vez.");
    else aviso("Pedido recusado", "Quem criou a sala não aceitou desta vez. Crie a sua sala e chame alguém.");
  },
  estado(d) {
    est = d;
    recebido = performance.now();
    tentativas = 0;
    const contraBot = d.jogadores?.some((j) => j.bot);
    tipoDaSala(contraBot ? "Partida contra o bot." : d.publica ? PUBLICA_TXT : PRIVADA_TXT);
    arquibancada.mostrar(d);
    chat.mostrar(!["pedido", "espectador_pedido"].includes(d.fase) && (!contraBot || Boolean(d.espectadores?.length)));
    render();
  },
};
const tipoDaSala = (t) => texto(document.getElementById("lp-tipo-sala"), t);

function conectar() {
  pararFonte();
  if (!est) mostrar("conectando", htmlQuadro({ papel: "status", titulo: "Conectando", modo: JOGO, placa: placaCodigo(SALA), cabeca: "Só um instante", corpo: "<p>Entrando na sala.</p>" }));
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  for (const [tipo, tratar] of Object.entries(EVENTOS)) fonte.addEventListener(tipo, (e) => tratar(JSON.parse(e.data)));
  fonte.onerror = () => {
    alerta("A conexão caiu. Reconectando…");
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

tipoDaSala(!SALA ? "Sala privada por padrão: só entra quem tem o link ou o código." : PUBLICA ? PUBLICA_TXT : PRIVADA_TXT);
if (!SALA) telaCriar();
else if (eu) conectar();
else if (QUER_ASSISTIR || raiz.dataset.cheia) telaAssistir();
else telaEntrar();
