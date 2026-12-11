# Instagram: gerador e pauta (PR 2) Implementation Plan

> **For agentic workers:** superpowers:executing-plans (inline). Steps use `- [ ]`.

**Goal:** um job diário gera os posts dos próximos 7 dias (seg joguinho, qua Giro da Geral, sex história) a partir do que o site já tem e manda para a fila do PR 1, como rascunhos.

**Architecture:** pacote `geral/instagram/`: `cards.py` (HTML dos cards e regras de texto, puro), `render.py` (Playwright → JPEG, com checagens), `pauta.py` (o que sai em cada dia e de onde), `fila.py` (cliente da API do site). CLI `geral instagram gerar`; workflow `instagram.yml` diário. Fontes vendorizadas (OFL) para renderizar offline.

**Spec:** `docs/features/instagram.md` (mudança: diário em vez de domingo, porque o Giro precisa da edição de segunda já enviada).

## Global Constraints
- Sem emoji e sem travessão em card e legenda; legenda termina com "Link na bio." e hashtags.
- Card 1080×1350; texto que vaza do card recusa o post inteiro (nada vai para a fila).
- Joguinho usa número já passado (data do post − 7 dias); nada do jogo de hoje.
- Giro e história só de rascunho com `sent_at` (a edição saiu: passou pela revisão).
- Jogador fora: `FORA = ("Bruno", "Robinho", "Daniel Alves", "Dani Alves")` (regra do dono).
- Publicação às 12:00 de Brasília (editável na revisão). Playwright só no grupo `instagram`.

## Review Focus
- Semana sem edição enviada de nenhum time: Giro não é gerado (e o job não falha).
- Time sem tópicos (edição só com história): fica fora do Giro; menos de 3 times, sem Giro.
- Nome de clube ou jogador comprido: o checador de vazamento recusa e o log diz qual card.
- PUT que dá 409 (post já na fila): ignorado, segue para o próximo.
- Rodar sem `SUBSCRIBERS_API_TOKEN`: erro claro antes de renderizar.

### Task 1: cards e render
**Files:** `src/geral/instagram/{__init__,cards,render}.py`, `cards.css`, `fonts/*.ttf` + `OFL.txt`; `tests/test_instagram_cards.py`
- `cards.capa(titulo, cena_html, assunto)`, `miolo(titulo, corpo_html, rodape)`, `fim(chamada, apoio)` → str; `checar_texto(*textos)` levanta `ValueError` com emoji/travessão.
- `render.jpegs(cards: list[str]) -> list[bytes]` (levanta `CardVazou(n, itens)`).
- [x] Testes: `test_texto_com_travessao_recusado`, `test_card_escapa_html` (nome com `<` não vira tag), `test_render_gera_jpeg_1080x1350` e `test_render_recusa_card_que_vaza` (pulam se o Chromium não estiver instalado).

### Task 2: pauta
**Files:** `src/geral/instagram/pauta.py`; `tests/test_instagram_pauta.py`
- `Plano(slug, kind, titulo, publish_at)`; `planos(hoje: date) -> list[Plano]` para hoje+1..hoje+7: seg `AAAA-MM-DD-joguinho`, qua `-giro`, sex `-historia`.
- `joguinho(dia) -> Post` gira por semana ISO entre `quem-e`, `craque`, `velha`, `onde-jogou`, com o número de `dia − 7`; respostas e cores pelo código dos jogos.
- `giro(dia, edicoes: dict[slug, Newsletter]) -> Post | None` (2 tópicos por time, ≥ 3 times); `historia(dia, edicoes) -> Post | None` (a `story` enviada mais recente, girando o time por semana).
- [x] Testes: `test_planos_da_semana`, `test_joguinho_usa_numero_passado`, `test_joguinho_pula_jogador_fora`, `test_giro_so_com_tres_times`, `test_giro_ignora_topicos_tirados`, `test_historia_gira_o_time`.

### Task 3: fila e CLI
**Files:** `src/geral/instagram/fila.py`, `src/geral/__main__.py`; `tests/test_instagram_fila.py`
- `edicoes_enviadas(client, dias) -> dict[str, list[Newsletter]]` (GET de rascunhos `news`, só `sent_at`); `enviar(client, post, jpegs) -> bool` (409 = False).
- `geral instagram gerar [--dias 7] [--saida DIR]` (com `--saida`, grava JPEG e legenda e não envia).
- [x] Testes (respx): `test_enviar_ignora_409`, `test_edicoes_so_enviadas`, `test_gerar_sem_token_falha_cedo`.

### Task 4: workflow e fechamento
- `.github/workflows/instagram.yml`: diário 22:07 UTC, `uv sync --group instagram`, `playwright install --with-deps chromium`, `geral instagram gerar`. (Workflow novo: o dono mergeia pela web, o token do gh não tem escopo `workflow`.)
- [x] `--saida` local com a semana de 14/12 e fotos conferidas; ruff + pytest; PR.
