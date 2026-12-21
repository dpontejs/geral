# Sala de troféus

- **Data:** 2026-12-21
- **Status:** desenho aprovado pelo dev no chat (21/12), direção "vitrine"
- **ADRs:** —

## Objetivo

Cada jogador com conta tem uma página pública que mostra os títulos como objetos numa vitrine. É
bonita de ver e de mandar para os amigos, e o lugar das skins e dos craques no futuro.

## Escolha

Vitrine com uma prateleira por jogo e uma peça por título. O placar de lâmpadas aguentaria qualquer
quantidade, mas parecia uma tabela; as flâmulas ocupavam uma tela e meia com 11 títulos.

## Fora de escopo

- Conquistas (sequências, marcas), skins, foto de perfil. Jogos que ainda não contam para a conta.

## Contratos

- `GET /jogador/{apelido}`: pública, sem indexar. Outra grafia do mesmo apelido redireciona para a
  atual; sem conta, 404. Nunca mostra e-mail nem partidas contra bot.
- Prateleiras dos jogos que dão título (Figurinha, Garrincha, Mano a Mano), sempre as três. Vazia:
  a peça apagada e um convite para jogar. Mais de 12: as 12 mais recentes e "+ N".
- Cada peça leva à súmula da conquista e traz a data (horário de Brasília).
- Entradas: o nome no ranking de campeões (só de quem tem conta) e um botão em `/conta`.
- Peças: `static/geral/trofeus/<jogo>.png`, desenhadas por `scripts/trofeus_pixel.py`.

## Critérios de aceite (como testes)

- [x] `test_sala_de_trofeus_mostra_cada_titulo_com_a_sumula`
- [x] `test_sala_vazia_convida_a_jogar`
- [x] `test_muitos_titulos_mostram_os_recentes_e_o_resto_em_numero`
- [x] `test_sala_publica_nao_mostra_email_nem_bots`
- [x] `test_grafia_do_apelido_leva_a_pagina_certa`
- [x] `test_ranking_leva_a_sala_de_quem_tem_conta`
