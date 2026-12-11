"""The kicker's look is the same in both browsers and changes kick to kick (visual-jogador.js)."""

import json
import shutil
import subprocess
from pathlib import Path

from geral.teams import load_teams

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/visual-jogador.js"


def rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"import {{ visual, CABELOS, NUMEROS }} from {json.dumps(MODULO.as_uri())};{corpo}"
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_mesma_cobranca_mesmo_batedor_e_cobrancas_seguidas_diferentes():
    saida = rodar(
        "const a = [...Array(12).keys()].map((i) => visual('k7m2qx:1', i));"
        "const b = [...Array(12).keys()].map((i) => visual('k7m2qx:1', i));"
        "console.log(JSON.stringify({a, b, cabelos: CABELOS, numeros: NUMEROS}));"
    )
    assert saida["a"] == saida["b"]
    for antes, depois in zip(saida["a"], saida["a"][1:], strict=False):
        assert antes["numero"] != depois["numero"]
        assert antes["cabelo"] != depois["cabelo"]
    for v in saida["a"]:
        assert v["cabelo"] in saida["cabelos"]
        assert v["numero"] in saida["numeros"] and v["numero"] != 1
        assert 0.95 <= v["escala"] <= 1.05
    assert len({v["pele"] for v in saida["a"]}) >= 3


def test_goleiro_fixo_com_a_camisa_1():
    saida = rodar(
        "const g = [0, 3, 9].map((i) => visual('k7m2qx:goleiro:0:vasco', i, 'goleiro'));"
        "const outro = visual('k7m2qx:goleiro:1:vasco', 0, 'goleiro');"
        "console.log(JSON.stringify({g, outro}));"
    )
    assert saida["g"][0] == saida["g"][1] == saida["g"][2]
    assert saida["g"][0]["numero"] == 1 and saida["outro"]["numero"] == 1
    assert saida["g"][0]["escala"] == 1


def test_jeito_de_correr_e_de_esperar_muda_por_cobranca_e_e_o_mesmo_nos_dois():
    # Cosmetic, seeded by the room, the match and the kick (dev, 2026-12-02): both browsers
    # and the replay show the same run-up and the same keeper's wait.
    modulo = json.dumps(MODULO.as_uri())
    node = shutil.which("node")
    script = (
        f"const m = await import({modulo});"
        "const bat = (s) => [...Array(12).keys()].map((i) => m.visual(s, i).jeito);"
        "const gol = (s) => [...Array(12).keys()].map((i) => m.jeito(s, i, 'goleiro'));"
        "console.log(JSON.stringify({a: bat('k7m2qx:1'), b: bat('k7m2qx:1'),"
        " c: bat('outra:1'), g: gol('k7m2qx:1'), g2: gol('k7m2qx:1'),"
        " corridas: m.CORRIDAS, esperas: m.ESPERAS}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    s = json.loads(feito.stdout)
    assert s["a"] == s["b"] and s["g"] == s["g2"]
    assert s["a"] != s["c"]
    for antes, depois in zip(s["a"], s["a"][1:], strict=False):
        assert antes["corrida"] != depois["corrida"]
    assert {j["corrida"] for j in s["a"]} == set(s["corridas"])
    for j in s["a"]:
        assert -0.3 <= j["angulo"] <= 0.3
        assert j["pe"]["peito"] in ("peito", "bico") and j["pe"]["chapa"] in ("chapa", "fora")
        assert 0.6 <= j["bracos"] <= 1.3 and -0.05 <= j["inclina"] <= 0.1
    for antes, depois in zip(s["g"], s["g"][1:], strict=False):
        assert antes["espera"] != depois["espera"]
    for antes, depois in zip(s["a"], s["a"][1:], strict=False):
        assert antes["festa"] % 5 != depois["festa"] % 5  # a different celebration next kick
    for g in s["g"]:
        assert g["espera"] in s["esperas"]
        assert isinstance(g["festa"], int)
        assert 0.8 <= g["bracos"] <= 1.25 and 0.8 <= g["ritmo"] <= 1.25


def test_estadio_da_partida_igual_nos_dois_e_varia_entre_partidas():
    # one stadium a match, the same in both browsers (dev, 2026-12-02); the night the usual
    modulo = json.dumps(MODULO.as_uri())
    node = shutil.which("node")
    script = (
        f"const m = await import({modulo});"
        "const times = ['flamengo', 'abc'];"
        "const a = [...Array(200).keys()].map((i) => m.estadioDaPartida(`sala${i}:1`, times));"
        "const b = [...Array(200).keys()].map((i) => m.estadioDaPartida(`sala${i}:1`, times));"
        "console.log(JSON.stringify({a, b, formas: m.FORMAS, cores: m.CORES_TIME}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    s = json.loads(feito.stdout)
    assert s["a"] == s["b"]
    # at the home side's ground (dev, 2026-12-03): the first player's club, Flamengo here
    assert {e["forma"] for e in s["a"]} == {"maracana"}
    ceus = [e["ceu"] for e in s["a"]]
    assert ceus.count("noite") > ceus.count("tarde") > 0 and ceus.count("dia") > 0
    for e in s["a"]:
        assert e["dono"] == "flamengo"  # the home fans behind the goal
        assert e["cores"] == s["cores"][e["dono"]]
        assert not (e["chuva"] and e["ceu"] == "dia")
        assert e["festa"] in ("mosaico", "bandeirao", "faixas")
    # the grass too (dev, 2026-12-02): how it was mown and its tone vary from match to match
    assert {e["corte"] for e in s["a"]} == {"listras", "xadrez", "diagonal"}
    assert {e["tom"] for e in s["a"]} == {"verde", "viva", "seca", "escura"}


def test_cada_time_joga_no_seu_estadio_e_sem_time_sorteia():
    modulo = json.dumps(MODULO.as_uri())
    script = (
        f"const m = await import({modulo});"
        "const times = Object.keys(m.ESTADIO_DO_TIME);"
        "const casa = times.map((t) => [t, m.estadioDaPartida('s:1', [t, 'vasco']).forma]);"
        "const sem = [...Array(300).keys()].map((i) => m.estadioDaPartida(`s${i}:1`).forma);"
        "console.log(JSON.stringify({ casa, sem, mapa: m.ESTADIO_DO_TIME, formas: m.FORMAS,"
        " nomes: m.NOMES_ESTADIO }));"
    )
    feito = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert feito.returncode == 0, feito.stderr
    s = json.loads(feito.stdout)
    assert {t: f for t, f in s["casa"]} == s["mapa"]
    assert set(s["mapa"]) == set(load_teams())  # every team of the Geral has its ground
    assert set(s["sem"]) == set(s["formas"])  # no clubs (a draft): any of them
    assert set(s["formas"]) <= set(s["nomes"])
