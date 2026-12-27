# Altinha: não deixe a bola cair

- **Data:** 2026-12-26
- **Status:** aprovada (dev, 26/12)
- **ADRs:** —

## Objetivo

De 2 a 8 amigos em roda na praia: tocar na hora certa e mandar a bola difícil para alguém. Quem deixa
cair perde vida; vence quem sobra. Cada um entra com um ídolo, e o estilo dele dá um especial
(`estilos-dos-idolos.md`). Demo aprovada pelo dev em 26/12.

## Fora de escopo

- Times, torneio, placar de recorde de toques, escolher o tipo de toque.
- Visual da demo: a cena final usa os bonecos 3D e as camisas da Geral, com maquete antes da fatia 3.

## Regras (da demo)

- O círculo fecha na bola; **verde, pode tocar**. Perfeito (até 0,06 s) manda bola venenosa, bom (até 0,135 s)
  manda normal, o resto manda fácil. Depois, 1,6 s para escolher quem recebe. A cada toque, a bola acelera.
- Três vidas; duas com 6 ou mais na roda *(novo: quem sai cedo não espera demais)*.
- **Quem deixa cair sabe por quê** (dev, 26/12): cedo ou tarde, quanto, e qual especial recebeu.
- **Especial** a cada três domínios: maestro amacia a próxima bola que vier; cobrador engana o tempo; matador
  manda bomba; driblador muda o destino no meio; paredão segura um erro; folclórico esconde o círculo.
- **Nível da sala**, escolhido pelo anfitrião (dev, 26/12): fácil (margem 0,30 s, sem vento), normal (0,28 s,
  vento a partir de 8 toques) e difícil (0,20 s, vento a partir de 3, bola mais rápida).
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
    vento: Literal[-1, 0, 1]
    especial: Estilo | None


def lancar(roda: Roda, para: int, rng: Random) -> Bola: ...
def tocar(
    roda: Roda, erro_ms: int | None
) -> Roda: ...  # None = não tocou; guarda o motivo da queda
```

- **Sala:** própria, sobre o `Hub`, no molde da do Leilão (várias pessoas, robôs, quem cai segue na roda).
- **API** `/api/jogos/altinha`, rotas do `Hub`; ações `toque {numero, erro_ms}`, `passe {numero, para}`, `especial
  {numero}`, `nivel` e `estilos`. Bola antiga = 409; destino fora da roda ou hora implausível = 422.
- **Páginas** `/jogos/altinha` e `/s/{id}`. **Banco:** `altinha_sumulas`. **Flag** `ALTINHA` (`False`).

## Critérios de aceite (como testes)

- [ ] `test_toque_repetido_nao_conta_duas_vezes` e `test_nao_toca_a_bola_do_outro`.
- [ ] `test_rede_lenta_nao_derruba`: toque certo que chega 800 ms depois vale.
- [ ] `test_hora_implausivel_422`: um "perfeito" antes de a bola poder chegar é recusado.
- [ ] `test_queda_diz_o_motivo`: cedo, tarde, sem toque e com cada especial.
- [ ] `test_finta_so_revela_no_meio`: o destino verdadeiro não vai ao navegador antes da hora.
- [ ] `test_estilos_equilibrados`, em roda de dois robôs. `test_duracao`: mediana até 5 min com 4 e 7 com 8
  (simulado só com robôs, 26/12: 4,0 e 5,7).

## Fatias

1. Roda, especiais e robô. 2. Sala e API. 3. Cena (maquete antes) e som.
