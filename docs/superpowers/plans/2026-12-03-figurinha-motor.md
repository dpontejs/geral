# Figurinha, fatia 2 (motor): plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O jogo inteiro em Python puro: loja e mesa de cada jogador, fusão de repetidas, força do
time, simulação da partida com as habilidades, vidas/pareamento/campeão e os bots.

**Architecture:** Estado explícito em modelos pydantic (`Mesa`, `Partida`) e funções puras que
devolvem o estado novo; todo sorteio vem de `Random(f"{semente}:...")`, reproduzível como no 7a0.
A sala (fatia 3) guarda as mesas e chama estas funções; nada aqui sabe de rede ou de tempo real.

**Tech Stack:** Python 3.12, pydantic, pytest. **Spec:** `docs/features/figurinha.md` (Regras, Contratos).

## Global Constraints

- Commits `tipo: descrição` sem escopo, uma linha, sem trailer; um por task.
- Números de regra da spec: 10 moedas por rodada (sobra não acumula), loja de 5, carta 3, venda 1,
  troca 1, banco 3, time 5 (o 1º é o goleiro), 3 iguais → ★2 → ★3, 5 vidas, até 8 rodadas.
- Erro de jogada = `JogadaInvalida` (a de `setea0.modelos`, reexportada); a fatia 3 vira 409.
- Nada em `static/`, `garrincha/`, `web/` (o PR do bloqueio do Garrincha está aberto).
- Calibragem é minha e fica em constantes no topo de cada módulo.

## Review Focus

- Comprar a 3ª igual com o banco e o time cheios funde em vez de dar "sem vaga" → Task 1.
- Time com vaga vazia (só 3 cartas) joga sem quebrar; time vazio perde todos os lances → Task 3.
- `anula_atacante` contra time sem atacante não deixa força negativa → Task 2.
- Empate nos pênaltis não fica infinito (morte súbita com limite, desempate por sorteio) → Task 3.
- Número ímpar de vivos sempre dá exatamente um fantasma e nunca o mesmo jogador duas vezes na rodada → Task 4.

---

### Task 1: Mesa, loja e fusão (`games/figurinha/mesa.py`)

**Interfaces — Produces:**
- `class Escalado(BaseModel, frozen)`: `carta: str; estrelas: Literal[1, 2, 3] = 1`.
- `type Vaga = tuple[Literal["time", "banco"], int]`.
- `class Mesa(BaseModel)`: `moedas: int; loja: list[str | None]` (5; None = comprada); `trocas: int;
  time: list[Escalado | None]` (5; índice 0 = goleiro); `banco: list[Escalado | None]` (3).
- `oferta(baralho, semente: str, rodada: int, jogador: int, trocas: int) -> list[str]`: 5 ids sorteados por `peso`,
  sem repetir na mesma oferta; lendas só a partir da rodada 2 (`RODADA_DAS_LENDAS = 2`).
- `nova_rodada(mesa, baralho, semente, rodada, jogador) -> Mesa`: moedas = 10, trocas = 0, loja nova; time e banco ficam.
- `comprar(mesa, i: int) -> Mesa`: custa 3; vai para a 1ª vaga livre do banco, senão do time; antes de
  exigir vaga, se já há duas iguais com mesma estrela, funde (as 3 viram uma com +1 estrela na vaga da
  mais antiga, time antes do banco; ★2 em cascata até ★3).
- `vender(mesa, vaga: Vaga) -> Mesa` (+1), `trocar_loja(mesa, baralho, semente, rodada, jogador) -> Mesa` (−1), `mover(mesa, de: Vaga, para: Vaga) -> Mesa` (troca as duas vagas).
- `nova_mesa() -> Mesa` (0 moedas, vazia; a 1ª `nova_rodada` dá as moedas).

- [ ] **Step 1:** testes em `tests/test_figurinha_mesa.py`: `test_loja_reproduzivel`, `test_loja_sem_lenda_na_rodada_1`,
  `test_loja_sem_repetir`, `test_comprar_custa_3_e_vai_para_o_banco`, `test_compra_sem_moeda_falha`, `test_comprada_some_da_loja`,
  `test_sem_vaga_falha`, `test_tres_iguais_viram_estrela`, `test_terceira_igual_funde_com_tudo_cheio`, `test_cascata_ate_tres_estrelas`,
  `test_vender_devolve_1`, `test_trocar_custa_1_e_muda_a_loja`, `test_mover_troca_vagas`, `test_nova_rodada_dez_moedas_sem_acumular`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: mesa e loja do Figurinha com fusão de repetidas`.

### Task 2: Força do time (`games/figurinha/forca_do_time.py`)

**Interfaces — Consumes:** `Escalado`, `Baralho`. **Produces:**
- `class Setores(BaseModel)`: `goleiro: float; defesa: float; meio: float; ataque: float; ativas: list[str]` (ids com habilidade em jogo).
- `setores(time: list[Escalado | None], adversario: list[Escalado | None], baralho) -> Setores`.

Regras (constantes): força da carta + `ESTRELA = 8` por estrela acima de 1 (teto 99). Vaga 0 é o
goleiro: carta GOL vale a força; de linha vale ×0,5. Linha: ZAG/LAT → defesa, MEI → meio, ATA → ataque;
GOL na linha soma ×0,5 na defesa. Entrosamento: 3+ do mesmo clube em campo → `ENTROSAMENTO = 4` a cada
uma delas no seu setor; 3+ lendas em campo → +4 a cada lenda (3+ atuais não conta: seria sempre).
Habilidades fixas: `sempre` (e `entrosado`, se o clube estiver entrosado) com efeito ataque/meio/defesa somam `valor`
no setor; `contagia` soma `valor` a cada outra carta do mesmo clube; `anula_atacante` tira `valor`×2 do
ataque adversário (mínimo 0). As demais (gatilho de momento) ficam para a simulação.

- [ ] **Step 1:** `tests/test_figurinha_forca_do_time.py`: `test_linha_no_gol_vale_metade`, `test_estrela_soma_8`,
  `test_setor_pela_posicao`, `test_entrosamento_de_clube`, `test_tres_atuais_nao_entrosam`, `test_tres_lendas_entrosam`,
  `test_habilidade_sempre_soma_no_setor`, `test_contagia_os_do_clube`, `test_anula_nao_fica_negativo`, `test_vaga_vazia_conta_zero`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: força do time do Figurinha por setor`.

### Task 3: Simulação da partida (`games/figurinha/partida.py`)

**Interfaces — Consumes:** `setores`. **Produces:**
- `class Lance(BaseModel)`: `minuto: int; time: Literal[0, 1]; tipo: Literal["gol", "defesa", "trave"]; origem: Literal["jogada", "falta", "penalti"]; autor: str | None; goleiro: str | None; habilidade: str | None`.
- `class Partida(BaseModel)`: `placar: tuple[int, int]; lances: list[Lance]; penaltis: tuple[int, int] | None; vencedor: Literal[0, 1]`.
- `simular(a, b, baralho, rng: Random) -> Partida`.

Algoritmo (constantes no topo): `MOMENTOS = 5` minutos sorteados em 1–90, ordenados. Cada momento é
do time 0 com chance `meio0 / (meio0 + meio1)` (time vazio: nunca). Origem: falta 15%, pênalti 5%,
senão jogada; `lance_extra` (falta/penalti/perdendo/segundo_tempo/sempre) acrescenta momentos do dono
quando o gatilho vale. Chance de gol: jogada `clamp(0.32 × 2·atq/(atq+def) × (130 − gol)/50, 0.05, 0.85)`;
falta 0,25 × fator do goleiro; pênalti 0,75. `perdendo`/`segundo_tempo` com efeito de setor somam `valor`
no ataque/meio/defesa só naquele momento. `defende_penalti` defende os `valor` primeiros pênaltis contra (vira "defesa").
Fora do gol: 30% "trave", senão "defesa". Autor = atacante sorteado por força (MEI se não houver ATA);
habilidade = id cuja habilidade mudou o lance. Empate: 5 pênaltis cada (cobradores na ordem do time,
sem o goleiro), depois morte súbita até 10 rodadas, depois sorteio.

- [ ] **Step 1:** `tests/test_figurinha_partida.py`: `test_reproduzivel`, `test_calibragem` (10 mil partidas de times
  iguais: média 1–4 gols, vitórias do time 0 entre 45% e 55%), `test_sem_goleiro_leva_mais_gol` (sofre ≥ 1,5×),
  `test_time_vazio_perde`, `test_defende_penalti_dispara`, `test_falta_extra_do_zico`, `test_empate_vai_aos_penaltis`,
  `test_penaltis_terminam`, `test_lendas_vencem_atuais_fracos` (≥ 80%).
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: simulação da partida do Figurinha com habilidades`.

### Task 4: Vidas, pareamento e campeão (`games/figurinha/torneio.py`)

**Produces:** `VIDAS = 5; RODADAS = 8`.
- `parear(vivos: list[int], anterior: dict[int, int], rng) -> list[tuple[int, int | None]]`: pares sorteados evitando repetir
  o adversário da rodada anterior quando houver outra opção; ímpar → o que sobra enfrenta `None` (fantasma).
- `aplicar(vidas: list[int], jogos: list[tuple[int, int | None]], partidas: list[Partida]) -> list[int]`: perdedor −1 (contra fantasma também).
- `campeao(vidas: list[int], rodada: int, saldos: list[int]) -> int | None`: único vivo; ou depois da rodada 8 quem tem mais vida, depois saldo, depois o menor índice.

- [ ] **Step 1:** `tests/test_figurinha_torneio.py`: `test_impar_ganha_um_fantasma`, `test_ninguem_joga_duas_vezes`,
  `test_evita_repetir_adversario`, `test_perdedor_perde_vida`, `test_ultimo_de_pe_campeao`, `test_oito_rodadas_mais_vida`,
  `test_empate_de_vida_vai_pro_saldo`, `test_sem_campeao_no_meio`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: vidas, pareamento e campeão do Figurinha`.

### Task 5: Bots (`games/figurinha/bot.py`)

**Produces:** `jogar_loja(mesa, baralho, nivel: Literal["facil", "dificil"], rng, semente, rodada, jogador) -> Mesa`.
`facil`: compra ao acaso enquanto der e põe as cartas no time. `dificil`: escolhe o clube com mais
cartas suas e prefere esse clube e cartas que fundem; garante um GOL na vaga 0; com tudo cheio vende
a mais fraca para comprar uma mais forte; troca a loja uma vez se nada servir.

- [ ] **Step 1:** `tests/test_figurinha_bot.py`: `test_bot_nunca_faz_jogada_invalida` (8 rodadas, 50 sementes),
  `test_dificil_poe_goleiro`, `test_dificil_vence_facil` (200 torneios de 2: ≥ 65%).
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: bots fácil e difícil do Figurinha`.

Ao fim: atualizar `docs/features/figurinha.md` (contratos `Lance`/`Partida` reais, ação `mover` no lugar de `escalar`).
