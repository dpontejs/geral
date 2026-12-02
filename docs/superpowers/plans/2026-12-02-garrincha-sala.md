# Garrincha, PR A: sala de dois, sala do Garrincha e API atrás da flag — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** o Garrincha jogável pela API (criar, entrar, duelar, chutar, revanche, W.O., súmula), contra outra pessoa ou o bot, desligado por padrão.

**Architecture:** a parte comum da `Sala` do Mano a Mano vai para `geral/games/sala_de_dois.py` (`SalaDeDois`): jogadores, apelidos, bot, ações básicas, revanche, saída, W.O., presença, placar pela `Disputa`, eventos `estado`/`fim`, foto e súmula base. O Mano a Mano a herda sem mudar comportamento. `geral/games/garrincha/sala.py` (`Sala(SalaDeDois)`) cuida das fases da posse. `geral/web/garrincha.py` coloca a sala no `Hub` em `/api/jogos/garrincha`, ligado no app só com `GARRINCHA=True`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, pytest + httpx + `tests/sse_kit.py`.

**Spec:** `docs/features/garrincha.md` (Regras, Contratos). Rulings de antes: o bot recebe só as escolhas do humano no papel que enfrenta; `Duelo` sempre montado via `duelar`.

## Global Constraints

- Mano a Mano inalterado: `tests/test_mano_*.py` e `tests/test_web_mano*.py` passam **sem edição**.
- Prazos: 10 s por escolha (`PRAZO_ESCOLHA`); acabou, escolha ao acaso. W.O. com 30 s sem conexão (`AUSENCIA`). Revanche, saída e apelidos como no Mano a Mano.
- Fases do Garrincha: `espera → duelo → drible → (duelo → drible →) chute → resultado → próxima posse | fim`. Um roubo vai de `drible` direto para a próxima posse (ou `fim`).
- Tempos de tela (o servidor espera a animação): `DRIBLE = 2.5 s` depois de resolver um duelo; `CORRIDA = 1.5 s` + `VOO = 0.6 s` + `RESULTADO = 3 s` depois da finalização.
- Eventos: `estado` (foto por jogador), `duelo` `{duelo, posse, duelos}` quando os dois travam, `finalizacao` `{lance, placar, chute_em, agora}` quando os dois travam o chute, `fim` `{sumula}`.
- Segredo: antes de os dois travarem, a foto de cada um só mostra a própria escolha e `travou.outro`.
- Ações (`tipo`): `drible {drible}` (atacante, fase `duelo`), `bote {bote}` (defensor, `duelo`), `chute {alvo, barra}` (atacante, `chute`), `defesa {lado}` (defensor, `chute`), `revanche`, `sair`. Erros como no Mano: 409 fase/papel/já travou, 422 inválido, 429 rápido demais, 403 token.
- Flag `GARRINCHA` (padrão `False`), loop `GARRINCHA_LACO` (padrão `True`, `false` nos testes). As páginas HTML ficam para o PR B.

## Review Focus

- O que o humano manda na fase errada (bote no `chute`, chute no `duelo`) dá 409 e não muda nada: `test_acao_fora_de_fase`.
- O prazo vencendo no meio de um duelo já travado por um lado completa só o outro ao acaso: `test_prazo_completa_o_que_falta`.
- O bot lê só o humano: no `dificil`, depois de o humano driblar caneta 2 vezes, o bot fica de pé na maioria: `test_bot_dificil_le_o_humano_na_sala`.
- O W.O. no meio de uma posse grava a súmula com as posses até ali: `test_wo_no_meio_da_posse`.
- A revanche zera a posse em andamento e sorteia quem começa: `test_revanche_recomeca`.

---

### Task 1: `SalaDeDois`, com o Mano a Mano em cima

**Files:**
- Create: `src/geral/games/sala_de_dois.py`
- Modify: `src/geral/games/mano/sala.py`
- Test: `tests/test_sala_de_dois.py`

**Interfaces:**
- Produces: `class SalaDeDois`, com `__init__(self, id: str, bot: Nivel | None, agora, rng)` e os métodos públicos que o `Hub` usa (`SalaDeJogo`). Os ganchos que o jogo define:
  - `_comecar_jogada(agora) -> list[Evento]`: a próxima cobrança ou posse;
  - `_acoes() -> dict[str, Callable]`: as ações próprias do jogo;
  - `_prazo_venceu(agora) -> list[Evento]`: uma fase do jogo cujo prazo passou;
  - `_nova_partida() -> None`: zera o estado do jogo na revanche;
  - `_papel(jogador) -> str | None`;
  - `_foto_jogo(jogador) -> dict` e `_sumula_jogo() -> dict`: entram mescladas na foto e na súmula base;
  - `EM_JOGO: tuple[str, ...]`.
- Helpers usados pelos jogos: `_da_vez()` (o jogador da sala que tem a vez na `Disputa`), `_sala(i)`, `_estados(agora)`, `_evento(tipo, dados)`, `_fim(agora)`, `_wo(perdedor, agora)`.

- [ ] **Step 1:** Em `tests/test_sala_de_dois.py`, um jogo mínimo `Par(SalaDeDois)` (a vez escolhe um número; par é gol). Testes:
  - `test_base_entra_com_bot_e_comeca`
  - `test_base_wo_por_ausencia`
  - `test_base_revanche_chama_nova_partida`
  - `test_base_acao_desconhecida_422`
- [ ] **Step 2:** `uv run pytest -n0 tests/test_sala_de_dois.py` → FAIL (módulo não existe).
- [ ] **Step 3:** Extraia a base de `mano/sala.py`. A `Sala` do Mano define os ganchos e mantém `_batedor` como apelido de `_da_vez`, assim como os nomes que os testes do Mano usam.
- [ ] **Step 4:** `uv run pytest -n0 tests/test_sala_de_dois.py tests/test_mano_sala.py tests/test_web_mano.py tests/test_mano_disputa.py` → PASS; `git diff --stat -- tests/test_mano_* tests/test_web_mano*` vazio.
- [ ] **Step 5:** Commit `refactor: sala de dois jogadores comum ao Mano a Mano e ao Garrincha`.

### Task 2: Sala do Garrincha

**Files:**
- Create: `src/geral/games/garrincha/sala.py`
- Test: `tests/test_garrincha_sala.py`

**Interfaces:**
- Consumes: `SalaDeDois` (Task 1); `duelar`, `fase_da_posse`, `finalizar`, `Duelo`, `Posse`, `bot.*` (já no main).
- Produces: `Sala(SalaDeDois)` com `__init__(id, bot, agora, rng)`. Na foto: `fase`, `papel` (`atacante | defensor`), `posse` (número), `duelos` (os resolvidos da posse atual), `travou`, `escolha`, `ultimo` (o último `Lance`), `limpo` (a posse chegou limpa ao chute) e os campos da base. Na súmula: `posses: [{atacante, duelos: [...], resultado}]`, com `resultado` em `gol | defesa | trave | fora | roubada`.

- [ ] **Step 1:** Testes, com o relógio injetado como nos testes da sala do Mano:
  - `test_posse_completa_com_gol`: dois duelos limpos e um chute no meio da faixa contra o lado errado → evento `finalizacao` com `resultado == "gol"` e placar `[1, 0]` depois do `resultado`.
  - `test_roubo_passa_a_vez`: bote no lado do drible → evento `duelo` com `passagem == "rouba"`; depois de `DRIBLE`, a posse é do outro e a série tem `False`.
  - `test_escolha_e_secreta`: com o atacante travado, a foto do defensor tem `travou.outro is True` e `escolha is None`.
  - `test_acao_fora_de_fase`, `test_prazo_completa_o_que_falta`, `test_bot_dificil_le_o_humano_na_sala`, `test_wo_no_meio_da_posse`, `test_revanche_recomeca`, todos do Review Focus.
  - `test_cinco_posses_e_morte_subita`: com 5 posses para cada um e empate, a partida segue; depois de um gol contra um erro na mesma rodada, chega ao `fim`.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_garrincha_sala.py` → FAIL.
- [ ] **Step 3:** Implemente a sala.
- [ ] **Step 4:** `uv run pytest -n0 tests/test_garrincha_sala.py` → PASS.
- [ ] **Step 5:** Commit `feat: sala do Garrincha com posses, duelos, finalização e bot`.

### Task 3: API do Garrincha atrás da flag

**Files:**
- Create: `src/geral/web/garrincha.py`
- Modify: `src/geral/config.py` (`GARRINCHA`, `GARRINCHA_LACO`), `src/geral/web/app.py` (hub, router e laço só com a flag), `tests/conftest.py` (`GARRINCHA_LACO=false`)
- Test: `tests/test_web_garrincha.py`

**Interfaces:**
- Produces: `criar_garrincha(db_path, now, limite_salas, sleep=asyncio.sleep, rng=None) -> Garrincha(Hub)`, com `nome="Garrincha"`, prefixo `/api/jogos/garrincha`, tabela `garrincha_sumulas`. `NovaSala(Entrada)` com `bot: Nivel | None`. As ações são uma união Pydantic pelo `tipo` (corpos com `extra` ignorado, como no Mano). Corpos herdam de `Entrada` (minor do #134).

- [ ] **Step 1:** Testes:
  - `test_partida_contra_o_bot_pela_api`: criar com `bot="facil"`, jogar até o `fim` pelos eventos (o humano trava as escolhas dele a cada `estado` que pede), súmula em `garrincha_sumulas`.
  - `test_dois_jogadores_pela_api`: duelo pelos dois lados, com o evento `duelo` chegando aos dois.
  - `test_corpo_invalido_422`: drible desconhecido.
  - `test_flag_desligada_esconde`: com `GARRINCHA=False`, `POST /api/jogos/garrincha/salas` → 404 no app real (`make_client`); com `True`, 201.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_web_garrincha.py` → FAIL.
- [ ] **Step 3:** Implemente e ligue no app.
- [ ] **Step 4:** Portões completos → PASS.
- [ ] **Step 5:** Commit `feat: API do Garrincha atrás da flag GARRINCHA` e PR em pt-BR, sem atribuição de IA. **Esperar o CI verde antes de qualquer merge.**
