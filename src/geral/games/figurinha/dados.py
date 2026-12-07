"""Loading the Figurinha deck (`figurinha.json`, written by `scripts/import_figurinha.py`)."""

from functools import cache
from pathlib import Path

from geral.games.figurinha.modelos import Baralho

HERE = Path(__file__).parent
DADOS = HERE / "figurinha.json"


@cache
def carregar(path: Path = DADOS) -> Baralho:
    return Baralho.model_validate_json(path.read_text(encoding="utf-8"))
