# Geral — Plano do Projeto

> **Geral** era o setor popular do Maracanã antigo, onde toda torcida se misturava: um hub de
> todas as torcidas, com a "edição geral" do futebol brasileiro. Pacote Python `geral`.

Hub de newsletters de futebol brasileiro, feito por diversão: a prioridade é criatividade e
torcida engajada, não negócio. Base técnica: a Urubu News (`~/flamengo-news`), que já resolve
coleta, resumo por IA, estatísticas da ESPN, envio pela Resend e inscrição com confirmação.

## 1. O que o hub tem

| Peça | Ideia |
|---|---|
| Newsletter por time | o torcedor escolhe um ou mais times; cada time tem a sua edição (pré-jogo, pós-jogo, notícias), como a Urubu News |
| Pedido de time | quem não acha o seu time pede; o time "nasce" quando junta pedidos e alguém configura as fontes |
| Edição geral | futebol brasileiro como um todo, com recorte por série (A, B, C, D) e, depois, por região |
| Ranking de torcidas | página pública "qual torcida mais assina o hub", por time e por série |
| Palpites / cartola simples | palpite de placar com um clique no pré-jogo, pontos apurados pela ESPN, ranking por torcida e geral |
| Joguinhos | "7 a 0": jogos rápidos tipo adivinhe o placar histórico, adivinhe o jogador, quiz da rodada |
| Fóruns | um por time e um geral |

## 2. Ordem das fatias

Cada fatia é um PR que funciona sozinho. A ordem segue o que destrava o resto:

1. **Newsletter de qualquer time** a partir de um catálogo de times (`teams.toml`). Sem isso nada existe.
2. **Inscrição com escolha de times** (um e-mail, várias assinaturas) e envio por time.
3. **Pedido de time novo** e **ranking de torcidas** (os dois vivem dos mesmos dados de inscrição).
4. **Edição geral** por série.
5. **Palpites** (cartola simples) com ranking.
6. **Joguinhos "7 a 0"**.
7. **Fóruns** — por último porque exigem login, moderação e anti-spam; é a peça mais cara de manter.

## 3. Arquitetura

Mesma forma da Urubu News, com o time virando parâmetro:

```mermaid
flowchart LR
    CAT["teams.toml (catálogo)"] --> RUN["geral run --team <slug>"]
    RUN --> COL["Collectors (Google News, ge por time)"]
    RUN --> STATS["ESPN (team id do catálogo)"]
    COL --> SUM["Resumo (Gemini)"]
    STATS --> REND["Render (cores e escudo do time)"]
    SUM --> REND
    REND --> SEND["Resend → inscritos daquele time"]
    WEB["App FastAPI + SQLite na VPS"] -->|/api/subscribers?team=| SEND
```

- **Catálogo de times** em `src/geral/teams.toml`: `slug`, nome, apelido da torcida, ESPN id,
  slug do ge, termos de busca do Google News, cores, competições. Time novo = uma entrada nova.
- **Agenda por time**: a lógica de edições guiada por jogos (`geral.schedule`) roda por time; o
  `due` devolve a lista de (time, edição) vencidas.
- **Web**: um app só (inscrição, ranking, palpites, pedidos), SQLite em volume Docker, atrás do
  Caddy na VPS (`infra`), como a Urubu News.

## 4. Stack

Igual à Urubu News: Python 3.12 + `uv`, `httpx`, `feedparser`, `selectolax`, `trafilatura`,
Gemini (`google-genai`), ESPN (API pública), Jinja2 + `premailer`, Resend, FastAPI + SQLite,
`typer`, `pytest` + `respx`, `ruff`.

## 5. Riscos

- **Custo do LLM**: a chave do Gemini é paga (confirmado pelo dono em 2026-11-10), então a cota
  gratuita (~20 chamadas/dia por modelo) deixa de limitar. Cada edição gasta 4 chamadas; o custo
  cresce com torcidas × edições. Gerar edição só para torcida com inscrito ativo segue valendo.
- **ESPN não documentada**: se mudar, a seção de estatísticas some (comportamento já herdado).
- **Fontes por time**: o ge tem página por clube; times de Série C/D têm pouca cobertura, então a
  edição desses times pode ser curta. Aceitável.

## 6. Decisões

| Data | Decisão | Motivo |
|---|---|---|
| 2026-11-10 | Repositório novo, começando por uma **cópia** do código da Urubu News generalizada por time (sem pacote compartilhado) | a Urubu News segue estável e com identidade própria; um pacote comum só vale a pena se os dois continuarem evoluindo juntos |
| 2026-11-10 | Times num catálogo `teams.toml` versionado, não no banco | time novo exige configurar e verificar fontes à mão; o pedido de time só conta votos |
| 2026-11-10 | Nome do hub: **Geral** (antes "Resenha", provisório) | o setor do Maracanã onde todas as torcidas se misturavam; cada newsletter é uma torcida dentro da Geral |
| 2026-11-10 | A Geral assume a Urubu News: Flamengo no catálogo, inscritos, envio e bolão migram | `docs/adr/0001-geral-assume-a-urubu-news.md` |
| 2026-11-10 | Gemini com chave paga, modelo Flash padrão (`GEMINI_MODEL`) | cota gratuita não comporta várias torcidas; orçamento aprovado pelo dono |
| 2026-11-10 | Fóruns por último | login, moderação e spam custam mais que todo o resto junto |
| 2026-11-23 | Prancheta (desenhar e adivinhar ao vivo): sala só em memória, num processo só do uvicorn, com SSE + POST; o SQLite guarda só a súmula | salas privadas de até 10 pessoas não pedem broker nem WebSocket; o custo é um deploy derrubar as salas abertas e não poder subir mais de um processo sem trocar o hub (`docs/features/prancheta.md`) |
| 2026-11-23 | 7a0 do clube: a força do adversário é o melhor XI de todos os tempos do nosso clube × o fator da posição na chave (o elenco do adversário só dá autores de gols e goleiro) | garante a ordem crescente dos jogos e a paridade entre clubes pequenos e grandes; aprovado pelo dev |
| 2026-11-25 | Mano a Mano (batedor × goleiro): Three.js vendorizado em `static/vendor/`, primeira dependência de front; sala em memória como a Prancheta | o dev quer cena em tela cheia com duas câmeras (batedor e de dentro do gol); 3D de verdade dá isso direto, o custo é ~600 KB só nessa página (`docs/features/mano-a-mano.md`) |
| 2026-12-25 | O calendário dos times é buscado no GitHub Actions e entregue à página, que guarda e usa a cópia por até 24 h | a ESPN recusa o endereço do servidor novo; separar buscar de decidir também cobre quedas curtas da ESPN. Descartados: só o ge (cobertura e falhas próprias), API paga (custo) e proxy (contornaria o bloqueio) |
