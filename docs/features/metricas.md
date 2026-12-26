# Métricas da Geral

- **Data:** 2026-12-09
- **ADRs:** —

## Objetivo

O dono abre `/metricas` e vê como a Geral está indo: visitantes, páginas vistas, partidas e
inscritos, no período (7, 30 ou 90 dias) e dia a dia.

## Escolha

Contador próprio, somado por dia no SQLite do site (*first-party analytics* com *rollup* diário).
Umami/Plausible valem quando origem, campanha e funil importarem; GoAccess sobre o log do Caddy
guarda IP e não conhece partidas; Prometheus + Grafana medem o sistema, não as pessoas (a saúde do
servidor já está no Beszel e no Uptime Kuma).

## Contratos

- **Acesso**: link assinado para `NOTIFY_EMAIL`, vale 30 dias. Sem link bom, `/metricas` mostra um
  botão que manda um novo ao dono (3 por hora, no total).
- **Visita**: página aberta por um navegador (`Sec-Fetch-Dest: document`), resposta 200, sem robô
  conhecido nem pré-carregamento. As páginas do dono não contam.
- **Visitante**: rede + navegador, num hash com chave que muda todo dia e é apagado na primeira
  contagem do dia seguinte. Sem cookie e sem IP gravado; por isso não há visitantes únicos do mês,
  só a média por dia.
- **Origem e retorno** (2026-12-26): `?de=<nome>` no link (letras minúsculas, números e hífen, até 24)
  marca de onde a pessoa veio na primeira vez; os convites dos jogos levam `de=convite`; sem marca,
  "direto". O cookie `geral_de` (180 dias, assinado) guarda só a origem, o dia da chegada e o que já
  foi contado, sem identificar ninguém. Contam uma vez por navegador, no dia da chegada: jogou até o
  fim, criou sala, voltou no dia seguinte e voltou em até 7 dias. Trocar de aparelho conta de novo.
  Até 40 origens novas por dia; o resto vira "outros".
- **Partida**: a que terminou. Mano, Garrincha, Figurinha e Prancheta pelas súmulas (a do torneio em
  si fica fora), Carreira e 7a0 pelo que já guardam; jogos do dia, uma vez por pessoa, por dia e por
  desafio. O duelo da velha por link conta quando o segundo jogador entra.
- **Inscritos**: pelas datas de confirmação e saída. Ao apagar um e-mail (30 dias depois da saída),
  ficam só as duas datas, em `ex_inscritos`.
- **Comparação** com o período anterior só quando o contador cobriu esse período inteiro.
