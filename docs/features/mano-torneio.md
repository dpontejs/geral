# Torneio do Mano: mata-mata numa sala só

- **Data:** 2026-12-02
- **Status:** fatias 1 (regra pura) e 2 (servidor, atrás de `MANO_TORNEIO`) feitas na branch
  `feat/mano-torneio-regras`; telas (3 e 4) na branch `feat/mano-torneio-telas` (sobre
  `feat/mano-selecao`), fotos em `~/geral-torneio-fotos/telas/`. Falta ligar a flag na VPS. Mockups da
  fatia 0 em `docs/features/mano-torneio-rascunho.html` (branch `feat/mano-torneio`), fotos em
  `~/geral-torneio-fotos/`.
- **ADRs:** —
- **Depende de:** `SalaDeDois` (`geral/games/sala_de_dois.py`) e a lista de salas abertas
  (`feat/salas-abertas`, `docs/features/salas-abertas.md`).

## Objetivo

Uma sala do Mano a Mano com 3 a 16 pessoas vira um chaveamento: cada confronto é uma disputa
normal de pênaltis, os confrontos de uma fase rodam ao mesmo tempo, e quem espera ou já caiu vê a
chave ao vivo com os placares parciais. A final termina com a festa da taça. É o "modo
campeonato" pedido pelo dev em 02/12 para jogar com a turma e resenhar.

## Fora de escopo

- Espectador de fora do torneio (decidido: depois); assistir à cena 3D de outro confronto.
- Faltas no torneio (`MANO_FALTAS` segue desligado): só pênaltis.
- Seleção de times estilo PES (vem depois): aqui só o slug do time.
- Garrincha em torneio. O desenho serve (tudo passa por `SalaDeDois`), mas fica para depois.
- Ranking, histórico de torneios por pessoa, sobreviver a deploy (tudo em memória, como hoje).

## Regras

Decididas pelo dev (02/12; as propostas da fatia 0 foram adotadas como estavam, salvo o escudo):
- Confrontos da mesma fase **ao mesmo tempo**, cada dupla na sua cena.
- Vagas que sobram viram **bots médios** até 4, 8 ou 16 (a menor que cabe). O sorteio garante
  **bot × pessoa na 1ª fase**, nunca bot × bot. Sempre dá: com `n` pessoas e chave `T`, `n > T/2`,
  então há menos bots que pessoas. Número ímpar vale.
- Bots se chamam `Bot 1`…`Bot n` (pulando um nome que alguém já usa), nível médio, e o time
  deles é sorteado quando o dono aperta **Começar**.
- **Bot × bot** (da 2ª fase em diante) é **simulado na hora** com `regras.resolver` e o bot médio
  dos dois lados: placar de verdade, sem cena, com súmula.
- **Times repetidos** valem (Fla × Fla: quem entrou depois veste o reserva, como hoje; o bot
  também, se sortear o time da pessoa).
- **Empate não existe**: a `Disputa` já vai para alternadas até alguém errar.
- **Escudos reais** dos times, pela URL da ESPN que a newsletter já usa (`Team.logo` em
  `geral/teams.py`, via `espn_id`), no lugar dos escudos desenhados (opções A/B/C do rascunho).
  Vale para a chave, o placar, as inscrições e a lista de salas (fatias 3 e 4).
- **W.O.** como no Mano a Mano: 30 s sem conexão perde. Se **os dois somem, avança quem ficou
  conectado por mais tempo** (perde quem saiu primeiro, a regra da `SalaDeDois`). A ausência conta
  de quando a pessoa fechou a aba, mesmo que tenha sido na fase anterior. `sair` no meio é W.O.;
  quem sai esperando a próxima fase perde o confronto seguinte por W.O. na hora.
- Qualquer pessoa cria o torneio e vira o **dono**. Os outros entram por link
  (`/jogos/mano/t/{id}`) ou código com apelido e time. O dono aperta **Começar** com 3 a 16
  pessoas. Depois de começar ninguém entra (409). Pedidos ainda esperando no Começar são recusados.
- O dono é sempre **o mais antigo ainda no torneio**: se ele sai, o próximo assume (antes ou
  depois de começar).
- **Público ou privado**, como as salas abertas: o público aparece na lista e entra direto; o
  privado não aparece e o dono aprova cada pedido (vários podem esperar ao mesmo tempo, cada um
  com o seu id; o pedido cai após 30 s sem conexão).
- A próxima fase começa sozinha **10 s** depois do último confronto da fase.
- A final termina com a festa que já existe ("<TIME> CAMPEÃO", `mano-festa.js`) para os dois
  finalistas. Os outros veem a tela do campeão (escudo grande + a chave final).
- O dono ganha **Novo torneio**: cria outro e manda o link para quem ainda está na sala
  (evento `novo_torneio {id}`, que vira um botão "Entrar no novo").
- **Súmula do torneio** em `/jogos/mano/t/{id}` depois do fim: a chave final, com link para a
  súmula de cada confronto (`/jogos/mano/s/{id}-{confronto}-1`, que já existe).
- **Lista de salas:** o torneio aparece com o selo "Torneio", a contagem de inscritos, os
  escudos e o dono. Ele sai da lista quando começa.
- **Seleção de time:** a inscrição é sempre `apelido + time`. A seleção estilo PES entra no lugar
  da grade de escudos sem mudar o contrato. A ação `trocar_time` vale até o Começar.

## Contratos

**Regra pura** `geral/games/mano/torneio.py` (relógio injetado, devolve `list[Evento]`). Segue
o `SalaDeJogo` do hub, então o hub roda o torneio como uma sala qualquer:

```python
def tamanho_da_chave(pessoas: int) -> int: ...          # 3→4, 5→8, 9→16; fora de 3..16: ValueError
def sortear(pessoas: list[int], rng) -> list[tuple[int | None, int | None]]:
    """Confrontos da 1ª fase; None é bot; nunca (None, None)."""

class Torneio:  # SalaDeJogo
    id: str; criada_em: datetime; partida_desde: datetime; encerrada: bool; publica: bool
    def entrar(apelido, agora, time) -> tuple[int, str, list[Evento]]   # 409 começou/cheio (16)
    def pedir(apelido, agora, time) -> tuple[int, str, list[Evento]]    # privado: espera o dono
    def agir(jogador, acao, agora)  # comecar | trocar_time | novo | sair | aceitar | recusar
                                    # | ações do Mano (chute, defesa, saida) → confronto dele
    def conectou / desconectou / avancar / encerrar / foto / jogador / cheia / esta
    def na_lista() -> dict | None  # {anfitriao, time, tipo: "torneio", inscritos, times}
```

- Cada confronto é uma `Sala` do Mano (modo `penaltis`) com id `{torneio}-{o|q|s|f}{n}` (ex.:
  `k3x9q2-q1`). O `Torneio` **mapeia** os jogadores (o 0/1 do confronto vira o id no torneio; um
  evento sem `para` vira um por pessoa do confronto); **renumera `seq`** com o contador do próprio
  torneio; e **repassa** `conectou`/`desconectou`, inclusive as conexões já abertas (ou desde
  quando a pessoa está fora) quando um confronto novo começa. Revanche: 409.
- Ids do torneio: as pessoas em ordem de chegada (0 é quem criou), depois os bots.
- Mudanças em `SalaDeDois`: `__init__(..., apelido_bot=None, time_bot=None)` (e o mesmo na `Sala`
  do Mano) para o bot do torneio ter nome e time do sorteio; a função
  `validar_apelido(apelido, em_uso)`, que o `Torneio` também usa.
- **Hub:** `TorneioMano(Hub)` em `geral/web/mano_torneio.py`, prefixo `/api/jogos/mano/torneios`,
  mesma tabela `mano_sumulas`, flag `MANO_TORNEIO` (padrão `False`) e laço `MANO_TORNEIO_LACO`.
  - `POST /torneios/salas {apelido, time, publica=false}` → 201 `{id, jogador, token}`.
  - `POST .../salas/{id}/entrar {apelido, time}` → `{jogador, token, pendente}`;
    `POST .../salas/{id}/acao {token, tipo, ...}` → 204; `GET .../salas/{id}/eventos?token=`
    (SSE): tudo herdado do hub.
  - Ações: `comecar`, `trocar_time {time}`, `novo {id}`, `aceitar {jogador}`, `recusar {jogador}`,
    `sair`, `revanche` (sempre 409) e as do Mano (`chute`, `defesa`, `saida`).
  - Na lista de salas abertas (`GET /api/jogos/salas-abertas?jogo=mano`) o item traz `jogo: "mano"`,
    `titulo: "Torneio do Mano a Mano"`, `link: "/jogos/mano/t/{id}"` e os campos extras do
    `na_lista()`. O `Hub` ganhou `jogo` e `pagina` para isso, e `listar` repassa extras.
- **Eventos:** os do Mano, já mapeados (`estado`, `cobranca_inicio`, `cobranca`, `fim` com a
  súmula do confronto, que o hub grava uma vez só por causa do `INSERT OR IGNORE`); mais
  `recusado` (só para o pedido), `novo_torneio {id}` (todos) e `chave`, para todos, a cada mudança:
  `{seq, fase: "inscricoes"|"oitavas"|"quartas"|"semi"|"final"|"fim", proxima_em, dono,
  inscritos: [lado], jogos: [{id, fase, a: lado, b: lado, placar: [a, b], serie: [[bool], [bool]],
  situacao: "vivo"|"alternadas"|"fim"|"wo", vencedor, sumula}], campeao: lado | null}`, com
  `lado = {jogador, apelido, bot, time, time_nome}`. `jogos` lista só os confrontos que já
  existem; a tela desenha as vagas futuras a partir do tamanho da 1ª fase.
  No fim vem um `fim` para todos com a súmula do torneio (`id: "{torneio}-t"`, `tipo: "torneio"`,
  `chave`, `campeao`). A súmula de um bot × bot vai num `fim` com `para = -1` (`NINGUEM`): só o
  hub lê e grava.
- **Foto** (`estado`): no confronto da fase atual, a foto da `Sala` (o `voce` é o 0/1 do
  confronto; o id no torneio vem da resposta do `criar`/`entrar`); fora dele `{fase: "torneio"}`.
  Sempre com `torneio: <chave>`, `dono: bool`, `publica` e `pedidos: [{jogador, apelido, time,
  time_nome}]` (só para o dono). O pedido vê `{fase: "pedido", apelido, anfitriao, publica}`.
- **Front (fatia 3):** `/jogos/mano/t/{id}` reaproveita `mano.html.j2` com `data-api` e
  `data-sala` (hoje `mano.js` tem `API` fixo). Um `mano-torneio.js` desenha inscrições, chave e
  campeão por cima da cena quando `fase == "torneio"`. `mano.js` repassa `chave` num
  `CustomEvent("mano:chave")`.
- **Banco:** nada novo; as súmulas do torneio e dos confrontos vão em `mano_sumulas`.
- **Erros:** 409 torneio começado / cheio / menos de 3 pessoas no `comecar` / ação de quem não
  está jogando agora / pedido esperando que tenta agir / revanche; 403 `comecar`, `novo`,
  `aceitar` e `recusar` de quem não é dono; 422 time desconhecido ou apelido inválido.

## Critérios de aceite (como testes)

Regra pura em `tests/test_mano_torneio.py`, servidor em `tests/test_web_mano_torneio.py`.

- [x] `test_tamanho_da_chave`: 3→4, 4→4, 5→8, 8→8, 9→16, 16→16; 2 e 17 → erro.
- [x] `test_sorteio_nunca_bot_contra_bot`: para todo n de 3 a 16 e 200 sementes, nenhum confronto da 1ª fase é (bot, bot) e todos entram uma vez.
- [x] `test_so_o_dono_comeca_e_com_tres`: outro → 403; dono com 2 → 409; com 3 → `chave.fase == "semi"` (chave de 4, 1 bot).
- [x] `test_dono_sai_antes_o_mais_antigo_assume`.
- [x] `test_ninguem_entra_depois_de_comecar` (409) e `test_dezessete_nao_entra` (409).
- [x] `test_confrontos_da_fase_rodam_juntos`: chutes em confrontos diferentes no mesmo instante; cada `cobranca` chega só aos dois do confronto.
- [x] `test_escolha_nao_vaza_para_o_resto_do_torneio`: só a `chave` vai para todos; a foto de um confronto só chega a quem joga nele.
- [x] `test_seq_sobe_sempre_para_cada_jogador`, inclusive ao passar de um confronto para o seguinte.
- [x] `test_proxima_fase_10s_depois_do_ultimo`: em 9,9 s ainda `chave.fase` é a anterior; em 10 s os confrontos novos existem.
- [x] `test_wo_de_30s_elimina_e_o_outro_avanca`, `test_os_dois_somem_avanca_quem_ficou_mais`, `test_sair_no_meio_e_wo`, `test_quem_saiu_esperando_perde_o_proximo_por_wo`.
- [x] `test_bot_contra_bot_e_simulado_na_hora`: placar sem empate, vencedor definido no mesmo `avancar`.
- [x] `test_bots_tem_nome_unico_e_time_sorteado`, `test_privado_pede_e_o_dono_aceita_ou_recusa`, `test_novo_torneio_so_o_dono_no_fim`, `test_torneio_inteiro_ate_o_campeao`.
- [x] `test_final_grava_sumula_do_torneio_e_dos_confrontos`: `mano_sumulas` tem `{id}-t` e um registro por confronto.
- [x] `test_revanche_no_torneio_409`.
- [x] `test_flag_desligada_404`: sem `MANO_TORNEIO`, as rotas do torneio não existem.
- [x] `test_torneio_publico_na_lista_de_salas_abertas`.
- [x] `test_escudo_real_na_chave` e `test_escudo_real_nas_inscricoes` (`tests/test_mano_torneio_js.py`, node): a chave e as inscrições usam `Team.logo`, com a sigla por baixo se a imagem falhar; a lista de salas recebe `escudos` (URLs) do `na_lista()`.
- [x] Import map: `mano.js` importa `mano-torneio.js`, então o teste do import map que já existe o cobre.
- [x] Páginas (`tests/test_web_mano_paginas.py`): `/jogos/mano/t/{id}` 404 sem a flag; vivo abre o jogo com `data-api`/`data-pagina="t"`; encerrado mostra a súmula do torneio com link para cada jogo; o código de um torneio digitado em `/jogos/mano/entrar` vai de `/s/` para `/t/`.
- [x] `test_campeao_com_id_zero_aparece_na_chave`: o dono (id 0) campeão aparecia como `campeao: null` (achado nas fotos da fatia 3).

## Verificação ponta a ponta

`uv run pytest`. Depois das telas: o app local com `MANO_TORNEIO=1` e Playwright com 5
navegadores: um cria, quatro entram, o dono começa (chave de 8, 3 bots). Os humanos jogam as
quartas ao mesmo tempo, um deles fecha a aba (W.O. em 30 s), e assim até a final. Fotos em
1280×800 e 390×844 da inscrição, da chave ao vivo e do campeão, mostradas ao dev antes do merge.

## Fatias (um PR cada)

0. **Esta página + mockups.** Feita; o dev decidiu em 02/12 (escudos reais, W.O., bots).
1. **Regra pura do torneio:** feita (`tamanho_da_chave`, `sortear`, `Torneio`, ajustes em
   `SalaDeDois`).
2. **Servidor:** feito (`TorneioMano(Hub)`, rotas, flag, lista de salas, súmula do torneio). A
   página `/jogos/mano/t/{id}` ficou para a fatia 3, porque depende de `mano.js` ler `data-api`.
3. **Escudos e telas:** escudos reais (`Team.logo`), `mano-torneio.js` com inscrições, chave
   ao vivo e campeão; página `/jogos/mano/t/{id}` (jogo enquanto vivo, súmula do torneio
   depois); `mano.js` lê `data-api`/`data-sala` e repassa `chave`. Fotos ao dev.
4. **Cola:** entrada "Torneio" em `/jogos/mano`, festa da final, "Novo torneio", ligar a flag na
   VPS depois de jogar com a turma.

Como as fatias 3 e 4 ficaram (02/12):
- Durante o próprio jogo a chave fica dobrada sob a cena (`<details>` "Chave do torneio"); fora
  do jogo ela ocupa a tela e a cena some (a proposta dos riscos).
- Fim de um jogo que não é a final: a cena mostra "CLASSIFICADO" ou "ELIMINADO", sem a festa (o
  letreiro da festa diz "CAMPEÃO"); só a final tem a festa. Sem revanche: no lugar dela, a linha
  "Você passou/caiu" com o link da súmula do jogo.
- Inscrição: a grade de escudos da seleção (`sl-grade` de `selecao.css`) sozinha, que manda
  `trocar_time`; criar e entrar no torneio pedem apelido + time na mesma grade.
- "Novo torneio" do dono cria o outro com o mesmo apelido e time, manda `novo` e vai para ele; os
  outros ganham "Entrar no novo".
- A súmula do torneio desenha a chave com o mesmo `mano-torneio.js` e lista os jogos em HTML.

## Também do Garrincha (02/12)

O mesmo `Torneio` serve o Garrincha: ele recebe um `Jogo` (a sala de cada confronto, o jogo entre
dois bots médios simulado na hora e a série de gols lida da súmula). O do Mano é o padrão
(`MANO`, em `geral.games.mano.torneio`); o do Garrincha é `geral.games.garrincha.torneio.JOGO`,
que joga posse a posse com as regras e os bots do Garrincha e grava a súmula no formato da sala
(`posses`). O hub é `geral.web.garrincha_torneio` em `/api/jogos/garrincha/torneios`, atrás de
`GARRINCHA_TORNEIO` (padrão `False`, laço `GARRINCHA_TORNEIO_LACO`), súmulas em
`garrincha_sumulas`, na lista de salas abertas como "Torneio do Garrincha" com link
`/jogos/garrincha/t/{id}`. As telas são as do Mano: `/jogos/garrincha/t/{id}` (404 sem a flag)
abre `garrincha.html.j2` com a API do torneio, `garrincha.js` cria ("Torneio" em "Contra quem"),
entra (time antes do formulário) e joga o confronto como `mano.js`, e `mano-torneio.js` desenha
inscrições, chave, campeão e "Novo torneio" com `jogo: "garrincha"` (nomes, convite e links das
súmulas por jogo, em `JOGOS`). Acabado, o link mostra `mano_torneio_sumula.html.j2` com
`jogo="garrincha"`.

## Riscos e dúvidas abertas

- **Link da lista sem página:** com a flag ligada antes da fatia 3, o item da lista aponta para
  `/jogos/mano/t/{id}`, que ainda dá 404. A flag só liga depois das telas.
- **Carga:** 8 confrontos ao mesmo tempo numa sala do hub dão até 16 conexões SSE e um `passo` de
  8 salas a cada 0,25 s; cada `estado` recalcula a chave inteira. É pouco, mas convém medir com o
  Playwright de 16.
- **Cena com chave por cima:** no celular deitado a chave cobre a cena. Proposta: a chave só
  aparece quando a pessoa não está jogando, e durante o jogo fica um botão "Chave".
- `DURACAO_MAX` (3 h) e `ABANDONO` (10 min) do hub valem para o torneio inteiro. Bastam para 16
  pessoas (4 fases × ~5 min).
- Escudos da ESPN vêm de fora: se a URL falhar, a tela precisa de um substituto (a sigla).
