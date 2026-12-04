# Figurinha, fatia 4a (telas sem 3D): plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Jogar o Figurinha no navegador de ponta a ponta (criar sala, esperar, loja, resultado da
rodada, fim e revanche) com as telas aprovadas nos mockups de 04/12 (carta "A · álbum antigo"); os
lances em 3D são a fatia 4b, aqui o resultado mostra a narração e a linha do tempo dos lances.

**Architecture:** Igual ao Garrincha: a página (`figurinha.html.j2`) só dá o esqueleto; `figurinha.js`
desenha cada tela a partir do `estado` que o servidor manda pelo SSE (a tela é função do estado), e
age pela API da fatia 3. Funções puras de apresentação (carta em HTML, narração de um lance, selos de
entrosamento) ficam em `figurinha-ui.js`, testadas com node como `faixa-do-chute.js`. O retrato da
carta é o boneco 3D (`retrato-3d.js`, o `retrato.js` dos mockups), feito uma vez por carta e guardado.

**Tech Stack:** Jinja2, JS módulos, CSS; pytest + node; Playwright só para as fotos.
**Spec:** `docs/features/figurinha.md`; mockups aprovados em `~/geral-figurinha-fotos/mockup/` (1-cartas, 2/3-loja, 4/5-resultado).

## Global Constraints

- Commits `tipo: descrição` sem escopo, uma linha, sem trailer; um por task; nada de push/PR (dev: PR só no fim).
- Textos de tela em pt-BR; paleta e fontes do DESIGN.md; nada de caixa creme direto no gramado (a carta é componente, vale).
- Escalar por **toque-toque** (toca a carta, toca a vaga), que funciona no celular e no teclado; arrastar fica para depois.
- Toda rota HTML nova é fotografada (computador e 390 px) e mostrada ao dev antes de seguir.
- Flag `FIGURINHA` continua `False`; a entrada na lista de jogos é a fatia 5.

## Review Focus

- Recarregar a página no meio da loja volta à mesma tela com a mesma mesa (token no localStorage, como o Garrincha) → Task 2.
- Carta sem retrato (WebGL indisponível) mostra a carta sem foto em vez de quebrar a tela → Task 2.
- Toque numa vaga com outra carta selecionada troca as duas; tocar fora cancela → Task 2.
- Fase muda no meio de uma ação (a loja fechou): o 409 vira aviso curto, não erro na tela → Task 2.
- Nome longo (Rafael Forster, Gustavo Gómez) não estoura a carta (reticências) → Task 1.

---

### Task 1: Apresentação pura (`static/geral/figurinha-ui.js`)

**Produces:** `cartaHtml(carta, {estrelas = 1, foto = null, funde = ""}) -> string` (a carta A, com `esc()` em todo texto);
`narracao(lance, nomes: [string, string], cartas) -> string` ("Zico, 37': de falta, no canto." / "Defesa de Marcos" / "Na trave");
`selos(time: (Escalado|null)[], cartas) -> {texto, aceso}[]` (clubes com 3+ e lendas n/3, a mesma regra de `forca_do_time.entrosados`);
`fundeCom(mesa, id) -> "" | "2/3 → ★2" | "2/3 → ★3"`.

- [ ] **Step 1:** `tests/test_figurinha_ui_js.py` (node, como `test_mano_faixa_js.py`): `test_carta_escapa_o_nome`, `test_carta_lenda_tem_tarja`,
  `test_narracao_de_gol_com_habilidade`, `test_narracao_de_defesa_e_trave`, `test_selos_batem_com_o_entrosamento_do_python` (mesmos times nos dois),
  `test_funde_com_duas_iguais`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: cartas e narração do Figurinha para as telas`.

### Task 2: Páginas, cliente e CSS

**Files:** `web/figurinha_paginas.py` (`paginas_figurinha(hub, render)`: `/jogos/figurinha`, `/jogos/figurinha/entrar`, `/jogos/figurinha/s/{id}` viva → jogo, encerrada → súmula, senão "sala fechou"; `REGRAS`),
`templates/figurinha.html.j2` (import map de tudo que `figurinha.js` importa), `templates/figurinha_sumula.html.j2` (colocação, campeão, placar de cada rodada),
`static/geral/figurinha.js`, `static/geral/figurinha.css`, `static/geral/retrato-3d.js`; ligação no `web/app.py` atrás da flag.

Telas (a partir de `est.fase`): **criar** (apelido; online ou contra 3 bots com nível fácil/difícil; pública ou privada), **espera**
(link e código, quem entrou, "Começar" só do anfitrião com 2+), **loja** (mockup 2/3: placar de lâmpadas com rodada, moedas, vidas e relógio;
pacotinho com "Comprar · 3" e o selo de fusão; campo com goleiro na área e banco; vender; novo pacotinho; pronto; a sala e o chat),
**partida** (mockup 4/5 sem o 3D: placar do seu jogo, os lances um a um na linha do tempo com a narração e a carta do autor, a rodada e as vidas com −1),
**fim** (campeão, colocação, link da súmula, "Revanche" do anfitrião). Eliminado vê tudo e conversa, sem botões da loja.

- [ ] **Step 1:** `tests/test_web_figurinha_paginas.py` (molde de `test_web_garrincha_paginas.py`): `test_pagina_criar`, `test_sala_viva_abre_o_jogo`,
  `test_sala_encerrada_mostra_a_sumula`, `test_sala_inexistente_fechou`, `test_cena_importada_com_a_versao_dos_arquivos`, `test_flag_desligada_404`.
- [ ] **Steps 2–4:** falha, implementa, passa.
- [ ] **Step 5:** fotos com o servidor local (Playwright, sala contra bots criada pela página): criar, loja, partida e fim, a 1280 e a 390 px; mostrar ao dev.
- [ ] **Step 6:** commit `feat: telas do Figurinha jogáveis no navegador atrás da flag`.

Ao fim: rebase sobre `origin/main`, suíte inteira, revisão da branch em contexto limpo.
