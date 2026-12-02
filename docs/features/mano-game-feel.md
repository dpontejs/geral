# Game feel e direção de arte do Mano a Mano (e do Garrincha)

- **Data:** 2026-12-02
- **Status:** proposta
- **ADRs:** —

## Objetivo

Hoje toda cobrança tem a mesma animação, robotizada: o batedor corre, **para ~370 ms** ao lado da
bola e só então chuta; o goleiro balança num seno fixo. Queremos jogadores que pareçam pessoas
diferentes a cada cobrança, uma batida fluida, estádios variados e mais acabamento, **sem mudar
nada do resultado**: o mesmo lance sai no mesmo instante (`tGolpe`), chega no mesmo ponto
(`voo.chegada`) e o goleiro mergulha no mesmo tempo (`mergulho.decola/toque`). As peças são
compartilhadas, então o Garrincha ganha junto. O estilo cartum e a estética da Geral (noite,
concreto, lâmpadas amarelas) ficam.

## Fora de escopo

- Qualquer mudança de regra, de faixa, de probabilidade ou do protocolo com o servidor.
- Bonecos com esqueleto/glTF (recusado em 27/11), dependência nova, imagens grandes.
- Escudos em pixel (`static/geral/escudos-16bit/`, outra sessão).

## Fatias (nesta ordem, um commit por fatia na branch `feat/mano-game-feel`; um PR só no fim, decisão do dev em 02/12 para não rodar CI a cada fatia)

0. **Bugs** (fix, teste red/green): placar do Garrincha atualiza antes da bola entrar; no replay
   o goleiro começa no fim da defesa em vez da posição inicial.
1. **Animação viva.** Abordagem A (escolhida): a corrida termina no golpe, não em `tChute`; a
   armada é a última passada (pé de apoio pisa enquanto a perna vem armada). Resultado atrasado
   alonga a última passada, sem estátua. `estiloDaCobranca(semente, indice)` (gerador de
   `mano-visual.js`) sorteia corrida (reta, curva, curta, longa, passos picados, paradinha
   proposital), ângulo, postura e pé dentro do tipo do servidor (peito→peito/bico,
   chapa→chapa/parte de fora; cavadinha fica). Goleiro: espera com troca de peso e ruído em vez
   de seno, quicada e braços por estilo. Sobreposição: quadril puxa, tronco/braços/cabeça atrasam.
   B (enfeitar a parada) e C (adivinhar o tipo antes) descartadas: B mantém a parada, C mostra a
   batida errada quando o palpite falha.
   Garrincha (`animacao-drible-3d.js`, só animação, `regras.py` intacto): na caneta contra bote
   (`estilo`) o zagueiro não dá carrinho, dá o bote em pé, abre as pernas no passo e toma a caneta;
   contra quem fica de pé (`rouba`) segue fechando as pernas. Carrinho só nos dribles de lado
   (bote certo rouba, bote errado no vazio).
2. **Comemoração curta pós-pênalti**: batedor no gol; goleiro na defesa ou no erro (trave/fora).
   Algumas variações sorteadas pela mesma semente; cabe no tempo de RESULTADO, não atrasa a próxima.
3. **Estádios por partida** (`estadioDaPartida(semente)`): silhuetas inspiradas em estádios
   brasileiros, bandeirão/mosaico e faixas atrás do gol, placar, refletores, céu (noite, tarde,
   dia — minha proposta: noite mais frequente), chuva leve opcional. Torcida com semente (hoje
   `Math.random` em `campo-3d.js`). Mesmo estádio para os dois jogadores.
4. **Grama e rede**: faixas de corte, variação de tom, marcas de chuteira na marca do pênalti
   (canvas); rede com malha visível que afunda no ponto de impacto; traves e linhas acabadas.
5. **Física cosmética e juice**: giro da bola, quique, bola na trave que volta, poeira/grama na
   pisada e no chute, linhas de impacto, hit-stop/squash refinados, torcida reagindo. Rebote da
   barreira com semente (hoje `Math.random` em `bola-3d.js`).

## Contratos

- Funções puras do relógio, novas exportadas de `animacao-3d.js` (ou módulo novo listado no
  import map de `mano.html.j2` e `garrincha.html.j2`): `estiloDaCobranca`, `planoCorrida(tl, j,
  estilo)`, `estadioDaPartida`. Sementes: `${SALA}:${partida}` (já usada por `visual`) + índice
  da cobrança. Nenhuma mudança em rotas, schemas ou no servidor.
- `prefers-reduced-motion` (`calmo`): mantém o movimento, tira extras (squash, tremor, partículas).

## Critérios de aceite (como testes)

- [ ] `test_estilo_nao_muda_o_lance`: dado o mesmo lance e qualquer estilo sorteado, então
  `tGolpe`, `voo.chegada` e `planoMergulho` são idênticos aos sem estilo.
- [ ] `test_bota_na_bola_no_golpe_com_cada_estilo`: a bota passa pela bola em `tGolpe` em todo estilo.
- [ ] `test_corrida_nao_para_antes_do_golpe`: dado resultado no prazo, a velocidade do quadril
  nunca zera entre o início e a armada (exceto no estilo paradinha).
- [ ] `test_resultado_atrasado_sem_salto`: dado `tGolpe` empurrado, a pose não salta entre quadros.
- [ ] `test_estilo_e_estadio_deterministicos`: mesma semente → mesmo estilo/estádio; sementes
  diferentes variam.
- [ ] `test_caneta_estilo_zagueiro_em_pe`: dado `passagem: "estilo"`, então `planoDuelo` não
  marca queda do zagueiro e a bola passa entre os pés dele.
- [ ] `test_placar_garrincha_so_apos_chegada` e `test_replay_goleiro_comeca_na_posicao_inicial`.
- [ ] `test_import_map_lista_todo_modulo` (já existe) continua verde.

## Verificação ponta a ponta

Playwright com relógio falso e `Math.random` com semente, pela página de rascunho
(`docs/features/mano-a-mano-rascunho.html`, `garrincha-rascunho.html`): folhas quadro a quadro e
fotos em 1280 e 390, mais uma com reduced-motion; FPS medido em celular emulado (CPU 4×) e
tamanho total das texturas. Dev aprova pelo visual antes de cada commit visual; revisão do
`impeccable:impeccable-motion-reviewer` ao fim de cada fatia. Testes:
`nice -n 19 uv run pytest -q -n 2 <arquivos>`; suíte toda uma vez por fatia.

## Riscos e dúvidas abertas

- Corrida que termina no golpe precisa estimar o golpe antes do resultado (`chute_em + JANELA`);
  com rede lenta a última passada desacelera visivelmente.
- Estádio com céu de dia pode brigar com a estética de lâmpadas; decidir pelas fotos.
- Orçamento no celular: hoje 14 000 caixas de torcida; bandeirão e chuva têm de caber no mesmo FPS.
