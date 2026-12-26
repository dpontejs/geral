// Figurinha: the page. Every screen is drawn from the server's `estado` (geral/games/figurinha/
// sala.py foto): create, join, waiting, the shop, the round's results and the end. The server
// decides everything; the page only shows it and sends the moves (docs/features/figurinha.md).
import { cartaHtml, depoisDaQueda, dicaDaLoja, entrosaCom, esc, inicioDosLances, lancesNaTela, narracao, placarAntes, nomeCurto, resultadoAberto, selos, seletorDoFoco, vagasEntrosadas } from "/static/geral/figurinha-ui.js";
import { gerador, roteiro } from "/static/geral/roteiro-lance.js";
import { criarEscolha, htmlCodigo, htmlQuadro, passo, placaCodigo, placaTime, timeGuardado, TROCAR } from "/static/geral/escolha.js";
import { camisaGuardada, guardarCamisa, htmlCamisas, minhasCamisas, pedirColecao, rolarCamisas } from "/static/geral/camisas.js";
import { criarCarga } from "/static/geral/carga-3d.js";

// The 3D, in after the first screen (carga-3d.js); used only from the first `estado` on.
let criarCena, corDoClube, retrato;
const { carregar: carregar3d, antesDeEnviar } = criarCarga(() =>
  Promise.all([import("/static/geral/figurinha-cena.js"), import("/static/geral/retrato-3d.js")]).then(([c, r]) => {
    ({ criarCena } = c);
    ({ corDoClube, retrato } = r);
  }),
);

const raiz = document.getElementById("figurinha");
const API = "/api/jogos/figurinha";
let SALA = raiz.dataset.sala;
const PUBLICA = !!raiz.dataset.publica;
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const palco = document.getElementById("palco");
const telaToda = document.getElementById("fg-tela"); // what goes fullscreen: outlives the redraws, and holds the chat
const CLUBES = JSON.parse(document.getElementById("fg-clubes").textContent);
const TIMES = JSON.parse(document.getElementById("fg-times").textContent); // the club selection
const TIME = Object.fromEntries(TIMES.map((t) => [t.slug, t]));
const $ = (s, el = document) => el.querySelector(s);
const NUMERO = { GOL: 1, ZAG: 4, LAT: 2, MEI: 8, ATA: 9 }; // the portrait's shirt number by position
const VIDAS = 3; // torneio.py VIDAS
const MAX_JOGADORES = 8; // sala.py MAX_JOGADORES
const ERROS = {
  "sem moedas": "Sem moedas para isso.",
  "sem vaga: venda uma figurinha antes": "Sem vaga: venda uma figurinha antes.",
  "eliminated": "Você foi eliminado: agora é só torcer.",
  "waiting for a second player": "Espere mais alguém entrar.",
  "nickname belongs to an account": "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.",
  "nickname already in the room": "Esse apelido já está na sala.",
  "nickname must have 2 to 16 characters": "O apelido tem de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não vale.",
  "the game already started": "Essa sala já começou. Crie outra!",
  "room is full": "A sala está cheia.",
  "room not found": "Essa sala já fechou. Crie outra!",
  "too many rooms, try later": "Muitas salas criadas daqui agora. Tente de novo daqui a pouco.",
  "offline": "Sem conexão. Tente de novo.",
};

// ---- who I am in this room (the token survives a reload) ---------------------------------------
const chave = (id) => `figurinha:${id}`;
function ler(id) {
  try {
    return JSON.parse(localStorage.getItem(chave(id)) || "null");
  } catch {
    return null;
  }
}
function gravar(id, valor) {
  try {
    localStorage.setItem(chave(id), JSON.stringify(valor));
  } catch {
    // private mode: this tab still plays (the page never reloads to find its token)
  }
}
function esquecer() {
  try {
    localStorage.removeItem(chave(SALA));
  } catch {
    // nothing kept
  }
}
let eu = SALA ? ler(SALA) : null;
const chat = geralChat({ enviar: (texto) => acao("chat", { texto }), souEu: (id) => id === eu?.jogador });

// ---- server ------------------------------------------------------------------------------------
async function postar(caminho, corpo) {
  try {
    const r = await fetch(`${API}${caminho}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    const json = r.status === 204 ? null : await r.json().catch(() => null);
    return { ok: r.ok, status: r.status, json };
  } catch {
    return { ok: false, status: 0, json: { erro: "offline" } };
  }
}
let aviso = "";
async function acao(tipo, dados = {}) {
  const r = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo, ...dados });
  if (!r.ok && r.status !== 429) {
    const erro = r.json?.erro ?? "";
    aviso = ERROS[erro] ?? (r.status === 409 ? "Agora não dá: a rodada mudou." : "Não deu certo. Tente de novo.");
    desenhar();
  }
  return r;
}

let est = null;
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
let sel = null; // the slot picked on the pitch or the bench: ["time" | "banco", i]
const revelados = new Set(); // the matches (chaveDoJogo) whose 3D lances already ended here (their result may show)
let avisado = null; // the round whose "visto" this page sent (the next shop opens once all did)
const LEITURA_MS = 1500; // the final score on screen before the page says it saw the match
const LEITURA_LISTA_MS = 8000; // without the 3D scene, time to read the list of lances

/** Tells the room this page saw its match: the next shop opens once every player's did. */
function avisarVisto(ms) {
  const rodada = est.rodada;
  if (avisado === rodada) return;
  avisado = rodada;
  setTimeout(() => {
    if (est?.fase === "partida" && est.rodada === rodada) acao("visto", { rodada });
  }, ms);
}
const restam = () => (est?.prazo ? Math.max(0, (Date.parse(est.prazo) - Date.parse(est.agora) - (performance.now() - recebido)) / 1000) : 0);
const relogio = () => {
  const s = Math.ceil(restam());
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

async function conectar() {
  fonte?.close();
  try {
    await carregar3d();
  } catch (erro) {
    console.error("3D:", erro);
    palco.innerHTML = htmlQuadro({ papel: "alert", titulo: "Aviso", modo: "Figurinha", cabeca: "Não deu para carregar o jogo", corpo: "<p>Confira a internet e recarregue a página: seu lugar na sala continua guardado.</p>" });
    return;
  }
  if (!eu) return; // gave up while it loaded
  fonte?.close(); // another try may have connected meanwhile
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  fonte.addEventListener("estado", (ev) => {
    const novo = JSON.parse(ev.data);
    if (est?.fase !== novo.fase) sel = null;
    est = novo;
    espera = 1000;
    recebido = performance.now();
    aviso = "";
    chat.mostrar(true);
    desenhar();
  });
  fonte.addEventListener("chat", (ev) => chat.receber(JSON.parse(ev.data)));
  fonte.onerror = () => {
    if (fonte.readyState === EventSource.CLOSED) caiu();
  };
}

let checando = false;
let espera = 1000; // the reconnection's backoff, doubled up to 30 s
/** The stream dropped: the room closed, ended (súmula), our seat is gone, or the network blinked. */
async function caiu() {
  if (checando) return;
  checando = true;
  fonte?.close();
  let resposta = { pagina: 0, sumula: false, token: 0 };
  try {
    const r = await fetch(`/jogos/figurinha/s/${SALA}`, { cache: "no-store" });
    resposta = { pagina: r.status, sumula: /id="fg-sumula"/.test(await r.text()), token: await meuToken() };
  } catch {
    // offline: try again later
  }
  checando = false;
  const passo = depoisDaQueda(resposta);
  if (passo === "fechou" || passo === "sumula") {
    esquecer();
    return location.reload();
  }
  if (passo === "entrar") {
    esquecer();
    eu = null;
    est = null;
    return telaEntrar("Seu lugar na sala caiu. Entre de novo com um apelido.");
  }
  setTimeout(conectar, espera);
  espera = Math.min(espera * 2, 30000);
}

/** The events URL's status with our token (200 or 403), its stream cut at once. */
async function meuToken() {
  const corte = new AbortController();
  try {
    const r = await fetch(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu?.token ?? "")}`, { signal: corte.signal });
    return r.status;
  } catch {
    return 0;
  } finally {
    corte.abort();
  }
}

// ---- pieces ------------------------------------------------------------------------------------
function carta(c, opcoes = {}) {
  return cartaHtml(c, { ...opcoes, foto: retrato(c, NUMERO[c.posicao]), cor: corDoClube(c.clube) });
}
const eu_ = () => est.jogadores[est.voce];
const nome = (i) => (i == null ? "Fantasma" : est.jogadores[i]?.apelido ?? "");
const coracoes = (n) => `<b class="fg-vida">${"♥".repeat(Math.max(0, n))}</b><b class="fg-vida off">${"♥".repeat(Math.max(0, VIDAS - n))}</b>`;
/** A match's result may be on this page (figurinha-ui.js resultadoAberto). */
const aberto = (r) => revelados.has(chaveDoJogo(r)) || resultadoAberto(r, est.jogadores, { naTela: r === jogoNaTela(), revelada: revelada() });
/** Lives on screen: during the round, the ones before it until that player's result may show. */
function vidasDe(j) {
  if (est.fase !== "partida") return j.vidas;
  const i = est.jogadores.indexOf(j);
  const r = est.resultados.find((x) => x.a === i || x.b === i);
  return r && !aberto(r) ? j.vidas_antes : j.vidas;
}

function placar(extra = "") {
  const moedas = est.fase === "loja" && eu_().vidas > 0 ? `<div class="fg-g"><span class="rot">MOEDAS</span><span class="fg-moedas">${"<i></i>".repeat(est.mesa.moedas)}${'<i class="off"></i>'.repeat(Math.max(0, 10 - est.mesa.moedas))}</span><span class="lamp">${est.mesa.moedas}</span></div>` : "";
  return `<div class="fg-placar placar board">
    <div class="fg-g"><span class="rot">RODADA</span><span class="lamp">${est.rodada}/8</span></div>
    ${moedas}
    <div class="fg-g"><span class="rot">VIDAS</span>${coracoes(vidasDe(eu_()))}</div>
    ${extra}
    ${est.fase === "loja" ? `<div class="fg-g fg-dir"><span class="rot">LOJA FECHA EM</span><span class="lamp" id="fg-relogio">${relogio()}</span></div>` : ""}
    ${botaoTela(est.fase === "loja" ? "" : "fg-dir")}
  </div>`;
}
/** The whole table in fullscreen (none on the iPhone, whose Safari refuses it). */
function botaoTela(classe = "") {
  if (!document.fullscreenEnabled) return "";
  const rotulo = document.fullscreenElement ? "Sair da tela cheia" : "Tela cheia";
  return `<button class="btn fg-p fg-cheia ${classe}" type="button" data-acao="tela_cheia" aria-label="${rotulo}"><svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M1.5 6V1.5H6M10 1.5h4.5V6M14.5 10v4.5H10M6 14.5H1.5V10"/></svg><span>${rotulo}</span></button>`;
}

function sala() {
  return `<div class="ticket fg-painel"><div class="fg-cabeca"><h2>A sala</h2><div class="fg-acoes"><button class="btn secondary fg-p" type="button" data-acao="sair">Sair</button></div></div><ul class="fg-linhas">${est.jogadores
    .map((j, i) => `<li class="${i === est.voce ? "eu" : ""} ${vidasDe(j) <= 0 ? "fora" : ""}"><span>${esc(j.apelido)}${i === est.voce ? " (você)" : ""}${j.bot ? " · bot" : ""}${j.saiu ? " · saiu" : ""}${vidasDe(j) <= 0 ? " · eliminado" : ""}</span>${vidasDe(j) > 0 && est.fase === "loja" && j.pronto && !j.bot ? '<span class="fg-tag">Pronto</span>' : ""}<span class="v">${"♥".repeat(Math.max(0, vidasDe(j)))}</span></li>`)
    .join("")}</ul></div>`;
}

// ---- screens -----------------------------------------------------------------------------------
// the choice buttons of the Mano and the Garrincha's forms (mano.js, garrincha.js)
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

// The club first, the form after (as in the Garrincha): each one wears the club they pick.
let meuTime = null;
const escolha = criarEscolha({ jogo: SALA ? "Figurinha · Entrar" : "Figurinha · Nova sala", times: TIMES, aoConfirmar: (slug) => ((meuTime = slug), SALA ? telaEntrar() : telaCriar()) });
function telaEscolha() {
  palco.innerHTML = `<div id="fg-escolha"></div>${SALA ? "" : htmlCodigo("figurinha")}`;
  escolha.mostrar($("#fg-escolha"), meuTime || timeGuardado(TIMES));
}
const trocarTime = (form) => form.querySelector('[data-sl="trocar-time"]').addEventListener("click", telaEscolha);

// The shirt my team plays in, in the form: photos, no 3D to wait for. Sent once in the room.
const CAMPO_CAMISA = '<fieldset class="campo-f fg-camisa"><legend>Camisa do time</legend><div></div></fieldset>';
let camisa = "casa";
function escolherCamisa(form) {
  const caixa = $(".fg-camisa div", form);
  camisa = camisaGuardada(meuTime);
  const desenha = () => { // always for a new pick: it comes in sight
    const rolagem = $(".sl-camisas", caixa)?.scrollLeft ?? null;
    caixa.innerHTML = htmlCamisas({ time: meuTime, uso: camisa });
    rolarCamisas($(".sl-camisas", caixa), rolagem, true);
  };
  const escolhe = (u) => {
    guardarCamisa(meuTime, (camisa = u));
    desenha();
    $(`[data-valor="${u}"]`, caixa).focus({ preventScroll: true });
  };
  desenha();
  pedirColecao(() => {
    if (!form.isConnected) return;
    camisa = camisaGuardada(meuTime);
    desenha();
  });
  caixa.addEventListener("click", (e) => {
    const b = e.target.closest('[data-sl="kit"]');
    if (b) escolhe(b.dataset.valor);
  });
  caixa.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    escolhe(passo(minhasCamisas(meuTime), camisa, e.key));
  });
}
// refused (a shirt from another account): the first kit stays
const vestir = () => camisa !== "casa" && postar(`/salas/${SALA}/acao`, { token: eu.token, tipo: "uniforme", uniforme: camisa });

function telaCriar() {
  if (!meuTime) return telaEscolha();
  palco.innerHTML =
    htmlQuadro({
      form: "fg-criar",
      titulo: "Nova sala",
      modo: "Figurinha",
      passo: 2,
      placa: placaTime(TIME[meuTime]),
      cabeca: "Como vai ser",
      corpo: `${CAMPO_CAMISA}
    <p>Monte o seu time de figurinhas rodada a rodada e enfrente os amigos. Ganha quem sobrar.</p>
    <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
    <fieldset class="campo-f"><legend>Jogar</legend><div class="chips" id="fg-contra">${chips("contra", { amigos: "Online", bot: "Contra 3 bots" }, "amigos")}</div></fieldset>
    <fieldset class="campo-f" id="fg-nivel-campo" hidden><legend>Dificuldade</legend><div class="chips" id="fg-nivel">${chips("nivel", { facil: "Fácil", dificil: "Difícil" }, "facil")}</div></fieldset>
    <fieldset class="campo-f" id="fg-tipo-campo"><legend>Quem entra</legend><div class="chips" id="fg-tipo">${chips("tipo", { privada: "Privada", publica: "Pública" }, "privada")}</div>
      <p class="fine">Privada: só com o link ou o código, até 8 pessoas entram direto. Pública: também aparece nas salas abertas.</p></fieldset>
    <p class="pr-erro" role="alert" hidden></p>`,
      rodape: `${TROCAR}<button class="sl-btn cheio" type="submit">Criar sala</button>`,
    }) + htmlCodigo("figurinha");
  const form = $("#fg-criar");
  trocarTime(form);
  escolherCamisa(form);
  const contra = $("#fg-contra");
  escolherChip($("#fg-nivel"));
  escolherChip($("#fg-tipo"));
  escolherChip(contra, () => {
    const bot = marcado(contra, "contra") === "bot";
    $("#fg-nivel-campo").hidden = !bot;
    $("#fg-tipo-campo").hidden = bot;
  });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!(await antesDeEnviar(ev.target))) return;
    const bot = marcado(contra, "contra") === "bot";
    const r = await postar("/salas", { apelido: form.apelido.value, time: meuTime, bot: bot ? marcado($("#fg-nivel"), "nivel") : null, publica: !bot && marcado($("#fg-tipo"), "tipo") === "publica" });
    if (!r.ok) return mostrarErro(form, r);
    // no reload: the token stays in this page even when the storage is blocked
    SALA = r.json.id;
    eu = { jogador: r.json.jogador, token: r.json.token };
    gravar(SALA, eu);
    vestir();
    history.replaceState(null, "", `/jogos/figurinha/s/${SALA}`);
    document.querySelectorAll("[data-salas-abertas], .campeoes").forEach((el) => el.remove());
    conectar();
    desenhar();
  });
}

function mostrarErro(form, r) {
  const p = $(".pr-erro", form);
  p.textContent = ERROS[r.json?.erro] ?? "Não deu certo. Tente de novo.";
  p.hidden = false;
}

function telaEntrar(motivo = "") {
  if (!meuTime) return telaEscolha();
  palco.innerHTML = htmlQuadro({
    form: "fg-entrar",
    titulo: "Entrar na sala",
    modo: "Figurinha",
    passo: 2,
    placa: placaTime(TIME[meuTime]),
    cabeca: `Sala ${SALA.toUpperCase()}`,
    corpo: `${CAMPO_CAMISA}${motivo ? `<p>${esc(motivo)}</p>` : ""}
    <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false"></label>
    <p class="pr-erro" role="alert" hidden></p>`,
    rodape: `${TROCAR}<button class="sl-btn cheio" type="submit">Entrar</button>`,
  });
  const form = $("#fg-entrar");
  trocarTime(form);
  escolherCamisa(form);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!(await antesDeEnviar(ev.target))) return;
    const r = await postar(`/salas/${SALA}/entrar`, { apelido: form.apelido.value, time: meuTime });
    if (!r.ok) return mostrarErro(form, r);
    eu = { jogador: r.json.jogador, token: r.json.token };
    gravar(SALA, eu);
    vestir();
    conectar();
    palco.innerHTML = quadroEntrando();
  });
}

const quadroEntrando = () => htmlQuadro({ papel: "status", titulo: "Conectando", modo: "Figurinha", placa: placaCodigo(SALA), cabeca: "Só um instante", corpo: "<p>Entrando na sala.</p>" });

function telaEspera() {
  const link = `${PUBLICO}/jogos/figurinha/s/${SALA}?de=convite`;
  const presentes = est.jogadores.filter((j) => !j.saiu).length;
  const anfitriao = est.voce === est.anfitriao;
  const comecar = `<button class="sl-btn cheio" type="button" data-acao="comecar"${presentes < 2 ? " disabled" : ""}>Começar</button>`;
  palco.innerHTML = htmlQuadro({
    titulo: "Na sala",
    modo: "Figurinha",
    placa: placaCodigo(SALA),
    cabeca: `Chame a turma · ${presentes} de ${MAX_JOGADORES}`,
    corpo: `<p>Mande o link no grupo, ou passe o código da sala: cabem até ${MAX_JOGADORES}, e quem chega entra direto.</p>
      <div class="link"><code>${esc(link)}</code><button class="btn" type="button" data-copiar="${esc(link)}">Copiar</button></div>
      <ul class="vagas">${est.jogadores.map((j, i) => (j.saiu ? "" : `<li class="jog${i === est.voce ? " voce" : ""}"><span class="nome">${esc(j.apelido)}${i === est.voce ? " <i>você</i>" : ""}</span><span class="st">${i === est.anfitriao ? '<span class="selo">anfitrião</span>' : esc(TIME[j.camisa]?.nome ?? "na sala")}</span></li>`)).join("")}${"<li class='vazia'>vaga</li>".repeat(Math.max(0, MAX_JOGADORES - presentes))}</ul>
      <p class="fine">${anfitriao ? (presentes < 2 ? "Precisa de pelo menos 2 para começar." : "Você começa quando a turma estiver completa.") : `Esperando ${esc(nome(est.anfitriao))} começar.`}</p>
      ${aviso ? `<p class="pr-erro" role="alert">${esc(aviso)}</p>` : ""}`,
    rodape: `<button class="sl-btn" type="button" data-acao="sair">Sair da sala</button><a class="sl-btn" href="https://wa.me/?text=${encodeURIComponent(`Bora de Figurinha? ${link}`)}" target="_blank" rel="noopener">Mandar no Zap</a>${anfitriao ? comecar : ""}`,
  });
}

const igual = (a, b) => a && b && a[0] === b[0] && a[1] === b[1];
const naMesa = (vaga) => (vaga[0] === "time" ? est.mesa.time : est.mesa.banco)[vaga[1]];
function lerVaga(el) {
  const [lugar, n] = el.dataset.vaga.split(",");
  return [lugar, Number(n)];
}

function vagaHtml(lugar, i, e, entrosada = false) {
  const marcada = igual(sel, [lugar, i]);
  const c = e && est.cartas[e.carta];
  const quimica = entrosada && c ? `<span class="fg-tag q fg-quimica">+4</span>` : "";
  const rotulo = lugar === "time" && i === 0 ? "GOL" : "";
  // the selected card's own "sell" (a contextual action: where the eye already is)
  const vender = marcada && c ? `<button type="button" class="btn fg-vender-aqui" data-acao="vender">Vender · +${Math.floor(c.preco / 2)}</button>` : "";
  return `<div class="fg-slot"><button type="button" class="fg-vaga ${marcada ? "marcada" : ""} ${c ? "cheia" : ""} ${entrosada && c ? "entrosada" : ""} ${lugar === "time" && i === 0 ? "fg-gol" : ""}" data-vaga="${lugar},${i}" aria-pressed="${marcada}" aria-label="${c ? esc(nomeCurto(c.nome)) : "vaga livre"}${rotulo ? " no gol" : ""}">
    ${c ? `<span class="fg-mini">${carta(c)}</span>` : `<span class="fg-vazia">${rotulo || "VAGA"}</span>`}${quimica}</button>${vender}</div>`;
}

// ---- the first games' hints (figurinha-ui.js dicaDaLoja), kept as seen in this browser ----
const DICAS_VISTAS = "figurinha:dicas";
let dicaMostrada = null;
function dicasVistas() {
  try {
    return JSON.parse(localStorage.getItem(DICAS_VISTAS) || "[]");
  } catch {
    return [];
  }
}
function verDica(id) {
  const vistas = dicasVistas();
  if (vistas.includes(id)) return;
  try {
    localStorage.setItem(DICAS_VISTAS, JSON.stringify([...vistas, id]));
  } catch {
    // private mode: the hint may show again next time
  }
}
function dicaHtml() {
  let dica = dicaDaLoja(est, dicasVistas());
  // a hint that showed and is no longer the one (done, or a more urgent one came): seen
  if (dicaMostrada && dica?.id !== dicaMostrada) {
    verDica(dicaMostrada);
    dica = dicaDaLoja(est, dicasVistas());
  }
  dicaMostrada = dica?.id ?? null;
  if (!dica) return null;
  return { onde: dica.onde, html: `<div class="fg-dica" role="status"><span>${esc(dica.texto)}</span><button class="btn fg-p" type="button" data-acao="dica_ok" data-dica="${dica.id}">Entendi</button></div>` };
}

function telaLoja() {
  const m = est.mesa;
  if (eu_().vidas <= 0) return telaArquibancada();
  const dica = dicaHtml();
  const oferta = m.loja
    .map((id, i) => {
      if (!id) return '<div class="fg-oferta fg-comprada"><span>COMPRADA</span></div>';
      const c = est.cartas[id];
      const entrosa = entrosaCom(m.time, est.cartas, id);
      return `<div class="fg-oferta" data-arrasta-loja="${i}">${entrosa ? `<span class="fg-tag q">${entrosa}</span>` : ""}${carta(c)}<button class="btn fg-p fg-comprar" type="button" data-comprar="${i}" ${m.moedas < c.preco ? "disabled" : ""}>Comprar · ${c.preco}</button></div>`;
    })
    .join("");
  const entrosadas = vagasEntrosadas(m.time, est.cartas);
  const selosHtml = selos(m.time, est.cartas, CLUBES).map((s) => `<span class="fg-tag ${s.aceso ? "q" : "vazada"}">${esc(s.texto)}</span>`).join("");
  palco.innerHTML = `${placar()}
  <div class="fg-mesa">
    <section class="ticket fg-painel fg-loja" data-solta="vender"><div class="fg-cabeca"><h2>Pacotinho</h2><span class="fg-nota">Arraste para o campo ou toque em Comprar.</span>
      <div class="fg-acoes"><button class="btn secondary fg-p" type="button" data-acao="trocar_loja" ${m.moedas < 1 ? "disabled" : ""}>Trocar · 1</button>
        ${eu_().pronto ? '<button class="btn secondary fg-p" type="button" data-acao="cancelar_pronto">Cancelar pronto</button>' : '<button class="btn lamp-btn fg-p" type="button" data-acao="pronto">Pronto</button>'}</div></div>
      ${dica?.onde === "loja" ? dica.html : ""}
      <div class="fg-pacote">${oferta}</div>
      ${aviso ? `<p class="pr-erro fg-aviso" role="alert">${esc(aviso)}</p>` : ""}</section>
    <div class="fg-lado">${sala()}</div>
    <section class="ticket fg-painel fg-seu-time"><div class="fg-cabeca"><h2>Seu time</h2><span class="fg-nota">${notaDoTime()}</span><div class="fg-selos">${selosHtml}</div></div>
      ${dica?.onde === "time" ? dica.html : ""}
      ${barras(est.setores)}
      <div class="fg-time"><div class="fg-campo">${vagaHtml("time", 0, m.time[0], entrosadas.includes(0))}
        <div class="fg-linha">${[1, 2, 3, 4].map((i) => vagaHtml("time", i, m.time[i], entrosadas.includes(i))).join("")}</div></div>
      <div class="fg-banco"><span class="rot">Banco</span>${[0, 1, 2].map((i) => vagaHtml("banco", i, m.banco[i])).join("")}</div></div></section>
  </div>`;
}
/** What to do with the slots, or the ability of the one picked (the small sticker has no room for it). */
function notaDoTime() {
  const c = sel && naMesa(sel) && est.cartas[naMesa(sel).carta];
  if (!c) return "Toque na figurinha para trocar de vaga ou vender.";
  return `${esc(nomeCurto(c.nome))}: ${c.habilidade ? esc(c.habilidade.texto) : "toque na vaga para onde vai."}`;
}

/** Out of the game, during the shop: the last round and who is still in it, until the next matches. */
function telaArquibancada() {
  const vivos = est.jogadores.map((j, i) => ({ ...j, i })).filter((j) => j.vidas > 0);
  const times = vivos
    .map((j) => {
      const r = est.resultados.find((x) => x.a === j.i || x.b === j.i);
      const time = (r?.times[r.a === j.i ? 0 : 1] ?? []).filter(Boolean);
      return `<section class="fg-vivo"><h3>${esc(j.apelido)} <span class="v">${"♥".repeat(j.vidas)}</span></h3><div class="fg-album-cartas">${time.map((e) => `<span class="fg-mini">${carta(est.cartas[e.carta])}</span>`).join("")}</div></section>`;
    })
    .join("");
  palco.innerHTML = `${placar()}<div class="fg-grade"><div class="ticket fg-painel"><h2>Na arquibancada</h2><p class="fg-nota">Você foi eliminado. Quem segue no jogo está na loja, e os próximos jogos abrem aqui sozinhos.</p>
      ${times}</div>
    <div class="fg-lado">${est.resultados.length ? `<div class="ticket fg-painel"><h2>Rodada ${est.rodada - 1}</h2>${est.resultados.map((r) => linhaDoJogo(r, false, true)).join("")}</div>` : ""}${sala()}</div></div>`;
}

// ---- dragging: a shop card to a slot buys and lines it up, a slot to another swaps them, a slot
// to the shop sells; a tap still does it in two steps (the click handler) ----
let arrasto = null; // {tipo: "loja" | "vaga", i, vaga, el, x0, y0, id, fantasma}
let arrastou = false; // the click after a drop is not a tap
palco.addEventListener("dragstart", (ev) => ev.preventDefault()); // the portrait's own image drag would cancel ours
palco.addEventListener("pointerdown", (ev) => {
  arrastou = false;
  if (est?.fase !== "loja" || eu_().vidas <= 0 || ev.button > 0) return;
  const loja = ev.target.closest("[data-arrasta-loja]");
  const vagaEl = !loja && ev.target.closest("[data-vaga]");
  if (ev.target.closest(".fg-comprar")) return;
  let origem = null;
  if (loja) origem = { tipo: "loja", i: Number(loja.dataset.arrastaLoja), el: loja.querySelector(".fg-carta") };
  else if (vagaEl && naMesa(lerVaga(vagaEl))) origem = { tipo: "vaga", vaga: lerVaga(vagaEl), el: vagaEl.querySelector(".fg-carta") };
  if (origem?.el) arrasto = { ...origem, x0: ev.clientX, y0: ev.clientY, id: ev.pointerId, fantasma: null };
});
function alvoSob(x, y) {
  const el = document.elementFromPoint(x, y);
  return el?.closest("[data-vaga]") || el?.closest("[data-solta]") || null;
}
function marcarAlvo(el) {
  palco.querySelectorAll(".fg-alvo").forEach((a) => a !== el && a.classList.remove("fg-alvo"));
  el?.classList.add("fg-alvo");
}
window.addEventListener("pointermove", (ev) => {
  if (!arrasto || ev.pointerId !== arrasto.id) return;
  if (!arrasto.fantasma) {
    if (Math.hypot(ev.clientX - arrasto.x0, ev.clientY - arrasto.y0) < 8) return;
    const r = arrasto.el.getBoundingClientRect();
    const f = document.createElement("div");
    f.className = `fg-fantasma ${arrasto.tipo === "vaga" ? "fg-mini" : ""}`;
    f.style.width = `${r.width}px`;
    f.style.height = `${r.height}px`;
    const copia = arrasto.el.cloneNode(true);
    f.append(copia);
    telaToda.append(f);
    arrasto.fantasma = f;
    arrasto.dx = arrasto.x0 - r.left;
    arrasto.dy = arrasto.y0 - r.top;
  }
  arrasto.fantasma.style.left = `${ev.clientX - arrasto.dx}px`;
  arrasto.fantasma.style.top = `${ev.clientY - arrasto.dy}px`;
  const alvo = alvoSob(ev.clientX, ev.clientY);
  marcarAlvo(alvo && !(arrasto.tipo === "loja" && alvo.dataset.solta) ? alvo : null);
});
function largarArrasto() {
  arrasto?.fantasma?.remove();
  arrasto = null;
  marcarAlvo(null);
}
window.addEventListener("pointercancel", largarArrasto);
window.addEventListener("pointerup", async (ev) => {
  if (!arrasto || ev.pointerId !== arrasto.id) return;
  const a = arrasto;
  const solto = a.fantasma ? alvoSob(ev.clientX, ev.clientY) : null;
  const moveu = Boolean(a.fantasma);
  largarArrasto();
  if (!moveu) return; // a tap: the click does it
  arrastou = true;
  sel = null;
  const para = solto?.dataset.vaga ? lerVaga(solto) : null;
  if (a.tipo === "loja" && para) await acao("comprar", { i: a.i, vaga: para });
  else if (a.tipo === "vaga" && para && !igual(para, a.vaga)) await acao("mover", { de: a.vaga, para });
  else if (a.tipo === "vaga" && solto?.dataset.solta === "vender") await acao("vender", { vaga: a.vaga });
  desenhar();
});

// ---- the round's lances in 3D (figurinha-cena.js), kept across redraws of the same round ----
let cena3d = null; // {chave, el, api, faixa: () => void (redraws what is over it)}
let sem3d = false; // the renderer failed once: this page shows the lances as a list
let assistindo = null; // the match picked to watch (chaveDoJogo), by who is out or whose own is over
const temWebGL = (() => {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
})();
const chaveDoJogo = (r) => `${SALA}:${est.partida}:${est.rodada}:${r.a}:${r.b}`;
const meuJogo = () => est.resultados.find((r) => r.a === est.voce || r.b === est.voce);
/** The match on screen: the one picked to watch, else mine, else (out of the round) the first. */
const jogoNaTela = () => est.resultados.find((r) => chaveDoJogo(r) === assistindo) ?? meuJogo() ?? est.resultados[0];
const contraBots = () => est.jogadores.some((j) => j.bot);
const em3dDe = (r) => Boolean(r && temWebGL && !sem3d && r.times && r.camisas && (r.lances.length || r.cobrancas?.length));
/** The result on screen may show: its scene ended, or there is no scene to wait for. */
function revelada() {
  const r = jogoNaTela();
  return !em3dDe(r) || revelados.has(chaveDoJogo(r));
}

// ---- each sector's strength (forca_do_time.py): what the goalkeeper, the defence, the midfield
// and the attack are worth, so the shop says what is missing and the result why it went that way
const SETORES = [["goleiro", "GOL", 99], ["defesa", "DEF", 200], ["meio", "MEI", 200], ["ataque", "ATA", 200]];
function barras(meu, deles = null) {
  // the chemistry's share of a sector in its own colour: it is real strength (forca_do_time.py)
  const barra = (s, k, max) => {
    const v = s[k];
    const q = s.entrosamento?.[k] ?? 0;
    const pct = (x) => Math.min(100, (100 * x) / max);
    return `<span class="fg-barra"><i style="width:${pct(v - q)}%"></i>${q ? `<i class="q" style="width:${Math.min(pct(q), 100 - pct(v - q))}%"></i>` : ""}</span><b>${Math.round(v)}</b>`;
  };
  return `<div class="fg-setores ${deles ? "dois" : ""}">${SETORES.map(([k, rot, max]) => `<div class="${meu[k] ? "" : "zero"}"><span class="rot">${rot}</span>${barra(meu, k, max)}${deles ? barra(deles, k, max) : ""}</div>`).join("")}</div>`;
}
function largarCena() {
  cena3d?.api.destruir();
  cena3d = null;
}
const decisivosDe = (r) => lancesNaTela(r.lances);
/** The shootout as lances of the scene: each kick a penalty with only the kicker and the keeper. */
function cobrancasDe(r, chave) {
  const sorte = gerador(`${chave}:pen`);
  return (r.cobrancas ?? []).map((c, k) => ({
    minuto: null,
    time: c.time,
    tipo: c.gol ? "gol" : c.habilidade || sorte() < 0.75 ? "defesa" : "trave",
    origem: "penalti",
    autor: c.autor,
    goleiro: c.goleiro,
    habilidade: c.habilidade,
    disputa: true,
    k,
  }));
}
function placarAte(r, lance) {
  return lance.disputa ? r.placar : placarAntes(r.lances, lance);
}
/** "●○●" of each side's kicks before kick `ate` (all of them when `ate` is null). */
function bolinhas(r, ate = null) {
  const feitas = (r.cobrancas ?? []).slice(0, ate ?? undefined);
  return [0, 1].map((t) => feitas.filter((c) => c.time === t).map((c) => (c.gol ? "●" : "○")).join("") || "·");
}
function montarCena(slot, r, lances) {
  const chave = chaveDoJogo(r);
  if (cena3d?.chave === chave) {
    // a redraw of the same round: the same scene back in place, and what was over it
    slot.replaceWith(cena3d.el);
    return cena3d.faixa();
  }
  largarCena();
  const el = document.createElement("div");
  el.className = "fg-cena-el";
  slot.replaceWith(el);
  const itens = lances
    .map((l, i) => {
      const [ataque, defesa] = l.time === 0 ? [r.times[0], r.times[1]] : [r.times[1], r.times[0]];
      const kits = { ataque: r.camisas[l.time], defesa: r.camisas[1 - l.time] };
      return { roteiro: roteiro(l, ataque, defesa, est.cartas, `${chave}:${i}`), kits, lance: l };
    })
    .filter((it) => it.roteiro.chute.de); // nobody to shoot (an empty side): not on screen
  let api;
  try {
    api = criarCena(el, {
      aoLance: (i) => mostrarLance(r, itens[i].lance, i),
      aoDesfecho: (i) => mostrarLance(r, itens[i].lance, i, true),
    });
  } catch {
    // WebGL refused after all (a blocked driver, a lost context): the list instead
    sem3d = true;
    return desenhar();
  }
  cena3d = { chave, el, api, faixa: () => {} };
  const meu = r.a === est.voce || r.b === est.voce; // not by identity: every estado brings new objects
  const desde = inicioDosLances(est, recebido);
  if (meu) {
    // a page in the background draws no frames: the clock tells the room, or everyone waits for it
    const fim = desde + itens.reduce((s, it) => s + it.roteiro.duracao * 1000, 0);
    setTimeout(() => est?.fase === "partida" && chave.startsWith(`${SALA}:${est.partida}:${est.rodada}:`) && avisarVisto(0), fim - performance.now() + LEITURA_MS);
  }
  api.tocar(itens, { desde, cartas: est.cartas }).then(() => {
    if (cena3d?.chave !== chave) return;
    cena3d.faixa = () => mostrarFim(r);
    revelados.add(chave);
    desenhar(); // the side panel and the lives now show the result
    if (meu) avisarVisto(LEITURA_MS);
  });
}
/** What goes over lance `i`: how it ended only once `decidido`, and never how many are still to come. */
function mostrarLance(r, l, i, decidido = false) {
  if (cena3d) cena3d.faixa = () => mostrarLance(r, l, i, decidido);
  const sobre = cena3d?.el.closest(".fg-palco3d");
  if (!sobre) return;
  const [ga, gb] = placarAte(r, l);
  const [ba, bb] = l.disputa ? bolinhas(r, l.k) : [];
  const meio = l.disputa ? `<span class="fg-bol">${ba}</span><span class="min">PÊNALTIS</span><span class="fg-bol">${bb}</span>` : `<span class="lamp">${ga}</span><span class="min">${l.minuto}'</span><span class="lamp">${gb}</span>`;
  $(".fg-m3d", sobre).innerHTML = `<span>${esc(nome(r.a))}</span>${meio}<span>${esc(nome(r.b))}</span>`;
  const c = l.autor && est.cartas[l.autor];
  const hab = decidido && l.habilidade && est.cartas[l.habilidade]?.habilidade?.texto;
  const titulo = l.disputa ? `${esc(c ? nomeCurto(c.nome) : "")}, cobrança ${Math.floor(l.k / 2) + 1}` : `${esc(c ? nomeCurto(c.nome) : "")}${c ? ", " : ""}${l.minuto}'`;
  const texto = l.disputa ? `Pênalti para ${nome(l.time === 0 ? r.a : r.b)}.` : decidido ? oQue(narracao(l, est.cartas)) : "";
  $(".fg-autor", sobre).innerHTML = `${c ? `<span class="fg-mini">${carta(c)}</span>` : ""}<div class="fg-fala"><b>${titulo}</b>${texto ? `<span>${esc(texto)}</span>` : ""}${hab ? `<span class="fg-tag">${esc(hab)}</span>` : ""}</div>`;
  const marca = l.disputa ? sobre.querySelectorAll(".fg-tl i").length - 1 : i;
  sobre.querySelectorAll(".fg-tl i").forEach((el, k) => {
    el.classList.toggle("on", k === marca);
    if (k <= marca) el.hidden = false;
  });
  sobre.querySelectorAll(".fg-tl i").forEach((el, k) => el.classList.toggle("ja", k < marca));
}
/** "Zico, 37': gol de falta." -> "Gol de falta.": the name and the minute are already above it. */
const oQue = (texto) => {
  const resto = texto.includes("': ") ? texto.split("': ").slice(1).join("': ") : texto;
  return resto.charAt(0).toUpperCase() + resto.slice(1);
};
function mostrarFim(r) {
  if (cena3d) cena3d.faixa = () => mostrarFim(r);
  const sobre = cena3d?.el.closest(".fg-palco3d");
  if (!sobre) return;
  $(".fg-autor", sobre).innerHTML = "";
  sobre.querySelector(".fg-pular")?.setAttribute("hidden", "");
  sobre.querySelectorAll(".fg-tl i").forEach((el) => {
    el.classList.remove("on");
    el.classList.add("ja");
    el.hidden = false;
  });
  const pen = r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : "";
  $(".fg-m3d", sobre).innerHTML = `<span>${esc(nome(r.a))}</span><span class="lamp">${r.placar[0]}</span><span class="min">FIM</span><span class="lamp">${r.placar[1]}</span><span>${esc(nome(r.b))}</span>${pen}`;
  const meu = r.a === est.voce || r.b === est.voce;
  const venceu = r.vencedor === (r.a === est.voce ? 0 : 1);
  const linha = meu ? `<span class="${venceu ? "ganhou" : "perdeu"}">${venceu ? "VITÓRIA" : "DERROTA · −1 ♥"}</span>` : `<span class="ganhou">${esc(nome(r.vencedor === 0 ? r.a : r.b))} VENCEU</span>`;
  $(".fg-apito", sobre).innerHTML = `<b>FIM DE JOGO</b><span class="lamp">${r.placar[0]} × ${r.placar[1]}</span>${pen}${linha}<small>${est.jogadores.filter((j) => !j.bot && !j.saiu).length > 1 ? "A loja abre quando todos terminarem de ver o jogo" : "A loja já vai abrir"}</small>`;
  $(".fg-apito", sobre).hidden = false;
}

/** A match of the round: its score, or "em jogo" while the result may not show. */
function linhaDoJogo(r, destaque, mostra) {
  const classe = `fg-jogo ${destaque ? "meu" : ""}`;
  if (!mostra) return `<div class="${classe}"><span>${esc(nome(r.a))}</span><span class="pl vivo">em jogo</span><span class="d">${esc(nome(r.b))}</span></div>`;
  const [ga, gb] = r.placar;
  return `<div class="${classe}"><span class="${r.vencedor === 0 ? "" : "perdeu"}">${esc(nome(r.a))}</span><span class="pl">${ga} × ${gb}</span><span class="d ${r.vencedor === 1 ? "" : "perdeu"}">${esc(nome(r.b))}${r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : ""}</span></div>`;
}

function telaPartida() {
  const meu = meuJogo();
  const naTela = jogoNaTela();
  const linha = (r) => linhaDoJogo(r, r === naTela, aberto(r));
  // who is out of the round, or whose match is over while the others play, picks which to watch
  const acabou = meu && aberto(meu) && !contraBots();
  const escolha =
    (!meu || acabou) && est.resultados.length > 1
      ? `<div class="ticket fg-painel"><p>${meu ? "Seu jogo acabou: assista aos outros até a loja abrir." : "Você foi eliminado: escolha o jogo para assistir."}</p><div class="chips" role="group" aria-label="Qual jogo assistir">${est.resultados.map((r) => `<button class="chip" type="button" data-assistir="${r.a}:${r.b}" aria-pressed="${r === naTela}">${esc(nome(r.a))} × ${esc(nome(r.b))}</button>`).join("")}</div></div>`
      : "";
  let jogo = "";
  const em3d = em3dDe(naTela);
  let lances = [];
  if (em3d) {
    const decisivos = decisivosDe(naTela);
    lances = [...decisivos, ...cobrancasDe(naTela, chaveDoJogo(naTela))];
    const marcas = [...decisivos.map((l) => `<i hidden ${l.tipo === "gol" ? "data-gol" : ""}>${l.minuto}'</i>`), ...(naTela.cobrancas?.length ? ["<i hidden>PÊNALTIS</i>"] : [])];
    jogo = `${escolha}
      <div class="fg-palco3d"><div id="fg-cena-slot"></div>
      <div class="fg-m3d board"></div><div class="fg-autor"></div>
      <div class="fg-tl">${marcas.join("")}</div>
      ${contraBots() ? '<button type="button" class="btn fg-p fg-pular" data-acao="pular_lance">Pular</button>' : ""}
      <div class="fg-apito" role="status" hidden></div></div>`;
  } else if (naTela) {
    // the mockup's 3–4 moments: goals first, then abilities and the post, in minute order
    const decisivos = decisivosDe(naTela);
    const resto = naTela.lances.length - decisivos.length;
    jogo = `${escolha}<div class="ticket fg-painel"><h2>${esc(nome(naTela.a))} ${naTela.placar[0]} × ${naTela.placar[1]} ${esc(nome(naTela.b))}</h2>
      <ol class="fg-lances">${decisivos
        .map((l) => {
          const c = l.autor && est.cartas[l.autor];
          const hab = l.habilidade && est.cartas[l.habilidade]?.habilidade?.texto;
          return `<li class="${l.tipo === "gol" ? "gol" : ""}">${c ? `<span class="fg-mini">${carta(c)}</span>` : ""}<div><b>${l.tipo === "gol" ? "GOL" : l.tipo === "trave" ? "TRAVE" : "DEFESA"} · ${esc(l.time === 0 ? nome(naTela.a) : nome(naTela.b))}</b><span>${esc(narracao(l, est.cartas))}</span>${hab ? `<span class="fg-tag">${esc(hab)}</span>` : ""}</div></li>`;
        })
        .join("")}</ol>${resto > 0 ? `<p class="fine">+${resto} ${resto === 1 ? "lance" : "lances"} sem gol</p>` : ""}${naTela.penaltis ? `<p>Pênaltis: ${naTela.penaltis[0]} × ${naTela.penaltis[1]} <span class="fg-bol">${bolinhas(naTela).join(" · ")}</span></p>` : ""}</div>`;
  }
  const vidas = est.jogadores
    .map((j) => {
      const perdeu = j.vidas_antes > vidasDe(j);
      return `<li><span>${esc(j.apelido)}</span>${perdeu ? '<span class="fg-tag">−1</span>' : ""}<span class="v">${"♥".repeat(Math.max(0, vidasDe(j)))}</span></li>`;
    })
    .join("");
  const setores = naTela?.setores ? `<div class="ticket fg-painel"><h2>Setor a setor</h2><p class="fg-nota">${esc(nome(naTela.a))} à esquerda, ${esc(nome(naTela.b))} à direita.</p>${barras(naTela.setores[0], naTela.setores[1])}</div>` : "";
  palco.innerHTML = `${placar()}<div class="fg-grade"><div class="fg-jogo-col">${jogo}</div>
    <div class="fg-lado"><div class="ticket fg-painel"><h2>A rodada</h2>${[naTela, ...est.resultados.filter((r) => r !== naTela)].filter(Boolean).map(linha).join("")}</div><div class="ticket fg-painel"><h2>Vidas</h2><ul class="fg-linhas">${vidas}</ul></div>${setores}</div></div>`;
  if (em3d) montarCena($("#fg-cena-slot"), naTela, lances);
  else if (meu) avisarVisto(LEITURA_LISTA_MS);
}

/** The end: the champion lifts the cup in 3D (festa-3d.js), his team as an album page, the podium. */
function telaFim() {
  const ordem = est.jogadores.map((j, i) => ({ ...j, i })).sort((a, b) => a.colocacao - b.colocacao);
  const campeao = est.campeao != null ? est.jogadores[est.campeao] : null;
  const lugar = ordem.findIndex((j) => j.i === est.voce) + 1;
  const time = (est.time_campeao ?? []).filter(Boolean);
  const festa = Boolean(campeao && temWebGL && !sem3d);
  const medalha = ["1º", "2º", "3º"];
  palco.innerHTML = `<div class="fg-fim-tela">
    ${festa ? '<div class="fg-palco3d fg-festa"><div id="fg-cena-slot"></div></div>' : ""}
    <div class="ticket fg-fim" data-ganho="figurinha/${esc(est.sumula ?? "")}">
      <h2>${campeao ? `${esc(campeao.apelido)} levou a sala` : "Fim de jogo"}</h2>
      <p class="fg-lugar">${est.campeao === est.voce ? "Você é o campeão!" : `Você ficou em ${lugar}º lugar.`}</p>
      ${time.length ? `<div class="fg-album"><span class="rot">O time campeão</span><div class="fg-album-cartas">${time.map((e) => `<span class="fg-mini">${carta(est.cartas[e.carta])}</span>`).join("")}</div></div>` : ""}
      <ol class="fg-podio">${ordem.slice(0, 3).map((j, k) => `<li class="p${k + 1}"><b>${medalha[k]}</b><span>${esc(j.apelido)}${j.i === est.voce ? " (você)" : ""}</span><small>${j.vidas} ${j.vidas === 1 ? "vida" : "vidas"} · saldo ${j.saldo > 0 ? "+" : ""}${j.saldo}</small></li>`).join("")}</ol>
      ${ordem.length > 3 ? `<ol class="fg-lista" start="4">${ordem.slice(3).map((j) => `<li>${esc(j.apelido)}${j.i === est.voce ? " (você)" : ""} · saldo ${j.saldo > 0 ? "+" : ""}${j.saldo}</li>`).join("")}</ol>` : ""}
      ${vitorias()}
      ${revanche()}
      <div class="acoes">
        ${est.sumula ? `<a class="btn secondary" href="/jogos/figurinha/s/${esc(est.sumula)}">Súmula</a>` : ""}<button class="btn secondary" type="button" data-acao="sair">Nova sala</button>${document.fullscreenElement ? botaoTela("secondary") : ""}</div></div></div>`;
  if (est.sumula && est.voce != null) import("/static/geral/ganho.js").then((g) => g.mostrarGanho(palco.querySelector(".fg-fim"), `figurinha/${est.sumula}`));
  if (festa) montarFesta($("#fg-cena-slot"), campeao);
  else largarCena(); // the last round's scene stops (no champion: the room was closed)
}
/** The games each one won in this room, over the rematches. */
function vitorias() {
  const lista = est.jogadores.filter((j) => !j.saiu || j.vitorias).sort((a, b) => b.vitorias - a.vitorias);
  return `<div class="fg-vitorias"><h3>Vitórias na sala</h3><ol class="fg-linhas">${lista.map((j) => `<li><span>${esc(j.apelido)}</span><b>${j.vitorias}</b></li>`).join("")}</ol></div>`;
}
/** The rematch: each one asks for it, and it starts once everyone still here did (sala.py). */
function revanche() {
  const gente = est.jogadores.filter((j) => !j.bot && !j.saiu);
  const faltam = gente.filter((j) => !j.topou).map((j) => j.apelido);
  if (gente.length < 2 && !est.jogadores.some((j) => j.bot)) return '<p class="fg-revanche">Todo mundo saiu. Crie outra sala para jogar de novo.</p>';
  const quem = gente.length > 1 && faltam.length < gente.length ? `<p>Toparam ${gente.length - faltam.length} de ${gente.length}. ${faltam.length > 1 ? "Faltam" : "Falta"} ${esc(faltam.join(", "))}.</p>` : "";
  return `<div class="fg-revanche" role="status">${eu_().topou ? "" : '<button class="btn lamp-btn" type="button" data-acao="revanche">Revanche</button>'}${quem}${aviso ? `<p class="pr-erro">${esc(aviso)}</p>` : ""}</div>`;
}
function montarFesta(slot, campeao) {
  const chave = `fim:${SALA}:${est.partida}`;
  if (cena3d?.chave === chave) return slot.replaceWith(cena3d.el);
  largarCena();
  const el = document.createElement("div");
  el.className = "fg-cena-el";
  slot.replaceWith(el);
  try {
    const api = criarCena(el);
    api.festejar({ time: campeao.camisa, uniforme: campeao.uniforme, nome: campeao.apelido, semente: `${SALA}:${est.partida}` });
    cena3d = { chave, el, api, faixa: () => {} };
  } catch {
    sem3d = true;
    el.closest(".fg-festa")?.remove(); // no empty box over the result
  }
}

function desenhar() {
  // a redraw replaces the screen: the focused control (keyboard play) is found again after it
  const foco = document.activeElement && palco.contains(document.activeElement) ? seletorDoFoco(document.activeElement.dataset) : null;
  desenharTela();
  if (foco) palco.querySelector(foco)?.focus();
}

function desenharTela() {
  if (!["partida", "fim"].includes(est?.fase) && cena3d) largarCena();
  if (!SALA) return telaCriar();
  if (!eu) return telaEntrar();
  if (!est) {
    palco.innerHTML = quadroEntrando();
    return;
  }
  ({ espera: telaEspera, loja: telaLoja, partida: telaPartida, fim: telaFim })[est.fase]?.();
}

// ---- moves -------------------------------------------------------------------------------------
palco.addEventListener("click", async (ev) => {
  if (arrastou) return (arrastou = false);
  const alvo = ev.target.closest("[data-acao],[data-comprar],[data-vaga],[data-copiar],[data-assistir]");
  if (!alvo || alvo.disabled) return;
  if (alvo.dataset.assistir) {
    assistindo = `${SALA}:${est.partida}:${est.rodada}:${alvo.dataset.assistir}`;
    return desenhar();
  }
  if (alvo.dataset.copiar) {
    try {
      await navigator.clipboard.writeText(alvo.dataset.copiar);
      alvo.textContent = "Copiado";
    } catch {
      // the link is on screen
    }
    return;
  }
  if (alvo.dataset.comprar) return acao("comprar", { i: Number(alvo.dataset.comprar) });
  if (alvo.dataset.vaga) {
    const [lugar, n] = alvo.dataset.vaga.split(",");
    const vaga = [lugar, Number(n)];
    const ocupada = (lugar === "time" ? est.mesa.time : est.mesa.banco)[vaga[1]];
    if (!sel) {
      if (ocupada) sel = vaga;
    } else if (sel[0] === vaga[0] && sel[1] === vaga[1]) sel = null;
    else {
      const de = sel;
      sel = null;
      await acao("mover", { de, para: vaga });
    }
    return desenhar();
  }
  const tipo = alvo.dataset.acao;
  if (tipo === "tela_cheia") {
    try {
      await (document.fullscreenElement ? document.exitFullscreen() : telaToda.requestFullscreen({ navigationUI: "hide" }));
    } catch {
      // refused (an iframe): the table stays in the page
    }
    return;
  }
  if (tipo === "pular_lance") return cena3d?.api.pular();
  if (tipo === "dica_ok") {
    verDica(alvo.dataset.dica);
    dicaMostrada = null;
    return desenhar();
  }
  if (tipo === "sair") {
    // two taps, as the Prancheta's (in-app browsers block the browser's confirm)
    if (est?.fase !== "fim" && !geral.confirmado(alvo, "Sair mesmo? Toque de novo")) return;
    await acao("sair");
    esquecer();
    location.href = "/jogos/figurinha";
    return;
  }
  if (tipo === "vender") {
    const vaga = sel;
    sel = null;
    return acao("vender", { vaga });
  }
  acao(tipo);
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && sel) {
    sel = null;
    desenhar();
  }
});
document.addEventListener("fullscreenchange", () => est && desenhar()); // the button's label
setInterval(() => {
  if (est) document.querySelectorAll("#fg-relogio").forEach((el) => (el.textContent = relogio()));
}, 250);

$("#fg-tipo-sala").textContent = SALA ? (PUBLICA ? "Sala pública: aparece nas salas abertas e qualquer um entra." : "Sala privada: entra quem tem o link ou o código.") : "Sala privada por padrão: entra quem tem o link ou o código.";
desenhar();
if (SALA && eu) conectar();
setTimeout(() => carregar3d().catch(() => {}), 0); // after the first screen; `conectar` tells of a failure
