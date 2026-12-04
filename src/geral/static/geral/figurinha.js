// Figurinha: the page. Every screen is drawn from the server's `estado` (geral/games/figurinha/
// sala.py foto): create, join, waiting, the shop, the round's results and the end. The server
// decides everything; the page only shows it and sends the moves (docs/features/figurinha.md).
import { cartaHtml, depoisDaQueda, esc, fundeCom, inicioDosLances, narracao, nomeCurto, selos, seletorDoFoco } from "/static/geral/figurinha-ui.js";
import { criarCena } from "/static/geral/figurinha-cena.js";
import { roteiro } from "/static/geral/roteiro-lance.js";
import { corDoClube, retrato } from "/static/geral/retrato-3d.js";

const raiz = document.getElementById("figurinha");
const API = "/api/jogos/figurinha";
let SALA = raiz.dataset.sala;
const PUBLICA = !!raiz.dataset.publica;
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const palco = document.getElementById("palco");
const CLUBES = JSON.parse(document.getElementById("fg-clubes").textContent);
const $ = (s, el = document) => el.querySelector(s);
const NUMERO = { GOL: 1, ZAG: 4, LAT: 2, MEI: 8, ATA: 9 }; // the portrait's shirt number by position
const VIDAS = 3; // torneio.py VIDAS
const MAX_LANCES = 4; // the round's moments on screen (mockup 4, dev 2026-12-04)
const ERROS = {
  "sem moedas": "Sem moedas para isso.",
  "sem vaga: venda uma figurinha antes": "Sem vaga: venda uma figurinha antes.",
  "eliminated": "Você foi eliminado: agora é só torcer.",
  "waiting for a second player": "Espere mais alguém entrar.",
  "nickname already in the room": "Esse apelido já está na sala.",
  "nickname must have 2 to 16 characters": "O apelido tem de 2 a 16 letras.",
  "nickname not allowed": "Esse apelido não vale.",
  "the game already started": "Essa sala já começou. Crie outra!",
  "room is full": "A sala está cheia.",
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
    return { ok: false, status: 0, json: { erro: "Sem conexão. Tente de novo." } };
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
let revelado = null; // the key of the round whose 3D lances already ended (its result may show)
const restam = () => (est?.prazo ? Math.max(0, (Date.parse(est.prazo) - Date.parse(est.agora) - (performance.now() - recebido)) / 1000) : 0);
const relogio = () => {
  const s = Math.ceil(restam());
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

function conectar() {
  fonte?.close();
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
/** Lives on screen: during the round, the ones before it until my match is over (no spoiler). */
const vidasDe = (j) => (est.fase === "partida" && !revelada() ? j.vidas_antes : j.vidas);

function placar(extra = "") {
  const moedas = est.fase === "loja" ? `<div class="fg-g"><span class="rot">MOEDAS</span><span class="fg-moedas">${"<i></i>".repeat(est.mesa.moedas)}${'<i class="off"></i>'.repeat(Math.max(0, 10 - est.mesa.moedas))}</span><span class="lamp">${est.mesa.moedas}</span></div>` : "";
  return `<div class="fg-placar board">
    <div class="fg-g"><span class="rot">RODADA</span><span class="lamp">${est.rodada}/8</span></div>
    ${moedas}
    <div class="fg-g"><span class="rot">VIDAS</span>${coracoes(vidasDe(eu_()))}</div>
    ${extra}
    <div class="fg-g fg-dir"><span class="rot">${est.fase === "loja" ? "LOJA FECHA EM" : "PRÓXIMA LOJA EM"}</span><span class="lamp" id="fg-relogio">${relogio()}</span></div>
  </div>`;
}

function sala() {
  return `<div class="fg-painel fg-sala"><h2>A SALA</h2><ul>${est.jogadores
    .map((j, i) => `<li class="${i === est.voce ? "eu" : ""} ${vidasDe(j) <= 0 ? "fora" : ""}">${esc(j.apelido)}${i === est.voce ? " (você)" : ""}${j.bot ? " · bot" : ""}${j.saiu ? " · saiu" : ""}${vidasDe(j) <= 0 ? " · eliminado" : est.fase === "loja" && j.pronto && !j.bot ? ' <span class="ok">PRONTO</span>' : ""}<span class="v">${"♥".repeat(Math.max(0, vidasDe(j)))}</span></li>`)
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

function telaCriar() {
  palco.innerHTML = `<div class="espera so"><form class="ticket" id="fg-criar">
    <h2>Nova sala</h2>
    <p>Monte o seu time de figurinhas rodada a rodada e enfrente os amigos. Ganha quem sobrar.</p>
    <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" spellcheck="false" placeholder="Como a turma te chama"></label>
    <fieldset class="campo-f"><legend>Jogar</legend><div class="chips" id="fg-contra">${chips("contra", { amigos: "Online", bot: "Contra 3 bots" }, "amigos")}</div></fieldset>
    <fieldset class="campo-f" id="fg-nivel-campo" hidden><legend>Dificuldade</legend><div class="chips" id="fg-nivel">${chips("nivel", { facil: "Fácil", dificil: "Difícil" }, "facil")}</div></fieldset>
    <fieldset class="campo-f" id="fg-tipo-campo"><legend>Quem entra</legend><div class="chips" id="fg-tipo">${chips("tipo", { privada: "Privada", publica: "Pública" }, "privada")}</div>
      <p class="fine">Privada: só com o link ou o código, até 8 pessoas entram direto. Pública: também aparece nas salas abertas.</p></fieldset>
    <p class="pr-erro" role="alert" hidden></p>
    <button class="btn lamp-btn" type="submit">Criar sala</button>
  </form>
  <form class="ticket codigo-form" method="get" action="/jogos/figurinha/entrar"><h2>Tem um código?</h2>
    <p>Te passaram o código da sala? Digite e entre.</p>
    <div class="link"><input name="codigo" maxlength="9" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="K7M2QX" aria-label="Código da sala"><button class="btn" type="submit">Entrar</button></div></form></div>`;
  const form = $("#fg-criar");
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
    const bot = marcado(contra, "contra") === "bot";
    const r = await postar("/salas", { apelido: form.apelido.value, bot: bot ? marcado($("#fg-nivel"), "nivel") : null, publica: !bot && marcado($("#fg-tipo"), "tipo") === "publica" });
    if (!r.ok) return mostrarErro(form, r);
    // no reload: the token stays in this page even when the storage is blocked
    SALA = r.json.id;
    eu = { jogador: r.json.jogador, token: r.json.token };
    gravar(SALA, eu);
    history.replaceState(null, "", `/jogos/figurinha/s/${SALA}`);
    $("[data-salas-abertas]")?.remove();
    conectar();
    desenhar();
  });
}

function mostrarErro(form, r) {
  const p = $(".pr-erro", form);
  p.textContent = ERROS[r.json?.erro] ?? r.json?.erro ?? "Não deu certo. Tente de novo.";
  p.hidden = false;
}

function telaEntrar(motivo = "") {
  palco.innerHTML = `<div class="espera so"><form class="ticket" id="fg-entrar">
    <h2>Entrar na sala ${esc(SALA.toUpperCase())}</h2>${motivo ? `<p>${esc(motivo)}</p>` : ""}
    <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" spellcheck="false"></label>
    <p class="pr-erro" role="alert" hidden></p>
    <button class="btn lamp-btn" type="submit">Entrar</button></form></div>`;
  const form = $("#fg-entrar");
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const r = await postar(`/salas/${SALA}/entrar`, { apelido: form.apelido.value });
    if (!r.ok) return mostrarErro(form, r);
    eu = { jogador: r.json.jogador, token: r.json.token };
    gravar(SALA, eu);
    conectar();
    palco.innerHTML = '<p class="fg-carregando">Entrando…</p>';
  });
}

function telaEspera() {
  const link = `${PUBLICO}/jogos/figurinha/s/${SALA}`;
  const presentes = est.jogadores.filter((j) => !j.saiu).length;
  const anfitriao = est.voce === est.anfitriao;
  palco.innerHTML = `<div class="espera">
    <div class="ticket"><h2>Chame a turma</h2><p>Mande o link ou o código: até 8 pessoas.</p>
      <div class="link"><input readonly value="${esc(link)}" aria-label="Link da sala"></div>
      <p class="fg-codigo">Código <b>${esc(SALA.toUpperCase())}</b></p>
      <div class="acoes"><button class="btn secondary" type="button" data-copiar="${esc(link)}">Copiar link</button>
      <a class="btn secondary" href="https://wa.me/?text=${encodeURIComponent(`Bora de Figurinha? ${link}`)}" target="_blank" rel="noopener">Mandar no Zap</a></div></div>
    <div class="ticket"><h2>Na sala (${presentes}/8)</h2><ul class="fg-lista">${est.jogadores.map((j, i) => (j.saiu ? "" : `<li>${esc(j.apelido)}${i === est.anfitriao ? " · anfitrião" : ""}${i === est.voce ? " (você)" : ""}</li>`)).join("")}</ul>
      ${anfitriao ? `<button class="btn lamp-btn" type="button" data-acao="comecar" ${presentes < 2 ? "disabled" : ""}>Começar</button>${presentes < 2 ? '<p class="fine">Precisa de pelo menos 2.</p>' : ""}` : `<p>Esperando ${esc(nome(est.anfitriao))} começar.</p>`}
      ${aviso ? `<p class="pr-erro" role="alert">${esc(aviso)}</p>` : ""}</div></div>`;
}

function vagaHtml(lugar, i, e) {
  const marcada = sel && sel[0] === lugar && sel[1] === i;
  const c = e && est.cartas[e.carta];
  const rotulo = lugar === "time" && i === 0 ? "GOL" : "";
  return `<button type="button" class="fg-vaga ${marcada ? "marcada" : ""} ${lugar === "time" && i === 0 ? "fg-gol" : ""}" data-vaga="${lugar},${i}" aria-pressed="${marcada}" aria-label="${c ? esc(nomeCurto(c.nome)) : "vaga livre"}${rotulo ? " no gol" : ""}">
    ${rotulo ? `<span class="fg-rot">${rotulo}</span>` : ""}${c ? `<span class="fg-mini">${carta(c, { estrelas: e.estrelas })}</span>` : '<span class="fg-vazia">VAGA</span>'}</button>`;
}

function telaLoja() {
  const m = est.mesa;
  const fora = eu_().vidas <= 0;
  const oferta = m.loja
    .map((id, i) => {
      if (!id) return '<div class="fg-oferta fg-comprada"><span>COMPRADA</span></div>';
      const c = est.cartas[id];
      return `<div class="fg-oferta">${carta(c, { funde: fundeCom(m, id) })}<button class="btn lamp-btn fg-comprar" type="button" data-comprar="${i}" ${fora || m.moedas < c.preco ? "disabled" : ""}>Comprar · ${c.preco}</button></div>`;
    })
    .join("");
  const naVaga = sel && (sel[0] === "time" ? m.time : m.banco)[sel[1]];
  const vendida = naVaga ? est.cartas[naVaga.carta] : null;
  const selosHtml = selos(m.time, est.cartas, CLUBES).map((s) => `<span class="fg-chip ${s.aceso ? "on" : ""}">${esc(s.texto)}</span>`).join("");
  palco.innerHTML = `${placar()}
  <div class="fg-grade"><div>
    ${fora ? '<p class="fg-fora">Você foi eliminado: acompanhe a sala e converse no chat.</p>' : ""}
    <div class="fg-painel"><h2>PACOTINHO DA RODADA <small>o preço vai pela força: 2 a 4, lenda 5</small></h2>
      <div class="fg-pacote">${oferta}</div>
      ${aviso ? `<p class="fg-aviso" role="alert">${esc(aviso)}</p>` : ""}
      <div class="fg-acoes" ${fora ? "hidden" : ""}><button class="btn secondary" type="button" data-acao="trocar_loja" ${m.moedas < 1 ? "disabled" : ""}>↻ Novo pacotinho · 1</button>
        <button class="btn fg-pronto" type="button" data-acao="pronto" ${eu_().pronto ? "disabled" : ""}>${eu_().pronto ? "Esperando a sala" : "Pronto ▸"}</button></div></div>
    <div class="fg-painel"><h2>SEU TIME <small>toque na figurinha e depois na vaga; a da área é o goleiro</small></h2>
      <div class="fg-time"><div class="fg-campo"><div class="fg-meio"></div><div class="fg-area"></div>
        <div class="fg-linha">${[1, 2, 3, 4].map((i) => vagaHtml("time", i, m.time[i])).join("")}</div>
        <div class="fg-goleiro">${vagaHtml("time", 0, m.time[0])}</div></div>
      <div class="fg-banco"><span class="rot">BANCO</span>${[0, 1, 2].map((i) => vagaHtml("banco", i, m.banco[i])).join("")}</div></div>
      ${barras(est.setores)}
      <div class="fg-chips">${selosHtml}<button class="fg-chip fg-vender" type="button" data-acao="vender" ${vendida && !fora ? "" : "disabled"}>VENDER${vendida ? ` · +${Math.floor(vendida.preco / 2)}` : ""}</button></div></div>
  </div>${sala()}</div>`;
}

// ---- the round's lances in 3D (figurinha-cena.js), kept across redraws of the same round ----
let cena3d = null; // {chave, el, api, faixa: () => void (redraws what is over it)}
let sem3d = false; // the renderer failed once: this page shows the lances as a list
const temWebGL = (() => {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
})();
const meuJogo = () => est.resultados.find((r) => r.a === est.voce || r.b === est.voce);
const chaveDoJogo = (r) => `${SALA}:${est.partida}:${est.rodada}:${r.a}:${r.b}`;
const em3dDe = (r) => Boolean(r && temWebGL && !sem3d && r.times && r.camisas);
/** My match's result may show: it ended on screen, or there is no scene to wait for. */
function revelada() {
  const meu = meuJogo();
  return !em3dDe(meu) || revelado === chaveDoJogo(meu);
}

// ---- each sector's strength (forca_do_time.py): what the goalkeeper, the defence, the midfield
// and the attack are worth, so the shop says what is missing and the result why it went that way
const SETORES = [["goleiro", "GOL", 99], ["defesa", "DEF", 200], ["meio", "MEI", 200], ["ataque", "ATA", 200]];
function barras(meu, deles = null) {
  const barra = (v, max) => `<span class="fg-barra"><i style="width:${Math.min(100, (100 * v) / max)}%"></i></span><b class="lamp">${Math.round(v)}</b>`;
  return `<div class="fg-setores ${deles ? "dois" : ""}">${SETORES.map(([k, rot, max]) => `<div class="${meu[k] ? "" : "zero"}"><span class="rot">${rot}</span>${barra(meu[k], max)}${deles ? barra(deles[k], max) : ""}</div>`).join("")}
    <p class="fine">GOL segura os chutes · MEI decide quem ataca · ATA contra DEF decide o gol</p></div>`;
}
function largarCena() {
  cena3d?.api.destruir();
  cena3d = null;
}
/** The lances shown (the mockup's 3–4: goals first, then abilities and the post), in minute order. */
function decisivosDe(r) {
  const peso = (l) => (l.tipo === "gol" ? 0 : l.habilidade ? 1 : l.tipo === "trave" ? 2 : 3);
  return [...r.lances].sort((x, y) => peso(x) - peso(y)).slice(0, MAX_LANCES).sort((x, y) => x.minuto - y.minuto);
}
function placarAte(r, lance) {
  const gols = [0, 0];
  for (const l of r.lances) if (l.minuto < lance.minuto && l.tipo === "gol") gols[l.time] += 1;
  return gols;
}
function montarCena(slot, r, decisivos) {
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
  const itens = decisivos
    .map((l, i) => {
      const [ataque, defesa] = l.time === 0 ? [r.times[0], r.times[1]] : [r.times[1], r.times[0]];
      const kits = { ataque: r.camisas[l.time], defesa: r.camisas[1 - l.time] };
      return { roteiro: roteiro(l, ataque, defesa, est.cartas, `${chave}:${i}`), kits, lance: l };
    })
    .filter((it) => it.roteiro.chute.de); // nobody to shoot (an empty side): not on screen
  let api;
  try {
    api = criarCena(el, { aoLance: (i) => mostrarLance(r, itens[i].lance, i, itens.length) });
  } catch {
    // WebGL refused after all (a blocked driver, a lost context): the list instead
    sem3d = true;
    return desenhar();
  }
  cena3d = { chave, el, api, faixa: () => {} };
  api.tocar(itens, { desde: inicioDosLances(est, recebido), cartas: est.cartas }).then(() => {
    if (cena3d?.chave !== chave) return;
    cena3d.faixa = () => mostrarFim(r);
    revelado = chave;
    desenhar(); // the side panel and the lives now show the result
  });
}
function mostrarLance(r, l, i, n) {
  if (cena3d) cena3d.faixa = () => mostrarLance(r, l, i, n);
  const sobre = cena3d?.el.closest(".fg-palco3d");
  if (!sobre) return;
  const [ga, gb] = placarAte(r, l);
  $(".fg-m3d", sobre).innerHTML = `<span>${esc(nome(r.a))}</span><span class="lamp">${ga}</span><span class="min">${l.minuto}'</span><span class="lamp">${gb}</span><span>${esc(nome(r.b))}</span>`;
  const c = l.autor && est.cartas[l.autor];
  const hab = l.habilidade && est.cartas[l.habilidade]?.habilidade?.texto;
  $(".fg-autor", sobre).innerHTML = `${c ? `<span class="fg-mini">${carta(c)}</span>` : ""}<div class="fg-fala"><b>${esc(c ? nomeCurto(c.nome) : "")}${c ? ", " : ""}${l.minuto}'</b><span>${esc(oQue(narracao(l, est.cartas)))}</span>${hab ? `<span class="fg-hab-lance">★ ${esc(hab)}</span>` : ""}</div>`;
  sobre.querySelectorAll(".fg-tl i").forEach((el, k) => el.classList.toggle("on", k === i));
  sobre.querySelectorAll(".fg-tl i").forEach((el, k) => el.classList.toggle("ja", k < i));
  $(".fg-pular", sobre).hidden = i >= n - 1;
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
  $(".fg-pular", sobre).hidden = true;
  sobre.querySelectorAll(".fg-tl i").forEach((el) => el.classList.replace("on", "ja"));
  $(".fg-m3d", sobre).innerHTML = `<span>${esc(nome(r.a))}</span><span class="lamp">${r.placar[0]}</span><span class="min">FIM</span><span class="lamp">${r.placar[1]}</span><span>${esc(nome(r.b))}</span>${r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : ""}`;
  const lado = r.a === est.voce ? 0 : 1;
  const venceu = r.vencedor === lado;
  $(".fg-apito", sobre).innerHTML = `<b>FIM DE JOGO</b><span class="lamp">${r.placar[0]} × ${r.placar[1]}</span>${r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : ""}<span class="${venceu ? "ganhou" : "perdeu"}">${venceu ? "VITÓRIA" : "DERROTA · −1 ♥"}</span><small>Próxima loja em <span class="fg-relogio-apito">${relogio()}</span></small>`;
  $(".fg-apito", sobre).hidden = false;
}

function telaPartida() {
  const meu = meuJogo();
  const outros = est.resultados.filter((r) => r !== meu);
  const aberto = revelada();
  const linha = (r) => {
    if (r === meu && !aberto) return `<div class="fg-jogo meu"><span>${esc(nome(r.a))}</span><span class="pl">em jogo</span><span class="d">${esc(nome(r.b))}</span></div>`;
    const [ga, gb] = r.placar;
    const venceu = (lado) => r.vencedor === lado;
    return `<div class="fg-jogo ${r === meu ? "meu" : ""}"><span class="${venceu(0) ? "" : "perdeu"}">${esc(nome(r.a))}</span><span class="pl">${ga} × ${gb}</span><span class="d ${venceu(1) ? "" : "perdeu"}">${esc(nome(r.b))}${r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : ""}</span></div>`;
  };
  let jogo = '<p class="fg-fora">Você está fora desta rodada: veja como foram os outros.</p>';
  const em3d = em3dDe(meu);
  if (em3d) {
    const decisivos = decisivosDe(meu);
    jogo = `<div class="fg-palco3d"><div id="fg-cena-slot"></div>
      <div class="fg-m3d board"></div><div class="fg-autor"></div>
      <div class="fg-tl">${decisivos.map((l) => `<i>${l.minuto}'${l.tipo === "gol" ? " GOL" : ""}</i>`).join("")}</div>
      <button type="button" class="fg-pular" data-acao="pular_lance">PULAR ▸▸</button>
      <div class="fg-apito" role="status" hidden></div></div>
      ${aberto && meu.lances.length > decisivos.length ? `<p class="fine fg-resto">+${meu.lances.length - decisivos.length} lances sem gol</p>` : ""}`;
  } else if (meu) {
    // the mockup's 3–4 moments: goals first, then abilities and the post, in minute order
    const peso = (l) => (l.tipo === "gol" ? 0 : l.habilidade ? 1 : l.tipo === "trave" ? 2 : 3);
    const decisivos = [...meu.lances].sort((x, y) => peso(x) - peso(y)).slice(0, MAX_LANCES).sort((x, y) => x.minuto - y.minuto);
    const resto = meu.lances.length - decisivos.length;
    jogo = `<div class="fg-marcador board"><span>${esc(nome(meu.a))}</span><span class="lamp">${meu.placar[0]} × ${meu.placar[1]}</span><span>${esc(nome(meu.b))}</span></div>
      <ol class="fg-lances">${decisivos
        .map((l) => {
          const c = l.autor && est.cartas[l.autor];
          const hab = l.habilidade && est.cartas[l.habilidade]?.habilidade?.texto;
          return `<li class="${l.tipo === "gol" ? "gol" : ""}">${c ? `<span class="fg-mini">${carta(c)}</span>` : ""}<div><b>${l.tipo === "gol" ? "GOL" : l.tipo === "trave" ? "TRAVE" : "DEFESA"} · ${esc(l.time === 0 ? nome(meu.a) : nome(meu.b))}</b><span>${esc(narracao(l, est.cartas))}</span>${hab ? `<span class="fg-hab-lance">★ ${esc(hab)}</span>` : ""}</div></li>`;
        })
        .join("")}</ol>${resto > 0 ? `<p class="fine fg-resto">+${resto} ${resto === 1 ? "lance" : "lances"} sem gol</p>` : ""}${meu.penaltis ? `<p class="fg-pen">Pênaltis: ${meu.penaltis[0]} × ${meu.penaltis[1]}</p>` : ""}`;
  }
  const vidas = est.jogadores
    .map((j, i) => {
      const perdeu = aberto && j.vidas_antes > j.vidas;
      return `<li>${esc(j.apelido)}<span><span class="v">${"♥".repeat(Math.max(0, vidasDe(j)))}</span>${perdeu ? '<span class="menos">−1</span>' : ""}</span></li>`;
    })
    .join("");
  palco.innerHTML = `${placar()}<div class="fg-grade"><div class="fg-painel">${jogo}</div>
    <div class="fg-painel fg-rodada"><h2>A RODADA</h2>${meu ? linha(meu) : ""}${outros.map(linha).join("")}<h2>VIDAS</h2><ul>${vidas}</ul>
    ${meu?.setores ? `<h2>SEU JOGO, SETOR A SETOR <small>você · ${esc(nome(meu.a === est.voce ? meu.b : meu.a))}</small></h2>${meu.a === est.voce ? barras(meu.setores[0], meu.setores[1]) : barras(meu.setores[1], meu.setores[0])}` : ""}</div></div>`;
  if (em3d) montarCena($("#fg-cena-slot"), meu, decisivosDe(meu));
}

function telaFim() {
  const ordem = est.jogadores.map((j, i) => ({ ...j, i })).sort((a, b) => (a.i === est.campeao ? -1 : b.i === est.campeao ? 1 : b.vidas - a.vidas || b.saldo - a.saldo || a.i - b.i));
  const campeao = est.campeao != null ? nome(est.campeao) : "";
  palco.innerHTML = `<div class="espera so"><div class="ticket fg-fim">
    <h2>${campeao ? `${esc(campeao)} levou a sala` : "Fim de jogo"}</h2>
    <ol class="fg-lista">${ordem.map((j) => `<li>${esc(j.apelido)}${j.i === est.voce ? " (você)" : ""} · ${j.vidas} ${j.vidas === 1 ? "vida" : "vidas"} · saldo ${j.saldo > 0 ? "+" : ""}${j.saldo}</li>`).join("")}</ol>
    <div class="acoes">${est.voce === est.anfitriao ? '<button class="btn lamp-btn" type="button" data-acao="revanche">Revanche</button>' : `<p>Esperando ${esc(nome(est.anfitriao))} pedir revanche.</p>`}
      ${est.sumula ? `<a class="btn secondary" href="/jogos/figurinha/s/${esc(est.sumula)}">Súmula</a>` : ""}<a class="btn secondary" href="/jogos/figurinha">Nova sala</a></div></div></div>`;
}

function desenhar() {
  // a redraw replaces the screen: the focused control (keyboard play) is found again after it
  const foco = document.activeElement && palco.contains(document.activeElement) ? seletorDoFoco(document.activeElement.dataset) : null;
  desenharTela();
  if (foco) palco.querySelector(foco)?.focus();
}

function desenharTela() {
  if (est?.fase !== "partida" && cena3d) largarCena();
  if (!SALA) return telaCriar();
  if (!eu) return telaEntrar();
  if (!est) {
    palco.innerHTML = '<p class="fg-carregando">Conectando…</p>';
    return;
  }
  ({ espera: telaEspera, loja: telaLoja, partida: telaPartida, fim: telaFim })[est.fase]?.();
}

// ---- moves -------------------------------------------------------------------------------------
palco.addEventListener("click", async (ev) => {
  const alvo = ev.target.closest("[data-acao],[data-comprar],[data-vaga],[data-copiar]");
  if (!alvo || alvo.disabled) return;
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
  if (tipo === "pular_lance") return cena3d?.api.pular();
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
setInterval(() => {
  if (est) document.querySelectorAll("#fg-relogio, .fg-relogio-apito").forEach((el) => (el.textContent = relogio()));
}, 250);

$("#fg-tipo-sala").textContent = SALA ? (PUBLICA ? "Sala pública: aparece nas salas abertas e qualquer um entra." : "Sala privada: entra quem tem o link ou o código.") : "Sala privada por padrão: entra quem tem o link ou o código.";
desenhar();
if (SALA && eu) conectar();
