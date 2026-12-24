# Leilão, fatia 1 (motor): plano

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans (execução inline, regra do harness), tarefa a tarefa.

**Goal:** as regras do leilão em Python puro, testadas e calibradas por simulação, sem sala nem tela.
**Architecture:** módulo `geral/games/leilao/` de funções puras (rng por parâmetro), que importa o miolo do Figurinha sem alterá-lo. A sala (fatia 2) só guarda estado, prazo e entrega eventos.
**Tech Stack:** Python 3.12, Pydantic, pytest (xdist), ruff.
**Spec:** `docs/features/leilao.md`

## Global Constraints

- 80 moedas no começo, +30 por rodada, acumula; 3 vidas; no máximo 8 rodadas; 2 a 8 na mesa.
- Lance de +5 ou +10; relógio de 10 s, 6,5 s após lance, 4 s de veredito (os prazos entram na fatia 2; aqui só como constantes).
- Uma venda por pessoa viva, de 4 a 5 (teto da calibragem). Fase de −7 a +7. Entrosamento e habilidades: os do Figurinha.
- Nada em `games/figurinha/` muda. Código, nomes e logs em inglês/padrão da casa; textos em pt-BR.
- Commits `tipo: mensagem`, uma linha, sem escopo e sem coautoria. Antes de cada um: `uv run ruff check . && uv run ruff format --check . && uv run pytest -k "leilao or figurinha"`; a suíte inteira antes do PR.

## Review Focus

- Valor não inteiro (`True`, `"25"`, 25.0) num lance: recusado, sem alterar o lote (tarefa 2).
- Lance de quem já saiu ou já lidera: recusado, nunca sobe contra si mesmo (tarefa 2).
- Oito pessoas: sobram reservas e jogadores para todas as rodadas, sem repetir carta (tarefas 1 e 3).
- Comprado pior que o titular: o time não piora (tarefa 3).
- Força no limite (99 + fase): continua de 1 a 99 (tarefa 1).

### Tarefa 1: baralho da sala e reservas

**Files:** Create `src/geral/games/leilao/__init__.py`, `src/geral/games/leilao/elenco.py`; Test `tests/test_leilao_elenco.py`

**Interfaces — Produces:**
- `FASE = 7`, `TETO_RESERVA = 66`, `VAGAS = ("GOL", "DEF", "MEI", "ATA", "ATA")`
- `vaga_de(carta: Carta) -> str` (ZAG e LAT → `"DEF"`)
- `baralho_da_sala(baralho: Baralho, semente: str) -> Baralho`
- `reservas(baralho: Baralho, usadas: set[str], rng: Random) -> list[Escalado | None]` (não altera `usadas`; quem chama soma)

- [ ] Testes que falham, sobre `dados.carregar()`:
  - `test_fase`: mesma semente → mesmo baralho; semente outra → diferente; toda diferença para a base ≤ 7 e toda força entre 1 e 99, inclusive com uma carta de força 99.
  - `test_reservas`: cinco cartas com `vaga_de` igual a `VAGAS`, todas atuais, força ≤ 66 no baralho recebido, cinco clubes diferentes.
  - `test_reservas_para_oito`: em 50 sementes, 8 times seguidos sem carta repetida. Usa o baralho **antes** da fase.
- [ ] Rodar `uv run pytest tests/test_leilao_elenco.py`: falha por import.
- [ ] Implementar. A fase sai de `Random(f"{semente}:fase")`, um `randint(-7, 7)` por carta. As reservas são sorteadas de novo (até 200 tentativas) quando a escolha trava por clube; esgotadas, aceita clube repetido.
- [ ] Testes passam; commit `feat: elenco do leilão com fase por sala e reservas`.

### Tarefa 2: o lote e os lances

**Files:** Create `src/geral/games/leilao/pregao.py`; Test `tests/test_leilao_pregao.py`

**Interfaces — Consumes:** `JogadaInvalida` de `figurinha.mesa`. **Produces:**
- `INICIO = 80`, `RENDA = 30`, `PASSOS = (5, 10)`, `RELOGIO = timedelta(seconds=10)`, `RELOGIO_LANCE = timedelta(seconds=6.5)`, `VEREDITO = timedelta(seconds=4)`
- `class Lote(BaseModel)`, `frozen`: `carta: str`, `valor: int = 0`, `lider: int | None = None`, `fora: tuple[int, ...] = ()`
- `dar_lance(lote: Lote, jogador: int, valor: int, moedas: int) -> Lote`
- `sair(lote: Lote, jogador: int) -> Lote`
- `decidido(lote: Lote, vivos: Collection[int]) -> bool`
- `veredito(forca: int, valor: int) -> Literal["china", "justo", "caro"]`

- [ ] Testes que falham:
  - `test_dois_lances_iguais`: do lote vazio, `dar_lance(l, 0, 5, 80)` lidera; `dar_lance(novo, 1, 5, 80)` → `JogadaInvalida` e o lote segue `(5, 0)`.
  - `test_passos`: sobre 20, só 25 e 30 valem; 20, 27, 35 e −5 → `JogadaInvalida`.
  - `test_valor_estranho`: `True`, `"25"`, `25.0` → `JogadaInvalida`.
  - `test_sem_moeda`: 25 com 24 moedas → `JogadaInvalida`; com 25, vale.
  - `test_quem_lidera_ou_saiu_nao_da_lance`; `test_quem_lidera_nao_sai`; `sair` duas vezes = uma.
  - `test_decidido`: só o líder dentro → `True`; todos fora sem líder → `True`; líder e mais um → `False`; um só dentro e sem lance → `False`.
  - `test_veredito`: valor justo = `max(5, (forca - 54) * 1.5)`; pago < 60% dele → `china`; > 135% → `caro`; senão `justo`.
- [ ] Ver falhar, implementar, ver passar; commit `feat: lote e lances do leilão`.

### Tarefa 3: vendas da rodada e contratação

**Files:** Modify `elenco.py`; Test `tests/test_leilao_elenco.py`

**Interfaces — Produces:**
- `vendas_da_rodada(baralho: Baralho, usadas: set[str], vivos: int, rng: Random) -> list[str]`
- `forca_total(time: list[Escalado | None], baralho: Baralho) -> float` (soma dos quatro setores de `setores(time, [None] * 5, baralho)`)
- `contratar(time: list[Escalado | None], carta: Carta, baralho: Baralho) -> tuple[list[Escalado | None], bool]`

- [ ] Testes que falham:
  - `test_vendas`: 2, 4 e 8 vivos → 4, 4 e 5 cartas, sem repetir nem usar `usadas`; em cada bloco de quatro, um DEF, um MEI, um ATA e um GOL ou ATA.
  - `test_lendas_nas_vendas`: em 2 mil vendas, de 20% a 30% são lendas.
  - `test_oito_rodadas_com_oito`: 40 reservas + 40 vendas, sem repetir.
  - `test_contratar`: entra na vaga da posição que mais aumenta `forca_total`; goleiro só na vaga 0; se nenhuma troca aumenta, devolve o mesmo time e `False`; não altera a lista recebida.
  - `test_contratar_pelo_entrosamento`: uma carta pouco mais fraca que completa três do clube entra.
- [ ] Ver falhar, implementar (25% de chance de lenda por venda), ver passar; commit `feat: vendas da rodada e contratação do leilão`.

### Tarefa 4: robôs

**Files:** Create `src/geral/games/leilao/bot.py`; Test `tests/test_leilao_bot.py`

**Interfaces — Produces:**
- `class Perfil(NamedTuple)`: `nome: str`, `gasto: float`, `ruido: int`, `blefe: float`
- `PERFIS = (Perfil("Bot Zezé", 0.92, 9, 0.05), Perfil("Bot Tião", 1.2, 14, 0.2), Perfil("Bot Lelé", 0.95, 4, 0.3))` (os da demo)
- `limite_do_bot(carta: Carta, time: list[Escalado | None], moedas: int, perfil: Perfil, baralho: Baralho, rng: Random) -> int`

- [ ] Testes que falham: limite múltiplo de 5, entre 0 e as moedas, em 500 sorteios; com `ruido=0, blefe=0`, carta que não melhora o time → 0 e craque vale mais que carta mediana; mesma semente → mesmo limite.
- [ ] Implementar: estima a força (base + ruído uniforme), mede o ganho de `forca_total` com `contratar`, limite = ganho × 1,6 × gasto × uniforme(0,85, 1,15). No blefe, o limite é no mínimo 40% do valor justo da estimativa, para encarecer.
- [ ] Ver passar; commit `feat: robôs do leilão`.

### Tarefa 5: confrontos e calibragem

**Files:** Create `src/geral/games/leilao/torneio.py`, `tests/leilao_simulado.py`; Test `tests/test_leilao_torneio.py`, `tests/test_leilao_calibragem.py`

**Interfaces — Consumes:** `parear`, `aplicar`, `campeao` do Figurinha e as tarefas 1 a 4. **Produces:**
- `confrontos(vivos: list[int], anterior: dict[int, int], folgou: int | None, rng: Random) -> tuple[list[tuple[int, int]], int | None]`
- só para testes: `jogar(perfis: list[Perfil], semente: int) -> Resultado` com `campeao: int`, `rodadas: int`, `segundos: float`

- [ ] `test_folga_nao_se_repete`: com 3, 5 e 7 vivos, 200 sementes, quem folgou joga na seguinte; ninguém aparece duas vezes; número par → folga `None`.
- [ ] `jogar` faz leilão inglês instantâneo (vence o maior limite, paga o segundo + 5, até o próprio limite). Tempo por venda = 6,5 s + 1,5 s por lance + 4 s; por rodada, + 15 s de partida.
- [ ] `test_saber_ajuda`: ruído 2 contra três de ruído 20, 1.500 partidas → vence ≥ 30%.
- [ ] `test_iguais`: quatro iguais, 1.500 partidas → cada um entre 20% e 30%.
- [ ] `test_guardar_dinheiro_nao_compensa`: `gasto=0.5` contra três normais → vence ≤ 15%.
- [ ] `test_duracao`: mediana ≤ 10 min com 4 e ≤ 15 min com 8.
- [ ] Se uma meta falhar, ajustar constantes nossas (renda, 1,6, vendas por rodada, prazos), nunca a meta nem o Figurinha; registrar o valor novo na página da feature. A calibragem inteira roda em menos de 1 min: se passar, dividir em testes que o xdist paraleliza, sem baixar o número de partidas.
- [ ] Commit `feat: confrontos e calibragem do leilão`; suíte inteira, revisão em contexto limpo e PR `feat: motor do leilão` (sem linha de atribuição).

## Fora desta fatia

Prazos correndo, eventos, segredo da força, quedas, súmula e flag: fatia 2, com plano próprio.
