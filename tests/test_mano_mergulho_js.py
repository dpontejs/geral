"""The keeper's dive timed from the ball (mano-mergulho.js): full stretch as the ball arrives."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/mano-mergulho.js"


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as m from {json.dumps(MODULO.as_uri())};console.log(JSON.stringify({corpo}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def _plano(**kw):
    args = {"tGolpe": 1000, "chegada": 1600, "lento": 1, **kw}
    return _rodar(f"m.planoMergulho({json.dumps(args)})")


def test_esticado_quando_a_bola_chega():
    p = _plano()
    assert p["toque"] == 1600
    assert 1000 < p["decola"] < 1600 - 300  # a real dive's flight, not a hop
    assert p["pausa"] == 0


def test_cavadinha_lenta_ainda_encontra_a_bola():
    p = _plano(chegada=2150)
    assert p["toque"] == 2150
    assert p["toque"] - p["decola"] == _rodar("m.AR")  # waits for it, never down before it comes


def test_quem_pulou_cedo_na_cavadinha_cai_antes_da_bola():
    p = _plano(chegada=2150, cedo=True)
    assert p["toque"] < 2150 - 300


def test_defesa_tem_a_pausa_do_toque():
    p = _plano(defesa=True)
    assert 50 <= p["pausa"] <= 100
    plano = json.dumps({"tGolpe": 1000, "chegada": 1600, "defesa": True})
    relogio = _rodar(
        f"[1500, 1600, 1600 + {p['pausa']} / 2, 1600 + {p['pausa']}, 1800]"
        f".map((t) => m.relogio(t, m.planoMergulho({plano})))"
    )
    assert relogio == [1500, 1600, 1600, 1600, 1800 - p["pausa"]]


def test_altura_sobe_ate_o_toque_e_cai_sem_ficar_parada():
    # takeoff at hip 0.9, full stretch at 1.7, lying at 0.3
    ys = _rodar(
        "(() => { const p = m.planoMergulho({ tGolpe: 1000, chegada: 1600 });"
        " return [p.decola, 1400, 1550, 1600, 1650, 1750, 1900, 2400]"
        ".map((t) => m.alturaNoVoo(t, p, 0.9, 1.7, 0.3)); })()"
    )
    decola, *_, fim = ys
    assert decola == 0.9
    assert ys[1] < ys[2] < ys[3] == 1.7  # the peak is the touch
    assert ys[3] > ys[4] > ys[5] > ys[6]  # straight down after it, no hang
    assert ys[3] - ys[4] < ys[4] - ys[5]  # and falling faster (gravity)
    assert fim == 0.3


def test_bola_baixa_ele_cai_desde_a_decolagem():
    ys = _rodar(
        "(() => { const p = m.planoMergulho({ tGolpe: 1000, chegada: 1600 });"
        " return [p.decola, 1450, 1600, 1700, 2400]"
        ".map((t) => m.alturaNoVoo(t, p, 0.9, 0.5, 0.3)); })()"
    )
    assert ys[0] == 0.9 > ys[1] > ys[2] == 0.5 > ys[3] >= ys[4] == 0.3


def test_chao_e_quando_a_altura_chega_ao_chao():
    t = _rodar(
        "(() => { const p = m.planoMergulho({ tGolpe: 1000, chegada: 1600 });"
        " const c = m.chegaAoChao(p, 0.9, 1.7, 0.3);"
        " return [c, m.alturaNoVoo(c - 20, p, 0.9, 1.7, 0.3),"
        " m.alturaNoVoo(c, p, 0.9, 1.7, 0.3)]; })()"
    )
    chao, antes, no_chao = t
    assert 1600 + 250 < chao < 1600 + 600
    assert antes > 0.3 and no_chao == 0.3
