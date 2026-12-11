# Entrada de time Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Registro único de "o time X está neste jogo?", teste que falha listando o que falta e página `/revisao/times` para o dono revisar cada time.

**Architecture:** `src/geral/presenca.py` lê direto os arquivos de dados de cada jogo (tomllib, Path.exists, regex no JS), sem passar pelos carregadores dos jogos. `presenca.toml` guarda dispensas com motivo. A página reaproveita `review_owner` de `/revisao` e `montarJogador`/`vestirJogador` de `boneco-3d.js`.

**Tech Stack:** Python 3.12, FastAPI, Jinja2, pytest, Three.js (já no projeto).

**Spec:** `docs/features/entrada-de-time.md`

## Global Constraints

- Commits: `tipo: frase única em pt-BR`, sem escopo, sem coautoria.
- Código e nomes em inglês ou no português já usado no módulo vizinho (os jogos usam português: seguir).
- Times = todas as chaves de `teams.toml`, inclusive `listed = false`.
- Dispensa sem motivo (texto vazio) é erro.
- Nenhum dado inventado para fechar um ❌: preencher com fonte ou dispensar com motivo.

## Review Focus

- Time com slug com hífen (`america-rn`, como os elencos do 7a0): a regex do JS precisa aceitar `"america-rn":` entre aspas → teste em Task 1.
- Prancheta: nome do time com acento ou caixa diferente da palavra ("Náutico") → comparar com `team.name` exato e com o slug normalizado; teste em Task 1.
- Dispensa para slug ou item que não existe (erro de digitação esconde nada) → carga levanta erro; teste em Task 1.
- Página com time sem edição nenhuma → mostra "nunca saiu", sem 500; teste em Task 2.
- Token vencido/de outro propósito → 404 como `/revisao`; teste em Task 2.

---

### Task 1: Registro, dispensas e testes de completude

**Files:**
- Create: `src/geral/presenca.py`, `src/geral/presenca.toml`
- Test: `tests/test_presenca.py`
- Modify (conforme os ❌ reais): os arquivos de dados dos jogos ou `presenca.toml`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Item: nome: str; jogos: tuple[str, ...]; tem: Callable[[str], bool]; detalhe: Callable[[str], list[str]] | None = None` (`jogos`, não `jogo`: o uniforme serve Mano e Garrincha)
  - `ITENS: tuple[Item, ...]`, `NAO_POR_TIME: dict[str, str]` (pasta de `games/` → motivo)
  - `carregar_dispensas(path: Path = DISPENSAS) -> dict[tuple[str, str], str]` ((slug, item.nome) → motivo)
  - `estado(slug: str) -> list[tuple[Item, str]]` com `"ok" | "falta" | "dispensado"`
  - `faltas(slugs: Iterable[str] | None = None) -> list[tuple[str, str]]` (padrão: `load_teams()`)
  - Todas as funções aceitam `raiz: Path = PACOTE` (`src/geral`) para os testes apontarem para uma árvore em `tmp_path`.

Itens (nome exato → regra):
| Nome | jogos | tem(slug) |
|---|---|---|
| `Marca` | newsletter | `static/<slug>/{icon-512,logo-email,og-image}.png` existem |
| `Escudo 16-bit` | mano, garrincha | `static/geral/escudos-16bit/<slug>.png` |
| `Uniforme 3D` | mano, garrincha, figurinha | chave do slug em `KIT_COR`, no objeto de uniformes e em `GOLEIROS` de `boneco-3d.js` |
| `Estádio` | mano, garrincha | chave em `ESTADIO_DO_TIME` (`visual-jogador.js`) |
| `Cores da torcida` | mano, garrincha | chave em `CORES_TIME` |
| `Craque do dia` | craques | `games/craques/<slug>.toml` |
| `Figurinha: força` | figurinha | slug em `[base]` de `figurinha/clubes.toml` |
| `Figurinha: lendas` | figurinha | algum `[[lenda]]` com `clube = slug`; detalhe: nomes |
| `7a0: edição` | setea0 | `[edicao.<slug>]` em `chaves.toml` com `publicado = true` |
| `7a0: elenco` | setea0 | `setea0/elencos/<slug>.toml` |
| `7a0: ídolos` | setea0 | tabela `[<slug>]` em `idolos.toml`; detalhe: nomes do comentário |
| `Carreira: clube` | carreira | `[[clube]]` com `time = slug` em `carreira/mundo.toml` |
| `Prancheta: palavra` | prancheta | `[[palavra]]` `tipo = "clube"` com `texto == team.name` |

`NAO_POR_TIME = {"velha": "clubes genéricos da Série A, não os da Geral"}`.

Regex do JS: dentro do bloco `const NOME = {` … `};` (ou o `export const`), chave `^\s*"?<slug>"?\s*:`. Comentário `shortcut:` da página do desenho.

- [ ] **Step 1: Testes que falham** em `tests/test_presenca.py`, com árvore mínima em `tmp_path` (copiar os formatos acima):
  - `test_falta_aparece_com_nome`: sem a palavra do time → `("timeteste", "Prancheta: palavra") in faltas(["timeteste"], raiz=...)`.
  - `test_item_completo_some_das_faltas`: com tudo presente → `faltas(["timeteste"], raiz=...) == []`.
  - `test_slug_com_hifen_no_js`: `"america-rn": {...}` em `ESTADIO_DO_TIME` → item ok.
  - `test_dispensa_tira_da_falta_e_marca_dispensado`.
  - `test_dispensa_sem_motivo_falha`, `test_dispensa_de_item_inexistente_falha` → `ValueError`.
  - `test_todo_jogo_registrado`: `{p.name for p in (PACOTE/"games").iterdir() if p.is_dir() and p.name != "__pycache__"} <= {j for i in ITENS for j in i.jogos} | NAO_POR_TIME.keys()`.
  - `test_todo_time_em_todo_item`: `faltas() == []` no repositório real (mensagem do assert: a lista).
- [ ] **Step 2:** `uv run pytest tests/test_presenca.py -n0` → FAIL (módulo não existe).
- [ ] **Step 3:** Implementar `presenca.py` e um `presenca.toml` vazio com o cabeçalho explicando o formato `[dispensa."<item>"] <slug> = "<motivo>"`.
- [ ] **Step 4:** Rodar de novo: tudo passa menos `test_todo_time_em_todo_item`, que lista os ❌ reais (esperado: Craque do dia do CSA, e o que mais aparecer).
- [ ] **Step 5: Parar e mostrar a lista ao dev.** Para cada ❌: ele diz preencher (fonte) ou dispensar (motivo). Aplicar só o que ele decidir.
- [ ] **Step 6:** `uv run ruff check . && uv run ruff format --check . && uv run pytest` → verde.
- [ ] **Step 7: Commit** `feat: registro de presença dos times nos jogos com teste de completude`

### Task 2: Página `/revisao/times` e roteiro

**Files:**
- Modify: `src/geral/web/app.py` (rota ao lado de `/revisao`, ~linha 1413)
- Create: `src/geral/web/templates/revisao_times.html.j2`, `src/geral/static/geral/revisao-times.js`, `docs/novo-time.md`
- Test: `tests/test_web_revisao_times.py` (fixtures `owner`/`link` como em `tests/test_web_revisao.py`)

**Interfaces:**
- Consumes: `estado(slug)`, `Item.detalhe` (Task 1); `review_owner`, `not_found`, `store.latest_edition(team)`; `ESPN_LOGO_URL`, `Team.crest_url`.
- Produces: `GET /revisao/times?t=<token>` → 200 HTML, `cache-control: no-store`, `referrer-policy: no-referrer` (mesmos cabeçalhos de `/revisao`).

- [ ] **Step 1: Testes que falham:**
  - `test_revisao_times_so_dono`: sem `t` e com `link(purpose="outro")` → 404; com `link()` → 200 e `"Náutico" in text` e `"ABC" in text`.
  - `test_revisao_times_mostra_falta`: monkeypatch de `estado` com uma falta → `"❌" in text and "Prancheta: palavra" in text`.
  - `test_revisao_times_sem_edicao`: store vazio → `"nunca saiu" in text`.
- [ ] **Step 2:** rodar → FAIL (404 na rota).
- [ ] **Step 3:** Rota + template. Por time (`catalog` sem a edição geral): nome, escudo ESPN (`crest_url` ou `ESPN_LOGO_URL`) e 16-bit lado a lado, tabela item/jogos/✅❌➖ com motivo da dispensa, lendas e ídolos (detalhe), link `/t/<slug>/edicao` e data da última edição ou "nunca saiu", e um `<canvas data-time="<slug>">`. `revisao-times.js` monta casa e fora com `montarJogador`/`vestirJogador`, girando devagar, só quando o canvas entra na tela (IntersectionObserver: são 6+ cenas).
- [ ] **Step 4:** testes passam.
- [ ] **Step 5:** Link para `/revisao/times` no topo de `revisao.html.j2`.
- [ ] **Step 6:** `docs/novo-time.md` (até ~30 linhas): o que o dev traz (cores, uniforme, estádio, fontes da série, lendas), ordem (`teams.toml` com `listed = false` → `uv run pytest tests/test_presenca.py` aponta o resto → scripts `import_*` de cada jogo → `/revisao/times` → aprovar → `listed = true`). Linkar no `AGENTS.md` numa linha.
- [ ] **Step 7: Verificação real:** subir o app local, abrir `/revisao/times` com token, roteiro de navegador que confere com asserts (uma seção por time, canvas com pixels não vazios) e fotos celular/desktop; mostrar ao dev antes do commit.
- [ ] **Step 8:** portões verdes → commit `feat: página de revisão dos times com presença nos jogos, escudos e uniforme 3D` → PR.
