# Roteiro: time novo na Geral

O registro `src/geral/presenca.py` sabe em que jogos e peças cada time precisa estar;
`tests/test_presenca.py` falha listando o que falta. Este roteiro é a ordem; o teste é a régua.

## O que o dev traz

Nome, apelido da torcida e nome da newsletter; cores (claro e escuro), uniforme casa e fora,
goleiro e estádio; série e estadual (decide as fontes: ESPN na A/B, ge na C/D e estaduais, CBF
para artilheiros); clássicos e ídolos de que tem certeza. Sem fonte, o item fica dispensado com
motivo, não inventado.

## Ordem

1. `teams.toml` com `listed = false` (fora do portal até aprovar). Fontes da série: `ge_id`,
   `ge_tables`, `cbf_id` (docs/features/dados-serie-c.md).
2. `uv run pytest tests/test_presenca.py -n0`: a lista de ❌ é o resto do trabalho.
3. Marca (`scripts/make_brand.py`), escudo 16-bit (`scripts/escudos_pixel.py`), uniforme, goleiro
   e cores em `static/geral/boneco-3d.js` (`KIT_COR`, `UNIFORMES`, `GOLEIROS`), estádio e cores
   da torcida em `static/geral/visual-jogador.js`.
4. Jogos: `games/craques/<slug>.toml`; Figurinha (`figurinha/clubes.toml`, `lendas.toml`, depois
   `scripts/import_figurinha.py`); 7a0 (`setea0/chaves.toml`, `idolos.toml`, depois
   `scripts/import_setea0.py`); Carreira (`carreira/mundo.toml`); Prancheta (`palavras.toml`).
5. O que não couber: `[dispensa."<item>"] <slug> = "<motivo>"` em `src/geral/presenca.toml`.
6. Abrir `/revisao/times` (link no topo de `/revisao`): escudos, uniformes 3D, lendas, ídolos e a
   última edição. O dev aprova ou pede ajuste.
7. Aprovado: `listed = true`.

## Jogo novo

Pasta nova em `games/` com os times da Geral: um `Item` em `ITENS` de `presenca.py`. Sem os
times (como a velha): uma linha em `NAO_POR_TIME` com o motivo. O teste
`test_todo_jogo_registrado` cobra.
