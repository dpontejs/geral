// The open rooms list (docs/features/salas-abertas.md): the public rooms of the live games that
// wait for someone, and their matches on to watch. A light poll while the tab is visible; no live events of its own.
(() => {
  const caixa = document.querySelector("[data-salas-abertas]");
  if (!caixa) return;
  const jogo = caixa.dataset.jogo;
  const vazia = caixa.dataset.vazia;
  const lista = caixa.querySelector("ul");
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const ha = (s) => (s < 60 ? "aberta agora" : s < 3600 ? `aberta há ${Math.floor(s / 60)} min` : `aberta há ${Math.floor(s / 3600)} h`);
  // A tournament: its seal, how many are in and their real crests (the server's URLs).
  const escudos = (s) => (s.escudos || []).map((u) => `<img src="${esc(u)}" alt="" loading="lazy" onerror="this.remove()">`).join("");
  const item = (s) =>
    s.tipo === "torneio"
      ? `<li><a href="${esc(s.link)}" class="torneio">
      ${jogo ? "" : `<span class="jogo">${esc(s.titulo)}</span>`}
      <span class="selo">Torneio</span>
      <b class="anf">${s.inscritos} inscrito${s.inscritos === 1 ? "" : "s"}</b>
      <span class="escudos" aria-hidden="true">${escudos(s)}</span>
      <span class="info">Dono: ${esc(s.anfitriao)} · ${ha(s.aberta_ha)}</span>
      <span class="go">Entrar →</span></a></li>`
      : `<li><a href="${esc(s.link)}">
      ${jogo ? "" : `<span class="jogo">${esc(s.titulo)}</span>`}
      <b class="anf">${esc(s.anfitriao)}</b>
      <span class="info">${s.time ? `${esc(s.time)} · ` : ""}${s.assistir ? "partida rolando" : ha(s.aberta_ha)}</span>
      <span class="go">${s.assistir ? "Assistir →" : "Entrar →"}</span></a></li>`;
  async function buscar() {
    if (document.hidden) return;
    try {
      const r = await fetch(`/api/jogos/salas-abertas${jogo ? `?jogo=${encodeURIComponent(jogo)}` : ""}`, { cache: "no-store" });
      if (!r.ok) return;
      const { salas } = await r.json();
      const html = salas.length ? salas.map(item).join("") : `<li class="vazia">${esc(vazia)}</li>`;
      if (lista.__html !== html) lista.innerHTML = lista.__html = html;
      caixa.hidden = !salas.length && !vazia;
    } catch {
      /* offline: try on the next round */
    }
  }
  buscar();
  setInterval(buscar, 10000);
  document.addEventListener("visibilitychange", buscar);
})();
