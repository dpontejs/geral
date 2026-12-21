"""The historical kits (docs/features/loja.md): which there are, and what a player may wear.

Each `id` is the one the 3D doll knows (uniformes-historicos.js), `<club>-<year>[-word]`.
"""

import json
from pathlib import Path

CATALOGO: list[dict[str, str]] = json.loads(
    (Path(__file__).parent / "uniformes.json").read_text(encoding="utf-8")
)
PECAS = {p["id"]: p for p in CATALOGO}
DE_HOJE = ("casa", "fora")  # everyone's; the others are only of who took them out of a box


def e_do_clube(time: str, uniforme: object) -> bool:
    """`uniforme` is a kit of that club: today's, or one of the historical ones."""
    if uniforme in DE_HOJE:
        return True
    return isinstance(uniforme, str) and PECAS.get(uniforme, {}).get("clube") == time


def peca(uniforme: str | None) -> dict[str, str] | None:
    """The name and year of a historical kit, for who has no catalogue to look it up in."""
    achada = PECAS.get(uniforme or "")
    return {"nome": achada["nome"], "ano": achada["ano"]} if achada else None
