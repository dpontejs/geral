# Salas abertas

- **Data:** 2026-12-02
- **Status:** proposta
- **ADRs:** —

## Objetivo

Quem quer jogar online e não tem com quem acha uma sala esperando gente: a Prancheta, o Mano a Mano
e o Garrincha listam as salas públicas abertas em /jogos e no topo de cada jogo. Ao criar, a sala é
pública (aparece na lista, entra direto) ou privada (só com link ou código, e o anfitrião aprova
cada entrada).

## Decisões

- Do dev: pública entra direto, sem aprovação (Prancheta até 10 jogadores); privada não aparece e o
  anfitrião aprova cada entrada. O Mano a Mano privado passa a exigir aprovação, como a Prancheta.
- Nossas: o padrão ao criar é **privada** (nada que funciona hoje muda para quem já cria sala); a
  opção "Sala pública" fica no formulário de criação. O texto "Sala privada: só entra quem tem o link
  ou o código" segue o tipo da sala (`publica` no `estado`).
- A aprovação mora na `SalaDeDois` (Mano e Garrincha herdam). Um pedido por vez: a sala tem um só
  lugar, e o pedido usa o id do lugar (1), então a aba do pedido vira a do jogador sem reconectar.
  Um segundo pedido enquanto o primeiro espera leva 409. O pedido cai após 30 s sem conexão.
- A lista mostra só salas esperando gente: Mano/Garrincha com um jogador e sem bot; Prancheta na
  fase `espera` e com vaga. Cada item: jogo, apelido do anfitrião (já passou por `tem_palavrao`),
  time do anfitrião (Mano/Garrincha) e há quanto tempo foi aberta. Até 30 por jogo.
- Atualização por polling leve (10 s, só com a aba visível), sem SSE novo.

## Fora de escopo

- A tela do Garrincha (outra sessão): aqui só o servidor (`abertas()`, `pedir`, `aceitar`/`recusar`).
- O torneio do Mano: entra na lista quando o hub dele tiver `abertas()`; a lista não muda.
- Busca, filtros por time, salas em andamento para assistir.

## Contratos

```python
# Cada hub (web/salas.py Hub, web/prancheta.py Prancheta)
def abertas(self, agora: datetime) -> list[dict]: ...


# item: {"jogo": "mano", "titulo": "Mano a Mano", "id": "k7m2qx",
#        "link": "/jogos/mano/s/k7m2qx", "anfitriao": "Ana", "time": "Flamengo" | None,
#        "aberta_ha": 90}  # segundos

# Cada sala: publica: bool; na_lista() -> {"anfitriao", "time"} | None
# SalaDeDois: pedir(apelido, agora, time) -> (1, token, eventos); ações "aceitar" e "recusar"
#   (só o anfitrião, jogador 0, sem campos); evento "recusado" só para o pedido.

# GET /api/jogos/salas-abertas[?jogo=mano]  →  200 {"salas": [item, ...]}  (Cache-Control: no-store)
# POST /api/jogos/{jogo}/salas  corpo ganha  publica: bool = False
# POST /api/jogos/{jogo}/salas/{id}/entrar  →  200 {"jogador", "token", "pendente": bool}
```

- `estado` ganha `publica`; na SalaDeDois o anfitrião vê `pedido: {apelido, time, time_nome} | None`
  e o pedido vê `{"fase": "pedido", "apelido", "anfitriao", "publica"}`.
- Banco: nada novo (salas vivem em memória).
- Erros: 409 ao pedir com outro pedido esperando, sala cheia ou encerrada; 409 ao agir com o token
  de um pedido; 409 em `aceitar`/`recusar` sem pedido ou por quem não é anfitrião.

## Critérios de aceite (como testes)

- [x] `test_pedido_espera_o_anfitriao_e_entra_quando_aceito` (tests/test_sala_de_dois.py)
- [x] `test_recusado_sai_e_outro_pode_pedir`, `test_um_pedido_por_vez_e_so_o_anfitriao_responde`
- [x] `test_pedido_sem_conexao_cai`, `test_aceito_herda_a_conexao_do_pedido`
- [x] `test_na_lista_so_publica_esperando_gente`
- [x] `test_privada_pede_e_o_anfitriao_aceita`, `test_privada_recusa_e_o_fluxo_do_pedido_acaba`,
      `test_publica_entra_direto_e_aparece_nas_abertas`, `test_criar_sem_dizer_e_privada`
      (tests/test_web_mano.py)
- [x] `test_privada_pede_ao_anfitriao_e_publica_aparece_nas_abertas` (tests/test_web_garrincha.py)
- [x] `test_publica_entra_direto_ate_encher_e_some_das_abertas_ao_comecar`,
      `test_privada_continua_pedindo_e_nao_aparece` (tests/test_web_prancheta.py)
- [x] `test_rota_das_salas_abertas_junta_os_jogos` (tests/test_web_salas.py)

## Verificação ponta a ponta

```bash
DRY_RUN=true SUBSCRIBE_SECRET=dev-local uv run uvicorn geral.web.app:create_app --factory --port 8411
# Navegador A: /jogos/mano, marca "Sala pública", cria. Navegador B: /jogos mostra a sala em
# "Salas abertas"; clica, entra direto. Sala privada: B abre o link, pede, A aceita ou recusa.
```

## Riscos e dúvidas abertas

- Um pedido por vez no Mano/Garrincha: quem abre o link e não espera trava a fila por até 30 s
  depois de fechar a aba.
