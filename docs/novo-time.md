# Roteiro: time novo na Geral

O registro `src/geral/presenca.py` sabe em que jogos e peças cada time precisa estar;
`tests/test_presenca.py` falha listando o que falta. Este roteiro é a ordem; o teste é a régua.
Piloto: Bahia (2026-12-11), que corrigiu os passos abaixo.

## O que o dev traz (ou aprova o que o Claude propõe)

Nome da newsletter e o mascote; cores, uniforme casa e fora, goleiro e estádio; série e estadual
(decide as fontes: ESPN na A/B e nas copas, ge para C/D e estaduais, CBF para artilheiros);
clássicos e ídolos. Sem fonte, o item fica dispensado com motivo, não inventado. Jogador
condenado ou processado por crime grave fica de fora (mesma regra dos posts).

## Atenção: os jogos não respeitam `listed`

`listed = false` só tira o time do portal, da inscrição e do `due --all`. Mano, Garrincha,
Figurinha e Craque do dia mostram o time assim que o PR entra no main. Por isso o dev revisa
**antes do merge** (fotos da `/revisao/times` local e a prévia da newsletter); o merge já sai com
`listed = true` e `publicado = true`, ou fica para depois.

## Ordem

1. `teams.toml` com `listed = false`. ESPN: `espn_id` em
   `site.api.espn.com/apis/site/v2/sports/soccer/bra.1/teams`. Estadual fora da ESPN: `ge_id` (o
   `equipe_id` do time nos jogos de `load_competition` do estadual) e `ge_tables`.
2. `uv run pytest tests/test_presenca.py -n0`: a lista de ❌ é o resto do trabalho.
3. Marca: `brand_src/` e `fonts/Oswald.ttf` ficam fora do git (copiar de `~/geral`; a fonte vem
   do link em `scripts/make_brand.py`).
   `uv run python scripts/gerar_mascote.py <slug> "<o mascote>"` (Nano Banana Pro, com 3 mascotes
   de referência) e `uv run --with pillow python scripts/make_brand.py brand_src/<slug>.jpg
   src/geral/static/<slug> <Palavra> News "<cor>" "#1C1C1C" <Time> --circle`.
4. Escudo 16-bit: cor em `PALETAS` e fonte em `FONTES` de `scripts/escudos_pixel.py`; o escudo
   real numa pasta só com ele (`--tracar <pasta>` traça só os que estão lá) e limpar o mapa
   `scripts/escudos-pixel/<slug>.txt` à mão, fiel ao original: medir a geometria no escudo real,
   manter as letras que cabem (4 px ou mais por letra), trocar texto que não cabe por pontos em
   espaçamento regular, e um tom de sombra por cor (maiúscula na paleta).
5. `static/geral/boneco-3d.js`: `KIT_COR`, `UNIFORMES`, `GOLEIROS`. Estádio: uma linha em `FORMA`
   (`campo-3d.js`) e o nome em `FORMAS`, `ESTADIO_DO_TIME`, `NOMES_ESTADIO` e `CORES_TIME`
   (`visual-jogador.js`); nunca reaproveitar a forma de outro (o nome vem dela).
6. 7a0: em `setea0/chaves.toml`, `[clube.<slug>]` com `origem = "ptwiki"` e `categoria`, e
   `[edicao.<slug>]` com `publicado = false`. `uv run python scripts/import_setea0.py` (baixa
   tudo, ~8 min; termina em erro por falta do elenco, é esperado), depois
   `--sugerir <slug>` e revisar `elencos/<slug>.toml`; ídolos em `idolos.toml` (ids e nomes
   completos estão no cache `~/.cache/geral/setea0.json`, chave `pages`). Por fim `--cache`.
7. Figurinha: `[base]` em `figurinha/clubes.toml`; **8 lendas** em `lendas.toml`, com pelo menos
   um goleiro e um zagueiro ou lateral; cada uma com habilidade em `habilidades.toml` (gatilho e
   efeito do vocabulário de `modelos.py`, como os já usados). `scripts/import_figurinha.py`.
8. Craque do dia: `games/craques/<slug>.toml` (nome de uma palavra, 3 a 10 letras). Entra no
   sorteio da edição geral e muda a ordem: deploy depois da meia-noite.
9. Carreira: `time = "<slug>"` no `[[clube]]` dele em `carreira/mundo.toml`.
10. Prévia da newsletter: `uv run python -m geral preview --team <slug> --edition news --out <html>`.
11. Remetente: o `sender` do `teams.toml` entra em `newsletter_mailboxes` (infra,
    `terraform/email.tf`) e `terraform apply` cria a regra de roteamento. A conta Google do
    endereço (foto no Gmail) é do dev, à mão: a foto é `static/<slug>/icon-512.png`.
12. Loja (opcional): sem uniformes históricos, o time não aparece nela. Para entrar, peças em
    `uniformes-historicos.js` e `web/uniformes.json` (ao menos uma de cada raridade), a cor do baú em
    `CORES` (`loja.js`) e `scripts/fotos_uniformes.py <slug>`, `scripts/previas_clubes.py <slug>` (prévia da página do clube). Ídolos: `docs/features/idolos.md`.
13. O que não couber: `[dispensa."<item>"] <slug> = "<motivo>"` em `src/geral/presenca.toml`.
14. `/revisao/times` local: escudos, uniformes 3D, lendas, ídolos. O dev aprova; então
    `listed = true` e `publicado = true` no mesmo PR, e merge.

## Jogo novo

Pasta nova em `games/` com os times da Geral: um `Item` em `ITENS` de `presenca.py`. Sem os
times (como a velha): uma linha em `NAO_POR_TIME` com o motivo. O teste
`test_todo_jogo_registrado` cobra. Teste novo não deve fixar a lista de times: ler de
`load_teams()` (o piloto do Bahia achou sete assim).
