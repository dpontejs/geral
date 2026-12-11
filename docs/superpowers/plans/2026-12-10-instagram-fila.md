# Instagram: fila e aprovação (PR 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (inline, decisão do harness). Steps use `- [ ]`.

**Goal:** posts do Instagram entram numa fila com estado, o dono aprova/rejeita/edita na `/revisao`, e as imagens dos aprovados ficam públicas para a Meta baixar.

**Architecture:** módulo `geral/web/instagram.py` com tabela própria no SQLite do site (como `velha_partidas.py`) e um `APIRouter` montado no `create_app`; a `/revisao` ganha uma seção. Imagens em disco, ao lado do banco.

**Tech Stack:** FastAPI, sqlite3, Jinja2, pytest (`webkit.make_client`).

**Spec:** `docs/features/instagram.md`

## Global Constraints

- Código e logs em inglês; textos da página em pt-BR. Commits pt-BR sem escopo, sem coautoria.
- Sem aprovação, nada fica público nem entra no `due`.
- `slug` casa `^[a-z0-9][a-z0-9-]{2,59}$` (vira caminho em disco: sem `..` nem `/`).
- Imagens: 1 a 10 por post, só JPEG (começa com `FF D8 FF`), até 8 MB cada.
- Estados: `rascunho|aprovado|publicando|publicado|rejeitado|falhou`.

## Review Focus

- Slug malicioso (`../x`) no PUT: 422, nada escrito fora de `data/instagram/`.
- Arquivo que não é JPEG ou 11 imagens: 422, nada gravado.
- Duas leituras do `due` seguidas sem marcar `publicando`: o mesmo post volta (é o publicador que marca); depois de `publicando`, não volta.
- Link da revisão expirado ou de outro propósito: 404 também nas ações e nas imagens privadas.
- Editar legenda de post `publicando|publicado`: 409.

---

### Task 1: InstagramStore (tabela, estados, arquivos)

**Files:** Create `src/geral/web/instagram.py`; Test `tests/test_web_instagram.py`

**Interfaces (Produces):**
- `class InstagramStore(path)`: tabela `instagram_posts` (colunas da página); imagens em `path.parent / "instagram" / slug / f"{n:02d}.jpg"` (n a partir de 1).
- `Post` dataclass: `id, slug, kind, title, caption, publish_at: datetime, status, n_images, approved_at, creation_id, media_id, error`.
- `add(slug, kind, title, caption, publish_at, images: list[bytes], now) -> bool` (False se o slug existe; grava arquivos só se inseriu).
- `get(slug) / by_id(id) -> Post | None`; `pending() -> list[Post]` (tudo menos `publicado`, por `publish_at`); `due(now) -> list[Post]` (`aprovado` e `publish_at <= now`).
- `move(id, to, now, **fields) -> bool`: valida `TRANSITIONS = {"aprovar": {rascunho, rejeitado, falhou}→aprovado, "rejeitar": {rascunho, aprovado, falhou}→rejeitado, "publicando": {aprovado}→publicando, "publicado": {publicando, aprovado}→publicado, "falhou": {publicando}→falhou}`; False = 409.
- `edit(id, caption=None, publish_at=None) -> bool` (False se `publicando|publicado`).
- `image(slug, n) -> Path | None`.

- [x] Testes primeiro: `test_add_repetido_nao_sobrescreve`, `test_rascunho_nao_e_publicado`, `test_aprovado_vencido_vem_no_due`, `test_publicando_nao_volta_ao_due`, `test_transicao_invalida`, `test_edit_bloqueado_depois_de_publicando`. Rodar (falham), implementar, rodar (passam), commit `feat: fila de posts do Instagram com estados e imagens em disco`.

### Task 2: API do gerador e do publicador

**Files:** Modify `src/geral/web/instagram.py` (função `rotas_instagram(store, authorized, now, notify) -> APIRouter`), `src/geral/web/app.py` (criar `InstagramStore(store.path)` e montar o router); Test `tests/test_web_instagram.py`

- `PUT /api/instagram/posts/{slug}` multipart (`meta` JSON string: `kind, title, caption, publish_at`; `imagens`: arquivos) → 204 / 401 / 409 / 422. Depois do 204, `notify(post)` em background: e-mail ao `NOTIFY_EMAIL` com o link da revisão (assunto `Revisar no Instagram: <title>, <dd/mm HH:MM>`).
- `GET /api/instagram/posts/due` → `[{slug, caption, publish_at, images: [url pública]}]`.
- `POST /api/instagram/posts/{slug}/{publicando|publicado|falhou}` (JSON opcional `{creation_id, media_id, error}`) → 204 / 404 / 409.
- `GET /i/{slug}/{n}.jpg` → 200 `image/jpeg` só em `aprovado|publicando|publicado`; senão 404.
- [x] Testes: `test_api_sem_token_401`, `test_put_cria_e_avisa_o_dono`, `test_put_repetido_409`, `test_slug_invalido_422`, `test_imagem_nao_jpeg_422`, `test_onze_imagens_422`, `test_due_lista_urls_publicas`, `test_imagem_de_rascunho_404`, `test_publicado_duas_vezes_409`. Ciclo TDD, commit `feat: API do Instagram para gerar, listar vencidos e marcar publicação`.

### Task 3: seção Instagram na /revisao

**Files:** Modify `src/geral/web/app.py` (`review_page` passa `posts`), `src/geral/web/templates/revisao.html.j2`, `src/geral/web/instagram.py` (rotas da revisão recebem `review_owner`, `private`, `not_found`); Test `tests/test_web_revisao.py`

- Lista `pending()`: miniaturas (rota privada `GET /revisao/instagram/{id}/{n}.jpg?t=`), status, horário, legenda num `<textarea>`.
- `POST /revisao/instagram/{id}/{aprovar|rejeitar|publicado-a-mao}` e `/legenda` (campo `caption`) e `/horario` (campo `publish_at`, `datetime-local` em Brasília) → 303 para `/revisao?t=`; 409 com a página de mensagem; link inválido 404.
- [x] Testes: `test_revisao_mostra_post_do_instagram`, `test_aprovar_torna_imagem_publica`, `test_legenda_editada_sobrevive_ao_put`, `test_acao_sem_link_404`, `test_publicado_a_mao_sai_do_due`. Ciclo TDD; fotografar a página (desktop e celular) e mostrar ao dev; commit `feat: aprovar, rejeitar e editar posts do Instagram na revisão`.

### Task 4: fechamento

- [x] `uv run ruff check . && uv run ruff format --check . && uv run pytest`; marcar a fatia na página da feature; PR com o roteiro de teste à mão; card do board.
