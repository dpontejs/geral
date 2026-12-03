"""The page's team list and the scene's kits follow the rules' TIMES (teams.toml)."""

import re
from pathlib import Path

from geral.games.mano.times import GRADE, TIMES

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"


def test_grade_da_selecao_e_a_da_regra():
    """The pages get the selection's grid from GRADE (in the template): the rules' TIMES."""
    assert [(t["slug"], t["nome"]) for t in GRADE] == list(TIMES.items())
    for t in GRADE:  # the 16-bit crest, a committed file: nothing fetched at runtime
        assert t["escudo"] == f"/static/geral/escudos-16bit/{t['slug']}.png"
        assert (ESTATICO / "escudos-16bit" / f"{t['slug']}.png").read_bytes()[:4] == b"\x89PNG"


def test_cada_time_tem_uniforme_e_cor_de_goleiro():
    cena = (ESTATICO / "boneco-3d.js").read_text(encoding="utf-8")
    uniformes = cena[cena.index("const UNIFORMES = {") : cena.index("const GOLEIROS = {")]
    goleiros = cena[cena.index("const GOLEIROS = {") : cena.index("const texturas")]
    for slug in TIMES:
        assert re.search(rf"^  {slug}: \{{$", uniformes, re.MULTILINE), slug
        assert re.search(rf"^  {slug}: \{{ base: \"#[0-9A-F]{{6}}\"", goleiros, re.MULTILINE), slug


def test_camisa_leva_o_escudo_do_time_e_o_numero_do_nautico_e_azul():
    # the 16-bit crest on the chest, every role (dev, 2026-12-02); Náutico's numbers are blue
    import json
    import shutil
    import subprocess

    modulo = json.dumps((ESTATICO / "boneco-3d.js").as_uri())
    script = (
        f"const b = await import({modulo});"
        "const u = (t, l, p) => b.uniforme({ time: t, uniforme: l }, p);"
        "console.log(JSON.stringify(['casa', 'fora'].flatMap((l) => ['nautico', 'abc']"
        ".map((t) => [t, l, u(t, l).escudo, u(t, l).numero]))"
        ".concat([['goleiro', u('vasco', 'casa', 'goleiro').escudo]])));"
    )
    feito = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", script], capture_output=True, text=True
    )
    assert feito.returncode == 0, feito.stderr
    linhas = json.loads(feito.stdout)
    for linha in linhas[:-1]:
        time, _, escudo, numero = linha
        assert escudo == time
        assert numero == ("#2350C8" if time == "nautico" else None)
    assert linhas[-1] == ["goleiro", "vasco"]
