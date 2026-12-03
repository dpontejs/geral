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
- Redesenhar os escudos em pixel (`static/geral/escudos-16bit/`, outra sessão); aqui só são usados.

## Fatias (nesta ordem, um commit por fatia na branch `feat/mano-game-feel`; um PR só no fim, decisão do dev em 02/12 para não rodar CI a cada fatia)

0. **Bugs** (fix, teste red/green): placar do Garrincha atualiza antes da bola entrar; no replay
   o goleiro começa no fim da defesa em vez da posição inicial.
1. **Animação viva.** Abordagem A (escolhida): a corrida termina no golpe, não em `tChute`; a
   armada é a última passada (pé de apoio pisa enquanto a perna vem armada). Resultado atrasado
   segura a perna armada no topo. `jeito(semente, indice)` (`mano-visual.js`) sorteia a corrida
   entre 9 estilos de batedores reais (dev, 02/12: reta, diagonal, curva em C, curtinha,
   Cristiano, Neymar, para-olha-volta, Bruno Fernandes com o pulinho caindo no pé de apoio,
   Renê com passos curtos e lentos; Jorginho descartado), ângulo, postura e pé dentro do tipo do
   servidor (peito→peito/bico, chapa→chapa/parte de fora; cavadinha fica). Para caber, a cobrança
   passou de 1,5 s para 2,5 s (`CORRIDA` nos dois `sala.py`; só o ritmo, não o resultado).
   Goleiro: espera balançando, quicando ou firme, com ritmo e braços próprios.
   Fluidez (dev: "faltam estados intermediários"): o boneco ganhou cintura (`peito` separado da
   bacia), com o peito girando contra a bacia; o peito usa a pose de 35 ms antes e os braços a
   de 70 ms (overlap, ainda função pura do relógio); passada com impulso na ponta, calcanhar e
   joelho alto; mola amortecida depois do chute. Goleiro e homens do Garrincha com o peito atrasado.
   B (enfeitar a parada) e C (adivinhar o tipo antes) descartadas: B mantém a parada, C mostra a
   batida errada quando o palpite falha.
   Garrincha (`animacao-drible-3d.js`, só animação, `regras.py` intacto): na caneta contra bote
   (`estilo`) o zagueiro não dá carrinho, dá o bote em pé, abre as pernas no passo e toma a caneta;
   contra quem fica de pé (`rouba`) segue fechando as pernas. Carrinho só nos dribles de lado
   (bote certo rouba, bote errado no vazio).
2. **Comemoração no lugar do replay** (dev, 02/12: o replay saiu, nos dois jogos): batedor no gol
   (aviãozinho, soco, joelhada, mão na orelha, polegares nas costas); goleiro na defesa (levanta e
   vibra, grita no batedor, "aqui não") ou no erro (alívio, "ufa"), o batedor lamentando. Sorteada
   pelo `jeito` da cobrança (`festa`), plano de TV no comemorante (`cameraDaComemoracao`), módulo
   `comemoracao-3d.js`. Depois do gol o resultado dura 4 s (`RESULTADO_GOL`); o resto, 3 s.
3. **Estádios por partida** (`estadioDaPartida(semente, times)` em `mano-visual.js`, `montarEstadio(cena,
   cfg)` em `campo-3d.js`): Maracanã, Mineirão, Arruda, São Januário e uma arena moderna; noite (60%),
   tarde, dia; chuva leve; atrás do gol a torcida de um dos times com mosaico (cartões erguidos pela
   própria torcida), bandeirão ondulando ou faixas, sinalizadores, placar de lâmpadas "GERAL"; torcida
   com as cores dos dois times e semeada (antes `Math.random`). Mesmo estádio para os dois.
   **Apresentação da partida** (dev, 02/12): fase `apresentacao` de 5 s no servidor (`SalaDeDois`,
   `APRESENTACAO`) antes da primeira jogada, também na revanche e no torneio; a câmera voa pelo
   estádio até a câmera do jogo, com placar de lâmpadas: escudos, times, apelidos e o nome do estádio.
4. **Grama e rede**: corte por partida (listras, xadrez, diagonal) e tom (`corte`, `tom` em
   `estadioDaPartida`; `montarGramado(...).vestir(cfg)`), marcas de chuteira na marca do pênalti e
   raspões do goleiro na linha (decalques em canvas, semeados pela partida), cal com grão. Rede numa
   malha só com textura de corda e caimento, presa na armação (`geometriaDaRede`, `folgaDaRede`);
   no gol a bola segue até o fundo, afunda um bolsão (`naRede`, `sacudirRede`) e cai por dentro
   apoiada na rede; com movimento reduzido o bolsão é menor. Traves redondas com cantos e o ferro
   do chão atrás.
5. **Física cosmética e juice** (`juice-3d.js`): bola com gomos e giro puro do relógio
   (`giroDaBola`, no referencial do mundo), squash em pulso, hit-stop no batedor
   (`tempoDoBatedor`: 25% por 50 ms, alcança em 200 ms; bola e goleiro intactos), torrões no chute
   e poeira na pisada e na queda do goleiro, torcida pulando no shader (`reacaoDaTorcida`), trave
   tremendo com estouro de papel (`tremorDaTrave`), rebote da barreira com semente. Movimento
   reduzido: sem hit-stop, partículas, tremor, estouro na trave e torcida parada. O alívio do
   goleiro virou as mãos na cabeça.

6. **Pedidos finais do dev (02/12)**: no Garrincha o botão "Caneta" virou "Finta", que sorteia
   chapéu, lambreta ou caneta por duelo (`fintaDo`, só animação; a regra segue `caneta`); contra
   quem fica de pé, o zagueiro mata no peito o chapéu e a lambreta. Botões, mira e goleiro só
   aparecem quando a corrida/arrumação acaba (`quandoPedir`; prazo do servidor igual). Escudo 16-bit
   no peito de todos os uniformes; número azul no Náutico. Bug: bola roubada nunca saía do pé
   (`pesoBolaSolta`, `ate` infinito dava NaN).

7. **Ajustes do dev (03/12)**: comemoração enquadrada abaixo do placar; apresentação do Garrincha
   já com quem ataca primeiro (uniformes e posse); goleiro entra na espera aos poucos; placas de
   patrocínio inventadas ao redor do campo (faixas da torcida sobem para a mureta); pulo do Bruno
   maior. **Estádio do mandante** (o primeiro jogador, quem criou a sala): `ESTADIO_DO_TIME`
   (Flamengo Maracanã, Vasco São Januário, Palmeiras Palestra Itália, ABC Frasqueirão, CSA Rei
   Pelé, Náutico Aflitos), a torcida da casa atrás do gol. Frasqueirão, Rei Pelé e Aflitos novos,
   a partir de fotos do Wikimedia Commons: lados retos (`quadrado`, superelipse), pista, lateral
   pintada (NÁUTICO; escudo do ABC), prédios em volta.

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
