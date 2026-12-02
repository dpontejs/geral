# Garrincha: drible até o gol, por link ou contra o bot

- **Data:** 2026-12-02
- **Status:** aprovada
- **ADRs:** —

## Objetivo

Segundo duelo 3D da Geral, irmão do Mano a Mano (`docs/features/mano-a-mano.md`): o atacante sai
do meio-campo, passa por dois zagueiros e termina chutando contra o goleiro; quem defende decide
todos os duelos daquela posse. Ganha quem lê melhor o amigo (leitura, não reflexo: dev,
2026-12-02), e cada posse vira uma história que rende resenha. Ponte para o futuro jogo de partida
inteira em cartas. Nome "Garrincha", homenagem ao maior driblador (escolha do dev, 2026-12-02).

## Fora de escopo

- Reflexo, tabela/passe (depois de jogar a 1ª versão), partida inteira, campeonato e lista de salas
  (backlog do Mano a Mano), cavadinha e saída do goleiro na finalização.

## Regras (decididas com o dev em 2026-12-02)

- **Posse:** 2 duelos de drible e a finalização. Perdeu a bola em qualquer ponto, acabou a posse.
- **Duelo:** os dois escolhem em segredo (10 s; acabou, ao acaso). Lados vistos pelo atacante.
  Atacante `esquerda | direita | caneta`; zagueiro `esquerda | direita | de_pe` (bote no lado ou
  ficar de pé). Bote no lado do drible: `rouba`. Bote no outro lado: `limpo`. De pé contra drible
  de lado: `apertado`. Bote (qualquer) contra caneta: `estilo` (passa limpo). De pé contra caneta:
  `rouba`.
- **Finalização:** o pênalti do Mano a Mano (`mano.regras.resolver`), com o atacante mirando e
  parando a barra e o defensor escolhendo o lado do goleiro. Chegou com os dois duelos `limpo` ou
  `estilo`: a faixa boa da barra ganha `FAIXA_LIMPO` = +60 em qualquer mira (dev, 2026-12-02: chegar
  limpo deve ser sentido; no canto vai de 120 a 180); com algum `apertado`: faixa normal.
- **Partida:** 5 posses para cada um, alternando, acaba antes quando não dá mais para alcançar;
  empate → posses alternadas até um marcar e o outro não (`Disputa` do Mano a Mano). Quem começa
  atacando é sorteado.
- **Equilíbrio (calibragem):** com os dois lados ao acaso, cada duelo passa 2/3 das vezes e a posse
  chega ao chute 4/9; alvo de 20–30% de gols por posse (simulado: ~25%, com e sem o bônus).
- **Bot:** `facil` ao acaso; `medio` com manias (um lado preferido); `dificil` lê as últimas
  escolhas do humano na partida (ex.: caneta repetida → fica de pé). Na finalização, o bot do Mano.
- Times, uniformes, placar de lâmpadas, W.O. em 30 s, revanche e súmula como no Mano a Mano.

## Contratos

```python
# geral/games/garrincha/tipos.py
Drible = Literal["esquerda", "direita", "caneta"]
Bote = Literal["esquerda", "direita", "de_pe"]
Passagem = Literal["rouba", "apertado", "limpo", "estilo"]


class Duelo(BaseModel):
    drible: Drible
    bote: Bote
    passagem: Passagem


class Posse(BaseModel):
    atacante: int
    duelos: list[Duelo]
    chute: Lance | None  # mano.tipos.Lance


# geral/games/garrincha/regras.py
def duelar(drible: Drible, bote: Bote) -> Passagem: ...
def finalizar(chute: Chute, lado: Lado, duelos: list[Duelo], rng: Random) -> Lance: ...


# geral/games/mano/regras.py: resolver(..., faixa_extra: int = 0)  # padrão = hoje
```

- **Hub de salas:** o de `web/mano.py` vira genérico (`web/salas.py`), parametrizado pela classe da
  sala, pelas ações e pela tabela de súmulas; o Mano a Mano passa a usá-lo sem mudar nada.
- **API** `/api/jogos/garrincha`: `POST /salas` (201), `POST /salas/{id}/entrar`,
  `POST /salas/{id}/acao` (204; ações `driblar {drible}`, `marcar {bote}`, `chutar {alvo, barra}`,
  `defender {lado}`, `revanche`, `sair`), `GET /salas/{id}/eventos` (SSE). Erros como no Mano:
  409 fase ou papel errado / já travou, 422 ação inválida, 404 sala.
- **Páginas:** `/jogos/garrincha`, `/jogos/garrincha/entrar`, `/jogos/garrincha/s/{id}`
  (viva → jogo, encerrada → súmula). Flag `GARRINCHA` (padrão `False`) até a última fatia.
- **Banco:** tabela `garrincha_sumulas` (como `mano_sumulas`); sem migration além do `CREATE`.
- **Cena:** `garrincha-cena.js` sobre `campo-3d.js`, `boneco-3d.js` e `animacao-3d.js`; animações
  do drible em `animacao-drible-3d.js` (a sessão de polimento mexe em `animacao-3d.js`); o voo da
  bola sai de `mano-cena.js` para `bola-3d.js`, que os dois jogos usam.

## Critérios de aceite (como testes)

- [ ] `test_duelo_tabela`: dado cada par drible × bote, `duelar` dá a passagem da tabela acima.
- [ ] `test_posse_acaba_no_roubo`: dado `rouba` no 1º duelo, a posse termina sem 2º duelo nem chute.
- [ ] `test_limpo_alarga_a_faixa`: dada a mesma barra fora da faixa normal e dentro de +60, com
  duelos limpos é gol e com um apertado não é.
- [ ] `test_mano_igual_sem_extra`: `resolver` sem `faixa_extra` dá os mesmos lances de hoje (semente fixa).
- [ ] `test_calibragem_aleatoria`: 10 mil posses ao acaso → 20–30% de gols.
- [ ] `test_escolha_e_secreta`: o atacante não recebe o bote antes do resultado do duelo, nem o zagueiro o drible.
- [ ] `test_prazo_escolhe_ao_acaso`, `test_wo_em_30s`, `test_revanche_troca_quem_comeca`.
- [ ] `test_bot_dificil_le_a_caneta`: humano com 2 canetas nas 3 últimas → bot de pé em ≥ 80%.
- [ ] `test_mano_no_hub_generico`: a suíte do Mano a Mano passa sem mudança depois do hub genérico.
- [ ] `test_flag_desligada_esconde`: com `GARRINCHA=False`, páginas e API dão 404.

## Fatias (um PR cada)

1. Hub de salas genérico; Mano a Mano igual.
2. Regras, disputa, bot e calibragem (Python puro).
3. Sala, API, SSE, páginas e súmula atrás da flag (jogável só pela API).
4. `bola-3d.js` e a cena do drible no rascunho, com fotos e mockups de câmera para o dev.
5. Cola (`garrincha.js`), página jogável, entrada na lista de jogos; flag ligada.

## Verificação ponta a ponta

Portões do AGENTS.md; duas abas jogando uma partida inteira (posse roubada, posse com gol, W.O.)
e uma contra cada nível de bot; fotos quadro a quadro de cada passagem e da finalização.

## Riscos e dúvidas abertas

- **Câmera** (decisão visual do dev, por mockups na fatia 4): proponho atacante de trás dele e
  defensor de trás do zagueiro, virando para trás do goleiro na finalização.
- 30 s de duelo + chute por posse: uma partida de ~5–7 min; se ficar longa, cair para 4 posses.
