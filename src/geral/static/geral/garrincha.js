// Garrincha: the live room (docs/features/garrincha.md). The server owns the rules, the clock and
// the results; this page draws what each `estado` says and sends my choices. Every `estado` (on
// connecting and on every change) is the whole room, so a reload or a reconnect rebuilds the
// screen from it: the duel being chosen or played, the shot, the end. The 3D scene is
// garrincha-cena.js; the screens around it (create, join, waiting, the end) are drawn here, as
// the Mano a Mano's (mano.js). My token for the room stays in localStorage (`garrincha:<id>`).
import { criarCaixa, erroAssistir, HTML_PEDIDO, htmlAssistir, htmlEntrePartidas } from "/static/geral/arquibancada.js";
import { larguraFaixa } from "/static/geral/faixa-do-chute.js";
import { FESTA_MS } from "/static/geral/festa-3d.js";
import { criarTorneio } from "/static/geral/mano-torneio.js";
import { batedor } from "/static/geral/idolos.js";
import { estadioDaPartida, jeito, NOMES_ESTADIO, visual } from "/static/geral/visual-jogador.js";
import { criarEscolha, htmlCodigo, htmlQuadro, placaCodigo, placaTime, timeGuardado, TROCAR } from "/static/geral/escolha.js";
import { criarCarga } from "/static/geral/carga-3d.js";

// The 3D, in after the first screen (carga-3d.js); used only from the first `estado` on.
let criarCena, selecao;
const { carregar: carregar3d, antesDeEnviar } = criarCarga(() =>
  Promise.all([import("/static/geral/garrincha-cena.js"), import("/static/geral/selecao.js")]).then(([c, s]) => {
    ({ criarCena } = c);
    selecao = s.criarSelecao({ el: palco, jogo: "Garrincha", sala: () => SALA, times: TIMES, acao, restam });
  }),
);

const raiz = document.getElementById("garrincha");
// The room's API and page: a match (/s/) or a tournament (/t/, the Mano's, mano-torneio.js).
const API = raiz.dataset.api || "/api/jogos/garrincha";
const PAG = raiz.dataset.pagina || "s";
const TORNEIO = PAG === "t";
let SALA = raiz.dataset.sala;
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const linkDa = (id, pag = PAG) => `${PUBLICO}/jogos/garrincha/${pag}/${id}`;
const palco = document.getElementById("palco");
const palcoCena = document.getElementById("mn-palco");
const cenaEl = document.getElementById("mn-cena");
const sairBox = document.getElementById("mn-sair-box");
const $ = (s, el = document) => el.querySelector(s);
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// The clean run's extra band (games/garrincha/regras.py FAIXA_LIMPO), drawn on the bar.
const FAIXA_LIMPO = 60;
const DUELO_MS = 10000; // the choice's seconds (sala_de_dois.py PRAZO_ESCOLHA)
const DRIBLE_MS = 2500; // a duel on screen (garrincha/sala.py DRIBLE)
const TIPOS = { privada: "Só com o link", publica: "Sala pública" };
const PUBLICA = !!raiz.dataset.publica; // this room is public: joining needs no approval
// Came to watch (the open rooms' "Assistir", docs/features/espectador.md): the stands' form.
const QUER_ASSISTIR = new URLSearchParams(location.search).has("assistir");
const PRIVADA_TXT = "Sala privada: só entra quem tem o link ou o código, e o anfitrião aprova.";
const PUBLICA_TXT = "Sala pública: aparece nas salas abertas e qualquer um entra.";
const NIVEIS = { facil: "Fácil", medio: "Médio", dificil: "Difícil" };
// The clubs with their crests (Team.logo), from the template: the selection's grid.
const TIMES = JSON.parse(document.getElementById("mn-times").textContent);
const APRESENTACAO_MS = 5000; // the match's presentation (games/sala_de_dois.py APRESENTACAO)
const ERROS = {
  "nickname must have 2 to 16 characters": "O apelido precisa ter de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não pode. Escolha outro.",
  "nickname belongs to an account": "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.",
  "nickname already in the room": "Esse apelido já está na sala. Escolha outro.",
  "too many rooms, try later": "Muitas salas criadas daqui agora. Tente de novo daqui a pouco.",
  "unknown team": "Escolha o seu time.",
  "the tournament has begun": "O torneio já começou. Crie o seu e chame a turma.",
  "the tournament is full": "O torneio já tem 16 pessoas.",
};

// ---- my seat in the room -------------------------------------------------------------------
const chave = (id) => `garrincha:${id}`;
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
    /* private mode: this tab still plays */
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
let est = null;
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
let tela = ""; // criar | entrar | pedido | espera | jogo | fim | aviso
let cena = null;
let pedido = ""; // the choice the scene is asking for

/** A server time (ISO) as this page's performance.now(), by the clocks of the last `estado`. */
const local = (iso) => recebido + (Date.parse(iso) - Date.parse(est.agora));
const restam = () => (est && est.prazo ? Math.max(0, (local(est.prazo) - performance.now()) / 1000) : 0);
const outro = () => (est ? est.jogadores[1 - est.voce] : null);
// In the stands (docs/features/espectador.md): the room with nothing secret, no role of mine.
const assistindo = () => Boolean(est?.espectador);
/** The tournament's match I watch is the final (the cup is lifted; else just the end). */
const vendoAFinal = () => est.torneio?.jogos.find((j) => j.id === est.assistindo)?.fase === "final";
/** Another match in the stands, or back to mine: the scene starts over for it. */
function trocouDeJogo(novo) {
  if (!TORNEIO || !cena || novo.assistindo === est?.assistindo) return;
  cena.destruir();
  cena = null;
  palcoCena.hidden = true; // the next match's scene shows it again (garantirCena)
  pedido = "";
}
const papelDaCena = () => (assistindo() ? "espectador" : est.papel);
const nome = (i) => (est && est.jogadores[i] ? est.jogadores[i].apelido : "");
const posseDe = (e) => `${e.partida}:${e.posse}`;

function garantirCena() {
  palcoCena.hidden = false;
  if (cena) return cena;
  cena = criarCena(cenaEl, { papel: papelDaCena() || "atacante" });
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

// Selection first, the form after, never both on screen: the club is picked alone (`telaEscolha`),
// then the room's form shows it with the way back. Creating (every mode) and joining a tournament.
let meuTime = null;
const escolha = criarEscolha({ jogo: SALA ? "Garrincha · Torneio" : "Garrincha · Nova sala", times: TIMES, aoConfirmar: (slug) => ((meuTime = slug), SALA ? telaEntrar() : telaCriar()) });
const TIME = Object.fromEntries(TIMES.map((t) => [t.slug, t]));
function telaEscolha() {
  tela = "escolha";
  palcoCena.hidden = true;
  palco.innerHTML = `<div id="mn-escolha"></div>${SALA ? "" : htmlCodigo("garrincha")}`;
  escolha.mostrar($("#mn-escolha"), meuTime || timeGuardado(TIMES));
}
function trocarTime(form) {
  form.querySelector('[data-sl="trocar-time"]').addEventListener("click", telaEscolha);
}

function telaCriar() {
  if (!meuTime) return telaEscolha();
  tela = "criar";
  palcoCena.hidden = true;
  palco.innerHTML =
    htmlQuadro({
      form: "mn-criar",
      titulo: "Nova sala",
      modo: "Garrincha",
      passo: 2,
      placa: placaTime(TIME[meuTime]),
      cabeca: "Como vai ser",
      corpo: `<p>Do meio-campo ao gol, passando por dois zagueiros. Jogue contra o bot ou mande o link para um amigo.</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
      <fieldset class="campo-f"><legend>Jogar</legend><div class="chips" id="mn-contra">${chips("contra", { amigo: "Online", bot: "Contra o bot", ...(raiz.dataset.torneio ? { torneio: "Torneio" } : {}) }, "amigo")}</div></fieldset>
      <fieldset class="campo-f" id="mn-nivel-campo" hidden><legend>Dificuldade</legend><div class="chips" id="mn-nivel">${chips("nivel", NIVEIS, "medio")}</div></fieldset>
      <p class="fine" id="mn-torneio-nota" hidden>Torneio de 3 a 16 pessoas, mata-mata no Garrincha. Vagas que sobram viram bots.</p>
      <fieldset class="campo-f" id="mn-tipo-campo"><legend>Quem entra</legend><div class="chips" id="mn-tipo">${chips("tipo", TIPOS, "privada")}</div>
        <p class="fine">Privada: só com o link ou o código, e você aprova quem entra. Pública: aparece nas salas abertas e qualquer um entra.</p></fieldset>
      <p class="fine">Cinco posses para cada um, alternando quem ataca. Quem começa atacando é sorteado.</p>
      <p class="pr-erro" role="alert" hidden></p>`,
      rodape: `${TROCAR}<button class="sl-btn cheio" type="submit">Criar sala</button>`,
    }) + htmlCodigo("garrincha");
  const contra = $("#mn-contra");
  const tipo = $("#mn-tipo");
  escolherChip($("#mn-nivel"));
  escolherChip(contra, () => {
    const c = marcado(contra, "contra");
    $("#mn-tipo-campo").hidden = c === "bot";
    $("#mn-nivel-campo").hidden = c !== "bot";
    $("#mn-torneio-nota").hidden = c !== "torneio";
    $("#mn-criar [type=submit]").textContent = c === "torneio" ? "Criar torneio" : "Criar sala";
  });
  escolherChip(tipo);
  trocarTime($("#mn-criar"));
  $("#mn-criar").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!(await antesDeEnviar(e.target))) return;
    const botao = e.target.querySelector("[type=submit]");
    botao.disabled = true;
    const c = marcado(contra, "contra");
    const publica = c !== "bot" && marcado(tipo, "tipo") === "publica";
    if (c === "torneio") {
      const id = await criarTorneioNovo(botao, { apelido: $("#mn-apelido").value.trim(), time: meuTime, publica });
      if (id) location.href = `/jogos/garrincha/t/${id}`;
      return;
    }
    const { status, dados } = await postar("/salas", { apelido: $("#mn-apelido").value.trim(), time: meuTime, bot: c === "bot" ? marcado($("#mn-nivel"), "nivel") : null, publica });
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
    $("#mn-tipo-sala").textContent = publica ? PUBLICA_TXT : PRIVADA_TXT;
    history.replaceState(null, "", `/jogos/garrincha/s/${SALA}`);
    conectar();
  });
}

function telaEntrar(erro = "") {
  if (TORNEIO && !meuTime) return telaEscolha();
  tela = "entrar";
  palcoCena.hidden = true;
  palco.innerHTML = htmlQuadro({
    form: "mn-entrar",
    titulo: TORNEIO ? "Entrar no torneio" : "Entrar na sala",
    modo: "Garrincha",
    passo: TORNEIO ? 2 : "",
    placa: TORNEIO ? placaTime(TIME[meuTime]) : placaCodigo(SALA),
    cabeca: "Quem é você",
    corpo: `<p>${TORNEIO ? (PUBLICA ? "Torneio público do Garrincha: escolha um apelido e entre." : "Te chamaram para um torneio do Garrincha. Escolha um apelido e peça para entrar: o dono aceita.") : PUBLICA ? "Sala pública: escolha um apelido e entre. Os times vocês escolhem juntos, já na sala." : "Te chamaram para um Garrincha. Escolha um apelido e peça para entrar: quem criou a sala aceita."}</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
      <p class="pr-erro" role="alert"${erro ? "" : " hidden"}>${esc(erro)}</p>`,
    rodape: `${TORNEIO ? TROCAR : ""}<button class="sl-btn cheio" type="submit">${PUBLICA ? "Entrar" : "Pedir para entrar"}</button>`,
  });
  if (TORNEIO) trocarTime($("#mn-entrar"));
  $("#mn-entrar").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!(await antesDeEnviar(e.target))) return;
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
    if (status === 409 && TORNEIO) return aviso("O torneio já começou", ERROS[dados?.erro] || "Não dá mais para entrar neste torneio.");
    if (status === 409) return telaAssistir("A sala já tem dois jogadores. Dá para assistir da arquibancada.");
    if (status === 404) return aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
    botao.disabled = false;
    const p = $(".pr-erro");
    p.textContent = ERROS[dados?.erro] || "Não deu para entrar. Tente de novo.";
    p.hidden = false;
  });
}

// The stands (arquibancada.js): a nickname, and a private room's link is enough; a public room
// asks the players.
function telaAssistir(nota = "") {
  tela = "assistir";
  palcoCena.hidden = true;
  palco.innerHTML = palco.__html = htmlAssistir({ publica: PUBLICA, nota, modo: "Garrincha", sala: SALA });
  $("#mn-assistir").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!(await antesDeEnviar(e.target))) return;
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
    p.textContent = erroAssistir(dados);
    p.hidden = false;
  });
}
function telaPedidoEspectador() {
  tela = "pedido";
  palcoCena.hidden = true;
  if (palco.__html !== HTML_PEDIDO) palco.innerHTML = palco.__html = HTML_PEDIDO;
}
function telaArquibancada(titulo, texto) {
  tela = "arquibancada";
  palcoCena.hidden = true;
  sairBox.hidden = false;
  const html = htmlEntrePartidas(titulo, texto);
  if (palco.__html !== html) palco.innerHTML = palco.__html = html;
}
const arquibancada = criarCaixa(palco, acao);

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
  palco.innerHTML = htmlQuadro({ papel: "alert", titulo: "Aviso", modo: "Garrincha", cabeca: titulo, corpo: `<p>${esc(texto)}</p>`, rodape: `<a class="sl-btn cheio" href="/jogos/garrincha">Nova sala</a>` });
}

function telaEspera() {
  tela = "espera";
  palcoCena.hidden = true;
  const link = `${linkDa(SALA)}?de=convite`;
  const zap = `https://wa.me/?text=${encodeURIComponent(`Bora um Garrincha na Geral? Do meio-campo ao gol, eu contra você: ${link}`)}`;
  const html = htmlQuadro({
    titulo: "Esperando",
    modo: `Garrincha · Sala ${SALA.toUpperCase()}`,
    placa: placaCodigo(SALA),
    cabeca: "Chame o adversário",
    corpo: `<p>Mande o link, ou passe o código: quando a outra pessoa entrar, vocês escolhem os times e a partida começa.</p>
      <div class="link"><code>${esc(link)}</code></div>
      ${caixaPedido()}
      <p class="fine">${est.publica ? PUBLICA_TXT : "Só entra quem tem o link ou o código, e você aprova."} A sala fecha se ficar 10 minutos sem ninguém.</p>`,
    rodape: `<a class="sl-btn" href="${zap}" target="_blank" rel="noopener">Mandar no Zap</a><button class="sl-btn cheio" type="button" id="mn-copiar">Copiar link</button>`,
  });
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
  const html = htmlQuadro({
    papel: "status",
    titulo: "Pedido enviado",
    modo: "Garrincha",
    placa: placaCodigo(SALA),
    cabeca: "Esperando a resposta",
    corpo: `<p>Você pediu para entrar como <b>${esc(est.apelido)}</b>. Agora é com <b>${esc(est.anfitriao)}</b>: ${TORNEIO ? "quando aceitar, você entra na lista do torneio." : "quando aceitar, vocês escolhem os times aqui."}</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>`,
  });
  if (palco.__html !== html) palco.innerHTML = palco.__html = html;
}

const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

// ---- the match ---------------------------------------------------------------------------------
function faixaStrip() {
  if (assistindo()) return `<div class="mn-strip board"><span class="lamp">Arquibancada · Posse ${est.posse}</span><span class="lamp mn-contra">${esc(nome(0))} × ${esc(nome(1))}</span></div>`;
  const voce = est.papel === "atacante" ? "Você ataca" : est.papel === "defensor" ? "Você defende" : "";
  const o = outro();
  const linhas = [];
  if (o && o.saiu) linhas.push(`${esc(o.apelido)} saiu da sala.`);
  else if (o && !o.presente) linhas.push(`${esc(o.apelido)} caiu. Se não voltar em 30 segundos, perde por W.O.`);
  return `<div class="mn-strip board"><span class="lamp">Posse ${est.posse} · ${voce}</span><span class="lamp mn-contra">contra ${esc(o ? o.apelido : "")}${o?.time_nome ? ` (${esc(o.time_nome)})` : ""}</span></div>${linhas.map((l) => `<p class="mn-alerta">${l}</p>`).join("")}`;
}

function placar() {
  cena.placar({
    nomes: est.jogadores.map((j) => (j.time_nome ? { time: j.time_nome, apelido: j.apelido } : j.apelido)),
    series: est.serie,
    gols: est.placar,
  });
}

/**
 * The match's stadium (visual-jogador.js), the same in both browsers: its shape, sky and crowd,
 * and behind the goal the home fans of one of the two clubs, with their banners.
 */
function estadio(partida) {
  const e = estadioDaPartida(`${SALA}:${partida}`, est.jogadores.map((j) => j.time));
  const dono = est.jogadores.find((j) => j.time === e.dono);
  return { ...e, faixas: dono?.time_nome ? [dono.time_nome.toUpperCase(), "GERAL", "GARRINCHA"] : ["GERAL"] };
}

/**
 * The attacker's team for the attacker (the idol whose turn it is, or a different look each possession), the defender's for
 * his two men (numbers 3 and 4) and his keeper (the 1): derived from the room and the
 * possession, so both browsers show the same men.
 */
function vestir() {
  const a = est.jogadores[est.atacante];
  const d = est.jogadores[1 - est.atacante];
  if (!a || !d) return;
  const vaga = 1 - est.atacante;
  cena.estadio(estadio(est.partida));
  cena.vestir({
    atacante: { time: a.time, uniforme: a.uniforme, visual: batedor(a.idolos, Math.floor((est.posse - 1) / 2), visual(`${SALA}:${est.partida}`, est.posse)) },
    zagueiros: [0, 1].map((i) => ({ time: d.time, uniforme: d.uniforme, visual: visual(`${SALA}:zagueiro:${vaga}:${d.time}`, i), numero: 3 + i })),
    bloqueio: [2, 3].map((i) => ({ time: d.time, uniforme: d.uniforme, visual: visual(`${SALA}:zagueiro:${vaga}:${d.time}`, i), numero: [2, 6][i - 2] })),
    goleiro: { time: d.time, uniforme: d.uniforme, visual: { ...visual(`${SALA}:goleiro:${vaga}:${d.time}`, 0, "goleiro"), jeito: jeito(`${SALA}:${est.partida}`, est.posse, "goleiro") } },
  });
}

/** The moment the scene draws: the possession's duels and the phase, on this page's clock. */
function momento() {
  const fase = est.fase;
  const dur = fase === "drible" ? DRIBLE_MS : DUELO_MS;
  const m = { chave: posseDe(est), papel: papelDaCena(), duelos: est.duelos, bloqueio: est.bloqueio ?? [], limpo: est.limpo, fase, inicio: est.prazo ? local(est.prazo) - dur : performance.now() };
  if (fase === "resultado") {
    m.chute_em = est.chute_em ? local(est.chute_em) : performance.now();
    m.lance = est.ultimo;
    m.ate = est.prazo ? local(est.prazo) : null;
    m.inicio = m.chute_em - 2500; // (sala.py CORRIDA)
  }
  return m;
}

/** Sends a choice; refused for a reason other than "too late", the scene asks again. */
async function enviar(k, tipo, dados) {
  let status = await acao(tipo, dados);
  for (let i = 0; status === 429 && i < 3; i++) {
    await new Promise((r) => setTimeout(r, 350));
    if (pedido !== k) return;
    status = await acao(tipo, dados);
  }
  if ([204, 409, 403, 404].includes(status)) return;
  setTimeout(() => {
    if (pedido === k) {
      pedido = "";
      render();
    }
  }, 400);
}

async function pedirEscolha(k) {
  pedido = k;
  const segundos = restam();
  if (est.fase === "duelo") {
    const v = await cena.pedirDuelo({ segundos });
    if (v && pedido === k) enviar(k, v.drible ? "drible" : "bote", v);
    return;
  }
  if (est.papel === "atacante") {
    const limpo = Boolean(est.limpo);
    const faixa = (alvo) => {
      const meia = (larguraFaixa(alvo) + (limpo ? FAIXA_LIMPO : 0)) / 2;
      return [500 - meia, 500 + meia];
    };
    const v = await cena.pedirChute({ faixa, limpo, segundos });
    if (v && pedido === k) enviar(k, "chute", v);
  } else {
    const v = await cena.pedirDefesa({ segundos });
    if (v && pedido === k) enviar(k, "defesa", v);
  }
}

function telaJogo() {
  const deRevanche = tela === "fim" || tela === "selecao" || tela === "torneio"; // back up to the scene
  if (tela !== "jogo") {
    tela = "jogo";
    palco.innerHTML = palco.__html = "";
  }
  garantirCena();
  if (deRevanche) {
    cena.reiniciar();
    palcoCena.scrollIntoView({ block: "start", behavior: suave() });
  }
  sairBox.hidden = false;
  const strip = faixaStrip();
  if (palco.__html !== strip) palco.innerHTML = palco.__html = strip;
  vestir();
  if (est.fase === "apresentacao") {
    // the match's presentation, both browsers at once (garrincha-cena.js apresentar)
    const ate = local(est.prazo);
    cena.estadio(estadio(est.partida));
    const lados = est.jogadores.map((j) => ({ escudo: TIME[j.time]?.escudo, nome: j.time_nome || j.apelido, apelido: j.time_nome ? j.apelido : "" }));
    cena.apresentar({ inicio: ate - APRESENTACAO_MS, ate, lados, estadio: NOMES_ESTADIO[estadio(est.partida).forma], papel: papelDaCena() });
    placar();
    return;
  }
  cena.mostrar(momento()); // first: the board waits for the kick it sets up
  placar();
  const fase = est.fase;
  const k = `${posseDe(est)}:${est.duelos.length}:${fase}`;
  if (assistindo()) {
    const a = nome(est.atacante);
    const d = nome(1 - est.atacante);
    cena.dica(fase === "duelo" ? `${a} contra a marcação de ${d}` : fase === "chute" ? `${a} na cara do gol` : "");
  } else if (fase === "duelo" || fase === "chute") {
    if (!est.travou.voce) {
      if (pedido !== k) pedirEscolha(k);
    } else {
      const quem = nome(1 - est.voce);
      cena.dica(`Esperando ${quem} escolher`);
    }
  } else {
    // the server decided (both locked, or the deadline): a choice still on screen goes
    pedido = "";
    cena.cancelar();
    cena.dica("");
  }
  const o = outro();
  if (o && (o.saiu || !o.presente)) cena.dica(o.saiu ? `${o.apelido} saiu da sala` : `${o.apelido} caiu · 30 s pra voltar`);
}

// ---- the end: súmula and rematch ------------------------------------------------------------
let sumulaCarregada = "";
let festejando = false;
async function telaFim() {
  const primeira = tela !== "fim";
  tela = "fim";
  sairBox.hidden = true;
  pedido = "";
  if (cena && primeira) {
    cena.reiniciar();
    cena.dica("");
    const venceu = est.vencedor;
    const campeao = venceu === null ? null : est.jogadores[venceu];
    if (TORNEIO && assistindo() && !vendoAFinal()) cena.letreiro("FIM DE JOGO");
    else if (TORNEIO && !assistindo() && !naFinal()) cena.letreiro(venceu === est.voce ? "CLASSIFICADO" : "ELIMINADO");
    else if (campeao)
      cena.festejar({
        time: campeao.time,
        uniforme: campeao.uniforme,
        nome: campeao.time_nome || campeao.apelido,
        semente: `${SALA}:${est.partida}`,
        idolos: campeao.idolos,
        goleiro: `${SALA}:goleiro:${venceu}:${campeao.time}`,
      });
    else cena.letreiro("FIM DE JOGO");
    festejando = Boolean(campeao);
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
    if (!assistindo()) import("/static/geral/ganho.js").then((g) => g.mostrarGanho($("#mn-revanche"), `garrincha/${est.sumula}`));
    try {
      const r = await fetch(`/jogos/garrincha/s/${est.sumula}`, { cache: "no-store" });
      const doc = new DOMParser().parseFromString(await r.text(), "text/html");
      const s = doc.getElementById("gr-sumula");
      if (s) $(".mn-sumula-viva").innerHTML = s.innerHTML;
      for (const nova of palco.querySelectorAll('a[href="/jogos/garrincha"]')) nova.addEventListener("click", irParaNovaSala);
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
      $(".mn-sumula-viva").innerHTML = `<p class="fine">A súmula fica em <a href="/jogos/garrincha/s/${esc(est.sumula)}">${esc(linkDa(est.sumula))}</a>.</p>`;
    }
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
async function irParaNovaSala(e) {
  e.preventDefault();
  if (!eu?.espectador) await acao("sair");
  esquecer();
  location.href = "/jogos/garrincha";
}

// ---- the team selection (selecao.js): both in the room, before each match --------------------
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
  ? criarTorneio({ el: document.getElementById("mn-torneio"), sala: SALA, eu: () => eu?.jogador, link: linkDa(SALA), times: TIMES, acao, aoNovo: novoTorneio, jogo: "garrincha" })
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
  pedido = "";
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
  const caminho = TORNEIO ? "/salas" : "/torneios/salas"; // from /jogos/garrincha: the tournament's API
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
  location.href = `/jogos/garrincha/t/${id}`;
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
  if (tipo === "recusado") {
    esquecer();
    if (eu?.espectador) return aviso("Pedido recusado", "Os jogadores preferiram jogar sem plateia desta vez.");
    return aviso("Pedido recusado", "Quem criou a sala não aceitou desta vez. Sem problema: crie a sua sala e chame alguém.");
  }
  if (tipo === "chave") {
    if (!est) return;
    est.torneio = d;
    return mostrarTorneio();
  }
  if (tipo === "novo_torneio") return torneio?.novo(d.id);
  if (tipo !== "estado") return; // every `estado` carries the duels, the lance and the clock
  trocouDeJogo(d);
  est = d;
  if (est.jogadores?.[1 - est.voce]?.bot) $("#mn-tipo-sala").textContent = "Partida contra o bot."; // not "private"
  recebido = performance.now();
  tentativas = 0;
  arquibancada.mostrar(est);
  if (assistindo()) chat.mostrar(est.fase !== "espectador_pedido"); // talks once let in
  else chat.mostrar(!est.jogadores?.[1 - est.voce]?.bot || Boolean(est.espectadores?.length)); // the bot does not talk
  render();
}

const EVENTOS = ["chat", "estado", "duelo", "finalizacao", "fim", "recusado", "chave", "novo_torneio"];
async function conectar() {
  pararFonte();
  chat.mostrar(true);
  if (!est) {
    escolha.esconder(); // the grid's arrow keys go with the form
    palco.innerHTML = palco.__html = htmlQuadro({ papel: "status", titulo: "Conectando", modo: "Garrincha", placa: placaCodigo(SALA), cabeca: "Só um instante", corpo: "<p>Entrando na sala.</p>" });
  }
  try {
    await carregar3d();
  } catch (erro) {
    console.error("3D:", erro);
    return aviso("Não deu para carregar o jogo", "Confira a internet e recarregue a página: seu lugar na sala continua guardado.");
  }
  if (!eu || tela === "aviso") return; // gave up while it loaded
  pararFonte(); // another try may have connected meanwhile
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  for (const t of EVENTOS) {
    fonte.addEventListener(t, (e) => {
      try {
        receber(t, JSON.parse(e.data));
      } catch (erro) {
        console.error("garrincha:", t, erro);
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

let checando = false;
let tentativas = 0;
function reconectar() {
  const espera = Math.min(30000, 1000 * 2 ** tentativas);
  tentativas++;
  cena?.dica("Reconectando…");
  setTimeout(() => {
    checando = false;
    if (tela !== "aviso") conectar();
  }, espera);
}
// A cheap authenticated call with no effect: an empty side is refused (409 or 422) while my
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
    const r = await fetch(`/jogos/garrincha/${PAG}/${SALA}`, { cache: "no-store" });
    const html = await r.text();
    if (r.status === 404) {
      esquecer();
      aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
    } else if (/id="(gr|mn)-sumula"/.test(html)) {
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
  location.href = "/jogos/garrincha";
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
setTimeout(() => carregar3d().catch(() => {}), 0); // after the first screen; `conectar` tells of a failure
