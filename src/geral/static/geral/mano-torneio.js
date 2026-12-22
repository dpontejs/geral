// The tournament's screens (docs/features/mano-torneio.md), the Mano a Mano's and the Garrincha's:
// the sign-ups, the live bracket and the champion, drawn from the `chave` the server sends to
// everyone. mano.js (or garrincha.js) runs the matches (the scene); this draws around them. The
// HTML builders are pure (node tests them); the crests are the real ones (Team.logo), passed in
// from the template, never built here.
import { guardarOrdem, htmlIdolos, mudarOrdem, ordemGuardada, pedirColecao, rolarCamisas, temIdolos } from "./camisas.js";
import { tituloCampeao } from "./festa-3d.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const FASES = { 16: "oitavas", 8: "quartas", 4: "semi", 2: "final" }; // by players in the phase
export const NOME_FASE = { oitavas: "Oitavas", quartas: "Quartas", semi: "Semifinal", final: "Final" };
const DA_FASE = { oitavas: "das oitavas", quartas: "das quartas", semi: "da semifinal", final: "da final" };
const ROTULOS = { vivo: ["vivo", "Ao vivo"], alternadas: ["alt", "Alternadas"], fim: ["fim", "Fim"], wo: ["fim", "W.O."] };
export const MINIMO = 3;
// What changes from one game to the other: the names, the links, what each little ball is.
export const JOGOS = {
  mano: { nome: "Torneio do Mano", lema: "Pênaltis · mata-mata · sorteio na hora", convite: "Bora um torneio de pênaltis no Mano a Mano da Geral?", lances: "as cobranças" },
  garrincha: { nome: "Torneio do Garrincha", lema: "Dribles · mata-mata · sorteio na hora", convite: "Bora um torneio de Garrincha na Geral?", lances: "as posses" },
};
export const MAXIMO = 16;

/** The bracket's size: the smallest of 4, 8 and 16 that fits everyone (as the server's). */
export const tamanhoDaChave = (pessoas) => (pessoas <= 4 ? 4 : pessoas <= 8 ? 8 : 16);

const vencedorDe = (j) => (j && j.vencedor != null ? [j.a, j.b].find((l) => l && l.jogador === j.vencedor) ?? null : null);

/**
 * The bracket's columns, first phase to the final: the matches that exist, and the ones still to
 * come with whoever already won their way into them (the server pairs winners 0-1, 2-3...).
 */
export function rodadas(chave) {
  const jogos = chave.jogos || [];
  if (!jogos.length) return [];
  const colunas = [];
  let antes = null;
  for (let n = jogos.filter((j) => j.fase === jogos[0].fase).length; n >= 1; n /= 2) {
    const fase = FASES[2 * n];
    const desta = jogos.filter((j) => j.fase === fase);
    const lista = Array.from({ length: n }, (_, i) => desta[i] ?? { fase, a: vencedorDe(antes?.[2 * i]), b: vencedorDe(antes?.[2 * i + 1]), placar: null, serie: [[], []], situacao: null, vencedor: null, sumula: null });
    colunas.push({ fase, nome: NOME_FASE[fase], jogos: lista });
    antes = lista;
  }
  return colunas;
}

/** A crest: the real one, over the team's initials (seen when ESPN's image fails). */
function escudo(time, nome, escudos, classe = "tn-esc") {
  const sigla = String(nome || time || "").normalize("NFD").replace(/[^\p{L}]/gu, "").slice(0, 3).toUpperCase();
  const url = escudos[time];
  return `<span class="${classe}" data-sigla="${esc(sigla)}">${url ? `<img src="${esc(url)}" alt="" loading="lazy">` : ""}</span>`;
}

function linha(j, k, eu, escudos) {
  const lado = k ? j.b : j.a;
  if (!lado) return `<div class="tn-linha vaga"><span class="tn-esc"></span><span class="tn-nome">a definir</span><span></span><span></span></div>`;
  const venceu = j.vencedor != null && j.vencedor === lado.jogador;
  const caiu = j.vencedor != null && !venceu;
  const voce = lado.jogador === eu;
  const classe = ["tn-linha", venceu && "venceu", caiu && "caiu", voce && "voce"].filter(Boolean).join(" ");
  const bolas = (j.serie?.[k] || []).map((g) => `<i class="${g ? "g" : "x"}"></i>`).join("");
  const sub = `${lado.bot ? "Bot médio · " : ""}${esc(lado.time_nome)}${voce ? " · você" : ""}`;
  return `<div class="${classe}">${escudo(lado.time, lado.time_nome, escudos)}<span class="tn-nome">${esc(lado.apelido)}<small>${sub}</small></span><span class="tn-bolas">${bolas}</span><span class="lamp tn-gols">${j.placar ? j.placar[k] : ""}</span></div>`;
}

function jogo(j, eu, escudos, slug, assistir = null) {
  let rotulo = "";
  if (j.situacao) {
    const [classe, texto] = ROTULOS[j.situacao];
    rotulo = j.sumula ? `<a class="tn-rotulo ${classe}" href="/jogos/${slug}/s/${esc(j.sumula)}" title="Súmula do jogo">${texto}</a>` : `<span class="tn-rotulo ${classe}">${texto}</span>`;
  }
  // a match on, for who is not playing: a seat in the stands (docs/features/espectador.md)
  const vivo = j.situacao === "vivo" || j.situacao === "alternadas";
  const meu = j.a?.jogador === eu || j.b?.jogador === eu;
  const vendo = assistir?.atual === j.id;
  const botao = assistir?.pode && vivo && !meu ? `<button type="button" class="tn-assistir" data-tn="assistir" data-confronto="${esc(j.id)}"${vendo ? " disabled" : ""}>${vendo ? "Assistindo" : "Assistir"}</button>` : "";
  return `<div class="mn-board tn-jogo${j.a || j.b ? "" : " vazio"}">${rotulo}${linha(j, 0, eu, escudos)}${linha(j, 1, eu, escudos)}${botao}</div>`;
}

/** The whole bracket, phase by phase, with the cup at the end. `eu`: my id (highlighted). */
export function htmlChave(chave, { eu = null, escudos = {}, jogo: slug = "mano", assistir = null } = {}) {
  const colunas = rodadas(chave);
  const c = chave.campeao;
  const taca = c
    ? `${escudo(c.time, c.time_nome, escudos, "tn-esc grande")}<span class="lamp">${esc(c.apelido)}</span><small>${esc(c.time_nome)}</small>`
    : `<span class="lamp apagada">?</span><small>a taça espera</small>`;
  return `<div class="tn-chave" style="--tn-colunas: ${colunas.length}">${colunas
    .map((col) => `<div class="tn-rodada"><h3>${col.nome}</h3>${col.jogos.map((j) => jogo(j, eu, escudos, slug, assistir)).join("")}</div>`)
    .join("")}<div class="tn-rodada"><h3>Campeão</h3><div class="mn-board tn-taca">${taca}</div></div></div>`;
}

/** The board on top: the phase and how many matches are on. */
export function htmlCabecalho(chave, { jogo = "mano" } = {}) {
  let fase = "Inscrições";
  if (chave.fase === "fim") fase = "Fim";
  else if (NOME_FASE[chave.fase]) {
    const vivos = chave.jogos.filter((j) => j.fase === chave.fase && (j.situacao === "vivo" || j.situacao === "alternadas")).length;
    fase = `${NOME_FASE[chave.fase]} · ${chave.proxima_em ? "próxima fase já já" : `${vivos} ao vivo`}`;
  }
  return `<div class="mn-board tn-cab"><span class="lamp">${JOGOS[jogo].nome}</span><span class="lamp tn-fase">${esc(fase)}</span></div>`;
}

/** My last match, in one line: playing, through, out. Null before the draw. */
export function resumo(chave, eu) {
  const meus = chave.jogos.filter((j) => j.a?.jogador === eu || j.b?.jogador === eu);
  const j = meus[meus.length - 1];
  if (!j) return null;
  const k = j.a?.jogador === eu ? 0 : 1;
  const outro = k ? j.a : j.b;
  const placar = `${j.placar[k]} × ${j.placar[1 - k]}`;
  if (j.vencedor == null) return { titulo: `Jogando: ${placar} contra ${outro.apelido}`, texto: "Seu jogo está na cena acima.", sumula: null };
  const proxima = Object.keys(NOME_FASE)[Object.keys(NOME_FASE).indexOf(j.fase) + 1];
  if (j.vencedor === eu) {
    if (j.fase === "final") return { titulo: `Campeão: ${placar} em ${outro.apelido}`, texto: "A taça é sua.", sumula: j.sumula };
    const texto = `A ${NOME_FASE[proxima].toLowerCase()} começa 10 s depois do último jogo ${DA_FASE[j.fase]}.`;
    return { titulo: `Você passou: ${placar} ${outro.bot ? "no" : "em"} ${outro.apelido}${j.situacao === "wo" ? " (W.O.)" : ""}`, texto, sumula: j.sumula };
  }
  return { titulo: `Você caiu: ${placar} para ${outro.apelido}${j.situacao === "wo" ? " (W.O.)" : ""}`, texto: "Fique de olho na chave até a final.", sumula: j.sumula };
}

/** What the ingressos notice asks for (ganho.js), by the ledger's keys: my last match, once over;
 * at the end, the final's for who played it and the title for the champion. */
export function recibos(chave, eu, sala, jogo = "mano") {
  const meus = chave.jogos.filter((j) => j.a?.jogador === eu || j.b?.jogador === eu);
  const j = meus[meus.length - 1];
  const fim = chave.fase === "fim";
  const refs = j?.sumula && (!fim || j.fase === "final") ? [`${jogo}/${j.sumula}`] : [];
  if (fim && chave.campeao?.jogador === eu) refs.push(`${jogo}/${sala}-t`);
  return refs;
}

/** The champion's board: the crest big, "<TEAM> CAMPEÃO" and how the final went. */
export function htmlCampeao(chave, { escudos = {}, acoes = "", jogo = "mano" } = {}) {
  const c = chave.campeao;
  if (!c) return "";
  const final = chave.jogos[chave.jogos.length - 1];
  const vice = final.a?.jogador === c.jogador ? final.b : final.a;
  const k = final.a?.jogador === c.jogador ? 0 : 1;
  const como = final.situacao === "wo" ? " por W.O." : final.serie[0].length > 5 ? " nas alternadas" : "";
  return `<section class="mn-board tn-campeao">${escudo(c.time, c.time_nome, escudos, "tn-esc gigante")}
    <div class="lamp tn-grande">${esc(tituloCampeao(c.time_nome || c.apelido))}</div>
    <p>${esc(c.apelido)} levou o ${JOGOS[jogo].nome} · final ${final.placar[k]} × ${final.placar[1 - k]}${como} contra ${esc(vice.apelido)} (${esc(vice.time_nome)})</p>
    ${acoes ? `<div class="acoes">${acoes}</div>` : ""}</section>`;
}

/** The team grid on its own (selecao.css's), for the sign-up: `marcado` is the team picked. */
export function htmlGrade(times, marcado) {
  return `<ul class="sl-grade tn-grade">${times
    .map((t) => {
      const foco = t.slug === marcado;
      return `<li><button type="button" class="sl-time${foco ? " foco travado" : ""}" data-tn="time" data-valor="${esc(t.slug)}" aria-pressed="${foco}"><img src="${esc(t.escudo)}" alt=""><span>${esc(t.nome)}</span></button></li>`;
    })
    .join("")}</ul>`;
}

/** The sign-ups: who is in (the owner first), the bots to come, the owner's buttons, my team. */
export function htmlInscricoes(est, { eu, sala, link, times, escudos = {}, jogo = "mano", idolos = "" }) {
  const J = JOGOS[jogo];
  const chave = est.torneio;
  const n = chave.inscritos.length;
  const dono = chave.inscritos.find((l) => l.jogador === chave.dono);
  const meu = chave.inscritos.find((l) => l.jogador === eu);
  const bots = n >= MINIMO ? tamanhoDaChave(n) - n : 0;
  const itens = chave.inscritos.map(
    (l) => `<li>${escudo(l.time, l.time_nome, escudos)}<b>${esc(l.apelido)}</b>${l.jogador === chave.dono ? ' <span class="tn-dono">dono</span>' : ""}${l.jogador === eu ? ' <span class="tn-voce">você</span>' : ""}<small>${esc(l.time_nome)}</small></li>`,
  );
  for (let i = 1; i <= bots; i++) itens.push(`<li class="bot"><span class="tn-esc" data-sigla="?"></span><b>Bot</b><small>time sorteado no começo</small></li>`);
  const contagem =
    n >= MINIMO
      ? `<div class="lamp">${n} inscrito${n > 1 ? "s" : ""} · chave de ${tamanhoDaChave(n)}</div><p>${bots ? `${bots} vaga${bots > 1 ? "s viram bots médios" : " vira bot médio"}. Nenhum bot enfrenta outro bot na 1ª fase.` : "Chave cheia, sem bots."}</p>`
      : `<div class="lamp">${n} inscrito${n > 1 ? "s" : ""}</div><p>Falta${MINIMO - n > 1 ? "m" : ""} ${MINIMO - n} para começar. Mande o link para a turma.</p>`;
  const pedidos = est.pedidos?.length
    ? `<div class="mn-pedido tn-pedidos" role="group" aria-label="Pedidos para entrar">${est.pedidos
        .map((p) => `<p><b>${esc(p.apelido)}</b> (${esc(p.time_nome)}) pede para entrar.</p><div class="acoes"><button class="btn lamp-btn" type="button" data-tn="aceitar" data-jogador="${p.jogador}">Aceitar</button><button class="btn secondary" type="button" data-tn="recusar" data-jogador="${p.jogador}">Recusar</button></div>`)
        .join("")}</div>`
    : "";
  const zap = `https://wa.me/?text=${encodeURIComponent(`${J.convite} ${link}`)}`;
  const comecar = est.dono ? `<button class="btn lamp-btn" type="button" data-tn="comecar"${n < MINIMO ? " disabled" : ""}>Começar torneio</button>` : "";
  return `<div class="tn-insc">
    <section class="ticket tn-convite">
      <div class="tn-faixa"><div><h2>${J.nome}</h2><span>${J.lema}</span></div><div class="tn-codigo" aria-label="Código">${esc(sala.toUpperCase())}</div></div>
      <div class="tn-corpo">
        <ul class="tn-inscritos">${itens.join("")}</ul>
        <div class="mn-board tn-contagem">${contagem}</div>
        ${pedidos}
        <div class="acoes">${comecar}<button class="btn${est.dono ? " secondary" : " lamp-btn"}" type="button" data-tn="copiar" data-link="${esc(link)}">Copiar link</button><a class="btn secondary" href="${zap}" target="_blank" rel="noopener">Mandar no Zap</a></div>
        <p class="fine">${est.dono ? "Você é o dono: só você começa." : `Só o dono (${esc(dono?.apelido ?? "")}) começa.`} Até ${MAXIMO} pessoas; com ${MINIMO} ou mais já dá. ${est.publica ? "Torneio público: aparece nas salas abertas." : "Torneio privado: só entra quem tem o link, e o dono aprova."}</p>
      </div>
    </section>
    <section class="sl tn-time" aria-label="Seu time">
      <header class="sl-faixa"><h2>Seu time</h2><div class="sl-modo">Pode repetir</div></header>
      ${htmlGrade(times, meu?.time)}
      ${idolos}
      <p class="tn-nota">Dá para trocar até o dono começar. Time repetido no mesmo jogo: quem entrou depois veste a reserva.</p>
    </section>
  </div>`;
}

/**
 * The tournament's panel in `el`. `acao(tipo, dados)`: the room's action (HTTP status back);
 * `aoNovo()`: the owner's "Novo torneio". `mostrar(est, modo)`: "cheio" (not playing: the whole
 * screen), "dobra" (playing: the bracket folded under the scene), "fim" (my match is over).
 */
export function criarTorneio({ el, sala, eu, link, times, acao, aoNovo, jogo = "mano" }) {
  const escudos = Object.fromEntries(times.map((t) => [t.slug, t.escudo]));
  let novo = null; // the next tournament's id, once the owner made it
  let ultimo = null;
  let escalados = ""; // `team:order` the server has
  const meuTime = (chave) => chave.inscritos.find((l) => l.jogador === eu())?.time;
  /** My idols of the club I signed up with go to the server, in the order I left them. */
  async function escalar() {
    const time = ultimo && meuTime(ultimo[0].torneio);
    if (!time || !temIdolos(time) || ultimo[1] === "dobra") return;
    const ordem = ordemGuardada(time);
    const chave = `${time}:${ordem}`;
    if (chave === escalados) return;
    escalados = chave;
    let status = await acao("idolos", { ordem });
    for (let i = 0; status === 429 && i < 5 && escalados === chave; i++) {
      await new Promise((r) => setTimeout(r, 350));
      if (escalados === chave) status = await acao("idolos", { ordem });
    }
    if (status !== 204 && escalados === chave) escalados = ""; // the next photo tries again
  }
  pedirColecao(() => ultimo && mostrar(...ultimo));
  el.addEventListener("error", (e) => e.target.tagName === "IMG" && e.target.closest(".tn-esc") && e.target.remove(), true);
  el.addEventListener("click", async (e) => {
    const idolo = e.target.closest('[data-sl="idolo"]');
    if (idolo) {
      const time = meuTime(ultimo[0].torneio);
      guardarOrdem(time, mudarOrdem(ordemGuardada(time), idolo.dataset.valor));
      mostrar(...ultimo);
      return el.querySelector(`[data-sl="idolo"][data-valor="${idolo.dataset.valor}"]`)?.focus();
    }
    const b = e.target.closest("[data-tn]");
    if (!b || b.disabled) return;
    const tipo = b.dataset.tn;
    if (tipo === "copiar") {
      try {
        await navigator.clipboard.writeText(b.dataset.link);
        b.textContent = "Copiado";
      } catch {
        /* the link is on screen */
      }
      return;
    }
    if (tipo === "novo") return aoNovo(b);
    const dados =
      tipo === "time" ? { time: b.dataset.valor } : tipo === "assistir" ? { confronto: b.dataset.confronto || null } : b.dataset.jogador ? { jogador: Number(b.dataset.jogador) } : {};
    b.disabled = true;
    await acao(tipo === "time" ? "trocar_time" : tipo, dados);
    b.disabled = false;
  });

  function mostrar(est, modo) {
    ultimo = [est, modo];
    const chave = est.torneio;
    el.hidden = false;
    escalar();
    if (chave.fase === "inscricoes") {
      const time = meuTime(chave);
      const idolos = temIdolos(time)
        ? `<section class="sl-armario" aria-label="Seus ídolos"><header>Seus ídolos</header>${htmlIdolos({ time, ordem: ordemGuardada(time), vez: jogo === "garrincha" ? "posse" : "cobrança" })}</section>`
        : "";
      const html = htmlInscricoes(est, { eu: eu(), sala, link, times, escudos, jogo, idolos });
      if (el.__html !== html) {
        const rolagem = el.querySelector(".sl-camisas")?.scrollLeft ?? null;
        el.innerHTML = el.__html = html;
        rolarCamisas(el.querySelector(".sl-camisas"), rolagem, false);
      }
      return;
    }
    let topo = "";
    if (chave.fase === "fim") {
      const acoes = novo
        ? `<a class="btn lamp-btn" href="/jogos/${jogo}/t/${esc(novo)}">Entrar no novo</a>`
        : est.dono
          ? `<button class="btn lamp-btn" type="button" data-tn="novo">Novo torneio</button>`
          : "";
      topo = htmlCampeao(chave, { escudos, acoes, jogo }) + `<p class="fine tn-link">A súmula do torneio fica neste link: <a href="${esc(link)}">${esc(link)}</a></p>`;
    } else {
      const r = resumo(chave, eu());
      if (r && modo !== "dobra")
        topo = `<div class="ticket tn-sua"><div><b>${esc(r.titulo)}</b><p class="fine">${esc(r.texto)}</p></div>${r.sumula ? `<a class="btn secondary" href="/jogos/${jogo}/s/${esc(r.sumula)}">Ver súmula</a>` : ""}</div>`;
      topo = htmlCabecalho(chave, { jogo }) + topo;
    }
    const pagos = modo === "dobra" ? [] : recibos(chave, eu(), sala, jogo);
    topo += pagos.map((ref) => `<div data-ganho="${esc(ref)}"></div>`).join("");
    // not playing a match now (mine is over, or I am out): the matches on can be watched
    const assistir = { pode: Boolean(est.espectador) || est.fase === "torneio" || est.fase === "fim", atual: est.assistindo ?? null };
    const corpo = htmlChave(chave, { eu: eu(), escudos, jogo, assistir }) + `<p class="fine">Bolinhas: ${JOGOS[jogo].lances} de cada um (acesa, gol). "Alternadas" depois das cinco. Toque no rótulo de um jogo que acabou para ver a súmula.</p>`;
    const aberto = el.querySelector("details")?.open ?? false;
    const visto = chave.jogos.find((j) => j.id === est.assistindo);
    const arquibancada = visto
      ? `<div class="ticket tn-sua"><div><b>Na arquibancada</b><p class="fine">Assistindo ${esc(visto.a?.apelido ?? "")} × ${esc(visto.b?.apelido ?? "")}.</p></div><button class="btn secondary" type="button" data-tn="assistir" data-confronto="">Voltar à chave</button></div>`
      : "";
    const html = arquibancada + (modo === "dobra" && chave.fase !== "fim" ? `<details class="tn-dobra"${aberto ? " open" : ""}><summary>Chave do torneio</summary>${topo}${corpo}</details>` : topo + corpo);
    if (el.__html !== html) el.innerHTML = el.__html = html;
    if (pagos.length) import("./ganho.js").then((g) => pagos.forEach((ref) => g.mostrarGanho(el.querySelector(`[data-ganho="${CSS.escape(ref)}"]`), ref)));
  }
  return {
    mostrar,
    esconder() {
      el.hidden = true;
    },
    novo(id) {
      novo = id;
      if (ultimo) mostrar(...ultimo);
    },
  };
}
