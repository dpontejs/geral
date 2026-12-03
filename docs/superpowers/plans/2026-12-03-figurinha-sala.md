# Figurinha, fatia 3 (sala e API): plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Jogar o Figurinha inteiro pela API: sala de 2 a 8 (ou sozinho com 3 bots), rodadas de loja
e partida no relógio, fantasmas guardados no SQLite, súmula no fim, tudo atrás da flag `FIGURINHA`.

**Architecture:** `games/figurinha/sala.py` é a regra da sala (pura, relógio injetado, como
`sala_de_dois.py`), implementando o protocolo `SalaDeJogo` de `web/salas.py`; não herda de
`SalaDeDois` (que é de dois). Os fantasmas entram por duas funções injetadas (buscar e guardar), que
o hub (`web/figurinha.py`, subclasse de `Hub`) liga a uma tabela SQLite. Páginas HTML ficam para as
fatias 4–5 (como na fatia 3 do Garrincha: jogável pela API).

**Tech Stack:** Python 3.12, FastAPI, pydantic, sqlite3, pytest + `sse_kit`/`webkit` dos testes.
**Spec:** `docs/features/figurinha.md` (Regras, Contratos). **Motor:** fatia 2 (`mesa`, `partida`, `torneio`, `bot`).

## Global Constraints

- Commits `tipo: descrição` sem escopo, uma linha, sem trailer; um por task.
- Erros como no Mano: 409 fase/estado errado (inclui `JogadaInvalida`), 422 ação inválida, 403 token, 404 sala.
- Privacidade: nenhum evento entrega a loja, o banco ou as moedas de outro jogador; o time dos outros só aparece no resultado da rodada.
- Flag `FIGURINHA: bool = False` e `FIGURINHA_LACO: bool = True` (desligado no `conftest.py`).

## Review Focus

- Jogador que sai no meio continua com o último time até ser eliminado; a sala não trava esperando o `pronto` dele → Task 1.
- Sala só com bots e eliminados (todo humano saiu) fecha em vez de rodar sozinha para sempre → Task 1.
- Número ímpar de vivos: o que sobra enfrenta fantasma guardado da mesma rodada, ou um bot difícil se não houver → Task 1.
- Recarregar a página no meio da loja mostra a mesma loja e as mesmas moedas (a foto é o estado) → Task 1.
- Ação de quem já foi eliminado na loja dá 409, mas o chat continua → Task 1.

---

### Task 1: A sala (`games/figurinha/sala.py`)

**Interfaces — Produces:** `class Sala` com os atributos e métodos de `SalaDeJogo` (`web/salas.py:111`) e
`__init__(self, id: str, bot: Literal["facil", "dificil"] | None, agora, rng, baralho, buscar_fantasma: Callable[[int], list[Escalado] | None], guardar_fantasma: Callable[[int, list[Escalado]], None])`.

Regras (constantes no topo): `MAX_JOGADORES = 8`, `PRAZO_LOJA = 30 s`, `PRAZO_PARTIDA = 30 s`,
`ESPERA_FIM = 10 min`, `INTERVALO_ACAO = 0.2 s`, `BOTS_SOZINHO = 3`.
- Fases: `espera` (anfitrião = jogador 0; entram até 8; `comecar` do anfitrião com ≥ 2), `loja`,
  `partida`, `fim`. Com `bot`, a sala nasce com 3 bots daquele nível e vai direto à loja da rodada 1.
- Entrar só na `espera`; `pedir` = `entrar` (sala privada: quem tem o link entra; pública: também na lista).
  `na_lista`: pública, em `espera`, não cheia → `{"anfitriao", "time": None, "jogadores": n}`.
- Loja: `nova_rodada` para todos os vivos; bots jogam na hora (`jogar_loja`). Ações `comprar {i}`,
  `vender {vaga}`, `mover {de, para}`, `trocar_loja`, `pronto`. Acaba quando todos os humanos vivos e
  presentes deram `pronto`, ou no prazo.
- Fim da loja: `parear` (anterior nos dois sentidos), fantasma = `buscar_fantasma(rodada)` ou um bot
  difícil gerado com a semente; `simular`; `aplicar`; saldos; guarda o time de cada humano com
  `guardar_fantasma`; fase `partida` com os resultados; no prazo, `campeao` → `fim` ou próxima loja.
- Saiu (`sair`) ou ausente: sem W.O.; o time fica como está. Sem nenhum humano na sala → `encerrada`.
- `fim`: evento `fim` com a súmula `{id: "<sala>-<partida>", sala, partida, rodadas, jogadores: [{apelido, bot, vidas, saldo, colocacao}], campeao}`;
  `revanche` (anfitrião) recomeça na mesma sala com quem ficou. Chat como nas outras salas.
- Foto: `{seq, voce, fase, rodada, prazo, agora, publica, jogadores: [{apelido, bot, vidas, saldo, presente, saiu, pronto}], mesa (só a sua), cartas (as da sua mesa e loja, por id), resultados (da rodada, com os 5 de cada time), campeao, sumula}`.

- [ ] **Step 1:** `tests/test_figurinha_sala.py` (com `Random`, relógio em `datetime`, `figurinha_fake.baralho()`):
  `test_anfitriao_comeca_com_dois`, `test_sozinho_tres_bots_e_loja`, `test_entrar_depois_de_comecar_409`, `test_nove_nao_entram`,
  `test_loja_da_foto_e_a_mesma_ao_reconectar`, `test_compra_sem_moeda_409`, `test_loja_dos_outros_e_secreta`, `test_todos_prontos_encerram_a_loja`,
  `test_prazo_encerra_a_loja`, `test_impar_ganha_fantasma_guardado`, `test_sem_fantasma_vira_bot`, `test_guarda_o_time_de_cada_humano`,
  `test_quem_saiu_segue_jogando`, `test_eliminado_nao_compra_mas_conversa`, `test_ultimo_de_pe_vai_ao_fim_com_sumula`,
  `test_sem_humano_encerra`, `test_revanche_recomeca`, `test_publica_na_lista_so_na_espera`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: sala do Figurinha para até oito jogadores`.

### Task 2: Hub, API, fantasmas no SQLite e a flag (`web/figurinha.py`, `config.py`, `web/app.py`)

**Interfaces — Consumes:** `Sala`. **Produces:** `criar_figurinha(db_path, now, limite_salas, sleep=asyncio.sleep, rng=None) -> Figurinha`;
`class Figurinha(Hub)` com `prefixo="/api/jogos/figurinha"`, `tabela="figurinha_sumulas"`, `jogo="figurinha"`, `titulo="Figurinha"`;
`NovaSala(Entrada)`: `bot: Literal["facil", "dificil"] | None = None`, `publica: StrictBool = False`;
ações pydantic discriminadas por `tipo`: `comprar {i: int}`, `vender {vaga: [str, int]}`, `mover {de, para}`,
`trocar_loja`, `pronto`, `comecar`, `revanche`, `sair`, `chat`.
Tabela `figurinha_fantasmas (id INTEGER PRIMARY KEY, rodada INTEGER, time TEXT, criado_em TEXT)`; buscar sorteia um da rodada
entre os 200 mais recentes. App: hub só com `FIGURINHA`, laço com `FIGURINHA_LACO`, entra em `rota_abertas`.

- [ ] **Step 1:** `tests/test_web_figurinha.py` no molde de `test_web_garrincha.py`: `test_sozinho_ate_o_campeao_pela_api`
  (cria com `bot="facil"`, só avança o relógio até a súmula gravada em `figurinha_sumulas`), `test_tres_jogadores_pela_api`
  (cria, dois entram, `comecar`, uma compra, `pronto` de todos), `test_fantasma_guardado_e_reusado`, `test_corpo_invalido_422`,
  `test_flag_desligada_esconde`, `test_publica_aparece_nas_abertas`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: API do Figurinha com fantasmas atrás da flag`.

Ao fim: atualizar a página da feature (entrada direta pelo link, revanche na mesma sala, páginas nas fatias 4–5).
