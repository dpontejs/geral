// The stands of a 1x1 room (docs/features/espectador.md), the same in the Mano a Mano and the
// Garrincha: the spectator's screens and, for the players, who asks to watch and how many do.
import { esc, htmlQuadro, placaCodigo } from "./escolha.js";

/** The form to take a seat: a private room's link is enough; a public room asks the players. */
export const htmlAssistir = ({ publica, nota = "", modo, sala }) =>
  htmlQuadro({
    form: "mn-assistir",
    titulo: "Arquibancada",
    modo,
    placa: placaCodigo(sala),
    cabeca: "Assistir da arquibancada",
    corpo: `<p>${nota ? `${esc(nota)} ` : ""}${publica ? "Escolha um apelido e peça um lugar: um dos jogadores deixa." : "Escolha um apelido e sente atrás do gol."} Dá para falar no chat.</p>
      <label class="campo-f"><span>Seu apelido</span><input class="pr-apelido" id="mn-apelido" maxlength="16" minlength="2" required autocomplete="nickname" value="${esc(document.body.dataset.apelido ?? "")}" spellcheck="false" placeholder="Como a turma te chama"></label>
      <p class="pr-erro" role="alert" hidden></p>`,
    rodape: `<button class="sl-btn cheio" type="submit">${publica ? "Pedir para assistir" : "Assistir"}</button>`,
  });

/** Asked to watch a public room: waiting for one of the players. */
export const HTML_PEDIDO = htmlQuadro({
  papel: "status",
  titulo: "Pedido enviado",
  modo: "Arquibancada",
  cabeca: "Esperando a resposta",
  corpo: `<p>Você pediu para assistir. Quando um dos jogadores deixar, você senta na arquibancada.</p>
    <p class="pr-aguarde"><span class="lampadinha"></span><span class="lampadinha"></span><span class="lampadinha"></span> esperando a resposta</p>
    <p class="fine">Deixe esta página aberta.</p>`,
});

/** The stands between matches: the players pick teams, or wait for the second one. */
export const htmlEntrePartidas = (titulo, texto) => htmlQuadro({ papel: "status", titulo: "Arquibancada", modo: "Entre partidas", cabeca: titulo, corpo: `<p>${esc(texto)}</p>` });

/** The spectator's error, in words: the room's answer to `POST /assistir`. */
export function erroAssistir(dados) {
  const erro = dados?.erro;
  if (erro === "room is over") return "A partida já acabou.";
  if (erro === "nickname already in the room") return "Esse apelido já está na sala. Escolha outro.";
  if (erro === "nickname belongs to an account") return "Esse apelido é de quem tem conta. Escolha outro ou entre na sua.";
  if (erro === "nickname not allowed") return "Esse apelido não pode. Escolha outro.";
  if (erro === "nickname must have 2 to 16 characters") return "O apelido precisa ter de 2 a 16 letras.";
  return "Não deu para entrar. Tente de novo.";
}

/**
 * The players' side, under the stage: how many watch and, in a public room, who asks
 * ("Deixar" / "Não", `acao(tipo, dados)` answers). `mostrar(est)` on every `estado`; a
 * spectator sees only the count.
 */
export function criarCaixa(depoisDe, acao) {
  const caixa = document.createElement("div");
  caixa.className = "mn-arquibancada";
  depoisDe.after(caixa);
  caixa.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-resposta]");
    if (!b) return;
    b.disabled = true;
    await acao(b.dataset.resposta, { espectador: Number(b.dataset.esp) });
  });
  return {
    mostrar(est) {
      const lista = est?.espectadores || [];
      const vendo = lista.filter((e) => !e.pendente).length;
      const pedidos = est?.espectador ? [] : lista.filter((e) => e.pendente);
      const html =
        (vendo ? `<p class="fine">${vendo === 1 ? "1 pessoa" : `${vendo} pessoas`} na arquibancada</p>` : "") +
        pedidos
          .map(
            (e) => `<div class="mn-pedido" role="group" aria-label="Pedido para assistir"><p><b>${esc(e.apelido)}</b> quer assistir.</p>
        <div class="acoes"><button class="btn lamp-btn" type="button" data-esp="${e.id}" data-resposta="aceitar_espectador">Deixar</button><button class="btn secondary" type="button" data-esp="${e.id}" data-resposta="recusar_espectador">Não</button></div></div>`,
          )
          .join("");
      if (caixa.__html !== html) caixa.innerHTML = caixa.__html = html;
    },
  };
}
