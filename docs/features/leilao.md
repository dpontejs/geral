# Leilão: dispute os craques com os amigos, sem ver a força

- **Data:** 2026-12-23
- **Status:** entregue atrás da flag `LEILAO` (#221, #222, #223 e o PR da partida em 3D); falta o teste do dev com amigos e ligar a flag
- **ADRs:** — (nada caro de reverter: mesma sala em memória, SSE + POST e SQLite dos outros jogos)

## Objetivo

Jogo online na linha do Figurinha, com confronto direto: de 2 a 8 amigos disputam o mesmo jogador
num leilão ao vivo, sem ver a força dele. Quem entende de futebol sabe até onde ir. O critério do dev:
rápido e fácil como o Figurinha, saber de futebol ajuda, e a escolha de um atrapalha o outro.
Demo aprovada em 2026-12-23: https://claude.ai/artifact/4QsnvMiYPjHEFgDeDYL84e

## Fora de escopo

- Ordens táticas, escalação manual, banco, venda de jogador, multa rescisória, blefe com dicas.
- Fantasmas, torneio, modo diário e várias pessoas no mesmo aparelho (era só da demo).
- Base comum de salas com o Figurinha: só se vier um terceiro jogo assim.

## Regras (as da demo; "minha" = decisão de Claude, a confirmar)

- **Começo:** 80 moedas e cinco reservas fracos (GOL, DEF, MEI, ATA, ATA), de clubes diferentes (no
  máximo 2 do mesmo, se faltar), para ninguém começar entrosado *(minha)*. A cada rodada, +30; o que sobra acumula. 3 vidas.
- **Venda:** aparecem nome, clube, posição, lenda/atual e a habilidade; a força, só depois. Lance de
  +5 ou +10 sobre o atual. Relógio de 10 s; cada lance o devolve a 6,5 s. Quem sai da venda não
  volta; se só resta quem lidera, vende na hora. Sem lance, encalha.
- **Vendas por rodada:** uma por pessoa viva, de 4 a 5 (o teto é da calibragem: com 8 na mesa, sem ele
  a partida passava de 15 min), com posições variadas.
- **Depois da venda:** força e veredito ("Negócio da China!", "Preço justo.", "Pagou caro!") por uns
  4 s. O comprado entra na vaga mais fraca da posição se melhorar o time; senão, é dispensado.
- **Fase:** cada sala soma de −7 a +7 à força de cada jogador, para a turma não decorar os números.
- **Partida:** motor do Figurinha, com habilidades e o entrosamento de lá (3+ do clube, ou 3+ lendas,
  dão +4), no lugar do +2 por par da demo *(minha: uma regra só nos dois jogos)*. Na tela,
  os lances do Figurinha: todos os gols, ao menos quatro lances quando houver, e os pênaltis um a um
  (dono, 24/12; eram dois no máximo, e o placar pulava gols).
  Cada posição tem um peso só na hora da partida (`para_a_partida`): no motor puro, 10 pontos no
  goleiro valiam 11% das vitórias e no atacante 2%, e disputar atacante não compensaria.
- **Confrontos:** sorteados; número ímpar = um folga, nunca o mesmo duas vezes seguidas. Vence o
  último de pé ou, após 8 rodadas, quem tem mais vidas (empate: saldo de gols).
- **Sozinho:** você e 3 robôs, com o limite de cada um sorteado por venda. Quem cai ou fecha a página
  fica fora das vendas, mas o time segue jogando. Chat, revanche, sala aberta/privada e
  arquibancada como no Figurinha.

## Desenho: jogo próprio com o miolo compartilhado (*shared kernel*; dev, 2026-12-23)

- Descartados: modo dentro do Figurinha (risco para um jogo que já faz sucesso) e extrair antes uma
  base comum (mexe no que está no ar sem entregar novidade).
- **Importa do Figurinha, sem alterar:** `Baralho`, `simular`, `aplicar`, `campeao`, a cena 3D dos lances.
- **Lances simultâneos:** a ação leva o valor visto (*concorrência otimista*); valor já superado = 409,
  e ninguém paga mais do que viu na tela. O prazo é do servidor (*soft close*).

## Contratos

```python
# geral/games/leilao/ (pregao, elenco, bot) — puro; o rng e o relógio entram por fora
class Lote(BaseModel):
    carta: str
    valor: int = 0
    lider: int | None = None
    fora: tuple[int, ...] = ()


def baralho_da_sala(baralho: Baralho, semente: str) -> Baralho: ...  # força com a fase, de 1 a 99
def reservas(baralho: Baralho, usadas: set[str], rng: Random) -> list[Escalado | None]: ...
def vendas_da_rodada(baralho, usadas: set[str], vivos: int, rng) -> list[str]: ...
def dar_lance(lote: Lote, jogador: int, valor: int, moedas: int) -> Lote: ...  # JogadaInvalida
def contratar(time, carta: Carta, baralho) -> tuple[list[Escalado | None], bool]: ...
def limite_do_bot(carta: Carta, time, moedas: int, perfil, baralho, rng) -> int: ...
```

- **Sala** (`games/leilao/sala.py`): fases `espera → venda → vendido → partida → fim`, no `Hub`.
- **API** `/api/jogos/leilao`, rotas do `Hub`; ações `comecar`, `lance {lote, valor}`, `fora {lote}`,
  `visto`, `chat`, `uniforme`, `revanche`, `sair`. 409 fase errada, lance superado ou sem moeda; 422 inválida.
- **Segredo:** `estado` só leva `forca` depois de `vendido`; o limite dos robôs nunca sai do servidor.
- **Páginas:** `/jogos/leilao` e `/jogos/leilao/s/{id}`. **Banco:** `leilao_sumulas`, só `CREATE`.
- **Flag** `LEILAO` (padrão `False`). Encaixes: ingressos (12 + 4, como o Figurinha; recalibrar com a
  duração real), métricas, partidas da conta, sala de troféus e `presenca.py`.

## Critérios de aceite (como testes)

- [x] `test_dois_lances_iguais`: dois lances de 25 → o primeiro lidera, o segundo recebe 409 e não paga.
- [x] `test_lance_da_venda_anterior`: lance com o `lote` antigo → 409.
- [x] `test_forca_nao_vaza_antes_da_venda`: nenhum evento ou foto, nem da arquibancada, traz a força.
- [x] `test_lance_devolve_o_relogio` e `test_vende_quando_so_resta_o_lider`.
- [x] `test_moeda_so_sai_de_quem_comprou`, uma vez só, e `test_sem_moeda_409`.
- [x] `test_nao_age_por_outro_jogador`: o token de um nunca dá lance por outro.
- [x] `test_quem_cai_fica_fora_da_venda` e `test_folga_nao_se_repete`.
- [x] `test_saber_ajuda`: contra 3 leigos, quem estima bem a força vence ≥ 30% (sorte seria 25%).
- [x] `test_duracao`: simulado, mediana ≤ 12 min com 4 na mesa e ≤ 17 min com 8 (eram 10 e 15 com
  dois lances por partida).
- [x] `test_flag_desligada_esconde`: páginas e API dão 404.
- [x] Os testes do Figurinha seguem passando sem alteração.

## Fatias (um PR cada, atrás da flag)

1. Motor: vendas, reservas, fase, robôs, calibragem por simulação.
2. Sala online: API, SSE, quedas, revanche, súmula e métricas.
3. Telas do leilão, celular primeiro, com partidas da conta e ingressos.
4. Partida em 3D. Depois, o dev testa com amigos e liga a flag.

## Verificação ponta a ponta

Portões do AGENTS.md; 3 navegadores e 1 robô até o campeão, com lances simultâneos pela API; uma
partida sozinho; queda e volta no meio de uma venda; fotos em 360 px e no computador.

## Riscos

- Com 8 pessoas pode ficar longo: se `test_duracao` falhar, cai o número de vendas por rodada.
- A força base é a do Figurinha: quem joga muito lá leva alguma vantagem, mesmo com a fase.
- Um deploy derruba as salas abertas, como nos outros jogos.
