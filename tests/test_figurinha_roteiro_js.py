"""The Figurinha's lance script (roteiro-lance.js): a lance of the engine becomes data the 3D
scene plays. Run with node like the other page modules."""

import functools
import json
import math
import shutil
import subprocess
from pathlib import Path

from figurinha_fake import baralho

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/roteiro-lance.js"
CARTAS = {c.id: c.model_dump() for c in baralho().cartas}
ATAQUE = [{"carta": c, "estrelas": 1} for c in ("aGOL0", "aZAG0", "aMEI0", "aATA0", "aATA1")]
DEFESA = [{"carta": c, "estrelas": 1} for c in ("bGOL0", "bZAG0", "bLAT0", "bMEI0", "bATA0")]


def lance(**kw) -> dict:
    base = {"minuto": 30, "time": 0, "tipo": "gol", "origem": "jogada", "autor": "aATA0"}
    return base | {"goleiro": "bGOL0", "habilidade": None} | kw


def roteiro(lance_: dict, ataque=ATAQUE, defesa=DEFESA, semente="s:1") -> dict:
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    args = [lance_, ataque, defesa, CARTAS, semente]
    script = (
        f"import {{ roteiro }} from {json.dumps(MODULO.as_uri())};"
        f"console.log(JSON.stringify(roteiro(...{json.dumps(args)})));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def ids(r: dict, lado: str) -> set[str]:
    return {j["id"] for j in r["jogadores"] if j["lado"] == lado}


def carta_de(r: dict, chave: str) -> str:
    return next(j["id"] for j in r["jogadores"] if j["chave"] == chave)


def chave_de(r: dict, id_: str, lado: str | None = None) -> str:
    return next(
        j["chave"] for j in r["jogadores"] if j["id"] == id_ and (lado is None or j["lado"] == lado)
    )


def posicao(r: dict, id_: str, t: float) -> tuple[float, float]:
    """Where the script puts a player at `t` (linear between keyframes is enough here)."""
    quadros = next(j["quadros"] for j in r["jogadores"] if id_ in (j["id"], j["chave"]))
    if t <= quadros[0][0]:
        return quadros[0][1], quadros[0][2]
    for (t0, x0, z0), (t1, x1, z1) in zip(quadros, quadros[1:], strict=False):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            return x0 + (x1 - x0) * k, z0 + (z1 - z0) * k
    return quadros[-1][1], quadros[-1][2]


def test_reproduzivel_pela_semente():
    assert roteiro(lance()) == roteiro(lance())
    assert roteiro(lance(), semente="s:1") != roteiro(lance(), semente="s:2")


def test_quem_chuta_e_o_autor():
    for origem in ("jogada", "falta", "penalti"):
        r = roteiro(lance(origem=origem))
        assert carta_de(r, r["chute"]["de"]) == "aATA0" and r["autor"] == "aATA0", origem


def test_passes_so_entre_companheiros():
    for s in range(20):
        r = roteiro(lance(), semente=f"p:{s}")
        passes = [e for e in r["bola"] if e["tipo"] == "passe"]
        assert 1 <= len(passes) <= 2
        ataque = {j["chave"] for j in r["jogadores"] if j["lado"] == "ataque"}
        assert all({e["de"], e["para"]} <= ataque for e in passes)
        assert carta_de(r, passes[-1]["para"]) == "aATA0"


def test_falta_tem_barreira_a_nove_metros():
    r = roteiro(lance(origem="falta"))
    parada = next(e for e in r["bola"] if e["tipo"] == "parada")
    t = r["chute"]["t"]
    barreira = [
        j["id"]
        for j in r["jogadores"]
        if j["lado"] == "defesa"
        and not j["goleiro"]
        and abs(math.dist(posicao(r, j["chave"], t), (parada["x"], parada["z"])) - 9.15) < 0.6
    ]
    assert 2 <= len(barreira) <= 3


def test_penalti_da_marca():
    r = roteiro(lance(origem="penalti"))
    parada = next(e for e in r["bola"] if e["tipo"] == "parada")
    assert (parada["x"], parada["z"]) == (0, 11)
    fora_da_area = [
        j for j in r["jogadores"] if not j["goleiro"] and j["id"] != "aATA0"
    ]  # everyone else outside the box when the kick is taken
    assert all(posicao(r, j["chave"], r["chute"]["t"])[1] >= 16.5 for j in fora_da_area)


def test_gol_entra_e_defesa_fica_com_o_goleiro():
    for s in range(10):
        gol = roteiro(lance(tipo="gol"), semente=f"g:{s}")
        x, y = gol["chute"]["alvo"]
        assert 0 < x < 1000 and 0 < y < 1000
        defesa = roteiro(lance(tipo="defesa"), semente=f"g:{s}")
        x, _ = defesa["chute"]["alvo"]
        lado = -1 if x < 400 else 1 if x > 600 else 0
        assert defesa["goleiro"]["lado"] == lado
        assert carta_de(defesa, defesa["goleiro"]["chave"]) == "bGOL0"
        trave = roteiro(lance(tipo="trave"), semente=f"g:{s}")
        assert trave["chute"]["alvo"][0] in (0, 1000)


def test_sem_goleiro_o_da_vaga_zero_vai_ao_gol():
    defesa = [{"carta": "bZAG1", "estrelas": 1}, *DEFESA[1:]]
    r = roteiro(lance(tipo="defesa", goleiro="bZAG1"), defesa=defesa)
    assert carta_de(r, r["goleiro"]["chave"]) == "bZAG1"
    assert posicao(r, "bZAG1", 0)[1] < 2  # on the goal line


def test_vagas_vazias_ficam_fora():
    ataque = [None, None, None, {"carta": "aATA0", "estrelas": 1}, None]
    defesa = [None, {"carta": "bZAG0", "estrelas": 1}, None, None, None]
    r = roteiro(lance(goleiro=None), ataque=ataque, defesa=defesa)
    assert ids(r, "ataque") == {"aATA0"} and ids(r, "defesa") == {"bZAG0"}
    assert [e for e in r["bola"] if e["tipo"] == "passe"] == []  # alone: he carries it


def test_duracao_cabe_no_resultado():
    for s in range(10):
        total = sum(roteiro(lance(), semente=f"d:{s}:{i}")["duracao"] for i in range(4))
        assert total <= 26
    for origem in ("falta", "penalti"):
        assert roteiro(lance(origem=origem))["duracao"] <= 4.5


def test_mesma_carta_nos_dois_times_sao_dois_jogadores():
    dos_dois = [{"carta": c, "estrelas": 1} for c in ("bGOL0", "aZAG0", "aMEI0", "aATA0", "aATA1")]
    r = roteiro(lance(), ataque=dos_dois, defesa=dos_dois)
    chaves = [j["chave"] for j in r["jogadores"]]
    assert len(chaves) == len(set(chaves)) == 9
    a = posicao(r, chave_de(r, "aMEI0", "ataque"), 0)
    d = posicao(r, chave_de(r, "aMEI0", "defesa"), 0)
    assert a != d


def test_duas_copias_no_mesmo_time():
    copias = [{"carta": c, "estrelas": 1} for c in ("aGOL0", "aATA0", "aATA0", "aMEI0", None)]
    r = roteiro(lance(), ataque=copias)
    assert len([j for j in r["jogadores"] if j["id"] == "aATA0"]) == 2


def test_ataque_so_com_o_goleiro():
    so_goleiro = [{"carta": "aGOL0", "estrelas": 1}, None, None, None, None]
    for origem in ("jogada", "falta", "penalti"):
        r = roteiro(lance(origem=origem, autor="aGOL0"), ataque=so_goleiro)
        assert carta_de(r, r["chute"]["de"]) == "aGOL0", origem


def test_goleiro_autor_e_quem_chuta():
    r = roteiro(lance(origem="falta", autor="aGOL0"))
    assert carta_de(r, r["chute"]["de"]) == "aGOL0"


def test_disputa_de_penaltis_so_batedor_e_goleiro():
    r = roteiro(lance(origem="penalti", disputa=True, minuto=None))
    assert ids(r, "ataque") == {"aATA0"} and ids(r, "defesa") == {"bGOL0"}
    assert r["duracao"] <= 3.3
    parada = next(e for e in r["bola"] if e["tipo"] == "parada")
    assert (parada["x"], parada["z"]) == (0, 11)


# ---- the motion (dev, 2026-12-07: the ball and the man together, defenders reacting) ----------


@functools.cache
def jogadas() -> list[dict]:
    """30 moves measured with node every 1/30 s (tests/figurinha_movimento.mjs)."""
    args = [lance(), ATAQUE, DEFESA, CARTAS, [f"m:{s}" for s in range(30)]]
    feito = subprocess.run(
        [
            shutil.which("node"),
            ROOT / "tests/figurinha_movimento.mjs",
            MODULO.as_uri(),
            json.dumps(args),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_ninguem_corre_mais_que_um_jogador():
    for m in jogadas():
        assert m["vmax"] <= 8.5, m["s"]  # a sprint, not a glide across the pitch


def test_a_bola_fica_no_pe_de_quem_conduz():
    for m in jogadas():
        assert m["conduz"] <= 0.7, m["s"]  # at his feet, a touch ahead at most


def test_a_bola_nunca_salta():
    for m in jogadas():
        assert m["salto"] <= 30, m["s"]  # no frame where it teleports (a firm pass is ~25 m/s)


def test_o_passe_sai_do_pe_e_chega_no_pe():
    for m in jogadas():
        for p in m["passes"]:
            assert p["sai"] <= 0.7 and p["chega"] <= 0.7, m["s"]


def test_o_ultimo_passe_chega_antes_da_finalizacao():
    for m in jogadas():
        assert m["folga"] >= 1.0, m["s"]  # the free finish takes the scorer 0.9 s before


def test_zagueiros_reagem_a_jogada():
    for m in jogadas():
        # someone closes him down from the goal side (nearer the goal at (0, 0) than he is),
        # leaving at most the yard or two of a real chance
        autor = m["autor"]
        assert any(
            math.dist(autor, z) <= 4.5 and math.hypot(*z) < math.hypot(*autor)
            for z in m["zagueiros"]
        ), m["s"]
        assert all(a > 1 for a in m["andou"]), m["s"]  # nobody stands rooted
        assert m["perto"] >= 0.5, m["s"]  # nobody walks through another
