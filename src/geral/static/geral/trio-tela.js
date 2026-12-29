// The screen where each one picks the trio of idols, one of each style, for the games on
// sala-de-dois.js. The pure rules are trio.js; what each style does (`efeitos`) is the game's.
import { esc, htmlQuadro, TROCAR } from "./escolha.js";
import { $, ERRO, est, falar, guardar, jogar, ler, mostrar, palco, por, recado, restam, rival, suave, tela, texto } from "./sala-de-dois.js";
import { escalar, estilosDe, NOMES_ESTILO, opcoes, tocar, trioValido } from "./trio.js";

const V = new URL(import.meta.url).search; // the deploy's version, for the photos
const IDOLOS = JSON.parse(document.getElementById("lp-idolos").textContent);
export const IDOLO = Object.fromEntries(IDOLOS.map((i) => [i.id, i]));
export const busto = (i) => `<img class="busto" src="/static/geral/idolos/${esc(i.id)}.webp${V}" alt="" width="300" height="280" style="--cor:${esc(i.cor)}">`;

/** `chave`: the game's, for the last trio; `doBot`: what is said of the bot's idols; `comTime`:
 * the footer goes back to the club. */
export function criarTrio({ nome, chave, efeitos, doBot, comTime = false }) {
  const TRIO = `geral:trio:${chave}`; // the last trio played with, in this browser
  let minha = null; // the ids of my collection; null while it is asked for
  let trio = [];
  let trioDe = 0; // the match the trio on screen is for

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

  function desenhar() {
    const s = est.selecao;
    if (tela !== "trio" || trioDe !== est.partida) {
      // back from the club's grid the picks are still here; another match starts from the last trio
      if (trioDe !== est.partida) trio = [];
      trioDe = est.partida;
      mostrar(
        "trio",
        htmlQuadro({
          titulo: "Seu trio",
          modo: nome,
          placa: '<div class="board lp-trio"></div>',
          cabeca: "Um de cada estilo",
          corpo: `<div class="lp-idolos"></div>${ERRO}`,
          rodape: `${comTime ? TROCAR : ""}<span class="lp-rival"></span><button class="sl-btn cheio" type="button" data-acao="pronto">Pronto</button>`,
        }),
      );
      $(".sl-faixa").insertAdjacentHTML("beforeend", '<div class="sl-relogio"><span>Tempo</span><b></b></div>');
      falar("Escolha seu trio de ídolos: um de cada estilo.");
      palco.scrollIntoView({ block: "start", behavior: suave() });
      const abrir = () => {
        if (!trio.length) trio = trioValido(ler(TRIO), IDOLOS, s.semana, minha);
        if (tela === "trio" && est?.selecao) remendar();
      };
      if (minha) abrir();
      else pedirColecao().then(abrir);
    }
    remendar();
  }

  function remendar() {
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
          ? `<div class="lp-dois" role="group" aria-label="Estilo de ${esc(i.nome)}">${dois.map((e) => `<button type="button" data-estilo="${e}" data-idolo="${esc(i.id)}" aria-pressed="${e === t.estilo}"${pronto ? " disabled" : ""}>${NOMES_ESTILO[e]}</button>`).join("")}</div>`
          : `<i>${NOMES_ESTILO[t.estilo]}</i>`;
      return `<div class="lp-vaga">${busto(i)}<div><b>${esc(i.nome)}</b>${escolha}<p>${efeitos[t.estilo]}</p></div></div>`;
    };
    patch($(".lp-trio"), [0, 1, 2].map((n) => vaga(trio[n])).join(""));
    if (minha) {
      const { minhas, semana } = opcoes(IDOLOS, s.semana, minha);
      const cartao = (i) => {
        const uso = trio.find((t) => t.id === i.id);
        const dois = estilosDe(i, minha).length > 1;
        return `<li>${dois ? '<span class="lp-dois-tag">2 estilos</span>' : ""}<button type="button" class="idolo${uso ? " on" : ""}" data-idolo="${esc(i.id)}" aria-pressed="${Boolean(uso)}"${pronto ? " disabled" : ""}>${busto(i)}<span><b>${esc(i.nome)}</b><small>${NOMES_ESTILO[uso?.estilo ?? i.estilos[0]]}</small></span></button></li>`;
      };
      const lista = (titulo, itens, classe) => (itens.length ? `<h4>${titulo}</h4><ul class="${classe}">${itens.map(cartao).join("")}</ul>` : "");
      patch(
        $(".lp-idolos"),
        `${lista("Da sua coleção", minhas, "lp-minhas")}${lista("Ídolos da semana", semana, "lp-semana")}<p>${minhas.length ? "Os da semana trocam na segunda-feira. Os seus ficam com você." : "Todo mundo pode usar os da semana. Eles trocam na segunda-feira."}</p>`,
      );
    } else por($(".lp-idolos"), "<p>Buscando os seus ídolos.</p>");
    const outro = rival();
    texto($(".lp-rival"), outro.bot ? doBot : s.lados[1 - est.voce].pronto ? `${outro.apelido} já escolheu` : `${outro.apelido} está escolhendo`);
    const botao = $('[data-acao="pronto"]', palco);
    botao.disabled = pronto || trio.length < 3;
    texto(botao, pronto ? "Esperando" : "Pronto");
    const voltar = $('[data-sl="trocar-time"]', palco);
    if (voltar) voltar.disabled = pronto;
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
  async function mandar() {
    if (trio.length < 3 || est.selecao?.lados[est.voce].pronto) return;
    guardar(TRIO, trio);
    if (!(await jogar("estilos", { idolos: trio })) && est?.selecao && tela === "trio") remendar();
  }

  palco.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (tela !== "trio" || !b || b.disabled) return;
    if (b.dataset.idolo) {
      trio = b.dataset.estilo ? escalar(trio, b.dataset.idolo, b.dataset.estilo) : tocar(trio, IDOLO[b.dataset.idolo], minha);
      recado("");
      remendar();
    } else if (b.dataset.acao === "pronto") mandar();
    else if (b.dataset.sl === "trocar-time") jogar("time", { time: null });
  });
  setInterval(() => {
    if (tela !== "trio" || !est?.selecao) return;
    const s = restam();
    texto($(".sl-relogio b"), String(Math.ceil(s)));
    // time is nearly up with the trio chosen: it goes, or the server would pick another
    if (s < 1.2 && minha && trio.length === 3 && !est.selecao.lados[est.voce].pronto) mandar();
  }, 100);

  return { desenhar };
}
