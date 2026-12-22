# Loja: caixas de uniformes históricos

- **Data:** 2026-12-21
- **Status:** tela e regras aprovadas pelo dev em 21/12 (maquete)
- **ADRs:** —

## Objetivo

Quem tem conta troca ingressos por caixas que trazem um dos 63 uniformes históricos e junta a
coleção. Ninguém compra ingresso: só se ganha jogando.

## Escolha

O sorteio é do servidor e fica gravado na mesma transação que cobra a caixa: ou tudo acontece, ou
nada. A página só mostra a animação de um resultado já decidido. Cada abertura leva um `pedido`
(*idempotency key*): se a resposta se perder no caminho, repetir devolve a mesma peça sem cobrar de
novo. A contagem da garantia não é uma coluna: sai das caixas gravadas.

## Regras

- **Caixa geral**, 3 ingressos: qualquer clube. **Caixa do clube**, 6: só as peças dele.
- A medida dos preços (dono, 22/12): quem joga pouco, uns 20 ingressos por dia, completa os uniformes de
  um clube em 3 a 5 dias (em média, 89 ingressos).
- 65% comum, 27% rara, 8% lendária; dentro da raridade, as que podem sair têm a mesma chance.
- Depois de 10 caixas seguidas sem lendária, a próxima traz uma. As duas caixas contam juntas.
- **Proteção contra repetida** (*duplicate protection*; dono, 22/12): sorteada a raridade, sai uma peça
  que a pessoa não tem. Só repete a raridade já completa na caixa, e aí devolve 1, 2 ou 3 ingressos
  (na do clube, o dobro): nunca mais do que a caixa custou.
- Quem tem todas as peças de um clube não abre mais a caixa dele (nem a geral, com as 63).
- Devolução não conta como ganho do dia.

## Contratos

- `GET /loja`: no menu, para todos. Visitante vê a loja trancada e o convite para criar conta; o
  catálogo não vai na página dele.
- `POST /loja/abrir` `{caixa: "geral" | "<clube>", pedido}` →
  `{peca, repetida, volta, saldo, seca}`. 401 sem conta, 409 com `detail` (ingressos ou coleção).
- Catálogo em `web/uniformes.json`: `id` (o mesmo de `uniformes-historicos.js`), `clube`, `nome`,
  `ano`, `raridade`, `historia`.
- Banco: `conta_caixas(conta_id, pedido, caixa, peca, repetida, quando)`, única por
  `(conta_id, pedido)`. A coleção são as peças distintas dali. No livro-razão, motivos `caixa` e
  `repetida`. Apagar a conta apaga as linhas.
- Fotos em `static/geral/uniformes/`: `<id>.webp` (a camisa) e `<id>-giro.webp` (o boneco em 12
  quadros), feitas por `scripts/fotos_uniformes.py`. Desenho de peça mudou: refazer a foto dela.

## Fora de escopo

- Vestir a peça nos jogos (card 174). Os ídolos têm caixa própria: `idolos.md`.

## Critérios de aceite (como testes)

- [x] `test_catalogo_e_o_mesmo_do_boneco_e_tem_foto`
- [x] `test_caixa_cobra_e_guarda_a_peca`
- [x] `test_repetida_devolve_pela_raridade_e_em_dobro_na_do_clube`
- [x] `test_repetida_so_com_a_raridade_completa`
- [x] `test_um_clube_cabe_na_semana_de_quem_joga_pouco`
- [x] `test_mesmo_pedido_nao_cobra_de_novo`
- [x] `test_abrir_ao_mesmo_tempo_nao_gasta_o_que_nao_tem`
- [x] `test_lendaria_garantida_depois_de_dez`
- [x] `test_chances`
- [x] `test_visitante_ve_a_loja_trancada`
