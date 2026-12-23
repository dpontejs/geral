# Ingressos por treino no Hachibu: plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** cada atividade registrada no Hachibu credita 15 ingressos na Geral, até 30 por data de treino, com aviso na visita seguinte.

**Architecture:** o vínculo mora na Geral, criado por um link assinado que parte do Hachibu. O Hachibu manda um webhook por treino, numa thread, sem reenvio; a Geral credita no livro-razão que já existe.

**Tech Stack:** FastAPI, SQLite e Jinja (Geral); FastAPI, httpx e React (Hachibu); Ansible (infra).

**Spec:** `docs/features/ingressos-hachibu.md`

## Global Constraints

- 15 por atividade; teto 30 por data do treino; paga da data da ligação (dia de Brasília) em diante.
- Ticket vence em 10 min. Formato: `<c>.<a>`, com `c` = base64url sem `=` do JSON `{"aluno": int, "email": str, "vence": epoch}` e `a` = HMAC-SHA256 em hex de `c`, chave `HACHIBU_SECRET`.
- Vetor de teste, igual nos dois repositórios (segredo `"s" * 32`, aluno 7, `d•••@gmail.com`, vence 4102444800): `eyJhbHVubyI6NywiZW1haWwiOiJkXHUyMDIyXHUyMDIyXHUyMDIyQGdtYWlsLmNvbSIsInZlbmNlIjo0MTAyNDQ0ODAwfQ.f3e20e70ada1fbf1cca943b33c9cc9c8af9d9b6106caa4dd0e61c8a8319ec3f7`
- Sem `HACHIBU_SECRET` e o endereço do outro app, rotas e botão não existem.
- Commits em pt-BR, sem escopo e sem coautoria. Um PR por repositório, contra a `main`. Telas aprovadas pelo dono antes do merge.

## Review Focus

- Dois avisos no mesmo instante com o dia em 15: não passam de 30 (Tarefa 1).
- Conta da Geral apagada: vínculo some, aviso seguinte responde 204 e não credita (Tarefa 1).
- Crédito que chega com o aviso aberto: aparece no próximo, não some (Tarefa 1).
- App instalado no iPhone: a Geral abre em outra janela; ao voltar, o Perfil precisa reler o vínculo (Tarefa 5).
- Coach numa thread sem requisição: o webhook sai mesmo assim (Tarefa 4).

---

## PR 1: Geral (`~/geral-hachibu`, branch `feat/ingressos-hachibu`)

### Tarefa 1: vínculo e crédito

**Files:** Create `src/geral/web/hachibu.py`, `tests/test_hachibu.py`. Modify `src/geral/web/ingressos.py`, `src/geral/web/partidas.py` (nome no extrato).

**Produces:**
- `ingressos.TREINO = 15`, `ingressos.TREINO_TETO = 30`, `ingressos.pagar_treino(db, conta_id: int, sessao: int, data: date, quando: datetime) -> None`
- `hachibu.ler_ticket(ticket: str, segredo: str, agora: datetime) -> Ticket | None`, com `Ticket(aluno: int, email: str)`
- `HachibuStore(path)`: `ligar(conta_id, aluno, agora)`, `desligar(aluno)`, `apelido(aluno) -> str | None`, `treino(aluno, sessao, data, agora)`, `aviso(conta_id) -> Aviso | None`, `visto(conta_id, ate: int, agora)`, com `Aviso(treinos: int, valor: int, ate: int)`

- [ ] **Testes primeiro**, reaproveitando as fixtures de `test_partidas` como `test_ingressos.py`:
  - `test_cada_atividade_paga_15`: saldo +15 e extrato com "Treino no Hachibu".
  - `test_teto_de_30_por_data_do_treino`: sessões 1, 2 e 3 na mesma data somam 30; a 4 em outra data soma 45.
  - `test_avisos_simultaneos_respeitam_o_teto`: 8 sessões em `ThreadPoolExecutor` somam 30.
  - `test_mesmo_treino_paga_uma_vez`; `test_treino_antes_da_ligacao_nao_paga` (véspera 0, mesmo dia 15); `test_treino_sem_vinculo_nao_paga`.
  - `test_conta_apagada_leva_o_vinculo`: `apelido(7) is None`, e um treino novo não cria linha.
  - `test_ligar_de_novo_troca_o_vinculo`: mesmo aluno em outra conta e mesma conta com outro aluno deixam uma linha só.
  - `test_aviso_soma_os_creditos_e_some_ao_fechar`: dois treinos dão `Aviso(2, 30, ate)`; um terceiro, de outra data, chega antes de `visto(ate)`; depois sobra `Aviso(1, 15, ...)`.
  - `test_ticket`: o vetor devolve `Ticket(7, "d•••@gmail.com")`; um caractere trocado, segredo errado, texto qualquer e vencido devolvem `None`.
- [ ] Rodar `uv run pytest tests/test_hachibu.py`: falha por falta do módulo.
- [ ] Implementar. O teto é conferido no próprio `INSERT OR IGNORE ... SELECT ... WHERE` (uma instrução, sem corrida), com `motivo='hachibu'` e `ref='<data>/<sessao>'`. `visto` grava em `conta_avisos` uma linha `hachibu/<ref>` por crédito até o id `ate`. Ligar o `PRAGMA foreign_keys` onde a conta é apagada, se ainda não estiver, para a cascata valer.
- [ ] Testes verdes e commit `feat: credita ingressos por treino do Hachibu`.

### Tarefa 2: rotas, confirmação e aviso

**Files:** Modify `src/geral/web/hachibu.py` (rotas), `contas.py` (`_entrou`), `app.py`, `config.py`, `templates/base.html.j2`. Create `templates/hachibu.html.j2`, `templates/_aviso_hachibu.html.j2`. Test `tests/test_web_hachibu.py`. Docs `docs/features/ingressos.md` (valores).

**Consumes:** Tarefa 1. **Produces:** as rotas da página da feature; `Settings.HACHIBU_SECRET` e `HACHIBU_URL: str | None = None`.

- [ ] **Testes primeiro:**
  - `test_segredo_errado_401`: as três rotas `/api/hachibu`, sem cabeçalho e com segredo errado; nada gravado.
  - `test_treino_responde_204_sempre`: com vínculo, sem vínculo, repetido e acima do teto; data inválida dá 422.
  - `test_ligar_exige_login_e_confirmacao`: visitante com ticket vê a entrada; após `POST /conta/entrar` vai para `/conta/hachibu`; o GET não liga; o POST liga e leva a `{HACHIBU_URL}/perfil?geral=ligada`. O mesmo ao criar a conta.
  - `test_ticket_vencido_ou_adulterado_nao_liga`: 400 com "volte ao Hachibu e tente de novo".
  - `test_outro_site_nao_confirma`: `sec-fetch-site: cross-site` dá 403.
  - `test_aviso_nas_paginas_certas`: "2 treinos no Hachibu" e "+30 ingressos" em `/`, `/jogos` e `/conta`, em nenhuma sala; com o de boas-vindas pendente, só ele aparece; `POST /conta/hachibu/visto` tira.
  - `test_sem_configuracao_nao_existe`: as rotas dão 404.
- [ ] Ver falhar e implementar. Ticket no cookie `geral_ligar` (httponly, lax, 10 min), apagado ao confirmar ou recusar. `_entrou` vai para `/conta/hachibu` se o cookie existir. Bearer com `hmac.compare_digest`. O aviso segue o `<dialog>` de `_boas_vindas.html.j2`.
- [ ] `uv run ruff check . && uv run ruff format --check . && uv run pytest`, commit `feat: liga a conta ao Hachibu e avisa dos treinos`.
- [ ] Fotografar confirmação e aviso (computador e celular), mostrar ao dono e só então abrir o PR.

## PR 2: infra (`~/infra`)

### Tarefa 3: segredo e endereços

**Files:** Modify `ansible/roles/stacks/templates/geral.env.j2`, `hachibu.env.j2`, `ansible/roles/stacks/tasks/main.yml`.

- [ ] Nos dois templates, `HACHIBU_SECRET={{ lookup('env', 'HACHIBU_GERAL_SECRET') }}`. Na Geral, `HACHIBU_URL=https://hachibu.{{ domain }}`. No Hachibu, `GERAL_URL={{ geral_public_url }}` e `GERAL_API_URL=http://geral:8000`.
- [ ] Exigir `HACHIBU_GERAL_SECRET` com 32+ caracteres nas duas tarefas "Require", com a mensagem do `openssl rand -hex 32`.
- [ ] Testes do repositório (`make` conforme o `Makefile`), commit `feat: segredo e endereços da ligação entre Geral e Hachibu`, PR. Aplicar o playbook reinicia os dois sites: pedir o ok do dono e conferir antes se há partida em andamento.

## PR 3: Hachibu (worktree nova a partir de `origin/main`)

### Tarefa 4: webhook e rotas

**Files:** Create `src/hachibu/geral.py`, `tests/test_geral.py`. Modify `config.py`, `app.py`, `treino/sessoes.py` (`finalizar`, `rota_passada`), `treino/aerobico.py` (`_rota`), `coach/tools.py`, `coach/agente.py`, `pyproject.toml` (httpx vira dependência de produção).

**Produces:** `geral.avisar_treino(settings, user_id: int, sessao_id: int, data: str) -> None` (dispara a thread; sem configuração, não faz nada); `geral.criar_ticket(settings, user_id: int, email: str, agora: datetime) -> str`; rotas `/api/geral`; `criar_tools(..., avisar: Callable[[int, str], None] | None = None)`, com sessão e data.

- [ ] **Testes primeiro:**
  - `test_todo_registro_de_treino_avisa_a_geral`: finalizar com série, registrar depois com e sem séries, corrida, cardio e atividade, pela rota e pela tool do coach; cada um chama uma vez, com o id e a data gravados.
  - `test_musculacao_sem_serie_nao_avisa`; `test_registro_recusado_nao_avisa` (data inválida e segundo `finalizar`, 409).
  - `test_geral_fora_do_ar_nao_atrapalha_o_treino`: `ConnectError` e 500 deixam a resposta igual e um aviso no log.
  - `test_ligar_assina_o_aluno_da_sessao`: a URL é `{GERAL_URL}/conta/hachibu?t=...` com o id do cookie; o vetor bate; e-mail mascarado.
  - `test_estado_do_vinculo`: apelido, `null`, 502 com a Geral fora, 404 sem configuração, 401 sem sessão.
- [ ] Ver falhar e implementar. Timeout de 3 s, uma tentativa. O aviso sai depois do COMMIT.
- [ ] `make lint && uv run pytest`, commit `feat: avisa a Geral de cada treino registrado`.

### Tarefa 5: cartão no Perfil

**Files:** Create `web/src/components/LigarGeral.tsx`, `LigarGeral.test.tsx`. Modify `web/src/api.ts`, `web/src/pages/Perfil.tsx`.

- [ ] **Testes primeiro:** desligada mostra "Ligar à Geral" e "Cada atividade vale 15 ingressos, até 30 por dia"; o clique leva à `url`; ligada mostra "Ligada a DJPonte" e "Desligar"; 404 não mostra nada; 502 mostra "Não deu para falar com a Geral agora"; voltar à página (`visibilitychange`) relê o vínculo.
- [ ] Ver falhar, implementar no estilo dos cartões do Perfil, `make test && make lint`, commit `feat: ligar a conta da Geral pelo Perfil`.
- [ ] Verificação ponta a ponta da página da feature, com os dois sites locais. Fotos para o dono, doc de estudo em `~/agentic-ai/hachibu-estudo/prs/` e PR.
