// Mano a Mano: the live room (docs/features/mano-a-mano.md). The server owns the rules, the clock
// and the result; this page draws what each `estado` says and sends my choices. Every `estado`
// (on connecting and on every change) is the whole room, so a reload or a reconnect rebuilds the
// screen from it: the kick being chosen, the run-up already under way, the end. The 3D scene is
// mano-cena.js; the screens around it (create, join, waiting, the end) are drawn here. My token
// for the room stays in localStorage (`mano:<id>`).
import { criarCena, letreiroDoLance } from "/static/geral/mano-cena.js";
import { faixaBoa, faixaCavadinha } from "/static/geral/mano-faixa.js";
import { FESTA_MS } from "/static/geral/mano-festa.js";
import { estadioDaPartida, jeito, NOMES_ESTADIO, visual } from "/static/geral/mano-visual.js";
import { criarTorneio } from "/static/geral/mano-torneio.js";
import { criarEscolha, criarSelecao, htmlMeuTime, timeGuardado } from "/static/geral/selecao.js";

const raiz = document.getElementById("mano");
// The room's API and page: a match (/s/) or a tournament (/t/, docs/features/mano-torneio.md).
const API = raiz.dataset.api || "/api/jogos/mano";
const PAG = raiz.dataset.pagina || "s";
const TORNEIO = PAG === "t";
let SALA = raiz.dataset.sala;
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const linkDa = (id, pag = PAG) => `${PUBLICO}/jogos/mano/${pag}/${id}`;
const palco = document.getElementById("palco");
const palcoCena = document.getElementById("mn-palco");
const cenaEl = document.getElementById("mn-cena");
const sairBox = document.getElementById("mn-sair-box");
const $ = (s, el = document) => el.querySelector(s);
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const MODOS = { penaltis: "Pênaltis", faltas: "Faltas" };
const TIPOS = { privada: "Só com o link", publica: "Sala pública" };
const PUBLICA = !!raiz.dataset.publica; // this room is public: joining needs no approval
// Came to watch (the open rooms' "Assistir", docs/features/espectador.md): the stands' form.
const QUER_ASSISTIR = new URLSearchParams(location.search).has("assistir");
// Free kicks can be off on the server (MANO_FALTAS): then the form offers only penalties.
const MODOS_OFERTA = raiz.dataset.faltas ? MODOS : { penaltis: MODOS.penaltis };
const NIVEIS = { facil: "Fácil", medio: "Médio", dificil: "Difícil" };
// The Geral's six teams (geral/games/mano/times.py): each player wears one.
// The clubs with their crests (Team.logo), from the template: the selection's grid.
const TIMES = JSON.parse(document.getElementById("mn-times").textContent);
const APRESENTACAO_MS = 5000; // the match's presentation (games/sala_de_dois.py APRESENTACAO)
const ERROS = {
  "nickname must have 2 to 16 characters": "O apelido precisa ter de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não pode. Escolha outro.",
  "nickname already in the room": "Esse apelido já está na sala. Escolha outro.",
  "too many rooms, try later": "Muitas salas criadas daqui agora. Tente de novo daqui a pouco.",
  "unknown team": "Escolha o seu time.",
  "the tournament has begun": "O torneio já começou. Crie o seu e chame a turma.",
  "the tournament is full": "O torneio já tem 16 pessoas.",
};

// ---- my seat in the room -------------------------------------------------------------------
const chave = (id) => `mano:${id}`;
function ler(id) {
  try {
    return JSON.parse(localStorage.getItem(chave(id)));
  } catch {
    return null;
  }
}
function gravar(id, valor) {
  try {
    localStorage.setItem(chave(id), JSON.stringify(valor));
  } catch {
    /* private mode: this tab still plays, a reload asks for a nickname again */
  }
}
function esquecer() {
  chat.mostrar(false);
  try {
    localStorage.removeItem(chave(SALA));
  } catch {
    /* nothing kept */
  }
}
let eu = SALA ? ler(SALA) : null; // {jogador, token}
const chat = geralChat({ enviar: (texto) => acao("chat", { texto }), souEu: (id) => id === eu?.jogador });

async function postar(caminho, corpo) {
  try {
    const r = await fetch(`${API}${caminho}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    let dados = null;
    try {
      dados = await r.json();
    } catch {
      /* 204 */
    }
    return { status: r.status, dados };
  } catch {
    return { status: 0, dados: null };
  }
}
async function acao(tipo, dados = {}) {
  if (!eu) return 0;
  const { status } = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo, ...dados });
  if (status === 403 || status === 404) caiu();
  return status;
}

// ---- the room as the server last told it ------------------------------------------------------
let est = null; // the last `estado`
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
let tela = ""; // criar | entrar | espera | jogo | fim | aviso
let cena = null;

// The kick's identity: the match and how many kicks were taken before it.
const lanceDe = (e) => `${e.partida}:${e.serie[0].length + e.serie[1].length}`;
let montado = ""; // the kick the scene is set for (position, wall, camera)
let barreiraMontada = ""; // the wall the scene shows, as JSON
let pedido = ""; // `${lance}:${fase}` of the choice the scene is asking for
let cobrando = ""; // the kick being animated
let entregarLance = null; // resolves the animated kick's Promise with the real lance
let letreiroDe = ""; // the kick whose sign was put up without its animation

/** A server time (ISO) as this page's performance.now(), by the clocks of the last `estado`. */
const local = (iso, agoraIso = est.agora, base = recebido) => base + (Date.parse(iso) - Date.parse(agoraIso));
const restam = () => (est && est.prazo ? Math.max(0, (local(est.prazo) - performance.now()) / 1000) : 0);
const outro = () => (est ? est.jogadores[1 - est.voce] : null);
// In the stands (docs/features/espectador.md): the room with nothing secret, no role of mine.
const assistindo = () => Boolean(est?.espectador);
const papelDaCena = () => (assistindo() ? "espectador" : est.papel);
/** Who kicks this turn: his index in `jogadores`, or null between turns. */
function quemBate() {
  if (assistindo()) {
    const i = est.papeis?.indexOf("batedor") ?? -1;
    return i >= 0 ? i : null;
  }
  return est.papel === "batedor" ? est.voce : est.papel ? 1 - est.voce : null;
}
const nome = (i) => (est && est.jogadores[i] ? est.jogadores[i].apelido : "");

function garantirCena() {
  palcoCena.hidden = false;
  if (cena) return cena;
  cena = criarCena(cenaEl, { papel: papelDaCena() || "batedor", modo: est.modo });
  palcoCena.scrollIntoView({ block: "start", behavior: suave() });
  return cena;
}

// ---- screens before the match: create, join, waiting, notices ---------------------------------
function chips(nomeGrupo, opcoes, marcado) {
  return Object.entries(opcoes)
    .map(([valor, rotulo]) => `<button class="chip" type="button" data-${nomeGrupo}="${valor}" aria-pressed="${valor === marcado}">${rotulo}</button>`)
    .join("");
}
function escolherChip(grupo, aoEscolher = () => {}) {
  grupo.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    grupo.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", String(c === b)));
    aoEscolher();
  });
}
const marcado = (grupo, attr) => grupo.querySelector('[aria-pressed="true"]')?.dataset[attr];

// Join by the room's code instead of the link, like the Gartic (dev, 2026-11-26): a plain GET
// form, the server sends it to the room's page (/jogos/{jogo}/entrar).
function formCodigo(jogo) {
  return `<form class="ticket codigo-form" method="get" action="/jogos/${jogo}/entrar">
      <h2>Tem um código?</h2>
      <p>Te passaram o código da sala? Digite e entre.</p>
      <div class="link"><input name="codigo" maxlength="9" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="K7M2QX" aria-label="Código da sala"><button class="btn" type="submit">Entrar</button></div>
    </form>`;
}

// Selection first, the form after, never both on screen: the club is picked alone (`telaEscolha`),
// then the room's form shows it with the way back. Creating (every mode) and joining a tournament.
let meuTime = null;
const escolha = criarEscolha({ jogo: SALA ? "Mano a Mano · Torneio" : "Mano a Mano · Nova sala", times: TIMES, aoConfirmar: (slug) => ((meuTime = slug), SALA ? telaEntrar() : telaCriar()) });
const TIME = Object.fromEntries(TIMES.map((t) => [t.slug, t]));
function telaEscolha() {
  tela = "escolha";
  palcoCena.hidden = true;
  palco.innerHTML = `<div id="mn-escolha"></div>${SALA ? "" : `<div class="espera so">${formCodigo("mano")}</div>`}`;
  escolha.mostrar($("#mn-escolha"), meuTime || timeGuardado(TIMES));
}
function trocarTime(form) {
  form.querySelector('[data-sl="trocar-time"]').addEventListener("click", telaEscolha);
}

function telaCriar(erro = "") {
  if (!meuTime) return telaEscolha();
  tela = "criar";
  palcoCena.hidden = true;
  palco.innerHTML = `<div class="espera so">
    <form class="ticket" id="mn-criar">
      <h2>Nova sala</h2>
      ${htmlMeuTime(TIME[meuTime])}
      <p>Batedor contra goleiro. Jogue contra o bot ou mande o link para um amigo.</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" spellcheck="false" placeholder="Como a turma te chama"></label>
      <fieldset class="campo-f"${raiz.dataset.faltas ? "" : " hidden"}><legend>Modo</legend><div class="chips" id="mn-modo">${chips("modo", MODOS_OFERTA, "penaltis")}</div></fieldset>
      <fieldset class="campo-f"><legend>Jogar</legend><div class="chips" id="mn-contra">${chips("contra", { amigo: "Online", bot: "Contra o bot", ...(raiz.dataset.torneio ? { torneio: "Torneio" } : {}) }, "amigo")}</div></fieldset>
      <fieldset class="campo-f" id="mn-nivel-campo" hidden><legend>Dificuldade</legend><div class="chips" id="mn-nivel">${chips("nivel", NIVEIS, "medio")}</div></fieldset>
      <p class="fine" id="mn-torneio-nota" hidden>Torneio de 3 a 16 pessoas, mata-mata nos pênaltis. Vagas que sobram viram bots.</p>
      <fieldset class="campo-f" id="mn-tipo-campo"><legend>Quem entra</legend><div class="chips" id="mn-tipo">${chips("tipo", TIPOS, "privada")}</div>
        <p class="fine">Privada: só com o link ou o código, e você aprova quem entra. Pública: aparece nas salas abertas e qualquer um entra.</p></fieldset>
      <p class="pr-erro" role="alert"${erro ? "" : " hidden"}>${esc(erro)}</p>
      <button class="btn lamp-btn" type="submit">Criar sala</button>
      <p class="fine">Cinco cobranças para cada um, alternando quem bate. Quem começa batendo é sorteado.</p>
    </form>
    ${formCodigo("mano")}
  </div>`;
  const modo = $("#mn-modo");
  const contra = $("#mn-contra");
  escolherChip(modo);
  const tipo = $("#mn-tipo");
  escolherChip($("#mn-nivel"));
  escolherChip(contra, () => {
    const c = marcado(contra, "contra");
    $("#mn-tipo-campo").hidden = c === "bot";
    $("#mn-nivel-campo").hidden = c !== "bot";
    $("#mn-torneio-nota").hidden = c !== "torneio";
    $("#mn-criar [type=submit]").textContent = c === "torneio" ? "Criar torneio" : "Criar sala";
  });
  trocarTime($("#mn-criar"));
  escolherChip(tipo);
  $("#mn-criar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = e.target.querySelector("[type=submit]");
    botao.disabled = true;
    const c = marcado(contra, "contra");
    const publica = c !== "bot" && marcado(tipo, "tipo") === "publica";
    if (c === "torneio") {
      const id = await criarTorneioNovo(botao, { apelido: $("#mn-apelido").value.trim(), time: meuTime, publica });
      if (id) location.href = `/jogos/mano/t/${id}`;
      return;
    }
    const { status, dados } = await postar("/salas", {
      apelido: $("#mn-apelido").value.trim(),
      time: meuTime,
      modo: marcado(modo, "modo"),
      bot: c === "bot" ? marcado($("#mn-nivel"), "nivel") : null,
      publica,
    });
    if (status !== 201) {
      botao.disabled = false;
      const p = $(".pr-erro");
      p.textContent = ERROS[dados?.erro] || (status === 422 ? "Confira o apelido." : "Não deu para criar a sala. Tente de novo.");
      p.hidden = false;
      return;
    }
    SALA = dados.id;
    eu = { jogador: dados.jogador, token: dados.token };
    gravar(SALA, eu);
    raiz.dataset.sala = SALA;
    // the page is now the room's (no reload): no open rooms list, and the room's own kind
    document.querySelectorAll("[data-salas-abertas], .campeoes").forEach((el) => el.remove());
    $("#mn-tipo-sala").textContent = publica ? "Sala pública: aparece nas salas abertas e qualquer um entra." : "Sala privada: só entra quem tem o link ou o código, e o anfitrião aprova.";
    history.replaceState(null, "", `/jogos/mano/s/${SALA}`);
    conectar();
  });
}

function telaEntrar(erro = "") {
  if (TORNEIO && !meuTime) return telaEscolha();
  tela = "entrar";
  palcoCena.hidden = true;
  palco.innerHTML = `<div class="espera so">
    <form class="ticket" id="mn-entrar">
      <h2>${TORNEIO ? "Entrar no torneio" : "Entrar na sala"}</h2>
      ${TORNEIO ? htmlMeuTime(TIME[meuTime]) : ""}
      <p>${TORNEIO ? (PUBLICA ? "Torneio público do Mano a Mano: escolha um apelido e entre." : "Te chamaram para um torneio do Mano a Mano. Escolha um apelido e peça para entrar: o dono aceita.") : PUBLICA ? "Sala pública: escolha um apelido e entre. Os times vocês escolhem juntos, já na sala." : "Te chamaram para um Mano a Mano. Escolha um apelido e peça para entrar: quem criou a sala aceita."}</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" spellcheck="false" placeholder="Como a turma te chama"></label>
      <p class="pr-erro" role="alert"${erro ? "" : " hidden"}>${esc(erro)}</p>
      <button class="btn lamp-btn" type="submit">${PUBLICA ? "Entrar" : "Pedir para entrar"}</button>
    </form>
  </div>`;
  if (TORNEIO) trocarTime($("#mn-entrar"));
  $("#mn-entrar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = e.target.querySelector("[type=submit]");
    botao.disabled = true;
    const { status, dados } = await postar(`/salas/${SALA}/entrar`, { apelido: $("#mn-apelido").value.trim(), time: TORNEIO ? meuTime : timeGuardado(TIMES) });
    if (status === 200) {
      eu = { jogador: dados.jogador, token: dados.token };
      gravar(SALA, eu);
      return conectar();
    }
    if (status === 409 && !PUBLICA && dados?.erro === "someone is already asking") {
      botao.disabled = false;
      const p = $(".pr-erro");
      p.textContent = "Alguém já pediu para entrar nesta sala. Espere um pouco e tente de novo.";
      p.hidden = false;
      return;
    }
    if (status === 409) return TORNEIO ? aviso("O torneio já começou", ERROS[dados?.erro] || "Não dá mais para entrar neste torneio.") : telaAssistir("A sala já tem dois jogadores. Dá para assistir da arquibancada.");
    if (status === 404) return aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
    botao.disabled = false;
    const p = $(".pr-erro");
    p.textContent = ERROS[dados?.erro] || "Não deu para entrar. Tente de novo.";
    p.hidden = false;
  });
}

// The stands (docs/features/espectador.md): a nickname, and a private room's link is enough;
// a public room asks the players.
function telaAssistir(nota = "") {
  tela = "assistir";
  palcoCena.hidden = true;
  palco.innerHTML = palco.__html = `<div class="espera so">
    <form class="ticket" id="mn-assistir">
      <h2>Assistir da arquibancada</h2>
      <p>${nota ? `${esc(nota)} ` : ""}${PUBLICA ? "Escolha um apelido e peça um lugar: um dos jogadores deixa." : "Escolha um apelido e sente atrás do gol."} Dá para falar no chat.</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" spellcheck="false" placeholder="Como a turma te chama"></label>
      <p class="pr-erro" role="alert" hidden></p>
      <button class="btn lamp-btn" type="submit">${PUBLICA ? "Pedir para assistir" : "Assistir"}</button>
    </form>
  </div>`;
  $("#mn-assistir").addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = e.target.querySelector("[type=submit]");
    botao.disabled = true;
    const { status, dados } = await postar(`/salas/${SALA}/assistir`, { apelido: $("#mn-apelido").value.trim() });
    if (status === 200) {
      eu = { jogador: dados.espectador, token: dados.token, espectador: true };
      gravar(SALA, eu);
      return conectar();
    }
    if (status === 404) return aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
    if (dados?.erro === "too many spectators") return aviso("Arquibancada lotada", "Já tem 20 pessoas assistindo essa partida.");
    botao.disabled = false;
    const p = $(".pr-erro");
    p.textContent = ERROS[dados?.erro] || (dados?.erro === "room is over" ? "A partida já acabou." : "Não deu para entrar. Tente de novo.");
    p.hidden = false;
  });
}
// Asked to watch a public room: waiting for one of the players.
function telaPedidoEspectador() {
  tela = "pedido";
  palcoCena.hidden = true;
  const html = `<div class="espera so"><div class="ticket mn-espera" role="status">
    <h2>Pedido enviado</h2>
    <p>Você pediu para assistir. Quando um dos jogadores deixar, você senta na arquibancada.</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>
  </div></div>`;
  if (palco.__html !== html) palco.innerHTML = palco.__html = html;
}
// The stands between matches: the players are picking teams, or waiting for the second one.
function telaArquibancada(titulo, texto) {
  tela = "arquibancada";
  palcoCena.hidden = true;
  sairBox.hidden = false;
  const html = `<div class="espera so"><div class="ticket mn-espera" role="status"><h2>${esc(titulo)}</h2><p>${esc(texto)}</p></div></div>`;
  if (palco.__html !== html) palco.innerHTML = palco.__html = html;
}

// The players' side of the stands: who asks to watch (a public room) and how many watch.
const arquibancada = document.createElement("div");
arquibancada.className = "mn-arquibancada";
palco.after(arquibancada);
function caixaEspectadores() {
  const lista = est?.espectadores || [];
  const vendo = lista.filter((e) => !e.pendente).length;
  const pedidos = assistindo() ? [] : lista.filter((e) => e.pendente);
  const html =
    (vendo ? `<p class="fine">${vendo === 1 ? "1 pessoa" : `${vendo} pessoas`} na arquibancada</p>` : "") +
    pedidos
      .map(
        (e) => `<div class="mn-pedido" role="group" aria-label="Pedido para assistir"><p><b>${esc(e.apelido)}</b> quer assistir.</p>
        <div class="acoes"><button class="btn lamp-btn" type="button" data-esp="${e.id}" data-resposta="aceitar_espectador">Deixar</button><button class="btn secondary" type="button" data-esp="${e.id}" data-resposta="recusar_espectador">Não</button></div></div>`,
      )
      .join("");
  if (arquibancada.__html !== html) arquibancada.innerHTML = arquibancada.__html = html;
}
arquibancada.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-resposta]");
  if (!b) return;
  b.disabled = true;
  await acao(b.dataset.resposta, { espectador: Number(b.dataset.esp) });
});

function aviso(titulo, texto) {
  tela = "aviso";
  pararFonte();
  if (cena) {
    cena.destruir();
    cena = null;
  }
  palcoCena.hidden = true;
  sairBox.hidden = true;
  torneio?.esconder();
  palco.innerHTML = `<div class="espera so"><div class="ticket" role="alert"><h2>${esc(titulo)}</h2><p>${esc(texto)}</p>
    <div class="acoes"><a class="btn lamp-btn" href="/jogos/mano">Nova sala</a></div></div></div>`;
}

function telaEspera() {
  tela = "espera";
  palcoCena.hidden = true;
  const link = linkDa(SALA);
  const zap = `https://wa.me/?text=${encodeURIComponent(`Bora um Mano a Mano na Geral? ${MODOS[est.modo]}, eu contra você: ${link}`)}`;
  const html = `<div class="espera so"><div class="ticket mn-espera">
    <h2>Esperando o adversário</h2>
    <p>${MODOS[est.modo]}. Mande o link, ou passe o código: quando a outra pessoa entrar, vocês escolhem os times e a partida começa.</p>
    <p class="codigo-sala">Código <strong>${esc(SALA.toUpperCase())}</strong></p>
    <div class="link"><code>${esc(link)}</code></div>
    <div class="acoes"><button class="btn lamp-btn" type="button" id="mn-copiar">Copiar link</button><a class="btn secondary" href="${zap}" target="_blank" rel="noopener">Mandar no Zap</a></div>
    ${caixaPedido()}
    <p class="fine">${est.publica ? "Sala pública: aparece nas salas abertas e qualquer um entra." : "Só entra quem tem o link ou o código, e você aprova."} A sala fecha se ficar 10 minutos sem ninguém.</p>
  </div></div>`;
  if (palco.__html === html) return;
  palco.innerHTML = palco.__html = html;
  $("#mn-pedido")?.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-resposta]");
    if (!b) return;
    const botoes = e.currentTarget.querySelectorAll("button");
    botoes.forEach((x) => (x.disabled = true));
    if ((await acao(b.dataset.resposta)) !== 204) botoes.forEach((x) => (x.disabled = false));
  });
  $("#mn-copiar").addEventListener("click", async (e) => {
    try {
      await navigator.clipboard.writeText(link);
      e.target.textContent = "Copiado";
    } catch {
      /* the link is on screen */
    }
  });
}

// Private room: who asked to join, for the host to answer (one at a time: there is one seat).
function caixaPedido() {
  const p = est.pedido;
  if (!p) return "";
  return `<div class="mn-pedido" id="mn-pedido" role="group" aria-label="Pedido para entrar">
      <p><b>${esc(p.apelido)}</b> pede para entrar.</p>
      <div class="acoes"><button class="btn lamp-btn" type="button" data-resposta="aceitar">Aceitar</button><button class="btn secondary" type="button" data-resposta="recusar">Recusar</button></div>
    </div>`;
}
// Asked to join a private room: waiting for the host's answer.
function telaPedido() {
  tela = "pedido";
  palcoCena.hidden = true;
  const html = `<div class="espera so"><div class="ticket mn-espera" role="status">
    <h2>Pedido enviado</h2>
    <p>Você pediu para entrar como <b>${esc(est.apelido)}</b>. Agora é com <b>${esc(est.anfitriao)}</b>: ${TORNEIO ? "quando aceitar, você entra na lista do torneio." : "quando aceitar, vocês escolhem os times aqui."}</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>
  </div></div>`;
  if (palco.__html !== html) palco.innerHTML = palco.__html = html;
}

// The page scrolls itself to the scene and the rematch: a jump, for who asked for less motion.
const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

// ---- the match ---------------------------------------------------------------------------------
function faixaStrip() {
  if (assistindo()) return `<div class="mn-strip board"><span class="lamp">Arquibancada · ${MODOS[est.modo]}</span><span class="lamp mn-contra">${esc(nome(0))} × ${esc(nome(1))}</span></div>`;
  const voce = est.papel === "batedor" ? "Você bate" : est.papel === "goleiro" ? "Você defende" : "";
  const o = outro();
  const linhas = [];
  if (o && o.saiu) linhas.push(`${esc(o.apelido)} saiu da sala.`);
  else if (o && !o.presente) linhas.push(`${esc(o.apelido)} caiu. Se não voltar em 30 segundos, perde por W.O.`);
  return `<div class="mn-strip board"><span class="lamp">${MODOS[est.modo]} · ${voce}</span><span class="lamp mn-contra">contra ${esc(o ? o.apelido : "")}${o?.time_nome ? ` (${esc(o.time_nome)})` : ""}</span></div>${linhas.map((l) => `<p class="mn-alerta">${l}</p>`).join("")}`;
}

function placar() {
  cena.placar({
    nomes: est.jogadores.map((j) => (j.time_nome ? { time: j.time_nome, apelido: j.apelido } : j.apelido)),
    series: est.serie.map((s) => s.map((g) => (g ? "g" : "e"))),
    gols: est.placar,
  });
}

/**
 * The match's stadium (mano-visual.js), the same in both browsers: its shape, sky and crowd,
 * and behind the goal the home fans of one of the two clubs, with their banners.
 */
function estadio(partida) {
  const e = estadioDaPartida(`${SALA}:${partida}`, est.jogadores.map((j) => j.time));
  const dono = est.jogadores.find((j) => j.time === e.dono);
  return { ...e, faixas: dono?.time_nome ? [dono.time_nome.toUpperCase(), "GERAL", "MANO A MANO"] : ["GERAL"] };
}

/**
 * Each player in his team's kit for his role in the kick `k` (the scene skips an unchanged one).
 * The kicker looks like a different player each kick and the keeper is always the same one of
 * his team: both derived from the room and the kick, so both browsers show the same men.
 */
function vestir(k) {
  const ib = quemBate();
  if (ib === null || !est.jogadores[ib] || !est.jogadores[1 - ib]) return;
  const [b, g] = [est.jogadores[ib], est.jogadores[1 - ib]];
  const [partida, n] = k.split(":");
  const vaga = est.jogadores.indexOf(g);
  cena.estadio(estadio(partida));
  cena.vestir({
    batedor: { time: b.time, uniforme: b.uniforme, visual: visual(`${SALA}:${partida}`, Number(n)) },
    // the keeper's look is his for the match; how he waits changes with the kick
    goleiro: { time: g.time, uniforme: g.uniforme, visual: { ...visual(`${SALA}:goleiro:${vaga}:${g.time}`, 0, "goleiro"), jeito: jeito(`${SALA}:${partida}`, Number(n), "goleiro") } },
  });
}

/** Sets the scene for the kick `k`: the spot (and the wall, when it is known) and my camera. */
function montar(k) {
  const falta = est.modo === "faltas";
  const barreira = falta ? JSON.stringify(est.barreira) : "";
  vestir(k);
  if (montado === k && barreiraMontada === barreira && cena.papel === papelDaCena()) return;
  if (montado !== k) cena.reiniciar();
  cena.trocarPapel(papelDaCena());
  if (falta) cena.posicionarFalta({ nome: est.posicao?.nome ?? "meia_lua", barreira: est.barreira });
  else if (cena.modo !== "penaltis" || montado !== k) cena.trocarModo("penaltis");
  montado = k;
  barreiraMontada = barreira;
}

/** Sends a choice; refused for a reason other than "too late", the scene asks again. */
async function enviar(k, fase, tipo, dados) {
  let status = await acao(tipo, dados);
  for (let i = 0; status === 429 && i < 3; i++) {
    // one action every 0.3 s: the wall and the dive can come faster than that
    await new Promise((r) => setTimeout(r, 350));
    if (pedido !== `${k}:${fase}`) return;
    status = await acao(tipo, dados);
  }
  if ([204, 409, 403, 404].includes(status)) return;
  setTimeout(() => {
    if (pedido === `${k}:${fase}`) {
      pedido = "";
      render();
    }
  }, 400);
}

async function pedirBarreira(k) {
  pedido = `${k}:barreira`;
  const v = await cena.pedirBarreira({ segundos: restam() });
  if (v && pedido === `${k}:barreira`) enviar(k, "barreira", "barreira", { n: v.n, x: Math.round(v.x) });
}

async function pedirEscolha(k) {
  pedido = `${k}:escolha`;
  const falta = est.modo === "faltas";
  if (est.papel === "batedor") {
    const v = await cena.pedirChute({ falta, faixa: (alvo) => faixaBoa(alvo, falta), faixaCavadinha, segundos: restam() });
    if (v && pedido === `${k}:escolha`) enviar(k, "escolha", "chute", v);
  } else {
    const v = await cena.pedirDefesa({ segundos: restam() });
    if (v && pedido === `${k}:escolha`) enviar(k, "escolha", "defesa", v);
  }
}

/** The run-up to `chute_em` (server clock) and the flight once the server sends the lance. */
function rodarCobranca(k, chuteEmIso, agoraIso, base) {
  cobrando = k;
  pedido = "";
  entregarLance = null; // a kick that never got its lance: reiniciar() below stops it
  const lance = new Promise((resolve, reject) => {
    entregarLance = (l) => {
      entregarLance = null;
      if (l) resolve(l);
      else reject(new Error("kick ended without a lance"));
    };
  });
  lance.catch(() => {}); // the scene logs and stops on a lost lance
  cena.reiniciar(); // closes a choice still on screen: the server already decided it
  montado = "";
  montar(k);
  cena.dica("");
  cena.cobrar({ chute_em: local(chuteEmIso, agoraIso, base), lance });
}

function telaJogo() {
  const deRevanche = tela === "fim" || tela === "selecao" || tela === "torneio"; // the rematch began: back up to the scene
  if (tela !== "jogo") {
    tela = "jogo";
    palco.innerHTML = palco.__html = "";
  }
  garantirCena();
  if (deRevanche) palcoCena.scrollIntoView({ block: "start", behavior: suave() });
  sairBox.hidden = false;
  const strip = faixaStrip();
  if (palco.__html !== strip) palco.innerHTML = palco.__html = strip;
  placar();
  const fase = est.fase;
  if (fase === "resultado") {
    // The celebration ends before the next kick begins (mano-camera.js).
    cena.proximaEm(est.prazo ? local(est.prazo) : null);
    // The kick just taken: its lance, if the event was lost (a reconnect, a background tab);
    // after a reload, or a reconnect that missed the whole kick, at least the sign, with the
    // ball on its spot (a free kick's, not the penalty mark).
    if (entregarLance && est.ultimo && cobrando === anterior()) entregarLance(est.ultimo);
    else if (cobrando !== anterior() && est.ultimo && letreiroDe !== anterior()) {
      entregarLance = null; // a kick still waiting is an older one: its lance is not this
      letreiroDe = anterior();
      montar(anterior());
      cena.letreiro(letreiroDoLance(est.ultimo));
    }
    return;
  }
  const k = lanceDe(est);
  if (fase === "apresentacao") {
    // the match's presentation, both browsers at once: the first kick's scene set, the camera
    // flying round the stadium down onto it, who plays whom on the board
    montar(k);
    cena.estadio(estadio(est.partida));
    const ate = local(est.prazo);
    cena.apresentar({ inicio: ate - APRESENTACAO_MS, ate, estadio: NOMES_ESTADIO[estadio(est.partida).forma], lados: est.jogadores.map((j) => ({ escudo: TIME[j.time]?.escudo, nome: j.time_nome || j.apelido, apelido: j.time_nome ? j.apelido : "" })) });
    return;
  }
  if (fase === "corrida" || fase === "voo") {
    if (cobrando !== k) rodarCobranca(k, est.chute_em, est.agora, recebido);
    return;
  }
  montar(k);
  if (assistindo()) {
    const ib = quemBate();
    if (ib !== null) cena.dica(fase === "barreira" ? `${nome(1 - ib)} arma a barreira` : `${nome(ib)} na bola, ${nome(1 - ib)} no gol`);
    return;
  }
  if (fase === "barreira") {
    if (est.papel === "goleiro") {
      if (pedido !== `${k}:barreira`) pedirBarreira(k);
    } else cena.dica(`${nome(1 - est.voce)} arma a barreira`);
    return;
  }
  if (fase === "escolha") {
    if (!est.travou.voce) {
      if (pedido !== `${k}:escolha`) pedirEscolha(k);
    } else cena.dica(est.papel === "batedor" ? "Esperando o goleiro escolher" : "Esperando o batedor escolher");
  }
  const o = outro();
  if (o && (o.saiu || !o.presente)) cena.dica(o.saiu ? `${o.apelido} saiu da sala` : `${o.apelido} caiu · 30 s pra voltar`);
}
// The kick before the current count: what `resultado` is showing.
const anterior = () => `${est.partida}:${est.serie[0].length + est.serie[1].length - 1}`;

// ---- the end: súmula and rematch ------------------------------------------------------------
let sumulaCarregada = "";
let festejando = false;
async function telaFim() {
  const primeira = tela !== "fim";
  tela = "fim";
  sairBox.hidden = true;
  entregarLance = null; // a W.O. mid-kick: the kick is stopped below, not failed
  if (cena) {
    if (primeira) {
      // a W.O. can end the match mid-kick: its sign must not land over the final one
      cena.reiniciar();
      montado = "";
      cobrando = "";
      cena.dica("");
      // The winners lift the cup, in both browsers (dev, 2026-11-26); a W.O. wins even when
      // behind on the score.
      const venceu = est.vencedor;
      const campeao = venceu === null ? null : est.jogadores[venceu];
      if (TORNEIO && !naFinal()) cena.letreiro(venceu === est.voce ? "CLASSIFICADO" : "ELIMINADO");
      else if (campeao)
        cena.festejar({
          time: campeao.time,
          uniforme: campeao.uniforme,
          nome: campeao.time_nome || campeao.apelido,
          semente: `${SALA}:${est.partida}`,
          goleiro: `${SALA}:goleiro:${venceu}:${campeao.time}`,
        });
      else cena.letreiro("FIM DE JOGO");
      festejando = Boolean(campeao);
    }
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }
  if (TORNEIO) {
    // no rematch in a tournament: the bracket (with this match's súmula) under the scene
    palco.innerHTML = palco.__html = "";
    return;
  }
  if (sumulaCarregada !== est.sumula) {
    sumulaCarregada = est.sumula;
    palco.innerHTML = palco.__html = `<div class="mn-revanche" id="mn-revanche"></div><div class="mn-sumula-viva"><p class="fine">Carregando a súmula…</p></div>`;
    try {
      const r = await fetch(`/jogos/mano/s/${est.sumula}`, { cache: "no-store" });
      const doc = new DOMParser().parseFromString(await r.text(), "text/html");
      const s = doc.getElementById("mn-sumula");
      if (s) $(".mn-sumula-viva").innerHTML = s.innerHTML;
      for (const nova of palco.querySelectorAll('a[href="/jogos/mano"]')) nova.addEventListener("click", irParaNovaSala);
      for (const botao of palco.querySelectorAll("[data-copiar]")) {
        botao.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(botao.dataset.copiar);
            botao.textContent = "Copiado";
          } catch {
            /* the link is on screen */
          }
        });
      }
    } catch {
      $(".mn-sumula-viva").innerHTML = `<p class="fine">A súmula fica em <a href="/jogos/mano/s/${esc(est.sumula)}">${esc(linkDa(est.sumula))}</a>.</p>`;
    }
    // down to the rematch once the celebration has played
    setTimeout(() => $("#mn-revanche")?.scrollIntoView({ block: "start", behavior: suave() }), festejando ? FESTA_MS + 300 : 2200);
  }
  revanche();
}

function revanche() {
  const box = $("#mn-revanche");
  if (!box || !est) return;
  const o = outro();
  let html;
  if (assistindo()) html = `<span class="lamp">Arquibancada · fim de jogo</span>`;
  else if (o && o.saiu) html = `<span class="lamp">${esc(o.apelido)} saiu da sala</span>`;
  else if (est.revanche.voce) html = `<span class="lamp">Esperando ${esc(o.apelido)} topar a revanche</span>`;
  else {
    const chamada = est.revanche.outro && !o.bot ? `${esc(o.apelido)} quer revanche!` : "Mais uma?";
    html = `<span class="lamp">${chamada}</span><button class="btn lamp-btn" type="button" id="mn-de-novo">Revanche</button>`;
  }
  html = `<div class="mn-strip board">${html}</div>`;
  if (box.__html === html) return;
  box.innerHTML = box.__html = html;
  $("#mn-de-novo")?.addEventListener("click", (e) => {
    e.target.disabled = true;
    acao("revanche");
  });
}
// Leaving for a new room: this one closes for me (the other sees that I left).
async function irParaNovaSala(e) {
  e.preventDefault();
  if (!eu?.espectador) await acao("sair");
  esquecer();
  location.href = "/jogos/mano";
}

// ---- the team selection (selecao.js): both in the room, before each match --------------------
const selecao = criarSelecao({ el: palco, jogo: "Mano a Mano", sala: () => SALA, times: TIMES, acao, restam });
function telaSelecao() {
  if (assistindo()) return telaArquibancada("Escolha dos times", "Os jogadores estão escolhendo os times e os uniformes. A partida começa já.");
  const primeira = tela !== "selecao";
  tela = "selecao";
  palcoCena.hidden = true;
  sairBox.hidden = false;
  selecao.mostrar(est);
  if (primeira) palco.scrollIntoView({ block: "start", behavior: suave() });
}

// ---- the tournament (mano-torneio.js): sign-ups, the bracket, the champion -------------------
const torneio = TORNEIO
  ? criarTorneio({ el: document.getElementById("mn-torneio"), sala: SALA, eu: () => eu?.jogador, link: linkDa(SALA), times: TIMES, acao, aoNovo: novoTorneio })
  : null;
/** My match in the bracket is the final. */
function naFinal() {
  const meus = (est.torneio?.jogos || []).filter((j) => j.a?.jogador === eu?.jogador || j.b?.jogador === eu?.jogador);
  return meus[meus.length - 1]?.fase === "final";
}
function telaTorneio() {
  if (tela !== "torneio" && cena) {
    cena.destruir(); // out of the matches for now: the next one builds its own
    cena = null;
  }
  tela = "torneio";
  palcoCena.hidden = true;
  sairBox.hidden = false;
  if (palco.__html !== "") palco.innerHTML = palco.__html = "";
}
function mostrarTorneio() {
  if (!torneio || !est?.torneio) return;
  const modo = est.fase === "torneio" ? "cheio" : est.fase === "fim" ? "fim" : "dobra";
  torneio.mostrar(est, modo);
}
const ERROS_TORNEIO = { 422: "Confira o apelido.", 429: "Muitos torneios criados daqui agora. Tente de novo daqui a pouco." };
async function criarTorneioNovo(botao, corpo) {
  const caminho = TORNEIO ? "/salas" : "/torneios/salas"; // from /jogos/mano: the tournament's API
  const { status, dados } = await postar(caminho, corpo);
  if (status !== 201) {
    botao.disabled = false;
    const p = $(".pr-erro");
    if (p) {
      p.textContent = ERROS[dados?.erro] || ERROS_TORNEIO[status] || "Não deu para criar o torneio. Tente de novo.";
      p.hidden = false;
    }
    return null;
  }
  gravar(dados.id, { jogador: dados.jogador, token: dados.token });
  return dados.id;
}
// The owner's "Novo torneio": another one, with the same nickname and team; the others get a
// button to it (`novo_torneio`).
async function novoTorneio(botao) {
  const eu_ = [...est.torneio.inscritos, ...est.torneio.jogos.flatMap((j) => [j.a, j.b])].find((l) => l?.jogador === eu.jogador);
  if (!eu_) return;
  botao.disabled = true;
  const id = await criarTorneioNovo(botao, { apelido: eu_.apelido, time: eu_.time, publica: !!est.publica });
  if (!id) return;
  await acao("novo", { id });
  location.href = `/jogos/mano/t/${id}`;
}

// ---- events --------------------------------------------------------------------------------
function render() {
  if (!est) return;
  mostrarTorneio();
  if (est.fase === "torneio") return telaTorneio();
  if (est.fase !== "selecao") selecao.esconder();
  if (est.fase === "selecao") return telaSelecao();
  if (est.fase === "pedido") return telaPedido();
  if (est.fase === "espectador_pedido") return telaPedidoEspectador();
  if (est.fase === "fim") return telaFim();
  if (est.jogadores.length < 2 || est.fase === "espera") return assistindo() ? telaArquibancada("Esperando o adversário", "A partida começa quando o segundo jogador entrar.") : telaEspera();
  sumulaCarregada = "";
  telaJogo();
}

function receber(tipo, d) {
  if (tipo === "chat") return chat.receber(d);
  if (tipo === "estado") {
    est = d;
    if (est.jogadores?.[1 - est.voce]?.bot) $("#mn-tipo-sala").textContent = "Partida contra o bot."; // not "private"
    recebido = performance.now();
    tentativas = 0;
    caixaEspectadores();
    if (assistindo()) chat.mostrar(est.fase !== "espectador_pedido"); // talks once let in
    return render();
  }
  if (tipo === "recusado") {
    esquecer();
    if (eu?.espectador) return aviso("Pedido recusado", "Os jogadores preferiram jogar sem plateia desta vez.");
    return aviso("Pedido recusado", "Quem criou a sala não aceitou desta vez. Sem problema: crie a sua sala e chame alguém.");
  }
  if (tipo === "chave") {
    if (!est) return;
    est.torneio = d;
    document.dispatchEvent(new CustomEvent("mano:chave", { detail: d }));
    return mostrarTorneio();
  }
  if (tipo === "novo_torneio") return torneio?.novo(d.id);
  if (!est || !cena) return;
  if (tipo === "cobranca_inicio") {
    const k = lanceDe(est);
    if (cobrando !== k) rodarCobranca(k, d.chute_em, d.agora, performance.now());
    return;
  }
  if (tipo === "cobranca") {
    entregarLance?.(d.lance);
  }
}

const EVENTOS = ["chat", "estado", "cobranca_inicio", "cobranca", "fim", "recusado", "chave", "novo_torneio"];
function conectar() {
  pararFonte();
  chat.mostrar(true);
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  for (const t of EVENTOS) {
    fonte.addEventListener(t, (e) => {
      try {
        receber(t, JSON.parse(e.data));
      } catch (erro) {
        console.error("mano:", t, erro);
      }
    });
  }
  fonte.onerror = () => {
    if (fonte && fonte.readyState === EventSource.CLOSED) caiu();
  };
}
function pararFonte() {
  if (fonte) {
    fonte.close();
    fonte = null;
  }
}

// The events stream gave up (the browser retries by itself only on a dropped connection): the
// room is gone or over, my seat is gone, or something in the way failed (a proxy's 502).
let checando = false;
let tentativas = 0;
function reconectar() {
  const espera = Math.min(30000, 1000 * 2 ** tentativas);
  tentativas++;
  cena?.dica("Reconectando…"); // the next `estado` puts the game's own hint back
  setTimeout(() => {
    checando = false;
    if (tela !== "aviso") conectar();
  }, espera);
}
// A cheap authenticated call with no effect: an empty dive is refused (409 or 422) while my
// token is good, 403 when it is gone, 404 with the room.
async function meuToken() {
  // (the stands only talk: an empty message is refused the same way)
  const corpo = eu.espectador ? { tipo: "chat", texto: "" } : { tipo: "defesa", lado: "" };
  const { status } = await postar(`/salas/${SALA}/acao`, { token: eu.token, ...corpo });
  return status;
}
async function caiu() {
  if (checando || tela === "aviso") return;
  checando = true;
  pararFonte();
  try {
    const r = await fetch(`/jogos/mano/${PAG}/${SALA}`, { cache: "no-store" });
    const html = await r.text();
    if (r.status === 404) {
      esquecer();
      aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
    } else if (html.includes('id="mn-sumula"')) {
      esquecer();
      location.reload();
    } else if (r.ok && (await meuToken()) === 403) {
      const eraEspectador = eu?.espectador;
      esquecer();
      eu = null;
      est = null;
      if (eraEspectador) telaAssistir("Seu lugar na arquibancada caiu.");
      else telaEntrar("Seu lugar na sala caiu. Entre de novo com um apelido.");
    } else return reconectar();
  } catch {
    return reconectar();
  }
  checando = false;
}

document.getElementById("mn-sair").addEventListener("click", async (e) => {
  const emJogo = est && !assistindo() && !["espera", "fim", "torneio"].includes(est.fase);
  if (emJogo && !geral.confirmado(e.currentTarget, "Sair é W.O. Toque de novo")) return;
  if (!eu?.espectador) await acao("sair");
  esquecer();
  location.href = "/jogos/mano";
});

if (TORNEIO) {
  $("#mn-tipo-sala").textContent = PUBLICA ? "Torneio público: aparece nas salas abertas e qualquer um entra." : "Torneio privado: só entra quem tem o link ou o código, e o dono aprova.";
  $("#mn-sair").textContent = "Sair do torneio";
}
if (!SALA) telaEscolha();
else if (!eu && !TORNEIO && (QUER_ASSISTIR || raiz.dataset.cheia)) telaAssistir();
else if (!eu && raiz.dataset.cheia && TORNEIO) aviso("O torneio já começou", "Não dá mais para entrar neste torneio. Crie o seu e chame a turma.");
else if (!eu) telaEntrar();
else conectar();
