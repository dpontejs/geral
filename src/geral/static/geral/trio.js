// The trio of idols, one of each style (docs/features/estilos-dos-idolos.md): the pure pieces of
// its choice, shared by the games that have it and run by the tests with node. The screen is
// trio-tela.js; what each style does is each game's own.
export const NOMES_ESTILO = { maestro: "Maestro", cobrador: "Cobrador", matador: "Matador", driblador: "Driblador", paredao: "Paredão", folclorico: "Folclórico" };

/** The styles I may play an idol with (games/estilos.py pode_usar): borrowed, only his first. */
export const estilosDe = (idolo, minha) => (minha.has(idolo.id) ? idolo.estilos : idolo.estilos.slice(0, 1));

/** Mine first, by style; then the week's that are not mine. */
export function opcoes(catalogo, semana, minha) {
  const ordem = Object.keys(NOMES_ESTILO);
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
