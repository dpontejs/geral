# Ídolos: quem bate a sua cobrança

- **Data:** 2026-12-21
- **Status:** as cinco fatias prontas (22/12)
- **ADRs:** —

## Objetivo

Quem tem conta ganha ídolos dos sete clubes numa caixa da loja, escolhe a ordem deles na sala e os vê
bater as suas cobranças, com aparência própria e nome na camisa. O ídolo também é o retrato do perfil.

## Escolha

Cada ídolo é uma ficha de dados (*data-driven design*) sobre o mesmo boneco: pele, altura, cabelo,
barba e número. Um modelo 3D por pessoa seria mais fiel, mas cada um custaria download, desenho e
manutenção. Só muda o visual (*cosmetic-only*): nada no ídolo toca o chute, a defesa ou o drible.

## Regras (dev, 21/12)

- 35 na primeira leva, 5 por clube: 1 lendário, 2 raros, 2 comuns. O dev assume o risco do uso de
  nome e imagem. Em 26/12/2026 o Gabigol, em atividade, deu lugar ao Nunes: a ficha dele fica no
  catálogo com `fora`, só para a devolução.
- **Caixa de ídolos**, separada da de camisas: 5 a geral, 10 a do clube; 65/27/8, com garantia de 10
  contada à parte. Repetido só com a raridade completa, e devolve 1, 2 ou 5; na do clube, o dobro.
- Até 5 por clube, na ordem das cobranças (Mano a Mano) e das posses (Garrincha); depois da 5ª, a
  ordem recomeça. Vale contra pessoa, bot e em torneio; o adversário e a arquibancada veem.
- Na sala, a aba Ídolos ao lado da Camisa: um toque põe o ídolo na 1ª cobrança, outro o manda para o
  banco. Quem nunca escolheu entra com todos os que tem. A ordem de cada clube volta na próxima sala
  (neste navegador). No torneio, a escolha fica na inscrição. O bot não tem ídolos.
- O nome fica acima do número, na camisa que a pessoa escolheu.
- Aparência só a partir de foto; sem foto, o ídolo não é desenhado.
- Comemoração própria só com fonte, em texto ou foto (12 dos 35); os outros seguem com a sorteada da
  cobrança. Só depois do gol. A gaivota do Catanha nasceu no Málaga, não no CSA.
- Cada ídolo tem como sair do ar (`"fora": true` na ficha): some da loja e das coleções, e quem o tem
  recebe, uma vez, o que pagou pela caixa em que ele veio. Clube que ficar sem uma raridade
  sorteia entre as outras.
- Quem tem os cinco de um clube não abre mais a caixa dele.

## Fatias

1. **Boneco:** `idolos.js` (as fichas) e `idolos-3d.js` (cabelo, barba e boca), nome na camisa.
2. **Loja:** a caixa e a coleção, em `/loja/idolos`.
3. **Sala e partida:** a ordem dos batedores.
4. **Comemorações:** as que têm fonte.
5. **Perfil:** o retrato, na minha sala, na sala pública e no topo do site.

## Contratos

- `idolos.js`: `IDOLOS[id]`, `id` = `<clube>-<nome>`; `visualDoIdolo(id, base)` devolve o `visual` de
  `visual-jogador.js` com a aparência do ídolo e o jeito de bater de `base`; `null` se não existe.
- `aplicarVisual(j, v)` desenha o ídolo (`v.idolo`) e o desfaz quando o boneco vira outro jogador.
- Catálogo da loja em `games/idolos.json`: `id`, `clube`, `nome`, `ano`, `raridade`, `camisa` (a da
  foto), `historia` e, de quem tem, `gesto` (a comemoração em palavras). Fotos em `static/geral/idolos/`, por `scripts/fotos_uniformes.py idolos/`:
  `<id>.webp` (busto) e `<id>-giro.webp`. Ficha ou desenho mudou: refazer a foto.
- `POST /loja/abrir` ganha as caixas `idolos` e `idolos-<clube>`; o resto é o contrato de
  `loja.md`. Elas ficam na mesma `conta_caixas`, e a coluna `caixa` separa as duas coleções e as duas
  garantias. No livro-razão, `idolo-fora` é a devolução de quem saiu do ar, feita quando o app sobe.
- Ação `idolos` `{ordem: [ids]}` nas salas (etapa de uniforme, antes do pronto) e nos torneios: até 5,
  sem repetir, do clube de quem manda. 422 se não for do clube ou da coleção (`Hub.colecao`).
  Trocar de time e revanche desfazem a ordem; o navegador manda de novo a última usada.
- `estado.jogadores[i].idolos` leva a ordem a todos. A cobrança `n` de cada lado é de
  `batedor(ordem, n % 5)`; lugar vazio é um batedor comum. Os da ordem também levantam a taça.
- `festa` na ficha de `idolos.js` é o nome de uma comemoração de `comemoracao-3d.js`; vai no
  `jeito.festa`, que nos outros é o número sorteado.
- `GET /api/colecao` ganha `idolos`, as fichas de quem está na conta.
- `POST /conta/retrato` `{idolo}` (formulário): um dos da conta, ou vazio para tirar; 400 se não for
  dela. Tabela `conta_retratos`, uma linha por conta, apagada com ela. O retrato é o busto da loja
  sobre a cor do clube (`accent` do `teams.toml`); ídolo fora do ar deixa de aparecer.
- O nome sai só no corpo novo; nas cápsulas (reserva), fica só o número.

## Critérios de aceite (como testes)

- [x] `test_cinco_idolos_por_clube_e_cada_um_se_desenha`
- [x] `test_boneco_volta_ao_normal_depois_do_idolo`
- [x] `test_cabelo_do_idolo_fica_quando_o_corpo_novo_chega_depois`
- [x] `test_nome_do_idolo_na_camisa_e_so_na_dele`
- [x] `test_a_bota_chega_na_bola_no_mais_baixo_e_no_mais_alto`
- [x] `test_catalogo_de_idolos_e_o_do_boneco_e_tem_foto`
- [x] `test_caixa_de_idolos_cobra_e_devolve`
- [x] `test_idolos_e_camisas_nao_se_misturam`
- [x] `test_idolo_fora_do_ar_nao_sai_e_devolve_a_caixa`
- [x] `test_a_ordem_vale_para_os_dois_e_para_a_arquibancada`
- [x] `test_so_escala_quem_tem_o_idolo`
- [x] `test_cada_cobranca_e_do_proximo_e_depois_da_quinta_recomeca`
- [x] `test_ordem_no_torneio_vai_para_os_jogos`
- [x] `test_a_festa_do_idolo_e_a_dele_so_no_gol`
- [x] `test_os_gestos_dos_idolos_se_leem`
- [x] `test_o_idolo_vira_o_retrato_no_perfil_na_sala_publica_e_no_topo`
- [x] `test_so_o_idolo_que_a_conta_tem`

Pesquisa, fontes e maquete: `~/geral-uniformes/idolos/` (fora do repositório).
