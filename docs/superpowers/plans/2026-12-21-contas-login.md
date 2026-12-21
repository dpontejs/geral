# Contas: login e perfil — plano

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (inline). Passos com `- [ ]`.

**Goal:** criar conta com e-mail e senha, continuar conectado e ter um apelido reservado nos jogos.

**Architecture:** `ContaStore` (SQLite, sem HTTP) guarda contas, códigos e sessões; `criar_contas`
devolve o router das páginas; uma dependência única nos routers das salas reserva o apelido, sem
mexer nas salas. Tudo atrás de `CONTAS`.

**Spec:** `docs/features/contas.md`

## Global Constraints

- Sem dependência nova. Todos os valores (prazos, limites, scrypt) são os da seção Contratos.
- Código e logs em inglês, textos em pt-BR; nunca registrar código, senha ou token no log, exceto o
  código no `LogMailer` (desenvolvimento, sem `RESEND_API_KEY`).
- Visitante joga tudo. Commits `tipo: descrição`, sem escopo nem coautoria.

## Review Focus

- E-mail com maiúsculas ou espaços entra na mesma conta (tarefa 1).
- Dois cadastros com o mesmo apelido ao mesmo tempo: o segundo escolhe outro e não vê erro 500 (1).
- Apelido só de emoji: recusado na conta; na sala continua valendo como hoje (1 e 4).
- Envio de e-mail falha: a tela diz isso e o código não conta no limite do dia (3).
- Cookie inválido ou vencido: página normal de visitante, nunca erro (3).

### Task 1: `ContaStore`

**Files:** Create `src/geral/web/contas_store.py`, `tests/test_contas_store.py`

**Produces:**
- `Conta(id: int, email: str, apelido: str)`
- `ContaStore(path)` com: `pedir_conta(email, senha, apelido, now) -> tuple[str, str]` (pedido,
  código); `confirmar_conta(pedido, codigo, now) -> Conta`; `pedir_senha(email, now) -> tuple[str,
  str] | None`; `trocar_com_codigo(pedido, codigo, nova, now) -> Conta`; `esquecer_pedido(pedido)`;
  `pedidos_desde(quando) -> int`; `autenticar(email, senha) -> Conta | None`;
  `trocar_senha(conta_id, atual, nova) -> bool`; `trocar_apelido(conta_id, apelido)`;
  `apagar(conta_id, senha) -> bool`; `por_email(email)`; `dono_do_apelido(apelido) -> int | None`
- Sessões: `abrir_sessao(conta_id, now) -> str`; `sessao(token, now) -> tuple[Conta, bool] | None`
  (o `bool` diz se renovou); `fechar_sessao(token)`; `fechar_todas(conta_id)`
- `ErroConta(campo: str, texto: str)`: mensagem em pt-BR para o formulário

- [ ] Testes, um por linha: confirmar cria e autentica; e-mail normalizado; senha de 7 e de 129
  recusada; o banco não contém senha, código nem token em claro; código vencido em 15 min; 5ª errada
  trava até o código certo; pedido de outro com o mesmo e-mail não muda o meu; apelido igual a menos
  de caixa e acento recusado ao pedir e ao confirmar; emoji puro recusado; sessão vence em 90 dias e
  renova uma vez por dia; trocar com código e trocar senha fecham todas as sessões; apagar exige a
  senha, some com sessões e códigos e libera o apelido.
- [ ] Rodar `uv run pytest tests/test_contas_store.py`: falha por módulo ausente.
- [ ] Implementar. `autenticar` calcula um scrypt falso quando a conta não existe (mesmo tempo de
  resposta). `UNIQUE` em `email` e `apelido_chave` (= `normalizar`); `IntegrityError` vira
  `ErroConta`. Reusar `validar_apelido`. Apagar códigos com mais de 1 dia ao pedir um novo.
- [ ] Testes passam; commit `feat: guarda contas, códigos e sessões no banco`.

### Task 2: e-mails da conta

**Files:** Modify `src/geral/web/mailer.py`, `tests/webkit.py`, `tests/test_web_mailer.py`; Create
`templates/email/conta.html.j2` e `conta.txt.j2`

**Produces:** `Mailer.send_account(email: str, codigo: str | None, motivo: Literal["criar", "senha",
"ja_tem"]) -> None`; `FakeMailer.accounts: list[tuple]`

- [ ] Testes com `respx`: remetente `geral@`, código no HTML e no texto, `ja_tem` sem código e com o
  link `/conta/esqueci`, erro da Resend vira `MailError`.
- [ ] Implementar e commitar `feat: e-mails de código da conta`.

### Task 3: páginas e sessão

**Files:** Create `src/geral/web/contas.py`, `templates/conta.html.j2`, `tests/test_web_contas.py`;
Modify `src/geral/config.py`, `src/geral/web/app.py` (`page`, routers), `templates/base.html.j2`

**Produces:** `criar_contas(store, mailer, page, now, seguro: bool, limites) -> APIRouter`;
`conta_da(request) -> Conta | None` (lê o cookie uma vez por requisição); `page` passa `conta` ao
template e renova o cookie; `request` com `CONTAS=False` não tem rota `/conta` (404).

- [ ] Testes: os critérios de aceite do spec, os itens 4 e 5 do Review Focus, cada limite (429),
  atributos do cookie, `/conta*` com `Cache-Control: no-store`, chave desligada = 404 e sem link.
- [ ] Implementar. Rotas de formulário em `def` (o scrypt não pode parar o laço das salas). Topo:
  "Conta" para visitante e o apelido para quem entrou. Rodapé: com `CONTAS`, avisar o cookie de quem
  entra e o que a conta guarda.
- [ ] Testes passam; commit `feat: criar conta, entrar e perfil do jogador`.

### Task 4: apelido reservado e preenchido nas salas

**Files:** Modify `src/geral/web/app.py` (`include_router`), `src/geral/web/contas.py`,
`static/geral/{arquibancada,mano,garrincha,figurinha,prancheta}.js`; Test `tests/test_web_contas.py`

**Produces:** `apelido_livre(request) -> None`, em `dependencies=[Depends(...)]` dos seis hubs; lança
`ErroSala(422, "nickname belongs to an account")`, devolvido como `{"erro": ...}`.

- [ ] Testes parametrizados nos seis hubs: visitante com apelido de conta é recusado ao criar,
  entrar e assistir; a dona entra; visitante com outro apelido joga; emoji puro continua valendo.
- [ ] Implementar. O apelido vai em `<body data-apelido>` e preenche o campo em cada tela; a mensagem
  nova entra nos mapas de erro: "Esse apelido é de quem tem conta. Escolha outro ou entre na sua."
- [ ] Testes passam; commit `feat: apelido da conta reservado e preenchido nos jogos`.

### Task 5: conferir de verdade e abrir o PR

- [ ] Roteiro de navegador com asserts (seção "Verificação ponta a ponta"), a 390 px e 1280 px, com
  fotos de cada tela para o dev aprovar o visual.
- [ ] `uv run ruff check .`, `uv run ruff format --check .` e `uv run pytest` ao mesmo tempo;
  revisão em contexto limpo; PR. Ligar `CONTAS` em `geral_flags` (infra) só com o ok do dev.
