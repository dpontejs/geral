# Partidas e títulos ligados à conta

- **Data:** 2026-12-21
- **Status:** desenho aprovado pelo dev no chat (21/12)
- **ADRs:** `docs/adr/0002-login-com-email-e-senha.md`

## Objetivo

Cada partida de quem está conectado conta para a conta, e não para o apelido digitado. O perfil
mostra os números, e o ranking mostra o apelido atual. É a base da sala de troféus e das moedas.

## Escolha

Tabela única de participações (*read model*): uma linha por conta e partida, gravada quando a súmula
é gravada. Pelo apelido na hora de mostrar, o histórico se perderia ao trocar de apelido e qualquer
visitante somaria para outro; dentro de cada súmula, cada jogo guardaria de um jeito, e os jogos do
dia não têm súmula.

## Fora de escopo

- Ingressos (a moeda) e conquistas. O jogo da velha a dois no mesmo aparelho, que não tem dois donos.

## Contratos

- Banco: `conta_partidas(conta_id, jogo, partida, lugar, quando, venceu, online, titulo, torneio)`,
  chave `(jogo, partida, conta_id)`: repetir a gravação não soma de novo. Apagar a conta apaga as
  linhas; as súmulas ficam, com o apelido da época.
- Vale quem estava conectado ao criar a sala ou entrar nela.
- **Online**: duas pessoas ou mais. A mesma conta em dois lugares é uma pessoa só.
- **Título**: torneio (que só começa com 3 pessoas) ou sala do Figurinha online. Contra bot não há
  vitória nem título: aparece à parte, como partida jogada.
- Figurinha: quem saiu da sala antes de a partida começar não jogou.
- Prancheta: vence quem fez mais pontos sozinho no topo; empate não é vitória. Se os outros foram expulsos,
  conta como partida, sem vitória.
- **Solo** (`online = 0`, fora de vitórias, títulos e ranking): jogos do dia, Carreira e 7a0, com o
  próprio nome do feito: acerto, vitória na velha (três em linha), lenda (nota 85 ou mais), taça.
- Jogo do dia: só o desafio de hoje, um resultado por conta e desafio, o primeiro. Os antigos são
  treino; o de ontem vale até as 3 h. Carreira e campanha do 7a0: uma por sorteio (as sementes), da
  primeira conta que terminar; trocar nome, camisa ou respostas não faz outra.
- Jogo da velha por link: partida online. A conta de cada lado fica em `velha_partidas`
  (`x_conta`, `o_conta`); conta quando alguém vê o duelo terminado, com a hora em que
  acabou. Sem nenhuma casa tomada, ou com a mesma conta dos dois lados, não conta.
- **Para os ingressos:** acerto de jogo do dia não prova nada (a resposta aparece para quem desistir
  em outra aba), nem lenda ou taça (a semente vem do navegador). Desde 22/12 o jogo do dia paga só o acerto, sem
  teto, por decisão do dono (`ingressos.md`).
- Histórico: `geral herdar-partidas <conta> <apelido antigo>... [--gravar]`. Sem `--gravar`, só
  mostra. Apelido de outro nome vale até a conta ser criada; o da própria conta, sempre
  (rodar antes de a pessoa trocar de apelido). Todos os apelidos antigos vão num comando só.

## Critérios de aceite (como testes)

- [x] `test_partida_conta_para_quem_estava_conectado`, nas salas e nos torneios
- [x] `test_contra_bot_nao_e_vitoria_nem_titulo`
- [x] `test_mesma_conta_nos_dois_lados_nao_e_online`
- [x] `test_registrar_duas_vezes_soma_uma`
- [x] `test_herdar_so_ate_a_conta_ser_criada`
- [x] `test_ranking_mostra_o_apelido_atual`
- [x] `test_apagar_a_conta_apaga_os_numeros`

## Verificação ponta a ponta

Partida contra bot e partida entre dois navegadores no servidor local, conferindo `/conta`. Em
produção: `herdar-partidas` sem `--gravar`, comparar com a contagem de 21/12, cópia do banco, gravar.
