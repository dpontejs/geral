# Hub genérico de salas — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a mecânica de salas do Mano a Mano (memória, laço, SSE, súmulas, rotas) vira um hub genérico que o Garrincha e outros jogos usam, sem mudar nada no Mano a Mano.

**Architecture:** `src/geral/web/salas.py` recebe tudo de `web/mano.py` que não é do pênalti, numa classe `Hub` configurada por nome, prefixo da API, tabela de súmulas, corpo de nova sala e união de ações, com o gancho `_nova_sala`. `Mano` vira subclasse de `Hub`. `Evento` e `ErroSala` vão para `src/geral/games/salas.py`, e `games/mano/sala.py` passa a importá-los de lá.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLite, pytest + httpx (ASGITransport) + `tests/sse_kit.py`.

**Spec:** `docs/features/garrincha.md` (fatia 1; contrato "Hub de salas").

## Global Constraints

- Nada muda no Mano a Mano: `tests/test_web_mano*.py` e `tests/test_mano_*.py` passam **sem edição**.
- Ficam iguais: `criar_mano(...)` (mesma assinatura), a classe `Mano`, os atributos `mano.faltas` e `mano._salas` (usados por páginas e testes), a tabela `mano_sumulas`, o prefixo `/api/jogos/mano` e o log `"Mano room failed in the loop: <id>"`.
- A Prancheta (`web/prancheta.py`) fica fora desta fatia.
- AGENTS.md: commits `refactor:`/`test:` sem escopo, em pt-BR, uma linha; portões antes de commitar.

## Review Focus

- Uma sala que não existe no hub B não pode ser achada pelo hub A (dois hubs no mesmo app, mesmo banco): o teste da sala de brinquedo monta os dois juntos.
- Súmulas de jogos diferentes no mesmo arquivo SQLite não se misturam (tabelas próprias): idem.
- Um `ErroSala` levantado por `_nova_sala` (ex.: faltas desligadas, 422) vira a resposta de erro e não cria sala: coberto pelo teste existente do Mano (`faltas=False`).

---

### Task 1: Hub genérico com uma sala de brinquedo

**Files:**
- Create: `src/geral/games/salas.py` (`Evento`, `ErroSala`, movidos de `games/mano/sala.py`)
- Create: `src/geral/web/salas.py` (`Hub`)
- Modify: `src/geral/games/mano/sala.py` (importa `Evento`, `ErroSala` de `geral.games.salas`)
- Modify: `src/geral/web/mano.py` (fica com os corpos, `Mano(Hub)` e `criar_mano`)
- Test: `tests/test_web_salas.py`

**Interfaces:**
- Produces: `class Hub` em `geral.web.salas`:
  `Hub(db_path, now, limite_salas, sleep, rng, *, nome: str, prefixo: str, tabela: str, nova: type[BaseModel], acao: Any)`,
  gancho `_nova_sala(self, sala_id: str, corpo: BaseModel, agora: datetime) -> Sala` (pode levantar `ErroSala`),
  e os públicos de hoje: `router`, `viva(id)`, `cheia(id)`, `sumula(id)`, `rodar()`, `passo()`, `_salas`.
- A sala que o hub aceita expõe o que o `Mano` usa hoje: `id`, `criada_em`, `partida_desde`, `encerrada`, `entrar(apelido, agora, time) -> (jogador, token, eventos)`, `jogador(token)`, `cheia()`, `esta(j)`, `agir(j, acao: dict, agora)`, `conectou`, `desconectou`, `avancar`, `encerrar`, `foto(j, agora)`. Descreva isso como `typing.Protocol` (`SalaDeJogo`) em `web/salas.py`.

- [ ] **Step 1: Teste da sala de brinquedo (falha).** Em `tests/test_web_salas.py`, uma `Moeda` mínima (cara ou coroa: o jogador 0 escolhe, o 1 adivinha; acerto encerra com súmula `{"id": ..., "vencedor": j}`), um `HubMoeda(Hub)` com prefixo `/api/jogos/moeda` e tabela `moeda_sumulas`, e o app com **os dois** routers (Moeda e `criar_mano`) sobre o mesmo `tmp_path / "geral.db"`. Testes:
  - `test_sala_de_outro_jogo_cria_entra_e_age`: `POST /salas` → 201 com `id`, `jogador`, `token`; o 2º entra; ações viram eventos SSE na ordem (use `sse_kit.Ouvinte`).
  - `test_sumula_na_tabela_do_jogo`: ao fim, `hub.sumula(id)` devolve a súmula, ela está em `moeda_sumulas` e `mano_sumulas` continua vazia.
  - `test_salas_de_um_hub_nao_aparecem_no_outro`: o id da Moeda dá 404 em `/api/jogos/mano/salas/{id}/entrar`.
  - `test_erro_da_sala_vira_resposta`: ação fora da vez → o status do `ErroSala` (409) com `{"erro": motivo}`.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_web_salas.py` → falha (`geral.web.salas` não existe).
- [ ] **Step 3:** Mova `Evento` e `ErroSala` para `geral/games/salas.py` e mova o hub para `geral/web/salas.py` como `Hub`, trocando o `"mano"` fixo por `nome`, `prefixo` e `tabela`. O `SCHEMA` é gerado com a tabela, e `criar_sala` chama `_nova_sala`. `Mano(Hub)` define `_nova_sala` (a recusa de faltas e o `Sala(...)` de hoje) e guarda `faltas`.
- [ ] **Step 4:** `uv run pytest -n0 tests/test_web_salas.py tests/test_web_mano.py tests/test_web_mano_paginas.py` → passa; `git diff --stat tests/test_web_mano*.py` vazio.
- [ ] **Step 5:** Portões completos (`uv run ruff check . && uv run ruff format --check . && uv run pytest`) e commit `refactor: hub de salas genérico para os jogos online, com o Mano a Mano em cima dele`.

### Task 2: PR

- [ ] Push e `gh pr create` em pt-BR, sem atribuição de IA. A descrição deve dizer: o que mudou de lugar; que a suíte do Mano a Mano passa sem edição; que a Prancheta fica para depois; e que as sessões de torneio e de lista de salas devem construir sobre `Hub`.
