// The shop: the box opened by the server (POST /loja/abrir), its animation and the collection.
(() => {
const $ = (s) => document.querySelector(s), V = document.currentScript.dataset.v;
const D = JSON.parse($("#loja").textContent), C = D.pecas, TIME = Object.fromEntries(D.clubes.map((t) => [t.slug, t.nome]));
// the two lines of the shop, shirts and idols: the same boxes, other words and photos
const IDOLOS = D.linha === "idolos", PASTA = `/static/geral/${IDOLOS ? "idolos" : "uniformes"}`;
const NOME = IDOLOS ? { comum: "Comum", rara: "Raro", lendaria: "Lendário" } : { comum: "Comum", rara: "Rara", lendaria: "Lendária" };
const T = IDOLOS
  ? { umaLendaria: "um lendário", sem: "sem lendário", traz: "um", todas: "Você já tem todos", peca: ["ídolo", "ídolos"], nova: "Novo", saiu: "Novo ídolo", lendaria: "Lendário!", repetida: "Repetido", caixa: "Caixa de ídolos", giro: (p) => `${p.nome}, girando` }
  : { umaLendaria: "uma lendária", sem: "sem lendária", traz: "uma", todas: "Você já tem todas", peca: ["peça", "peças"], nova: "Nova", saiu: "Nova na coleção", lendaria: "Lendária!", repetida: "Repetida", caixa: "Caixa geral", giro: () => "Boneco com o uniforme, girando" };
const por = Object.fromEntries(C.map((p) => [p.id, p]));
const calmo = matchMedia("(prefers-reduced-motion: reduce)").matches;
const minhas = new Set(D.minhas), novas = new Set();
const MARCA = $(".rouparia .marca").innerHTML;
const um = (a) => a[Math.floor(Math.random() * a.length)];
const foto = (p) => `${PASTA}/${p.id}.webp?v=${V}`, folha = (p) => `${PASTA}/${p.id}-giro.webp?v=${V}`;
const escudo = (k) => D.clubes.find((t) => t.slug === k).escudo;
const gesto = (p) => (p.gesto ? `<p class="gesto"><b>Comemoração:</b> ${p.gesto}</p>` : ""); // the idols' only
const giro = (p) => `<div class="giro" role="img" aria-label="${T.giro(p)}" style="background-image:url(${folha(p)})"></div>`;

const CORES = { geral: ["#E3B23C", "#C8982A"], flamengo: ["#C4161C", "#8f1015"], vasco: ["#f1f1ec", "#c9c9c2"], palmeiras: ["#1E8B4A", "#14683a"], bahia: ["#2f6fd0", "#2354a3"], nautico: ["#e23b3b", "#ad2525"], csa: ["#3f7fe0", "#2c5fb0"], abc: ["#e4e4de", "#b9b9b2"] };
const guarda = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch { return null; } };
let caixa = "geral", dono = guarda("loja-clube"), anima = (guarda("loja-anima") ?? (calmo ? "nao" : "sim")) === "sim", som = guarda("loja-som") !== "nao", ctx = null;
if (!TIME[dono]) dono = D.clubes[0].slug;
let saldo = D.saldo, seca = D.seca, clube = dono, vista = null;
let revelou = -1e9; // when the last piece showed: the button under the finger changes meaning there
let abrindo = false, achado = null, relogio = null, pedido = null; // the box being opened and the server's answer
const preco = () => D.precos[caixa], volta = (r) => D.volta[r] * (caixa === "geral" ? 1 : 2);
const pote = () => (caixa === "geral" ? C : C.filter((p) => p.clube === dono));
const cheia = () => pote().every((p) => minhas.has(p.id));
// the cards that only pass by: the piece itself is the server's
const raridade = () => { const n = Math.random(); return n < 0.08 ? "lendaria" : n < 0.35 ? "rara" : "comum"; };
const figurante = () => { const r = raridade(); const d = pote().filter((p) => p.raridade === r); return um(d.length ? d : pote()); };
// the tick of each card crossing the line
const tique = (grave) => {
  if (!som) return;
  ctx ??= new AudioContext(); if (ctx.state === "suspended") ctx.resume();
  const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime;
  o.type = "square"; o.frequency.setValueAtTime(grave ? 520 : 1500, t); o.frequency.exponentialRampToValueAtTime(grave ? 1040 : 700, t + (grave ? 0.18 : 0.025));
  g.gain.setValueAtTime(grave ? 0.08 : 0.05, t); g.gain.exponentialRampToValueAtTime(0.0001, t + (grave ? 0.35 : 0.04));
  o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 0.4);
};

const pintaConta = () => {
  const cena = $(".rouparia"), passo = cena.dataset.passo, b = $("#abrir"), falta = preco() - saldo;
  $("#saldo").textContent = saldo;
  const topo = [...($(".conta-link .saldo")?.childNodes ?? [])].find((n) => n.nodeType === Node.TEXT_NODE && n.data.trim());
  if (topo) topo.data = saldo;
  $(".garantia .lampadas").innerHTML = Array.from({ length: D.garantia }, (_, i) => `<i${i < seca ? ' class="acesa"' : ""}></i>`).join("");
  $("#seca").textContent = seca >= D.garantia ? `A próxima caixa traz ${T.umaLendaria}.` : seca === 0 ? `Depois de ${D.garantia} caixas ${T.sem}, a próxima traz ${T.traz}.` : `${seca} ${seca === 1 ? "caixa" : "caixas"} ${T.sem}. Com ${D.garantia}, a próxima traz ${T.traz}.`;
  b.disabled = !abrindo && (falta > 0 || cheia());
  b.setAttribute("aria-disabled", abrindo && !achado); // waiting for the answer, it keeps the focus
  b.textContent = abrindo ? "Pular" : cheia() ? T.todas : falta > 0 ? `Faltam ${falta} ingressos` : `${passo === "saiu" ? "Abrir outra" : "Abrir"} por ${preco()}`;
  for (const q of document.querySelectorAll("[data-caixa]")) { q.setAttribute("aria-pressed", q.dataset.caixa === caixa); q.disabled = abrindo; }
  const t = $(".times"); t.hidden = caixa !== "clube";
  t.innerHTML = D.clubes.map(({ slug: k }) => `<button type="button" data-dono="${k}" aria-pressed="${k === dono}" aria-label="${TIME[k]}"${abrindo ? " disabled" : ""}><img src="${escudo(k)}" alt=""></button>`).join("");
  const k = caixa === "geral" ? "geral" : dono;
  cena.style.setProperty("--bau", CORES[k][0]); cena.style.setProperty("--bau2", CORES[k][1]);
  $(".rouparia .marca").innerHTML = k === "geral" ? MARCA : `<image href="${escudo(k)}" x="144" y="140" width="72" height="72" style="image-rendering:pixelated"/>`;
  for (const r in NOME) { const n = pote().filter((p) => p.raridade === r).length; $(`[data-qtd=${r}]`).textContent = `${n} ${T.peca[n === 1 ? 0 : 1]}`; $(`[data-volta=${r}]`).textContent = volta(r); }
  $("#anima").textContent = anima ? "Animação ligada" : "Animação desligada"; $("#anima").setAttribute("aria-pressed", anima);
  $("#som").textContent = som ? "Som ligado" : "Som desligado"; $("#som").setAttribute("aria-pressed", som);
};
const pintaColecao = () => {
  $("#total").textContent = `${minhas.size} de ${C.length}`;
  $(".clubes").innerHTML = D.clubes.map(({ slug: k }) => { const d = C.filter((p) => p.clube === k); return `<button type="button" data-clube="${k}" aria-pressed="${k === clube}"><img src="${escudo(k)}" alt="">${TIME[k]} <small>${d.filter((p) => minhas.has(p.id)).length}/${d.length}</small></button>`; }).join("");
  $(".pecas").innerHTML = C.filter((p) => p.clube === clube).map((p) => { const t = minhas.has(p.id); return `<li><button type="button" class="${p.raridade}${t ? "" : " falta"}" data-peca="${p.id}" aria-pressed="${p.id === vista}"><img src="${foto(p)}" alt="" loading="lazy"><span>${p.nome}<small>${p.ano} · ${t ? NOME[p.raridade] : `${NOME[p.raridade]}, falta`}</small></span>${t ? "" : '<i class="ponta"></i>'}${novas.has(p.id) ? `<b class="nova">${T.nova}</b>` : ""}</button></li>`; }).join("");
  const p = por[vista];
  $(".manequim").innerHTML = `<div class="fundo ${p.raridade}">${giro(p)}</div><div class="corpo ${p.raridade}"><span class="etiqueta">${NOME[p.raridade]}</span><h3>${p.nome}</h3><p class="de">${TIME[p.clube]}, ${p.ano}</p><p>${p.historia}</p>${gesto(p)}${minhas.has(p.id) ? "" : "<p><b>Ainda não saiu para você.</b></p>"}</div>`;
};

const revela = () => {
  clearTimeout(relogio);
  const { peca, repetida, volta: voltou } = achado, p = por[peca];
  ({ saldo, seca } = achado); abrindo = false; achado = null;
  revelou = performance.now();
  minhas.add(p.id); // a repeated one too: it may have come in another tab
  if (!repetida) novas.add(p.id);
  const s = $(".saiu"); s.className = `saiu ${p.raridade}`;
  s.innerHTML = `${giro(p)}<div><span class="etiqueta">${NOME[p.raridade]}</span><h2>${p.nome}</h2><p class="de">${TIME[p.clube]}, ${p.ano}</p><p>${p.historia}</p>${gesto(p)}${repetida ? `<p class="volta">Você já tinha: voltaram ${voltou} ingressos.</p>` : ""}</div>`;
  $(".rouparia").dataset.passo = "saiu"; $("#ver").hidden = false;
  $("#placar").textContent = repetida ? `${T.repetida} +${voltou}` : p.raridade === "lendaria" ? T.lendaria : T.saiu;
  clube = p.clube; vista = p.id; pintaConta(); pintaColecao();
};
const roda = () => {
  const saiu = por[achado.peca], cena = $(".rouparia"), larg = parseFloat(getComputedStyle(cena).getPropertyValue("--larg")), alvo = 52, meio = $(".cena").clientWidth / 2;
  const fila = $(".fila"), L = []; // a legendary runs as a gold "?" card: only the end tells which one
  while (L.length < 58) { const p = L.length === alvo ? saiu : figurante(); if (L.length === alvo || (p !== L[L.length - 1] && !(p === saiu && Math.abs(L.length - alvo) === 1))) L.push(p); }
  fila.innerHTML = L.map((p, i) => `<div class="carta ${p.raridade}${i === alvo ? " ganhou" : ""}"><div>${p.raridade === "lendaria" ? "<i>?</i>" : `<img src="${foto(p)}" alt=""><b>${IDOLOS ? p.nome : p.ano}</b>`}</div></div>`).join("");
  $(".varal").classList.remove("parou"); cena.dataset.passo = "rodando";
  const de = meio - 3.5 * larg, para = -(alvo * larg + larg / 2 - meio) + (Math.random() - 0.5) * larg * 0.84;
  const a = fila.animate([{ transform: `translateX(${de}px)` }, { transform: `translateX(${para}px)` }], { duration: 7000, easing: "cubic-bezier(.12,.62,.1,1)", fill: "both" });
  let antes = 3;
  const olha = () => {
    if (!abrindo || a.playState !== "running") return;
    const n = Math.floor((meio - new DOMMatrix(getComputedStyle(fila).transform).m41) / larg);
    if (n !== antes) { antes = n; tique(); }
    requestAnimationFrame(olha);
  };
  requestAnimationFrame(olha);
  relogio = setTimeout(() => { $(".varal").classList.add("parou"); tique(true); relogio = setTimeout(revela, 1000); }, 7050);
};
const recusa = (texto) => { abrindo = false; $(".rouparia").dataset.passo = "fechado"; pintaConta(); $("#placar").textContent = texto; };
$("#abrir").onclick = async () => {
  if (abrindo) return achado && revela();
  if (performance.now() - revelou < 700 || saldo < preco() || cheia()) return; // a double click opens one box
  abrindo = true; $("#ver").hidden = true; $("#placar").textContent = "Abrindo";
  if (anima) $(".rouparia").dataset.passo = "abrindo";
  pintaConta(); if (som && anima) ctx ??= new AudioContext(); // sound needs the click itself
  const desde = performance.now();
  const limite = new AbortController(), corta = setTimeout(() => limite.abort(), 15000);
  let r;
  try {
    // kept until an answer comes: trying again after a lost one gives the same piece, charged once
    pedido ??= [...crypto.getRandomValues(new Uint8Array(16))].map((n) => n.toString(16).padStart(2, "0")).join("");
    r = await fetch("/loja/abrir", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ caixa: IDOLOS ? (caixa === "geral" ? "idolos" : `idolos-${dono}`) : caixa === "geral" ? "geral" : dono, pedido }), signal: limite.signal });
    if (r.status === 401) return location.assign("/conta");
    if (r.status === 409) { const n = await r.json(); pedido = null; saldo = n.saldo; return recusa(n.detail); }
    if (!r.ok) throw new Error(r.status);
    achado = await r.json();
  } catch { return recusa("Não deu para abrir. Tente de novo."); } finally { clearTimeout(corta); }
  pedido = null; saldo = achado.saldo - achado.volta;
  new Image().src = folha(por[achado.peca]);
  if (!anima) return revela();
  pintaConta(); relogio = setTimeout(roda, Math.max(0, 1050 - (performance.now() - desde)));
};
const troca = () => { revelou = -1e9; $(".rouparia").dataset.passo = "fechado"; $("#ver").hidden = true; $("#placar").textContent = caixa === "geral" ? T.caixa : `${IDOLOS ? "Caixa de ídolos" : "Caixa"} do ${TIME[dono]}`; pintaConta(); };
$(".qual").onclick = (e) => {
  const b = e.target.closest("button"); if (!b || abrindo) return;
  if (pedido) return location.reload(); // the lost answer was another box's: see what came of it
  if (b.dataset.caixa) caixa = b.dataset.caixa; else guarda("loja-clube", (dono = b.dataset.dono));
  troca(); if (b.dataset.dono) $(`[data-dono=${dono}]`).focus();
};
$("#anima").onclick = () => { anima = !anima; guarda("loja-anima", anima ? "sim" : "nao"); pintaConta(); };
$("#som").onclick = () => { som = !som; guarda("loja-som", som ? "sim" : "nao"); pintaConta(); if (som) tique(); };
$("#ver").onclick = () => $("#colecao").scrollIntoView({ behavior: calmo ? "auto" : "smooth" });
const abre = (k) => { clube = k; const d = C.filter((p) => p.clube === k); vista = (d.find((p) => minhas.has(p.id)) ?? d[0]).id; pintaColecao(); };
$(".clubes").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; abre(b.dataset.clube); $(`[data-clube=${clube}]`).focus(); };
$(".pecas").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; vista = b.dataset.peca; pintaColecao(); $(`[data-peca=${vista}]`).focus({ preventScroll: true }); if (innerWidth <= 900) $(".manequim").scrollIntoView({ block: "nearest", behavior: calmo ? "auto" : "smooth" }); };
troca(); abre(dono);
})();
