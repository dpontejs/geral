"""The Garrincha's choreography (animacao-drible-3d.js, garrincha-cena.js): pure maths, in node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIBLE = (ROOT / "src/geral/static/geral/animacao-drible-3d.js").as_uri()
CENA = (ROOT / "src/geral/static/geral/garrincha-cena.js").as_uri()
A3 = (ROOT / "src/geral/static/geral/animacao-3d.js").as_uri()


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as m from {json.dumps(DRIBLE)};import * as c from {json.dumps(CENA)};"
        f"import * as a3 from {json.dumps(A3)};"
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
        " parado: r.arrumar.atacante(m.ARRUMAR_MS),"
        " sem: c.roteiro([]).arrumar }; })()"
    )
    assert _dist(r["d1"], r["c2"]) < 1e-9
    assert _dist(r["d2"], r["a"]) < 1e-9
    # a free finish (dev, 2026-12-04): the ball under control at his feet, a stride ahead of him,
    # short of the spot it is struck on as he runs onto it
    assert r["marca"]["z"] == 16
    assert 0.4 < _dist(r["bola"], r["parado"]) < 0.8
    assert r["parado"]["z"] > r["bola"]["z"] > r["marca"]["z"] + 1.5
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


def _no_quadro(cam: dict, ponto: list[float], hfov: float = 64, aspecto: float = 16 / 9) -> bool:
    """Whether `ponto` is inside the picture of `cam` ({pos, olha})."""
    import math

    frente = [o - p for o, p in zip(cam["olha"], cam["pos"], strict=True)]
    alvo = [q - p for q, p in zip(ponto, cam["pos"], strict=True)]
    n = math.hypot(*frente)
    frente = [v / n for v in frente]
    direita = [-frente[2], 0, frente[0]]
    nd = math.hypot(*direita)
    direita = [v / nd for v in direita]
    cima = [
        direita[1] * frente[2] - direita[2] * frente[1],
        direita[2] * frente[0] - direita[0] * frente[2],
        direita[0] * frente[1] - direita[1] * frente[0],
    ]
    z = sum(a * b for a, b in zip(alvo, frente, strict=True))
    if z <= 0:
        return False
    x = sum(a * b for a, b in zip(alvo, direita, strict=True)) / z
    y = sum(a * b for a, b in zip(alvo, cima, strict=True)) / z
    th = math.tan(math.radians(hfov) / 2)
    return abs(x) < th and abs(y) < th / aspecto


@pytest.mark.parametrize("fase", ["duelo", "drible"])
@pytest.mark.parametrize("i", [0, 1])
def test_defensor_no_duelo_olha_para_o_atacante(fase, i):
    """Dev, 2026-12-02: the defender's camera faced his own goal with the attacker out of the
    picture. The keeper's dive turn of an earlier finish must not reach the duels."""
    a = {"x": 0.4, "z": [31.2, 22.2][i]}
    cam = _rodar(
        f"c.comporCamera(c.camDefensor(m.ZAGUEIROS[{i}], {json.dumps(a)}),"
        f" {{papel: 'defensor', fase: '{fase}', seguir: {{k: 1, T: {{x: 2.4, y: 1.0}}}}}})"
    )
    assert cam["olha"][2] > cam["pos"][2]  # towards +z: the attacker's side, not the goal
    assert _no_quadro(cam, [a["x"], 1.0, a["z"]])


def test_goleiro_ainda_vira_a_cabeca_no_mergulho():
    cam = _rodar(
        "c.comporCamera(c.camFinal('defensor', {x: 0, z: 13}),"
        " {papel: 'defensor', fase: 'resultado', seguir: {k: 1, T: {x: 2.4, y: 1.0}}})"
    )
    parado = _rodar("c.camFinal('defensor', {x: 0, z: 13})")
    assert cam["olha"] != parado["olha"]


@pytest.mark.parametrize("bote", ["esquerda", "direita"])
def test_caneta_estilo_zagueiro_em_pe(bote):
    """The nutmeg past a man who committed (dev, 2026-12-02): he lunges on his feet, legs apart,
    and takes it through them; no slide (the rule is the same, only the picture)."""
    r = _rodar(
        "(() => { const de = m.espera(0, m.INICIO);"
        f" const d = m.planoDuelo(0, de, {{drible: 'caneta', bote: '{bote}', passagem: 'estilo'}});"
        " const zg = m.ZAGUEIROS[0]; let cruza = null;"
        " for (let t = 0; t < m.DRIBLE_MS; t += 5) {"
        "   const b = d.bola(t); if (b.z <= zg.z) { cruza = { t, x: b.x, z: d.zagueiro(t).x };"
        "   break; } }"
        " return { quedas: d.quedas, botes: d.botes ?? {}, cruza }; })()"
    )
    assert "zagueiro" not in r["quedas"]
    assert "zagueiro" in r["botes"]
    assert r["cruza"]["t"] > r["botes"]["zagueiro"]  # he lunged, then it went through
    assert abs(r["cruza"]["x"] - r["cruza"]["z"]) < 0.2  # between his feet


def test_botoes_so_depois_da_corrida_e_da_bola_ajeitada():
    # dev, 2026-12-02: the choice never comes up over the animation (the deadline stays)
    r = _rodar(
        "{ duelo: m.quandoPedir('duelo', 1000), chute: m.quandoPedir('chute', 1000),"
        " resultado: m.quandoPedir('resultado', 1000),"
        " chegada: m.CHEGADA_MS, arrumar: m.ARRUMAR_MS }"
    )
    assert r["duelo"] >= 1000 + r["chegada"]
    assert r["chute"] >= 1000 + r["arrumar"]
    assert r["resultado"] == 1000


def test_finta_sorteada_igual_nos_dois_e_varia():
    # dev, 2026-12-02: the "Finta" button plays a caneta, a chapéu or a lambreta, drawn per duel
    r = _rodar(
        "{ a: [...Array(60).keys()].map((i) => m.fintaDo(`1:${i}`, i % 2)),"
        " b: [...Array(60).keys()].map((i) => m.fintaDo(`1:${i}`, i % 2)), todas: m.FINTAS }"
    )
    assert r["a"] == r["b"]
    assert set(r["a"]) == set(r["todas"]) == {"caneta", "chapeu", "lambreta"}


@pytest.mark.parametrize("finta", ["chapeu", "lambreta"])
@pytest.mark.parametrize("bote", ["esquerda", "direita"])
def test_finta_por_cima_passa_e_volta_ao_pe(finta, bote):
    r = _rodar(
        f"(() => {{ const de = m.espera(0, m.INICIO); const zg = m.ZAGUEIROS[0];"
        f" const d = m.planoDuelo(0, de, {{drible: 'caneta', bote: '{bote}', passagem: 'estilo'}},"
        f" '{finta}');"
        " const ts = [...Array(126).keys()].map((i) => i * 20);"
        " const alto = ts.map((t) => ({ t, y: d.alturaBola(t), b: d.bola(t) }));"
        " return { zg, alto, fim: d.fim, bola: d.bola(m.DRIBLE_MS), finta: d.finta,"
        " sinal: c.letreiroDoDuelo('estilo', d.finta) }; })()"
    )
    zg = r["zg"]
    por_cima = [p for p in r["alto"] if abs(p["b"]["z"] - zg["z"]) < 0.3]
    assert por_cima and min(p["y"] for p in por_cima) > 1.9  # over his head
    assert all(p["y"] >= 0.11 - 1e-9 for p in r["alto"])
    assert r["alto"][-1]["y"] == pytest.approx(0.11)  # back on the ground
    assert _dist(r["bola"], r["fim"]) < 0.6  # and at the attacker's feet beyond him
    assert r["fim"]["z"] < zg["z"] - 2
    assert r["finta"] == finta
    assert r["sinal"] == {"chapeu": "CHAPÉU!", "lambreta": "LAMBRETA!"}[finta]


@pytest.mark.parametrize("finta", ["chapeu", "lambreta"])
def test_de_pe_mata_a_finta_no_peito(finta):
    r = _rodar(
        f"(() => {{ const de = m.espera(0, m.INICIO); const zg = m.ZAGUEIROS[0];"
        f" const d = m.planoDuelo(0, de, {{drible: 'caneta', bote: 'de_pe', passagem: 'rouba'}},"
        f" '{finta}');"
        " return { zg, peito: d.alturaBola(1180), bolaPeito: d.bola(1180),"
        " chao: d.alturaBola(1500),"
        " matar: d.matar, bolaFim: d.bola(m.DRIBLE_MS), zFim: d.zagueiro(m.DRIBLE_MS) }; })()"
    )
    assert 1.1 < r["peito"] < 1.5  # on his chest
    assert _dist(r["bolaPeito"], r["zg"]) < 0.4
    assert r["chao"] == pytest.approx(0.11)
    assert r["matar"]["de"] < 1180 < r["matar"]["ate"]
    assert _dist(r["bolaFim"], r["zFim"]) < 1.0  # he goes with it


def test_bola_roubada_sai_do_pe_e_nao_volta():
    # bug found by hand (2026-12-02): `ate` Infinity made the weight NaN, so a stolen ball
    # never left the attacker's foot
    r = _rodar(
        "[[700, 850, 1000, 3000].map((t) => m.pesoBolaSolta(t, { de: 850, ate: Infinity })),"
        " [700, 1000, 2100, 2300].map((t) => m.pesoBolaSolta(t, { de: 850, ate: 2050 }))]"
    )
    assert r[0] == [0, 1, 1, 1]
    assert r[1][0] == 0 and r[1][1] == 1 and r[1][2] < 1 and r[1][3] == 0


def test_bola_bloqueada_bate_no_zagueiro_mais_perto_de_onde_ia():
    perto, longe = {"x": 300, "d": 7}, {"x": 700, "d": 4}
    assert _rodar(f"c.zagueiroAtingido({json.dumps([perto, longe])}, [320, 200])") == perto
    assert _rodar(f"c.zagueiroAtingido({json.dumps([perto, longe])}, [650, 200])") == longe


def test_espectador_fica_sentado_atras_do_gol_e_aproxima_o_lance_longe():
    longe, perto = _rodar("[c.camEspectador({x: 2, z: 40}), c.camEspectador({x: -3, z: 12})]")
    assert longe["pos"] == perto["pos"] and longe["pos"][2] < -10  # one seat, behind the goal
    assert longe["olha"][2] == 40 and perto["olha"][2] == 12  # on the attacker
    assert longe["hfov"] < perto["hfov"]  # far off: the binoculars
    final = _rodar("c.camFinal('espectador', {x: 0, z: 11})")
    assert final["pos"] == longe["pos"]  # the finish from the same seat


@pytest.mark.parametrize(
    ("chute", "limpo", "batida"),
    [
        ({"alvo": [200, 300], "barra": 700}, True, "bomba"),  # hit hard
        ({"alvo": [500, 800], "barra": 500}, True, "bomba"),  # aimed high
        ({"alvo": [150, 200], "barra": 500}, True, "colocada"),  # low, placed
        ({"alvo": [150, 200], "barra": 700}, False, "bico"),  # pressed: a quick toe-poke
    ],
)
def test_finalizacao_livre_pela_escolha_do_chute(chute, limpo, batida):
    feito = _rodar(f"a3.tipoDaFinalizacao({json.dumps(chute)}, {json.dumps(limpo)})")
    assert feito == batida


def test_camera_da_conducao_mais_alta_e_mais_atras_que_a_do_penalti():
    b = "{x: 1, z: 17.8}"
    conduz, penalti = _rodar(f"[c.camConducao({b}), c.camFinal('atacante', {b})]")
    assert conduz["pos"][1] > penalti["pos"][1]  # higher
    assert conduz["pos"][2] > penalti["pos"][2]  # further back (the goal is at z = 0)
