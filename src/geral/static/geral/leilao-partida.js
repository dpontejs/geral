// Leilão: a match of the round on screen, as in the Figurinha: every goal and at least four lances
// in 3D (figurinha-cena.js), the shootout kick by kick, then the result; without WebGL, the list. The scene
// outlives the page's redraws: each `estado` puts the same element back.
import { esc, inicioDosLances, lancesNaTela, narracao, nomeCurto, placarAntes } from "/static/geral/figurinha-ui.js";
import { cobrancasDe } from "/static/geral/leilao-ui.js";
import { gerador, roteiro } from "/static/geral/roteiro-lance.js";

const LEITURA_MS = 5000; // without the scene: time to read the list
let atual = null; // {chave, el, api, relogio}
let sem3d = false; // the renderer failed once: this page shows the lists
let criarCena = null;
/** The scene's code, asked for while the first sale runs. */
export const carregarCena = () => import("/static/geral/figurinha-cena.js").then((m) => (criarCena = m.criarCena));

export function largarPartida() {
  if (!atual) return;
  clearTimeout(atual.relogio);
  atual.api?.destruir();
  atual.el.remove();
  atual = null;
}

/** Shows match `r` in `el` and calls `aoFim(chave)` once it was seen. `acabou`: seen before. */
export function assistirPartida(el, jogo) {
  if (atual?.chave !== jogo.chave) {
    largarPartida();
    const caixa = document.createElement("div");
    atual = { chave: jogo.chave, el: caixa, api: null, relogio: 0 };
    el.append(caixa);
    if (jogo.acabou || !comCena(caixa, jogo)) comLista(caixa, jogo);
    return;
  }
  el.append(atual.el);
}

function fim(jogo, ms) {
  const { chave, aoFim } = jogo;
  atual.relogio = setTimeout(() => atual?.chave === chave && aoFim(chave), ms);
}

/** The final score and who scored. */
function resultado({ r, est, nome }) {
  const gols = r.lances.filter((l) => l.tipo === "gol").sort((x, y) => x.minuto - y.minuto);
  const de = (t) => gols.filter((l) => l.time === t).map((l) => `${esc(nomeCurto(est.cartas[l.autor]?.nome ?? ""))} ${l.minuto}'`).join(", ") || "sem gols";
  const pen = r.penaltis ? `<small>Pênaltis: ${r.penaltis[0]} × ${r.penaltis[1]}</small>` : "";
  const lado = r.a === est.voce ? 0 : r.b === est.voce ? 1 : null;
  const linha =
    lado == null
      ? `<span class="ganhou">${esc(nome(r.vencedor === 0 ? r.a : r.b))} VENCEU</span>`
      : r.vencedor === lado
        ? '<span class="ganhou">VITÓRIA</span>'
        : '<span class="perdeu">DERROTA · −1 ♥</span>';
  return `<b>FIM DE JOGO</b><span class="lamp">${r.placar[0]} × ${r.placar[1]}</span>${pen}${linha}<small>${esc(nome(r.a))}: ${de(0)}</small><small>${esc(nome(r.b))}: ${de(1)}</small>`;
}

function comLista(caixa, jogo) {
  const { est, r, nome, carta } = jogo;
  const lances = lancesNaTela(r.lances);
  caixa.innerHTML = `<div class="ticket fg-painel"><h2>${esc(nome(r.a))} ${r.placar[0]} × ${r.placar[1]} ${esc(nome(r.b))}</h2>
    <ol class="fg-lances">${lances.map((l) => `<li class="${l.tipo === "gol" ? "gol" : ""}">${l.autor ? `<span class="fg-mini">${carta(est.cartas[l.autor])}</span>` : ""}<div><b>${l.tipo === "gol" ? "GOL" : l.tipo === "trave" ? "TRAVE" : "DEFESA"} · ${esc(nome(l.time === 0 ? r.a : r.b))}</b><span>${esc(narracao(l, est.cartas))}</span></div></li>`).join("")}</ol>
    ${r.penaltis ? `<p>Pênaltis: ${r.penaltis[0]} × ${r.penaltis[1]}</p>` : ""}
    <p><b>${esc(nome(r.vencedor === 0 ? r.a : r.b))} venceu.</b></p></div>`;
  fim(jogo, LEITURA_MS);
}

/** The scene, or false when there is none to show (no WebGL, no lance, nobody to shoot). */
function comCena(caixa, jogo) {
  const { est, r, chave, nome, carta, pode, recebido } = jogo;
  if (sem3d || !criarCena) return false;
  const itens = [...lancesNaTela(r.lances), ...cobrancasDe(r, gerador(`${chave}:pen`))]
    .map((lance, i) => {
      const [ataque, defesa] = lance.time === 0 ? r.times : [r.times[1], r.times[0]];
      const kits = { ataque: r.camisas[lance.time], defesa: r.camisas[1 - lance.time] };
      return { roteiro: roteiro(lance, ataque, defesa, est.cartas, `${chave}:${i}`), kits, lance };
    })
    .filter((it) => it.roteiro.chute.de);
  if (!itens.length) return false;
  caixa.innerHTML = `<div class="fg-palco3d"><div class="fg-cena-el"></div><div class="fg-m3d board"></div><div class="fg-autor"></div>
    ${pode ? '<button type="button" class="btn fg-p fg-pular" data-pular>Pular</button>' : ""}<div class="fg-apito" role="status" hidden></div></div>`;
  const $ = (s) => caixa.querySelector(s);
  const mostrar = (l, decidido) => {
    const [ga, gb] = l.disputa ? r.placar : placarAntes(r.lances, l);
    const bolas = (t) => r.cobrancas.slice(0, l.k + (decidido ? 1 : 0)).filter((c) => c.time === t).map((c) => (c.gol ? "●" : "○")).join("") || "·";
    const meio = l.disputa ? `<span class="fg-bol">${bolas(0)}</span><span class="min">PÊNALTIS</span><span class="fg-bol">${bolas(1)}</span>` : `<span class="lamp">${ga}</span><span class="min">${l.minuto}'</span><span class="lamp">${gb}</span>`;
    $(".fg-m3d").innerHTML = `<span>${esc(nome(r.a))}</span>${meio}<span>${esc(nome(r.b))}</span>`;
    const c = est.cartas[l.autor];
    const hab = decidido && est.cartas[l.habilidade]?.habilidade?.texto;
    const quando = l.disputa ? `cobrança ${Math.floor(l.k / 2) + 1}` : `${l.minuto}'`;
    const quem = `${c ? `${esc(nomeCurto(c.nome))}, ` : ""}${quando}`;
    const oQue = l.disputa ? { gol: "Gol!", defesa: "O goleiro pegou!", trave: "Na trave!" }[l.tipo] : narracao(l, est.cartas);
    $(".fg-autor").innerHTML = `${c ? `<span class="fg-mini">${carta(c)}</span>` : ""}<div class="fg-fala"><b>${quem}</b>${decidido ? `<span>${esc(oQue)}</span>` : ""}${hab ? `<span class="fg-tag">${esc(hab)}</span>` : ""}</div>`;
  };
  try {
    atual.api = criarCena($(".fg-cena-el"), { aoLance: (i) => mostrar(itens[i].lance, false), aoDesfecho: (i) => mostrar(itens[i].lance, true) });
  } catch {
    sem3d = true; // WebGL refused after all (a blocked driver, a lost context)
    return false;
  }
  $("[data-pular]")?.addEventListener("click", () => atual?.api.pular());
  const desde = inicioDosLances(est, recebido);
  // a page in the background draws no frames: the clock ends it, or the room waits for the limit
  fim(jogo, desde + itens.reduce((s, it) => s + it.roteiro.duracao * 1000, 0) - performance.now() + 1500);
  atual.api.tocar(itens, { desde, cartas: est.cartas }).then(() => {
    if (atual?.chave !== chave) return;
    $(".fg-m3d").innerHTML = $(".fg-autor").innerHTML = "";
    $("[data-pular]")?.remove();
    $(".fg-apito").innerHTML = resultado(jogo);
    $(".fg-apito").hidden = false;
    jogo.aoFim(chave);
  });
  return true;
}
