# Seleção de times estilo PES (Mano a Mano e Garrincha)

- **Data:** 2026-12-02
- **Status:** fatias 1–3 feitas (branch `feat/mano-selecao`); estética aprovada pelo dev em
  2026-12-02. Mockup em `docs/features/mano-selecao-rascunho.html`; fotos do fluxo em
  `~/geral-selecao-fotos/fluxo/`. Falta a fatia 4 (torneio).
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
   prévia do boneco de cada lado. Ao abrir a etapa os dois vestem o titular; mesmo time nos dois
   lados: a casa veste o titular, o de fora a reserva, e cada um fica bloqueado no seu (o botão
   do outro apaga). "◄ Time" destrava o time de quem apertou e volta os dois à grade (uniformes e
   "Pronto" zerados).
4. Os dois "Pronto": a partida começa (`_comecar_jogada`, como hoje).
5. **Prazo**: a seleção inteira tem `PRAZO_SELECAO` (60 s; relógio na faixa). Venceu: o servidor
   trava o que estiver no cursor (time) e o titular (ou o que sobrar). Não é W.O.
6. **W.O.**: quem fica `AUSENCIA` (30 s) sem conexão durante a seleção perde por W.O., como na
   partida; `sair` na seleção também.
7. **Bot**: escolhe na hora, time sorteado entre os outros cinco e o uniforme que não colide. A
   pessoa vê a grade do bot já travada.
8. **Revanche**: volta à seleção com as escolhas anteriores no cursor; dois "Confirmar" e dois
   "Pronto" repetem o confronto (ou cada um troca). Decidido assim (e não "repete direto") para
   a revanche servir de troca de time sem sair da sala; o bot continua travado no time dele.
9. **Torneio** (fatia 4, ainda não feita): as salas do torneio são `Sala(..., selecao=False)`,
   como hoje: o time vem da inscrição e cada confronto entra direto na partida, sem nova seleção
   (colisão de camisa: o segundo da chave veste a reserva). A inscrição vai trocar o chip de time
   e a ação `trocar_time` pela grade de `selecao.js` sozinha (sem VS, sem o outro lado), mandando
   `trocar_time` ao travar; o uniforme continua decidido na hora do confronto. Até lá o torneio
   segue com o chip e `NovoTorneio.time` obrigatório.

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
- Front: `src/geral/static/geral/escolha.js` (o passo antes da sala: sem Three.js, abre sem esperar o 3D;
  `conectar` espera por ele), `selecao.js` (a seleção ao vivo na sala) + `selecao.css` (módulo comum, usado por `mano.js`,
  `garrincha.js` e a inscrição do torneio). Escudo por `data-escudo` vindo do template
  (`Team.logo`), nunca URL montada no JS.
- Banco: nada (tudo em memória). Sem flag de ambiente: as duas telas entram juntas, no mesmo PR.
  `SalaDeDois(selecao=...)` liga a seleção por sala (os hubs do Mano e do Garrincha ligam; o
  torneio não); `criar_mano`/`criar_garrincha(selecao=False)` só nos testes do turno.
- O uniforme não tem "cursor" próprio: `uniforme` já é a escolha, vista ao vivo pelo outro, e
  `pronto` confirma. Depois de "Pronto", `uniforme` dá 409.
- A grade vem do template (`<script id="mn-times">`, de `GRADE` em `games/mano/times.py`, com
  `Team.logo`); `mano.js` e `garrincha.js` não têm mais a lista de times.

## Critérios de aceite (como testes)

- [x] `test_selecao_abre_so_com_os_dois_dentro`: sala com o anfitrião sozinho fica em `espera`;
  quando o segundo entra, `fase == "selecao"`, `etapa == "time"`.
- [x] `test_sala_privada_aprova_antes_da_selecao`: com um pedido pendente a fase segue `espera`
  para o anfitrião e `pedido` para quem pediu; `aceitar` abre a seleção para os dois.
- [x] `test_cursor_aparece_para_o_outro`: `cursor` de um gera `estado` para os dois com o novo
  cursor; cursor repetido não gera evento.
- [x] `test_entram_time_uniforme_confirmam_partida`: time → time → uniforme → uniforme → pronto →
  pronto: a primeira jogada começa com os times e uniformes escolhidos na foto dos jogadores.
- [x] `test_mesmo_time_bloqueia_o_uniforme_ja_escolhido`: Fla × Fla, o primeiro pega titular; o
  segundo recebe `bloqueado == "casa"` e `uniforme: "casa"` dá 409.
- [x] `test_prazo_trava_o_cursor`: vencido `PRAZO_SELECAO`, quem não confirmou fica com o time do
  cursor e o uniforme livre, e a partida começa.
- [x] `test_wo_na_selecao`: um lado 30 s sem conexão durante a seleção: `fim` com W.O. para ele.
- [x] `test_bot_escolhe_sozinho`: sala com bot entra na seleção com o lado do bot travado e pronto;
  a pessoa confirma e a partida começa.
- [x] `test_revanche_volta_a_selecao_com_as_escolhas`: depois do `fim`, dois `revanche`: fase
  `selecao` com cursores nos times anteriores.
- [x] `test_acao_fora_da_fase_da_409`: `cursor` em jogo, `pronto` na etapa `time`.
- [ ] `test_torneio_inscricao_guarda_time_e_uniforme` (fatia 4).
- [x] Página: `selecao.js` importa de `boneco-3d.js` só `montarJogador`, `vestirJogador`,
  `uniforme`, `aplicarVisual`, `descansar`, `largarJogador` (`test_selecao_vem_com_os_escudos_e_importa_so_o_boneco`).

## Verificação ponta a ponta

```bash
uv run pytest && SUBSCRIBE_SECRET=x uv run uvicorn geral.web.app:create_app --factory --port 8461
```

Duas janelas (celular 390 px e desktop): criar sala privada, pedir, aceitar, escolher times vendo
o cursor do outro, Fla × Fla para ver o uniforme bloqueado, Pronto nos dois, jogar até o fim,
revanche. Contra o bot: só um lado escolhe. Fotos em `~/geral-selecao-fotos/`.

## Identidade da Geral e seleção antes da sala (2026-12-02)

O dev trocou o azul do PES pela cara da Geral, com um toque 16-bit (rascunho aprovado:
`docs/features/selecao-geral-rascunho.html`; fotos em `~/geral-selecao-geral-fotos/`):

- Folha de papel com faixa de lâmpadas (título e relógio em Doto), o confronto como o placar do
  Maracanã (nomes em lâmpada, "X" no meio, escudo real sobre uma placa de papel), cartões de papel
  todos do mesmo tamanho. Amarelo é "meu": meu cursor acende o cartão; o do outro é só a moldura
  tracejada. Cor de clube só no escudo e no uniforme de verdade.
- 16-bit: bordas e sombras em degrau (cantos sem o pixel da quina), seta de pixel e aba 1P/2P em
  Doto ao lado do cartão, `steps()` em tudo (o cartão pula em 2 quadros ao mover, pisca 3 vezes ao
  travar, a ► do "Confirmar" pisca), nada com `prefers-reduced-motion`.
- **Escudos 16-bit** (pedido do dev): 48×48, pixel art de verdade, não o escudo reduzido.
  `scripts/escudos_pixel.py --tracar` decalca o escudo real numa grade exata de 46×46 (forma e cor
  decididas por maioria, paleta curta por clube) e grava um mapa de texto por escudo em
  `scripts/escudos-pixel/` (um caractere por pixel). O mapa é a fonte e foi limpo à mão: letras em
  fonte de pixel (ABC, CSA, CRF, CNC, 1901, CR, GV), estrelas, a caravela do Vasco, o anel e o
  escudinho com P do Palmeiras. Rode o script sem `--tracar` para gerar
  `static/geral/escudos-16bit/{slug}.png`, com o contorno de 1 px cor de papel (segura ABC e Vasco
  no preto do placar; nada de placa atrás). Sempre em múltiplo inteiro de 24 px (48 px de tela num
  celular 2×) com `image-rendering: pixelated`. Uma versão a partir do Nano Banana em 64×64 foi
  testada e descartada pelo dev. Nome do time sempre embaixo.
- **Seleção antes, formulário depois, nunca juntos**: criar sala (Mano e Garrincha, todo modo:
  amigo, bot, torneio) abre na escolha do time sozinha (`criarEscolha`); confirmar leva ao
  formulário, que mostra "Seu time" com "◄ Trocar time" e não tem grade. Entrar num torneio
  também escolhe antes. A grade que ficava dentro do formulário do torneio saiu.
- **Quem cria chega com o time travado** na primeira seleção da sala (já confirmou na escolha),
  com "Trocar" dentro dos 60 s; contra o bot isso pula direto para o uniforme. Na revanche o time
  volta só ao cursor, como antes; quem entra escolhe ao vivo.

## Fatias

0. Mockup estático e esta página. **Feito**; estética aprovada.
1. Regra pura em `SalaDeDois`: fase `selecao`, ações, prazo, bot, W.O., revanche. **Feito**
   (`tests/test_sala_selecao.py`, nos dois jogos).
2. Hub e API: modelos em `salas.py`, `time` opcional na entrada. **Feito**
   (`tests/test_web_selecao.py`).
3. Tela: `selecao.js`/`selecao.css`, ligada no `mano.js` e no `garrincha.js`; formulários sem o
   chip de time; fotos. **Feito**.
4. Torneio: a inscrição usa a grade (`docs/features/mano-torneio.md`, telas 3 e 4).

## Riscos e dúvidas abertas

- Rótulos: o mockup usa CASA/FORA e "Aleatório" (conteúdo em pt-BR); o PES original diz
  HOME/AWAY/RANDOM. Confirmar com o dev.
- A estética azul do PES foge do placar amarelo da Geral; no mockup o amarelo fica só no cursor,
  no título e nos botões. Confirmar.
- Escudos dependem do CDN da ESPN no navegador (como o placar da newsletter); sem rede, sobra o
  nome do time.
- Com 6 times a grade é 3 × 2; com mais times o desenho aguenta até 4 × 3 sem rolar.
