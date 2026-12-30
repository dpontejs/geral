"""The Altinha scene's plain maths (altinha-ui.js), run with node like the other modules."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from geral.games.altinha.roda import JANELA, NIVEIS

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/altinha-ui.js"
# the scene's box: 1366x768 and a shorter window, a phone with and without its bar, one lying down
TELAS = [(1330, 530, 100, 46), (1330, 420, 100, 46), (370, 640, 62, 34), (370, 460, 62, 34)]
TELAS += [(612, 336, 62, 34)]
FOLGAS = sorted({f for n in NIVEIS.values() for f in (n.folga_ms, n.folga_minima_ms)})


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
        input=json.dumps(valores),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def cruza(a, b) -> float:
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


# --- the circle on the picture ---


@pytest.mark.parametrize("w,h,lw,lh", TELAS)
def test_ninguem_cobre_ninguem(w, h, lw, lh):
    quadro = """[2, 3, 4, 5, 6, 7, 8].map((n) => {
      const l = ui.lugares(n, v.w / v.h);
      const c = ui.enquadrar(l, v.w, v.h, { baixo: v.lh + 4 });
      const pos = ui.rotulos(c, l, l.map(() => [v.lw, v.lh]), v.w, v.h);
      const mundo = ([x, z]) => ui.projetar(c, [x, 1, z], v.w, v.h);
      return { n, corpos: l.map((x) => ui.caixa(c, x, v.w, v.h)),
        nomes: pos.map(([x, y]) => [x, y, x + v.lw, y + v.lh]),
        bolas: l.flatMap((x, i) => [-1, 1].map((s) => mundo(ui.coluna(x, !i, s)))) };
    })"""
    for roda in rodar(quadro, w=w, h=h, lw=lw, lh=lh):
        corpos, nomes, n = roda["corpos"], roda["nomes"], roda["n"]
        assert len(corpos) == n
        for i in range(n):
            assert 0 <= corpos[i][0] and corpos[i][2] <= w, (n, i, "out of the picture")
            assert h * 0.1 <= corpos[i][1] and corpos[i][3] <= h, (n, i, "out of the picture")
            for j in range(n):
                assert cruza(nomes[i], corpos[j]) < 1, (n, i, j, "a name on a body")
                if j > i:
                    assert cruza(nomes[i], nomes[j]) < 0.03 * lw * lh, (n, i, j, "names")
                    assert cruza(corpos[i], corpos[j]) < 100, (n, i, j, "bodies")
        for x, y, _ in roda["bolas"]:
            assert 0 < x < w and 0 < y < h
            assert not (corpos[0][0] < x < corpos[0][2] and corpos[0][1] < y < corpos[0][3])


# --- the ball ---

VOO = "ui.planejar({ de: [0, 0.5, -2], para: [1, 2], T: v.T, folga: v.folga, altura: v.h })"


@pytest.mark.parametrize("folga", FOLGAS)
@pytest.mark.parametrize("tempo", [420, 640, 1250, 1950])
def test_a_bola_chega_quando_o_circulo_fecha(tempo, folga):
    for altura in (0.72, 1.0, 1.36, 1.82):
        conta = f"(() => {{ const x = {VOO}; const em = (t) => ui.bolaNoVoo(x, t); "
        conta += "return { sai: em(x.saida), chega: em(v.T), fim: ui.cai(x), "
        conta += "chao: em(ui.cai(x) + 0.01), parada: em(ui.cai(x) + 3000), "
        conta += "ys: Array.from({ length: 300 }, (_, i) => em((i * ui.cai(x)) / 299)[1]) }; })()"
        r = rodar(conta, T=tempo, folga=folga, h=altura)
        assert r["sai"] == pytest.approx([0, 0.5, -2])
        assert r["chega"] == pytest.approx([1, altura, 2])
        # a tap at the end of the margin still finds it in the air, body on it and all
        assert r["fim"] >= tempo + folga + 80
        assert r["chao"][1] == pytest.approx(0.13, abs=0.01) == r["parada"][1]
        assert min(r["ys"]) > 0.12
        assert max(abs(a - b) for a, b in zip(r["ys"], r["ys"][1:], strict=False)) < 0.12


@pytest.mark.parametrize("folga", FOLGAS)
@pytest.mark.parametrize("dominio", ["simples", "peito", "efeito"])
def test_o_dominio_escolhido_encontra_a_bola(folga, dominio):
    altos = {
        "pe": (0.13, 0.8),
        "coxa": (0.8, 1.14),
        "peito": (0.88, 1.42),
        "letra": (0.34, 0.5),
        "calcanhar": (0.62, 0.8),
        "ombro": (1.36, 1.56),
    }
    margem = round(folga * JANELA[dominio])
    conta = "v.erros.flatMap((e) => [0, 1, 2, 3, 4, 5].map((n) => ui.truque(n, 0, e))"
    conta += f".map((q) => {{ const x = {VOO}; const t = v.T + e; "
    conta += "const c = ui.encontro(x, t, v.dominio, q); "
    conta += (
        "return { ...c, t, y0: ui.bolaNoVoo(x, t)[1], y: ui.bolaNoVoo(x, c.tc)[1] + c.sobe }; }))"
    )
    for h in rodar("[0, 1, 2, 3, 4].map(ui.alturaDaBola)"):
        r = rodar(conta, T=640, folga=folga, h=h, dominio=dominio, erros=[-margem, 0, margem])
        for c in r:
            baixo, alto = altos[c["parte"]]
            assert baixo - 1e-9 <= c["y"] <= alto + 1e-9
            assert 80 <= c["tc"] - c["t"] <= 300  # soon after the tap
            # never yanked: up a little at most, down no faster than a ball falls
            assert -7 < (c["y"] - c["y0"]) / (c["tc"] - c["t"]) * 1000 < 2


def test_truque_sorteado_pela_bola():
    truques = rodar("Array.from({ length: 60 }, (_, i) => ui.truque(i, i % 4))")
    assert {truques.count(t) >= 12 for t in ("letra", "calcanhar", "ombro")} == {True}
    assert truques == rodar("Array.from({ length: 60 }, (_, i) => ui.truque(i, i % 4))")


def test_finta_troca_o_destino_sem_salto():
    conta = f"(() => {{ const a = {VOO}; const b = ui.virar(a, [-2, 0], 600); "
    conta += "return { antes: ui.bolaNoVoo(a, 600), depois: ui.bolaNoVoo(b, 600), "
    conta += "fim: ui.bolaNoVoo(b, v.T) }; })()"
    r = rodar(conta, T=1200, folga=280, h=1)
    assert r["antes"] == pytest.approx(r["depois"])
    assert r["fim"] == pytest.approx([-2, 1, 0])


def test_embaixadinha_nao_salta_nem_encosta_na_areia():
    conta = "[false, true].map((ruim) => Array.from({ length: 1000 }, "
    pontos = rodar(conta + "(_, i) => ui.bolaNoAr(i * 3, [0.2, 1.3, 0], [0, 0], ruim)))")
    for voltas in pontos:
        assert voltas[0] == pytest.approx([0.2, 1.3, 0])
        for a, b in zip(voltas, voltas[1:], strict=False):
            assert max(abs(x - y) for x, y in zip(a, b, strict=True)) < 0.03
            assert b[1] > 0.4


def test_parte_do_corpo_pela_altura():
    partes = rodar("[0.13, 0.6, 1.0, 1.4, 1.9].map(ui.parteDoCorpo)")
    assert partes == ["pe", "pe", "coxa", "peito", "cabeca"]


# --- the ring and the words ---


@pytest.mark.parametrize("folga", FOLGAS)
def test_circulo_verde_so_na_margem(folga):
    erros = [-folga - 1, -folga, 0, folga, folga + 1]
    aros = rodar("v.erros.map((e) => ui.aro(1000 + e, 1000, v.folga))", folga=folga, erros=erros)
    assert [a["pode"] for a in aros] == [False, True, True, True, False]
    assert aros[2]["r"] == 1  # closed right on the ball
    # and the band drawn is that very window
    assert aros[1]["r"] == pytest.approx(rodar("ui.janela(v.folga)", folga=folga))
    raios = [
        a["r"] for a in rodar("Array.from({ length: 50 }, (_, i) => ui.aro(i * 20, 1000, 280))")
    ]
    assert raios == sorted(raios, reverse=True)


def test_circulo_dos_especiais():
    some = rodar("[300, 400, 900].map((t) => ui.aro(t, 1000, 280, 'folclorico').some)")
    assert some == [False, True, True]
    engana = rodar(
        "[500, 1000].map((t) => ui.aro(t, 1000, 280, 'cobrador').r - ui.aro(t, 1000, 280).r)"
    )
    assert abs(engana[0]) > 0.1 and engana[1] == 0  # it lies on the way, never on the hour


def _queda(motivo, erro_ms, especial=None, **resto):
    return {"motivo": motivo, "erro_ms": erro_ms, "especial": especial, **resto}


@pytest.mark.parametrize(
    "queda,meu,palavras",
    [
        (
            _queda("cedo", -420, "matador"),
            True,
            ["Cedo!", "Você tocou 0,42 s antes da hora", "era uma bomba de Caio"],
        ),
        (
            _queda("tarde", 310, "folclorico"),
            True,
            ["Tarde!", "Você tocou 0,31 s depois da hora", "Caio sumiu com o círculo"],
        ),
        (
            _queda("sem_toque", None),
            True,
            ["Não tocou!", "A bola passou e você não tocou", ""],
        ),
        (
            _queda("tarde", 290, qualidade="perfeito"),
            False,
            [
                "Tati deixou cair",
                "Tocou 0,29 s depois da hora",
                "era uma bola venenosa de Caio",
            ],
        ),
        (
            _queda("cedo", -120, dominio="peito"),
            True,
            ["Cedo!", "Tentou de peito e tocou 0,12 s antes: de peito o tempo é menor", ""],
        ),
        (
            _queda("cedo", -300, "driblador", segurou=True),
            True,
            ["Segurou!", "Você tocou 0,30 s antes da hora", "foi uma finta de Caio"],
        ),
    ],
)
def test_queda_diz_por_que(queda, meu, palavras):
    r = rodar("ui.porque(v.q, { nome: 'Tati', de: 'Caio', meu: v.meu })", q=queda, meu=meu)
    assert [r["titulo"], r["quanto"], r["golpe"]] == palavras
