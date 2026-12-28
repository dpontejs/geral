// Linha de Passe: the pure pieces of its screens (no DOM, no network), run by the tests with node.

// ---- the search: the same order as the server's (games/linha/elos.py buscar) -------------------
/** Case, accents and extra spaces aside (games/onde_jogou.py normalize). */
export const normalizar = (t) => String(t).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/ß/g, "ss").trim().split(/\s+/).join(" ");

const anos = (de, ate) => (de == null ? "" : de === ate ? String(de) : `${de} a ${ate}`);
/** The API's rows ([id, name, first year?, last year?]) ready to search: the names normalized once. */
export const indice = (linhas) => linhas.map(([id, nome, de, ate]) => ({ id, nome, nota: anos(de, ate), chave: normalizar(nome) }));

/** Whole words first, then the names that start with it, then the rest; in each, the list's order
 * (the players': the best known first). */
export function buscar(lista, texto, limite = 7) {
  const p = normalizar(texto);
  if (!p) return [];
  const grupos = [[], [], []];
  for (const item of lista) {
    if (!item.chave.includes(p)) continue;
    grupos[` ${item.chave} `.includes(` ${p} `) ? 0 : item.chave.startsWith(p) ? 1 : 2].push(item);
  }
  return grupos.flat().slice(0, limite);
}

// ---- words ---------------------------------------------------------------------------------------
/** "Mica (Dalmir Estigarribia)" -> the name for the lamps and what tells him from another. */
export function partes(nome) {
  const [curto, resto = ""] = String(nome).split(" (");
  return { curto, resto: resto.replace(/\)$/, "") };
}
export const curto = (nome) => partes(nome).curto;
/** The longest word, which the lamps must fit in one line. */
export const maiorPalavra = (nome) => Math.max(...nome.split(/[\s-]+/).map((p) => p.length));
export const anosDe = (j) => anos(...j.anos);
const LIMITE = 3; // elos.py LIMITE

export const ESTILOS = {
  maestro: ["Maestro", "Pula a vez: o rival responde."],
  cobrador: ["Cobrador", "Mais 15 segundos."],
  matador: ["Matador", "Rival com 8 segundos nas duas próximas vezes."],
  driblador: ["Driblador", "Troca o jogador da vez."],
  paredao: ["Paredão", "Segura uma queda, só nesta vez."],
  folclorico: ["Folclórico", "Sopra três nomes: um serve."],
};

/** The line's players and how each one came in; a skipped turn repeats the player: no new step. */
export const nos = (linha) =>
  linha
    .filter((p) => p.como !== "maestro")
    .map((p) => ({
      nome: curto(p.jogador.nome),
      elo: p.como === "comeco" ? "Começo" : p.como === "driblador" ? "Drible" : `${p.clube} · ${p.como === "var" ? "VAR" : p.ano}`,
    }));

/** The clubs close to their limit in this line. */
export const clubesGastos = (clubes) =>
  clubes
    .filter((c) => c.vezes >= LIMITE - 1)
    .map((c) => (c.vezes >= LIMITE ? `${c.nome} não vale mais` : `${c.nome} já valeu ${c.vezes} de ${LIMITE} vezes`))
    .join(" · ");

const quem = (est, i) => (i === est.voce ? "Você" : est.jogadores[i].apelido);

/** What happened just before this turn, or bends it. */
export function avisoDaVez(est) {
  const passo = est.linha.at(-1);
  if (!passo || est.da_vez == null) return "";
  const frases = [];
  if (passo.como === "maestro") frases.push(`${quem(est, passo.por)} pulou a vez.`);
  if (passo.como === "driblador") frases.push(`${quem(est, passo.por)} trocou o jogador.`);
  if (passo.como === "var") frases.push("O VAR confirmou o passe.");
  if (passo.como === "comeco" && est.comecou_por === "sem_resposta") frases.push("Ninguém mais servia: linha nova, sem perder vida.");
  if (est.total === 8) frases.push(`${quem(est, 1 - est.da_vez)} chamou o matador: só 8 segundos.`);
  if (est.segura) frases.push(est.da_vez === est.voce ? "O paredão segura a sua queda nesta vez." : `O paredão de ${quem(est, est.da_vez)} segura a queda nesta vez.`);
  return frases.join(" ");
}

/** The seconds a refused name cost, or nothing when it cost none. */
export function custou(custo) {
  if (!(custo >= 0.1)) return "";
  return ` Menos ${String(custo).replace(".", ",")} segundo${custo < 2 ? "" : "s"}.`;
}
export function textoRecusa({ motivo, jogador, clube, custo }, atual, rival) {
  const nome = curto(jogador.nome);
  const com = curto(atual.nome);
  if (motivo === "repetido") return `${nome} já saiu nesta linha. Tente outro nome.`;
  if (motivo === "esgotado") return `${nome} jogou com ${com}, mas o clube (${clube}) já valeu ${LIMITE} vezes nesta linha.`;
  if (motivo === "var_negado") return `O VAR não confirmou: ${rival} não aceitou ${nome} com ${com} (${clube}).${custou(custo)}`;
  return `Nos nossos dados, ${nome} não esteve com ${com}.${custou(custo)}`;
}

/** "A, B e C", each name with its club. */
export function serviam(lista) {
  const nomes = lista.map((j) => [curto(j.nome), j.clube]);
  return nomes.map(([nome, clube], i) => ({ nome, clube, depois: i === nomes.length - 1 ? "." : i === nomes.length - 2 ? " e " : ", " }));
}

/** The match ended with lives left on both sides: somebody left. */
export const foiWo = (est) => est.vencedor != null && est.vidas[1 - est.vencedor] > 0;

// ---- the trio: one of each style -------------------------------------------------------------------
/** The styles I may play an idol with (games/estilos.py pode_usar): borrowed, only his first. */
export const estilosDe = (idolo, minha) => (minha.has(idolo.id) ? idolo.estilos : idolo.estilos.slice(0, 1));

/** Mine first, by style; then the week's that are not mine. */
export function opcoes(catalogo, semana, minha) {
  const ordem = Object.keys(ESTILOS);
  const por = Object.fromEntries(catalogo.map((i) => [i.id, i]));
  return {
    minhas: catalogo.filter((i) => minha.has(i.id)).sort((a, b) => ordem.indexOf(a.estilos[0]) - ordem.indexOf(b.estilos[0])),
    semana: semana.filter((id) => por[id] && !minha.has(id)).map((id) => por[id]),
  };
}

/** The trio with this idol in this style: he takes the place of the one in the same style, or of
 * the first one picked when it is full. */
export function escalar(trio, id, estilo) {
  const onde = trio.findIndex((i) => i.id === id);
  const novo = { id, estilo };
  if (onde >= 0) return trio.map((i, n) => (n === onde ? novo : i)).filter((i) => i === novo || i.estilo !== estilo);
  const igual = trio.findIndex((i) => i.estilo === estilo);
  if (igual >= 0) return trio.map((i, n) => (n === igual ? novo : i));
  return [...trio, novo].slice(-3);
}
export const tirar = (trio, id) => trio.filter((i) => i.id !== id);

/** A tap on an idol: out if he is in; else in, in the first of his styles nobody has yet. */
export function tocar(trio, idolo, minha) {
  if (trio.some((i) => i.id === idolo.id)) return tirar(trio, idolo.id);
  const estilos = estilosDe(idolo, minha);
  return escalar(trio, idolo.id, estilos.find((e) => !trio.some((i) => i.estilo === e)) ?? estilos[0]);
}

/** The last trio played with, if every one of them may still play; else none. */
export function trioValido(guardado, catalogo, semana, minha) {
  if (!Array.isArray(guardado) || guardado.length !== 3) return [];
  const pode = guardado.every((g) => {
    const idolo = catalogo.find((i) => i.id === g?.id);
    return idolo && (minha.has(g.id) || semana.includes(g.id)) && estilosDe(idolo, minha).includes(g.estilo);
  });
  const diferentes = (campo) => new Set(guardado.map((g) => g?.[campo])).size === 3;
  return pode && diferentes("id") && diferentes("estilo") ? guardado.map(({ id, estilo }) => ({ id, estilo })) : [];
}
