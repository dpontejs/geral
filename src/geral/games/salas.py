"""What every online game's room hands to the rooms hub (`geral.web.salas`)."""

from dataclasses import dataclass
from datetime import timedelta

CHAT_MAX = 200  # characters in one chat message
CHAT_INTERVALO = timedelta(seconds=1)  # one chat message per player every this long
ESPECTADOR = 100  # spectators' ids start here: never a player's, nor a request's
ESPECTADORES_MAX = 20  # watching one room at once (docs/features/espectador.md)


def espectador(jogador: int) -> bool:
    """A connection from the stands: it neither plays nor keeps an empty room open."""
    return jogador >= ESPECTADOR


def texto_do_chat(cru: object) -> str | None:
    """A chat message stripped, or None when it is not text, empty or too long."""
    if not isinstance(cru, str) or not 0 < len(cru.strip()) <= CHAT_MAX:
        return None
    return cru.strip()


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
