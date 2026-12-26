// Prancheta: draw and guess, live, in a private room (docs/features/prancheta.md). The server owns
// the rules, the clock and the word; this page only draws what each `estado` and event says, and
// sends my actions. A fresh `estado` (on connecting and on every change of phase or players)
// redraws everything, strokes included, so a reconnect never duplicates a line. My token for the
// room stays in localStorage (`prancheta:<id>`); without it, the room asks for a nickname and
// sends a request the host accepts or refuses (meanwhile the `estado` has `fase: "pedido"`).
(() => {
  const raiz = document.getElementById("pr");
  if (!raiz) return;
  const SALA = raiz.dataset.sala;
  const PUBLICA = !!raiz.dataset.publica; // a public room: joining needs no approval
  const API = "/api/jogos/prancheta";
  const PUBLICO = (raiz.dataset.url || location.origin).replace(/\/$/, "");
  const LINK = `${PUBLICO}/jogos/prancheta/s/${SALA}?de=convite`;
  const palco = document.getElementById("palco");
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const desktop = () => matchMedia("(min-width: 900px)").matches;

  const MAX_JOGADORES = 10;
  const DIF = { facil: ["Fácil", 5], media: ["Média", 7], dificil: ["Difícil", 10] };
  // Chalk: 0 is the eraser (the board's colour), 1–12 the sticks in the tray (two rows of 7).
  // The dark ones (marrom, azul-escuro, preto) read as shading on the slate, like real chalk.
  const CORES = [null, "#F3F1EA", "#F6D55C", "#F29E4C", "#E5604D", "#F2A7C3", "#8CC5EE", "#B5E08A", "#B99BE3", "#A87650", "#A3A6A1", "#4F73C4", "#191C1A"];
  const NOMES_COR = ["apagador", "giz branco", "giz amarelo", "giz laranja", "giz vermelho", "giz rosa", "giz azul", "giz verde", "giz roxo", "giz marrom", "giz cinza", "giz azul-escuro", "giz preto"];
  const ESP = [0, 0.006, 0.013, 0.026]; // stroke width as a share of the board's width
  const PEDACO = 64; // points per piece sent
  const TETO = 20000; // points per drawing

  // ---- my seat in the room -----------------------------------------------------------------
  const CHAVE = `prancheta:${SALA}`;
  const ler = () => {
    try {
      return JSON.parse(localStorage.getItem(CHAVE));
    } catch {
      return null;
    }
  };
  const gravar = (id, valor) => {
    try {
      localStorage.setItem(`prancheta:${id}`, JSON.stringify(valor));
    } catch {
      /* private mode: this tab still plays, a reload asks for a nickname again */
    }
  };
  const esquecer = () => {
    chat.mostrar(false);
    try {
      localStorage.removeItem(CHAVE);
    } catch {
      /* nothing kept */
    }
  };
  let eu = SALA ? ler() : null; // {jogador, token}
  const chat = geralChat({ enviar: (texto) => acao("chat", { texto }), souEu: (id) => id === eu?.jogador, dica: "Fale com a sala. Mensagem com palavrão ou com a palavra do desenho só você vê." });

  async function postar(caminho, corpo) {
    try {
      const r = await fetch(`${API}${caminho}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
      let dados = null;
      try {
        dados = await r.json();
      } catch {
        /* 204 */
      }
      return { status: r.status, dados };
    } catch {
      return { status: 0, dados: null };
    }
  }
  async function acao(tipo, dados = {}) {
    if (!eu) return 0;
    const { status } = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo, ...dados });
    if (status === 403 || status === 404) caiu();
    return status;
  }

  // ---- the room as the server last told it -----------------------------------------------
  let est = null; // the last `estado`
  let seq = 0; // events up to this one are already in `est`
  let diferenca = 0; // server clock minus this device's
  let fonte = null; // the EventSource
  let tela = ""; // criar | entrar | espera | ao-vivo | fim | aviso
  let saindo = false;
  let ganhos = {}; // points scored in this play, from `acerto`
  let lanceAtual = ""; // which play `ganhos` and my strokes belong to
  let opcoesDoLance = null; // what the drawer chose from (only the drawer knows the difficulty)
  let escolhida = null;
  let pulou = false; // the drawer of this play gave up their turn

  const jogador = (id) => (est ? est.jogadores.find((j) => j.id === id) : null);
  const nome = (id) => (jogador(id) || { apelido: "alguém" }).apelido;
  const souEu = (id) => eu && id === eu.jogador;
  const euDesenho = () => est && souEu(est.desenhista);
  const presentes = () => est.jogadores.filter((j) => j.presente);
  const quemChuta = () => presentes().filter((j) => j.id !== est.desenhista);
  const restam = () => (est && est.prazo ? Math.max(0, Math.ceil((Date.parse(est.prazo) - (Date.now() + diferenca)) / 1000)) : 0);

  // ---- the board: items in 0–1000 on both axes of a 4:3 board ------------------------------
  // Every screen paints the same picture on a fixed 1000×750 board off screen, replaying the items
  // in order, and scales it to the visible canvas: so the paint bucket floods the same region on a
  // phone and on a computer. Next to it, a twin board painted in solid colours (no chalk grain)
  // is where the bucket looks for the region's edges: the grain's holes would let it leak.
  // An item is free chalk or a shape ({id, forma, cor, esp, pts, fim}) or a fill ({id, cor, pt}).
  const LW = 1000, LH = 750, TOM = 28; // the fill's tolerance, per premultiplied channel
  let tracos = [], lousa = null, cv = null, ctx = null, sujo = false, padroes = {};
  function mulberry(a) {
    return () => {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const tela2d = (leitura = false) => {
    const c = document.createElement("canvas"); c.width = LW; c.height = LH;
    return c.getContext("2d", leitura ? { willReadFrequently: true } : undefined);
  };
  // The board as already painted (`base`, items done) and the same plus what is still being drawn
  // (`vista`); each with its solid twin. `feitos` are the items already on `base`, in order.
  let base = null, vista = null, mascara = null, feitos = [];
  function camadas() {
    if (base) return;
    base = { g: tela2d(), s: tela2d(true) };
    vista = { g: tela2d(), s: tela2d(true) };
    mascara = tela2d(true);
  }
  // A fill wears a lighter grain than a line: on a large area the line's specks read as noise.
  function padrao(cor, leve = false) {
    // a little grain so the line looks like chalk, not marker
    const chave = `${cor}${leve ? ":leve" : ""}`;
    if (padroes[chave]) return padroes[chave];
    const c = document.createElement("canvas"); c.width = c.height = 64;
    const g = c.getContext("2d"); g.fillStyle = cor; g.fillRect(0, 0, 64, 64);
    const r = mulberry(cor.length * 97 + cor.charCodeAt(1));
    for (let i = 0; i < (leve ? 200 : 420); i++) g.clearRect(Math.floor(r() * 64), Math.floor(r() * 64), 1, 1);
    g.globalAlpha = leve ? 0.16 : 0.25; g.fillStyle = "#000";
    for (let i = 0; i < (leve ? 70 : 160); i++) g.fillRect(Math.floor(r() * 64), Math.floor(r() * 64), 1, 1);
    const p = base.g.createPattern(c, "repeat");
    if (p.setTransform) p.setTransform(new DOMMatrix().scale(1.5)); // grain still reads on a phone
    return (padroes[chave] = p);
  }
  function ajustarCanvas() {
    if (!lousa) return;
    const r = devicePixelRatio || 1, w = lousa.clientWidth, h = lousa.clientHeight;
    cv.width = Math.round(w * r); cv.height = Math.round(h * r);
    ctx.setTransform(r, 0, 0, r, 0, 0); desenhar();
  }
  function pedirDesenho() {
    if (!sujo) { sujo = true; requestAnimationFrame(() => { sujo = false; desenhar(); }); }
  }
  const pronto = (t) => Boolean(t.pt) || t.fim;
  function desenhar() {
    if (!ctx) return;
    camadas();
    // `base` holds a prefix of the items: if undo, clear or a new `estado` changed it, start over
    if (feitos.length > tracos.length || feitos.some((t, i) => tracos[i] !== t)) {
      for (const g of [base.g, base.s]) g.clearRect(0, 0, LW, LH);
      feitos = [];
    }
    while (feitos.length < tracos.length && pronto(tracos[feitos.length])) {
      const t = tracos[feitos.length];
      pintar(base, t); feitos.push(t);
    }
    let pronta = base.g.canvas;
    if (feitos.length < tracos.length) {
      const resto = tracos.slice(feitos.length);
      decalcar(base.g, vista.g);
      if (resto.some((t) => t.pt)) decalcar(base.s, vista.s); // only a fill reads the solid twin
      for (const t of resto) pintar(vista, t);
      pronta = vista.g.canvas;
    }
    const w = lousa.clientWidth, h = lousa.clientHeight;
    ctx.clearRect(0, 0, w, h);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(pronta, 0, 0, w, h);
  }
  function decalcar(de, para) {
    para.globalCompositeOperation = "copy";
    para.drawImage(de.canvas, 0, 0);
    para.globalCompositeOperation = "source-over";
  }
  function pintar(camada, t) {
    if (t.pt) return encher(camada, t);
    for (const [g, solido] of [[camada.g, false], [camada.s, true]]) {
      g.globalCompositeOperation = t.cor === 0 ? "destination-out" : "source-over";
      g.strokeStyle = g.fillStyle = t.cor === 0 ? "#000" : solido ? CORES[t.cor] || CORES[1] : padrao(CORES[t.cor] || CORES[1]);
      tracar(g, t);
      g.globalCompositeOperation = "source-over";
    }
  }
  function tracar(g, t) {
    const p = t.pts.map(([x, y]) => [x, (y * LH) / 1000]);
    if (!p.length) return;
    g.lineCap = g.lineJoin = "round";
    g.lineWidth = Math.max(2, (ESP[t.esp] || ESP[2]) * LW * (t.cor === 0 ? 2.4 : 1));
    const ponto = () => { g.beginPath(); g.arc(p[0][0], p[0][1], g.lineWidth / 2, 0, 7); g.fill(); };
    const forma = t.forma || "livre";
    if (p.length === 1 || (forma !== "livre" && p[0][0] === p[1][0] && p[0][1] === p[1][1])) return ponto();
    g.beginPath();
    if (forma === "reta") {
      g.moveTo(p[0][0], p[0][1]); g.lineTo(p[1][0], p[1][1]);
    } else if (forma === "ret") {
      g.rect(Math.min(p[0][0], p[1][0]), Math.min(p[0][1], p[1][1]), Math.abs(p[1][0] - p[0][0]), Math.abs(p[1][1] - p[0][1]));
    } else if (forma === "circ") {
      g.ellipse((p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2, Math.abs(p[1][0] - p[0][0]) / 2, Math.abs(p[1][1] - p[0][1]) / 2, 0, 0, 2 * Math.PI);
    } else {
      g.moveTo(p[0][0], p[0][1]);
      for (let i = 1; i < p.length - 1; i++) {
        // through the midpoints: a smooth line from a jittery finger
        g.quadraticCurveTo(p[i][0], p[i][1], (p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2);
      }
      g.lineTo(p.at(-1)[0], p.at(-1)[1]);
    }
    g.stroke();
  }
  // The paint bucket: the region of the solid twin around the point (scanline flood, with a small
  // tolerance for the edges' smoothing), grown by a pixel so it tucks under the outline, painted
  // in chalk on the board and in solid colour on the twin. The eraser's bucket clears the region.
  function encher(camada, t) {
    const x0 = Math.min(LW - 1, Math.max(0, Math.round(t.pt[0])));
    const y0 = Math.min(LH - 1, Math.max(0, Math.round((t.pt[1] * LH) / 1000)));
    const d = camada.s.getImageData(0, 0, LW, LH).data;
    const pm = (k, c) => (d[k + c] * d[k + 3]) / 255;
    const k0 = (y0 * LW + x0) * 4, alvo = [pm(k0, 0), pm(k0, 1), pm(k0, 2), d[k0 + 3]];
    const dentro = new Uint8Array(LW * LH);
    const igual = (i) => {
      const k = i * 4;
      return Math.abs(d[k + 3] - alvo[3]) <= TOM && Math.abs(pm(k, 0) - alvo[0]) <= TOM && Math.abs(pm(k, 1) - alvo[1]) <= TOM && Math.abs(pm(k, 2) - alvo[2]) <= TOM;
    };
    const livre = (x, y) => !dentro[y * LW + x] && igual(y * LW + x);
    const pilha = [x0, y0];
    while (pilha.length) {
      const y = pilha.pop(), x = pilha.pop();
      if (!livre(x, y)) continue;
      let l = x, r = x;
      while (l > 0 && livre(l - 1, y)) l--;
      while (r < LW - 1 && livre(r + 1, y)) r++;
      for (let i = l; i <= r; i++) dentro[y * LW + i] = 1;
      for (const ny of [y - 1, y + 1]) {
        if (ny < 0 || ny >= LH) continue;
        for (let i = l; i <= r; i++) if (livre(i, ny) && (i === l || !livre(i - 1, ny))) pilha.push(i, ny);
      }
    }
    const img = mascara.createImageData(LW, LH), m = img.data;
    for (let y = 0; y < LH; y++) {
      for (let x = 0; x < LW; x++) {
        const i = y * LW + x;
        if (dentro[i] || (x > 0 && dentro[i - 1]) || (x < LW - 1 && dentro[i + 1]) || (y > 0 && dentro[i - LW]) || (y < LH - 1 && dentro[i + LW])) m[i * 4 + 3] = 255;
      }
    }
    for (const [g, tinta] of [[camada.s, CORES[t.cor] || CORES[1]], [camada.g, t.cor === 0 ? null : padrao(CORES[t.cor] || CORES[1], true)]]) {
      mascara.putImageData(img, 0, 0);
      if (t.cor === 0) {
        g.globalCompositeOperation = "destination-out";
      } else {
        mascara.globalCompositeOperation = "source-in";
        mascara.fillStyle = tinta;
        mascara.fillRect(0, 0, LW, LH);
        mascara.globalCompositeOperation = "source-over";
      }
      g.drawImage(mascara.canvas, 0, 0);
      g.globalCompositeOperation = "source-over";
    }
  }
  const BALDE = 500; // what a fill weighs against the ceiling, as on the server
  const custo = (t) => (t.pt ? BALDE : t.pts.length);
  const totalPts = () => tracos.reduce((n, t) => n + custo(t), 0);

  // Drawing with mouse, pen or finger. Free chalk goes out in pieces of ≤64 points every ~50 ms,
  // one at a time, in order; a refused piece (429) stays and joins the next one, so the line is
  // never lost. A shape follows the finger on my screen only and goes out once, on release; a
  // fill goes out on the tap.
  let ferramenta = { cor: 1, esp: 2, forma: "livre" }, atual = null, idTraco = 0, fila = [], enviando = false;
  function ligarDesenho() {
    const pt = (e) => {
      const r = cv.getBoundingClientRect();
      return [
        Math.round(Math.min(1000, Math.max(0, ((e.clientX - r.left) / r.width) * 1000))),
        Math.round(Math.min(1000, Math.max(0, ((e.clientY - r.top) / r.height) * 1000))),
      ];
    };
    cv.addEventListener("pointerdown", (e) => {
      if (!podeDesenhar() || atual) return;
      const { cor, esp, forma } = ferramenta;
      if (totalPts() + (forma === "balde" ? BALDE : 2) > TETO) return;
      e.preventDefault();
      if (forma === "balde") {
        const t = { id: ++idTraco, cor, pt: pt(e) };
        tracos.push(t); fila.push({ tipo: "balde", t, enviado: 0 }); return pedirDesenho();
      }
      cv.setPointerCapture(e.pointerId);
      const p = pt(e);
      atual = { id: ++idTraco, forma, cor, esp, pts: forma === "livre" ? [p] : [p, [...p]], fim: false };
      tracos.push(atual);
      if (forma === "livre") fila.push({ tipo: "traco", t: atual, enviado: 0 });
      pedirDesenho();
    });
    cv.addEventListener("pointermove", (e) => {
      if (!atual) return;
      const eventos = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
      if (atual.forma !== "livre") {
        atual.pts[1] = pt(eventos.at(-1) || e); // the shape's live preview
        return pedirDesenho();
      }
      let n = totalPts();
      for (const ev of eventos) {
        const p = pt(ev), u = atual.pts.at(-1);
        if (Math.abs(p[0] - u[0]) + Math.abs(p[1] - u[1]) >= 3 && n < TETO) { atual.pts.push(p); n++; }
      }
      pedirDesenho();
    });
    const solta = () => {
      if (!atual) return;
      atual.fim = true;
      if (atual.forma !== "livre") fila.push({ tipo: "traco", t: atual, enviado: 0 });
      atual = null;
      pedirDesenho();
    };
    cv.addEventListener("pointerup", solta);
    cv.addEventListener("pointercancel", solta);
    cv.addEventListener("lostpointercapture", solta);
  }
  const podeDesenhar = () => est && est.fase === "desenho" && euDesenho() && tela === "ao-vivo";
  async function enviarFila() {
    if (enviando || !fila.length) return;
    const item = fila[0];
    let corpo;
    if (item.tipo === "traco") {
      const t = item.t, pts = t.pts.slice(item.enviado, item.enviado + PEDACO);
      const fim = t.fim && item.enviado + pts.length >= t.pts.length;
      if (!pts.length && !fim) return; // waiting for the finger
      corpo = { id: t.id, forma: t.forma, cor: t.cor, esp: t.esp, pts, fim };
    } else if (item.tipo === "balde") {
      corpo = { id: item.t.id, cor: item.t.cor, pt: item.t.pt };
    }
    enviando = true;
    item.emVoo = true; // from here on the server may have it: undoing must tell the server
    const status = await acao(item.tipo, corpo);
    enviando = false;
    if (fila[0] !== item) return; // the play changed meanwhile
    if (status === 204) {
      if (item.tipo !== "traco") fila.shift();
      else {
        item.enviado += corpo.pts.length;
        if (corpo.fim) fila.shift();
      }
    } else if (status !== 429 && status !== 0) {
      fila = []; // 409/422: the drawing is over or refused; nothing more to send
    }
  }
  setInterval(enviarFila, 50);
  function desfazer() {
    if (atual) return;
    const t = tracos.pop();
    if (!t) return;
    const i = fila.findIndex((it) => it.t === t);
    if (i >= 0 && fila[i].enviado === 0 && !fila[i].emVoo) fila.splice(i, 1); // the server never saw it
    else fila.push({ tipo: "desfazer" });
    pedirDesenho();
  }
  function limpar() {
    if (atual) return;
    tracos = [];
    fila = fila.filter((it) => it.tipo === "desfazer" || it.tipo === "limpar" || it.enviado > 0);
    fila.push({ tipo: "limpar" });
    pedirDesenho();
  }
  function receberTraco(p) {
    const t = tracos.find((x) => x.id === p.id);
    if (t) { t.pts.push(...p.pts); t.fim = p.fim; } else tracos.push({ ...p, pts: [...p.pts] });
    pedirDesenho();
  }
  const copiaItem = (t) => (t.pt ? { id: t.id, cor: t.cor, pt: [...t.pt] } : { ...t, pts: t.pts.map((p) => [...p]) });

  // ---- pieces of the screen ------------------------------------------------------------------
  function placar({ meta, palavra, aviso, relogio = "" }) {
    const letras = palavra ? palavra.filter((c) => c.k === "acesa" || c.k === "apagada").length : 0;
    return `<div class="placar board" id="pr-placar">
      <div class="placar-top"><span class="lamp meta">${meta}</span><span class="lamp relogio" id="relogio">${relogio}</span></div>
      <div class="palavra" ${palavra ? `style="--n:${palavra.length}" aria-label="Palavra com ${letras} letras"` : ""}>${palavra ? palavra.map(lampada).join("") : `<span class="lamp aviso">${aviso}</span>`}</div>
    </div>`;
  }
  function lampada(c) {
    if (c.k === "vao") return `<span class="l vao"></span>`;
    if (c.k === "sinal") return `<span class="l sinal lamp">${esc(c.t)}</span>`;
    return c.k === "acesa" ? `<span class="l acesa">${esc(c.t.toLocaleUpperCase("pt-BR"))}</span>` : `<span class="l apagada"></span>`;
  }
  const tipo = (c) => (c === " " ? "vao" : /\p{L}/u.test(c) ? "acesa" : "sinal");
  const acesa = (texto) => [...texto].map((t) => ({ t, k: tipo(t) }));
  const daDica = (dica) => dica.map((t) => (t === null ? { k: "apagada" } : { t, k: tipo(t) }));

  // The tools: free chalk, line, rectangle, ellipse and the bucket, drawn in chalk on the slate.
  const SVG = (corpo) => `<svg width="26" height="22" viewBox="0 0 26 22" aria-hidden="true" fill="none" stroke="#F3F1EA" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">${corpo}</svg>`;
  const FORMAS = [
    ["livre", "Giz", SVG('<path d="M3 16c3-9 6 2 9-5s6 3 11-6"/>')],
    ["reta", "Reta", SVG('<path d="M4 18L22 4"/>')],
    ["ret", "Retângulo", SVG('<rect x="3.5" y="4.5" width="19" height="13"/>')],
    ["circ", "Círculo", SVG('<ellipse cx="13" cy="11" rx="9.5" ry="7"/>')],
    ["balde", "Balde", SVG('<path d="M5 9h13l-1.6 10H6.6z"/><path d="M7.5 9c0-5 8-5 8 0"/><path d="M22 7.5c1.3 2 1.9 3 1 4-.8.8-2.1.2-2.1-1 0-1 1.1-3 1.1-3z" fill="#F3F1EA" stroke-width="1.4"/>')],
  ];
  function bandeja() {
    const formas = FORMAS.map(([f, nome, svg]) => `<button class="ferr forma" type="button" data-forma="${f}" aria-label="${nome}" title="${nome}" aria-pressed="${f === ferramenta.forma}">${svg}<span>${nome}</span></button>`).join("");
    const cores = CORES.map((c, i) => (i === 0 ? "" : `<button class="ferr" type="button" data-cor="${i}" aria-label="${NOMES_COR[i]}" aria-pressed="${i === ferramenta.cor}"><span class="giz" style="--c:${c}"></span></button>`)).join("");
    const borracha = `<button class="ferr" type="button" data-cor="0" aria-label="Apagador" aria-pressed="${ferramenta.cor === 0}"><svg width="24" height="20" viewBox="0 0 24 20"><rect x="2" y="5" width="20" height="10" rx="1" fill="#E8E2D2" stroke="#14231A" stroke-width="2"/><rect x="2" y="11" width="20" height="4" fill="#7a6a52"/></svg></button>`;
    const esps = [1, 2, 3].map((e) => `<button class="ferr" type="button" data-esp="${e}" aria-label="Traço ${["", "fino", "médio", "grosso"][e]}" aria-pressed="${e === ferramenta.esp}"><span class="esp" style="width:${[0, 5, 10, 17][e]}px;height:${[0, 5, 10, 17][e]}px"></span></button>`).join("");
    return `<div class="grupo formas" role="group" aria-label="Ferramenta">${formas}</div><div class="grupo cores">${cores}${borracha}</div><div class="linha"><div class="grupo esps">${esps}</div><div class="grupo faz"><button class="ferr txt" type="button" data-faz="desfazer">Desfazer</button><button class="ferr txt" type="button" data-faz="limpar">Limpar</button></div></div>`;
  }
  function cartoes(j) {
    return j.cartoes ? `<span class="vermelho"></span><span class="longo">${j.cartoes} de ${j.cartoes_para_sair} · </span>` : "";
  }
  function jogadoresHtml() {
    const ord = [...est.jogadores].sort((a, b) => b.pontos - a.pontos || a.id - b.id);
    return ord.map((j) => {
      const acertou = j.acertou && est.fase !== "escolha";
      const cls = ["jog", j.id === est.desenhista && est.fase !== "espera" && "desenha", acertou && "acertou", !j.presente && "ausente", souEu(j.id) && "voce"].filter(Boolean).join(" ");
      const ganho = ganhos[j.id] ? ` +${ganhos[j.id]}` : "";
      const st = !j.presente ? "ausente"
        : j.id === est.desenhista ? `<span class="curto">desenha</span><span class="longo">desenhando</span>`
        : acertou ? `<span class="curto">acertou</span><span class="longo">acertou${ganho}</span>`
        : j.anfitriao ? `<span class="selo">anfitrião</span>` : "chutando";
      const btn = souEu(j.id)
        ? `<button class="card-btn vazio" tabindex="-1" aria-hidden="true"></button>`
        : `<button class="card-btn" type="button" aria-label="Cartão vermelho para ${esc(j.apelido)}" data-cartao="${j.id}"><i></i></button>`;
      return `<li class="${cls}" data-jog="${j.id}"><span class="nome">${esc(j.apelido)}${souEu(j.id) ? " <i>você</i>" : ""}</span><span class="st">${cartoes(j)}${st}</span><span class="pts">${j.pontos}<small>pts</small></span>${btn}</li>`;
    }).join("");
  }
  function vaga(j, novo) {
    const st = j.anfitriao ? `<span class="selo">anfitrião</span>` : !j.presente ? "ausente" : novo ? "acabou de entrar" : "pronto";
    return `<li class="jog${novo ? " entrando" : ""}${souEu(j.id) ? " voce" : ""}${j.presente ? "" : " ausente"}" data-jog="${j.id}"><span class="nome">${esc(j.apelido)}${souEu(j.id) ? " <i>você</i>" : ""}</span><span class="st">${cartoes(j)}${st}</span><span class="pts"></span></li>`;
  }
  const vazias = (n) => "<li class='vazia'>vaga</li>".repeat(Math.max(0, n));
  const trocar = (el, html) => { if (el && el.__html !== html) { el.innerHTML = html; el.__html = html; } };
  const ZAP = `https://wa.me/?text=${encodeURIComponent(`Bora desenhar na Prancheta da Geral? Entra na sala: ${LINK}`)}`;

  // ---- feed ----------------------------------------------------------------------------------
  let feedNoFim = true; // keeps the newest guess in view, unless I scrolled up to read
  function noFeed(html, cls = "") {
    const ol = $("#feed");
    if (!ol) return;
    ol.insertAdjacentHTML("beforeend", `<li${cls ? ` class="${cls}"` : ""}>${html}</li>`);
    while (ol.children.length > 120) ol.firstElementChild.remove();
    if (feedNoFim) ol.scrollTop = ol.scrollHeight;
  }
  const sis = (t) => noFeed(esc(t), "sis");

  // ---- screens before the room: create, join, notices ----------------------------------------
  // Join by the room's code instead of the link, like the Gartic (dev, 2026-11-26): a plain GET
  // form, the server sends it to the room's page (/jogos/{jogo}/entrar).
  function formCodigo(jogo) {
    return `<form class="ticket codigo-form" method="get" action="/jogos/${jogo}/entrar">
        <h2>Tem um código?</h2>
        <p>Te passaram o código da sala? Digite e entre.</p>
        <div class="link"><input name="codigo" maxlength="9" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="K7M2QX" aria-label="Código da sala"><button class="btn" type="submit">Entrar</button></div>
      </form>`;
  }

  function telaCriar(erro = "") {
    tela = "criar";
    palco.className = "palco";
    palco.innerHTML = `<div class="espera">
      ${placar({ meta: "Sala nova", aviso: `De 2 a ${MAX_JOGADORES} jogadores`, relogio: `0/${MAX_JOGADORES}` })}
      <form class="ticket" id="pr-criar">
        <h2>Nova sala</h2>
        <p>Escolha seu apelido e quantas rodadas. Depois é só mandar o link no grupo.</p>
        <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="pr-apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
        <fieldset class="campo-f"><legend>Rodadas · cada um desenha uma vez por rodada</legend><div class="chips" id="pr-rodadas">
          ${[1, 2, 3].map((n) => `<button class="chip" type="button" data-rodadas="${n}" aria-pressed="${n === 2}">${n}</button>`).join("")}</div></fieldset>
        <fieldset class="campo-f"><legend>Quem entra</legend><div class="chips" id="pr-tipo">
          <button class="chip" type="button" data-tipo="privada" aria-pressed="true">Só com o link</button><button class="chip" type="button" data-tipo="publica" aria-pressed="false">Sala pública</button></div>
          <p class="fine">Privada: só com o link ou o código, e você aprova quem entra. Pública: aparece nas salas abertas e qualquer um entra.</p></fieldset>
        <p class="pr-erro" role="alert"${erro ? "" : " hidden"}>${esc(erro)}</p>
        <button class="btn lamp-btn" type="submit">Criar sala</button>
        <p class="fine">Quem cria é o anfitrião: começa a partida e pode tirar quem atrapalhar.</p>
      </form>
      <div class="ticket pr-so-pc"><h2>Na sala</h2><ul class="vagas">${vazias(MAX_JOGADORES)}</ul></div>
      ${formCodigo("prancheta")}
    </div>`;
    const chips = $("#pr-rodadas");
    const tipo = $("#pr-tipo");
    for (const grupo of [chips, tipo]) {
      grupo.addEventListener("click", (e) => {
        const b = e.target.closest(".chip");
        if (b) grupo.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", c === b));
      });
    }
    $("#pr-criar").addEventListener("submit", async (e) => {
      e.preventDefault();
      const botao = e.target.querySelector("[type=submit]");
      botao.disabled = true;
      const rodadas = +$("[aria-pressed=true]", chips).dataset.rodadas;
      const publica = $("[aria-pressed=true]", tipo).dataset.tipo === "publica";
      const { status, dados } = await postar("/salas", { apelido: $("#pr-apelido").value.trim(), rodadas, publica });
      if (status === 200 || status === 201) {
        gravar(dados.id, { jogador: dados.jogador, token: dados.token });
        location.href = `/jogos/prancheta/s/${dados.id}`;
        return;
      }
      botao.disabled = false;
      mostrarErro(e.target, status === 429 ? "Muitas salas criadas daqui agora há pouco. Tente daqui a um tempo." : erroApelido(status, dados));
    });
  }
  function telaEntrar(nota = "") {
    tela = "entrar";
    palco.className = "palco";
    palco.innerHTML = `<div class="espera so">
      ${placar({ meta: `Sala ${esc(SALA)}`, aviso: "Entre com um apelido" })}
      <form class="ticket" id="pr-entrar">
        <h2>Entrar na sala</h2>
        <p>${esc(nota || (PUBLICA ? "Sala pública: escolha um apelido e entre." : "Te chamaram para desenhar e adivinhar. Escolha um apelido e peça para entrar: o anfitrião aceita."))}</p>
        <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="pr-apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
        <p class="pr-erro" role="alert" hidden></p>
        <button class="btn lamp-btn" type="submit">${PUBLICA ? "Entrar" : "Pedir para entrar"}</button>
      </form>
    </div>`;
    $("#pr-entrar").addEventListener("submit", async (e) => {
      e.preventDefault();
      const botao = e.target.querySelector("[type=submit]");
      botao.disabled = true;
      const { status, dados } = await postar(`/salas/${SALA}/entrar`, { apelido: $("#pr-apelido").value.trim() });
      if (status === 200 || status === 201) {
        eu = dados.pendente ? { jogador: dados.jogador, token: dados.token, pendente: true } : { jogador: dados.jogador, token: dados.token };
        gravar(SALA, eu);
        conectar();
        return;
      }
      botao.disabled = false;
      if (status === 404) return aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
      if (status === 409 && PUBLICA) return mostrarErro(e.target, "A sala está cheia, ou já fechou. Procure outra nas salas abertas.");
      if (status === 409) return mostrarErro(e.target, "Muita gente pedindo para entrar agora, ou a partida já acabou. Tente daqui a pouco.");
      mostrarErro(e.target, erroApelido(status, dados));
    });
  }
  // By the HTTP status and the action only: the server's reason is for logs, not for screens
  // (but a nickname that belongs to an account has its own way out).
  function erroApelido(status, dados) {
    if (dados?.erro === "nickname belongs to an account") return "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.";
    if (status === 0) return "Sem conexão. Tente de novo.";
    if (status === 422) return "Esse apelido não vale: de 2 a 16 caracteres, sem palavrão e diferente dos outros na sala.";
    if (status === 429) return "Calma: muitas tentativas seguidas. Espere um pouco e tente de novo.";
    return "Não deu certo agora. Tente de novo.";
  }
  function mostrarErro(form, texto) {
    const p = $(".pr-erro", form);
    p.textContent = texto;
    p.hidden = false;
  }
  function aviso(titulo, texto, sumula = "") {
    tela = "aviso";
    pararFonte();
    $("#pr-sair-box").hidden = true;
    $("#pr-pedidos").hidden = true;
    palco.className = "palco";
    palco.innerHTML = `<div class="espera so">
      ${placar({ meta: SALA ? `Sala ${esc(SALA)}` : "Prancheta", aviso: esc(titulo) })}
      <div class="ticket"><h2>${esc(titulo)}</h2><p>${esc(texto)}</p>
        <div class="acoes"><a class="btn lamp-btn" href="/jogos/prancheta">Nova sala</a>${sumula ? `<a class="btn secondary" href="/jogos/prancheta/s/${esc(sumula)}">Ver a súmula</a>` : ""}</div></div>
    </div>`;
  }

  // ---- asked to join: waiting for the host's answer ----------------------------------------------
  function telaPedido() {
    const html = `<b>${esc(est.apelido)}</b>`;
    const quem = est.anfitriao ? esc(est.anfitriao) : "o anfitrião";
    if (tela !== "pedido") {
      tela = "pedido";
      $("#pr-sair-box").hidden = true;
      palco.className = "palco";
      palco.innerHTML = `<div class="espera so">
        ${placar({ meta: `Sala ${esc(SALA)}`, aviso: "Pedindo para entrar" })}
        <div class="ticket pr-pedido">
          <h2>Pedido enviado</h2>
          <p id="pr-pedido-texto"></p>
          <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
          <p class="fine">Deixe esta página aberta. Se fechar por mais de 30 segundos, o pedido cai.</p>
        </div>
      </div>`;
    }
    $("#pr-pedido-texto").innerHTML = `Você pediu para entrar como ${html}. Agora é com ${quem}: quando aceitar, a sala abre aqui.`;
  }
  function recusado() {
    esquecer();
    eu = null;
    aviso("Pedido recusado", "O anfitrião não aceitou o pedido desta vez. Sem problema: dá para criar a sua sala e chamar a sua turma.");
  }

  // The host's answer box: who asked to join, over whatever screen is on.
  function mostrarPedidos() {
    const caixa = $("#pr-pedidos");
    const lista = est && est.pedidos && tela !== "aviso" ? est.pedidos : [];
    caixa.hidden = !lista.length;
    trocar(caixa, lista.length ? `<p class="lamp pr-pedidos-tit">Pede${lista.length > 1 ? "m" : ""} para entrar</p><ul>${lista.map((p) =>
      `<li data-pedido="${p.id}"><b>${esc(p.apelido)}</b><span class="pr-pedido-nota" hidden></span><button class="btn lamp-btn" type="button" data-resposta="aceitar">Aceitar</button><button class="btn secondary" type="button" data-resposta="recusar">Recusar</button></li>`).join("")}</ul>` : "");
  }
  $("#pr-pedidos").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-resposta]");
    if (!b) return;
    const li = b.closest("li");
    li.querySelectorAll("button").forEach((x) => (x.disabled = true));
    const status = await acao(b.dataset.resposta, { pedido: +li.dataset.pedido });
    if (status === 204) return; // the next `estado` takes the request away
    li.querySelectorAll("button").forEach((x) => (x.disabled = false));
    const nota = $(".pr-pedido-nota", li);
    nota.hidden = false;
    nota.textContent = status === 409 ? "sala cheia" : "não deu, tente de novo";
  });

  // ---- the waiting room ------------------------------------------------------------------------
  let conhecidos = null; // ids already in the waiting room, to animate who just arrived
  function telaEspera() {
    const anfitriao = jogador(eu.jogador).anfitriao;
    const n = est.jogadores.length;
    if (tela !== "espera") {
      tela = "espera";
      palco.className = "palco";
      palco.innerHTML = `<div class="espera">
        <div id="pr-placar-box" class="placar-box"></div>
        <div class="ticket">
          <h2>Chame a turma</h2>
          <p>Mande o link no grupo, ou passe o código da sala. ${est.publica ? "Sala pública: também aparece nas salas abertas, e quem chega entra direto." : "Quem entrar escolhe um apelido e pede para entrar; o anfitrião aceita."}</p>
          <p class="codigo-sala">Código <strong>${esc(SALA.toUpperCase())}</strong></p>
          <div class="link"><code>${esc(LINK)}</code><button class="btn" type="button" id="pr-copiar">Copiar</button></div>
          <div class="acoes"><a class="btn secondary" href="${ZAP}" target="_blank" rel="noopener">Mandar no Zap</a></div>
          <p class="pr-rodadas" id="pr-rodadas-info"></p>
          <button class="btn lamp-btn" type="button" id="pr-comecar">Começar a partida</button>
          <p class="fine" id="pr-comecar-nota"></p>
        </div>
        <div class="ticket"><h2>Na sala</h2><ul class="vagas" id="vagas"></ul></div>
      </div>`;
      $("#pr-copiar").addEventListener("click", (e) => copiar(e.target));
      $("#pr-comecar").addEventListener("click", async (e) => {
        e.target.disabled = true;
        const status = await acao("comecar");
        if (status !== 204) e.target.disabled = false;
      });
    }
    // the outer box keeps the grid's first row
    trocar($("#pr-placar-box"), placar({ meta: `Sala ${esc(SALA)}`, aviso: anfitriao ? "Esperando a turma" : "Esperando o anfitrião", relogio: `${n}/${MAX_JOGADORES}` }));
    $("#pr-rodadas-info").textContent = `${est.rodadas} rodada${est.rodadas > 1 ? "s" : ""} · cada um desenha uma vez por rodada`;
    const botao = $("#pr-comecar");
    const prontos = presentes().length;
    botao.hidden = !anfitriao;
    botao.disabled = prontos < 2;
    $("#pr-comecar-nota").textContent = !anfitriao
      ? `Só o anfitrião começa. Quando ${nome(est.jogadores.find((j) => j.anfitriao)?.id)} começar, a prancheta abre aqui.`
      : prontos < 2 ? "Precisa de pelo menos 2 na sala para começar." : "Quem chegar depois entra na fila da rodada.";
    const antes = conhecidos;
    conhecidos = new Set(est.jogadores.map((j) => j.id));
    trocar($("#vagas"), est.jogadores.map((j) => vaga(j, antes && !antes.has(j.id))).join("") + vazias(MAX_JOGADORES - n));
  }
  async function copiar(botao) {
    try {
      await navigator.clipboard.writeText(LINK);
      botao.textContent = "Copiado";
    } catch {
      /* the link is on screen to copy by hand */
    }
  }

  // ---- the live stage --------------------------------------------------------------------------
  let observadores = [];
  function montarAoVivo() {
    tela = "ao-vivo";
    palco.className = "palco ao-vivo";
    palco.innerHTML = `<div id="pr-placar-box" class="placar-box"></div>
      <div class="quadro" id="quadro"><div class="prancheta"><div class="lousa" id="lousa"><canvas aria-label="Prancheta de desenho"></canvas><div id="sobre"></div></div></div></div>
      <div class="bandeja" id="bandeja" role="toolbar" aria-label="Giz e apagador"></div>
      <div class="lado">
        <ul class="jogadores" id="jogadores" aria-label="Jogadores"></ul>
        <div class="feed"><h3>Chutes <span id="feed-sub"></span></h3><ol id="feed" aria-live="polite"></ol></div>
        <form class="entrada" id="chutar"><input id="chute" maxlength="40" autocomplete="off" spellcheck="false" enterkeyhint="send" placeholder="Seu chute" aria-label="Seu chute"><button class="btn" type="submit">Chutar</button></form>
        <div class="entrada" id="nota"><span class="nota" id="nota-texto"></span></div>
        <div class="entrada vez" id="vez"><button class="btn lamp-btn" type="button" id="pr-dica"></button><button class="btn secondary" type="button" id="pr-pular">Pular a vez</button></div>
      </div>`;
    lousa = $("#lousa"); cv = $("canvas", lousa); ctx = cv.getContext("2d"); feitos = [];
    observadores.forEach((o) => o.disconnect()); // the last stage's, if any
    observadores = [new ResizeObserver(ajustarCanvas), new ResizeObserver(encaixar)];
    observadores[0].observe(lousa);
    observadores[1].observe($("#quadro"));
    ligarDesenho();
    $("#bandeja").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.cor) ferramenta.cor = +b.dataset.cor;
      if (b.dataset.esp) ferramenta.esp = +b.dataset.esp;
      if (b.dataset.forma) ferramenta.forma = b.dataset.forma;
      if (b.dataset.faz === "desfazer") desfazer();
      if (b.dataset.faz === "limpar") limpar();
      $("#bandeja").querySelectorAll("[data-cor]").forEach((x) => x.setAttribute("aria-pressed", +x.dataset.cor === ferramenta.cor));
      $("#bandeja").querySelectorAll("[data-esp]").forEach((x) => x.setAttribute("aria-pressed", +x.dataset.esp === ferramenta.esp));
      $("#bandeja").querySelectorAll("[data-forma]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.forma === ferramenta.forma));
      lousa.dataset.forma = ferramenta.forma;
    });
    $("#sobre").addEventListener("click", async (e) => {
      const b = e.target.closest(".opcao");
      if (!b || b.disabled) return;
      $("#sobre").querySelectorAll(".opcao").forEach((o) => (o.disabled = true));
      escolhida = +b.dataset.i;
      if ((await acao("escolher", { indice: escolhida })) !== 204) {
        $("#sobre").querySelectorAll(".opcao").forEach((o) => (o.disabled = false));
      }
    });
    $("#pr-dica").addEventListener("click", async (e) => {
      e.target.disabled = true;
      if ((await acao("dica")) === 204) sis("Você acendeu uma letra para a turma."); // the new `estado` redraws the button
      botaoDica();
    });
    $("#pr-pular").addEventListener("click", async (e) => {
      if (!geral.confirmado(e.currentTarget, "Pular mesmo? Toque de novo")) return;
      e.target.disabled = true;
      if ((await acao("pular")) !== 204) e.target.disabled = false;
    });
    $("#chutar").addEventListener("submit", async (e) => {
      e.preventDefault();
      const campo = $("#chute"), texto = campo.value.trim();
      if (!texto) return;
      const status = await acao("chute", { texto });
      if (status === 204 || status === 409) campo.value = "";
    });
    $("#feed").addEventListener("scroll", (e) => {
      const ol = e.target;
      feedNoFim = ol.scrollHeight - ol.scrollTop - ol.clientHeight < 40;
    });
    $("#chute").addEventListener("focus", () => setTimeout(teclado, 300));
    $("#chute").addEventListener("blur", () => setTimeout(teclado, 300));
    $("#jogadores").addEventListener("click", (e) => {
      const alvo = e.target.closest("[data-cartao]") || (!desktop() && e.target.closest(".jog"));
      if (!alvo) return;
      const id = +(alvo.dataset.cartao || alvo.dataset.jog);
      if (!souEu(id)) abrirCartao(id);
    });
    requestAnimationFrame(() => scrollTo(0, palco.getBoundingClientRect().top + scrollY - 8));
  }
  function telaAoVivo() {
    if (tela !== "ao-vivo") montarAoVivo();
    const d = est.desenhista, desenho = est.fase === "desenho", rodada = `Rodada ${est.rodada} de ${est.rodadas}`;
    // the scoreboard
    let p;
    if (est.fase === "escolha") {
      p = euDesenho() ? { meta: `${rodada} · sua vez`, aviso: "Escolha o que desenhar" } : { meta: `${rodada} · ${esc(nome(d))} desenha`, aviso: `${esc(nome(d))} escolhe a palavra` };
    } else if (desenho) {
      p = euDesenho() ? { meta: `${rodada} · você desenha`, palavra: acesa(est.palavra || "") } : { meta: `${rodada} · ${esc(nome(d))} desenha`, palavra: daDica(est.dica || []) };
    } else {
      p = { meta: `Fim do lance · ${rodada}`, palavra: acesa(est.palavra || "") };
    }
    trocar($("#pr-placar-box"), placar(p));
    // what lies over the board
    let sobre = "";
    if (est.fase === "escolha" && euDesenho() && est.opcoes) {
      opcoesDoLance = est.opcoes;
      sobre = `<div class="sobre escuro"><div class="opcoes"><h3>Sua vez de desenhar</h3>${est.opcoes.map((o, i) => {
        const [n, v] = DIF[o.dificuldade] || ["", ""];
        return `<button class="opcao" type="button" data-i="${i}"><span class="nivel">${n}</span><b>${esc(o.texto)}</b><span class="vale">vale até ${v} pts</span></button>`;
      }).join("")}</div></div>`;
    } else if (est.fase === "escolha") {
      sobre = `<div class="sobre escuro"><p class="giz-texto">${esc(nome(d))} está escolhendo<small>A prancheta abre quando a palavra for escolhida.</small></p></div>`;
    } else if (est.fase === "intervalo") {
      sobre = `<div class="sobre escuro">${recorte()}</div>`;
    }
    trocar($("#sobre"), sobre);
    // the tray: only for whoever draws
    const comBandeja = desenho && euDesenho();
    palco.classList.toggle("sem-bandeja", !comBandeja);
    $("#bandeja").hidden = !comBandeja;
    trocar($("#bandeja"), comBandeja ? bandeja() : "");
    lousa.classList.toggle("pode", comBandeja);
    trocar($("#jogadores"), jogadoresHtml());
    // the guess box, or a note in its place
    const eu_ = jogador(eu.jogador);
    const chuta = desenho && !euDesenho() && eu_ && !eu_.acertou;
    const minhaVez = euDesenho() && (desenho || est.fase === "escolha");
    $("#chutar").hidden = !chuta;
    $("#nota").hidden = chuta || minhaVez;
    $("#vez").hidden = !minhaVez;
    $("#pr-dica").hidden = !desenho;
    $("#pr-pular").disabled = false;
    $("#nota-texto").textContent =
      est.fase === "escolha" ? (euDesenho() ? "Escolha uma palavra. Sem escolher, sai no sorteio." : "Prepare o chute: a prancheta abre já.")
      : desenho && euDesenho() ? "Na sua vez você não chuta. Desenhe!"
      : desenho && eu_ && eu_.acertou ? `Você acertou${ganhos[eu.jogador] ? ` +${ganhos[eu.jogador]}` : ""}! Agora é torcer.`
      : "Intervalo. O próximo lance começa já.";
    if (!chuta && document.activeElement === $("#chute")) $("#chute").blur();
    botaoDica();
    subtitulo();
    tic();
    encaixar();
    if (feedNoFim) $("#feed").scrollTop = $("#feed").scrollHeight; // the tray took or gave room
  }
  function recorte() {
    const certos = est.jogadores.filter((j) => j.acertou && j.id !== est.desenhista);
    const total = quemChuta().length;
    const op = opcoesDoLance && opcoesDoLance.find((o) => o.texto === est.palavra);
    const dif = op && DIF[op.dificuldade] ? `${DIF[op.dificuldade][0].toLowerCase()} · ` : "";
    const linhas = certos.map((j) => `<li>${esc(j.apelido)} <b>${ganhos[j.id] ? `+${ganhos[j.id]}` : "✓"}</b></li>`);
    if (certos.length && jogador(est.desenhista)) linhas.push(`<li>${esc(nome(est.desenhista))} (assist.) <b>+${2 * certos.length}</b></li>`);
    if (!est.palavra) {
      return `<div class="recorte"><div class="kicker"><span>Lance</span><span>sem desenho</span></div><h2>${pulou ? "Pulou a vez" : "Sem desenho"}</h2><p class="proximo">O próximo lance começa já.</p></div>`;
    }
    return `<div class="recorte"><div class="kicker"><span>Era</span><span>${dif}${certos.length} de ${Math.max(total, certos.length)} acertaram</span></div><h2>${esc(est.palavra)}</h2>
      ${linhas.length ? `<ul>${linhas.join("")}</ul>` : ""}<p class="proximo">${pulou ? `${esc(nome(est.desenhista))} pulou a vez. ` : certos.length ? "" : "Ninguém acertou. "}O próximo lance começa já.</p></div>`;
  }
  function subtitulo() {
    const sub = $("#feed-sub");
    if (!sub || !est) return;
    if (est.fase !== "desenho") return (sub.textContent = "");
    const s = restam(), faltam = quemChuta().filter((j) => !j.acertou).length;
    sub.textContent = `${faltam} chutando`;
  }
  // The drawer's hint: locked until its time, then one tap lights a letter for the others.
  const fmt = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  function botaoDica() {
    const b = $("#pr-dica");
    if (!b || !est || !est.dicas || b.hidden) return;
    const { dadas, marcos } = est.dicas, agora = Date.now() + diferenca;
    const liberadas = marcos.filter((m) => Date.parse(m) <= agora).length;
    let texto, pode = false, travada = false;
    if (!marcos.length) texto = "Sem dica: palavra curta";
    else if (dadas >= marcos.length) texto = "Dicas dadas";
    else if (dadas < liberadas) { texto = marcos.length > 1 ? `Dar dica ${dadas + 1} de ${marcos.length}` : "Dar dica"; pode = true; }
    else { texto = `Dica aos ${fmt(Math.round((Date.parse(est.prazo) - Date.parse(marcos[dadas])) / 1000))}`; travada = true; }
    const html = `${travada ? `<svg class="cadeado" width="12" height="15" viewBox="0 0 12 15" aria-hidden="true"><path d="M3 7V4.5a3 3 0 0 1 6 0V7" fill="none" stroke="currentColor" stroke-width="2"/><rect x="1" y="7" width="10" height="7.5" fill="currentColor"/></svg>` : ""}${texto}`;
    if (b.__html !== html) { b.innerHTML = html; b.__html = html; }
    b.disabled = !pode;
    b.classList.toggle("travada", travada);
  }

  // Fit the 4:3 board in its slot: by width on a phone, by width and height on a computer (and
  // on a phone with the keyboard open, where the board gives up height for the guess box).
  function encaixar() {
    const slot = $("#quadro"), l = $("#lousa");
    if (!slot || !l) return;
    const moldura = 2 * (9 + 3);
    let w = slot.clientWidth - moldura;
    if (desktop() || palco.classList.contains("teclado")) w = Math.min(w, ((slot.clientHeight - moldura) * 4) / 3);
    w = Math.max(80, Math.floor(w));
    const h = Math.round((w * 3) / 4);
    if (l.style.width !== `${w}px` || l.style.height !== `${h}px`) { l.style.width = `${w}px`; l.style.height = `${h}px`; }
  }
  addEventListener("resize", encaixar);
  // The phone's keyboard over the guess box: the stage shrinks to what is left of the screen.
  function teclado() {
    const vv = window.visualViewport;
    const aberto = Boolean(vv && !desktop() && document.activeElement === $("#chute") && innerHeight - vv.height > 120);
    if (aberto) palco.style.setProperty("--vv-h", `${Math.round(vv.height)}px`);
    if (palco.classList.contains("teclado") !== aberto) {
      palco.classList.toggle("teclado", aberto);
      encaixar();
    }
    if (aberto) $("#chutar").scrollIntoView({ block: "end" });
  }
  if (window.visualViewport) visualViewport.addEventListener("resize", () => tela === "ao-vivo" && teclado());

  // The red card: anyone votes; the host can also send off at once.
  let alvoCartao = null;
  const dialogo = $("#pr-cartao");
  function abrirCartao(id) {
    alvoCartao = id;
    preencherCartao();
    dialogo.showModal();
  }
  function preencherCartao() {
    const j = jogador(alvoCartao);
    if (!j) return dialogo.open && dialogo.close();
    $("#pr-cartao-nome").textContent = j.apelido;
    const precisa = j.cartoes_para_sair || 1, tem = j.cartoes || 0;
    $("#pr-cartao-votos").innerHTML = `${Array.from({ length: precisa }, (_, i) => `<i${i < tem ? ' class="on"' : ""}></i>`).join("")} ${tem} de ${precisa} cart${precisa > 1 ? "ões" : "ão"}`;
    $("#pr-cartao-tirar").hidden = !(eu && jogador(eu.jogador) && jogador(eu.jogador).anfitriao);
  }
  dialogo.querySelectorAll("[data-fecha]").forEach((b) => b.addEventListener("click", () => dialogo.close()));
  dialogo.addEventListener("click", (e) => { if (e.target === dialogo) dialogo.close(); });
  $("#pr-cartao-dar").addEventListener("click", async () => { await acao("cartao", { alvo: alvoCartao }); dialogo.close(); });
  $("#pr-cartao-tirar").addEventListener("click", async () => { await acao("tirar", { alvo: alvoCartao }); dialogo.close(); });
  $("#pr-sair").addEventListener("click", async (e) => {
    if (!geral.confirmado(e.currentTarget, "Sair mesmo? Toque de novo")) return;
    saindo = true;
    await acao("sair");
    esquecer();
    aviso("Você saiu da sala", "Seus pontos ficam na súmula quando a partida acabar.");
  });

  // ---- the end: this game's súmula, and the host's next game in the same room ---------------
  // The room stays open (and this page keeps listening) until the host starts another game or
  // 10 minutes go by. The súmula is this game's own, at its own link (`est.sumula`).
  let fimDe = null; // which game's súmula is on screen
  let rodadasNova = 0;
  async function telaFim() {
    if (tela === "fim" && fimDe === est.sumula) return caixaRevanche();
    tela = "fim";
    const id = (fimDe = est.sumula);
    rodadasNova = est.rodadas;
    $("#pr-sair-box").hidden = true;
    const ord = [...est.jogadores].sort((a, b) => b.pontos - a.pontos);
    palco.className = "palco";
    palco.innerHTML = `<div class="placar board campeao"><span class="lamp">Fim de jogo${ord.length ? ` · ${esc(ord[0].apelido)}` : ""}</span><span class="lamp n">${ord.length ? ord[0].pontos : 0} pts</span></div>
      <div class="ticket pr-revanche" id="pr-revanche" data-ganho="prancheta/${esc(id ?? "")}"></div>
      <div class="ticket pr-fechando"><h2>Súmula</h2><p>Fechando a súmula…</p></div>`;
    if (id) import("/static/geral/ganho.js").then((g) => g.mostrarGanho($("#pr-revanche"), `prancheta/${id}`));
    caixaRevanche();
    // The súmula is written as the game ends: ask its link until it shows it.
    for (let tentativa = 0; tentativa < 8; tentativa++) {
      try {
        const r = await fetch(`/jogos/prancheta/s/${encodeURIComponent(id)}`, { cache: "no-store" });
        const html = await r.text();
        const sumula = new DOMParser().parseFromString(html, "text/html").getElementById("pr-sumula");
        if (tela !== "fim" || fimDe !== id) return; // the next game began meanwhile
        if (sumula) {
          const caixa = $("#pr-revanche");
          palco.innerHTML = sumula.innerHTML;
          const topo = palco.querySelector(".placar");
          if (topo) topo.after(caixa); else palco.prepend(caixa);
          // the room is still open: "Nova sala" belongs to the súmula's own page, after it closes
          palco.querySelectorAll('.sumula a[href="/jogos/prancheta"]').forEach((l) => l.remove());
          palco.querySelectorAll("[data-copiar]").forEach((b) => b.addEventListener("click", () => copiar(b)));
          return;
        }
      } catch {
        /* try again */
      }
      await new Promise((ok) => setTimeout(ok, 750));
    }
    const fechando = palco.querySelector(".pr-fechando p");
    if (fechando) fechando.innerHTML = `A súmula fica no link desta partida. <a href="/jogos/prancheta/s/${esc(id)}">Abrir a súmula</a>`;
  }
  // The host chooses the rounds and starts again; everyone else waits for them, or leaves.
  function caixaRevanche() {
    const caixa = $("#pr-revanche");
    if (!caixa || !est || est.fase !== "fim") return;
    const anfitriao = est.jogadores.find((j) => j.anfitriao);
    const souAnfitriao = anfitriao && souEu(anfitriao.id);
    const presentes = est.jogadores.filter((j) => j.presente).length;
    const sair = `<button class="btn secondary" type="button" data-fim="sair">Sair da sala</button>`;
    trocar(caixa, souAnfitriao
      ? `<h2>Nova partida</h2>
        <p>Mesma sala e mesma turma, placar zerado. Quem estiver ausente sai; quem pediu para entrar continua esperando a sua resposta.</p>
        <fieldset class="campo-f"><legend>Rodadas · cada um desenha uma vez por rodada</legend><div class="chips">
          ${[1, 2, 3].map((n) => `<button class="chip" type="button" data-fim-rodadas="${n}" aria-pressed="${n === rodadasNova}">${n}</button>`).join("")}</div></fieldset>
        <div class="acoes"><button class="btn lamp-btn" type="button" data-fim="nova">Nova partida</button>${sair}</div>
        <p class="fine">${presentes < 2 ? "Para começar a próxima, precisa de mais alguém na sala: aceite um pedido ou mande o link. " : ""}Sem nova partida, a sala fecha 10 minutos depois do fim.</p>`
      : `<h2>Esperando o anfitrião</h2>
        <p>${anfitriao ? esc(anfitriao.apelido) : "O anfitrião"} pode começar outra partida com a mesma turma. Deixe esta página aberta: quando começar, a sala abre aqui.</p>
        <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a próxima</p>
        <div class="acoes">${sair}</div>`);
  }
  palco.addEventListener("click", async (e) => {
    const chip = e.target.closest("[data-fim-rodadas]");
    if (chip) {
      rodadasNova = +chip.dataset.fimRodadas;
      palco.querySelectorAll("[data-fim-rodadas]").forEach((c) => c.setAttribute("aria-pressed", c === chip));
      $("#pr-revanche").__html = null; // the chips changed by hand: redraw from state next time
      return;
    }
    const b = e.target.closest("[data-fim]");
    if (!b) return;
    if (b.dataset.fim === "nova") {
      b.disabled = true;
      if ((await acao("nova_partida", { rodadas: rodadasNova })) !== 204) b.disabled = false;
    } else if (b.dataset.fim === "sair") {
      if (!geral.confirmado(b, "Sair mesmo? Toque de novo")) return;
      const id = fimDe;
      saindo = true;
      await acao("sair");
      esquecer();
      aviso("Você saiu da sala", "A súmula desta partida fica no link dela.", id);
    }
  });

  // ---- what the server says ---------------------------------------------------------------------
  function narrar(antes, agora) {
    if (tela !== "ao-vivo") return;
    if (!antes) {
      // just arrived on the stage: who draws now
      if (agora.fase === "escolha" || agora.fase === "desenho") sis(`Rodada ${agora.rodada} de ${agora.rodadas}. ${souEu(agora.desenhista) ? "Sua vez de desenhar." : `${nome(agora.desenhista)} desenha.`}`);
      return;
    }
    const ids = new Set(antes.jogadores.map((j) => j.id));
    const novos = new Set(agora.jogadores.map((j) => j.id));
    agora.jogadores.filter((j) => !ids.has(j.id)).forEach((j) => sis(`${j.apelido} entrou na sala.`));
    antes.jogadores.filter((j) => !novos.has(j.id)).forEach((j) => sis(`${j.apelido} saiu da sala.`));
    const lance = antes.desenhista !== agora.desenhista || antes.rodada !== agora.rodada;
    if (agora.fase === "escolha" && (antes.fase !== "escolha" || lance)) {
      sis(`Rodada ${agora.rodada} de ${agora.rodadas}. ${souEu(agora.desenhista) ? "Sua vez de desenhar." : `${nome(agora.desenhista)} desenha.`}`);
    }
    if (agora.fase === "desenho" && antes.fase !== "desenho" && souEu(agora.desenhista) && agora.palavra) {
      const op = (opcoesDoLance || []).find((o) => o.texto === agora.palavra);
      sis(`Você ${escolhida === null ? "tirou no sorteio" : "escolheu"} ${agora.palavra}${op ? ` (${DIF[op.dificuldade][0].toLowerCase()})` : ""}.`);
    }
    if (agora.fase === "intervalo" && antes.fase === "escolha" && pulou) {
      sis(`${souEu(agora.desenhista) ? "Você" : nome(agora.desenhista)} pulou a vez.`);
    }
    if (agora.fase === "intervalo" && antes.fase === "desenho") {
      const chutam = agora.jogadores.filter((j) => j.presente && j.id !== agora.desenhista);
      const motivo = pulou ? `${souEu(agora.desenhista) ? "Você" : nome(agora.desenhista)} pulou a vez.`
        : !agora.jogadores.some((j) => j.id === agora.desenhista && j.presente) ? "Quem desenhava saiu."
        : chutam.length && chutam.every((j) => j.acertou) ? "Todo mundo acertou." : "Acabou o tempo.";
      sis(`${motivo} Era ${agora.palavra}.`);
    }
  }
  function receberEstado(novo) {
    const antes = est;
    est = novo;
    seq = novo.seq;
    tentativas = 0;
    diferenca = Date.parse(novo.agora) - Date.now();
    if (novo.fase === "pedido") return telaPedido();
    if (eu.pendente) { eu = { jogador: eu.jogador, token: eu.token }; gravar(SALA, eu); } // accepted
    mostrarPedidos();
    if (!novo.jogadores.some((j) => souEu(j.id))) {
      // I am no longer in the room: I left, or got the red card
      esquecer();
      if (!saindo) aviso("Cartão vermelho", "Você foi tirado da sala. Dá para criar outra e chamar a sua turma.");
      return;
    }
    $("#pr-sair-box").hidden = novo.fase === "fim";
    // A new play: its points and my strokes start over.
    const chave = `${novo.partida}:${novo.rodada}:${novo.desenhista}`;
    if (chave !== lanceAtual) { ganhos = {}; opcoesDoLance = null; escolhida = null; pulou = false; lanceAtual = chave; }
    if (novo.fase === "fim") return telaFim();
    if (novo.fase === "espera") return telaEspera();
    // Strokes: the server's, except the drawer's own drawing in progress (never thrown away by
    // an `estado` that arrives while drawing; a reload starts again from the server's copy).
    const meuDesenho = novo.fase === "desenho" && souEu(novo.desenhista) && antes && antes.fase === "desenho" && antes.desenhista === novo.desenhista && antes.rodada === novo.rodada;
    if (!meuDesenho) {
      atual = null; fila = [];
      tracos = novo.tracos.map(copiaItem);
      idTraco = Math.max(0, ...tracos.map((t) => t.id));
    }
    const estava = tela === "ao-vivo";
    telaAoVivo();
    narrar(estava ? antes : null, novo);
    pedirDesenho();
    if (dialogo.open) preencherCartao();
  }
  function receber(tipoEvento, d) {
    if (tipoEvento === "estado") return receberEstado(d);
    if (tipoEvento === "recusado") return recusado();
    if (tipoEvento === "chat") return chat.receber(d);
    if (!est || d.seq <= seq) return; // already in the last `estado`
    seq = d.seq;
    if (tipoEvento === "fim") return; // the `estado` just before it already shows the end
    if (tela !== "ao-vivo") return;
    if (tipoEvento === "pulou") { pulou = true; return; }
    if (tipoEvento === "traco") return receberTraco(d);
    if (tipoEvento === "balde") { tracos.push(copiaItem(d)); return pedirDesenho(); }
    if (tipoEvento === "desfazer") { tracos = tracos.filter((t) => t.id !== d.id); return pedirDesenho(); }
    if (tipoEvento === "limpar") { tracos = []; return pedirDesenho(); }
    if (tipoEvento === "dica") { est.dica = d.dica; sis(`${nome(est.desenhista)} acendeu uma letra.`); return telaAoVivo(); }
    if (tipoEvento === "chute") return noFeed(`<b>${esc(nome(d.jogador))}:</b> ${esc(d.texto)}`);
    if (tipoEvento === "trave") return noFeed(`<b>Na trave!</b> “${esc(d.texto)}” passou perto.<small>Só você vê este aviso.</small>`, "trave");
    if (tipoEvento === "acerto") {
      const j = jogador(d.jogador), desenhista = jogador(est.desenhista);
      if (j) { j.acertou = true; j.pontos += d.pontos; }
      if (desenhista) { desenhista.pontos += 2; ganhos[desenhista.id] = (ganhos[desenhista.id] || 0) + 2; }
      ganhos[d.jogador] = (ganhos[d.jogador] || 0) + d.pontos;
      noFeed(`<span class="tag">Gol</span> ${souEu(d.jogador) ? "Você" : esc(nome(d.jogador))} acertou <span class="p">+${d.pontos}</span>`, "gol");
      return telaAoVivo();
    }
  }
  const EVENTOS = ["chat", "estado", "traco", "balde", "desfazer", "limpar", "chute", "acerto", "trave", "dica", "pulou", "recusado", "fim"];
  function conectar() {
    pararFonte();
    chat.mostrar(true);
    fonte = new EventSource(`${API}/salas/${SALA}/eventos?token=${encodeURIComponent(eu.token)}`);
    for (const t of EVENTOS) {
      fonte.addEventListener(t, (e) => {
        try {
          receber(t, JSON.parse(e.data));
        } catch (erro) {
          console.error("prancheta:", t, erro);
        }
      });
    }
    fonte.onerror = () => { if (fonte && fonte.readyState === EventSource.CLOSED) caiu(); };
  }
  function pararFonte() {
    if (fonte) { fonte.close(); fonte = null; }
  }
  // The events stream gave up (the browser retries by itself only on a dropped connection): the
  // room is gone, it is over, my seat is gone, or something in the way failed (a proxy's 502).
  // The seat is forgotten only when the server itself says 403 to my token.
  let checando = false;
  let tentativas = 0; // reconnections in a row without an `estado`, for the growing wait
  function reconectar() {
    const espera = Math.min(30000, 1000 * 2 ** tentativas);
    tentativas++;
    setTimeout(() => { checando = false; if (tela !== "aviso") conectar(); }, espera);
  }
  // A cheap authenticated call with no effect: a red card for myself is always refused (422)
  // when my token is good, 409 while my request waits, 403 when it is gone, 404 with the room.
  async function meuToken() {
    const { status } = await postar(`/salas/${SALA}/acao`, { token: eu.token, tipo: "cartao", alvo: eu.jogador });
    return status;
  }
  async function caiu() {
    if (checando || tela === "aviso") return;
    checando = true;
    pararFonte();
    try {
      const r = await fetch(`/jogos/prancheta/s/${SALA}`, { cache: "no-store" });
      const html = await r.text();
      if (r.status === 404) {
        esquecer(); // the room is gone: its seat with it
        aviso("A sala acabou", "Essa sala já fechou. Crie outra e chame a turma de novo.");
      }
      else if (html.includes('id="pr-sumula"')) location.reload();
      else if (r.ok && (await meuToken()) === 403) {
        const pedia = eu.pendente;
        esquecer(); eu = null; est = null; tela = "";
        telaEntrar(pedia ? "Seu pedido para entrar caiu. Peça de novo com um apelido." : "Seu lugar na sala caiu. Entre de novo com um apelido.");
      } else return reconectar();
    } catch {
      return reconectar();
    }
    checando = false;
  }

  // ---- the clock: the server's deadline, corrected by the difference of clocks ----------------
  function tic() {
    const el = $("#relogio");
    if (!el || !est || tela !== "ao-vivo") return;
    const s = restam();
    el.innerHTML = `${Math.floor(s / 60)}<span class="dp"></span>${String(s % 60).padStart(2, "0")}`;
    el.classList.toggle("fim", est.fase !== "intervalo" && s <= 10);
    subtitulo();
    botaoDica();
  }
  setInterval(tic, 250);

  if (!SALA) telaCriar();
  else if (!eu) telaEntrar();
  else conectar();
})();
