// The open rooms list (docs/features/salas-abertas.md): the public rooms of the live games that
// wait for someone. A light poll while the tab is visible; no live events of its own.
(() => {
  const caixa = document.querySelector("[data-salas-abertas]");
  if (!caixa) return;
  const jogo = caixa.dataset.jogo;
  const vazia = caixa.dataset.vazia;
  const lista = caixa.querySelector("ul");
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const ha = (s) => (s < 60 ? "aberta agora" : s < 3600 ? `aberta há ${Math.floor(s / 60)} min` : `aberta há ${Math.floor(s / 3600)} h`);
  const item = (s) => `<li><a href="${esc(s.link)}">
      ${jogo ? "" : `<span class="jogo">${esc(s.titulo)}</span>`}
      <b class="anf">${esc(s.anfitriao)}</b>
      <span class="info">${s.time ? `${esc(s.time)} · ` : ""}${ha(s.aberta_ha)}</span>
      <span class="go">Entrar →</span></a></li>`;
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
