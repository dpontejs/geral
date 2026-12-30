# Futebol de Botão: cada botão é um ídolo

- **Data:** 2026-12-26
- **Status:** aprovada (dev, 26/12)
- **ADRs:** — (física em Python puro; nenhuma dependência nova)

## Objetivo

Duelo 1x1 por turnos: puxar e soltar um botão para levar a bola ao gol. Os três botões de linha são
ídolos, e o estilo de cada um (`estilos-dos-idolos.md`) muda o toque. Demo aprovada pelo dev em 26/12.

## Fora de escopo

- Torneio, mais de duas pessoas, regras oficiais de botão, mesa ou botão personalizado, Futegolfe.
- Visual da demo: a tela final segue a Geral e é aprovada por maquete antes da fatia 3.

## Regras (da demo)

- Três ídolos, um zagueiro comum e um goleiro. Um toque por vez, 20 s; o tempo
  acabou, passa a vez. Três gols vencem; quem sofre recomeça. Gol é o centro da bola passar a linha.
- **Time e botões** *(dev, 28/12)*: a pessoa escolhe o time e depois o trio, de qualquer clube. Os botões têm
  as cores e o escudo do time; o nome do ídolo vem embaixo, em letra branca, sem caixa. Borda de fora branca
  no meu time e preta no rival. Goleiro e zagueiro sem nome.
- **Goleiro** *(dev, 29/12)*: é um botão como os outros. Dá para chutar com ele, os rivais o empurram e ele fica
  onde parar, até o próximo gol. Pesa uma vez e meia um botão comum: com o peso igual, o matador passava de 55%
  no fácil. O robô evita deixar o gol aberto.
- **Um de cada estilo** *(dev, 28/12)*: os três ídolos do trio têm estilos diferentes; repetido, 422. O
  rival pode ter os mesmos.
- **Estilos:** maestro vê o caminho da bola; cobrador põe curva para o gol, até 18° logo depois do toque;
  matador chuta 60% mais forte, afasta o botão rival em que bate (mais que o dobro da distância de um botão
  comum) e erra a mira em até 3,4° (na demo, 4°); driblador atravessa os botões
  rivais, menos o goleiro; paredão pesa duas vezes e meia (era o triplo antes do goleiro solto); folclórico, se tocar na bola, tem 1 chance em 4 de jogar
  de novo (na demo, 1 em 3).
- **Tamanhos** *(dev, 28/12)*: botão com raio 34 numa mesa de 900×560 (era 27, e o escudo sumia no celular),
  inclusive o goleiro, e meia boca do gol 118.
- **Apresentação** *(dev, 29/12)*: 2 s antes da primeira vez (os outros duelos têm 5). O botão em uso só fica
  destacado na vez de quem joga.
- Sozinho, contra o robô: fácil, médio e difícil. O robô desconta o tremor da mira do matador. Empate não existe.
- **Limite de duração** *(novo)*: 40 jogadas; quem tem mais gols vence e, empatado, o próximo gol decide.

## Desenho: quem calcula a física

| Opção | Quando vale | Custo |
|---|---|---|
| **Servidor calcula, a tela só mostra** (*authoritative server*, recomendada) | Turnos: ninguém nota a espera | ~8 ms por chute (medido em Python, 26/12) |
| Quem chuta calcula e avisa | Protótipo entre amigos | Dá para forjar gol e ganhar ingressos |
| Os dois calculam igual (*lockstep*) | Muitos objetos em tempo real | Uma diferença mínima separa as duas mesas |

O navegador tem uma cópia da física só para a mira do maestro; se divergir um pouco, nada quebra.

## Contratos

```python
# geral/games/botao/ (mesa, bot, sala) — puro; rng e relógio entram por fora
class Chute(BaseModel):
    botao: int = Field(ge=0, le=3)
    angulo: float = Field(ge=-math.pi, le=math.pi)
    forca: float = Field(gt=0, le=1)


def chutar(
    mesa: Mesa, lado: int, chute: Chute, rng: Random
) -> Lance: ...  # quadros, mesa final, gol
def escolher(mesa: Mesa, lado: int, nivel: Nivel, rng: Random) -> Chute: ...
```

- **Sala:** `SalaBotao(SalaDeDois)`, com o placar próprio no lugar da `Disputa` de cinco cobranças.
- **API** `/api/jogos/botao`, rotas do `Hub`; ações `cursor {time}`, `time {time}` (`null` solta),
  `estilos {idolos: [{id, estilo}]}` (só com o time travado; fecha a escolha) e `chute {vez, botao, angulo,
  forca}`. `vez` repetida ou antiga = 409; fora dos limites = 422. Quem não escolhe em 60 s fica com o time do
  cursor e os três primeiros ídolos da semana; o robô leva três quaisquer da semana.
- **Evento** `lance`: posições a 30 quadros por segundo; a tela interpola. A próxima vez só abre quando ele acaba;
  com gol, 2 s depois (`FESTA`, provisório), para comemorar sem correr o relógio.
  `{vez, jogador, botao, inicio, prazo, quadros, trilhas, gol, de_novo}`: `trilhas` traz só as peças que se
  mexem (`"0"` é a bola; depois quatro botões e o goleiro de cada lado), `[x, y, x, y...]` desde a mesa do
  estado; trilha mais curta que `quadros` é peça parada no último ponto. Mediana de 3,5 KB, maior de 8 KB.
- **Estado** nas fases `vez` e `lance`: `vez`, `da_vez`, `papel`, `placar`, `jogadas`, `gol_de_ouro`, `mesa` (11
  posições), `trios`, `gols` e, só na fase `lance`, o próprio `lance`, para quem chega no meio. Placar e mesa
  são os de antes do lance até ele passar.
- **Ninguém jogando:** seis vezes seguidas esgotadas, ou os dois sem conexão por 30 s, encerram a partida sem
  vencedor e sem ingressos (`interrompida`). Sair no meio de um lance não desfaz o gol que ele já tem.
- **Telas:** `botao.js` só anima o `lance`; o `estado` que chega antes do fim da animação espera, e gol, "joga de
  novo" e placar só aparecem nela. Cada um vê a mesa do seu lado (meia volta para o lado 1) e ataca para a direita,
  ou para cima no celular. Os números da mesa vão do servidor (`botao_paginas.MESA`). "Mirar sem arrastar" é o mesmo
  chute por lista, dois controles e um botão. Sala, trio e conexão são os da Linha (`sala-de-dois.js`, `trio-tela.js`).
- **Páginas** `/jogos/botao` e `/jogos/botao/s/{id}`. **Banco:** `botao_sumulas`. **Flag** `BOTAO` (`False`).
- **Encaixes:** métricas, partidas da conta (`JOGOS`), ingressos (`PAGA`: 8, +3 se vencer; conferir com a duração
  real), aviso do ganho e os itens por time do `presenca.py` (escudo e cores). Troféu não há: só torneio dá título.

## Critérios de aceite (como testes)

- [ ] `test_gol_quando_o_centro_passa_a_linha`: também atrás do goleiro (a demo emperrava ali).
- [ ] `test_mesmo_chute_mesmo_lance`: mesma mesa, chute e semente dão o mesmo resultado.
- [x] `test_chute_repetido_409` e `test_nao_chuta_na_vez_do_outro`.
- [ ] `test_nada_sai_da_mesa`: 500 chutes ao acaso, nenhum botão fora nem posição inválida.
- [ ] `test_cada_estilo_faz_o_seu`: um caso por estilo, comparado com o zagueiro comum.
- [ ] `test_matador_afasta_o_rival_pelo_menos_o_dobro` e `test_empurrao_e_so_do_matador_no_chute_dele`.
- [ ] `test_bola_parada_na_boca_do_gol_sempre_tem_botao_que_alcanca`.
- [ ] `test_trio_com_estilo_repetido_e_recusado`.
- [ ] `test_estilos_equilibrados`: 45% a 55% entre robôs, nos três níveis. Os 20 trios possíveis jogam uns
  contra os outros, em lados e saídas alternados; o número do estilo é quanto os trios com ele vencem os
  trios sem ele. A medição leva horas em Python (`tests/botao_simulado.py`); o teste fixa os números medidos.
- [ ] `test_lance_de_referencia` (um por estilo) e `test_duracao` (partidas de resultado fixo; mediana de 15 a
  35 jogadas): se a física ou o robô mudar, falham e pedem outra medição.
- [x] `test_robo_dificil_responde_logo`: menos de 300 ms; `test_robo_pensa_fora_do_laco`.
- [x] `test_mira_do_maestro_como_o_servidor`, `test_todos_atacam_para_o_mesmo_lado` e
  `test_pausa_depois_do_gol_nao_come_o_relogio`.
- [x] `test_gol_so_no_placar_quando_o_lance_passa`, `test_vez_so_abre_depois_do_lance` e
  `test_dois_parados_no_gol_de_ouro_acaba_sem_vencedor`.

## Fatias

1. Mesa, estilos e robô. 2. Sala e API. 3. Telas (maquete antes) e partida.
