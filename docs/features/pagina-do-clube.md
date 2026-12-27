# Página do clube

- **Data:** 2026-12-27
- **Status:** maquete aprovada pelo dev; feita para o grupo do ABC, vale para todos os clubes

## Objetivo

`/t/<slug>` mostra num lugar só tudo o que a Geral tem de um clube: próximo jogo, Quem é? do dia,
Figurinha, camisas, ídolos, outros jogos e a newsletter. É o link para mandar a uma torcida.

## Contratos

- Só mostra o que o clube tem: sem Quem é? (CSA), sem contas ou com o Figurinha desligado, o bloco some.
- O próximo jogo vem do calendário publicado (`CalendarStore.next_match`), sem consulta ao vivo.
  Horário 0h é horário não definido e não aparece.
- A última edição fica em `/t/<slug>/newsletter`; `/t/geral` continua sendo a edição geral.
- Prévia do link: `static/<slug>/previa.jpg`, por `scripts/previas_clubes.py`. Camisa ou ídolo mudou:
  refazer. Sem ela, vale a `og-image.png` do time.
