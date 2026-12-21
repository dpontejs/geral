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

  /** The result's title, in the stands' voice: graded by the tries it took, or the miss. */
  function titulo(acertou, tentativas, max) {
    if (!acertou) return "Dessa vez a bola não entrou";
    if (tentativas === 1) return "De primeira! Nem o goleiro viu";
    if (tentativas <= max / 2) return `Acertou em ${tentativas}! Olho de olheiro`;
    if (tentativas < max) return `Acertou em ${tentativas}!`;
    return "No último lance! Que sufoco";
  }

  /** The game is over: its result comes into view, and keyboard focus goes to its title. The
   *  stats' labels agree with their numbers ("1 jogo", "2 jogos"). */
  function mostrarResultado(bloco) {
    for (const rotulo of bloco.querySelectorAll("[data-um]")) {
      rotulo.dataset.mais ??= rotulo.textContent;
      const n = Number(rotulo.previousElementSibling?.textContent);
      rotulo.textContent = n === 1 ? rotulo.dataset.um : rotulo.dataset.mais;
    }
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

  /** The day's game kept in this browser, if it is the reader's: another account's is not (it
   *  would count for this one too). Who played before signing in keeps theirs. */
  function meu(dia) {
    const { conta } = document.body.dataset;
    if (!dia || !conta) return dia;
    if (dia.conta && dia.conta !== conta) return null;
    dia.conta = conta;
    return dia;
  }

  globalThis.geral = { compartilhar, mostrarResultado, confirmado, titulo, meu };
})();
