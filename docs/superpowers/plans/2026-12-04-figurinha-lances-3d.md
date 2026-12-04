# Figurinha, fatia 4b (lances em 3D): plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No resultado da rodada, o seu jogo passa em 3D: até 4 lances (jogada, falta, pênalti) com os
5 de cada lado em campo, câmera de TV lateral seguindo a bola, cada time com a sua camisa.

**Architecture:** Três peças. (1) O servidor sorteia a **camisa** de cada jogador da sala e a manda na
foto e em cada resultado. (2) `roteiro-lance.js`, **puro**: lance do motor + escalações + semente →
roteiro de dados (quadros-chave de cada jogador, eventos da bola, chute e reação do goleiro), testado
com node; é o *Interpreter* do protótipo aprovado. (3) `figurinha-cena.js` sobre `palco-3d.js` toca
uma lista de roteiros em sequência (corrida/marcação de `animacao-drible-3d.js`, bola de `bola-3d.js`,
rede, letreiro). O resultado da 4a vira o placar sobre a cena; a lista de lances fica como alternativa
sem WebGL. O servidor não muda o motor.

**Tech Stack:** JS módulos + Three.js (vendorizado), Python para a camisa; pytest + node; Playwright para fotos/GIF.
**Spec:** `docs/features/figurinha.md` ("Lances em 3D", dev 2026-12-04); protótipo em `~/geral-figurinha-fotos/mockup/prototipo`.

## Global Constraints

- Commits sem escopo, uma linha, sem trailer; nada de push/PR (PR só no fim, dev).
- Mundo do Mano: gol em z = 0, boca x ∈ [−3,66; 3,66], campo para +z; quem ataca ataca esse gol.
- Lances do mesmo jogo iguais em todos os navegadores: só a semente `"{sala}:{partida}:{rodada}:{a}:{b}:{i}"` sorteia.
- Duração somada dos lances mostrados ≤ 26 s (o resultado fica 30 s: `PRAZO_PARTIDA`).
- `prefers-reduced-motion`: sem tremor de câmera, como no Mano.
- Fotos/GIF de cada tipo de lance mostrados ao dev antes da integração (Task 4).

## Review Focus

- Time com vaga vazia ou sem goleiro: o roteiro usa só quem existe; sem goleiro, o de linha da vaga 0 vai ao gol → Task 2.
- Fantasma (b = null) tem camisa e escalação no resultado → Task 1.
- Dois jogadores com a mesma camisa no mesmo jogo: o de fora usa o uniforme `fora` → Task 1.
- Sem WebGL: o resultado mostra a lista da 4a, sem erro → Task 4.
- Chegar no meio do resultado (recarregou): a cena começa no lance em curso pelo relógio do servidor → Task 4.

---

### Task 1: Camisa de cada jogador (servidor)

**Files:** `games/figurinha/sala.py`, `tests/test_figurinha_sala.py`.
**Produces:** `_Jogador.camisa: str` (slug de `TIMES`), sorteada na entrada com o `rng` da sala entre os clubes
ainda livres (todos usados: qualquer um); bots também; o fantasma recebe a primeira livre diferente do rival.
Foto: `jogadores[i].camisa`; cada resultado ganha `"camisas": [[slug, "casa"|"fora"], [slug, "casa"|"fora"]]`
(o segundo veste `fora` se o slug coincidir).

- [ ] **Step 1:** testes `test_camisas_diferentes_ate_acabar`, `test_bots_tem_camisa`, `test_resultado_traz_as_camisas`,
  `test_mesma_camisa_no_jogo_vira_fora`, `test_fantasma_tem_camisa`.
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: cada jogador da sala do Figurinha com a sua camisa`.

### Task 2: O roteiro (`static/geral/roteiro-lance.js`, puro)

**Produces:** `roteiro(lance, ataque, defesa, cartas, semente) -> Roteiro`, onde `ataque`/`defesa` são as escalações
(`[Escalado|null] × 5`, vaga 0 = goleiro) do time que ataca e do que defende, e
`Roteiro = {duracao, origem, resultado, autor, jogadores: [{id, lado: "ataque"|"defesa", goleiro: bool, quadros: [[t, x, z]]}], bola: [eventos], chute: {de, t, alvo: [x, y] (contrato 0–1000), dur, curva}, goleiro: {lado: -1|0|1, t}}`;
`eventos`: `{t, tipo: "com", quem}` | `{t, tipo: "passe", de, para, dur}`.
Regras: **jogada** — posições de partida por setor (ATA perto da área, MEI na intermediária, ZAG/LAT atrás;
defesa espelhada entre a bola e o gol), 1 ou 2 passes entre companheiros até o `autor`, que chuta entre z 11 e 18;
**falta** — o autor parado a 18–24 m, barreira de 2–3 defensores a 9,15 m, chute com curva; **pênalti** — o autor
na marca (z 11), os outros na entrada da área. Alvo pelo `tipo`: gol num canto, defesa ao alcance do goleiro (o goleiro
vai para o lado certo), trave no poste. `duracao` ≤ 6,5 s (jogada), ≤ 4,5 s (falta, pênalti).

- [ ] **Step 1:** `tests/test_figurinha_roteiro_js.py` (node): `test_reproduzivel_pela_semente`, `test_quem_chuta_e_o_autor`,
  `test_passes_so_entre_companheiros`, `test_falta_tem_barreira_a_nove_metros`, `test_penalti_da_marca`,
  `test_gol_entra_e_defesa_fica_com_o_goleiro`, `test_sem_goleiro_o_da_vaga_zero_vai_ao_gol`, `test_vagas_vazias_ficam_fora`,
  `test_duracao_cabe_no_resultado` (4 lances de jogada ≤ 26 s).
- [ ] **Steps 2–5:** falha, implementa, passa, commit `feat: roteiro dos lances do Figurinha como dados`.

### Task 3: A cena (`static/geral/figurinha-cena.js`) e o rascunho

**Produces:** `criarCena(el) -> {vestir(times), tocar(roteiros, {inicio}) -> Promise, pular(), destruir()}`;
`times = [{camisa: [slug, lado], escalacao}, {…}]`. Sobre `criarPalco` (neblina e sol do Garrincha); até 10 bonecos
vestidos com `uniforme({time: slug, uniforme: lado})` e o número pela posição; interpolação suave dos quadros, `correr`
pela velocidade, `marcar` parado na defesa, goleiro com `prontoGoleiro` e mergulho para `goleiro.lado`; bola com
`caminho`/`criarBola`, rede com `sacudirRede`, letreiro GOOOL/DEFENDEU/NA TRAVE em lâmpadas; câmera de TV lateral
seguindo a bola (a do protótipo). Rascunho `docs/features/figurinha-lance-rascunho.html` para fotos.

- [ ] **Step 1:** fotos e GIF dos três tipos (jogada com gol, falta defendida, pênalti na trave), a 1280 e a 390 px; **mostrar ao dev**.
- [ ] **Step 2:** ajustes do dev; commit `feat: cena 3D dos lances do Figurinha com os dois times em campo`.

### Task 4: O resultado com a cena

**Files:** `figurinha.js`, `figurinha.css`, `figurinha.html.j2` (import map). A tela de partida põe a cena no lugar da lista,
com o marcador, a carta do autor e a narração por cima (mockup 4/5); o relógio do servidor diz qual lance está passando
(chegou no meio, começa ali); "Pular" vai ao próximo; sem WebGL fica a lista.

- [ ] **Step 1:** teste do import map (`test_cena_importada_com_a_versao_dos_arquivos` já cobre os módulos novos) e
  `test_lance_em_curso` (node: dado o início e os roteiros, qual lance e em que segundo).
- [ ] **Steps 2–4:** falha, implementa, passa; jogar de ponta a ponta com o `jogar.py` e mostrar fotos/GIF ao dev.
- [ ] **Step 5:** commit `feat: resultado do Figurinha com os lances em 3D`.

Ao fim: rebase sobre `origin/main`, suíte inteira, revisão da branch em contexto limpo.
