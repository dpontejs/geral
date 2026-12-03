"""The camera's timing (mano-camera.js): the push-in at the strike, the celebration's shot."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/mano-camera.js"


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as c from {json.dumps(MODULO.as_uri())};console.log(JSON.stringify({corpo}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_zoom_so_aparece_no_chute_e_volta_ao_normal():
    # strike at 1000, ball lands at 1600
    zooms = _rodar(
        "[0, 850, 1000, 1150, 1400, 1600, 2000, 2600, 3500].map((t) =>"
        " c.zoomDoChute(t, { tGolpe: 1000, fimVoo: 1600, lento: 1 }))"
    )
    antes, quase, golpe, logo, voo, chegada, depois, voltando, fim = zooms
    assert antes == 1 and quase == 1
    assert 1 < golpe < logo <= voo  # pushes in from the strike
    assert voo == chegada == c_max() and depois == c_max()  # held while the ball flies
    assert 1 < voltando < c_max()  # eases back
    assert fim == 1


def c_max():
    return _rodar("c.ZOOM_CHUTE")


def test_zoom_espera_o_lance():
    # no lance yet: tGolpe is Infinity (JSON can't carry it, so the module gets it in JS)
    assert _rodar("c.zoomDoChute(5000, { tGolpe: Infinity, fimVoo: Infinity, lento: 1 })") == 1


def test_comemoracao_cabe_antes_da_proxima_cobranca():
    # the celebration took the replay's place (dev, 2026-12-02): after the sign and the shake,
    # done before the next kick's phase (a goal: landing at 1600, next phase 4 s after resolving)
    plano = _rodar("c.planoComemoracao({ fimVoo: 1600, ate: 5600 })")
    assert plano["inicio"] >= 1600 + 300
    assert plano["fim"] <= 5600 - 200
    assert 1500 <= plano["fim"] - plano["inicio"] <= _rodar("c.COMEMORA_MS")


def test_sem_tempo_nao_tem_comemoracao_e_sem_proxima_vai_inteira():
    assert _rodar("c.planoComemoracao({ fimVoo: 1600, ate: 2400 })") is None
    plano = _rodar("c.planoComemoracao({ fimVoo: 1600, ate: null })")
    assert plano["fim"] - plano["inicio"] == _rodar("c.COMEMORA_MS")


def test_camera_da_comemoracao_enquadra_quem_comemora():
    cam = _rodar("c.cameraDaComemoracao([1, 10], [1, 0], 0)")
    x, y, z = cam["posicao"]
    assert 3 < ((x - 1) ** 2 + (z - 10) ** 2) ** 0.5 < 6  # close, like TV's shot of the scorer
    assert x > 1  # in front of him, on the side he faces
    assert 1 < y < 2.5
    assert cam["olhar"][0] == 1 and cam["olhar"][2] == 10  # on him
    # aimed at his chest, not his hips: his head sits under the board (dev, 2026-12-03)
    assert cam["olhar"][1] >= 1.4


def test_placar_espera_a_bola_chegar():
    # The board keeps the old score while the kick's ball is in the air and only takes the
    # new one with the result's sign (fimVoo + 80 ms); with no kick running it updates at once.
    vals = _rodar(
        "[[0, {fimVoo: 1600, lento: 1}], [1600, {fimVoo: 1600, lento: 1}],"
        " [1679, {fimVoo: 1600, lento: 1}], [1680, {fimVoo: 1600, lento: 1}],"
        " [1000, {fimVoo: Infinity, lento: 1}], [1000, null]]"
        ".map(([t, tl]) => c.segurarPlacar(t, tl))"
    )
    assert vals == [True, True, True, False, True, False]


def test_apresentacao_voa_pelo_estadio_e_pousa_na_camera_do_jogo():
    # the match's presentation (dev, 2026-12-02): from high over the home end round to the
    # game's camera, smooth, landing exactly on it so the first kick starts without a cut
    fim = {"posicao": [0.6, 2.7, 18], "olhar": [0, -0.3, 0]}
    r = _rodar(
        f"Array.from({{length: 101}}, (_, i) => c.cameraDaApresentacao(i / 100, {json.dumps(fim)}))"
    )
    assert r[0]["posicao"][1] > 15  # high over the stands
    assert r[-1] == fim
    passos = [
        sum((a - b) ** 2 for a, b in zip(p["posicao"], q["posicao"], strict=True)) ** 0.5
        for p, q in zip(r, r[1:], strict=False)
    ]
    assert max(passos) < 3  # no jump (m per 1% of it)
    # easing onto the game's camera, the speed spread through the flight (dev's motion review:
    # it arrived at full speed and braked in the last 400 ms)
    assert sum(passos[-4:]) < 0.5
    assert passos.index(max(passos)) < 70
