// The 3D of a game page (Three.js, the scene) downloads after the first screen, which does not
// need it: the team grid and the forms open at once. A room's form waits for it before sending:
// the server counts the seat as absent from then until the page connects (10 s in the Figurinha).

/** `importar()` brings the 3D modules in. */
export function criarCarga(importar) {
  let carga = null;
  /** The download, started once; after a failure the next call tries again. */
  const carregar = () =>
    (carga ??= importar().catch((erro) => {
      carga = null;
      throw erro;
    }));
  const esperando = new WeakSet();
  /** On a form's submit: true once the 3D is in and the form is still on screen to be sent. */
  async function antesDeEnviar(form) {
    if (esperando.has(form)) return false;
    esperando.add(form);
    const botao = form.querySelector("[type=submit]");
    const rotulo = botao.textContent;
    botao.disabled = true;
    botao.textContent = "Carregando…";
    try {
      await carregar();
      return form.isConnected;
    } catch (erro) {
      console.error("3D:", erro);
      const p = form.querySelector(".pr-erro");
      p.textContent = "Não deu para carregar o jogo. Confira a internet e tente de novo; se não der, recarregue a página.";
      p.hidden = false;
      return false;
    } finally {
      esperando.delete(form);
      botao.disabled = false;
      botao.textContent = rotulo;
    }
  }
  return { carregar, antesDeEnviar };
}
