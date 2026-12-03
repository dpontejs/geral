"""The kick's juice (juice-3d.js): the hit-stop keeps the strike where it is, the clods and dust
are drawn the same in both browsers and settle, the crowd and the post calm down, and
reduced motion takes the extras away. Cosmetic only (dev, 2026-12-02)."""

import json
import shutil
import subprocess
from itertools import pairwise
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/juice-3d.js"


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"const j = await import({json.dumps(MODULO.as_uri())});"
        f"console.log(JSON.stringify(await (async () => {{ {corpo} }})()));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


@pytest.mark.parametrize("lento", [1, 2.5])
def test_hit_stop_segura_o_pe_na_bola_sem_mudar_o_golpe(lento):
    r = _rodar(f"""
      const ts = [...Array(700).keys()].map((i) => 900 + i);
      const f = (t) => j.tempoDoBatedor(t, 1000, {{ lento: {lento} }});
      const c = (t) => j.tempoDoBatedor(t, 1000, {{ calmo: true, lento: {lento} }});
      return {{ ts, ys: ts.map(f), parada: j.PARADA, alcanca: j.ALCANCA, calmo: ts.map(c) }};
    """)
    ts, ys = r["ts"], r["ys"]
    fim = 1000 + r["alcanca"] * lento
    for t, y in zip(ts, ys, strict=True):
        if t <= 1000 or t >= fim:
            assert y == pytest.approx(t)  # the clock itself, the strike included
        else:
            assert 1000 <= y < t  # behind it, never ahead
    assert all(b >= a for a, b in pairwise(ys))  # never goes back
    assert max(abs(b - a) for a, b in pairwise(ys)) < 2  # and never jumps
    i = ts.index(1000 + int(r["parada"] * lento))
    assert ys[i] - 1000 < 0.3 * (ts[i] - 1000)  # crawling on the ball
    assert r["calmo"] == ts  # reduced motion: no hit-stop


@pytest.mark.parametrize("tipo", ["chute", "pisada", "queda"])
def test_torroes_iguais_nos_dois_e_assentam(tipo):
    r = _rodar(f"""
      const a = j.torroes(42, {json.dumps(tipo)}, [0, -1]);
      const b = j.torroes(42, {json.dumps(tipo)}, [0, -1]);
      const c = j.torroes(43, {json.dumps(tipo)}, [0, -1]);
      const caminho = a.map((p) => [...Array(120).keys()].map((i) => j.torraoEm(p, i * 10)));
      return {{ a, b, c, caminho, antes: a.map((p) => j.torraoEm(p, -5).resta),
               depois: a.map((p) => j.torraoEm(p, p.vida + 1).resta) }};
    """)
    assert r["a"] == r["b"] and r["a"] != r["c"]
    for passos in r["caminho"]:
        assert all(q["pos"][1] >= 0 for q in passos)  # never under the grass
        restos = [q["resta"] for q in passos]
        assert all(b <= a + 1e-9 for a, b in pairwise(restos))  # fades, never back
    assert set(r["antes"]) == {0} and set(r["depois"]) == {0}


def test_torroes_do_chute_saem_para_o_gol():
    r = _rodar("return j.torroes(7, 'chute', [0, -1]).map((p) => p.v);")
    assert sum(v[2] for v in r) / len(r) < -0.8  # forward, with the ball
    assert all(v[1] > 0 for v in r)  # and up


@pytest.mark.parametrize("resultado", ["gol", "defesa", "trave", "fora", "barreira"])
def test_torcida_reage_e_volta(resultado):
    r = _rodar(f"""
      const ms = [...Array(400).keys()].map((i) => i * 10);
      const res = {json.dumps(resultado)};
      return {{ h: ms.map((m) => j.reacaoDaTorcida(m, res)),
               calmo: ms.map((m) => j.reacaoDaTorcida(m, res, {{ calmo: true }})),
               gol: Math.max(...ms.map((m) => j.reacaoDaTorcida(m, 'gol'))) }};
    """)
    h = r["h"]
    assert h[0] == 0 and h[-1] == 0
    assert 0 < max(h) <= r["gol"]  # a goal is the loudest
    assert max(abs(b - a) for a, b in pairwise(h)) < 0.05  # no jolt
    assert max(r["calmo"]) == 0  # less motion: the stands stay still


def test_trave_treme_e_para():
    r = _rodar("""
      const dts = [...Array(80).keys()].map((i) => i * 0.01);
      return { d: dts.map((dt) => j.tremorDaTrave(dt)),
               calmo: dts.map((dt) => j.tremorDaTrave(dt, { calmo: true })) };
    """)
    d = r["d"]
    assert max(abs(x["desvio"]) for x in d[:20]) > 0.01
    assert all(abs(x["desvio"]) < 0.002 and x["camera"] == 0 for x in d[60:])
    assert all(x == {"desvio": 0, "camera": 0} for x in r["calmo"])


def test_nuvens_do_chute_e_sem_nada_no_movimento_reduzido():
    r = _rodar("""
      const tl = { tGolpe: 1000, lento: 1, voo: { chegada: { x: 2, y: 1, z: 0 } },
                   plantio: { x: -0.1, y: 0.11, z: 11.1 } };
      const bola = { x: 0, y: 0.11, z: 11 };
      const a = j.nuvensDoChute(tl, bola), b = j.nuvensDoChute(tl, bola);
      const igual = JSON.stringify(a) === JSON.stringify(b);
      return { a: a.map((n) => [n.tipo, n.t0, n.semente, n.dir]), igual,
               calmo: j.nuvensDoChute(tl, bola, { calmo: true }),
               semLance: j.nuvensDoChute({ tGolpe: Infinity }, bola) };
    """)
    assert [n[0] for n in r["a"]] == ["chute", "pisada"]
    assert r["a"][0][1] == 1000 and r["a"][1][1] < 1000  # the plant just before the strike
    assert r["a"][0][3][1] < -0.9  # thrown towards the goal
    assert r["igual"]
    assert r["calmo"] == [] and r["semLance"] == []
