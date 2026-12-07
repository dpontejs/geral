# Figurinha, fatia 1 (baralho): plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gerar `games/figurinha/figurinha.json`, o baralho do jogo: 48 lendas (8 por clube) com
habilidade, os atuais de 2023 a 2026 dos 6 clubes com força comparável entre clubes, e ABC/CSA
completados pelas escalações da CBF.

**Architecture:** Igual ao 7a0: passos puros em `games/figurinha/importacao.py`, rede só em
`scripts/import_figurinha.py`, saída versionada em JSON carregada por `dados.carregar()`. Lendas e
habilidades são dados escritos à mão (por mim) em TOML; o vocabulário de habilidades é fechado e
validado na carga. A semântica das habilidades no jogo é da fatia 2.

**Tech Stack:** Python 3.12, pydantic, tomllib, httpx (só no script), pytest.

**Spec:** `docs/features/figurinha.md` (seções Regras, Baralho, Contratos).

## Global Constraints

- Commits `tipo: descrição` sem escopo, uma linha, sem trailer; um por task.
- Código em inglês ou no português já usado nos módulos de jogo; textos de carta em pt-BR.
- Testes sem rede (`respx` se precisar); o script não é testado contra a CBF real.
- `uv run ruff check . && uv run ruff format --check . && uv run pytest` antes de cada commit.
- Nada em `static/`, `garrincha/`, `web/salas.py` (o PR do bloqueio do Garrincha está aberto).

## Review Focus

- Jogador que é ídolo ainda ativo (Arrascaeta) aparece uma vez só, como `atual` com habilidade → Task 4.
- Mesmo jogador pela CBF e pela Wikipédia (ABC 2025) não duplica: casa pelo nome normalizado → Task 4.
- Apelido da CBF com número e espaços ("09 - Wallyson ") vira "Wallyson" → Task 3.
- Atual de ABC/CSA sem posição conhecida fica fora e é listado, não quebra a importação → Task 4.
- Jogo da CBF sem `atletas` (rodada sem súmula) é ignorado → Task 3.

---

### Task 1: Modelos e vocabulário das habilidades

**Files:** Create `src/geral/games/figurinha/{__init__,modelos,dados}.py`; Test `tests/test_figurinha_modelos.py`

**Interfaces — Produces:**
- `Posicao` = a do 7a0 (`setea0.modelos.Posicao`); `Epoca = Literal["lenda", "atual"]`.
- `Gatilho = Literal["sempre", "perdendo", "segundo_tempo", "penalti", "falta", "entrosado"]`
  (`entrosado` = 3+ cartas do mesmo clube em campo).
- `Efeito = Literal["ataque", "meio", "defesa", "lance_extra", "defende_penalti", "anula_atacante", "contagia"]`
  (`valor` = pontos de força, exceto `lance_extra`/`defende_penalti` = quantos; `contagia` = +valor aos do mesmo clube).
- `class Habilidade(BaseModel, frozen)`: `gatilho: Gatilho; efeito: Efeito; valor: int = Field(1, ge=1, le=20); texto: str` (pt-BR, ≤ 60 caracteres).
- `class Carta(BaseModel, frozen)`: `id: str; nome: str; clube: str; posicao: Posicao; epoca: Epoca; forca: int = Field(ge=1, le=99); peso: int = Field(1, ge=1, le=3); habilidade: Habilidade | None = None`.
- `class Baralho(BaseModel)`: `versao: str; cartas: list[Carta]`; validador: ids únicos; toda `lenda` tem habilidade.
- `dados.carregar(path=DADOS) -> Baralho` com `@cache`, como `setea0.dados.carregar`.

- [ ] **Step 1:** testes `test_lenda_sem_habilidade_falha`, `test_id_repetido_falha`, `test_gatilho_desconhecido_falha` (pydantic `ValidationError`), `test_texto_longo_falha`.
- [ ] **Step 2:** rodar `uv run pytest tests/test_figurinha_modelos.py -n0` → FAIL (módulo não existe).
- [ ] **Step 3:** implementar os modelos e `carregar`.
- [ ] **Step 4:** testes passam. **Step 5:** commit `feat: modelos do baralho do Figurinha`.

### Task 2: Força comparável entre clubes

**Files:** Create `src/geral/games/figurinha/forca.py`; Test `tests/test_figurinha_forca.py`

**Interfaces — Produces:** `BASE_DO_CLUBE: dict[str, int]` = `{"flamengo": 66, "palmeiras": 66, "vasco": 62, "nautico": 56, "abc": 54, "csa": 54}`;
`AMPLITUDE = 22`; `forca_atual(clube: str, percentil: float) -> int` = `round(BASE + AMPLITUDE * percentil)`, limitada a 1–85
(acima de 85 só lenda, cuja força vem do TOML). Calibragem inicial minha; a fatia 2 pode retocar.

- [ ] **Step 1:** testes `test_melhor_do_abc_passa_o_pior_do_flamengo` (`forca_atual("abc", 1) > forca_atual("flamengo", 0)`),
  `test_melhor_do_flamengo_passa_o_melhor_do_abc`, `test_atual_nunca_passa_85`, `test_clube_desconhecido_keyerror`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: força das figurinhas comparável entre clubes`.

### Task 3: Titulares pelas escalações da CBF (puro)

**Files:** Create `src/geral/games/figurinha/importacao.py`; Test `tests/test_figurinha_importacao.py` com `tests/fixtures/cbf_jogo_figurinha.json` (um jogo, recortado do formato real: `mandante`/`visitante` com `id`, `atletas[{apelido, goleiro, entrou_jogando}]`).

**Interfaces — Produces:**
- `class Titular(NamedTuple)`: `nome: str; goleiro: bool; jogos: int`.
- `apelido(texto: str) -> str`: tira o prefixo `^\d+\s*-\s*` e espaços.
- `titulares(jogos: list[dict], clube_cbf_id: str) -> dict[str, Titular]`: chave = `normalize(nome)` (`geral.games.craque.normalize`); conta só `entrou_jogando == "true"` do lado do clube; jogo sem o clube ou sem `atletas` não conta.

- [ ] **Step 1:** testes `test_apelido_sem_numero` (`"09 - Wallyson " → "Wallyson"`), `test_conta_so_quem_comecou`, `test_lado_visitante`, `test_jogo_sem_atletas_ignorado`, `test_goleiro_marcado`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: titulares do ABC e do CSA pelas escalações da CBF`.

### Task 4: Montar o baralho (puro)

**Files:** Modify `src/geral/games/figurinha/importacao.py`; Test `tests/test_figurinha_importacao.py`

**Interfaces — Consumes:** Tasks 1–3; `setea0.modelos.Dados`. **Produces:**
`montar(setea0: Dados, lendas: list[dict], habilidades: dict[str, dict], cbf: dict[str, dict[str, Titular]], posicoes: dict[str, dict[str, Posicao]], ano: int) -> tuple[Baralho, list[str]]`
(o 2º item são os pendentes "abc: Fulano sem posição").

Regras:
- Lenda: cada entrada de `lendas` (`id`, `clube`, `nome`, `posicao`, `forca`) vira carta `lenda` com `habilidades[id]`.
- Atual do 7a0: jogador dos 6 clubes com passagem terminando em `ano-3` ou depois, que não seja lenda;
  `peso = 2` se a passagem chega a `ano-1`, senão 1; `posicao = posicoes[0]`; percentil da `forca` do 7a0 entre os atuais do clube; `habilidade = habilidades.get(id)`.
- Atual da CBF: `Titular` com `jogos >= MIN_TITULAR = 3`, que não case pelo nome normalizado com um atual do 7a0
  do mesmo clube; `id = f"cbf:{clube}:{chave}"`; posição: `GOL` se goleiro, senão `posicoes[clube][chave]`, senão pendente (fica fora);
  `peso = 2`; percentil pelos `jogos` entre os titulares do clube.
- `versao` = sha1 curto do JSON das cartas (como `setea0.importacao`).

- [ ] **Step 1:** testes com um `Dados` mínimo em código: `test_idolo_ativo_e_uma_carta_atual_com_habilidade`, `test_cbf_e_wikipedia_nao_duplicam`, `test_sem_posicao_vira_pendente`, `test_passagem_antiga_fica_fora`, `test_peso_dois_para_2025`, `test_habilidade_sem_carta_falha` (`ValueError` citando o id).
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: montagem do baralho do Figurinha`.

### Task 5: As 48 lendas e as habilidades (dados, escritos por mim)

**Files:** Create `src/geral/games/figurinha/lendas.toml`, `src/geral/games/figurinha/habilidades.toml`; Test `tests/test_figurinha_lendas.py`

- `lendas.toml`: `[[lenda]]` com `id` (Wikidata), `clube`, `nome`, `posicao`, `forca` (86–95), 8 por clube, escolhidas entre `setea0/idolos.toml` e `carreira/lendas.toml`; ao menos 1 goleiro e 1 defensor por clube.
- `habilidades.toml`: `["<id>"]` com `gatilho`, `efeito`, `valor`, `texto`, para as 48 lendas e os ídolos com passagem desde 2023 (Arrascaeta, Pedro, Gabigol, Vegetti, Coutinho, Payet, Estêvão, Wallyson…). Cabeçalho: "RASCUNHO de Claude (2026-12-03): revisar com o dev".

- [ ] **Step 1:** testes `test_oito_lendas_por_clube`, `test_toda_lenda_tem_habilidade`, `test_cada_clube_tem_goleiro_lenda`, `test_ids_das_lendas_existem_no_setea0_ou_na_carreira`.
- [ ] **Steps 2–5:** falha, escreve os TOML, passa, commit `feat: lendas e habilidades do Figurinha`.

### Task 6: Script de importação e o JSON

**Files:** Create `scripts/import_figurinha.py`, `src/geral/games/figurinha/posicoes.toml`, `src/geral/games/figurinha/figurinha.json`; Test `tests/test_figurinha_baralho.py`

- O script percorre Série C e Série D de 2025 e 2026 na CBF (reusa `CBF_PAGE_URL`, `CBF_GAMES_URL`, `COMPETITION`, `PHASE` de `stats/cbf.py`)
  para `abc` (20042) e `csa` (20045), junta os jogos, chama `titulares` e `montar`, grava o JSON e imprime os pendentes.
  `--sugerir` acrescenta os pendentes em `posicoes.toml` com `posicao = ""` para revisão; posição vazia = pendente.
- Rodar, preencher `posicoes.toml` (Wikipédia/ge, à mão) até não sobrar pendente com ≥ 3 jogos, rodar de novo.

- [ ] **Step 1:** testes no JSON real: `test_baralho_abc_csa_atuais` (≥ 15 atuais cada, todos com posição), `test_48_lendas`, `test_carrega_e_valida` (`carregar()` sem erro), `test_versao_bate_com_as_cartas`.
- [ ] **Steps 2–5:** falha, script + dados, passa, commit `feat: baralho do Figurinha com ABC e CSA pela CBF`.

Ao fim: mostrar ao dev a lista das 48 lendas e as habilidades (tabela no chat) para revisão.
