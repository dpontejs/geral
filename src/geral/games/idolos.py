"""The idols (docs/features/idolos.md): which there are, and who may take a club's kicks.

Each `id` is the one the 3D doll knows (idolos.js), `<club>-<name>`; `camisa`, the kit of his
photos. `"fora": true` takes him off the air: out of the shop and of the collections, and
`LojaStore.devolver_fora` pays back who had him.
"""

import json
from pathlib import Path

from geral.teams import get_team

VAGAS = 5  # a club's kickers, in order; after the fifth, the first again
CATALOGO: list[dict] = [
    p | {"cor": get_team(p["clube"]).accent}  # behind his portrait
    for p in json.loads((Path(__file__).parent / "idolos.json").read_text(encoding="utf-8"))
]
CLUBE = {p["id"]: p["clube"] for p in CATALOGO}


def ordem_do_clube(time: str, ordem: object) -> bool:
    """`ordem` is up to VAGAS idols of that club, each once (whose they are, the hub knows)."""
    return (
        isinstance(ordem, list)
        and len(ordem) <= VAGAS
        and all(isinstance(i, str) and CLUBE.get(i) == time for i in ordem)
        and len(set(ordem)) == len(ordem)
    )
