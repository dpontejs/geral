# Espectador na arquibancada

- **Data:** 2026-12-03
- **Status:** entregue (PRs #162, #163 e o da 4c)
- **ADRs:** —

## Objetivo

Assistir ao vivo a uma partida do Mano a Mano ou do Garrincha, sentado na arquibancada atrás do
gol: de uma sala 1×1 (privada pelo link; pública pedindo a um dos jogadores) e, no torneio, quem
foi eliminado continua assistindo aos jogos que faltam.

## Fora de escopo

- Atraso de transmissão (*broadcast delay*): o espectador nunca vê uma escolha antes do resultado.
- Contar espectadores na súmula ou no placar de campeões.

## Desenho

O espectador é um terceiro tipo de conexão na mesma sala (pub/sub com fan-out), com a sua
**projeção** da sala: a foto de jogador sem nada secreto (`voce: null`, `papel: null`,
`escolha: null`, sem `pedido`). Eventos para todos (`para=None`) chegam a ele; os de um jogador,
não. Ele vê os lances junto com os jogadores (`duelo`, `finalizacao`, `cobranca`): só as escolhas
secretas ficam de fora até a resolução, como já é para o outro jogador. Fala no chat como eles.
Fatias: **4a** Mano 1×1, **4b** Garrincha 1×1, **4c** torneio.

## Contratos

```python
# POST /api/jogos/{mano|garrincha}/salas/{id}/assistir  →  200
class Assistir(BaseModel):  # corpo
    apelido: str = Field(max_length=64)


# resposta: {"espectador": int, "token": str, "pendente": bool}
#   privada: pendente=False, já assiste; pública: pendente=True até um jogador aceitar
# GET .../salas/{id}/eventos?token=<do espectador>  →  o mesmo SSE, com a projeção do espectador


class AcaoAceitarEspectador(BaseModel):  # um dos dois jogadores, numa sala pública
    token: str
    tipo: Literal["aceitar_espectador"]
    espectador: int


class AcaoRecusarEspectador(BaseModel):
    token: str
    tipo: Literal["recusar_espectador"]
    espectador: int


# o espectador só manda AcaoChat; o evento `chat` leva "espectador": true
```

- `foto(jogador)` dos jogadores ganha `espectadores: [{id, apelido, pendente}]` (quem pede aparece
  para os dois; o primeiro que responder decide).
- Salas abertas: partida pública em andamento entra na lista com `"assistir": true`; o link é
  `/jogos/<jogo>/s/<id>?assistir`.
- Ids de espectador a partir de 100 (não colidem com jogadores nem com `PEDIDO`).
- Banco: nada novo (sala em memória).
- Erros: 409 `too many spectators` (teto de 20 por sala), 409 `room is over`, 422 apelido
  inválido (mesmas regras de `validar_apelido`), 403 espectador tentando agir na partida.

## Critérios de aceite (como testes)

- [ ] `test_privada_assiste_pelo_link`: dado uma partida privada em andamento, quando alguém pede
  para assistir, então entra sem aprovação e recebe a foto de espectador.
- [ ] `test_publica_pede_e_um_jogador_aceita`: dado uma partida pública, quando alguém pede, então
  os dois jogadores veem o pedido; quando um aceita, o espectador recebe a foto.
- [ ] `test_recusado_nao_recebe_a_partida`: quando um jogador recusa, o fluxo do espectador encerra.
- [ ] `test_espectador_nao_ve_escolha_antes_do_resultado`: durante a `escolha`, a foto e os eventos
  do espectador não trazem a mira nem o lado do goleiro; o resultado chega aos três.
- [ ] `test_espectador_nao_age`: ação de jogo com token de espectador → 403.
- [ ] `test_espectador_fala_no_chat`: o chat do espectador chega aos jogadores marcado como de
  espectador, com o mesmo limite de 200 caracteres, 1 por segundo e filtro de palavrão.
- [ ] `test_espectador_nao_segura_sala_vazia`: só espectadores conectados → a sala fecha nos 45 s.
- [ ] `test_teto_de_espectadores`: o 21º pedido → 409.
- [ ] `test_partida_publica_aparece_para_assistir`: em andamento, a sala pública lista
  `assistir: true`; privada não aparece.
- [ ] `test_eliminado_assiste_jogo_do_torneio` (4c): quem caiu escolhe um jogo vivo na chave e
  recebe a projeção daquele confronto; na final, abre sozinho.

## Verificação ponta a ponta

```bash
uv run pytest && app local: dois navegadores jogando, um terceiro abre ?assistir
# fotos em 390 e 1366 px: pedido nos jogadores, câmera da arquibancada, lista com "Assistir"
```

## Riscos e dúvidas abertas

- Câmera da arquibancada no Garrincha: o lance anda pelo campo todo; atrás do gol de quem ataca
  pode deixar o drible longe. Decidir na 4b com a foto.
