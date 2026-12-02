// Shared by the Geral's games: share with a way out, show the result, confirm with a second tap.
(() => {
  const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

  /** Shares `texto` (and `url`). Without a share sheet it copies; without a clipboard (an e-mail
   *  app's browser) it shows the text to copy by hand. "Copiado!" only when it was. */
  async function compartilhar(status, texto, url = "") {
    const tudo = url ? `${texto} ${url}` : texto;
    try {
      if (navigator.share) return await navigator.share(url ? { text: texto, url } : { text: texto });
    } catch (erro) {
      if (erro?.name === "AbortError") return; // the user closed the share sheet
    }
    status.replaceChildren();
    try {
      await navigator.clipboard.writeText(tudo);
      status.textContent = "Copiado!";
      setTimeout(() => {
        if (status.textContent === "Copiado!") status.textContent = "";
      }, 3000);
    } catch {
      const campo = document.createElement("textarea");
      campo.className = "copiar-a-mao";
      campo.readOnly = true;
      campo.rows = 3;
      campo.value = tudo;
      campo.setAttribute("aria-label", "Texto para copiar");
      status.append("Segure para copiar:", campo);
      campo.select();
    }
  }

  /** The game is over: its result comes into view, and keyboard focus goes to its title. */
  function mostrarResultado(bloco) {
    bloco.scrollIntoView({ block: "nearest", behavior: suave() });
    const titulo = bloco.querySelector("h2");
    if (!titulo) return;
    titulo.tabIndex = -1;
    titulo.focus({ preventScroll: true });
  }

  /** In place of the browser's confirm dialog (off the page's look, and blocked in some in-app
   *  browsers): the first tap turns the button into the question for 3 s; true on the second. */
  function confirmado(botao, pergunta) {
    if (botao.dataset.armado) {
      clearTimeout(Number(botao.dataset.armado));
      delete botao.dataset.armado;
      botao.textContent = botao.dataset.rotulo;
      return true;
    }
    botao.dataset.rotulo = botao.textContent;
    botao.textContent = pergunta;
    botao.dataset.armado = String(
      setTimeout(() => {
        delete botao.dataset.armado;
        botao.textContent = botao.dataset.rotulo;
      }, 3000),
    );
    return false;
  }

  globalThis.geral = { compartilhar, mostrarResultado, confirmado };
})();
