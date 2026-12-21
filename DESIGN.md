---
name: Geral
description: Todas as torcidas numa Geral só — gramado, ingresso de papel e placar de lâmpadas.
colors:
  turf: "#0E3320"
  pitch: "#1F7A3D"
  pitch-stripe: "#248A46"
  wash: "#D3E2C6"
  paper: "#EFE4CC"
  paper-2: "#E6D8BA"
  ticket: "#E3B23C"
  lamp: "#FFC21A"
  board: "#0B0B0A"
  lamp-off: "#1D1C18"
  ink: "#14231A"
  ink-soft: "#3F3C36"
  concrete-lt: "#B9B5AC"
  on-pitch: "#F1F5EC"
  on-board: "#D9D4C8"
  on-turf: "#C9D6C2"
  vermelho: "#B23A2A"
  hit-green: "#2F7D3A"
typography:
  brand:
    fontFamily: "Big Shoulders Stencil Display, Big Shoulders Display, Impact, sans-serif"
    fontSize: "38px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "0.04em"
  display:
    fontFamily: "Big Shoulders Display, Arial Narrow, Impact, sans-serif"
    fontSize: "clamp(52px, 9vw, 124px)"
    fontWeight: 900
    lineHeight: 0.92
  headline:
    fontFamily: "Big Shoulders Display, Arial Narrow, Impact, sans-serif"
    fontSize: "clamp(40px, 5vw, 64px)"
    fontWeight: 900
    lineHeight: 0.92
  title:
    fontFamily: "Big Shoulders Display, Arial Narrow, Impact, sans-serif"
    fontSize: "32px"
    fontWeight: 900
    lineHeight: 0.92
  label:
    fontFamily: "Big Shoulders Display, Arial Narrow, Impact, sans-serif"
    fontSize: "17px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "0.06em"
  body:
    fontFamily: "Barlow, Helvetica Neue, Arial, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.5
  lamp:
    fontFamily: "Doto, ui-monospace, monospace"
    fontWeight: 900
    lineHeight: 1
    letterSpacing: "0.1em"
rounded:
  none: "0"
  lamp-cell: "2px"
  round: "50%"
spacing:
  xs: "6px"
  sm: "10px"
  md: "14px"
  lg: "22px"
  xl: "36px"
  section: "52px"
components:
  button-primary:
    backgroundColor: "{colors.turf}"
    textColor: "{colors.paper}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "15px 26px"
    height: "52px"
  button-primary-hover:
    backgroundColor: "{colors.board}"
    textColor: "{colors.lamp}"
  button-ticket:
    backgroundColor: "{colors.ticket}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
  input-text:
    backgroundColor: "#FFFFFF"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "12px"
  card-paper:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "18px"
  board-panel:
    backgroundColor: "{colors.board}"
    textColor: "{colors.lamp}"
    rounded: "{rounded.none}"
---

# Design System: Geral

## Overview

**Creative North Star: "A Geral do Maracanã"**

O site é o setor popular do Maracanã antigo visto de dentro: o gramado colado na grade, o
ingresso de papel na mão e o placar eletrônico de lâmpadas amarelas lá no alto. Três materiais,
cada um com papel fixo. O gramado (faixas de corte e linhas de cal) é o chão e a moldura; o
papel é onde se lê e se preenche; o placar de lâmpadas é reservado ao que é "de estádio": o
topo do hub, os joguinhos e os placares.

A estética é gráfica e chapada, de cartaz e ingresso impresso: cantos retos, bordas grossas de
tinta, sombras deslocadas sem desfoque, letras condensadas em caixa alta. Nada de vidro,
gradiente decorativo ou cartão arredondado de SaaS. Tema único, claro.

Nas páginas de um time, as cores do clube tomam o lugar do gramado (header, footer, faixas do
topo e molduras do placar), calculadas em `web/palette.py` com checagem de contraste. Papel,
ingresso e lâmpadas continuam iguais, então a página segue sendo a Geral.

**Key Characteristics:**
- Três materiais com papéis fixos: gramado (chão), papel (leitura), placar (estádio).
- Tipografia condensada e pesada em caixa alta para tudo que é título ou rótulo.
- Cantos retos e bordas de 3 px de tinta; sombra só deslocada e dura.
- Cor de clube só no gramado e na moldura, nunca no painel de lâmpadas.

## Colors

Paleta de estádio: verdes de gramado, creme de papel, amarelo de ingresso e de lâmpada sobre
preto de painel.

### Primary
- **Gramado Escuro** (turf): header, footer, molduras do placar e botão principal. Nas páginas
  de time, vira o tom escuro do clube.
- **Gramado Cortado** (pitch, pitch-stripe): as faixas de corte do topo das páginas, com o
  círculo e as linhas de cal em branco.

### Secondary
- **Amarelo Ingresso** (ticket): o canhoto do ingresso, o botão de inscrição, o anel de foco.
- **Lâmpada Acesa** (lamp): texto e números do placar, item ativo da navegação, hover sobre o
  preto.

### Neutral
- **Papel de Ingresso** (paper, paper-2): fundo de toda superfície de leitura (cartões,
  ingresso, folhas de mensagem).
- **Campo Lavado** (wash): o meio da página, longe da arquibancada.
- **Tinta** (ink) e **Tinta Gasta** (ink-soft): texto e bordas; ink-soft para apoio.
- **Painel** (board) e **Lâmpada Apagada** (lamp-off): o fundo pontilhado do placar.
- **Concreto** (concrete-lt): estados neutros nos jogos ("longe").
- **Cal** (on-pitch): texto claro sobre o gramado, com halo escuro (`--on-grass`). Texto
  pequeno não fica direto sobre as faixas: vai numa caixa de papel (o contraste não passa).
- **Lâmpada Fria** (on-board): texto corrido dentro do painel, abaixo das lâmpadas.
- **Grama Seca** (on-turf): letras miúdas sobre o turf (rodapé).
- **Cartão Vermelho** (vermelho): o lado ruim nos jogos (arriscada, deu errado, cartão,
  traidor). Nunca no painel de lâmpadas nem como cor de destaque.

### Named Rules
**The One-Colour Board Rule.** O placar antigo era de uma cor só: o painel de lâmpadas é
sempre amarelo sobre preto. Cor de clube nunca entra no painel.

**The Club-in-the-Grass Rule.** Cor de clube só substitui o gramado (turf, pitch, wash) via
`club_palette`; papel, ingresso e lâmpada não mudam por time.

## Typography

**Display Font:** Big Shoulders Display (com Arial Narrow, Impact)
**Brand Font:** Big Shoulders Stencil Display, só na marca "Geral" e no número de série do
ingresso
**Body Font:** Barlow (com Helvetica Neue, Arial)
**Lamp Font:** Doto, só dentro do placar de lâmpadas

**Character:** Letreiro de estádio condensado e pesado contra um texto corrido humanista e
neutro. A Doto simula as lâmpadas do placar e não aparece fora dele.

### Hierarchy
- **Display** (900, clamp(52px, 9vw, 124px), 0.92): H1 do hub e dos jogos, branco com sombra
  dura de 5 px em turf sobre o gramado.
- **Headline** (900, clamp(40px, 5vw, 64px), 0.92): títulos de seção.
- **Title** (900, 32–40px, 0.92): títulos de cartão e do ingresso.
- **Label** (800, 15–20px, 0.04–0.08em, caixa alta): navegação, links de ação ("Ler →"),
  tags, cabeçalhos de tabela.
- **Body** (400–600, 17px, 1.5): texto corrido; apoio a 14–16px.

### Named Rules
**The Caps-Only-Condensed Rule.** Caixa alta só com a Big Shoulders. Barlow fica em caixa
normal (exceto rótulos curtíssimos de 13–14 px com tracking).

## Layout

Container único de até 1180 px com respiro lateral de 16 px que respeita a safe area. As
páginas são faixas de largura total empilhadas: header (turf), topo de gramado (`.wall`),
campo lavado com blocos de papel, faixa escura "por que Geral", footer (turf). Grades de
cartões com `auto-fit, minmax(220–240px, 1fr)`. Quebras em 900 px (placar vira coluna) e
640 px (ingresso empilha, escolha de times em duas colunas). Os jogos usam `.stage`, dimensionado
pela altura da tela para o jogo inteiro caber de uma vez; o Mano a Mano é 16:9, com aviso de
"gire o celular" no retrato.

## Elevation & Depth

Plano por padrão. Profundidade vem de bordas grossas e de sombra dura deslocada, como papel
colado em cima de papel; nada de sombra difusa.

### Shadow Vocabulary
- **Sombra de cartaz** (`--cartaz`, `6px 6px 0 rgba(0,0,0,.35)`): placar, moldura do jogo,
  quadro da edição e folhas de papel. Uma opacidade só.
- **Sombra de botão do HUD** (`box-shadow: 4px 4px 0 rgba(0,0,0,.45)`): botões sobre a cena 3D.
- **Sombra de letreiro** (`text-shadow: 5px 5px 0 var(--turf)`): títulos brancos no gramado.
- **Brilho de lâmpada** (`text-shadow: 0 0 6px rgba(255,194,26,.55), 0 0 18px rgba(255,170,0,.25)`):
  só no texto do placar.

### Named Rules
**The Glow-Only-On-Lamps Rule.** Brilho existe só onde há lâmpada acesa. Fora do placar, nada
brilha: o item ativo do menu acende (cor e sublinhado), não brilha.

## Shapes

Cantos retos em tudo (0). Círculos só onde o objeto é redondo de verdade: círculo central e
meia-lua do gramado, bolinhas de cor de time, lâmpadas. Bordas de 3 px em tinta para papel e
campos; 8–10 px em turf para molduras de placar; tracejado de 3 px para o picote do ingresso.

## Components

### Buttons
- **Shape:** retos (0), altura mínima 46–52 px.
- **Primary:** turf com texto paper, Big Shoulders 900 em caixa alta, 15×26 px.
- **Hover / Focus:** vira painel (preto com texto lâmpada); foco é anel de 3 px em ticket com
  2 px de afastamento.
- **Ingresso:** fundo ticket com texto ink, para a ação principal de inscrição e de edição.
- **Secondary:** transparente com borda de 3 px em ink; hover inverte.

### Chips (escolha de time)
- **Style:** papel com borda de 3 px em ink, escudo de 32 px, nome em Big Shoulders.
- **State:** marcado ganha a cor do clube no fundo e na borda, texto branco.

### Quadro das telas antes da partida (Mano a Mano, Garrincha e Figurinha)
- **Uma diagramação só** (dev, 21/12): escolha do time, nova sala, entrar, espera, pedido, aviso e
  uniforme usam o mesmo quadro, na largura toda. Tela nova dessas sai de `htmlQuadro` (`escolha.js`),
  nunca de um cartão solto.
- **De cima para baixo:** faixa de lâmpadas (título, jogo, passo); placar à esquerda com o time ou o
  código da sala; folha de papel com cabeçalho à direita; rodapé com o caminho de volta à esquerda e
  a ação principal, amarela, à direita. No celular, o placar sobe e vira uma faixa.
- **Uma altura só** (dev, 21/12): a da tela mais alta, o uniforme: 924 px no computador e 1080 px no celular (`--sl-altura` em
  `selecao.css`), em todas essas telas e em qualquer opção marcada. A sobra vai para o papel; os
  botões ficam no pé. Tela nova tem de caber nessa altura: medir com o roteiro de navegador.

### Seleção de times (Mano a Mano e Garrincha)
- **Style:** folha de papel com faixa de lâmpadas; o confronto é um placar; cartões de papel do
  mesmo tamanho com o escudo real. Amarelo é "meu" (cursor, cartão aceso); o outro é tracejado.
- **16-bit:** exceção pedida pelo dev, só em `selecao.css`: bordas e sombras em degrau de 3 px,
  seta de pixel, rótulos curtos (1P/2P, OK, estados) em Doto fora do painel, animações só com
  `steps()` e nenhuma com `prefers-reduced-motion`.
- **Escudos:** os 16-bit (48×48) de `static/geral/escudos-16bit/`, em múltiplo inteiro de 24 px e
  `image-rendering: pixelated`, sem placa atrás (o contorno claro vem no próprio PNG).

### Cards / Containers
- **Corner Style:** reto.
- **Background:** paper.
- **Border:** 3 px ink, ou filete superior de 10 px na cor do time (cartão de torcida).
- **Internal Padding:** 16–20 px.

### Inputs / Fields
- **Style:** fundo branco, borda 3 px ink, cantos retos, Barlow 17 px.
- **Focus:** anel ticket do sistema.
- **Error:** faixa ink com texto paper.

### Navigation
- Big Shoulders 800, 17 px, caixa alta, sobre turf. Ativo: texto lâmpada com sublinhado
  interno de 4 px. "Inscreva-se" é um botão ingresso.

### Placar de Lâmpadas
Painel preto com grade de pontos (lâmpadas apagadas em 7 px) e texto em Doto amarelo com
brilho. Usado no topo do hub (ranking de torcidas e relógio), nos cartões de joguinho e no HUD
dos jogos.

### Ingresso
Papel com canhoto amarelo picotado (tracejado), número de série em stencil e corpo com o
formulário. É a peça de inscrição do hub.

## Do's and Don'ts

### Do:
- **Do** usar os três materiais nos papéis certos: gramado para chão e moldura, papel para
  ler, placar para estádio.
- **Do** manter cantos retos, bordas de 3 px em ink e sombras duras deslocadas.
- **Do** passar cor de time só por `club_palette` (turf, pitch, pitch-2, wash).
- **Do** usar o anel de foco ticket de 3 px em todo elemento interativo.

### Don't:
- **Don't** pôr cor de clube no painel de lâmpadas.
- **Don't** usar Doto ou brilho fora do placar.
- **Don't** arredondar cartões ou botões, nem usar sombra difusa, vidro ou gradiente decorativo.
- **Don't** aplicar CSS moderno nos templates de e-mail (`render/templates/`,
  `web/templates/email/`).
