# Entrada de time: registro, teste de completude e página de revisão

- **Data:** 2026-12-11
- **Status:** proposta
- **ADRs:** —

## Objetivo

Um time aparece em ~20 lugares (newsletter, jogos, uniforme 3D, escudos) e nada avisa quando um
chat esquece um deles. Cada jogo passa a declarar, num registro único, se um time está nele; um
teste cruza times × jogos e falha listando o que falta; uma página do dono mostra, por time, o que
entrou e como ficou, para aprovar ou corrigir. Vale nos dois sentidos: time novo e jogo novo.

## Fora de escopo

- Mover os dados dos jogos para uma pasta por time (opção C, descartada: migração cara).
- Tirar cores do uniforme e estádio do JS para arquivo de dados (aos poucos, depois).
- Automatizar a coleta de lendas/elencos/uniformes; "perfil de fonte" por série.
- Aprovação que grava algo: a página só mostra; aprovar é o dev dizer no chat.

## Contratos

```python
# src/geral/presenca.py: o registro. Cada item responde "o time `slug` está aqui?".
@dataclass(frozen=True)
class Item:
    nome: str            # "Figurinha: lendas"
    jogos: tuple[str, ...]  # pastas em games/ (ou "newsletter") que dependem disto
    tem: Callable[[str], bool]
    detalhe: Callable[[str], list[str]] | None = None  # o que a página lista (nomes das lendas...)

ITENS: tuple[Item, ...]  # newsletter, craques, figurinha (base, lendas), setea0 (edição, elenco,
# ídolos), carreira (mundo), prancheta (palavras), mano/garrincha (uniforme 3D, estádio, cores),
# escudo 16-bit, marca em static/<slug>/

def faltas() -> list[tuple[str, str]]  # (slug, item.nome) ausentes e não dispensados
```

- `src/geral/presenca.toml`: dispensas com motivo, `[dispensa."Craque do dia"] csa = "sem fonte"`.
  Sem motivo não vale (o teste exige texto).
- Os itens do JS (`boneco-3d.js` KITS/KIT_COR, `visual-jogador.js` ESTADIO_DO_TIME e cores)
  leem as chaves por regex. shortcut: regex quebra se o formato do objeto mudar; trocar por
  arquivo de dados quando o uniforme sair do JS.
- Times considerados: todos de `teams.toml`, inclusive `listed = false` (o time chegando).
- `GET /revisao/times?t=<token>`: dono (mesmo `review_owner` de `/revisao`), 404 sem token.
  Uma seção por time: tabela item ✅/❌/dispensado, escudo ESPN e 16-bit, prévia 3D do uniforme
  casa/fora (`boneco-3d.js`), lendas do Figurinha, ídolos do 7a0, link para `/t/{slug}/edicao`
  e a data da última edição (ou "nunca saiu").
- Sem banco novo.

## Critérios de aceite (como testes)

- [ ] `test_todo_time_em_todo_item`: dado o repositório, `faltas()` é vazia (hoje lista os buracos
      reais; cada um é preenchido ou dispensado com motivo no mesmo PR).
- [ ] `test_falta_aparece_com_nome`: dado um time de teste ausente da Prancheta, `faltas()`
      contém `(slug, "Prancheta: palavras")`.
- [ ] `test_dispensa_sem_motivo_falha`: dado `presenca.toml` com motivo vazio, a carga levanta erro.
- [ ] `test_todo_jogo_registrado`: toda pasta em `games/` tem item no registro ou está em
      `NAO_POR_TIME` (ex.: velha, com clubes genéricos) com motivo.
- [ ] `test_revisao_times_so_dono`: sem token → 404; com token → 200 com uma seção por time.
- [ ] `test_revisao_times_mostra_falta`: time ausente de um item aparece com ❌ e o nome do item.

## Verificação ponta a ponta

```bash
uv run pytest tests/test_presenca.py && uv run uvicorn ... # abrir /revisao/times?t=... no
# navegador, fotografar (celular e desktop) e conferir a prévia 3D dos 6 times
```

Mais `docs/novo-time.md`: roteiro curto (o que o dev traz, o que rodar, olhar `/revisao/times`).

## Riscos e dúvidas abertas

- Jogos que não moram em pasta própria (`quem_e.py`, `onde_jogou.py`) escapam do
  `test_todo_jogo_registrado`; entram à mão no registro como `NAO_POR_TIME` ou item.
- O primeiro PR vai acender ❌ reais (ex.: Craque do CSA): decidir cada um no PR, preencher ou
  dispensar, sem inventar dado.
