// The online rooms' chat (Mano a Mano, Garrincha, Prancheta): a button in the corner opens the
// panel. The game owns the room: it passes how to send (its `acao`) and hands over each "chat"
// event; the chat only draws. Keys typed here never reach the game's own keyboard handlers.
(() => {
  function criarChat({ enviar, souEu, dica = "Fale com a sala. Mensagem com palavrão só você vê." }) {
    const raiz = document.createElement("div");
    raiz.className = "chat";
    raiz.hidden = true;
    raiz.innerHTML = `
      <section class="chat-painel" id="chat-painel" hidden aria-label="Chat da sala">
        <h3>Chat da sala <button type="button" class="chat-fechar" aria-label="Fechar o chat">×</button></h3>
        <ol aria-live="polite"><li class="sis"></li></ol>
        <form><input maxlength="200" autocomplete="off" enterkeyhint="send" placeholder="Mensagem" aria-label="Mensagem"><button class="btn" type="submit">Enviar</button></form>
        <p class="chat-aviso" role="status"></p>
      </section>
      <button type="button" class="chat-abrir" aria-controls="chat-painel" aria-expanded="false">Chat <span class="chat-novas" hidden></span></button>`;
    document.body.append(raiz);
    const painel = raiz.querySelector(".chat-painel"), lista = raiz.querySelector("ol");
    const abrir = raiz.querySelector(".chat-abrir"), novas = raiz.querySelector(".chat-novas");
    const campo = raiz.querySelector("input"), aviso = raiz.querySelector(".chat-aviso");
    lista.firstElementChild.textContent = dica;
    // full screen shows only the game's stage: the chat goes with it, and back to the page after
    document.addEventListener("fullscreenchange", () => (document.fullscreenElement || document.body).append(raiz));
    let naoLidas = 0;

    function alternar(aberto) {
      painel.hidden = !aberto;
      abrir.setAttribute("aria-expanded", String(aberto));
      if (aberto) {
        naoLidas = 0;
        novas.hidden = true;
        lista.scrollTop = lista.scrollHeight;
        campo.focus();
      } else abrir.focus();
    }
    abrir.addEventListener("click", () => alternar(painel.hidden));
    raiz.querySelector(".chat-fechar").addEventListener("click", () => alternar(false));
    // the games listen on window: a space or an arrow typed here must not kick or dribble
    painel.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Escape") alternar(false);
    });
    raiz.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const texto = campo.value.trim();
      if (!texto) return;
      const status = await enviar(texto);
      if (status === 204) {
        campo.value = "";
        aviso.textContent = "";
      } else aviso.textContent = status === 429 ? "Calma: uma mensagem por segundo." : "Não foi. Tente de novo.";
    });

    function receber(d) {
      const li = document.createElement("li");
      const quem = document.createElement("b");
      quem.textContent = `${souEu(d.jogador) ? "Você" : d.apelido}${d.espectador ? " (arquibancada)" : ""}`;
      li.append(quem, `: ${d.texto}`);
      const noFim = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 40;
      lista.append(li);
      if (noFim) lista.scrollTop = lista.scrollHeight;
      if (painel.hidden && !souEu(d.jogador)) {
        naoLidas += 1;
        novas.textContent = naoLidas > 9 ? "9+" : String(naoLidas);
        novas.hidden = false;
      }
    }
    return {
      receber,
      mostrar(sim) {
        raiz.hidden = !sim;
      },
    };
  }
  globalThis.geralChat = criarChat;
})();
