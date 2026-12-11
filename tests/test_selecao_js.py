"""The team selection's own pieces (selecao.js) and the create flow it starts: selection first,
the room's form after, never both on screen (docs/features/selecao-geral-rascunho.html)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from geral.games.mano.times import GRADE

ROOT = Path(__file__).resolve().parents[1]
ESTATICO = ROOT / "src/geral/static/geral"
MODULO = ESTATICO / "selecao.js"
SLUGS = [t["slug"] for t in GRADE]


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"import * as S from {json.dumps(MODULO.as_uri())};" + corpo
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_setas_andam_na_grade_de_tres_colunas_dando_a_volta():
    slugs = json.dumps(SLUGS)
    feito = _rodar(
        f"const s = {slugs};"
        "console.log(JSON.stringify(['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp', 'Enter']"
        ".map((k) => S.passo(s, s[0], k))));"
    )
    # down and up move three places (a row), wrapping round the list
    assert feito == [SLUGS[1], SLUGS[-1], SLUGS[3], SLUGS[-3 % len(SLUGS)], None]


def test_escolha_antes_da_sala_mostra_meu_time_e_a_grade_sem_relogio():
    grade = json.dumps(GRADE)
    html = _rodar(
        f"const h = S.htmlEscolha({{ jogo: 'Mano a Mano', times: {grade}, cursor: 'vasco' }});"
        "console.log(JSON.stringify(h));"
    )
    assert "Escolha seu time" in html and "sl-relogio" not in html
    assert len(re.findall(r'data-sl="time"', html)) == len(GRADE)
    assert re.search(r'class="sl-time foco[^"]*"[^>]*data-valor="vasco"', html)
    assert html.count("sl-time foco") == 1
    assert "/static/geral/escudos-16bit/vasco.png" in html  # the 16-bit crest
    assert 'data-sl="confirmar"' in html and 'data-sl="aleatorio"' in html


def test_meu_time_no_formulario_tem_o_caminho_de_volta():
    vasco = json.dumps(next(t for t in GRADE if t["slug"] == "vasco"))
    html = _rodar(f"console.log(JSON.stringify(S.htmlMeuTime({vasco})));")
    assert "Vasco" in html and "escudos-16bit/vasco.png" in html and 'data-sl="trocar-time"' in html


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js"])
def test_formulario_da_sala_sem_grade_e_so_depois_da_escolha(jogo):
    js = (ESTATICO / jogo).read_text(encoding="utf-8")
    criar = js[js.index("function telaCriar(") : js.index("function telaEntrar(")]
    assert "htmlGrade" not in criar and "sl-grade" not in criar  # no grid in the form
    assert "htmlMeuTime(" in criar and "if (!meuTime) return telaEscolha();" in criar
    assert "time: meuTime" in criar
    assert "if (!SALA) telaEscolha();" in js  # the page opens on the selection


def test_entrar_no_torneio_tambem_escolhe_antes():
    js = (ESTATICO / "mano.js").read_text(encoding="utf-8")
    entrar = js[js.index("function telaEntrar(") : js.index("function telaEspera(")]
    assert "htmlGrade" not in entrar
    assert "if (TORNEIO && !meuTime) return telaEscolha();" in entrar


@pytest.mark.parametrize("jogo", ["mano.js", "garrincha.js", "selecao.js"])
def test_paginas_dos_jogos_sao_js_valido(jogo):
    node = shutil.which("node")
    assert node, "node is needed to check the page's module"
    feito = subprocess.run([node, "--check", str(ESTATICO / jogo)], capture_output=True, text=True)
    assert feito.returncode == 0, feito.stderr
