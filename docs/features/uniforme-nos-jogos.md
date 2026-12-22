# Vestir a camisa nos jogos

- **Data:** 2026-12-21
- **Status:** em revisão pelo dev
- **ADRs:** —

## Objetivo

Jogar com os uniformes históricos ganhos na loja. O adversário e a arquibancada veem a camisa.

## Regras

- Titular e reserva são de todos. Uma peça histórica, só de quem a tem, e só com o clube dela.
- A faixa mostra só o que a pessoa tem (dev, 21/12). Sem nenhuma do clube, e para o visitante, um
  cartão leva à loja.
- **Mano a Mano e Garrincha:** na etapa de uniforme da sala. Mesmo clube e mesma camisa dos dois
  lados não entra. Contra o bot, a pessoa escolhe também a camisa dele: titular, reserva ou uma
  da própria coleção, do clube do bot.
- **Figurinha:** no formulário, junto do time. Se os dois lados vestirem o mesmo, o visitante troca.
- A faixa é um carrossel: só camisas inteiras à vista, com setas discretas ao lado quando não cabem
  todas (dev, 21/12); ◄ ► no teclado troca de camisa, e no celular dá para arrastar.
- A última camisa usada com cada clube volta escolhida na próxima sala (neste navegador).
- Goleiro continua com a camisa de goleiro. Os torneios seguem com a titular.

## Contratos

- `GET /api/colecao` → `{conta, pecas, idolos}` (os ídolos: `idolos.md`): as peças de quem está na conta; visitante, nenhuma.
- Ação `uniforme` das salas: `casa`, `fora` ou o id de uma peça. 422 se não for do clube ou da
  coleção (`Hub.colecao`, lida do banco pela sessão); 409 se o outro já veste.
- `estado.selecao.lados[i].peca` = `{nome, ano}` da histórica, para quem não tem o catálogo.
- Fotos `static/geral/uniformes/<clube>-casa.webp` e `-fora.webp`; mudou o uniforme atual, refazer
  com `scripts/fotos_uniformes.py <clube>`.
