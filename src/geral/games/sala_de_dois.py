"""A two-player online game's room (the Mano a Mano's and the Garrincha's): pure, clock injected.

What every such game shares: two players (or one and the bot) on clubs, nicknames, tokens,
actions with a rate limit, the shootout-style score (`Disputa`: five each, alternating, then
sudden death), W.O. after 30 s away, leaving, the rematch, the `estado` photo and the súmula.
A game subclasses it and fills in its turn: `_comecar_jogada`, `_acoes`, `_prazo_venceu`,
`_nova_partida`, `_papel`, `_foto_jogo`, `_sumula_jogo` and `EM_JOGO`. Every method receives
`agora` and returns the events the hub must deliver (`geral.web.salas`).
"""

import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from geral.games.mano.disputa import Disputa
from geral.games.mano.times import TIMES
from geral.games.mano.tipos import Nivel
from geral.games.prancheta.filtro import tem_palavrao
from geral.games.prancheta.tipos import normalizar
from geral.games.salas import ErroSala, Evento

PRAZO_ESCOLHA = timedelta(seconds=10)  # to lock each choice
AUSENCIA = timedelta(seconds=30)  # with no events connection for this long: loses by W.O.
ESPERA_FIM = timedelta(minutes=10)  # a finished match waits this long for a rematch
INTERVALO_ACAO = timedelta(seconds=0.3)  # one action per player every this long
APELIDO_MIN, APELIDO_MAX = 2, 16
APELIDO_BOT: dict[Nivel, str] = {
    "facil": "Bot fácil",
    "medio": "Bot médio",
    "dificil": "Bot difícil",
}


def validar_apelido(apelido: str, em_uso: list[str]) -> str:
    """The nickname stripped, or 422: its size, a swear word, or taken (case and accents aside)."""
    apelido = apelido.strip()
    if not APELIDO_MIN <= len(apelido) <= APELIDO_MAX:
        raise ErroSala(422, "nickname must have 2 to 16 characters")
    if tem_palavrao(apelido):
        raise ErroSala(422, "nickname not allowed")
    if normalizar(apelido) in {normalizar(a) for a in em_uso}:
        raise ErroSala(422, "nickname already in the room")
    return apelido


def sortear_primeiro(rng: random.Random) -> int:
    """Who has the first turn in a match (the room's player 0 or 1), from the match's Random."""
    return rng.randint(0, 1)


@dataclass
class _Jogador:
    id: int
    apelido: str
    token: str | None  # the bot has none
    time: str  # a slug of TIMES
    fora: bool  # the away kit: same team as the one who joined first
    desde: datetime  # last time the player had no events connection (or joined)
    conexoes: int = 0
    ultima_acao: datetime | None = None
    revanche: bool = False

    @property
    def bot(self) -> bool:
        return self.token is None


@dataclass
class _Pedido:
    """Who opened a private room's link and asked to join: waits for the host's answer."""

    apelido: str
    token: str
    time: str
    desde: datetime  # last time the request had no events connection (or was made)
    conexoes: int = 0


PEDIDO = 1  # a request's id is the seat it gets if accepted: its events tab carries on


class SalaDeDois:
    EM_JOGO: tuple[str, ...] = ()  # the game's phases where a match is on (W.O. counts)

    def __init__(
        self,
        id: str,
        bot: Nivel | None,
        agora: datetime,
        rng: random.Random,
        apelido_bot: str | None = None,
        time_bot: str | None = None,
    ) -> None:
        if bot not in (None, "facil", "medio", "dificil"):
            raise ErroSala(422, "unknown bot level")
        self.id = id
        self.nivel: Nivel | None = bot
        self._apelido_bot = apelido_bot  # the tournament's "Bot 3", on the team it drew
        self._time_bot = time_bot
        self.criada_em = agora
        self.partida_desde = agora  # when the current match began (the súmula's `criada_em`)
        self.encerrada = False  # closed for good: the hub drops it
        # public: listed among the open rooms and joined at once; private: the host approves
        self.publica = False
        self._pedido: _Pedido | None = None  # one request at a time: there is one seat
        self._rng_sala = rng  # seeds one `Random` per match (the bot's habit lives in it)
        self._rng = random.Random(rng.getrandbits(64))
        # the room's player who is the Disputa's player 0 (has the first turn), drawn per match
        self._primeiro = self._sortear_primeiro()
        self._seq = 0
        self._jogadores: list[_Jogador] = []
        self._tokens: dict[str, int] = {}
        self._fase = "espera"
        self._prazo: datetime | None = None
        self._partida = 1
        self._disputa = Disputa()

    # --- what the game fills in ---

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        """The next turn of the match (a kick, a possession)."""
        raise NotImplementedError

    def _acoes(self) -> dict[str, Callable[[int, dict, datetime], list[Evento]]]:
        """The game's own actions by `tipo` (`revanche` and `sair` are the room's)."""
        raise NotImplementedError

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        """One of the game's phases ran out of time (`fim` is the room's)."""
        raise NotImplementedError

    def _nova_partida(self) -> None:
        """Clear the game's own state for a rematch."""
        raise NotImplementedError

    def _papel(self, jogador: int) -> str | None:
        raise NotImplementedError

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        """The game's part of a player's photo."""
        raise NotImplementedError

    def _sumula_jogo(self) -> dict:
        """The game's part of the súmula."""
        raise NotImplementedError

    def _sortear_primeiro(self) -> int:
        return sortear_primeiro(self._rng)

    # --- entrada e identidade ---

    def entrar(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        """Player 0 creates the room, player 1 joins (with a bot, the bot is player 1).

        Each picks a ``time``; the bot draws another one. Two on the same team: the one who
        joined second wears the away kit."""
        self._pode_entrar(apelido, time)
        return self._admitir(apelido.strip(), secrets.token_urlsafe(16), time, agora)

    def pedir(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        """Asks a private room's host to join; the request's id is the seat it gets (`PEDIDO`).

        Its token opens the events stream (to learn the answer) but acts on nothing."""
        self._pode_entrar(apelido, time)
        if not self._jogadores:
            raise ErroSala(409, "nobody to ask")
        if self._pedido is not None:
            raise ErroSala(409, "someone is already asking")
        self._pedido = _Pedido(apelido.strip(), secrets.token_urlsafe(16), time, desde=agora)
        return PEDIDO, self._pedido.token, self._estados(agora)

    def _pode_entrar(self, apelido: str, time: str) -> None:
        if self.encerrada:
            raise ErroSala(409, "room is over")
        if len(self._jogadores) >= 2:
            raise ErroSala(409, "room is full")
        self._validar_apelido(apelido)
        if time not in TIMES:
            raise ErroSala(422, "unknown team")

    def _admitir(
        self, apelido: str, token: str, time: str, agora: datetime, de: _Pedido | None = None
    ) -> tuple[int, str, list[Evento]]:
        """Takes a seat; an accepted request keeps its events connection (and since when)."""
        fora = any(j.time == time for j in self._jogadores)
        desde, conexoes = (de.desde, de.conexoes) if de else (agora, 0)
        jogador = _Jogador(len(self._jogadores), apelido, token, time, fora, desde, conexoes)
        self._jogadores.append(jogador)
        assert jogador.token is not None
        self._tokens[jogador.token] = jogador.id
        if self.nivel is not None:
            outro = self._time_bot or self._rng_sala.choice([t for t in TIMES if t != time])
            apelido_bot = self._apelido_bot or APELIDO_BOT[self.nivel]
            bot = _Jogador(1, apelido_bot, None, outro, outro == time, desde=agora)
            self._jogadores.append(bot)
        if len(self._jogadores) == 2:
            return jogador.id, jogador.token, self._comecar_jogada(agora)
        return jogador.id, jogador.token, self._estados(agora)

    def _validar_apelido(self, apelido: str) -> str:
        em_uso = [*self._jogadores, *([self._pedido] if self._pedido else [])]
        return validar_apelido(apelido, [j.apelido for j in em_uso])

    def jogador(self, token: str) -> int:
        """Who acts or listens with this token; a request waiting listens as `PEDIDO`."""
        if self._pedido is not None and token == self._pedido.token:
            return PEDIDO
        if token not in self._tokens:
            raise ErroSala(403, "invalid token")
        return self._tokens[token]

    def cheia(self) -> bool:
        """Two players already (or one and the bot): nobody else gets in."""
        return len(self._jogadores) >= 2

    def esta(self, jogador: int) -> bool:
        """Still in the room: has not left (or a request still waiting)."""
        if self._pedido is not None and jogador == PEDIDO:
            return True
        return any(j.token in self._tokens for j in self._jogadores if j.id == jogador)

    def na_lista(self) -> dict | None:
        """What the open rooms list shows: a public room waiting for its second player."""
        if not self.publica or self.encerrada or len(self._jogadores) != 1:
            return None
        anfitriao = self._jogadores[0]
        return {"anfitriao": anfitriao.apelido, "time": TIMES[anfitriao.time]}

    # --- ações ---

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]:
        if not self.esta(jogador):
            raise ErroSala(403, "player is not in the room")
        if self.encerrada:
            raise ErroSala(409, "room is over")
        if jogador >= len(self._jogadores):
            raise ErroSala(409, "waiting for the host")
        acoes = {
            **self._acoes(),
            "revanche": self._revanche,
            "sair": self._sair,
            "aceitar": self._aceitar,
            "recusar": self._recusar,
        }
        tratar = acoes.get(acao.get("tipo"))
        if tratar is None:
            raise ErroSala(422, "unknown action")
        j = self._jogadores[jogador]
        if j.ultima_acao is not None and agora - j.ultima_acao < INTERVALO_ACAO:
            raise ErroSala(429, "too many actions")
        dados = {k: v for k, v in acao.items() if k != "tipo"}
        eventos = tratar(jogador, dados, agora)
        j.ultima_acao = agora  # only an accepted action uses the slot
        return eventos

    def _exigir(self, jogador: int, fase: str, papel: str) -> None:
        if self._fase != fase:
            raise ErroSala(409, f"not the time for this ({self._fase})")
        if self._papel(jogador) != papel:
            raise ErroSala(409, f"only the {papel} does this")

    def _revanche(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        if self._fase != "fim":
            raise ErroSala(409, "the match is not over")
        if not self.esta(1 - jogador) and not self._jogadores[1 - jogador].bot:
            raise ErroSala(409, "the other player left")
        self._jogadores[jogador].revanche = True
        if not all(j.revanche or j.bot for j in self._jogadores):
            return self._estados(agora)
        self._partida += 1
        self.partida_desde = agora
        self._rng = random.Random(self._rng_sala.getrandbits(64))
        self._primeiro = self._sortear_primeiro()
        self._disputa = Disputa()
        self._nova_partida()
        for j in self._jogadores:
            j.revanche = False
        return self._comecar_jogada(agora)

    def _responder(self, jogador: int) -> _Pedido:
        if jogador != 0 or self._pedido is None:
            raise ErroSala(409, "no request to answer")
        pedido, self._pedido = self._pedido, None
        return pedido

    def _aceitar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        p = self._responder(jogador)
        return self._admitir(p.apelido, p.token, p.time, agora, de=p)[2]

    def _recusar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._responder(jogador)
        self._seq += 1
        return [Evento("recusado", {"seq": self._seq}, para=PEDIDO), *self._estados(agora)]

    def _sair(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Leaves for good: losing by W.O. mid-match; at the end or alone, the room closes."""
        j = self._jogadores[jogador]
        assert j.token is not None
        del self._tokens[j.token]
        if self._fase in self.EM_JOGO:
            return self._wo(jogador, agora)
        self.encerrada = True
        self._prazo = None
        return self._estados(agora)

    # --- conexão e relógio ---

    def _quem(self, jogador: int) -> _Jogador | _Pedido | None:
        if 0 <= jogador < len(self._jogadores):
            return self._jogadores[jogador]
        return self._pedido if jogador == PEDIDO else None

    def conectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if (j := self._quem(jogador)) is not None:
            j.conexoes += 1
        return []

    def desconectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if (j := self._quem(jogador)) is not None:
            j.conexoes = max(j.conexoes - 1, 0)
            if j.conexoes == 0:
                j.desde = agora
        return []

    def avancar(self, agora: datetime) -> list[Evento]:
        eventos: list[Evento] = []
        if self.encerrada:
            return eventos
        p = self._pedido
        if p is not None and p.conexoes == 0 and agora - p.desde >= AUSENCIA:
            self._pedido = None  # gave up waiting: the request falls with its token
            eventos += self._estados(agora)
        if self._fase in self.EM_JOGO:
            ausentes = [
                j
                for j in self._jogadores
                if not j.bot and j.conexoes == 0 and agora - j.desde >= AUSENCIA
            ]
            if ausentes:  # both gone: whoever left first loses
                return self._wo(min(ausentes, key=lambda j: j.desde).id, agora)
        while not self.encerrada and self._prazo is not None and agora >= self._prazo:
            if self._fase == "fim":  # nobody asked for a rematch: the room closes
                self.encerrada = True
                self._prazo = None
            else:
                eventos += self._prazo_venceu(agora)
        return eventos

    def encerrar(self, agora: datetime) -> list[Evento]:
        """The hub's cleanup, for good: a match in progress keeps its súmula as it stands."""
        if self.encerrada:
            return []
        eventos = self._fim(agora) if self._fase in self.EM_JOGO else []
        self.encerrada = True
        self._prazo = None
        return eventos

    # --- vez, placar e fim ---

    def _sala(self, indice: int) -> int:
        """A Disputa's player index as the room's (and back: the map is its own inverse)."""
        return indice ^ self._primeiro

    def _da_vez(self) -> int:
        """The room's player whose turn it is (kicks, attacks)."""
        return self._sala(self._disputa.batedor())

    def _wo(self, perdedor: int, agora: datetime) -> list[Evento]:
        if not self._disputa.acabou():
            self._disputa.wo(self._sala(perdedor))
        return self._fim(agora)

    def _fim(self, agora: datetime) -> list[Evento]:
        self._fase = "fim"
        self._prazo = agora + ESPERA_FIM
        return [*self._estados(agora), self._evento("fim", {"sumula": self._sumula()})]

    def _vencedor(self) -> int | None:
        vencedor = self._disputa.vencedor()
        return None if vencedor is None else self._sala(vencedor)

    def _placar(self) -> list[int]:
        gols = self._disputa.placar()
        return [gols[self._sala(0)], gols[self._sala(1)]]

    # --- leitura ---

    def _sumula(self) -> dict:
        return {
            "id": f"{self.id}-{self._partida}",
            "sala": self.id,
            "partida": self._partida,
            **self._sumula_jogo(),
            "jogadores": [
                {"apelido": j.apelido, "bot": j.bot, "time": j.time, "time_nome": TIMES[j.time]}
                for j in self._jogadores
            ],
            "placar": self._placar(),
            "vencedor": self._vencedor(),
            "wo": self._disputa.perdedor_wo is not None,
        }

    def sumula(self) -> dict | None:
        """The current match's súmula once it is over; else None."""
        return self._sumula() if self._fase == "fim" else None

    def foto(self, jogador: int, agora: datetime) -> dict:
        if jogador >= len(self._jogadores):  # a request waiting: nothing but who decides
            assert self._pedido is not None
            return {
                "seq": self._seq,
                "voce": jogador,
                "fase": "pedido",
                "agora": agora.isoformat(),
                "apelido": self._pedido.apelido,
                "anfitriao": self._jogadores[0].apelido,
                "publica": self.publica,
            }
        papel = self._papel(jogador)
        outro = 1 - jogador
        serie: list[list[bool]] = [[], []]
        for quem, gol in self._disputa.cobrancas:
            serie[self._sala(quem)].append(gol)
        return {
            "seq": self._seq,
            "voce": jogador,
            "fase": self._fase,
            "partida": self._partida,
            "papel": papel,
            "prazo": self._prazo.isoformat() if self._prazo else None,
            "agora": agora.isoformat(),
            "placar": self._placar(),
            "serie": serie,
            **self._foto_jogo(jogador, papel),
            "revanche": {
                "voce": self._jogadores[jogador].revanche,
                "outro": len(self._jogadores) > 1
                and (self._jogadores[outro].revanche or self._jogadores[outro].bot),
            },
            "sumula": f"{self.id}-{self._partida}" if self._fase == "fim" else None,
            "publica": self.publica,
            # only the host: who asked to join
            "pedido": (
                {"apelido": p.apelido, "time": p.time, "time_nome": TIMES[p.time]}
                if jogador == 0 and (p := self._pedido) is not None
                else None
            ),
            # the room's winner at the end (a W.O. wins even when behind on the score)
            "vencedor": self._vencedor() if self._fase == "fim" else None,
            "jogadores": [
                {
                    "apelido": j.apelido,
                    "bot": j.bot,
                    "time": j.time,
                    "time_nome": TIMES[j.time],
                    "uniforme": "fora" if j.fora else "casa",
                    "presente": j.bot or j.conexoes > 0,
                    "saiu": not j.bot and j.token not in self._tokens,
                }
                for j in self._jogadores
            ],
        }

    def _estados(self, agora: datetime) -> list[Evento]:
        """One `estado` per player still in the room (each sees their own view), one seq."""
        self._seq += 1
        quem = [j.id for j in self._jogadores if not j.bot and j.token in self._tokens]
        if self._pedido is not None:
            quem.append(PEDIDO)
        return [Evento("estado", self.foto(j, agora), para=j) for j in quem]

    def _evento(self, tipo: str, dados: dict) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq})
