# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Torcedor de futebol brasileiro, quase sempre no celular, que chega pelo link da newsletter do
próprio time (Almirante News, Porco News, Urubu News...). Abre para ver as notícias do time, a
classificação e o próximo jogo, e às vezes fica para jogar um joguinho. Não é usuário de
"produto": é torcedor matando tempo antes ou depois do jogo.

## Product Purpose

A Geral é um hub de newsletters de futebol, uma por torcida, mais a "edição geral" do futebol
brasileiro. Cada edição junta notícias resumidas por IA, estatísticas, próximo jogo e tabela.
Em volta dela, joguinhos para jogar sozinho ou com outra torcida. Sucesso é o torcedor abrir,
achar o que veio buscar em segundos e voltar no próximo jogo.

## Positioning

O nome vem do setor popular do Maracanã antigo, onde toda torcida se misturava: um hub só para
todas as torcidas, cada uma com sua newsletter e identidade, dentro da mesma arquibancada.
Projeto feito por diversão, sem ligação oficial com nenhum clube.

## Operating Context

- Entrada principal: link da newsletter, aberto no navegador do celular (muitas vezes dentro do
  app de e-mail).
- Dois modos de uso no site:
  - **Ler** (hub `/`, página do time `/t/<time>`, Central `/central`, bolão): notícias,
    classificação, próximo jogo. Escanear rápido, numa mão.
  - **Jogar** (`/jogos/*`: Mano a Mano, Prancheta, 7a0, pênalti, Carreira, jogo da velha,
    Craque do Dia, Onde Jogou, Quem É): uma experiência. Os jogos 3D desenham em canvas
    three.js; o que se avalia ali são menus, HUD e as telas em volta, não a cena.
- A página do time mostra a edição dentro de um iframe (HTML de e-mail) com a moldura do site.

## Capabilities and Constraints

- Stack: FastAPI + Jinja2 (`src/geral/web/templates/*.html.j2`), CSS próprio (`base.html.j2` e
  `src/geral/static/geral/*.css`), JS sem framework, three.js vendorizado. Sem build de front.
- **HTML de e-mail:** `src/geral/render/templates/` e `src/geral/web/templates/email/` são HTML
  de e-mail: só tabelas e CSS inline (premailer), sem CSS moderno. Ficam fora do detector
  (`.impeccable/config.json`) e de qualquer refino de UI do site.
- **`src/geral/static/vendor/` não se mexe.**
- Páginas de um time trocam o gramado pelas cores do clube (`web/palette.py`); o hub mantém o
  gramado verde.
- Conteúdo, rótulos e textos em pt-BR; código e logs em inglês.

## Brand Commitments

- Nome "Geral" e a referência ao Maracanã antigo; o geraldino com o radinho de pilha é a marca
  (`static/geral/icon-512.png`, `og-image.png`).
- Tom: arquibancada, bem-humorado, de torcedor para torcedor. Nunca institucional.
- Cada time tem sua newsletter com identidade própria dentro do mesmo hub.
- Direção atual: **refinar, não refazer**. A identidade visual existente fica.
- Não imitar marca, escudo oficial ou comunicação de clube como se fosse oficial.

## Evidence on Hand

- Logos e imagens de compartilhamento por time em `src/geral/static/<time>/`.
- Ilustrações dos joguinhos em `src/geral/static/geral/jogos-*.png`.
- Não existem depoimentos, números de assinantes públicos ou parcerias: não inventar.

## Product Principles

1. **Ler no celular, jogar nos dois.** O torcedor chega pelo e-mail no celular, então as páginas
   de ler são celular primeiro. Os jogos com amigos (Prancheta, Mano a Mano, duelo da velha) rolam
   muito no computador: neles o desktop pesa tanto quanto o celular.
2. **Ler é rápido, jogar é imersivo.** Páginas de ler priorizam hierarquia e escaneabilidade;
   jogos podem ser expressivos, mas o HUD tem que ser legível e tocável.
3. **Toda torcida cabe.** Nenhum time é o "padrão"; o hub é de todos e cada time se reconhece
   na sua página.
4. **Brincadeira séria.** Humor no texto, cuidado no acabamento.

## Accessibility & Inclusion

Meta: **WCAG 2.2 AA** (contraste 4.5:1 em texto, foco visível, alvos de toque de pelo menos
24 px, respeito a `prefers-reduced-motion`). Vale para as páginas de ler e para menus e HUD dos
jogos; a cena 3D em si fica fora.
