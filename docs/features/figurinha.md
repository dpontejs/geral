# Figurinha: monte o time com figurinhas, rodada a rodada, contra os amigos

- **Data:** 2026-12-03
- **Status:** proposta (aguardando aprovação do dev)
- **ADRs:** —

## Objetivo

Terceiro jogo online da Geral e o primeiro que não é 1×1: um *auto battler* (Super Auto Pets, TFT)
de futebol. De 2 a 8 amigos numa sala compram cartas de jogadores reais dos 6 clubes, escalam 5 e
veem o time jogar sozinho; quem perde perde vida, o último de pé é campeão. Sozinho, contra bots e
fantasmas. Escolhido pelo dev em 2026-12-03 depois de pesquisar jogos em alta fora do futebol.
Nome "Figurinha" (dev, 2026-12-03), que também dá a estética (abaixo).

## Fora de escopo

- Futebol de botão 3D e corrida de um toque (guardados), campo inteiro com 10 bonecos se mexendo,
  narração em texto, modo diário, torneio, habilidade para cartas que não são lendas.

## Regras (decididas com o dev em 2026-12-03; números são calibragem minha)

- **Sala:** 2 a 8 por link/código; sala nova de N jogadores sobre `Hub`/`SalaDeJogo` de
  `web/salas.py` (lista de jogadores e entrada como a da Prancheta, `web/prancheta.py`); sozinho =
  você + 3 adversários entre bots e fantasmas (só bots enquanto não houver fantasma guardado).
  Quem sai ou cai continua com o último time, jogando sozinho até ser eliminado; a revanche
  recomeça na mesma sala quando todos os presentes topam (dev, 2026-12-09). O anfitrião começa com ≥ 2; depois ninguém
  entra. Sala privada: quem tem o link entra direto, sem aprovação (dev, 2026-12-03). Lista de
  salas abertas como nos outros jogos.
- **Rodada:** loja de 60 s em paralelo (fecha antes se todos dão pronto; dá para cancelar o pronto), depois a partida (~30 s).
  3 vidas (dev, 2026-12-04); perder custa 1; até
  sobrar um ou 8 rodadas (aí vence quem tem mais vida; empate → saldo de gols).
- **Loja:** renda de 15 moedas na 1ª rodada, depois 11, 12, 13… (dev 2026-12-04; sobra não acumula); 5 cartas sorteadas. Preço pela força
  (dev, 2026-12-04): atual < 70 custa 2, 70–79 custa 3, 80+ custa 4, lenda 5; vender devolve a
  metade (arredondada para baixo), trocar a loja custa 1; sem limite de vezes. O pacotinho nunca
  traz uma figurinha que o jogador já tem (dev, 2026-12-09): a fusão em ★2/★3 saiu do jogo. Quem não tem
  goleiro recebe sempre um na loja (proteção contra azar, dev 2026-12-04). Banco de até 3.
- **Time:** 5 fixos, goleiro + 4 de linha (dev). Sem vagas por setor: a posição de cada carta
  (ZAG/LAT → defesa, MEI → meio, ATA → ataque) soma no seu setor; o 1º da `ordem` é o goleiro, e
  só ali há castigo fora de posição (de linha no gol vale pouco). *(minha decisão)*
- **Entrosamento:** 3+ do mesmo clube, ou 3+ lendas, dão +4 a cada uma no seu setor (3+ atuais
  não conta: aconteceria quase sempre).
- **Partida:** força de defesa, meio e ataque a partir das cartas; o motor sorteia 3–4 lances
  decisivos (gol, defesa, trave, falta) e o placar sai deles. Empate: pênaltis do motor.
- **Habilidades:** as 48 lendas e os ídolos ainda em atividade, escritas por mim e revisadas pelo dev; vocabulário
  fechado de gatilho + efeito em `habilidades.toml` (ex.: Zico, "falta vira lance extra"; Dida,
  "defende o 1º pênalti"). A lista completa vem no PR do baralho.
- **Sem spoiler e ranking (dev, 2026-12-09):** o resultado de um jogo só aparece para os outros
  quando quem jogou terminou de ver; o eliminado passa a loja na arquibancada, com a última rodada e
  os times vivos. Vitórias da sala somam nas revanches; a página do jogo mostra os campeões por
  apelido, só de salas com 2 pessoas ou mais.
- **Pareamento:** sorteado evitando repetir a rodada anterior; número ímpar → um fantasma.
- **Bot:** `facil` compra ao acaso; `dificil` fecha num clube e segura goleiro. Fantasma = time
  guardado de uma sala real na mesma rodada, mostrado sem apelido ("Fantasma · 3 do Vasco"):
  `figurinha_fantasmas` guarda só rodada, cartas e estrelas.

## Estética (dev, 2026-12-03: seguir a figurinha)

- Cada carta é uma figurinha de álbum antigo: moldura, retrato do boneco 3D do jogador (pele,
  cabelo, uniforme do clube), nome e clube embaixo. Sem imitar marca
  real de álbum (nada de Panini).
- A loja é o pacotinho da rodada (abrir o pacote revela as 5).
- Visual decidido por mockups com o dev na fatia 4: carta "A · álbum antigo", loja e resultado
  aprovados em 2026-12-04 (`~/geral-figurinha-fotos/mockup`).
- Padronização (dev, 2026-12-09): placar, botões, convite e tarja iguais aos dos outros jogos; painéis
  da mesa em preto, convite e fim em papel; campo deitado no computador e em pé no celular; a tela cheia
  leva a grade toda. Na classificação final, quem cai mais tarde fica na frente.
- Lances em 3D (dev, 2026-12-04): cena própria sobre `palco-3d.js`, com os 5 de cada lado em campo
  (opção B, para servir a outros jogos), movimento descrito por um **roteiro de dados** (quadros-chave
  por jogador e eventos da bola, calculado no navegador a partir do lance e da semente da sala),
  câmera de **TV lateral acompanhando a bola**, e **cada time da sala com uma camisa só** (o clube de
  cada jogador fica na figurinha); cada um escolhe o clube na entrada, como no Garrincha (dev,
  2026-12-07; sem escolha, sorteada), e veste a de fora quando dois coincidem num jogo.
- Movimento dos lances (dev, 2026-12-07): **híbrido**. Quem tem a jogada (atacantes e bola) anda por
  quadros-chave com interpolação de Hermite (velocidade contínua, ninguém para a cada quadro); os
  zagueiros reagem por **comportamentos de direção** (Reynolds: offset pursuit do lado do gol para quem
  pressiona, linha que recua e desliza com a bola, separação), simulados no próprio roteiro em passo fixo,
  então continua puro, semeado e testado no node. A bola fica **presa ao pé** (no ritmo dos toques, rolando),
  não com física. O passe sai do pé e chega no pé, e o último chega antes da finalização livre começar.

## Baralho (dev: 6 clubes num só, lendas + últimas 3–4 temporadas, 2025/26 primeiro)

- Lendas: **8 por clube, 48 no total** (dev, 2026-12-03), escolhidas por mim entre
  `setea0/idolos.toml` e `carreira/lendas.toml`, todas com habilidade; o dev revisa a lista.
  Ídolo que jogou no clube de 2023 em diante (Arrascaeta, Coutinho, Wallyson…) é uma carta só,
  **atual com habilidade**; a época da carta é `lenda` só se a última passagem acabou antes de 2023.
- Atuais de Flamengo, Vasco, Palmeiras, Náutico: passagem de 2023 a 2026 no `setea0.json`; peso
  maior na loja para 2025/26. O resto do elenco histórico fica fora.
- Atuais de ABC e CSA (e completar o Náutico): titulares em ≥ N jogos da Série C 2025 e Série D
  2026 (conferir no import a série de cada um) pela API da CBF. O endpoint de jogos por rodada que
  `stats/cbf.py` já chama (só para gols) traz `atletas` com `apelido`, `goleiro` e
  `entrou_jogando`: conferido num jogo da Série D 2026 em 03/12.
  Posição de linha pela Wikipédia ou por `figurinha/posicoes.toml` revisado à mão.
- Força da carta comparável entre clubes (a do 7a0 é relativa ao clube): calibrada no PR do baralho.

## Contratos

```python
# geral/games/figurinha/modelos.py (fatia 1)
class Carta(BaseModel):
    id: str
    nome: str
    clube: str
    posicao: Posicao
    epoca: Literal["lenda", "atual"]
    forca: int
    peso: int  # frequência na loja
    habilidade: Habilidade | None  # gatilho + efeito + valor + texto


# geral/games/figurinha/mesa.py (fatia 2): Mesa = moedas, loja, trocas, time (5), banco (3)
class Escalado(BaseModel):
    carta: str


# geral/games/figurinha/partida.py (fatia 2); ~10 lances por partida, a cena mostra 3–4
class Lance(BaseModel):
    minuto: int
    time: Literal[0, 1]  # quem ataca
    tipo: Literal["gol", "defesa", "trave"]
    origem: Literal["jogada", "falta", "penalti"]
    autor: str | None
    goleiro: str | None
    habilidade: str | None


class Partida(BaseModel):
    placar: tuple[int, int]
    lances: list[Lance]
    penaltis: tuple[int, int] | None
    vencedor: Literal[0, 1]


# puros e reproduzíveis pela semente; erro de jogada = JogadaInvalida (409)
def oferta(baralho, semente: str, rodada: int, jogador: int, trocas: int) -> list[str]: ...
def comprar(mesa, i) / vender(mesa, vaga) / trocar_loja(...) / mover(mesa, de, para) -> Mesa: ...
def simular(a, b, baralho, rng) -> Partida: ...
def parear(vivos, anterior, rng) / aplicar(vidas, jogos, partidas) / campeao(vidas, rodada, saldos): ...
def jogar_loja(mesa, baralho, nivel, rng, semente, rodada, jogador) -> Mesa: ...  # bots
```

- **API** `/api/jogos/figurinha`: `POST /salas` (201), `POST /salas/{id}/entrar`, `POST
  /salas/{id}/acao` (204; `comprar {i}`, `vender {vaga}`, `mover {de, para}`, `trocar_loja`,
  `pronto`, `cancelar_pronto`, `revanche`, `sair`), `GET /salas/{id}/eventos` (SSE). Erros como no Mano: 409 fase
  errada / sem moeda, 422 ação inválida, 404 sala.
- **Páginas:** `/jogos/figurinha`, `/jogos/figurinha/s/{id}` (viva → jogo, encerrada → súmula),
  nas fatias 4–5; a fatia 3 é só a API (`comecar` do anfitrião). Flag `FIGURINHA` (padrão `False`)
  até a última fatia.
- **Banco:** `figurinha_sumulas` e `figurinha_fantasmas` (time por rodada), só `CREATE`.
- **Cena:** `figurinha-cena.js` sobre `palco-3d.js` (fatia 0) e as peças comuns; chute e goleiro do Mano.

## Critérios de aceite (como testes)

- [ ] `test_loja_reproduzivel`: mesma semente/rodada/jogador/trocas → mesmas 5 cartas.
- [x] `test_loja_nao_traz_figurinha_que_o_jogador_ja_tem`.
- [ ] `test_compra_sem_moeda_409` e `test_acao_fora_da_loja_409`.
- [ ] `test_loja_dos_outros_e_secreta`: nenhum evento entrega a loja ou o banco de outro jogador.
- [ ] `test_sem_goleiro_leva_mais_gol`: 10 mil partidas → time sem goleiro sofre bem mais.
- [ ] `test_calibragem`: times iguais → 1–4 gols por partida, ~50% de vitórias para cada lado.
- [ ] `test_habilidade_dispara`: Dida no gol e um pênalti → o 1º é defendido.
- [ ] `test_habilidades_validas`: todo id de `habilidades.toml` existe no baralho e usa gatilho/efeito conhecido.
- [ ] `test_impar_ganha_fantasma`, `test_ultimo_de_pe_campeao`, `test_oito_rodadas_mais_vida`.
- [ ] `test_baralho_abc_csa_atuais`: ABC e CSA têm ≥ 15 atuais cada, todos com posição.
- [ ] `test_flag_desligada_esconde`: com `FIGURINHA=False`, páginas e API dão 404.

## Fatias (um PR cada)

0. `palco-3d.js` extraído de `mano-cena.js`/`garrincha-cena.js` e `mano-*` comuns renomeados, sem mudar pixel (fotos antes/depois).
1. Baralho: import (setea0 + lendas + CBF), `posicoes.toml`, força comparável, `habilidades.toml` para o dev revisar.
2. Motor: loja, simulação, habilidades, bots, calibragem (Python puro).
3. Sala N jogadores, API, SSE, fantasmas, súmula atrás da flag.
4. Tela da loja e lances 3D no rascunho, com fotos para o dev.
5. Cola (`figurinha.js`), entrada na lista de jogos; flag ligada.

## Verificação ponta a ponta

Portões do AGENTS.md; 3 abas e 1 bot jogando uma sala inteira até o campeão; uma sala sozinho;
fotos da loja no celular (360 px) e de cada tipo de lance.

## Riscos e dúvidas abertas

- Equilíbrio entre lenda e atual (o Zico não pode ganhar sozinho): calibrar no motor e jogando.
- CBF sem escalação em alguma rodada de 2025: o corte de N jogos se ajusta ao que vier.
- 8 rodadas × ~1 min ≈ 8–10 min por sala; se ficar longo, 6 rodadas.
