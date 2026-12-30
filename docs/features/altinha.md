# Altinha: não deixe a bola cair

- **Data:** 2026-12-26
- **Status:** aprovada (dev, 26/12)
- **ADRs:** —

## Objetivo

De 2 a 8 amigos em roda na praia: tocar na hora certa e mandar a bola difícil para alguém. Quem deixa
cair perde vida; vence quem sobra. Cada um entra com um ídolo, e o estilo dele dá um especial
(`estilos-dos-idolos.md`). Demo aprovada pelo dev em 26/12.

## Fora de escopo

- Times, torneio, placar de recorde de toques.
- Visual da demo: a cena final usa os bonecos 3D e as camisas da Geral, com maquete antes da fatia 3.

## Regras (da demo)

- O círculo fecha na bola; **verde, pode tocar**. Perfeito (até 13% da margem) manda bola venenosa, bom (até
  44%) manda normal, o resto manda fácil. Depois, 1,6 s para escolher quem recebe.
- **A dificuldade cresce** (dev, 30/12): a cada toque a bola acelera e a margem encolhe, pouco no começo e de
  uma vez perto do 18º toque. No começo dá para reagir ao verde; depois, no normal e no difícil, só acerta quem
  antecipa pelo círculo. A tela mostra o **ritmo** (1 a 6, um a cada 4 toques) e a faixa verde do tamanho certo.
- A bola venenosa também aperta a margem de quem recebe (×0,9), e a fácil alivia (×1,1).
- Depois de uma queda, o placar de toques zera, mas a dificuldade volta **só até a metade** (dev, 30/12).
- **Três domínios, escolhidos no próprio toque** (dev, 30/12). Errar a janela do que escolheu derruba a bola,
  mesmo que valesse no simples; o que passar de 3 na carga se perde. Os anéis das três janelas aparecem antes.

  | Domínio | Tecla | Celular | Janela | Carga | Bola que sai |
  |---|---|---|---|---|---|
  | Simples (pé ou coxa) | Espaço | Tocar na tela | 100% | +1 | Pela qualidade |
  | Peito | Q | Botão | 70% | +2 | Um degrau melhor |
  | De efeito (letra, calcanhar, ombro) | W | Botão | 45% | +3 | Sempre venenosa |

  O lance de efeito sai do número da bola, igual em todas as telas. Os robôs arriscam mais no difícil e com vida
  sobrando.
- Três vidas; duas com 6 ou mais na roda *(novo: quem sai cedo não espera demais)*.
- **Quem deixa cair sabe por quê** (dev, 26/12): cedo ou tarde, quanto, e qual especial recebeu.
- **Especial** a cada três domínios. **Arma a qualquer momento**, também com a bola nos outros, pelo botão ou
  pela tecla E, e apertar de novo desarma (dev, 30/12). Vale no próximo passe, ou, no maestro e no paredão, na
  próxima bola que vier; só aí a carga é gasta. Os outros não veem que está armado. Efeitos: maestro amacia a
  próxima bola que vier; cobrador engana o tempo; matador manda bomba; driblador muda o destino no meio; paredão
  segura um erro na próxima bola; folclórico esconde o círculo.
- **Nível da sala**, escolhido pelo anfitrião (dev, 26/12): fácil (margem de 0,30 a 0,145 s, sem vento), normal
  (0,26 a 0,09 s, vento a partir de 8 toques) e difícil (0,235 a 0,065 s, vento a partir de 3, bola mais rápida).
- **Duas praias** (dev, 30/12): Rio e Natal (Morro do Careca e Forte dos Reis Magos, juntos por licença do
  desenho). O servidor sorteia por partida e a revanche troca. A cena já recebe o nome em `entrar({praia})`
  (`rio` ou `natal`); **falta a sala** sortear, guardar e mandar para todos.
- Faltou gente, robôs completam a roda. Quem cai da conexão vira robô até voltar.

## Desenho: quem mede o tempo do toque

| Opção | Quando vale | Custo |
|---|---|---|
| **O aparelho mede, o servidor confere** (recomendada) | A margem é menor que a demora da rede | Um trapaceiro pode mentir dentro do plausível |
| O servidor mede quando a mensagem chega | Jogos sem reflexo | No 4G, a bola cai mesmo com o toque certo |
| Prever e corrigir (*rollback*) | Jogo de luta | Caro, e a queda apareceria e sumiria na tela |

O servidor sorteia o voo e manda igual para todos. Na finta, `para` é o destino falso, e o
verdadeiro sai num evento `finta` no meio do voo. O toque volta com o erro medido, e ele só aceita se
a hora da chegada combina com a bola. Sem resposta até 1,5 s depois da margem, a bola cai.

## Contratos

```python
# geral/games/altinha/ (roda, bot, sala) — puro; rng e relógio entram por fora
class Bola(BaseModel):
    numero: int
    de: int
    para: int
    duracao_ms: int
    folga_ms: int  # a margem desta bola (dev, 30/12): o servidor manda, a tela desenha
    vento: Literal[-1, 0, 1]
    especial: Estilo | None
    mansa: bool  # o maestro que recebe a amaciou


def lancar(roda: Roda, para: int, rng: Random) -> Bola: ...
def tocar(
    roda: Roda, erro_ms: int | None, dominio: Dominio = "simples"
) -> Roda: ...  # None = não tocou; guarda o motivo da queda e o domínio tentado
def limite(bola: Bola, dominio: Dominio) -> int: ...  # a margem daquele domínio, em ms
def usar(roda: Roda, jogador: int) -> Roda: ...  # arma ou desarma (dev, 30/12)
def ritmo(calor: int) -> int: ...  # 1 a 6, para o placar


# Roda.toques: do placar, zera na queda. Roda.calor: da dificuldade, cai à metade.
# Jogador.armado: só o dono vê (`foto`).
```

- **Sala:** própria, sobre o `Hub`, no molde da do Leilão (várias pessoas, robôs, quem cai segue na roda).
- **API** `/api/jogos/altinha`, rotas do `Hub`; ações `toque {numero, erro_ms, dominio}` (padrão `simples`), `passe {numero, para}`, `especial
  {numero}`, `nivel` e `estilos`. Bola antiga = 409; destino fora da roda ou hora implausível = 422.
- **Páginas** `/jogos/altinha` e `/s/{id}`. **Banco:** `altinha_sumulas`. **Flag** `ALTINHA` (`False`).

## Critérios de aceite (como testes)

- [ ] `test_toque_repetido_nao_conta_duas_vezes` e `test_nao_toca_a_bola_do_outro`.
- [ ] `test_rede_lenta_nao_derruba`: toque certo que chega 800 ms depois vale.
- [ ] `test_hora_implausivel_422`: um "perfeito" antes de a bola poder chegar é recusado.
- [ ] `test_queda_diz_o_motivo`: cedo, tarde, sem toque e com cada especial.
- [ ] `test_finta_so_revela_no_meio`: o destino verdadeiro não vai ao navegador antes da hora.
- [x] `test_pessoa_contra_tres_robos` (dev, 30/12), com uma pessoa-modelo em roda de 4: a casual vence de 40 a
  50% no fácil, 25 a 35% no normal e 10 a 20% no difícil; a boa, 35 a 50% no difícil.
- [x] `test_arriscar_vale_a_pena_sem_ser_obrigatorio` (dev, 30/12): para a boa, misturar os domínios dá de 3 a 10
  pontos a mais que só o simples, no normal e no difícil; só peito ou só efeito nunca é a melhor estratégia.
- [x] `test_ninguem_segura_a_bola_para_sempre`: no normal, a casual cai entre 6 e 14 toques dela; 95% das jogadas
  acabam até o 25º toque.
- [ ] `test_estilos_equilibrados`, em roda de dois robôs. `test_duracao`: mediana até 5 min com 4 e 7 com 8
  (simulado só com robôs, 30/12: 3,1 e 4,4), e com 4 nunca abaixo de 2.

## Fatias

1. Roda, especiais e robô. 2. Sala e API. 3. Cena (maquete antes) e som.
