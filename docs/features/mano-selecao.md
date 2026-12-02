# Seleção de times estilo PES (Mano a Mano e Garrincha)

- **Data:** 2026-12-02
- **Status:** proposta. Mockup em `docs/features/mano-selecao-rascunho.html` (fotos em
  `~/geral-selecao-fotos/mockup/`), esperando o dev aprovar a estética antes do código.
- **ADRs:** —
- **Depende de:** `SalaDeDois` (`src/geral/games/sala_de_dois.py`), o hub `src/geral/web/salas.py`
  e o pedido de entrada da sala privada (`docs/features/salas-abertas.md`).

## Objetivo

Hoje o time é um chip no formulário de criar/entrar, escolhido às cegas antes de saber quem é o
adversário. A seleção passa a ser uma tela própria, no estilo "Select Team" do PES / Winning
Eleven do PS2: os dois já dentro da sala, CASA à esquerda e FORA à direita, cada um com a sua grade
de escudos (os reais, da ESPN), os dois escolhidos grandes no topo com VS no meio, cursor amarelo
piscando, o cursor do outro visto ao vivo, "Aleatório" no rodapé; depois o uniforme (titular ou
reserva) com o boneco da partida girando. Os dois confirmam e a partida começa. Vale para o Mano a
Mano e o Garrincha (está tudo na `SalaDeDois`) e para a inscrição do torneio.

## Fora de escopo

- Times novos, escudos desenhados ou guardados no repo (o escudo é `Team.logo`, URL da ESPN).
- Escolher jogador, número, cabelo ou pele: o visual segue sorteado por `mano-visual.js`.
- Controle por gamepad (as setas do teclado bastam; toque no celular).
- Mudar `boneco-3d.js`, `animacao-3d.js`, `campo-3d.js`: a prévia só importa `montarJogador`,
  `vestirJogador`, `uniforme` e `aplicarVisual`.
- Torneio: só a escolha de time e uniforme na inscrição; a chave e as telas do torneio são de
  `docs/features/mano-torneio.md`.

## Fluxo

1. Criar e entrar pedem só o apelido (o chip de time sai dos formulários). Sala privada: o
   anfitrião aprova o pedido antes de tudo, como hoje; a seleção só abre com os dois dentro.
2. **Time** (`etapa: "time"`): cada um move o cursor na sua grade (setas, toque, "Aleatório") e o
   outro vê o cursor ao vivo. "Confirmar" trava o time (selo OK); dá para destravar enquanto o
   outro não terminou.
3. **Uniforme** (`etapa: "uniforme"`), quando os dois travaram o time: titular ou reserva, com a
   prévia do boneco de cada lado. Mesmo time nos dois lados: quem confirmar o uniforme primeiro
   fica com ele e o outro só pode o outro (o botão apaga). "◄ Time" volta à etapa anterior.
4. Os dois "Pronto": a partida começa (`_comecar_jogada`, como hoje).
5. **Prazo**: a seleção inteira tem `PRAZO_SELECAO` (60 s; relógio na faixa). Venceu: o servidor
   trava o que estiver no cursor (time) e o titular (ou o que sobrar). Não é W.O.
6. **W.O.**: quem fica `AUSENCIA` (30 s) sem conexão durante a seleção perde por W.O., como na
   partida; `sair` na seleção também.
7. **Bot**: escolhe na hora, time sorteado entre os outros cinco e o uniforme que não colide. A
   pessoa vê a grade do bot já travada.
8. **Revanche**: volta à seleção com as escolhas anteriores no cursor; dois "Confirmar" e dois
   "Pronto" repetem o confronto (ou cada um troca).
9. **Torneio**: a inscrição usa a mesma grade (sem VS, sem o outro lado) e a etapa de uniforme;
   o par time/uniforme fica no inscrito e cada confronto entra direto na partida, sem nova
   seleção (colisão de camisa: o segundo da chave veste a outra, como hoje).

## Contratos

`SalaDeDois` ganha a fase `"selecao"` entre `"espera"` e a primeira jogada. O `estado` dela:

```python
# foto(jogador) com fase == "selecao"
{
    "fase": "selecao",
    "prazo": "2026-12-02T20:00:00+00:00",
    "selecao": {
        "etapa": "time" | "uniforme",
        "lados": [  # 0 = casa (o anfitrião), 1 = fora
            {
                "cursor": "flamengo",
                "time": "flamengo" | None,
                "uniforme": "casa" | "fora" | None,
                "pronto": bool,
                "bot": bool,
            },
            {...},
        ],
        "bloqueado": "casa" | "fora" | None,  # o uniforme que este jogador não pode (mesmo time)
    },
    # o resto como hoje: jogadores, placar zerado, publica, pedido...
}
```

Ações novas (`POST /api/jogos/{mano|garrincha}/salas/{id}/acoes`, modelos Pydantic em `salas.py`):

```python
class AcaoCursor(BaseModel):
    tipo: Literal["cursor"]
    time: str  # só move, ao vivo


class AcaoTime(BaseModel):
    tipo: Literal["time"]
    time: str | None  # None destrava


class AcaoUniforme(BaseModel):
    tipo: Literal["uniforme"]
    uniforme: Literal["casa", "fora"] | None


class AcaoPronto(BaseModel):
    tipo: Literal["pronto"]
```

- `POST /salas` e `/entrar`: `time` fica opcional (vira o cursor inicial); `publica`, `bot` como
  hoje. A lista de salas abertas mostra "escolhendo times" no lugar do time do anfitrião.
- `cursor` tem limite próprio (`INTERVALO_CURSOR` = 0,1 s), fora do `INTERVALO_ACAO`; o servidor
  só reenvia `estado` quando o cursor muda.
- Erros: 409 ação fora da fase/etapa ou uniforme bloqueado; 422 time que não está em `TIMES`.
- Front: `src/geral/static/geral/selecao.js` + `selecao.css` (módulo comum, usado por `mano.js`,
  `garrincha.js` e a inscrição do torneio). Escudo por `data-escudo` vindo do template
  (`Team.logo`), nunca URL montada no JS.
- Banco: nada (tudo em memória). Flag `SELECAO_PES` até as duas telas estarem no ar.

## Critérios de aceite (como testes)

- [ ] `test_selecao_abre_so_com_os_dois_dentro`: sala com o anfitrião sozinho fica em `espera`;
  quando o segundo entra, `fase == "selecao"`, `etapa == "time"`.
- [ ] `test_sala_privada_aprova_antes_da_selecao`: com um pedido pendente a fase segue `espera`
  para o anfitrião e `pedido` para quem pediu; `aceitar` abre a seleção para os dois.
- [ ] `test_cursor_aparece_para_o_outro`: `cursor` de um gera `estado` para os dois com o novo
  cursor; cursor repetido não gera evento.
- [ ] `test_entram_time_uniforme_confirmam_partida`: time → time → uniforme → uniforme → pronto →
  pronto: a primeira jogada começa com os times e uniformes escolhidos na foto dos jogadores.
- [ ] `test_mesmo_time_bloqueia_o_uniforme_ja_escolhido`: Fla × Fla, o primeiro pega titular; o
  segundo recebe `bloqueado == "casa"` e `uniforme: "casa"` dá 409.
- [ ] `test_prazo_trava_o_cursor`: vencido `PRAZO_SELECAO`, quem não confirmou fica com o time do
  cursor e o uniforme livre, e a partida começa.
- [ ] `test_wo_na_selecao`: um lado 30 s sem conexão durante a seleção: `fim` com W.O. para ele.
- [ ] `test_bot_escolhe_sozinho`: sala com bot entra na seleção com o lado do bot travado e pronto;
  a pessoa confirma e a partida começa.
- [ ] `test_revanche_volta_a_selecao_com_as_escolhas`: depois do `fim`, dois `revanche`: fase
  `selecao` com cursores nos times anteriores.
- [ ] `test_acao_fora_da_fase_da_409`: `cursor` em jogo, `pronto` na etapa `time`.
- [ ] `test_torneio_inscricao_guarda_time_e_uniforme` (fatia 4).
- [ ] Página: `selecao.js` importa de `boneco-3d.js` só `montarJogador`, `vestirJogador`,
  `uniforme`, `aplicarVisual` (teste de módulos como em `tests/test_web_garrincha_paginas.py`).

## Verificação ponta a ponta

```bash
uv run pytest && SUBSCRIBE_SECRET=x SELECAO_PES=1 uv run uvicorn geral.web.app:create_app --factory --port 8461
```

Duas janelas (celular 390 px e desktop): criar sala privada, pedir, aceitar, escolher times vendo
o cursor do outro, Fla × Fla para ver o uniforme bloqueado, Pronto nos dois, jogar até o fim,
revanche. Contra o bot: só um lado escolhe. Fotos em `~/geral-selecao-fotos/`.

## Fatias

0. Mockup estático (este) e esta página. **Feito**; esperando a aprovação da estética.
1. Regra pura em `SalaDeDois`: fase `selecao`, ações, prazo, bot, W.O., revanche, testes acima.
2. Hub e API: modelos em `salas.py`, `INTERVALO_CURSOR`, `time` opcional na entrada, flag.
3. Tela: `selecao.js`/`selecao.css`, ligada no `mano.js` e no `garrincha.js`; formulários sem o
   chip de time; fotos.
4. Torneio: a inscrição usa a grade e o uniforme (`docs/features/mano-torneio.md`, telas 3 e 4).
5. Tira a flag.

## Riscos e dúvidas abertas

- Rótulos: o mockup usa CASA/FORA e "Aleatório" (conteúdo em pt-BR); o PES original diz
  HOME/AWAY/RANDOM. Confirmar com o dev.
- A estética azul do PES foge do placar amarelo da Geral; no mockup o amarelo fica só no cursor,
  no título e nos botões. Confirmar.
- Escudos dependem do CDN da ESPN no navegador (como o placar da newsletter); sem rede, sobra o
  nome do time.
- Com 6 times a grade é 3 × 2; com mais times o desenho aguenta até 4 × 3 sem rolar.
