# Contas: login e perfil do jogador

- **Data:** 2026-12-21
- **Status:** aprovada pelo dev (21/12), em revisão no PR
- **ADRs:** `docs/adr/0002-login-com-email-e-senha.md`

## Objetivo

O jogador cria uma conta, continua conectado e tem um apelido só dele nos joguinhos. É a base para
títulos, sala de troféus, moedas e skins. **Tudo que existe hoje continua aberto a quem não tem
conta**; só moedas e skins vão exigir uma.

## Fora de escopo

- Partidas ligadas à conta, estatísticas, troféus, moedas, skins e foto de perfil (cards próprios).
- Atribuir títulos antigos: o dono fará à mão, no PR das partidas.
- Entrar com Google. Ligar a conta à newsletter ou ao apelido do bolão.

## Contratos

- Chave `CONTAS` (padrão `False`): desligada, não há rotas, link no topo nem reserva de apelido.
- Páginas: `GET /conta` (perfil, ou entrar/criar), `/conta/criar`, `/conta/esqueci`.
- Formulários (`POST`): `/conta/criar`, `/conta/confirmar`, `/conta/entrar`, `/conta/sair`,
  `/conta/esqueci`, `/conta/nova-senha`, `/conta/apelido`, `/conta/senha`, `/conta/apagar`.
- Senha: 8 a 128 caracteres; scrypt `n=2**14, r=8, p=5`, sal de 16 bytes por conta.
- Telas do código com endereço próprio (`GET /conta/confirmar` e `/conta/nova-senha`, com `?pedido=`):
  recarregar não manda outro e-mail. Formulário vindo de outro site: 403.
- Código: 6 dígitos, vale 15 min e 5 tentativas, preso ao pedido que o gerou (id aleatório no
  formulário): pedir em nome de outra pessoa não afeta o pedido dela.
- Sessão: 90 dias, renovada com o uso no máximo uma vez por dia. Cookie `geral_sessao`, `HttpOnly`,
  `SameSite=Lax`, `Secure` em https; o banco guarda só o hash do token.
- Apelido: as regras das salas (2 a 16, sem palavrão) mais ter letra ou número; único sem contar
  caixa, acento, pontuação, espaço e letra parecida de outro alfabeto. Na sala, apelido de uma conta só vale para ela: 422
  `nickname belongs to an account`.
- Banco: tabelas novas `contas`, `conta_codigos`, `conta_sessoes`, no mesmo SQLite.
- Limites: 10 entradas por rede e e-mail a cada 15 min; 60 por rede somando
  todos; 3 códigos por e-mail e 15 por rede por hora, 20 por rede por dia; 30 por dia no total, dos
  quais 10 guardados para quem esqueceu a senha.

## Critérios de aceite (como testes)

- [x] `test_criar_confirmar_e_continuar_conectado`
- [x] `test_email_com_conta_nao_e_revelado`: a tela é igual; o aviso vai só ao dono do e-mail.
- [x] `test_codigo_vence_em_15_minutos` e `test_quinta_tentativa_errada_trava_ate_o_codigo_certo`
- [x] `test_pedido_de_outro_nao_troca_a_minha_senha`
- [x] `test_esqueci_troca_a_senha_e_desconecta_todos`
- [x] `test_apelido_de_conta_e_so_dela`, em todas as salas (Mano, Garrincha, Figurinha, Prancheta e
  torneios), ao criar, entrar e assistir.
- [x] `test_visitante_joga_tudo_sem_conta`
- [x] `test_apagar_conta_libera_o_apelido`

## Verificação ponta a ponta

Roteiro no navegador, em largura de celular e de computador: criar conta com o código do log, abrir
o Mano a Mano com o apelido preenchido, sair, tentar o mesmo apelido como visitante (recusado) e
jogar com outro.

## Riscos e dúvidas abertas

- A cota da Resend é dividida com as newsletters; o teto de 30 códigos por dia protege. Conferir o
  plano antes de ligar em produção.
