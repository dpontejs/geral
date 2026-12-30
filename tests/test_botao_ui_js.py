"""The Futebol de Botão's screen helpers (botao-ui.js), run with node like the other modules."""

import json
import math
import shutil
import subprocess
from pathlib import Path
from random import Random

import pytest

from geral.games.botao.mesa import Chute, chutar, formar, indice
from geral.games.botao.sala import trilhas
from geral.web.botao_paginas import MESA

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/botao-ui.js"
VISTAS = [{"lado": lado, "pe": pe} for lado in (0, 1) for pe in (False, True)]
TRIOS = (("maestro", "paredao", "matador"), ("paredao", "maestro", "driblador"))
NOMES = {"zico": "Zico", "pet": "Petković", "galvao": "Mauro Galvão"}
EST = {
    "voce": 0,
    "partida": 1,
    "fase": "vez",
    "da_vez": 0,
    "jogadas": 4,
    "jogadores": [{"apelido": "Ana"}, {"apelido": "Bia"}],
    "trios": [[{"id": "zico"}, {"id": "pet"}, {"id": "galvao"}]] * 2,
}


def rodar(expressao: str, **valores):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as ui from {json.dumps(MODULO.as_uri())};import fs from 'node:fs';"
        "const v = JSON.parse(fs.readFileSync(0, 'utf8'));"
        f"console.log(JSON.stringify({expressao}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=json.dumps({**valores, "M": MESA}),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


# --- the table on the screen ---


def test_tela_e_mesa_ida_e_volta():
    pontos = [[0, 0], [900, 560], [330, 280], [123.5, 47]]
    ida = "v.vistas.map((t) => v.pontos.map((p) => ui.paraTela(p, t, v.M)))"
    volta = f"{ida}.map((l, i) => l.map((p) => ui.paraMesa(p, v.vistas[i], v.M)))"
    assert rodar(volta, vistas=VISTAS, pontos=pontos) == [pontos] * 4
    for vista, tela in zip(VISTAS, rodar(ida, vistas=VISTAS, pontos=pontos), strict=True):
        largura, altura = (560, 900) if vista["pe"] else (900, 560)
        assert all(0 <= x <= largura and 0 <= y <= altura for x, y in tela)


@pytest.mark.parametrize("vista", VISTAS)
def test_todos_atacam_para_o_mesmo_lado(vista):
    """Pulled away from the goal ahead (left, or down on a phone), any side's kick goes to the
    rival's goal, by the angle that goes to the server; and pulled across, not mirrored."""
    lado = vista["lado"]
    casa = [900 - 330, 280] if lado else [330, 280]
    conta = (
        "((t) => ui.puxar(v.b, ui.paraMesa([t[0] + v.puxa[0], t[1] + v.puxa[1]], v.vista, v.M)))"
        "(ui.paraTela(v.b, v.vista, v.M))"
    )
    reto = rodar(conta, b=casa, vista=vista, puxa=[0, 85] if vista["pe"] else [-85, 0])
    assert math.cos(reto["angulo"]) == pytest.approx(-1 if lado else 1)
    assert reto["forca"] == pytest.approx(0.5)
    # to the right of who attacks: down on the lying table, right on the standing one
    direita = rodar(conta, b=casa, vista=vista, puxa=[-85, 0] if vista["pe"] else [0, -85])
    assert math.sin(direita["angulo"]) == pytest.approx(-1 if lado else 1)
    mesa = formar(TRIOS)
    chute = Chute(botao=0, **reto)
    fim = chutar(mesa, lado, chute, Random(1)).quadros[10][indice(lado, 0)]
    assert (fim[0] < casa[0]) if lado else (fim[0] > casa[0])


def test_puxao_curto_desiste_e_longo_tem_teto():
    assert rodar("ui.puxar([100, 100], [90, 100])") is None
    assert rodar("ui.puxar([100, 100], [100, 900])") == {"angulo": -math.pi / 2, "forca": 1}


def test_mira_sem_arrastar_parte_da_bola():
    angulos = rodar(
        "v.d.map((d) => ui.anguloDaBola([100, 100], [200, 100], d))", d=[0, 90, -90, 180]
    )
    assert angulos == pytest.approx([0, math.pi / 2, -math.pi / 2, math.pi])
    assert all(-math.pi <= a <= math.pi for a in angulos)
    assert rodar("[0, 1, -12.5].map(ui.textoDesvio)") == [
        "direto na bola",
        "1 grau à direita da bola",
        "12,5 graus à esquerda da bola",
    ]


# --- the maestro's aim ---

MIRAS = [  # (side, button, angle, force, where the ball is)
    (0, 0, 0.0, 1.0, None),
    (0, 0, 0.12, 0.8, None),
    (0, 0, -0.2, 0.45, None),
    (1, 1, 2.62, 1.0, None),  # from the wing
    (0, 0, 0.0, 0.9, (780, 170)),  # beside the goal
    (0, 0, 0.55, 1.0, (420, 340)),  # off the rail
    (1, 1, math.pi, 0.7, (300, 120)),  # into the heavy paredão
    (0, 0, -0.1, 1.0, (790, 250)),  # into the keeper
]


@pytest.mark.parametrize("mira", MIRAS)
def test_mira_do_maestro_como_o_servidor(mira):
    lado, botao, angulo, forca, bola = mira
    mesa = formar(TRIOS)
    if bola:
        mesa = mesa.model_copy(update={"posicoes": (bola, *mesa.posicoes[1:])})
    assert mesa.estilos[lado][botao] == "maestro"
    lance = chutar(mesa, lado, Chute(botao=botao, angulo=angulo, forca=forca), Random(0))
    pontos = rodar(
        "ui.caminho(v.k, v.M, 9 * v.M.HZ)",
        k={
            "mesa": mesa.posicoes,
            "estilos": TRIOS,
            "lado": lado,
            "botao": botao,
            "angulo": angulo,
            "forca": forca,
        },
    )
    certos = [q[0] for q in lance.quadros[1:]]
    assert len(pontos) == len(certos)
    assert max(math.dist(p, c) for p, c in zip(pontos, certos, strict=True)) < 0.5


def test_alguma_mira_mexe_a_bola_e_faz_gol():
    """The cases above are worth something: they move the ball, hit others and score."""
    mesa = formar(TRIOS)
    lances = []
    for lado, botao, angulo, forca, bola in MIRAS:
        m = mesa
        if bola:
            m = mesa.model_copy(update={"posicoes": (bola, *mesa.posicoes[1:])})
        lances.append(
            (m, chutar(m, lado, Chute(botao=botao, angulo=angulo, forca=forca), Random(0)))
        )
    assert sum(lance.quadros[-1][0] != m.posicoes[0] for m, lance in lances) >= 5
    mexidas = [
        sum(a != b for a, b in zip(lance.quadros[-1], m.posicoes, strict=True))
        for m, lance in lances
    ]
    assert max(mexidas) >= 4


# --- a play on screen ---


def test_lance_na_tela_como_no_servidor():
    mesa = formar(TRIOS)
    lance = chutar(mesa, 0, Chute(botao=0, angulo=0.1, forca=1), Random(0))
    n = len(lance.quadros)
    corpo = {"trilhas": trilhas(lance.quadros)}
    em = rodar(
        "Array.from({ length: v.n }, (_, q) => ui.pecasEm(v.mesa, v.lance, q))",
        n=n,
        mesa=mesa.posicoes,
        lance=corpo,
    )
    assert em == [[list(p) for p in q] for q in lance.quadros]
    meio, depois = rodar(
        "[3.5, 9999].map((q) => ui.pecasEm(v.mesa, v.lance, q))", mesa=mesa.posicoes, lance=corpo
    )
    a, b = lance.quadros[3][1], lance.quadros[4][1]
    assert meio[1] == pytest.approx([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2])
    assert depois == em[-1]


# --- words ---


def test_nome_curto_cabe_embaixo_do_botao():
    nomes = ["Zico", "Mauro Galvão", "Ademir da Guia"]
    assert rodar("v.n.map(ui.nomeCurto)", n=nomes) == ["Zico", "Galvão", "Ademir"]


@pytest.mark.parametrize(
    ("gol", "jogador", "botao", "fala"),
    [
        (0, 0, 0, "Zico, do seu time"),
        (1, 1, 2, "Mauro Galvão, de Bia"),
        (0, 1, 3, "Contra: Zagueiro, de Bia"),
        (0, 0, 4, "Goleiro, do seu time"),
    ],
)
def test_de_quem_foi_o_gol(gol, jogador, botao, fala):
    lance = {"gol": gol, "jogador": jogador, "botao": botao}
    assert rodar("ui.textoGol(v.e, v.l, v.n)", e=EST, l=lance, n=NOMES) == fala


def test_tempo_esgotado_so_sem_lance():
    def esgotou(antes, est):
        return rodar("ui.esgotou(v.a, v.e)", a=antes, e=est)

    depois = EST | {"jogadas": 5, "da_vez": 1}
    assert esgotou(EST, depois)
    assert esgotou(EST, depois | {"fase": "fim"})  # the last play, or nobody playing
    assert not esgotou(EST | {"fase": "lance"}, depois)
    assert not esgotou(EST, EST)  # someone sat in the stands
    assert not esgotou(None, depois)  # just arrived
    assert not esgotou(EST, depois | {"partida": 2})
    fala = "ui.textoEsgotou(v.a, v.e)"
    assert rodar(fala, a=EST, e=depois) == "O seu tempo acabou. Vez de Bia."
    dela = EST | {"da_vez": 1}
    assert rodar(fala, a=dela, e=depois | {"da_vez": 0}) == (
        "O tempo de Bia acabou. Agora é a sua vez."
    )


@pytest.mark.parametrize(
    ("vencedor", "placar", "jogadas", "wo"),
    [
        (0, [3, 1], 20, False),
        (1, [1, 2], 40, False),
        (1, [2, 1], 12, True),
        (0, [1, 0], 12, True),  # ahead, but the match was not over
        (None, [1, 1], 46, False),
    ],
)
def test_fim_por_wo(vencedor, placar, jogadas, wo):
    est = {"vencedor": vencedor, "placar": placar, "jogadas": jogadas}
    assert rodar("ui.foiWo(v.e, v.M)", e=est) == wo


def test_todo_estilo_tem_efeito():
    from typing import get_args

    from geral.games.estilos import Estilo

    assert set(rodar("Object.keys(ui.EFEITOS)")) == set(get_args(Estilo))
