# Ingressos: a moeda dos joguinhos

- **Data:** 2026-12-21
- **Status:** valores combinados com o dev no chat (21/12)
- **ADRs:** —

## Objetivo

Quem tem conta ganha ingressos por jogar qualquer jogo e vai usá-los para abrir caixas de uniformes e
craques. Ninguém compra ingresso: só se ganha jogando.

## Escolha

Livro-razão (*append-only ledger*): cada ganho ou gasto é uma linha, e o saldo é a soma. Uma coluna
de saldo seria mais simples, mas não explica de onde veio cada ingresso nem se conserta quando algo
sai errado. Guardar só os gastos e calcular os ganhos pelas partidas prenderia o passado: mudar um
valor mudaria o saldo de todos.

O pagamento é gravado na mesma transação da partida (`conta_partidas`): ou os dois ficam, ou nenhum,
e a mesma partida nunca paga duas vezes.

## Fora de escopo

- As caixas e a coleção estão em `loja.md`.
- Os ingressos por treino no Hachibu estão em `ingressos-hachibu.md`.

## Contratos

- Banco: `conta_ingressos(conta_id, motivo, ref, valor, dia, quando)`, única por
  `(conta_id, motivo, ref)`. Apagar a conta apaga as linhas.
- Valores: jogo do dia 2 por desafio e edição (cada edição sorteia o seu jogador), só
  para quem acerta (na Velha do dia, fecha três em linha), sem limite por dia (dono, 22/12). Errar
  ou desistir conta nos números e não paga; só vale o primeiro resultado. Desafio antigo é treino e não paga; Carreira e 7a0 3;
  partida online por jogo, participação + vitória (dono, 21/12, ~1,6 ingresso por minuto da duração
  mediana em produção): Mano a Mano e Jogo da velha 3 + 2, Garrincha 4 + 2, Prancheta 8 + 4,
  Figurinha 12 + 4; contra bot, um terço da participação (mínimo 1); título 10.
- Sem limite por dia em nenhum jogo (dono, 22/12: quem quiser jogar muito, pode).
- Treino no Hachibu: 15 por atividade, até 30 por data de treino (dono, 23/12; `ingressos-hachibu.md`).
- Boas-vindas: 50, uma vez por conta, para as que já existem (na subida do site) e as
  novas; quem ficou sem recebe ao entrar.
- O histórico herdado (`herdar-partidas`) não paga. Partida de sala que não pôde ser gravada (banco
  travado por mais de 1 s) também não: fica só no log.
- **Partida abandonada (dono, 21/12, opção C), no Mano a Mano, no Garrincha e no Figurinha:** conta nos números, mas quem abandona (sair, ou
  30 s sem a página no Mano e no Garrincha) não ganha nada. Quem fica contra pessoa ganha só a
  participação online (3, sem os 2 da vitória), e só se já houve lance (cobrança ou posse): W.O. na
  escolha do time não paga. W.O. contra o bot não paga. No Figurinha, quem saiu (`saiu` na súmula)
  não ganha os ingressos nem os do título, mesmo com o time vencendo (o título segue na vitrine). Sala que o servidor encerra no meio
  (`interrompida`) não paga ninguém. O campeão de torneio leva o título mesmo com fase por W.O.
  Ingressos pagos antes da regra ficam. A Prancheta segue a regra antiga (sala encerrada no meio
  paga), por decidir.
- Lenda e taça não pagam a mais: dá para forjar. O acerto do jogo do dia também dá (ver a resposta
  sem conta e responder com ela), mas é o que paga (dono, 22/12). Jogo solo conta até 60 por hora.
- Saldo no topo do site. `/conta` abre em **Minha sala**: vitrine, ingressos, o que ganhou hoje, os jogos do dia que faltam, números e últimos ganhos. `/conta/ajustes` fica com sair,
  apelido, senha e apagar. As duas abas vêm na mesma página, e trocar não recarrega.
- Aviso no fim da partida (dono, 21/12, opção C: consultar o recibo): `GET /api/conta/ganho?ref=<jogo>/<partida>`
  → o que a partida pagou (`valor`, `partida`, `titulo`), por quê quando foi zero (`motivo`:
  `errou`, `treino`, `nada` = abandono), e os números do dia; visitante recebe `{conta: false, vale}`.
  `ganho.js` desenha um ingresso de papel no fim de todo jogo que paga (dono, 22/12): antes da revanche,
  no resultado dos jogos do dia, na Carreira, no 7a0, no duelo da velha e nos torneios (cada partida e,
  para o campeão, o título), e sobe o saldo do topo só quando o ganho é novo.
- Mensagem de boas-vindas no início, em `/jogos` e em `/conta`, até a pessoa fechar: uma vez por
  conta (`conta_avisos`), em qualquer aparelho. Não aparece na sala pública.

## Critérios de aceite (como testes)

- [x] `test_valores_de_cada_jogo`
- [x] `test_jogos_do_dia_pagam_cada_edicao_sem_limite`, `test_desistir_conta_mas_nao_paga`,
  `test_so_o_primeiro_resultado_paga`, `test_velha_do_dia_sem_linha_nao_paga`
- [x] `test_cada_jogo_paga_pelo_tempo_que_leva`
- [x] `test_recibo_explica_o_zero`, `test_recibo_da_partida_para_o_aviso_do_fim`, `test_ganho_js.py`
  (com `test_todo_jogo_que_paga_mostra_o_aviso`), `test_recibos_do_torneio_de_cada_um`
- [x] `test_mesma_partida_paga_uma_vez`
- [x] `test_partidas_e_titulos_sem_limite_por_dia`
- [x] `test_boas_vindas_uma_vez_para_quem_ja_tem_e_para_quem_cria`
- [x] `test_historico_herdado_nao_paga`
- [x] `test_saldo_so_aparece_para_a_dona`
- [x] `test_partida_abandonada_paga_so_quem_ficou_e_so_a_participacao`
- [x] `test_quem_sai_do_figurinha_nao_ganha_nem_o_titulo`
- [x] `test_fechar_a_pagina_contra_o_bot_nao_paga_ingresso` (test_web_mano)
