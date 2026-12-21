# 0002. Login dos joguinhos com e-mail, senha e sessão no servidor

- **Data:** 2026-12-21
- **Status:** aceito
- **Substitui:** —

## Contexto

Títulos, troféus, moedas e skins precisam saber quem jogou; hoje só existe o apelido digitado na
sala. O público são os amigos do dono e torcedores no celular. O site é um processo só, com SQLite,
e já envia e-mail pela Resend. A newsletter tem inscrição própria, sem senha.

## Decisão

Conta própria com e-mail e senha (hash scrypt, da biblioteca padrão), e-mail confirmado uma vez por
código de 6 dígitos, e sessão guardada no SQLite, apontada por um cookie. A conta não tem ligação
com a inscrição na newsletter.

## Alternativas consideradas

- Código por e-mail a cada entrada (OTP): não guarda senha, mas o dono preferiu o fluxo conhecido e
  não depender de e-mail para entrar.
- Link mágico: no celular pode abrir em outro navegador e deixar a sessão no lugar errado.
- Entrar com Google (OIDC): o Google bloqueia navegadores embutidos e vira dependência; pode entrar
  depois, na mesma conta.
- Token assinado (JWT) no lugar da sessão: não dá para desconectar um aparelho sem guardar estado.

## Consequências

- Entrar não gasta e-mail; criar conta e recuperar a senha gastam.
- Passamos a guardar hash de senha: exige limite de tentativas e cuidado com backup do banco.
- Quem controla o e-mail controla a conta, por causa da recuperação.

## Como reverter

Trocar só a entrada (para OTP ou Google) custa um PR: a conta continua sendo o e-mail confirmado, e
`senha_hash` deixa de ser usada. Tirar as contas depois das skins custaria os dados dos jogadores.
