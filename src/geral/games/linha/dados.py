"""The careers of the Linha de Passe (`linha.json`, written by `scripts/import_linha.py`)."""

from functools import cache, cached_property
from pathlib import Path

from pydantic import BaseModel

DADOS = Path(__file__).with_name("linha.json")


class Jogador(BaseModel):
    nome: str
    passagens: list[tuple[str, int, int]]  # club id, first and last year

    @property
    def anos(self) -> tuple[int, int]:
        return min(p[1] for p in self.passagens), max(p[2] for p in self.passagens)


class Dados(BaseModel):
    clubes: dict[str, str]  # Wikidata id -> name
    so_resposta: list[str] = []  # answers that never start a line: few fans here know them
    jogadores: dict[str, Jogador]  # Wikidata id -> career, the best known first

    @cached_property
    def ordem(self) -> list[str]:
        return list(self.jogadores)

    @cached_property
    def por_ano(self) -> dict[str, dict[int, list[int]]]:
        """Club -> year -> who was there, as places in `ordem`: who links to someone is read from
        it, for a room answers between two steps of every live game."""
        clubes: dict[str, dict[int, list[int]]] = {}
        for n, id_ in enumerate(self.ordem):
            for clube, inicio, fim in self.jogadores[id_].passagens:
                anos = clubes.setdefault(clube, {})
                for ano in range(inicio, fim + 1):
                    anos.setdefault(ano, []).append(n)
        return clubes


@cache
def carregar() -> Dados:
    return Dados.model_validate_json(DADOS.read_text(encoding="utf-8"))
