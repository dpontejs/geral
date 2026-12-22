"""The ingressos notice at the end of a match (ganho.js, docs/features/ingressos.md): its text for
each receipt the ledger gives (`/api/conta/ganho`)."""

import json
import shutil
import subprocess
from pathlib import Path

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/ganho.js"
BASE = {"conta": True, "hoje": 20, "teto": 200, "do_dia": 4, "teto_do_dia": 12, "saldo": 70}


def _texto(recibo: dict, jogo: str) -> str:
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import {{ htmlGanho }} from {json.dumps(MODULO.as_uri())};"
        f"console.log(JSON.stringify(htmlGanho({json.dumps(recibo)}, {json.dumps(jogo)})));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def _recibo(**campos) -> dict:
    return {**BASE, "titulo": 0, "venceu": False, "online": True, "paga": [3, 2], **campos}


def test_cada_recibo_vira_a_etiqueta_certa() -> None:
    vitoria = _texto(_recibo(valor=5, partida=5, venceu=True, motivo="ganhou"), "mano")
    assert (
        "+5" in vitoria and "Vitória online" in vitoria and "3 da partida e 2 da vitória" in vitoria
    )
    bot = _texto(_recibo(valor=1, partida=1, online=False, motivo="ganhou"), "mano")
    assert "Contra o bot" in bot and "ingresso<" in bot  # singular
    campeao = _recibo(valor=26, partida=16, titulo=10, venceu=True, paga=[12, 4], motivo="ganhou")
    assert "16 da partida e 10 do título" in _texto(campeao, "figurinha")
    cortada = _texto(_recibo(valor=4, partida=4, venceu=True, motivo="ganhou"), "mano")
    assert "+4" in cortada and "da vitória" not in cortada  # the day's limit cut it
    do_dia = _texto(_recibo(valor=2, partida=2, online=False, paga=[], motivo="ganhou"), "quem-e")
    assert "Quem é?" in do_dia and "4 de 12" in do_dia
    assert "Teto do dia" in _texto(_recibo(valor=0, partida=0, motivo="teto"), "mano")
    assert "Não contou" in _texto(_recibo(valor=0, partida=0, motivo="treino"), "quem-e")


def test_abandono_nao_mostra_nada_e_visitante_ve_o_convite() -> None:
    assert _texto(_recibo(valor=0, partida=0, motivo="nada"), "mano") == ""
    assert _texto(_recibo(valor=0, partida=0, motivo="treino"), "mano") == ""  # a room: too soon
    convite = _texto({"conta": False, "vale": 12}, "figurinha")
    assert "Partida online vale 12" in convite and "/conta/criar" in convite
    assert "desafio de hoje vale 2" in _texto({"conta": False, "vale": 2}, "quem-e")
