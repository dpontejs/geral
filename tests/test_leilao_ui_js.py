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


def lance(minuto: int, tipo: str, habilidade: str | None = None) -> dict:
    return {"minuto": minuto, "tipo": tipo, "habilidade": habilidade}


def minutos(*lances: dict) -> list[int]:
    return [x["minuto"] for x in rodar(f"ui.lancesDoLeilao({json.dumps(lances)})")]


def test_no_maximo_dois_lances_com_o_ultimo_gol():
    assert minutos(*(lance(m, "gol") for m in (10, 20, 30, 80))) == [10, 80]
    assert minutos(lance(5, "defesa"), lance(9, "trave"), lance(40, "gol")) == [9, 40]
    assert minutos(lance(5, "defesa"), lance(9, "trave"), lance(12, "defesa", "zico")) == [9, 12]
    assert minutos(lance(7, "defesa")) == [7]
    assert minutos() == []


def test_dois_gols_no_mesmo_minuto():
    assert minutos(lance(33, "gol"), lance(33, "gol"), lance(50, "trave")) == [33, 33]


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
