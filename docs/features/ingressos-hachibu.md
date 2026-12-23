# Ingressos por treino no Hachibu

- **Data:** 2026-12-23
- **Status:** aprovada (23/12)
- **ADRs:** —

## Objetivo

Quem treina e registra no Hachibu ganha ingressos na Geral. É para o dono e os amigos se motivarem a
treinar: cada atividade vale 15, até 30 por dia de treino, e a Geral avisa na visita seguinte.

## Escolha

- **Como o crédito chega: webhook** (dono, 23/12). O Hachibu avisa a Geral a cada treino, uma vez, sem
  segurar a resposta ao aluno. Se a Geral estiver fora do ar, aquele crédito se perde e fica só no log.
  Alternativas: *transactional outbox* (fila com reenvio, não perde, mais peças) e consulta ao entrar
  (*pull*, se corrige sozinha, mas só credita na visita). Os contratos abaixo servem à outbox sem mudar.
- **Como as contas se ligam: link assinado com confirmação** (*account linking*; dono, 23/12). Parte do
  Hachibu; os e-mails podem ser diferentes. Alternativa: OAuth completo, demais para dois apps do dono.
- O vínculo mora só na Geral, e o Hachibu pergunta por ele: duas cópias poderiam divergir.

## Regras

- 15 por atividade: musculação (com ao menos uma série, ou registrada "sem detalhes"), corrida, pedal,
  cardio e outras modalidades (jiu-jitsu, futebol). Pela tela ou pelo coach.
- Teto de 30 por **data do treino**, não do registro: a terceira atividade do dia não paga.
- Treino lançado depois paga, se a data for do dia da ligação em diante.
- Apagar o treino não tira o crédito. Registrar de novo pode pagar, mas nunca passa do teto do dia.
- Uma conta da Geral por aluno, e um aluno por conta. Ligar de novo troca o vínculo.

## Fora de escopo

- Reenvio de aviso perdido, crédito de treinos anteriores à ligação e aviso dentro do Hachibu.

## Contratos

Fluxo: Perfil do Hachibu → `[Ligar à Geral]` → confirmação na Geral (login antes, se precisar) → volta ao Perfil.

```python
# Geral, para a pessoa
# GET  /conta/hachibu?t=<ticket>  → "Ligar a conta DJPonte ao Hachibu de d•••@gmail.com?"
# POST /conta/hachibu             → grava e volta a {HACHIBU_URL}/perfil?geral=ligada
# POST /conta/hachibu/visto       → 204, fecha o aviso
# Geral, para o Hachibu (Authorization: Bearer HACHIBU_SECRET)
# POST   /api/hachibu/treinos          → 204, mesmo sem vínculo, repetido ou acima do teto
# GET    /api/hachibu/vinculo/{aluno}  → {"apelido": str | None}
# DELETE /api/hachibu/vinculo/{aluno}  → 204
class TreinoIn(BaseModel):
    aluno: int
    sessao: int
    data: date


# Hachibu (sessão do aluno)
# POST   /api/geral/ligar → {"url": str}
# GET    /api/geral       → {"apelido": str | None}   # 502 se a Geral não responder
# DELETE /api/geral       → 204
```

- Ticket: `{aluno, email mascarado, vence em 10 min}` assinado por HMAC com `HACHIBU_SECRET`. Quem ainda
  não entrou na Geral tem o ticket guardado num cookie até o login ou a criação da conta.
- Banco (Geral): `conta_hachibu(conta_id` PK, `aluno` UNIQUE, `ligada_em)`, apagada com a conta. O crédito
  é uma linha em `conta_ingressos` com `motivo='hachibu'` e `ref='<data>/<sessao>'`; o teto soma as da data,
  na mesma transação. Hachibu: sem migração.
- Aviso na Geral: em `/`, `/jogos` e `/conta`, um só com a soma ainda não vista ("2 treinos no Hachibu:
  +30 ingressos"), até fechar. Se o de boas-vindas estiver na tela, espera a próxima visita.
- Configuração: `HACHIBU_SECRET` nos dois; `HACHIBU_URL` na Geral; `GERAL_URL` (pública) e `GERAL_API_URL`
  (rede interna da VPS) no Hachibu. Sem elas, o botão e as rotas não existem. Entram pelo Ansible do infra.
- Erros: ticket vencido ou adulterado → 400 com "volte ao Hachibu e tente de novo"; segredo errado → 401.

## Critérios de aceite (como testes)

Geral:
- [ ] `test_cada_atividade_paga_15`: dado o vínculo, quando chega um treino, então o saldo sobe 15.
- [ ] `test_teto_de_30_por_data_do_treino`: três treinos na mesma data pagam 30; outra data paga à parte.
- [ ] `test_mesmo_treino_paga_uma_vez`: o mesmo aviso repetido não muda o saldo.
- [ ] `test_treino_antes_da_ligacao_nao_paga` e `test_treino_sem_vinculo_nao_paga`.
- [ ] `test_segredo_errado_401`: sem o segredo certo, nenhuma rota `/api/hachibu` lê ou grava.
- [ ] `test_ticket_vencido_ou_adulterado_nao_liga`.
- [ ] `test_ligar_exige_login_e_confirmacao`: abrir o link não liga; após o login a confirmação volta.
- [ ] `test_ligar_de_novo_troca_o_vinculo`.
- [ ] `test_aviso_soma_os_creditos_e_some_ao_fechar`: crédito que chega com o aviso aberto fica para o próximo.

Hachibu:
- [ ] `test_todo_registro_de_treino_avisa_a_geral`: finalizar, registrar depois, corrida, cardio e atividade,
  pela tela e pelo coach.
- [ ] `test_musculacao_sem_serie_nao_avisa`.
- [ ] `test_geral_fora_do_ar_nao_atrapalha_o_treino`: o registro responde normal, e a falha vai para o log.
- [ ] `test_ligar_assina_o_aluno_da_sessao`: o ticket sai com o aluno do cookie, nunca do corpo.

## Verificação ponta a ponta

Os dois sites locais com o mesmo segredo: ligar pelo Perfil, registrar uma corrida e um cardio, abrir a
Geral e ver "+30 ingressos"; um terceiro treino não muda o saldo. Fotos do Perfil, da confirmação e do
aviso, no computador e no celular, para o dono aprovar antes do merge.

## Entregas

1. **Geral:** vínculo, crédito e aviso. 2. **Infra:** segredo e endereços. 3. **Hachibu:** botão e webhook.
