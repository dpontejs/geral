# Garrincha, fatia 2: regras, bot e calibragem — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a regra pura do Garrincha (duelo, posse, finalização com o bônus de chegar limpo) e o bot em 3 níveis, calibrados, sem sala nem tela.

**Architecture:** pacote novo `src/geral/games/garrincha/` (`tipos.py`, `regras.py`, `bot.py`) sobre a regra do Mano a Mano. A finalização é o pênalti de `mano.regras.resolver`, com o novo `faixa_extra` (padrão 0, o Mano a Mano não muda). A disputa (5 posses por lado e morte súbita) é a `Disputa` do Mano a Mano, reaproveitada sem cópia.

**Tech Stack:** Python 3.12, Pydantic, pytest.

**Spec:** `docs/features/garrincha.md` (PR #133): seções "Regras" e "Contratos".

## Global Constraints

- Lados vistos pelo atacante. `Drible = esquerda | direita | caneta`, `Bote = esquerda | direita | de_pe`, `Passagem = rouba | apertado | limpo | estilo`.
- Tabela: bote no lado do drible → `rouba`; bote no outro lado → `limpo`; `de_pe` × lado → `apertado`; bote (qualquer) × caneta → `estilo`; `de_pe` × caneta → `rouba`.
- 2 duelos por posse (`DUELOS = 2`); `FAIXA_LIMPO = 60`, somada à faixa só quando todos os duelos da posse foram `limpo` ou `estilo`.
- Na finalização não existe cavadinha nem saída do goleiro (`saida=False`).
- Mano a Mano inalterado: `resolver` sem `faixa_extra` dá exatamente os mesmos lances (mesma semente).
- AGENTS.md: commits sem escopo, pt-BR, uma linha; portões antes de commitar.

## Review Focus

- Posse com `rouba` no 1º duelo não tem 2º duelo nem chute: `test_posse_acaba_no_roubo`.
- Um chute com `cavadinha=True` chegando à finalização (cliente ou bot) é recusado, não vira o voo do Mano: `test_finalizar_recusa_cavadinha`.
- Bot sem histórico (primeira posse) não quebra em nenhum nível: `test_bot_sem_historico`.
- Duelos vazios ou mais de 2 duelos passados a `finalizar` são recusados (`ValueError`): coberto em `test_finalizar_recusa_posse_incompleta`.

---

### Task 1: Faixa extra no pênalti do Mano a Mano

**Files:**
- Modify: `src/geral/games/mano/regras.py` (`resolver`, `_onde_no_penalti`, `_erro`)
- Test: `tests/test_mano_regras.py`

**Interfaces:**
- Produces: `resolver(chute, defesa, rng, *, barreira=None, posicao=None, faixa_extra: int = 0) -> Lance`; `faixa_extra` alarga a faixa do pênalti (não a da falta nem a da cavadinha).

- [ ] **Step 1:** Testes:
  - `test_faixa_extra_alarga_o_penalti`: `Chute(alvo=(90, 300), barra=500 + faixa_boa((90,300), False)//2 + 20)` → `_erro(..)` > 0 sem extra e == 0 com `faixa_extra=60`; o `resolver` com extra e com o mesmo `Random(1)` não sobe a bola (`onde[1]` igual ao da mira dentro de `RUIDO`).
  - `test_sem_faixa_extra_os_lances_de_sempre`: 2000 chutes e defesas aleatórios com `Random(5)`: a lista de `Lance` de `resolver(...)` é igual à de `resolver(..., faixa_extra=0)`.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_mano_regras.py -k faixa_extra` → FAIL (`unexpected keyword`).
- [ ] **Step 3:** O parâmetro desce até `_erro(chute, falta, faixa_extra=0)`, somado a `largura` só quando `not falta and not chute.cavadinha`.
- [ ] **Step 4:** `uv run pytest -n0 tests/test_mano_regras.py tests/test_mano_calibragem.py` → PASS.
- [ ] **Step 5:** Commit `feat: faixa extra opcional no pênalti para o bônus do Garrincha`.

### Task 2: Tipos e regras do Garrincha

**Files:**
- Create: `src/geral/games/garrincha/__init__.py`, `tipos.py`, `regras.py`
- Test: `tests/test_garrincha_regras.py`

**Interfaces:**
- Consumes: `resolver(..., faixa_extra=...)` (Task 1); `geral.games.mano.tipos.Chute, Defesa, Lado, Lance`.
- Produces (`tipos.py`): `Drible`, `Bote`, `Passagem` (Literals acima); `class Duelo(BaseModel): drible: Drible; bote: Bote; passagem: Passagem`; `class Posse(BaseModel): atacante: int; duelos: list[Duelo]; chute: Lance | None = None`.
- Produces (`regras.py`): `DUELOS = 2`, `FAIXA_LIMPO = 60`, `duelar(drible: Drible, bote: Bote) -> Passagem`, `fase_da_posse(duelos: list[Duelo]) -> Literal["duelo", "chute", "fim"]`, `chegou_limpo(duelos: list[Duelo]) -> bool`, `finalizar(chute: Chute, lado: Lado, duelos: list[Duelo], rng: Random) -> Lance`.

- [ ] **Step 1:** Testes:
  - `test_duelo_tabela`: os 9 pares do Global Constraints, parametrizados.
  - `test_posse_acaba_no_roubo`: `[rouba]` → `"fim"`; `[]` e `[limpo]` → `"duelo"`; `[limpo, apertado]` → `"chute"`; `[limpo, rouba]` → `"fim"`.
  - `test_limpo_alarga_a_faixa`: barra 20 acima da faixa normal no canto `(90, 300)`; com `[limpo, estilo]`, `finalizar` não isola nem sobe (mesmo `onde` que barra 500, a menos do ruído, com o mesmo `Random`); com `[limpo, apertado]`, sobe (`onde[1]` maior).
  - `test_finalizar_sem_saida`: o `Lance` tem `defesa.saida is False` e `defesa.lado == lado`.
  - `test_finalizar_recusa_cavadinha`: `ValueError`.
  - `test_finalizar_recusa_posse_incompleta`: `duelos` com `fase_da_posse != "chute"` → `ValueError`.
  - `test_calibragem_aleatoria`: 10 000 posses com `Random(11)`, os dois lados uniformes e chute uniforme (`alvo` e `barra` em 0–1000) → gols por posse entre 0,20 e 0,30.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_garrincha_regras.py` → FAIL (módulo não existe).
- [ ] **Step 3:** Implemente `tipos.py` e `regras.py`.
- [ ] **Step 4:** `uv run pytest -n0 tests/test_garrincha_regras.py` → PASS.
- [ ] **Step 5:** Commit `feat: regras do Garrincha, duelo de drible, posse e finalização com bônus de chegar limpo`.

### Task 3: Bot do Garrincha

**Files:**
- Create: `src/geral/games/garrincha/bot.py`
- Test: `tests/test_garrincha_bot.py`

**Interfaces:**
- Consumes: Task 2; `geral.games.mano.bot.chutar, defender`; `Nivel` do Mano.
- Produces: `driblar(nivel: Nivel, duelos: list[Duelo], rng: Random) -> Drible`, `marcar(nivel: Nivel, duelos: list[Duelo], rng: Random) -> Bote`, `chutar(nivel, chutes: list[Lance], rng) -> Chute` (nunca cavadinha), `defender(nivel, chutes: list[Lance], rng) -> Lado`. `duelos` = todos os duelos da partida até agora, em ordem (o bot lê as escolhas do humano neles).

Comportamento: `facil` uniforme. `medio`: mania por partida, como `_mania` do Mano (uma opção preferida por `rng` e por papel, escolhida com `P_MANIA = 0.6`). `dificil`, lendo as 3 últimas do humano (`JANELA = 3`):
- **Marcando:** 2 ou mais canetas → `de_pe` com 0,9. Senão, com `P_LEITURA = 0.75`, bote no lado de drible mais frequente.
- **Driblando:** com 0,75, contra o bote mais frequente do humano: contra `de_pe`, um lado ao acaso; contra bote num lado, o outro lado ou caneta, ao acaso.
- **Senão:** uniforme.
- **Finalização:** o bot do Mano. Se ele cavar, refaça o alvo uniforme e mantenha a barra.

- [ ] **Step 1:** Testes:
  - `test_bot_dificil_le_a_caneta`: o histórico com o humano driblando `[caneta, esquerda, caneta]` → em 1000 sorteios, `marcar("dificil", ...) == "de_pe"` em ≥ 80%.
  - `test_bot_dificil_pune_quem_repete_o_bote`: humano sempre `bote esquerda` por 5 posses → o bot driblando passa (`duelar != rouba`) em ≥ 85%, contra ~67% do `facil`.
  - `test_bot_medio_tem_mania`: num mesmo `rng`, a opção mais frequente em 200 sorteios aparece em ≥ 60%.
  - `test_bot_sem_historico`: os 4 papéis × 3 níveis com listas vazias devolvem valores válidos.
  - `test_bot_nunca_cava`: 2000 `chutar("dificil", [], rng)` sem `cavadinha`.
- [ ] **Step 2:** `uv run pytest -n0 tests/test_garrincha_bot.py` → FAIL.
- [ ] **Step 3:** Implemente `bot.py`.
- [ ] **Step 4:** Portões completos (`uv run ruff check . && uv run ruff format --check . && uv run pytest`) → PASS.
- [ ] **Step 5:** Commit `feat: bot do Garrincha em três níveis` e PR em pt-BR, sem atribuição de IA.
