"""The Garrincha's choreography (animacao-drible-3d.js, garrincha-cena.js): pure maths, in node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIBLE = (ROOT / "src/geral/static/geral/animacao-drible-3d.js").as_uri()
CENA = (ROOT / "src/geral/static/geral/garrincha-cena.js").as_uri()


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as m from {json.dumps(DRIBLE)};import * as c from {json.dumps(CENA)};"
        f"console.log(JSON.stringify({corpo}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def _duelo(drible: str, bote: str, passagem: str) -> dict:
    duelo = json.dumps({"drible": drible, "bote": bote, "passagem": passagem})
    return _rodar(
        f"(() => {{ const de = m.espera(0, m.INICIO); const d = m.planoDuelo(0, de, {duelo});"
        "return { de, z: m.ZAGUEIROS[0], ini: d.atacante(0), fim: d.fim,"
        " aFim: d.atacante(m.DRIBLE_MS), zFim: d.zagueiro(m.DRIBLE_MS),"
        " bola: d.bola ? d.bola(m.DRIBLE_MS) : null, quedas: d.quedas }; })()"
    )


def _dist(a, b) -> float:
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5


def test_trajeto_passa_pelas_chaves_e_para_nas_pontas():
    pontos = _rodar(
        "(() => { const f = m.trajeto([{t: 0, x: 0, z: 10}, {t: 500, x: 1, z: 8},"
        " {t: 1000, x: 0, z: 6}]); return [f(-50), f(0), f(500), f(1000), f(2000)]; })()"
    )
    assert pontos == [
        {"x": 0, "z": 10},
        {"x": 0, "z": 10},
        {"x": 1, "z": 8},
        {"x": 0, "z": 6},
        {"x": 0, "z": 6},
    ]


@pytest.mark.parametrize(
    ("drible", "bote", "passagem"),
    [
        ("esquerda", "direita", "limpo"),
        ("direita", "esquerda", "limpo"),
        ("esquerda", "de_pe", "apertado"),
        ("caneta", "direita", "estilo"),
        ("esquerda", "esquerda", "rouba"),
        ("caneta", "de_pe", "rouba"),
    ],
)
def test_duelo_comeca_onde_o_atacante_esperava(drible, bote, passagem):
    d = _duelo(drible, bote, passagem)
    assert _dist(d["ini"], d["de"]) < 1e-9
    assert _dist(d["aFim"], d["fim"]) < 1e-9


@pytest.mark.parametrize(("drible", "lado"), [("esquerda", -1), ("direita", 1)])
def test_passou_limpo_pelo_lado_do_drible_e_o_bote_no_outro(drible, lado):
    bote = "direita" if drible == "esquerda" else "esquerda"
    d = _duelo(drible, bote, "limpo")
    assert (d["fim"]["x"] - d["z"]["x"]) * lado > 0.5
    assert (d["zFim"]["x"] - d["z"]["x"]) * lado < -0.5
    assert d["fim"]["z"] < d["z"]["z"] - 2  # past him, towards the goal


def test_caneta_passa_e_a_bola_volta_ao_pe():
    d = _duelo("caneta", "esquerda", "estilo")
    assert d["fim"]["z"] < d["z"]["z"] - 2
    assert _dist(d["bola"], d["fim"]) < 0.8


def test_roubada_no_bote_cai_longe_do_zagueiro_e_perde_a_bola():
    d = _duelo("esquerda", "esquerda", "rouba")
    assert _dist(d["fim"], d["zFim"]) > 1.0  # lands beyond the slide, not on top of the man
    assert _dist(d["bola"], d["fim"]) > 1.5
    assert "atacante" in d["quedas"] and "zagueiro" in d["quedas"]


def test_de_pe_contra_a_caneta_fica_com_a_bola():
    d = _duelo("caneta", "de_pe", "rouba")
    assert d["fim"]["z"] > d["z"]["z"]  # stopped in front of him
    assert _dist(d["bola"], d["zFim"]) < 1.2
    assert d["quedas"] == {}


def test_roteiro_encadeia_chegadas_duelos_e_o_chute():
    r = _rodar(
        "(() => { const limpo = {drible: 'esquerda', bote: 'direita', passagem: 'limpo'};"
        " const r = c.roteiro([limpo, limpo]);"
        " return { d1: r.planos[0].fim, c2: r.chegadas[1].atacante(0), d2: r.planos[1].fim,"
        " a: r.arrumar.atacante(0), marca: r.arrumar.marca, bola: r.arrumar.bola(m.ARRUMAR_MS),"
        " sem: c.roteiro([]).arrumar }; })()"
    )
    assert _dist(r["d1"], r["c2"]) < 1e-9
    assert _dist(r["d2"], r["a"]) < 1e-9
    assert r["marca"]["z"] == 13 and _dist(r["bola"], r["marca"]) < 1e-9
    assert r["sem"] is None


def test_camera_alta_de_cada_lado():
    """The attacker's high camera is behind him; the defender's behind his men, goal side."""
    a = {"x": 0, "z": 26}
    cams = _rodar(
        f"[c.camAlta({json.dumps(a)}, 'atacante'), c.camAlta({json.dumps(a)}, 'defensor')]"
    )
    assert cams[0]["pos"][2] > a["z"] > cams[1]["pos"][2]
    assert min(cams[0]["pos"][1], cams[1]["pos"][1]) > 6


def test_letreiros():
    assert _rodar("['rouba','apertado','limpo','estilo'].map(c.letreiroDoDuelo)") == [
        "ROUBOU",
        "PASSOU",
        "DRIBLOU",
        "CANETA!",
    ]
    assert _rodar("c.letreiroDoLance({resultado: 'fora', onde: [500, 1200]})") == "ISOLOU"
