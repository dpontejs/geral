"""What every online game's room hands to the rooms hub (`geral.web.salas`)."""

from dataclasses import dataclass


@dataclass
class Evento:
    tipo: str  # the game's own event names; "fim" carries the match's súmula
    dados: dict  # the contract's JSON, already with "seq"
    para: int | None = None  # only this player gets it; None: everyone in the room


class ErroSala(Exception):
    """A refused action: the hub answers `status` with `{"erro": motivo}`."""

    def __init__(self, status: int, motivo: str):
        super().__init__(motivo)
        self.status = status
        self.motivo = motivo
