# Estilos dos ídolos: ter o ídolo muda o jeito de jogar

- **Data:** 2026-12-26
- **Status:** aprovada (dev, 26/12)
- **ADRs:** — (a lista e as regras são dados; dá para mudar depois)

## Objetivo

Nos jogos novos (Futebol de Botão, Linha de Passe, Altinha e, depois, Futegolfe), o ídolo muda a
partida. A regra é uma só para todos, para cada jogo ser feito em paralelo sem inventar a sua.

## Fora de escopo

- Mano a Mano, Garrincha, Figurinha e Leilão: neles o ídolo segue só visual (`idolos.md`).
- O efeito de cada estilo em cada jogo: fica na página do jogo. Ídolos novos e mudança na loja.

## Regras (aprovadas pelo dev, 26/12)

- **Seis estilos** (*classes*): maestro, cobrador, matador, driblador, paredão e folclórico. Todo ídolo
  tem um. Cada jogo dá um efeito a cada estilo, com uma vantagem e um custo ou limite.
- **Quem não tem, joga: ídolos da semana** (*free rotation*, como no League of Legends). Um de cada
  estilo, seis no total, iguais para todos, com ou sem conta; trocam na segunda-feira, 0h de Brasília.
- **Raridade não dá força** (*sidegrade*). Comum e raro têm um estilo. O lendário tem **dois** e a pessoa
  escolhe um antes da partida: mais opção, nunca os dois juntos.
- **O que a coleção dá:** usar o seu ídolo em qualquer semana, repetir estilo (dois matadores, onde o
  jogo deixar) e a escolha do lendário.

## Escolha

| Decisão | Opções | Custo |
|---|---|---|
| Quem não tem | **Ídolos da semana (recomendada)** | Mauro Galvão, único paredão, fica sempre liberado |
| | Seis genéricos fixos, sem nome | Mais simples, mas sem graça e sem vontade de colecionar |
| | Todos liberados | O mais justo, mas ter o ídolo deixa de importar |
| Raridade | **Dois estilos no lendário (recomendada)** | Sete ídolos com escolha a mais na tela |
| | Poder único por lendário | Mais marcante, mas são 7 poderes para equilibrar em cada jogo |
| | Só aparência | Nada a equilibrar, e nada muda na partida |

## Os 35 (aprovados pelo dev; `?` = Claude não tinha certeza)

| Clube | Lendário (dois estilos) | Raros | Comuns |
|---|---|---|---|
| Flamengo | Zico: cobrador ou maestro | Júnior: maestro · Nunes: matador | Adriano: matador · Petković: cobrador |
| Vasco | Dinamite: matador ou cobrador | Romário: matador · Edmundo: driblador | Juninho: cobrador · Mauro Galvão: paredão |
| Palmeiras | Ademir da Guia: maestro ou driblador `?` | Evair: matador · Dudu: driblador | Alex: maestro · Raphael Veiga: cobrador |
| Bahia | Bobô: maestro ou matador | Beijoca: folclórico · Raudinei: matador | Charles: matador · Marcelo Ramos: matador |
| Náutico | Kuki: matador ou folclórico `?` | Bita: matador · Jorge Mendonça: maestro `?` | Acosta: matador · Jean Carlos: cobrador `?` |
| CSA | Jacozinho: folclórico ou driblador | Dida: matador · Catanha: matador | Peu: driblador `?` · Didira: maestro `?` |
| ABC | Alberi: maestro ou matador `?` | Marinho Chagas: driblador `?` · Wallyson: driblador `?` | Danilo Menezes: maestro `?` · Sérgio Alves: matador |

Pelo primeiro estilo: 14 matadores, 8 maestros, 5 cobradores, 5 dribladores, 2 folclóricos, 1 paredão.

## Contratos

```python
# geral/games/estilos.py
Estilo = Literal["maestro", "cobrador", "matador", "driblador", "paredao", "folclorico"]


def da_semana(
    agora: datetime,
) -> list[str]: ...  # seis ids, um por estilo; mesma semana, mesma lista
def pode_usar(idolo: str, estilo: Estilo, colecao: set[str], agora: datetime) -> bool: ...
```

- Ação `estilos {idolos: [{id, estilo}]}` do `Hub` (`AcaoEstilos`): cada jogo a põe na sua união de ações.
- `idolos.json` ganha `estilos`: um, ou dois no lendário. Emprestado, o lendário vale só no primeiro.
- Quem decide é o servidor, com a coleção da conta (`Hub.colecao`): ídolo ou estilo que não pode, 422.
- A lista é conferida quando a pessoa escolhe; virar a semana no meio não tira ninguém da partida.
- `"fora": true` tira o ídolo também da semana. Sem tabela nova.

## Critérios de aceite (como testes)

- [x] `test_todo_idolo_tem_estilo`: um no comum e no raro, dois diferentes no lendário.
- [x] `test_semana_tem_um_de_cada_estilo`: em 60 semanas seguidas, seis ids, um por estilo, nenhum fora do ar.
- [x] `test_semana_vira_na_segunda_em_brasilia`: domingo 23h59 e segunda 0h dão listas diferentes.
- [x] `test_sem_colecao_usa_so_os_da_semana` e `test_sala_so_aceita_idolo_que_a_pessoa_pode_usar`: 422.
- [x] `test_lendario_emprestado_so_no_primeiro_estilo`.
- [ ] Em cada jogo, `test_estilos_equilibrados`: robô contra robô, cada estilo vence de 45% a 55%.

## Riscos e dúvidas abertas

- **Falta defesa:** com um paredão só, ele nunca sai da semana. A próxima leva deve trazer zagueiros e goleiros.
- **Equilíbrio:** ainda não medido em nenhuma demo; é o que mais pode mudar os efeitos.
