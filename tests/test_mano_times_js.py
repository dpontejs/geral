"""The page's team list and the scene's kits follow the rules' TIMES (teams.toml)."""

import re
from pathlib import Path

from geral.games.mano.times import GRADE, TIMES
from geral.teams import get_team

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"


def test_grade_da_selecao_e_a_da_regra():
    """The pages get the selection's grid from GRADE (in the template): the rules' TIMES."""
    assert [(t["slug"], t["nome"]) for t in GRADE] == list(TIMES.items())
    assert all(t["escudo"] == get_team(t["slug"]).logo for t in GRADE)  # the real crests


def test_cada_time_tem_uniforme_e_cor_de_goleiro():
    cena = (ESTATICO / "boneco-3d.js").read_text(encoding="utf-8")
    uniformes = cena[cena.index("const UNIFORMES = {") : cena.index("const GOLEIROS = {")]
    goleiros = cena[cena.index("const GOLEIROS = {") : cena.index("const texturas")]
    for slug in TIMES:
        assert re.search(rf"^  {slug}: \{{$", uniformes, re.MULTILINE), slug
        assert re.search(rf"^  {slug}: \{{ base: \"#[0-9A-F]{{6}}\"", goleiros, re.MULTILINE), slug
