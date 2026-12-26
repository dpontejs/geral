// Leilão: the page. Every screen is drawn from the server's `estado` (geral/games/leilao/sala.py
// foto): create, join, waiting, the sale, the round's matches and the end. The connection and the
// forms follow figurinha.js; the sticker and the cards' helpers are its figurinha-ui.js.
//
// The sale is the one screen that is never redrawn while it lasts: its nodes stay and only their
// text changes, or a bid arriving between a tap's down and up would swallow the tap.
import { cartaHtml, depoisDaQueda, entrosaCom, esc, nomeCurto, resultadoAberto, selos } from "/static/geral/figurinha-ui.js";
import { VEREDITO, situacao, vagaDa } from "/static/geral/leilao-ui.js";
import { assistirPartida, carregarCena, largarPartida } from "/static/geral/leilao-partida.js";
import { criarEscolha, htmlCodigo, htmlQuadro, passo, placaCodigo, placaTime, timeGuardado, TROCAR } from "/static/geral/escolha.js";
import { camisaGuardada, guardarCamisa, htmlCamisas, minhasCamisas, pedirColecao, rolarCamisas } from "/static/geral/camisas.js";
import { criarCarga } from "/static/geral/carga-3d.js";

// The portraits' 3D, in after the first screen (carga-3d.js); used only from the first `estado` on.
let corDoClube, retrato;
const { carregar: carregar3d, antesDeEnviar } = criarCarga(() =>
  import("/static/geral/retrato-3d.js").then((r) => {
    ({ corDoClube, retrato } = r);
  }),
);

const raiz = document.getElementById("leilao");
const API = "/api/jogos/leilao";
let SALA = raiz.dataset.sala;
const PUBLICA = !!raiz.dataset.publica;
const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
const palco = document.getElementById("palco");
const CLUBES = JSON.parse(document.getElementById("fg-clubes").textContent);
const TIMES = JSON.parse(document.getElementById("fg-times").textContent); // the club selection
const TIME = Object.fromEntries(TIMES.map((t) => [t.slug, t]));
const $ = (s, el = document) => el.querySelector(s);
const NUMERO = { GOL: 1, ZAG: 4, LAT: 2, MEI: 8, ATA: 9 }; // the portrait's shirt number by position
const POSICAO = { GOL: "Goleiro", ZAG: "Zagueiro", LAT: "Lateral", MEI: "Meia", ATA: "Atacante" };
const VIDAS = 3; // torneio.py VIDAS
const MAX_JOGADORES = 8; // sala.py MAX_JOGADORES
const ERROS = {
  "esse lance já foi superado": "Alguém deu esse lance antes.",
  "o maior lance já é seu": "O maior lance já é seu.",
  "você saiu desta venda": "Você saiu desta venda.",
  "that sale is over": "Essa venda já acabou.",
  "sem moedas": "Sem moedas para isso.",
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
const chave = (id) => `leilao:${id}`;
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
    aviso = ERROS[erro] ?? (r.status === 409 ? "Agora não dá: a venda mudou." : "Não deu certo. Tente de novo.");
    const naVenda = $('#le-venda [data-le="aviso"]');
    if (naVenda) naVenda.textContent = aviso;
    else desenhar();
  }
  return r;
}

let est = null;
let recebido = 0; // performance.now() when `est` arrived
let fonte = null;
let assistindo = null; // the match picked to watch (chaveDoJogo), by who rests, is out or whose own is over
const revelados = new Set(); // the matches (chaveDoJogo) already seen to the end here
let avisado = null; // the round whose "visto" this page sent (the next one opens once all did)
const LEITURA_MS = 3500; // the final score on screen before the page says it saw the match

/** Tells the room this page saw its match: the next auction opens once every player's did. */
function avisarVisto(ms) {
  const { rodada, partida } = est;
  if (avisado === `${partida}:${rodada}`) return;
  avisado = `${partida}:${rodada}`;
  setTimeout(() => {
    const vale = () => est?.fase === "partida" && est.partida === partida && est.rodada === rodada;
    const mandar = async () => {
      // the network blinked: again, or the whole room waits for the deadline
      if (vale() && !(await acao("visto", { rodada })).ok) setTimeout(mandar, 1500);
    };
    mandar();
  }, ms);
}
const restam = () => (est?.prazo ? Math.max(0, (Date.parse(est.prazo) - Date.parse(est.agora) - (performance.now() - recebido)) / 1000) : 0);

async function conectar() {
  fonte?.close();
  try {
    await carregar3d();
  } catch (erro) {
    console.error("3D:", erro);
    palco.innerHTML = htmlQuadro({ papel: "alert", titulo: "Aviso", modo: "Leilão", cabeca: "Não deu para carregar o jogo", corpo: "<p>Confira a internet e recarregue a página: seu lugar na sala continua guardado.</p>" });
    return;
  }
  await carregarCena().catch((erro) => console.error("3D:", erro)); // without it, the match is a list
  if (!eu) return; // gave up while it loaded
  fonte?.close(); // another try may have connected meanwhile
  fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
  fonte.addEventListener("estado", (ev) => {
    const novo = JSON.parse(ev.data);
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
    const r = await fetch(`/jogos/leilao/s/${SALA}`, { cache: "no-store" });
    resposta = { pagina: r.status, sumula: /id="le-sumula"/.test(await r.text()), token: await meuToken() };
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
    largarPartida();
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
const carta = (c) => cartaHtml(c, { foto: retrato(c, NUMERO[c.posicao]), cor: corDoClube(c.clube) });
const eu_ = () => est.jogadores[est.voce];
const nome = (i) => est.jogadores[i]?.apelido ?? "";
const coracoes = (n) => `<b class="fg-vida">${"♥".repeat(Math.max(0, n))}</b><b class="fg-vida off">${"♥".repeat(Math.max(0, VIDAS - n))}</b>`;
const escalados = (j) => j.time.map((id) => ({ carta: id })); // the shape figurinha-ui.js reads
const chaveDoJogo = (r) => `${SALA}:${est.partida}:${est.rodada}:${r.a}:${r.b}`;
const meuJogo = () => est.resultados.find((r) => r.a === est.voce || r.b === est.voce);
/** The match on screen: the one picked to watch, else mine, else the first. */
const jogoNaTela = () => est.resultados.find((r) => chaveDoJogo(r) === assistindo) ?? meuJogo() ?? est.resultados[0];
const contraBots = () => est.jogadores.some((j) => j.bot);
const visto = (r) => revelados.has(chaveDoJogo(r));
/** A match's result may be on this page: seen here, or by both who played it once mine is over. */
const aberto = (r) => visto(r) || resultadoAberto(r, est.jogadores, { naTela: false, revelada: visto(jogoNaTela()) });
/** Lives on screen: during the round, the ones before it until that player's result may show. */
function vidasDe(i) {
  const j = est.jogadores[i];
  if (est.fase !== "partida") return j.vidas;
  const r = est.resultados.find((x) => x.a === i || x.b === i);
  return r && !aberto(r) ? j.vidas_antes : j.vidas;
}
const placar = () => `<div class="fg-placar placar board le-placar">
    <div class="fg-g"><span class="rot">RODADA</span><span class="lamp">${est.rodada}/8</span></div>
    <div class="fg-g"><span class="rot">MOEDAS</span><i class="le-moeda" role="img" aria-label="Moedas"></i><span class="lamp" data-le="moedas">${eu_().moedas}</span></div>
    <div class="fg-g"><span class="rot">VIDAS</span><span data-le="vidas">${coracoes(vidasDe(est.voce))}</span></div>
    <button class="btn fg-p fg-dir" type="button" data-acao="sair">Sair</button>
  </div>`;
/** A team in five small boxes: the position, the strength and the club's colour. */
function timinho(j, novo = null) {
  const juntos = new Set(j.entrosados);
  return `<span class="le-time">${j.time.map((id) => {
    const c = est.cartas[id];
    return `<span class="le-vaga ${juntos.has(c.clube) ? "q" : ""} ${id === novo ? "novo" : ""}" style="--cor:${esc(corDoClube(c.clube))}" title="${esc(nomeCurto(c.nome))}"><i>${esc(vagaDa(c))}</i><b>${c.forca}</b><small>${esc(nomeCurto(c.nome))}</small></span>`;
  }).join("")}</span>`;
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
const escolha = criarEscolha({ jogo: SALA ? "Leilão · Entrar" : "Leilão · Nova sala", times: TIMES, aoConfirmar: (slug) => ((meuTime = slug), SALA ? telaEntrar() : telaCriar()) });
function telaEscolha() {
  palco.innerHTML = `<div id="fg-escolha"></div>${SALA ? "" : htmlCodigo("leilao")}`;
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
      modo: "Leilão",
      passo: 2,
      placa: placaTime(TIME[meuTime]),
      cabeca: "Como vai ser",
      corpo: `${CAMPO_CAMISA}
    <p>Dispute os craques com os amigos sem ver a força deles, monte seu time e ganhe quem sobrar.</p>
    <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" name="apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
    <fieldset class="campo-f"><legend>Jogar</legend><div class="chips" id="fg-contra">${chips("contra", { amigos: "Online", bot: "Contra 3 bots" }, "amigos")}</div></fieldset>
    <fieldset class="campo-f" id="fg-tipo-campo"><legend>Quem entra</legend><div class="chips" id="fg-tipo">${chips("tipo", { privada: "Privada", publica: "Pública" }, "privada")}</div>
      <p class="fine">Privada: só com o link ou o código, até 8 pessoas entram direto. Pública: também aparece nas salas abertas.</p></fieldset>
    <p class="pr-erro" role="alert" hidden></p>`,
      rodape: `${TROCAR}<button class="sl-btn cheio" type="submit">Criar sala</button>`,
    }) + htmlCodigo("leilao");
  const form = $("#fg-criar");
  trocarTime(form);
  escolherCamisa(form);
  const contra = $("#fg-contra");
  escolherChip($("#fg-tipo"));
  escolherChip(contra, () => {
    const bot = marcado(contra, "contra") === "bot";
    $("#fg-tipo-campo").hidden = bot;
  });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!(await antesDeEnviar(ev.target))) return;
    const bot = marcado(contra, "contra") === "bot";
    const r = await postar("/salas", { apelido: form.apelido.value, time: meuTime, bot, publica: !bot && marcado($("#fg-tipo"), "tipo") === "publica" });
    if (!r.ok) return mostrarErro(form, r);
    // no reload: the token stays in this page even when the storage is blocked
    SALA = r.json.id;
    eu = { jogador: r.json.jogador, token: r.json.token };
    gravar(SALA, eu);
    vestir();
    history.replaceState(null, "", `/jogos/leilao/s/${SALA}`);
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
    modo: "Leilão",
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

const quadroEntrando = () => htmlQuadro({ papel: "status", titulo: "Conectando", modo: "Leilão", placa: placaCodigo(SALA), cabeca: "Só um instante", corpo: "<p>Entrando na sala.</p>" });

function telaEspera() {
  const link = `${PUBLICO}/jogos/leilao/s/${SALA}?de=convite`;
  const presentes = est.jogadores.filter((j) => !j.saiu).length;
  const anfitriao = est.voce === est.anfitriao;
  const comecar = `<button class="sl-btn cheio" type="button" data-acao="comecar"${presentes < 2 ? " disabled" : ""}>Começar</button>`;
  palco.innerHTML = htmlQuadro({
    titulo: "Na sala",
    modo: "Leilão",
    placa: placaCodigo(SALA),
    cabeca: `Chame a turma · ${presentes} de ${MAX_JOGADORES}`,
    corpo: `<p>Mande o link no grupo, ou passe o código da sala: cabem até ${MAX_JOGADORES}, e quem chega entra direto.</p>
      <div class="link"><code>${esc(link)}</code><button class="btn" type="button" data-copiar="${esc(link)}">Copiar</button></div>
      <ul class="vagas">${est.jogadores.map((j, i) => (j.saiu ? "" : `<li class="jog${i === est.voce ? " voce" : ""}"><span class="nome">${esc(j.apelido)}${i === est.voce ? " <i>você</i>" : ""}</span><span class="st">${i === est.anfitriao ? '<span class="selo">anfitrião</span>' : esc(TIME[j.camisa]?.nome ?? "na sala")}</span></li>`)).join("")}${"<li class='vazia'>vaga</li>".repeat(Math.max(0, MAX_JOGADORES - presentes))}</ul>
      <p class="fine">${anfitriao ? (presentes < 2 ? "Precisa de pelo menos 2 para começar." : "Você começa quando a turma estiver completa.") : `Esperando ${esc(nome(est.anfitriao))} começar.`}</p>
      ${aviso ? `<p class="pr-erro" role="alert">${esc(aviso)}</p>` : ""}`,
    rodape: `<button class="sl-btn" type="button" data-acao="sair">Sair da sala</button><a class="sl-btn" href="https://wa.me/?text=${encodeURIComponent(`Bora de Leilão? ${link}`)}" target="_blank" rel="noopener">Mandar no Zap</a>${anfitriao ? comecar : ""}`,
  });
}

// ---- the sale ----------------------------------------------------------------------------------
let venda = null; // {chave, lote}: what the screen on the page was built for
/** The game fills the screen: the site's header scrolls away. */
const aoPlacar = () => $(".le-placar").scrollIntoView({ block: "start" });
function telaVenda() {
  const chave = `${SALA}:${est.partida}`;
  if (venda?.chave !== chave || !$("#le-venda")) {
    palco.setAttribute("aria-live", "off"); // here only the lines with role="status" speak
    palco.innerHTML = `<div id="le-venda">${placar()}
      <div class="le-mesa">
        <section class="le-lote board" aria-label="À venda">
          <div class="le-carta" data-le="carta"></div>
          <div class="le-preco">
            <p class="rot" data-le="numero"></p>
            <p class="le-lider" data-le="lider" role="status"></p>
            <strong class="lamp" data-le="valor"></strong>
            <div class="le-relogio" aria-hidden="true"><i></i></div>
            <p class="le-frase" data-le="frase" role="status"></p>
          </div>
          <div class="le-botoes" data-le="botoes">
            <button class="btn lamp-btn le-dar" type="button" data-lance="0"></button>
            <button class="btn secondary" type="button" data-lance="1"></button>
            <button class="btn secondary" type="button" data-fora>Fora</button>
          </div>
          <p class="le-aviso" data-le="aviso" role="alert"></p>
        </section>
        <section class="ticket fg-painel le-meu"><div class="fg-cabeca"><h2>Seu time</h2><span class="fg-nota" data-le="forca"></span></div><div data-le="time"></div><div class="fg-selos" data-le="selos"></div></section>
        <section class="ticket fg-painel le-sala"><h2>A mesa</h2><ul class="le-linhas" data-le="mesa"></ul></section>
      </div></div>`;
    venda = { chave, lote: null };
    aoPlacar();
  }
  const le = (k) => $(`#le-venda [data-le="${k}"]`);
  const texto = (k, t) => {
    if (le(k).textContent !== t) le(k).textContent = t; // an unchanged one is not announced again
  };
  const html = (k, h) => {
    if (le(k)._html !== h) le(k).innerHTML = le(k)._html = h;
  };
  const { lote, jogadores } = est;
  const eu = eu_();
  const c = est.cartas[lote.carta];
  const vendido = est.fase === "vendido" ? est.venda : null;
  if (venda.lote !== `${lote.id}:${est.fase}`) {
    venda.lote = `${lote.id}:${est.fase}`;
    texto("aviso", "");
  }
  $(".fg-placar .lamp", palco).textContent = `${est.rodada}/8`;
  texto("moedas", String(eu.moedas));
  html("vidas", coracoes(eu.vidas));
  html("carta", carta({ ...c, forca: vendido ? c.forca : "?" }));
  texto("numero", `Venda ${lote.numero} de ${lote.total} · ${POSICAO[c.posicao]}`);
  const dono = lote.lider == null ? "" : lote.lider === est.voce ? "você" : nome(lote.lider);
  texto("lider", vendido ? (dono ? `Vendido para ${dono}` : "Ninguém quis") : dono ? `Maior lance: ${dono}` : "Quem abre?");
  texto("valor", String(lote.valor));
  const entrosa = entrosaCom(escalados(eu), est.cartas, c.id);
  if (vendido) {
    const fase = vendido.fase >= 4 ? " Está em grande fase." : vendido.fase <= -4 ? " Está em má fase." : "";
    const destino = dono && !vendido.entrou ? " Não entrou: o titular é melhor." : "";
    texto("frase", `Força ${vendido.forca}. ${vendido.veredito ? VEREDITO[vendido.veredito] : ""}${fase}${destino}`);
  } else texto("frase", eu.vidas <= 0 ? "Você foi eliminado: agora é só torcer." : entrosa && !eu.time.includes(c.id) ? `${entrosa.replace("ENTROSA", "Entrosa com seu time:").replace("LENDAS", "Lendas no seu time:")}` : "A força só aparece depois da venda.");
  $("#le-venda").classList.toggle("vendido", Boolean(vendido));
  $("#le-venda").dataset.veredito = vendido?.veredito ?? "";
  // the buttons: only their text and state change (see the note at the top)
  const dentro = !vendido && eu.vidas > 0 && lote.lider !== est.voce && !lote.fora.includes(est.voce);
  le("botoes").hidden = eu.vidas <= 0;
  palco.querySelectorAll("[data-lance]").forEach((b, i) => {
    const valor = lote.valor + lote.passos[i];
    b.textContent = i ? String(valor) : `Dar ${valor}`;
    b.setAttribute("aria-label", `Dar lance de ${valor}`);
    b.dataset.valor = valor;
    travar(b, !dentro || eu.moedas < valor);
  });
  travar($("[data-fora]", palco), !dentro);
  const novo = vendido?.entrou ? vendido.carta : null;
  texto("forca", `Força ${eu.forca}`);
  html("time", timinho(eu, novo));
  html("selos", selos(escalados(eu), est.cartas, CLUBES).filter((s) => s.aceso || s.clube).map((s) => `<span class="fg-tag ${s.aceso ? "q" : "vazada"}">${esc(s.texto)}</span>`).join(""));
  html("mesa", jogadores.map((j, i) => (i === est.voce ? "" : `<li class="${lote.lider === i ? "lider" : ""} ${j.vidas <= 0 ? "caiu" : lote.fora.includes(i) ? "fora" : ""}">
      <span class="le-nome"><b>${esc(j.apelido)}</b> <span class="v">${"♥".repeat(Math.max(0, j.vidas))}</span></span>
      <span class="le-moedas">${j.moedas} moedas</span><span class="le-st">${esc(situacao(est, i))}</span>${timinho(j, novo)}</li>`)).join(""));
  mexerRelogio();
}
/** Off, but still focusable: who bids by keyboard keeps the place while someone else leads. */
const travar = (b, off) => b.setAttribute("aria-disabled", String(off));
/** The clock's bar and its hurry, between two `estado`s. */
function mexerRelogio() {
  const barra = $("#le-venda .le-relogio");
  if (!barra || !est?.lote) return;
  const s = est.fase === "venda" ? restam() : 0;
  barra.firstChild.style.width = `${Math.min(100, (100 * s) / est.lote.relogio)}%`;
  barra.classList.toggle("fim", s > 0 && s < 2.5);
}
/** A bid carries what was on the button when the finger went down, whatever arrived since. */
let apertado = null; // {el, valor, lote}
palco.addEventListener("pointerdown", (ev) => {
  const b = ev.target.closest("[data-lance]");
  apertado = b && b.getAttribute("aria-disabled") !== "true" ? { el: b, valor: Number(b.dataset.valor), lote: est.lote.id } : null;
});
palco.addEventListener("keydown", () => (apertado = null)); // a drag off the button, then Enter: the value now on it
async function darLance(b) {
  const visto_ = apertado?.el === b ? apertado : { valor: Number(b.dataset.valor), lote: est.lote.id };
  apertado = null;
  await acao("lance", { lote: visto_.lote, valor: visto_.valor });
}

// ---- the round's matches -----------------------------------------------------------------------
/** A match of the round: its score, or "em jogo" while the result may not show. */
function linhaDoJogo(r, destaque) {
  const classe = `fg-jogo ${destaque ? "meu" : ""}`;
  if (!aberto(r)) return `<div class="${classe}"><span>${esc(nome(r.a))}</span><span class="pl vivo">em jogo</span><span class="d">${esc(nome(r.b))}</span></div>`;
  return `<div class="${classe}"><span class="${r.vencedor === 0 ? "" : "perdeu"}">${esc(nome(r.a))}</span><span class="pl">${r.placar[0]} × ${r.placar[1]}</span><span class="d ${r.vencedor === 1 ? "" : "perdeu"}">${esc(nome(r.b))}${r.penaltis ? `<small>pênaltis ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : ""}</span></div>`;
}
function telaPartida() {
  const abriu = venda !== null; // coming from the sales, not a redraw
  venda = null;
  palco.setAttribute("aria-live", "polite");
  const meu = meuJogo();
  const naTela = jogoNaTela();
  const livre = (!meu || (visto(meu) && !contraBots())) && est.resultados.length > 1;
  const motivo = meu ? "Seu jogo acabou: assista aos outros até o leilão abrir." : est.folga === est.voce ? "Você folga nesta rodada: escolha o jogo para assistir." : "Você foi eliminado: escolha o jogo para assistir.";
  const folga = est.folga == null ? "" : `<p class="fg-nota">${est.folga === est.voce ? "Você folga nesta rodada." : `${esc(nome(est.folga))} folga nesta rodada.`}</p>`;
  palco.innerHTML = `${placar()}<div class="fg-grade"><div class="fg-jogo-col">
      ${livre ? `<div class="ticket fg-painel"><p>${motivo}</p><div class="chips" role="group" aria-label="Qual jogo assistir">${est.resultados.map((r) => `<button class="chip" type="button" data-assistir="${r.a}:${r.b}" aria-pressed="${r === naTela}">${esc(nome(r.a))} × ${esc(nome(r.b))}</button>`).join("")}</div></div>` : ""}
      <div id="le-jogo"></div></div>
    <div class="fg-lado"><div class="ticket fg-painel"><h2>A rodada</h2>${est.resultados.map((r) => linhaDoJogo(r, r === naTela)).join("")}${folga}</div>
      <div class="ticket fg-painel"><h2>Vidas</h2><ul class="fg-linhas">${est.jogadores.map((j, i) => `<li><span>${esc(j.apelido)}</span>${j.vidas_antes > vidasDe(i) ? '<span class="fg-tag">−1</span>' : ""}<span class="v">${"♥".repeat(Math.max(0, vidasDe(i)))}</span></li>`).join("")}</ul></div></div></div>`;
  if (abriu) aoPlacar();
  assistirPartida($("#le-jogo"), {
    est,
    r: naTela,
    chave: chaveDoJogo(naTela),
    recebido,
    acabou: visto(naTela),
    pode: contraBots(),
    nome,
    carta,
    aoFim: (chave) => {
      if (revelados.has(chave) || !est || est.fase !== "partida") return;
      revelados.add(chave);
      const minha = meuJogo();
      if (est.folga === est.voce || (minha && chave === chaveDoJogo(minha))) avisarVisto(LEITURA_MS);
      desenhar(); // the side panel and the lives now show the result
    },
  });
}

/** The end: the champion, the best and the worst buys, the podium and the rematch. */
function telaFim() {
  venda = null;
  palco.setAttribute("aria-live", "polite");
  largarPartida();
  const ordem = est.jogadores.map((j, i) => ({ ...j, i })).sort((a, b) => a.colocacao - b.colocacao);
  const campeao = est.campeao != null ? est.jogadores[est.campeao] : null;
  const lugar = ordem.findIndex((j) => j.i === est.voce) + 1;
  const compra = (v, rotulo) => (v ? `<li><span class="fg-tag ${rotulo === "china" ? "q" : ""}">${VEREDITO[rotulo]}</span> <b>${esc(nome(v.lider))}</b> levou ${esc(nomeCurto(est.cartas[v.carta].nome))} (força ${v.forca}) por ${v.valor}.</li>` : "");
  const destaques = compra(est.destaques?.china, "china") + compra(est.destaques?.caro, "caro");
  palco.innerHTML = `<div class="fg-fim-tela">
    <div class="ticket fg-fim" data-ganho="leilao/${esc(est.sumula ?? "")}">
      <h2>${campeao ? `${esc(campeao.apelido)} levou a sala` : "Fim de jogo"}</h2>
      <p class="fg-lugar">${est.campeao === est.voce ? "Você é o campeão!" : `Você ficou em ${lugar}º lugar.`}</p>
      ${campeao ? `<div class="fg-album"><span class="rot">O time campeão</span><div class="fg-album-cartas">${campeao.time.map((id) => `<span class="fg-mini">${carta(est.cartas[id])}</span>`).join("")}</div></div>` : ""}
      ${destaques ? `<ul class="le-destaques">${destaques}</ul>` : ""}
      <ol class="fg-lista">${ordem.map((j) => `<li>${esc(j.apelido)}${j.i === est.voce ? " (você)" : ""} · ${j.vidas} ${j.vidas === 1 ? "vida" : "vidas"} · saldo ${j.saldo > 0 ? "+" : ""}${j.saldo}</li>`).join("")}</ol>
      ${vitorias()}
      ${revanche()}
      <div class="acoes">
        ${est.sumula ? `<a class="btn secondary" href="/jogos/leilao/s/${esc(est.sumula)}">Súmula</a>` : ""}<button class="btn secondary" type="button" data-acao="sair">Nova sala</button></div></div></div>`;
  if (est.sumula && est.voce != null) import("/static/geral/ganho.js").then((g) => g.mostrarGanho(palco.querySelector(".fg-fim"), `leilao/${est.sumula}`));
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

function desenhar() {
  const aqui = document.activeElement;
  const { acao: qual = "", assistir = "" } = (palco.contains(aqui) && aqui.dataset) || {};
  const foco = /^[a-z_]+$/.test(qual) ? `[data-acao="${qual}"]` : /^\d+:\d+$/.test(assistir) ? `[data-assistir="${assistir}"]` : null;
  desenharTela();
  if (foco && document.activeElement !== aqui) palco.querySelector(foco)?.focus({ preventScroll: true });
}
function desenharTela() {
  if (!SALA) return telaCriar();
  if (!eu) return telaEntrar();
  if (!est) {
    palco.innerHTML = quadroEntrando();
    return;
  }
  if (est.fase !== "partida") largarPartida();
  ({ espera: telaEspera, venda: telaVenda, vendido: telaVenda, partida: telaPartida, fim: telaFim })[est.fase]?.();
}

// ---- moves -------------------------------------------------------------------------------------
palco.addEventListener("click", async (ev) => {
  const alvo = ev.target.closest("[data-acao],[data-lance],[data-fora],[data-copiar],[data-assistir]");
  // a tap that began on a live button counts, even if it went off meanwhile: the server decides
  if (!alvo || alvo.disabled || (alvo.getAttribute("aria-disabled") === "true" && apertado?.el !== alvo)) return;
  if (alvo.dataset.lance) return darLance(alvo);
  if (alvo.dataset.fora != null) return acao("fora", { lote: est.lote.id });
  if (alvo.dataset.assistir) {
    assistindo = `${SALA}:${est.partida}:${est.rodada}:${alvo.dataset.assistir}`; // this round's only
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
  const tipo = alvo.dataset.acao;
  if (tipo === "sair") {
    // two taps, as the Prancheta's (in-app browsers block the browser's confirm)
    if (est?.fase !== "fim" && !geral.confirmado(alvo, "Sair mesmo? Toque de novo")) return;
    await acao("sair");
    esquecer();
    location.href = "/jogos/leilao";
    return;
  }
  acao(tipo);
});
setInterval(mexerRelogio, 100);

$("#fg-tipo-sala").textContent = SALA ? (PUBLICA ? "Sala pública: aparece nas salas abertas e qualquer um entra." : "Sala privada: entra quem tem o link ou o código.") : "Sala privada por padrão: entra quem tem o link ou o código.";
desenhar();
if (SALA && eu) conectar();
setTimeout(() => carregar3d().catch(() => {}), 0); // after the first screen; `conectar` tells of a failure
