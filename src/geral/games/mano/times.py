"""The Geral's teams a Mano a Mano player can wear: slug -> name, from teams.toml.

In alphabetical order of the name (the selector's); the kits are drawn by mano-cena.js per slug.
"""

from geral.teams import load_teams

_TIMES = sorted(load_teams().items(), key=lambda par: par[1].name)
TIMES: dict[str, str] = {slug: time.name for slug, time in _TIMES}
# the team selection's grid (selecao.js) and the tournament's screens: each club with its 16-bit
# crest, made once from the real one by scripts/escudos_16bit.py (Team.logo stays the newsletter's)
GRADE: list[dict[str, str]] = [
    {"slug": slug, "nome": time.name, "escudo": f"/static/geral/escudos-16bit/{slug}.png"}
    for slug, time in _TIMES
]
ESCUDOS: dict[str, str] = {t["slug"]: t["escudo"] for t in GRADE}
