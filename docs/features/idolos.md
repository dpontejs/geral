# Ídolos: quem bate a sua cobrança

- **Data:** 2026-12-21
- **Status:** lista, tela e plano aprovados pelo dev (21/12); em fatias
- **ADRs:** —

## Objetivo

Quem tem conta ganha ídolos dos sete clubes numa caixa da loja, escolhe a ordem deles na sala e os vê
bater as suas cobranças, com aparência própria e nome na camisa. O ídolo também é o retrato do perfil.

## Escolha

Cada ídolo é uma ficha de dados (*data-driven design*) sobre o mesmo boneco: pele, altura, cabelo,
barba e número. Um modelo 3D por pessoa seria mais fiel, mas cada um custaria download, desenho e
manutenção. Só muda o visual (*cosmetic-only*): nada no ídolo toca o chute, a defesa ou o drible.

## Regras (dev, 21/12)

- 35 na primeira leva, 5 por clube: 1 lendário, 2 raros, 2 comuns. Vale jogador em atividade. O dev
  assume o risco do uso de nome e imagem.
- **Caixa de ídolos**, separada da de camisas: 20 a geral, 40 a do clube; 65/27/8, com garantia de 15
  contada à parte. Repetido devolve 4, 8 ou 20; na do clube, o dobro.
- Até 5 por clube, na ordem das cobranças (Mano a Mano) e das posses (Garrincha); depois da 5ª, a
  ordem recomeça. Vale contra pessoa, bot e em torneio; o adversário e a arquibancada veem.
- O nome fica acima do número, na camisa que a pessoa escolheu.
- Aparência só a partir de foto; sem foto, o ídolo não é desenhado.
- Cada ídolo tem como sair do ar; quem já o tem recebe os ingressos de volta.

## Fatias

1. **Boneco:** `idolos.js` (as fichas) e `idolos-3d.js` (cabelo, barba e boca), nome na camisa.
2. **Loja:** a caixa e a coleção.
3. **Sala e partida:** a ordem dos batedores.
4. **Comemorações:** as que têm fonte.
5. **Perfil:** o retrato.

## Contratos

- `idolos.js`: `IDOLOS[id]`, `id` = `<clube>-<nome>`; `visualDoIdolo(id, base)` devolve o `visual` de
  `visual-jogador.js` com a aparência do ídolo e o jeito de bater de `base`; `null` se não existe.
- `aplicarVisual(j, v)` desenha o ídolo (`v.idolo`) e o desfaz quando o boneco vira outro jogador.
- O nome sai só no corpo novo; nas cápsulas (reserva), fica só o número.

## Critérios de aceite (como testes)

- [x] `test_cinco_idolos_por_clube_e_cada_um_se_desenha`
- [x] `test_boneco_volta_ao_normal_depois_do_idolo`
- [x] `test_cabelo_do_idolo_fica_quando_o_corpo_novo_chega_depois`
- [x] `test_nome_do_idolo_na_camisa_e_so_na_dele`
- [x] `test_a_bota_chega_na_bola_no_mais_baixo_e_no_mais_alto`

Pesquisa, fontes e maquete: `~/geral-uniformes/idolos/` (fora do repositório).
