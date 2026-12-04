"""The bar's good band drawn by the page is the rules' own: the JS port matches `faixa_boa`."""

import json
import shutil
import subprocess
from pathlib import Path

from geral.games.mano.regras import FAIXA_CAVADINHA, faixa_boa

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/faixa-do-chute.js"


def test_faixa_do_cliente_bate_com_a_regra():
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    pontos = [(x, y) for x in range(0, 1001, 10) for y in range(0, 1001, 50)]
    script = (
        f"import {{ larguraFaixa, faixaBoa }} from {json.dumps(MODULO.as_uri())};"
        f"const pontos = {json.dumps(pontos)};"
        "const saida = [false, true].map((falta) => pontos.map((p) =>"
        " [larguraFaixa(p, falta), faixaBoa(p, falta)]));"
        "console.log(JSON.stringify(saida));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    resultado = json.loads(feito.stdout)
    for falta, linha in zip((False, True), resultado, strict=True):
        for (x, y), (largura, (lo, hi)) in zip(pontos, linha, strict=True):
            esperado = faixa_boa((x, y), falta)
            assert largura == esperado, (x, y, falta)
            assert (lo, hi) == (500 - esperado / 2, 500 + esperado / 2), (x, y, falta)


def test_faixa_da_cavadinha_do_cliente_bate_com_a_regra():
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import {{ faixaCavadinha }} from {json.dumps(MODULO.as_uri())};"
        "console.log(JSON.stringify(faixaCavadinha()));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    assert json.loads(feito.stdout) == [500 - FAIXA_CAVADINHA / 2, 500 + FAIXA_CAVADINHA / 2]


def _rodar(script: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_mirar_alto_acelera_a_barra():
    """Aiming high costs (dev, 2026-11-26): the same below y=600, up to +45% at the crossbar."""
    ys = list(range(0, 1001, 50))
    pressa, periodo, cavadinha = _rodar(
        f"import {{ pressaBarra, periodoBarra }} from {json.dumps(MODULO.as_uri())};"
        f"const ys = {json.dumps(ys)};"
        "console.log(JSON.stringify([ys.map((y) => pressaBarra([500, y])),"
        " ys.map((y) => periodoBarra([500, y])), periodoBarra([500, 500], true)]));"
    )
    por_y = dict(zip(ys, pressa, strict=True))
    assert all(por_y[y] == 1 for y in ys if y <= 600)
    assert por_y[1000] == 1.45
    altas = [por_y[y] for y in ys if y >= 600]
    assert altas == sorted(altas) and len(set(altas)) == len(altas)  # the higher, the faster
    assert periodo[0] == 1000 and round(periodo[-1]) == round(1000 / 1.45)
    assert cavadinha == 1000  # the cavadinha keeps its pace


def test_pressa_nao_depende_do_lado():
    pressa = _rodar(
        f"import {{ pressaBarra }} from {json.dumps(MODULO.as_uri())};"
        "console.log(JSON.stringify([0, 250, 500, 1000].map((x) => pressaBarra([x, 800]))));"
    )
    assert len(set(pressa)) == 1


def test_celula_acesa_e_chute_bom_e_apagada_nunca_e():
    """What the bar shows is what the rules judge (dev, 2026-12-02: a chip stopped on a lit cell
    flew over the bar). The page lights a cell when its centre is in the band, so the value sent
    is the centre of the cell the bar stopped on, wherever in the cell it was."""
    from geral.games.mano.regras import Chute, _erro

    valores = list(range(0, 1001, 3))
    miras = [(500, 500), (100, 200), (950, 900), (500, 990), (20, 20)]
    celulas, por_mira, cavadinha = _rodar(
        f"import {{ CELULAS, celulaDaBarra, celulaBoa, faixaBoa, faixaCavadinha }}"
        f" from {json.dumps(MODULO.as_uri())};"
        f"const valores = {json.dumps(valores)}; const miras = {json.dumps(miras)};"
        "const ver = (faixa) => valores.map((v) => { const c = celulaDaBarra(v);"
        " return [c.valor, celulaBoa(c.indice, faixa)]; });"
        "console.log(JSON.stringify([CELULAS, miras.map((m) => ver(faixaBoa(m))),"
        " ver(faixaCavadinha())]));"
    )
    assert celulas == 25

    def julgar(linha, chute_de):
        for v, (enviado, acesa) in zip(valores, linha, strict=True):
            assert abs(enviado - v) <= 1000 / celulas / 2 + 0.5, v  # the cell it stopped on
            bom = _erro(chute_de(enviado), falta=False) == 0
            assert bom == acesa, (v, enviado, acesa)

    for mira, linha in zip(miras, por_mira, strict=True):
        julgar(linha, lambda b, mira=mira: Chute(alvo=mira, barra=b))
    julgar(cavadinha, lambda b: Chute(alvo=(500, 500), barra=b, cavadinha=True))
