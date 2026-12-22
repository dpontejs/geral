"""The ingressos notice at the end of a match (ganho.js, docs/features/ingressos.md): its text for
each receipt the ledger gives (`/api/conta/ganho`)."""

import json
import shutil
import subprocess
from pathlib import Path

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/ganho.js"
BASE = {"conta": True, "hoje": 20, "saldo": 70}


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
    assert "Hoje: 20 ingressos." in bot and "Contra o bot" in bot and "ingresso<" in bot  # singular
    campeao = _recibo(valor=26, partida=16, titulo=10, venceu=True, paga=[12, 4], motivo="ganhou")
    assert "16 da partida e 10 do título" in _texto(campeao, "figurinha")
    cortada = _texto(_recibo(valor=4, partida=4, venceu=True, motivo="ganhou"), "mano")
    assert "+4" in cortada and "da vitória" not in cortada  # a W.O.: no bonus
    do_dia = _texto(_recibo(valor=2, partida=2, online=False, paga=[], motivo="ganhou"), "quem-e")
    assert "Quem é?" in do_dia and "Hoje: 20 ingressos." in do_dia
    assert "Não contou" in _texto(_recibo(valor=0, partida=0, motivo="treino"), "quem-e")
    errou = _recibo(valor=0, partida=0, motivo="errou")
    assert "Só quem acerta" in _texto(errou, "quem-e") and 'canhoto">0<' in _texto(errou, "quem-e")
    assert "Só quem fecha três em linha" in _texto(errou, "velha-do-dia")


def test_abandono_nao_mostra_nada_e_visitante_ve_o_convite() -> None:
    assert _texto(_recibo(valor=0, partida=0, motivo="nada"), "mano") == ""
    assert _texto(_recibo(valor=0, partida=0, motivo="treino"), "mano") == ""  # a room: too soon
    convite = _texto({"conta": False, "vale": 12}, "figurinha")
    assert "Partida online vale 12" in convite and "/conta/criar" in convite
    assert "Acertar o desafio de hoje vale 2" in _texto({"conta": False, "vale": 2}, "quem-e")


def test_jogo_solo_e_titulo_de_torneio() -> None:
    solo = {"valor": 3, "partida": 3, "online": False, "paga": [], "motivo": "ganhou"}
    carreira = _texto(_recibo(**solo), "carreira")
    assert (
        "+3" in carreira and "Carreira completa" in carreira and "Hoje: 20 ingressos." in carreira
    )
    assert "bot" not in carreira and "Campanha completa" in _texto(_recibo(**solo), "7a0")
    # the same career sent again, or another account's: it says nothing
    assert _texto(_recibo(valor=0, partida=0, motivo="treino"), "carreira") == ""
    assert "Carreira completa vale 3" in _texto({"conta": False, "vale": 3}, "carreira")
    campeao = _recibo(valor=10, partida=0, titulo=10, venceu=True, motivo="ganhou")
    texto = _texto(campeao, "mano")
    assert "+10" in texto and "Campeão do torneio" in texto and "0 da partida" not in texto


def test_todo_jogo_que_paga_mostra_o_aviso() -> None:
    """Dono, 22/12: every game tells what it paid; a new one that pays cannot forget it."""
    from geral.web.ingressos import JOGOS_DO_DIA, PAGA

    pasta = MODULO.parent
    paginas = {"velha": "velha-partida", "velha-do-dia": "velha", "craque-do-dia": "craque"}
    paginas |= {"7a0": "setea0"}
    for jogo in (*PAGA, *JOGOS_DO_DIA, "carreira", "7a0"):
        js = (pasta / f"{paginas.get(jogo, jogo)}.js").read_text()
        assert "mostrarGanho(" in js and f"`{jogo}/" in js, jogo
