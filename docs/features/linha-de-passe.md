# Linha de Passe: quem jogou com quem

- **Data:** 2026-12-26
- **Status:** aprovada (dev, 26/12)
- **ADRs:** —

## Objetivo

Duelo 1x1 de conhecimento: sai um jogador, e cada um responde com outro que esteve no mesmo clube no
mesmo ano. Quem deixa o tempo acabar perde uma vida. Três ídolos dão uma ajuda cada, uma vez por
partida (`estilos-dos-idolos.md`). Demo aprovada pelo dev em 26/12.

## Fora de escopo

- Modo diário, mais de duas pessoas, seleções, técnicos e categorias de base.
- Saber se os dois entraram em campo juntos: a regra é o mesmo clube no mesmo ano.

## Regras (da demo)

- 25 s por resposta e 3 vidas. Nome errado custa 5 s, mas a multa nunca deixa menos de 5 s no
  relógio (nem o aumenta); repetido não vale. Um clube vale 3 vezes por linha.
- Começa por um jogador famoso em atividade depois de 1985. Se ninguém mais serve, linha nova, sem perda.
- Ao travar, a tela mostra três nomes que serviam.
- **Estilos**, um de cada: maestro pula a vez; cobrador ganha 15 s; matador deixa 8 s ao rival nas duas próximas vezes;
  driblador troca o jogador; paredão segura uma queda, só na vez em que é usado: se o tempo acabar, a
  pessoa não perde a vida e a linha recomeça com ela; folclórico mostra três nomes, um serve.
- Sozinho, contra o robô, que conhece mais ou menos gente conforme o nível.

## Desenho: resposta certa que os dados não têm

Hoje há 2.559 jogadores com ano, mas **2.013 só com as passagens pelos 21 clubes do 7a0**: Diego Cavalieri
para em 2008. Recusar resposta certa mata o jogo.

| Opção | Quando vale | Custo |
|---|---|---|
| **Completar os dados e ter o VAR** (recomendada) | Dado aberto nunca fica completo | Uma importação longa e uma tela a mais |
| Só completar | Lista pequena e revisada | O erro que sobrar irrita, sem saída |
| Só o VAR (*human in the loop*) | Entre amigos | Contra o robô não resolve, e seria usado toda hora |

- **Completar:** ler a carreira inteira na Wikipédia em português, com o leitor que já existe (`ptwiki.py`).
- **Estrangeiros (dev, 28/12):** as bases dos outros jogos não têm quem nunca passou pelo Brasil. Entram os
  300 mais conhecidos das Copas e dos prêmios de melhor do mundo (`craques.toml`, critério em
  `scripts/craques_linha.py`). Os menos conhecidos daqui valem como resposta, mas não começam uma linha.
- **VAR:** se o nome é recusado, a pessoa diz o clube e pede a revisão; o rival tem 8 s para aceitar, com o
  relógio parado. Um pedido por vez de responder; negado custa o mesmo que um nome errado: a
  multa preserva 5 s para dar tempo de chamar o VAR. Contra o robô não há quem julgue:
  um toque em "Avisar que está errado" guarda o nome (`linha_var`, resultado `aviso`, clube vazio), uma vez por
  nome recusado, sem mexer na partida.
- O clube do VAR é digitado, com busca em todos os clubes: mostrar os do jogador da vez entregaria a
  resposta a quem erra de propósito. O passe aceito conta para o limite daquele clube na linha.
- Todo pedido fica guardado para corrigir os dados depois.

## Contratos

```python
# geral/games/linha/ (elos, bot, sala) — puro; linha.json gerado por scripts/import_linha.py
class Elo(BaseModel):
    clube: str
    ano: int | None  # None: aceito pelo VAR, os dados não têm o ano


def elos(a: str, b: str) -> list[Elo]: ...
def respostas(linha: Linha) -> list[str]: ...
def responder(linha: Linha, jogador: str) -> Linha: ...  # RespostaInvalida com o motivo
```

- **Sala:** `SalaLinha(SalaDeDois)`, com vidas no lugar da `Disputa`. A fase `selecao` vira a escolha dos três
  ídolos; clube e camisa não existem. Quem trava vê os nomes por 8 s, ou até os dois mandarem `pronto`.
- **API** `/api/jogos/linha`, rotas do `Hub`; ações `resposta {vez, jogador}`, `ajuda {vez, idolo}`, `var {vez,
  jogador, clube}`, `var_voto {vez, aceita}`, `avisar {vez, jogador}` (só contra o robô) e `estilos`.
  Vez antiga ou ajuda gasta = 409; id inexistente = 422.
  Nome recusado não é erro HTTP: vem no campo `recusa` da foto, só para quem respondeu,
  com o `custo` que saiu do relógio de fato. `queda.segurou` diz que o paredão evitou a perda da vida.
- **Busca:** `GET /jogadores` (id, nome, primeiro e último ano) e `GET /clubes` (id, nome), guardados por um dia.
- **Telas:** `linha.js` desenha pela foto da sala; a partida é montada uma vez e só remendada, para o `estado`
  nunca apagar o que a pessoa digita nem tirar o foco. A busca roda no navegador, na ordem de `elos.buscar`.
- **Ingressos:** 9 por partida online e mais 3 para quem vence. `segura` na foto diz que o paredão vale nesta vez.
- **Segredo:** o navegador recebe só nomes e anos, para a busca; os clubes ficam no servidor.
- **Páginas** `/jogos/linha-de-passe` e `/s/{id}`. **Banco:** `linha_sumulas` e `linha_var`. **Flag** `LINHA`.

## Critérios de aceite (como testes)

- [x] `test_mesmo_clube_no_mesmo_ano`, `test_repetido_nao_vale` e `test_clube_esgota_na_terceira`.
- [x] `test_busca_nao_entrega_o_clube`: nada enviado ao navegador liga um nome a um clube antes da resposta.
- [x] `test_homonimos_se_distinguem`: "Romário" traz o de 1985 a 2009 primeiro.
- [x] `test_var_aceito_vale_e_negado_custa`, `test_var_para_o_relogio` e `test_nao_vota_no_proprio_var`.
- [x] `test_ajuda_so_uma_vez` e `test_resposta_repetida_409`.
- [x] `test_multa_nunca_deixa_menos_de_5s_nem_aumenta_o_relogio` e `test_var_negado_segue_a_mesma_regra`.
- [x] `test_paredao_segura_uma_queda_so_naquela_vez` e `test_paredao_se_gasta_ao_responder_e_nao_cobre_o_rival`.
- [x] `test_matador_deixa_8s_ao_rival_nas_duas_proximas`.
- [ ] `test_estilos_equilibrados`: fora da suíte; o matador no difícil fica abaixo de 45% (abaixo).
- [x] `test_nenhum_clube_tem_o_id_de_um_jogador`: o "Eusébio" do Ceará (Q10278354) estava com o id do
  jogador Eusébio (Q162043); corrigido em `clubes.toml`.
- [x] `test_busca_na_mesma_ordem_do_servidor`, `test_a_partida_e_montada_uma_vez_e_so_remendada` e
  `test_desligada_por_padrao_nao_aparece`.
- [x] `test_dados_cobrem`: 95% dos 300 jogadores mais conhecidos com a carreira inteira.

## Medições (28/12, robô contra robô, `tests/linha_simulada.py`)

- **Duração mediana**, sem a escolha dos ídolos: fácil 5,0 min, médio 5,5, difícil 7,0.
- **Nomes do robô** (dono, 28/12: nome obscuro deixa a pessoa sem resposta): o sorteio pesa pela fama. Fora dos
  1.000 mais famosos, o médio caiu de 42% para 4% das respostas e o difícil de 73% para 23% (o fácil nunca sai
  deles). Travar, duração e vitórias entre níveis não mudaram: o médio vence 67% do fácil; o difícil, 70% do médio.
- **Paredão:** proibir o clube vencia só 36% (o robô acha outra resposta); segurar uma queda vence 51% no
  médio e 52% no difícil. Dono, 28/12: vale só na vez em que é usado, para exigir a hora certa.
- **Matador:** com 10 s vencia 43% no médio e 38% no difícil, ainda com o paredão antigo.
  Dono, 28/12: 8 s nas duas próximas vezes do rival, que vence 52% no médio e 41% no difícil.
- O robô não digita nem sente a pressão do relógio: contra gente, o matador deve valer mais.

## Fatias

1. Dados completos e elos. 2. Sala, robô e VAR. 3. Telas (maquete antes).
