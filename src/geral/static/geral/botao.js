// Futebol de Botão: the live match (docs/features/futebol-de-botao.md). The server owns the rules,
// the clock and the physics: a kick goes out as {button, angle, force} and comes back as a `lance`,
// every piece's trail, which this page only plays. The room around the match is sala-de-dois.js, the
// choice of the idols, trio-tela.js, and the pure pieces (with the maestro's aim), botao-ui.js.
//
// The score, a goal and "again" are told when the play ends on screen, never when it arrives: an
// `estado` that comes before that waits (`segurar`).
import { anguloDaBola, caminho, deQuem, EFEITOS, esgotou, foiWo, indice, nomeCurto, paraMesa, paraTela, pecasEm, puxar, PUXAO, textoDesvio, textoEsgotou, textoGol } from "/static/geral/botao-ui.js";
import { criarEscolha, esc } from "/static/geral/escolha.js";
import { $, abrirSala, acao, assistindo, est, euNaTela, falar, htmlDepois, jogar, mostrar, mostrarGanho, nome, palco, por, receber, recado, restam, rivalCaiu, suave, tela, texto } from "/static/geral/sala-de-dois.js";
import { NOMES_ESTILO } from "/static/geral/trio.js";
import { busto, criarTrio, IDOLO } from "/static/geral/trio-tela.js";
import { CORES_TIME } from "/static/geral/visual-jogador.js";

const JOGO = "Futebol de Botão";
const lerJson = (id) => JSON.parse(document.getElementById(id).textContent);
const M = lerJson("bt-mesa"); // games/botao/mesa.py's numbers
const TIMES = lerJson("bt-times");
const ESCUDO = Object.fromEntries(TIMES.map((t) => [t.slug, t.escudo]));
const NOMES = Object.fromEntries(Object.values(IDOLO).map((i) => [i.id, i.nome]));
const EM_PE = matchMedia("(max-width: 640px)"); // the table standing, as tall as the phone
const PARADO = matchMedia("(prefers-reduced-motion: reduce)");
const COMUNS = 3; // from here on, the buttons with no style: the defender and the keeper
const BOTOES = [0, 1, 2, 3, 4];

const minhaVez = () => est?.fase === "vez" && est.papel === "chuta";
/** Whose table end I see; the stands sit with side 0. */
const lado = () => est.voce ?? 0;
const nomeDo = (b, quem = lado()) => deQuem(est, quem, b, NOMES);

// ---- the club, then the trio ---------------------------------------------------------------------------
let escolhendo = false;
let cursor = null; // where mine is; the server takes it if the time runs out
let mandando = false;
async function mandarCursor(slug) {
  cursor = slug;
  if (mandando) return;
  mandando = true;
  for (let foi = null; escolhendo && foi !== cursor; ) {
    foi = cursor;
    if ((await acao("cursor", { time: foi })).status === 429) foi = null;
    await new Promise((ok) => setTimeout(ok, 120));
  }
  mandando = false;
}
const escolha = criarEscolha({
  jogo: JOGO,
  times: TIMES,
  aoDesenhar(slug) {
    $(".sl-faixa", palco).insertAdjacentHTML("beforeend", `<div class="sl-relogio" aria-hidden="true"><span>Tempo</span><b>${Math.ceil(restam())}</b></div>`);
    mandarCursor(slug);
  },
  async aoConfirmar(slug) {
    escolhendo = false;
    if (!(await jogar("time", { time: slug })) && est?.fase === "selecao") desenhar();
  },
});
function telaTime() {
  if (escolhendo) return;
  mostrar("time", '<div id="bt-time"></div>');
  escolhendo = true;
  escolha.mostrar($("#bt-time"), cursor ?? est.selecao.lados[est.voce].cursor);
  falar("Escolha o seu time.");
}
const trio = criarTrio({ nome: JOGO, chave: "botao", efeitos: EFEITOS, doBot: "O bot leva três da semana", comTime: true });

function desenhar() {
  if (est.fase === "selecao" && !est.selecao.lados[est.voce].time) return telaTime();
  escolhendo = false;
  escolha.esconder();
  if (est.fase === "selecao") trio.desenhar();
  else telaJogo();
}

// ---- the match's screen: mounted once, then only patched ---------------------------------------------------
let mesaPe = null; // how the table on screen was drawn: standing or not
let onde = []; // every piece's place now, in the table's coordinates
let antes = null; // the last photo's turn, to tell a turn that ran out
let anim = null; // the play on screen: {partida, lance, mesa, t0, acabou}
let guardado = null; // the `estado` that came before the play ended: {d, em}
let sobra = ""; // what the end of the play said, to go along with the next turn

function montar() {
  mostrar(
    "jogo",
    `<div class="lp bt"><div class="lp-alerta" role="status"></div>
    <div class="board lp-placar"><div class="pj-lado"></div><div class="pj-meio"><span class="lamp"></span><span class="rot"></span></div><div class="pj-lado fora"></div>
      <div class="pj-relogio" aria-hidden="true"><i></i></div></div>
    <section class="lp-r" aria-label="Fim de jogo" hidden></section>
    <div class="bt-m"><div class="bt-mesa"><div class="bt-campo"></div>
        <div class="bt-avisos"><p class="bt-aviso" aria-hidden="true" hidden></p><p class="bt-aviso lp-recado" role="alert" hidden></p></div>
        <div class="bt-gol" aria-hidden="true" hidden></div></div>
      <aside class="board bt-l" aria-label="Os trios"><p class="bt-dica"></p><div class="bt-trios"></div>
        <details class="bt-mira"><summary>Mirar sem arrastar</summary><fieldset>
          <label>Botão <select name="botao"></select></label>
          <label>Direção <output name="qual"></output><input type="range" name="desvio" min="-180" max="180" step="0.5" value="0"></label>
          <label>Força <output name="quanto"></output><input type="range" name="forca" min="5" max="100" step="1" value="60"></label>
          <button type="button" class="btn sim" data-acao="chutar">Chutar</button></fieldset></details></aside></div></div>`,
  );
  mesaPe = null;
  antes = anim = guardado = mira = null;
  escolhido = null;
  ligarControles();
  palco.scrollIntoView({ block: "start", behavior: suave() }); // the game fills the screen
}

const vista = () => ({ lado: lado(), pe: mesaPe });
const naTela = (p) => paraTela(p, vista(), M);
const n1 = (v) => v.toFixed(1);

/** The table: the field, then the discs, their names and the ball, so no disc covers a name. */
function montarMesa() {
  mesaPe = EM_PE.matches;
  const { LARGURA: L, ALTURA: A, BOCA } = M;
  const F = 34; // the wood around the field
  const [vw, vh] = mesaPe ? [A, L] : [L, A];
  const ret = (x, y, w, h) => {
    const [a, b] = [naTela([x, y]), naTela([x + w, y + h])];
    return `x="${Math.min(a[0], b[0])}" y="${Math.min(a[1], b[1])}" width="${Math.abs(a[0] - b[0])}" height="${Math.abs(a[1] - b[1])}"`;
  };
  const faixas = Array.from({ length: 10 }, (_, i) => `<rect ${ret((i * L) / 10, 0, L / 10, A)} class="${i % 2 ? "g1" : "g2"}"/>`).join("");
  const area = (fundo, meia) => [0, 1].map((d) => `<rect ${ret(d ? L - 8 - fundo : 8, A / 2 - meia, fundo, meia * 2)}/>`).join("");
  const [m1, m2] = [naTela([L / 2, 8]), naTela([L / 2, A - 8])];
  const disco = (i) => {
    const quem = i > 5 ? 1 : 0;
    const [aro, filete] = CORES_TIME[est.jogadores[quem].time] ?? ["#0E3320", "#EFE4CC"];
    // drawn on a disc of 40, as the approved mock; the edge tells mine (white) from the rival's
    return `<g data-p="${i}" class="peca ${quem === lado() ? "meu" : "dele"}"><g transform="scale(${M.RAIO_BOTAO / 40})"><circle cx="5" cy="7" r="40" class="sombra"/><circle r="49" class="anel"/><circle r="40" class="borda"/>
      <circle r="37" fill="${aro}" class="aro"/><circle r="29.5" fill="${filete}"/><circle r="24" class="miolo"/><image href="${esc(ESCUDO[est.jogadores[quem].time])}" x="-20" y="-20" width="40" height="40"/><circle r="37" fill="url(#bt-luz)"/></g></g>`;
  };
  const rotulo = (i) => {
    const b = (i - 1) % 5;
    return b < 3 ? `<g data-p="${i}"><text class="nm" y="48">${esc(nomeCurto(nomeDo(b, i > 5 ? 1 : 0)).toUpperCase())}</text></g>` : "";
  };
  const pecas = Array.from({ length: 10 }, (_, i) => i + 1);
  const campo = $(".bt-campo");
  campo.innerHTML = `<svg viewBox="${-F} ${-F} ${vw + 2 * F} ${vh + 2 * F}" role="img" aria-label="Mesa de botão. O gol do rival fica ${mesaPe ? "em cima" : "à direita"}.">
    <defs><radialGradient id="bt-luz" cx=".35" cy=".28" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".38"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
    ${faixas}<g class="cal"><rect ${ret(8, 8, L - 16, A - 16)}/>${area(130, 160)}${area(54, 80)}<path d="M${m1}L${m2}"/><circle cx="${vw / 2}" cy="${vh / 2}" r="80"/></g>
    <rect ${ret(4 - F, A / 2 - BOCA, F - 4, BOCA * 2)} class="rede"/><rect ${ret(L, A / 2 - BOCA, F - 4, BOCA * 2)} class="rede"/>
    ${pecas.map(disco).join("")}<g class="mira"></g>${pecas.map(rotulo).join("")}
    <g data-p="0"><circle cx="3" cy="5" r="${M.RAIO_BOLA + 1}" class="sombra"/><circle r="${M.RAIO_BOLA}" class="bola"/><path d="M0-6L6-2L4 5H-4L-6-2Z"/></g></svg>`;
  ligarMesa($("svg", campo));
}

/** Puts every piece in its place (table coordinates). */
function porPecas(pecas) {
  onde = pecas;
  for (const g of $(".bt-campo").querySelectorAll("[data-p]")) g.setAttribute("transform", `translate(${naTela(pecas[g.dataset.p]).map(n1)})`);
}

function telaJogo() {
  if (tela !== "jogo" || !$(".bt")) montar();
  const { fase } = est;
  const { mesa } = est; // none in a W.O. while they still chose
  if (mesa && mesaPe !== EM_PE.matches) montarMesa();
  if (fase === "lance") {
    // the same play again (someone sat in the stands): it goes on; else pick it up where it is
    if (anim?.lance.vez !== est.lance.vez || anim.partida !== est.partida) comecarLance((Date.parse(est.agora) - Date.parse(est.lance.inicio)) / 1000);
  } else {
    anim = null;
    if (mesa) porPecas(mesa);
  }
  $(".bt-gol").hidden = !(fase === "apresentacao" || (anim?.acabou && est.lance.gol != null));
  if (fase === "apresentacao") por($(".bt-gol"), `<p>${esc(est.jogadores[lado()].time_nome)} x ${esc(est.jogadores[1 - lado()].time_nome)}</p><p class="menor">Três gols vencem</p>`);
  $(".bt-m").hidden = fase === "fim";
  $(".lp-r").hidden = fase !== "fim";
  anunciar();
  if (fase === "fim") {
    por($(".lp-r"), htmlFim());
    mostrarGanho($(".lp-r"), `botao/${est.sumula}`);
  }
  antes = { partida: est.partida, fase, vez: est.vez, jogadas: est.jogadas, da_vez: est.da_vez };
  desenharPlacar();
  if (mesa) {
    if (!minhaVez()) {
      soltar();
      escolhido = null; // the button I kicked with is not in hand any more
    }
    desenharTrios();
    if (minhaVez() && !puxando) mirarPelosControles();
    dica();
  }
  alerta(rivalCaiu());
  relogio();
}

function desenharPlacar() {
  const i = euNaTela();
  const marcou = anim?.acabou && est.fase === "lance" ? est.lance.gol : null; // the photo's is from before it
  const gols = est.placar.map((g, j) => g + (j === marcou));
  const lados = palco.querySelectorAll(".pj-lado");
  [i, 1 - i].forEach((j, k) => {
    const vez = est.da_vez === j && est.fase === "vez";
    const papel = vez ? `<span class="vez">${j === est.voce ? "Sua vez" : "Vez"}</span>` : `<span class="rot">${j === est.voce ? "Você" : est.fase === "vez" ? "Espera" : est.jogadores[j].bot ? "Bot" : assistindo() ? "" : "Rival"}</span>`;
    por(lados[k], `<img src="${esc(ESCUDO[est.jogadores[j].time])}" width="48" height="48" alt="${esc(est.jogadores[j].time_nome)}"><div><span class="lamp">${esc(nome(j))}</span>${papel}</div>`);
  });
  const placar = $(".pj-meio .lamp");
  texto(placar, `${gols[i]} x ${gols[1 - i]}`);
}

/** The panel beside the table: my idols, what each one does and the rival's; the stands see both. */
function desenharTrios() {
  const cartao = (t, b, quem) => {
    const i = IDOLO[t.id] ?? { id: t.id, nome: "Ídolo", cor: "var(--turf)" };
    const dentro = `${busto(i)}<span><b>${esc(i.nome)}</b><small>${NOMES_ESTILO[t.estilo]}</small></span>`;
    return assistindo() ? `<div class="idolo" data-de="${quem}">${dentro}</div>` : `<button type="button" class="idolo" data-botao="${b}" aria-pressed="false">${dentro}<span class="faz">${EFEITOS[t.estilo]}</span></button>`;
  };
  const lista = (quem) => est.trios[quem].map((t, b) => cartao(t, b, quem)).join("");
  const dele = est.trios[1 - lado()].map((t, b) => `${esc(nomeCurto(nomeDo(b, 1 - lado())))} (${NOMES_ESTILO[t.estilo].toLowerCase()})`).join(", ");
  por(
    $(".bt-trios"),
    assistindo()
      ? [0, 1].map((q) => `<h2>Trio de ${esc(nome(q))}</h2><div class="bt-cartoes">${lista(q)}</div>`).join("")
      : `<h2>Seu trio</h2><div class="bt-cartoes">${lista(est.voce)}</div><p class="bt-rival">Trio de ${esc(nome(1 - est.voce))}: ${dele}.</p>`,
  );
  const controles = $(".bt-mira");
  controles.hidden = assistindo();
  $("fieldset", controles).disabled = !minhaVez();
  if (!assistindo()) por($("select", controles), BOTOES.map((b) => `<option value="${b}">${esc(nomeDo(b))}</option>`).join(""));
  marcar();
}

const quemChutou = () => `${est.lance.jogador === est.voce ? "Você" : nome(est.lance.jogador)} chutou com ${est.lance.botao >= COMUNS ? `o ${nomeDo(est.lance.botao).toLowerCase()}` : nomeDo(est.lance.botao, est.lance.jogador)}.`;
/** The line about the button in hand, or whose turn it is. */
function dica() {
  const estilo = (b) => (b === 4 ? "Botão mais pesado. Ele fica onde parar: cuidado com o gol aberto." : b === 3 ? "Botão comum, sem estilo." : EFEITOS[est.trios[lado()][b].estilo]);
  const titulo = (b) => `${nomeDo(b)}${b >= COMUNS ? "" : `, ${NOMES_ESTILO[est.trios[lado()][b].estilo].toLowerCase()}`}`;
  let t = "Puxe um botão para trás, mire e solte.";
  if (est.fase === "apresentacao") t = "Vai começar. Quem dá a saída é sorteado.";
  else if (est.fase === "lance") t = quemChutou();
  else if (puxando && !mira) t = `${titulo(puxando.b)}. Soltar aqui desiste do chute.`;
  else if (mira && minhaVez()) t = `${titulo(mira.b)}: ${Math.round(mira.forca * 100)}% de força. ${estilo(mira.b)}`;
  else if (escolhido != null) t = `${titulo(escolhido)}. ${estilo(escolhido)}`;
  else if (!minhaVez()) t = `Vez de ${nome(est.da_vez)}. ${assistindo() ? "" : "Depois é você."}`;
  texto($(".bt-dica"), t);
}

/** Says a new turn once, with what the play before it left. */
let dito = "";
function anunciar() {
  const { fase } = est;
  const chave = `${est.partida}:${fase}:${est.vez}`;
  if (dito === chave) return;
  dito = chave;
  recado("");
  if (fase === "lance") $(".bt-aviso", palco).hidden = true; // it was about the turn before
  const acabou = esgotou(antes, est) ? textoEsgotou(antes, est) : "";
  if (acabou) avisar(acabou);
  if (fase === "vez") falar(acabou || `${sobra} ${minhaVez() ? "Sua vez." : `Vez de ${nome(est.da_vez)}.`}`.trim());
  else if (fase === "lance") falar(quemChutou());
  else if (fase === "fim") falar(htmlFim().replace(/<[^>]+>/g, " ").replace(/\s+/g, " "));
  else falar(`Vai começar: ${nome(0)} x ${nome(1)}.`);
  sobra = "";
}
let sumir = 0;
/** A line over the table for a few seconds. */
function avisar(t) {
  const p = $(".bt-aviso", palco);
  p.textContent = t;
  p.hidden = false;
  clearTimeout(sumir);
  sumir = setTimeout(() => (p.hidden = true), 4000);
}
function alerta(t) {
  const el = $(".lp-alerta", palco);
  if (el) por(el, t ? `<p class="mn-alerta">${esc(t)}</p>` : "");
}

function htmlFim() {
  const { vencedor, voce, placar, gols } = est;
  const [i, j] = [euNaTela(), 1 - euNaTela()];
  const titulo = vencedor == null ? "Partida anulada" : vencedor === voce ? "Você venceu!" : assistindo() ? `${esc(nome(vencedor))} venceu` : "Dessa vez não deu";
  const perdeu = 1 - vencedor;
  const motivo =
    vencedor == null
      ? "<p>Ficou tempo demais sem ninguém jogar: a partida não tem vencedor e não vale ingressos.</p>"
      : foiWo(est, M)
        ? `<p>${perdeu === voce ? "Você" : esc(nome(perdeu))} saiu da partida: vitória por W.O.</p>`
        : `<p>${esc(nome(i))} ${placar[i]} x ${placar[j]} ${esc(nome(j))}, em ${est.jogadas} jogadas.</p>`;
  const lista = gols.map((g) => `<li><b>${esc(nomeDo(g.botao, g.por))}</b>${g.por === g.lado ? "" : ", contra"} · ${esc(nome(g.por))}, na jogada ${g.jogada}</li>`).join("");
  return `<h2>${titulo}</h2>${motivo}${lista ? `<ol class="bt-lista" aria-label="Gols">${lista}</ol>` : ""}${htmlDepois()}`;
}

/** The clock, between two `estado`s: by the server's hours. */
let faltam = 99; // the last seconds already said
function relogio() {
  if (tela === "time") {
    const b = $(".sl-relogio b", palco);
    return void (b && texto(b, String(Math.ceil(restam()))));
  }
  if (tela !== "jogo" || !est || !$(".bt")) return;
  quadro(); // a hidden tab gets no animation frames: the play ends all the same
  const { fase } = est;
  const s = restam();
  const total = { vez: M.TEMPO, apresentacao: M.APRESENTACAO }[fase];
  $(".pj-relogio i").style.width = `${total ? Math.min(100, (100 * s) / total) : 0}%`;
  const acaba = fase === "vez" && s <= 5;
  const jogada = !est.mesa ? "" : est.gol_de_ouro ? "Gol de ouro" : `Jogada ${Math.min(est.jogadas + (fase === "fim" ? 0 : 1), M.LIMITE)} de ${M.LIMITE}`;
  texto($(".pj-meio .rot"), acaba ? `${Math.ceil(s)} ${Math.ceil(s) === 1 ? "segundo" : "segundos"}` : jogada);
  $(".pj-relogio").classList.toggle("acaba", acaba);
  const marco = !minhaVez() ? 99 : s <= 5 ? 5 : s <= 10 ? 10 : 99;
  if (marco < faltam) falar(`Faltam ${marco} segundos.`);
  faltam = marco;
}
setInterval(relogio, 100);

// ---- the play on screen ------------------------------------------------------------------------------------
/** Plays `est.lance` from `passou` seconds after its start. */
function comecarLance(passou) {
  soltar();
  anim = { partida: est.partida, lance: est.lance, mesa: est.mesa, t0: performance.now() - passou * 1000, acabou: false };
  porQuadro();
  const rodar = () => {
    if (!anim || anim.acabou) return;
    quadro();
    requestAnimationFrame(rodar);
  };
  requestAnimationFrame(rodar); // its end comes after the screen has told its start
}
/** The pieces where they are by now; true at the last frame. */
function porQuadro() {
  const ultimo = anim.lance.quadros - 1;
  // without motion: the pieces go straight to where they stop
  const q = PARADO.matches ? ultimo : ((performance.now() - anim.t0) / 1000) * M.QUADROS_POR_SEGUNDO;
  porPecas(pecasEm(anim.mesa, anim.lance, Math.max(0, Math.min(q, ultimo))));
  return q >= ultimo;
}
function quadro() {
  if (anim && !anim.acabou && porQuadro()) acabarLance();
}
/** The play reached its end: only now its goal, or the folclórico's other turn, is news. */
function acabarLance() {
  const { lance } = anim;
  anim.acabou = true;
  if (lance.gol != null) {
    const autor = textoGol(est, lance, NOMES);
    por($(".bt-gol"), `<span class="lamp">Gol!</span><p>${esc(autor)}</p>`);
    $(".bt-gol").hidden = false;
    falar(`Gol! ${autor}.`);
    desenharPlacar();
  } else if (lance.de_novo) {
    sobra = `${nomeDo(lance.botao, lance.jogador)} aprontou: joga de novo!`;
    avisar(sobra);
  }
  if (!guardado) return;
  const { d, em } = guardado;
  guardado = null;
  receber(d, em);
}
const EVENTOS = {
  lance(d) {
    if (!est?.mesa || est.fase === "fim") return; // asked for a seat in the stands: nothing to see yet
    if (anim && !anim.acabou) {
      porPecas(pecasEm(anim.mesa, anim.lance, anim.lance.quadros)); // a page left behind catches up
      acabarLance();
    }
    Object.assign(est, { fase: "lance", papel: null, lance: d, prazo: d.prazo, agora: d.agora });
    telaJogo();
  },
};
function segurar(d, em) {
  if (!anim || anim.acabou || tela !== "jogo" || d.fase === "lance") return false;
  guardado = { d, em };
  return true;
}

// ---- the aim --------------------------------------------------------------------------------------------------
let escolhido = null; // the button whose style the panel tells
let mira = null; // {b, angulo, forca}: the kick as it is now
let puxando = null; // {b, dedo}: a button under the finger
let mandou = ""; // the turn whose kick is on its way

const livre = () => minhaVez() && restam() > 0 && mandou !== `${est.partida}:${est.vez}`;
const doBotao = (b) => onde[indice(lado(), b)];

function marcar() {
  for (const c of palco.querySelectorAll("[data-botao]")) {
    const on = Number(c.dataset.botao) === escolhido;
    c.classList.toggle("on", on);
    c.setAttribute("aria-pressed", String(on));
  }
  for (const g of palco.querySelectorAll(".peca")) g.classList.toggle("on", escolhido != null && minhaVez() && Number(g.dataset.p) === indice(lado(), escolhido));
}
function escolher(b) {
  escolhido = b;
  if (b != null) $(".bt-mira select").value = b;
  marcar();
}
/** Draws a kick on the table (null: none): the pull behind, the way ahead or, for the maestro,
 * where the ball goes. */
function mirarEm(nova) {
  mira = nova;
  const g = $(".mira", palco);
  if (!g) return;
  if (!mira) return void (g.innerHTML = "");
  const { b, angulo, forca } = mira;
  const [x, y] = doBotao(b);
  const ponto = (d) => naTela([x + Math.cos(angulo) * d, y + Math.sin(angulo) * d]).map(n1);
  const fora = M.RAIO_BOTAO + 4;
  let frente = `<path class="frente" d="M${ponto(fora)}L${ponto(fora + 30 + forca * 120)}"/>`;
  if (b < COMUNS && est.trios[lado()][b].estilo === "maestro") {
    const estilos = est.trios.map((t) => t.map((i) => i.estilo));
    let ultimo = onde[0]; // where the ball slows down the dots would pile up
    frente = caminho({ mesa: onde, estilos, lado: lado(), botao: b, angulo, forca }, M)
      .filter((p) => Math.hypot(p[0] - ultimo[0], p[1] - ultimo[1]) >= 18 && (ultimo = p))
      .map((p) => naTela(p).map(n1))
      .map(([cx, cy]) => `<circle class="rastro" cx="${cx}" cy="${cy}" r="4.5"/>`)
      .join("");
  }
  // the force, beside the pull: the finger is on one side and the way ahead on the other
  const longe = mesaPe ? 96 : 74;
  const lados = [longe, -longe].map((s) => naTela([x - Math.sin(angulo) * s, y + Math.cos(angulo) * s]));
  const centro = (mesaPe ? M.ALTURA : M.LARGURA) / 2;
  const [tx, ty] = lados.sort((p, q) => Math.abs(p[0] - centro) - Math.abs(q[0] - centro))[0];
  g.innerHTML = `<path class="puxao" d="M${ponto(-fora)}L${ponto(-fora - 8 - forca * 100)}"/>${frente}<text class="nm forca" x="${n1(tx)}" y="${n1(ty + 8)}">${Math.round(forca * 100)}%</text>`;
}
async function chutar() {
  if (!mira || !livre()) return;
  const chave = `${est.partida}:${est.vez}`;
  const { b, angulo, forca } = mira;
  mandou = chave;
  mirarEm(null);
  recado("");
  // refused, or no network: the turn is still mine, and the table is ready for another pull
  if (!(await jogar("chute", { vez: est.vez, botao: b, angulo, forca })) && mandou === chave) mandou = "";
}
function soltar() {
  puxando = null;
  mirarEm(null);
}

/** Pull and release, with the mouse or a finger: pointer events, and a touch that starts on a
 * button of mine does not scroll the page (any other one does). */
function ligarMesa(svg) {
  const ponto = (e) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    return paraMesa([p.x, p.y], vista(), M);
  };
  const perto = (e) => {
    const p = ponto(e);
    const alcance = Math.max(M.RAIO_BOTAO + 14, 28 / svg.getScreenCTM().a); // a finger is 28 px wide
    const d = (b) => Math.hypot(doBotao(b)[0] - p[0], doBotao(b)[1] - p[1]);
    const b = BOTOES.toSorted((x, y) => d(x) - d(y))[0];
    return d(b) <= alcance ? b : null;
  };
  svg.addEventListener("pointerdown", (e) => {
    if (puxando) return desistir(); // a second finger: it is a pinch, not a kick
    if (e.button || !livre()) return;
    const b = perto(e);
    if (b === null) return;
    puxando = { b, dedo: e.pointerId };
    svg.setPointerCapture(e.pointerId);
    recado("");
    escolher(b);
    mirarEm(null);
    dica();
  });
  svg.addEventListener("touchstart", (e) => puxando && e.cancelable && e.preventDefault(), { passive: false });
  svg.addEventListener("pointermove", (e) => {
    if (!puxando) return void svg.classList.toggle("pega", e.pointerType === "mouse" && livre() && perto(e) !== null);
    if (e.pointerId !== puxando.dedo) return;
    const k = puxar(doBotao(puxando.b), ponto(e));
    mirarEm(k && { b: puxando.b, ...k });
    dica();
  });
  svg.addEventListener("pointerup", (e) => {
    if (e.pointerId !== puxando?.dedo) return;
    puxando = null;
    if (mira) chutar();
    dica();
  });
  svg.addEventListener("pointercancel", (e) => e.pointerId === puxando?.dedo && desistir());
}
function desistir() {
  soltar();
  dica();
}
document.addEventListener("keydown", (e) => e.key === "Escape" && puxando && desistir());

/** "Mirar sem arrastar": the same kick by a list, two sliders and a button, for the keyboard, a
 * screen reader or who cannot drag. The direction is told from the ball. */
function mirarPelosControles() {
  const caixa = $(".bt-mira");
  const campo = (n) => $(`[name="${n}"]`, caixa);
  const desvio = Number(campo("desvio").value);
  texto(campo("qual"), textoDesvio(desvio));
  campo("desvio").setAttribute("aria-valuetext", textoDesvio(desvio));
  texto(campo("quanto"), `${campo("forca").value}%`);
  if (!caixa.open || !livre()) return mirarEm(null);
  const b = Number(campo("botao").value);
  escolher(b);
  mirarEm({ b, angulo: anguloDaBola(doBotao(b), onde[0], desvio), forca: campo("forca").value / 100 });
}
function ligarControles() {
  const mudou = () => {
    mirarPelosControles();
    dica();
  };
  $(".bt-mira").addEventListener("input", mudou);
  $(".bt-mira").addEventListener("toggle", mudou);
}

palco.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (tela !== "jogo" || !b || b.disabled) return;
  if (b.dataset.acao === "chutar") chutar();
  else if (b.dataset.botao) {
    escolher(Number(b.dataset.botao));
    if ($(".bt-mira").open) mirarPelosControles();
    dica();
  }
});
EM_PE.addEventListener("change", () => {
  if (tela !== "jogo" || !est?.mesa) return;
  soltar();
  montarMesa();
  porPecas(onde);
  marcar();
  if (minhaVez()) mirarPelosControles();
});

abrirSala({
  nome: JOGO,
  chave: "botao",
  pagina: "botao",
  times: TIMES,
  textos: {
    resumo: "Puxe um botão para trás, mire e solte: a bola tem de entrar no gol do rival. Quem fizer 3 gols primeiro vence.",
    nota: "Na sala, cada um escolhe três ídolos, um de cada estilo, e o estilo muda o jeito do botão jogar.",
    convite: "Te chamaram para um Futebol de Botão.",
    regra: "Puxe um botão para trás, mire e solte. Quem fizer 3 gols primeiro vence.",
    zap: "Bora um Futebol de Botão na Geral?",
    comeca: "cada um escolhe o time e três ídolos, e a bola rola",
    escolhendo: "Cada um está escolhendo o time e três ídolos. A partida começa já.",
  },
  desenhar,
  alerta,
  eventos: EVENTOS,
  segurar,
  aoCair() {
    antes = null; // turns may pass while the page is away: none of them "ran out" for it
  },
});
