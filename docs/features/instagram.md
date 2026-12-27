# Instagram automático com aprovação

- **Data:** 2026-12-10
- **Status:** aprovada; PR 1 (fila e revisão) no ar (#174); PR 2 (gerador) implementado
- **ADRs:** —

## Objetivo

O @jogageral.br ganha posts toda semana sem trabalho manual: o Actions gera os carrosséis a partir do
que o site já tem (joguinhos, Central, notícias das edições, histórias do acervo), o dono aprova na
`/revisao` e o site publica no horário pela API do Instagram. **Sem aprovação, nada sai** (o oposto
das edições, que saem sozinhas). Os posts de 10/12 a 10/01 de `~/geral-instagram` são o modelo.

## Fora de escopo

- Reels e vídeos 3D (render de minutos, música escolhida no app): seguem à mão.
- Stories, respostas a comentários, métricas do Instagram.
- Post por clube em perfil próprio: um perfil só, a Geral.

## Abordagens

- A. Gerar sozinho e o dono publica à mão: sem Meta, mas 10 min por semana do dono.
- **B. Gerar, aprovar num clique, publicar pela API (escolhida pelo dev, 10/12):** fila com estado.
- C. Tudo sozinho, sem aprovação: rompe o combinado; notícia resumida por IA pode sair errada.

## Contratos

- **Banco** (`store.py`): `instagram_posts(id, slug, kind, title, caption, images_json,
  publish_at, status, approved_at, creation_id, media_id, error, created_at)`, único por `slug`
  (`2026-12-22-giro`). `status` ∈ `rascunho|aprovado|publicando|publicado|rejeitado|falhou`.
  Imagens em `data/instagram/<slug>/NN.jpg` (JPEG: a API não aceita PNG).
- **API (token `SUBSCRIBERS_API_TOKEN`, como os rascunhos)**: `PUT /api/instagram/posts/{slug}`
  (multipart: `meta` JSON `{kind, title, caption, publish_at}` + `imagens`) → 204; 409 se o `slug` já
  existe, em qualquer estado (o gerador nunca apaga o que o dono editou). `GET /api/instagram/posts/due` → aprovados com `publish_at` vencido.
  `POST /api/instagram/posts/{slug}/publicando|publicado|falhou` → 204 (transições validadas: 409).
- **Imagens públicas**: `GET /i/{slug}/{n}.jpg` só para `aprovado|publicando|publicado` (a Meta
  baixa por URL); rascunho e rejeitado dão 404.
- **Revisão** (mesmo link assinado): seção "Instagram" na `/revisao` com cards, legenda editável,
  data e hora; `POST /revisao/instagram/{id}/aprovar|rejeitar|legenda|horario` → 303. Post já
  `publicando|publicado`: 409.
- **Geração** (`src/geral/instagram/`, grupo opcional `instagram` no `pyproject` com Playwright):
  `geral instagram [--saida DIR]`, workflow `instagram.yml` todo dia às 19:07 (gera os 7 dias
  seguintes; o que já está na fila fica; o Giro sai na 1ª rodada depois das edições de segunda).
  Pauta fixa: seg joguinho do dia (número já passado), qua **Giro da Geral** (2 tópicos por clube,
  das edições de segunda já enviadas, sem chamar o Gemini), sex **história do acervo** (uma por
  semana, de uma edição já enviada: passou pela revisão). Datas especiais ficam à mão.
- **Publicação** (decisão de 10/12: no site, com o token só na VPS): laço do app a cada 5 min
  (`INSTAGRAM_PUBLICAR`, `web/instagram_publicar.py`): lê os vencidos, marca
  `publicando`, cria os contêineres (carrossel), espera `FINISHED`, publica e marca `publicado` com
  o `media_id`. Login unificado da Meta (o único que o painel oferece a app novo, 11/12): o token
  `EAA...` gerado no painel alcança a conta por `graph.facebook.com` com o ID numérico dela e, num
  app de portfólio empresarial, não expira. O site confere o token uma vez por dia
  (`oauth/access_token_info`) e avisa o dono se ele parar de valer ou ganhar vencimento.
  Falha: `falhou` com o erro e e-mail ao `NOTIFY_EMAIL`; o dono reaprova para tentar de novo.

## Critérios de aceite (como testes)

- [ ] `test_rascunho_nao_e_publicado`: dado post em `rascunho` vencido, quando `due`, então não vem.
- [ ] `test_aprovado_vencido_vem_no_due`: dado `aprovado` com `publish_at` passado, então vem uma vez.
- [ ] `test_publicando_nao_volta_ao_due`: dado `publicando`, quando `due` de novo, então não vem
  (duas rodadas do cron não publicam duas vezes).
- [ ] `test_transicao_invalida_409`: `publicado` → `publicando` dá 409; `rejeitado` → `aprovado` só pela revisão.
- [ ] `test_imagem_de_rascunho_404`: `/i/{slug}/1.jpg` de rascunho dá 404; de aprovado, 200 JPEG.
- [ ] `test_api_sem_token_401` e `test_revisao_sem_link_assinado_403`.
- [ ] `test_put_repetido_nao_apaga_edicao_do_dono`: legenda editada na revisão sobrevive a um 2º PUT (409).
- [ ] `test_publicar_retenta_com_creation_id`: falha depois de criar o contêiner reaproveita o
  `creation_id` guardado em vez de criar outro (respx na API da Meta).
- [ ] `test_giro_usa_so_edicoes_enviadas` e `test_card_vaza_recusa` (o checador do gerador).

## Verificação ponta a ponta

`geral instagram --saida DIR` grava os JPEG locais; com o servidor local, PUT de um post, aprovar
na `/revisao` e `geral instagram publicar --dry-run` mostra as chamadas à Meta sem fazê-las. No ar:
um post real aprovado sai no horário e aparece no perfil.

## Riscos e dúvidas abertas

- Configuração na Meta (app do tipo Empresa com o produto Instagram, conta pública, token gerado
  no painel): só o dono faz; o PR 3 espera por ela. A documentação não deixa claro se o modo de
  desenvolvimento basta para publicar de verdade na própria conta: o 1º post real confirma.
- O carrossel corta todos os cards na proporção do primeiro: os nossos são todos 4:5.
- Morte do job entre publicar e marcar `publicado`: o próximo veria `publicando` parado. Fica parado
  e avisa (o dono confere o perfil) em vez de arriscar post duplicado.
- PRs: 1) fila, imagens e revisão (publicar à mão baixando); 2) gerador e pauta semanal; 3) API.

## Pilares e grade (dev, 11/12)

O Instagram tem ritmo próprio, mais solto que o e-mail: cada pilar lê a fonte direto (padrão COPE,
*Create Once, Publish Everywhere*), e todo post continua passando pela aprovação na `/revisao`.

| Seg | Ter | Qua | Qui | Sex | Sáb | Dom |
|---|---|---|---|---|---|---|
| joguinho | giro | você sabia? | giro | história | joguinho | nesta semana |

- **Giro** (ter, qui): notícias da Central (ge, Séries A a D) dos últimos 3 dias que citam um clube
  da Geral (`Team.mentions`), até 2 por clube, com ao menos 3 clubes. Sem Gemini.
- **Você sabia?** (qua) e **história** (sex): histórias aceitas do acervo, direto da tabela, girando
  os clubes por semana; uma história nunca vai duas vezes ao Instagram (`ref` = `story:<id>`).
- **Nesta semana** (dom): datas da semana e aniversários de ídolos dos clubes com seções especiais.
- **Joguinho** (seg, sáb): sábado pega o jogo seguinte do rodízio.
- API nova (token): `GET /api/central/noticias`, `GET /api/instagram/historias`,
  `GET /api/instagram/refs`; `PUT` de post aceita `ref` no `meta`.
- Aprovação: um e-mail por dia com os rascunhos e "aprovar todos" (#180).
