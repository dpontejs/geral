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

- Três ídolos, um zagueiro comum e o goleiro, que se ajeita sozinho. Um toque por vez, 20 s; o tempo
  acabou, passa a vez. Três gols vencem; quem sofre recomeça. Gol é o centro da bola passar a linha.
- **Estilos:** maestro vê o caminho da bola; cobrador põe curva para o gol; matador chuta 1/3 mais forte e
  erra a mira em até 4°; driblador atravessa os botões rivais, menos o goleiro; paredão pesa o triplo;
  folclórico, se tocar na bola, tem 1 chance em 3 de jogar de novo.
- Sozinho, contra o robô: fácil, médio e difícil. Empate não existe.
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
- **API** `/api/jogos/botao`, rotas do `Hub`; ações `chute {vez, botao, angulo, forca}` e `estilos
  {idolos: [{id, estilo}]}`. `vez` repetida ou antiga = 409; fora dos limites = 422.
- **Evento** `lance`: posições a 30 quadros por segundo; a tela interpola. A próxima vez só abre quando ele acaba.
- **Páginas** `/jogos/botao` e `/jogos/botao/s/{id}`. **Banco:** `botao_sumulas`. **Flag** `BOTAO` (`False`).
- **Encaixes:** ingressos (pela duração real), métricas, partidas da conta, troféus e `presenca.py`.

## Critérios de aceite (como testes)

- [ ] `test_gol_quando_o_centro_passa_a_linha`: também atrás do goleiro (a demo emperrava ali).
- [ ] `test_mesmo_chute_mesmo_lance`: mesma mesa, chute e semente dão o mesmo resultado.
- [ ] `test_chute_repetido_409` e `test_nao_chuta_na_vez_do_outro`.
- [ ] `test_nada_sai_da_mesa`: 500 chutes ao acaso, nenhum botão fora nem posição inválida.
- [ ] `test_cada_estilo_faz_o_seu`: um caso por estilo, comparado com o zagueiro comum.
- [ ] `test_estilos_equilibrados`: 45% a 55% entre robôs. `test_duracao`: mediana de 15 a 35 jogadas.
- [ ] `test_robo_dificil_responde_logo`: menos de 300 ms, fora do laço do servidor.

## Fatias

1. Mesa, estilos e robô. 2. Sala e API. 3. Telas (maquete antes) e partida.
