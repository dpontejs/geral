// Futebol de Botão: the pure pieces of its screen (no DOM, no network), run by the tests with node.
// `M` is the table's own numbers (games/botao/mesa.py), which the page brings from the server.
//
// Everything here is in the table's coordinates, the server's: side 0 attacks x = LARGURA. Only
// `paraTela` and `paraMesa` know how the table lies on the screen.

// ---- the table on the screen ---------------------------------------------------------------------
/** `vista`: {lado, pe}. Who plays on side 1 sees the table from the other end (half a turn), so
 * everyone attacks the same way: to the right, or up on a phone (`pe`, the table standing). */
export function paraTela([x, y], { lado, pe }, M) {
  const [a, b] = lado ? [M.LARGURA - x, M.ALTURA - y] : [x, y];
  return pe ? [b, M.LARGURA - a] : [a, b];
}
/** And back: where on the table a point of the screen is. */
export function paraMesa([x, y], { lado, pe }, M) {
  const [a, b] = pe ? [M.LARGURA - y, x] : [x, y];
  return lado ? [M.LARGURA - a, M.ALTURA - b] : [a, b];
}
/** The piece's place in the photo's list: the ball, then four buttons and the keeper of each side. */
export const indice = (lado, botao) => 1 + 5 * lado + botao;

// ---- the pull ----------------------------------------------------------------------------------------
export const PUXAO = { min: 18, max: 170 }; // table units: less is giving up, more is full force
/** The kick of a button at `b` pulled to `p`, or null when it is too short to be one. */
export function puxar(b, p) {
  const [dx, dy] = [b[0] - p[0], b[1] - p[1]];
  const d = Math.hypot(dx, dy);
  return d < PUXAO.min ? null : { angulo: Math.atan2(dy, dx), forca: Math.min(1, d / PUXAO.max) };
}
/** The angle `desvio` degrees to the right (as who kicks sees it) of the line from `b` to the ball. */
export function anguloDaBola(b, bola, desvio) {
  const a = Math.atan2(bola[1] - b[1], bola[0] - b[0]) + (desvio * Math.PI) / 180;
  return Math.atan2(Math.sin(a), Math.cos(a));
}
export function textoDesvio(d) {
  if (!d) return "direto na bola";
  const n = String(Math.abs(d)).replace(".", ",");
  return `${n} ${Math.abs(d) === 1 ? "grau" : "graus"} à ${d > 0 ? "direita" : "esquerda"} da bola`;
}

// ---- the maestro's aim: mesa.py's physics, only what happens when he kicks -----------------------------
// No curve, no matador's push, no driblador's way through: those belong to who kicks. If it strays a
// little from the server's, nothing breaks: this only draws dots.
function colidir(a, b, M) {
  let [dx, dy] = [b.x - a.x, b.y - a.y];
  const soma = a.r + b.r;
  const d = Math.hypot(dx, dy);
  if (d >= soma) return;
  [dx, dy] = d ? [dx / d, dy / d] : [1, 0];
  const inv = a.inv + b.inv;
  const k = (soma - d) / inv;
  a.x -= dx * k * a.inv;
  a.y -= dy * k * a.inv;
  b.x += dx * k * b.inv;
  b.y += dy * k * b.inv;
  const v = (b.vx - a.vx) * dx + (b.vy - a.vy) * dy;
  if (v < 0) {
    const q = (-M.CHOQUE * v) / inv;
    a.vx -= q * a.inv * dx;
    a.vy -= q * a.inv * dy;
    b.vx += q * b.inv * dx;
    b.vy += q * b.inv * dy;
  }
  a.ativo = b.ativo = true;
}
function borda(c, M) {
  if (c.x < c.r) (c.x = c.r), (c.vx = Math.abs(c.vx) * M.PAREDE);
  else if (c.x > M.LARGURA - c.r) (c.x = M.LARGURA - c.r), (c.vx = -Math.abs(c.vx) * M.PAREDE);
  if (c.y < c.r) (c.y = c.r), (c.vy = Math.abs(c.vy) * M.PAREDE);
  else if (c.y > M.ALTURA - c.r) (c.y = M.ALTURA - c.r), (c.vy = -Math.abs(c.vy) * M.PAREDE);
}
/** One step for every piece; true when the ball is in a goal. */
function passo(todos, dt, M) {
  const ativos = [];
  const quietos = [];
  for (const c of todos) {
    if (!c.ativo) {
      quietos.push(c);
      continue;
    }
    ativos.push(c);
    c.x += c.vx * dt;
    c.y += c.vy * dt;
    const f = 1 - c.atrito * dt;
    c.vx *= f;
    c.vy *= f;
    if (c.vx * c.vx + c.vy * c.vy < M.PARADO * M.PARADO) {
      c.vx = c.vy = 0;
      c.ativo = false;
    }
  }
  ativos.forEach((a, n) => {
    for (const outros of [quietos, ativos.slice(n + 1)]) for (const b of outros) colidir(a, b, M);
  });
  const meio = M.ALTURA / 2;
  for (const c of todos) {
    if (c === todos[0] && Math.abs(c.y - meio) < M.BOCA - 4) {
      if (c.x < 0 || c.x > M.LARGURA) return true;
      const trave = M.BOCA - c.r;
      if ((c.x < c.r || c.x > M.LARGURA - c.r) && Math.abs(c.y - meio) > trave) {
        c.y = meio + Math.sign(c.y - meio) * trave;
        c.vy *= -0.6;
      }
    } else borda(c, M);
  }
  return false;
}
/** Where the ball goes with this kick of the maestro: a point every `cada` steps, for `passos`. */
export function caminho({ mesa, estilos, lado, botao, angulo, forca }, M, passos = 2.2 * M.HZ, cada = M.HZ / M.QUADROS_POR_SEGUNDO) {
  const todos = mesa.map(([x, y], i) => {
    const b = (i - 1) % 5;
    const [r, massa, atrito] = !i ? [M.RAIO_BOLA, M.MASSA_BOLA, M.ATRITO_BOLA] : [M.RAIO_BOTAO, b === 4 ? M.MASSA_GOLEIRO : estilos[i > 5 ? 1 : 0][b] === "paredao" ? M.MASSA_PAREDAO : 1, M.ATRITO_BOTAO];
    return { x, y, vx: 0, vy: 0, r, inv: 1 / massa, atrito, ativo: true };
  });
  const quem = todos[indice(lado, botao)];
  quem.vx = M.FORCA * forca * Math.cos(angulo);
  quem.vy = M.FORCA * forca * Math.sin(angulo);
  const pontos = [];
  for (let n = 1; n <= passos; n++) {
    const fim = passo(todos, 1 / M.HZ, M) || !todos.some((c) => c.vx || c.vy);
    if (fim || n % cada === 0) pontos.push([todos[0].x, todos[0].y]);
    if (fim) break;
  }
  return pontos;
}

// ---- a play on screen ------------------------------------------------------------------------------------
/** Every piece's place at frame `q` (a fraction is between two): who has no trail does not move,
 * and a trail that ended stays at its last point. */
export function pecasEm(mesa, { trilhas }, q) {
  return mesa.map((parada, peca) => {
    const t = trilhas[peca];
    if (!t) return parada;
    const ultimo = t.length / 2 - 1;
    const i = Math.min(Math.floor(q), ultimo);
    const j = Math.min(i + 1, ultimo);
    const f = Math.min(q, ultimo) - i;
    return [t[2 * i] + (t[2 * j] - t[2 * i]) * f, t[2 * i + 1] + (t[2 * j + 1] - t[2 * i + 1]) * f];
  });
}

// ---- words -----------------------------------------------------------------------------------------------
export const EFEITOS = {
  maestro: "Você vê o caminho da bola.",
  cobrador: "A bola faz curva para o gol.",
  matador: "Chuta mais forte e afasta o rival, mas a mira treme.",
  driblador: "Atravessa os botões do rival, menos o goleiro.",
  paredao: "Pesa duas vezes e meia: é difícil tirá-lo do lugar.",
  folclorico: "Se tocar na bola, 1 chance em 4 de jogar de novo.",
};
/** "Mauro Galvão" -> "Galvão", "Ademir da Guia" -> "Ademir": what fits under a button. */
export function nomeCurto(nome) {
  const partes = nome.split(" ");
  return partes.some((p) => ["da", "de", "do", "dos"].includes(p)) ? partes[0] : partes.at(-1);
}
/** Who kicked, by the photo and the names of the idols: "Zico", or the plain defender or keeper. */
export const deQuem = (est, jogador, botao, nomes) => (botao < 3 ? (nomes[est.trios[jogador][botao].id] ?? "Ídolo") : ["Zagueiro", "Goleiro"][botao - 3]);
/** The goal, under "GOL!". */
export function textoGol(est, { gol, jogador, botao }, nomes) {
  const autor = `${deQuem(est, jogador, botao, nomes)}, ${jogador === est.voce ? "do seu time" : `de ${est.jogadores[jogador].apelido}`}`;
  return gol === jogador ? autor : `Contra: ${autor}`;
}
/** The turn changed with nobody kicking: the clock ran out (`antes`, the photo before this one). */
export const esgotou = (antes, est) => Boolean(antes) && antes.partida === est.partida && antes.fase === "vez" && est.jogadas === antes.jogadas + 1;
export function textoEsgotou(antes, est) {
  const dono = antes.da_vez === est.voce ? "O seu tempo acabou." : `O tempo de ${est.jogadores[antes.da_vez].apelido} acabou.`;
  return est.fase === "vez" ? `${dono} ${est.da_vez === est.voce ? "Agora é a sua vez." : `Vez de ${est.jogadores[est.da_vez].apelido}.`}` : dono;
}
/** The winner did not get there on the score: somebody left. */
export function foiWo({ vencedor, placar, jogadas }, M) {
  if (vencedor == null) return false;
  const naFrente = placar[vencedor] > placar[1 - vencedor];
  return !(naFrente && (placar[vencedor] >= M.META || jogadas >= M.LIMITE));
}
