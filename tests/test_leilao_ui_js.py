"""The Leilão's screen helpers (leilao-ui.js), run with node like the other page modules."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/leilao-ui.js"


def rodar(expressao: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as ui from {json.dumps(MODULO.as_uri())};"
        f"console.log(JSON.stringify({expressao}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_cobrancas_viram_lances():
    """The shootout plays kick by kick, as in the Figurinha."""
    kick = {"time": 1, "autor": "x", "goleiro": "g", "gol": True, "habilidade": None}
    r = {"cobrancas": [kick, kick | {"time": 0, "gol": False, "habilidade": "g"}]}
    lances = rodar(f"ui.cobrancasDe({json.dumps(r)}, () => 0.9)")
    assert [(x["time"], x["tipo"], x["origem"], x["k"]) for x in lances] == [
        (1, "gol", "penalti", 0),
        (0, "defesa", "penalti", 1),
    ]
    assert all(x["disputa"] for x in lances)
    r["cobrancas"][1]["habilidade"] = None
    assert rodar(f"ui.cobrancasDe({json.dumps(r)}, () => 0.9)")[1]["tipo"] == "trave"
    assert rodar("ui.cobrancasDe({ cobrancas: null }, () => 0)") == []


def test_situacao():
    est = {
        "fase": "venda",
        "lote": {"lider": 0, "fora": [1, 3]},
        "jogadores": [{"vidas": 3}, {"vidas": 2}, {"vidas": 0}, {"vidas": 1, "saiu": True}]
        + [{"vidas": 1}],
    }

    def todas() -> list[str]:
        return rodar(f"[0, 1, 2, 3, 4].map((i) => ui.situacao({json.dumps(est)}, i))")

    assert todas() == ["maior lance", "fora desta", "eliminado", "saiu", "na disputa"]
    est["fase"] = "vendido"
    assert todas() == ["levou", "fora desta", "eliminado", "saiu", ""]


def test_vaga_da_posicao():
    vagas = '["GOL", "ZAG", "LAT", "MEI", "ATA"].map((posicao) => ui.vagaDa({ posicao }))'
    assert rodar(vagas) == ["GOL", "DEF", "DEF", "MEI", "ATA"]
