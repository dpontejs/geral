// Linha de Passe: the live room (docs/features/linha-de-passe.md). The server owns the rules, the
// clock and the answers; every `estado` is the whole room (games/linha/sala.py foto), so a reload
// or a reconnect rebuilds the screen from it. The room around the match (create, join, waiting, the
// connection) is sala-de-dois.js, and the choice of the idols, trio-tela.js.
//
// The match is one screen that is never redrawn while it lasts: its nodes stay and only what
// changed is patched, so an `estado` never wipes what I am typing, nor takes the focus (and the
// phone's keyboard with it).
import { esc } from "/static/geral/escolha.js";
import { anosDe, avisoDaVez, buscar, clubesGastos, curto, ESTILOS, foiWo, indice, maiorPalavra, nos, partes, serviam, textoRecusa } from "/static/geral/linha-ui.js";
import { $, abrirSala, acao, APRESENTACAO_S, assistindo, est, euNaTela, falar, htmlDepois, jogar, mostrar, mostrarGanho, nome, ocupado, palco, por, recado, restam, rival, rivalCaiu, suave, tela, texto } from "/static/geral/sala-de-dois.js";
import { NOMES_ESTILO } from "/static/geral/trio.js";
import { busto, criarTrio, IDOLO } from "/static/geral/trio-tela.js";

const API = "/api/jogos/linha";
const JOGO = "Linha de Passe";
const COM_MOUSE = matchMedia("(hover: hover) and (pointer: fine)");
const VAR_S = 8; // sala.py VAR
const REGRA = "Sai um jogador, e você responde com outro que esteve no mesmo clube no mesmo ano.";
const EXEMPLO = `<div class="sl-confronto so lp-exemplo"><div class="sl-codigo"><div class="sl-lado">Quem jogou com</div><div class="sl-nome">Zico?</div><div class="sl-lado">Flamengo · 1980</div><div class="sl-nome">Nunes</div></div></div>`;
const minhaVez = () => est?.fase === "vez" && est.papel === "responde";
const trio = criarTrio({ nome: JOGO, chave: "linha", efeitos: Object.fromEntries(Object.entries(ESTILOS).map(([e, [, faz]]) => [e, faz])), doBot: "O bot joga sem ídolos" });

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
  const { vencedor, queda, voce } = est;
  const perdeu = 1 - vencedor;
  const titulo = vencedor == null ? "Fim de jogo" : vencedor === voce ? "Você venceu!" : assistindo() ? `${esc(nome(vencedor))} venceu` : "Dessa vez não deu";
  const motivo = foiWo(est) ? `<p>${perdeu === voce ? "Você" : esc(nome(perdeu))} saiu da partida: vitória por W.O.</p>` : queda ? `<p>${queda.jogador === voce ? "Você" : esc(nome(queda.jogador))} travou em ${com(queda.contra)}. ${passes(queda.passes)}</p>${quemServia(queda)}` : "";
  return `<h2>${titulo}</h2>${motivo}${htmlDepois()}`;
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
  por(caixa, ajudas.map((a) => `<button type="button" class="idolo" data-acao="ajuda" data-idolo="${esc(a.id)}">${busto(IDOLO[a.id] ?? { id: a.id, cor: "var(--turf)" })}<span><b>${esc(IDOLO[a.id]?.nome ?? "")}</b><small>${NOMES_ESTILO[a.estilo]}</small></span><span class="faz"></span></button>`).join(""));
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
  if (fase === "fim") mostrarGanho($(".lp-r"));
  alerta(rivalCaiu());
  relogio();
}
function alerta(t) {
  const el = $(".lp-alerta", palco);
  if (el) por(el, t ? `<p class="mn-alerta">${esc(t)}</p>` : "");
}

/** The clock, between two `estado`s: by the server's hours, and silent for who listens. */
function relogio() {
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
palco.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  const tipo = b?.dataset.acao;
  if (!tipo || b.disabled || tela !== "jogo") return;
  if (tipo === "dica") return responder(b.dataset.id, b.dataset.nome);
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
  if (tipo === "pronto") jogar("pronto");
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

abrirSala({
  nome: JOGO,
  chave: "linha",
  pagina: "linha-de-passe",
  placa: EXEMPLO,
  textos: {
    resumo: `${REGRA} Quem deixa o tempo acabar perde uma vida.`,
    nota: "São 3 vidas para cada um e 25 segundos por resposta. Na sala, cada um escolhe três ídolos para ajudar.",
    convite: "Te chamaram para uma Linha de Passe.",
    regra: REGRA,
    zap: "Quem jogou com quem? Bora uma Linha de Passe na Geral:",
    comeca: "cada um escolhe três ídolos e a linha começa",
    escolhendo: "Cada um está escolhendo três ídolos. A partida começa já.",
  },
  erros: {
    "already refused": "Esse nome já foi recusado nesta vez. Tente outro.",
    "nobody to swap for": "Não há por quem trocar agora. A ajuda continua com você.",
    "club not allowed now (esgotado)": "Esse clube já valeu 3 vezes nesta linha.",
  },
  calados: ["already used", "one request a turn", "nothing to tell"],
  desenhar: () => (est.fase === "selecao" ? trio.desenhar() : telaJogo()),
  alerta,
});
