"""A two-player online game's room (the Mano a Mano's and the Garrincha's): pure, clock injected.

What every such game shares: two players (or one and the bot) on clubs, nicknames, tokens,
actions with a rate limit, the shootout-style score (`Disputa`: five each, alternating, then
sudden death), W.O. after 30 s away, leaving, the rematch, the `estado` photo and the súmula.
With `selecao`, the two get in without a team and pick it (and the kit) in the `selecao` phase,
PES style, before each match (docs/features/mano-selecao.md); without it (the tournament's
rooms) the team comes with `entrar` and the match starts at once.
A game subclasses it and fills in its turn: `_comecar_jogada`, `_acoes`, `_prazo_venceu`,
`_nova_partida`, `_papel`, `_foto_jogo`, `_sumula_jogo` and `EM_JOGO`. Every method receives
`agora` and returns the events the hub must deliver (`geral.web.salas`).
"""

import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from geral.games.idolos import ordem_do_clube
from geral.games.mano.disputa import Disputa
from geral.games.mano.times import TIMES
from geral.games.mano.tipos import Nivel
from geral.games.prancheta.filtro import tem_palavrao
from geral.games.prancheta.tipos import normalizar
from geral.games.salas import (
    CHAT_INTERVALO,
    ESPECTADOR,
    ESPECTADORES_MAX,
    ErroSala,
    Evento,
    espectador,
    texto_do_chat,
)
from geral.games.uniformes import e_do_clube, peca

PRAZO_ESCOLHA = timedelta(seconds=10)  # to lock each choice
AUSENCIA = timedelta(seconds=30)  # with no events connection for this long: loses by W.O.
# before the first turn: the stadium's pan and who plays whom, the same in both browsers
APRESENTACAO = timedelta(seconds=5)
ESPERA_FIM = timedelta(minutes=10)  # a finished match waits this long for a rematch
INTERVALO_ACAO = timedelta(seconds=0.3)  # one action per player every this long
INTERVALO_CURSOR = timedelta(seconds=0.1)  # the selection's cursor has its own, shorter, limit
PRAZO_SELECAO = timedelta(seconds=60)  # to pick team and kit: then what is on the cursor goes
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
    time: str  # a slug of TIMES (in the selection: the cursor)
    uniforme: str | None  # games/uniformes.py; None while the team is being picked
    desde: datetime  # last time the player had no events connection (or joined)
    conexoes: int = 0
    ultima_acao: datetime | None = None
    ultimo_cursor: datetime | None = None
    ultimo_chat: datetime | None = None
    revanche: bool = False
    escolheu: bool = True  # the selection: the team is locked
    pronto: bool = True  # the selection: the kit too, ready to play
    trouxe_time: bool = False  # the creator picked it before the room: locked in match 1
    # who takes the turns, in order (games/idolos.py); only the look: a place left is anyone's
    idolos: list[str] = field(default_factory=list)

    @property
    def bot(self) -> bool:
        return self.token is None


@dataclass
class _Pedido:
    """Who opened a private room's link and asked to join: waits for the host's answer."""

    apelido: str
    token: str
    time: str | None
    desde: datetime  # last time the request had no events connection (or was made)
    conexoes: int = 0


PEDIDO = 1  # a request's id is the seat it gets if accepted: its events tab carries on


@dataclass
class _Espectador:
    """Someone in the stands: watches and talks; in a public room, a player lets them in."""

    id: int
    apelido: str
    token: str
    pendente: bool  # waiting for a player's yes (public rooms)
    desde: datetime  # last time it had no events connection (or asked)
    conexoes: int = 0
    ultimo_chat: datetime | None = None


def escalar(j: _Jogador, ordem: object) -> None:
    if not ordem_do_clube(j.time, ordem):  # whose they are, the hub knows (`colecao`)
        raise ErroSala(422, "unknown idols")
    assert isinstance(ordem, list)
    j.idolos = list(ordem)


def chat(
    j: _Jogador | _Espectador,
    acao: dict,
    agora: datetime,
    evento: Callable[[str, dict], Evento],
) -> list[Evento]:
    """A chat message to the room (a 1x1 room, or the whole tournament), from a player or the
    stands."""
    texto = texto_do_chat(acao.get("texto"))
    if texto is None:
        raise ErroSala(422, "message must have 1 to 200 characters")
    if j.ultimo_chat and agora - j.ultimo_chat < CHAT_INTERVALO:
        raise ErroSala(429, "talking too fast")
    j.ultimo_chat = agora
    dados = {"jogador": j.id, "apelido": j.apelido, "texto": texto}
    falou = evento("chat", {**dados, "espectador": isinstance(j, _Espectador)})
    if tem_palavrao(texto):  # like the Prancheta's guesses: only who sent it sees it
        falou.para = j.id
    return [falou]


class SalaDeDois:
    EM_JOGO: tuple[str, ...] = ()  # the game's phases where a match is on (W.O. counts)
    APRESENTACAO_CURTA: timedelta | None = None  # a game with no stadium to show, instead of it

    def __init__(
        self,
        id: str,
        bot: Nivel | None,
        agora: datetime,
        rng: random.Random,
        apelido_bot: str | None = None,
        time_bot: str | None = None,
        selecao: bool = False,
    ) -> None:
        if bot not in (None, "facil", "medio", "dificil"):
            raise ErroSala(422, "unknown bot level")
        self.id = id
        self._selecao = selecao  # each match starts with the team selection
        self.nivel: Nivel | None = bot
        self._apelido_bot = apelido_bot  # the tournament's "Bot 3", on the team it drew
        self._time_bot = time_bot
        self.criada_em = agora
        self.partida_desde = agora  # when the current match began (the súmula's `criada_em`)
        self.encerrada = False  # closed for good: the hub drops it
        self.interrompida = False  # closed by the server mid-match: its súmula pays no one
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
        self._espectadores: dict[int, _Espectador] = {}
        self._proximo_espectador = ESPECTADOR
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

    def entrar(
        self, apelido: str, agora: datetime, time: str | None = None
    ) -> tuple[int, str, list[Evento]]:
        """Player 0 creates the room, player 1 joins (with a bot, the bot is player 1).

        With the selection, ``time`` is where the cursor starts, and the creator's arrives locked
        in the first match (picked on the create screen, before the room); without it, each brings
        its team, the bot draws another one, and two on the same team: the one who joined
        second wears the away kit."""
        self._pode_entrar(apelido, time)
        return self._admitir(apelido.strip(), secrets.token_urlsafe(16), time, agora)

    def pedir(
        self, apelido: str, agora: datetime, time: str | None = None
    ) -> tuple[int, str, list[Evento]]:
        """Asks a private room's host to join; the request's id is the seat it gets (`PEDIDO`).

        Its token opens the events stream (to learn the answer) but acts on nothing."""
        self._pode_entrar(apelido, time)
        if not self._jogadores:
            raise ErroSala(409, "nobody to ask")
        if self._pedido is not None:
            raise ErroSala(409, "someone is already asking")
        self._pedido = _Pedido(apelido.strip(), secrets.token_urlsafe(16), time, desde=agora)
        return PEDIDO, self._pedido.token, self._estados(agora)

    def assistir(self, apelido: str, agora: datetime) -> tuple[int, str, list[Evento]]:
        """A seat in the stands: at once by a private room's link; a public room asks a player."""
        if self.encerrada:
            raise ErroSala(409, "room is over")
        if len(self._espectadores) >= ESPECTADORES_MAX:
            raise ErroSala(409, "too many spectators")
        em_uso = [*self._jogadores, *self._espectadores.values()]
        apelido = validar_apelido(apelido, [j.apelido for j in em_uso])
        e = _Espectador(
            self._proximo_espectador, apelido, secrets.token_urlsafe(16), self.publica, agora
        )
        self._proximo_espectador += 1
        self._espectadores[e.id] = e
        return e.id, e.token, self._estados(agora)

    def _pode_entrar(self, apelido: str, time: str | None) -> None:
        if self.encerrada:
            raise ErroSala(409, "room is over")
        if len(self._jogadores) >= 2:
            raise ErroSala(409, "room is full")
        self._validar_apelido(apelido)
        if time not in TIMES and not (self._selecao and time is None):
            raise ErroSala(422, "unknown team")

    def _admitir(
        self,
        apelido: str,
        token: str,
        time: str | None,
        agora: datetime,
        de: _Pedido | None = None,
    ) -> tuple[int, str, list[Evento]]:
        """Takes a seat; an accepted request keeps its events connection (and since when)."""
        trouxe = time is not None and not self._jogadores
        time = time or next(iter(TIMES))  # the selection's cursor starts somewhere
        fora = any(j.time == time for j in self._jogadores)
        desde, conexoes = (de.desde, de.conexoes) if de else (agora, 0)
        uniforme = "fora" if fora else "casa"
        jogador = _Jogador(len(self._jogadores), apelido, token, time, uniforme, desde, conexoes)
        jogador.trouxe_time = trouxe
        self._jogadores.append(jogador)
        assert jogador.token is not None
        self._tokens[jogador.token] = jogador.id
        if self.nivel is not None:
            outro = self._time_bot or self._rng_sala.choice([t for t in TIMES if t != time])
            apelido_bot = self._apelido_bot or APELIDO_BOT[self.nivel]
            uniforme = "fora" if outro == time else "casa"
            self._jogadores.append(_Jogador(1, apelido_bot, None, outro, uniforme, desde=agora))
        if len(self._jogadores) == 2:
            comecar = self._abrir_selecao if self._selecao else self._apresentar
            return jogador.id, jogador.token, comecar(agora)
        return jogador.id, jogador.token, self._estados(agora)

    def _validar_apelido(self, apelido: str) -> str:
        em_uso = [*self._jogadores, *([self._pedido] if self._pedido else [])]
        return validar_apelido(apelido, [j.apelido for j in em_uso])

    def jogador(self, token: str) -> int:
        """Who acts or listens with this token; a request waiting listens as `PEDIDO`."""
        if self._pedido is not None and token == self._pedido.token:
            return PEDIDO
        for e in self._espectadores.values():
            if e.token == token:
                return e.id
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
        if espectador(jogador):
            return jogador in self._espectadores
        return any(j.token in self._tokens for j in self._jogadores if j.id == jogador)

    def na_lista(self) -> dict | None:
        """What the open rooms list shows: a public room waiting for its second player, or its
        match on, to watch."""
        if not self.publica or self.encerrada or not self._jogadores:
            return None
        if self.cheia():  # a match on: the stands are open to whoever asks
            if not self._disputando() or self.nivel is not None:
                return None
            casa, fora = self._jogadores
            return {"anfitriao": f"{casa.apelido} × {fora.apelido}", "time": None, "assistir": True}
        anfitriao = self._jogadores[0]
        time = None if self._selecao else TIMES[anfitriao.time]  # picked later, with the other
        return {"anfitriao": anfitriao.apelido, "time": time}

    # --- ações ---

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]:
        if not self.esta(jogador):
            raise ErroSala(403, "player is not in the room")
        if self.encerrada:
            raise ErroSala(409, "room is over")
        if espectador(jogador):  # the stands only talk
            e = self._espectadores[jogador]
            if acao.get("tipo") != "chat":
                raise ErroSala(403, "spectators only watch")
            if e.pendente:
                raise ErroSala(409, "waiting for a player")
            return chat(e, acao, agora, self._evento)
        if jogador >= len(self._jogadores):
            raise ErroSala(409, "waiting for the host")
        if acao.get("tipo") == "chat":  # its own limit: talking never costs a move
            return self._chat(self._jogadores[jogador], acao, agora)
        acoes = {
            **self._acoes(),
            "revanche": self._revanche,
            "sair": self._sair,
            "aceitar": self._aceitar,
            "recusar": self._recusar,
            "aceitar_espectador": self._aceitar_espectador,
            "recusar_espectador": self._recusar_espectador,
            "cursor": self._cursor,
            "time": self._time,
            "uniforme": self._uniforme,
            "idolos": self._idolos,
            "pronto": self._pronto,
        }
        tratar = acoes.get(acao.get("tipo"))
        if tratar is None:
            raise ErroSala(422, "unknown action")
        j = self._jogadores[jogador]
        cursor = acao.get("tipo") == "cursor"
        ultima, intervalo = (
            (j.ultimo_cursor, INTERVALO_CURSOR) if cursor else (j.ultima_acao, INTERVALO_ACAO)
        )
        if ultima is not None and agora - ultima < intervalo:
            raise ErroSala(429, "too many actions")
        dados = {k: v for k, v in acao.items() if k != "tipo"}
        eventos = tratar(jogador, dados, agora)
        if cursor:  # only an accepted action uses the slot
            j.ultimo_cursor = agora
        else:
            j.ultima_acao = agora
        return eventos

    def _chat(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        return chat(j, acao, agora, self._evento)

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
        return self._abrir_selecao(agora) if self._selecao else self._apresentar(agora)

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

    def _espectador_pendente(self, dados: dict) -> _Espectador:
        e = self._espectadores.get(dados.get("espectador"))  # type: ignore[arg-type]
        if e is None or not e.pendente:
            raise ErroSala(409, "no request to answer")
        return e

    def _aceitar_espectador(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Either player lets a spectator into a public room: the first answer counts."""
        self._espectador_pendente(dados).pendente = False
        return self._estados(agora)

    def _recusar_espectador(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        e = self._espectador_pendente(dados)
        del self._espectadores[e.id]
        self._seq += 1
        return [Evento("recusado", {"seq": self._seq}, para=e.id), *self._estados(agora)]

    def _sair(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Leaves for good: losing by W.O. mid-match; at the end or alone, the room closes."""
        j = self._jogadores[jogador]
        assert j.token is not None
        del self._tokens[j.token]
        if self._disputando():
            return self._wo(jogador, agora)
        self.encerrada = True
        self._prazo = None
        return self._estados(agora)

    # --- conexão e relógio ---

    def _quem(self, jogador: int) -> _Jogador | _Pedido | _Espectador | None:
        if espectador(jogador):
            return self._espectadores.get(jogador)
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
        foram = [
            e
            for e in self._espectadores.values()
            if e.conexoes == 0 and agora - e.desde >= AUSENCIA
        ]
        for e in foram:  # left the stands: the seat goes with its token
            del self._espectadores[e.id]
        if foram:
            eventos += self._estados(agora)
        if self._disputando():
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
            elif self._fase == "selecao":
                eventos += self._selecao_venceu(agora)
            elif self._fase == "apresentacao":
                eventos += self._comecar_jogada(agora)
            else:
                eventos += self._prazo_venceu(agora)
        return eventos

    def encerrar(self, agora: datetime) -> list[Evento]:
        """The hub's cleanup, for good: a match in progress keeps its súmula as it stands."""
        if self.encerrada:
            return []
        self.interrompida = True
        eventos = self._fim(agora) if self._fase in self.EM_JOGO else []
        self.encerrada = True
        self._prazo = None
        return eventos

    # --- seleção de times ---

    def _disputando(self) -> bool:
        """A match is on (or its selection): leaving or being away is a W.O."""
        return self._fase in self.EM_JOGO or self._fase in ("selecao", "apresentacao")

    def _abrir_selecao(self, agora: datetime) -> list[Evento]:
        """Both in: each picks a team, then a kit; the bot has picked already, and so has the
        creator who came with a team (first match only: a rematch picks again)."""
        self._fase = "selecao"
        self._prazo = agora + PRAZO_SELECAO
        for j in self._jogadores:
            j.uniforme = None
            j.idolos = []
            j.escolheu = j.pronto = j.bot
            j.escolheu |= j.trouxe_time and self._partida == 1
        if self._etapa() == "uniforme":
            self._vestir()
        return self._estados(agora)

    def _etapa(self) -> str:
        return "uniforme" if all(j.escolheu for j in self._jogadores) else "time"

    def _vestir(self) -> None:
        """Both teams locked: the host wears the first kit, the other too unless same team."""
        casa, fora = self._jogadores
        casa.uniforme = "casa"
        fora.uniforme = "fora" if fora.time == casa.time else "casa"

    def _bloqueado(self, jogador: int) -> str | None:
        """The kit this player cannot wear: the other's, on the same team."""
        j, o = self._jogadores[jogador], self._jogadores[1 - jogador]
        return o.uniforme if o.time == j.time and o.escolheu and j.escolheu else None

    def _na_selecao(self, etapa: str | None = None) -> None:
        if self._fase != "selecao" or (etapa is not None and self._etapa() != etapa):
            raise ErroSala(409, f"not the time for this ({self._fase})")

    def _time_valido(self, time: object) -> str:
        if time not in TIMES:
            raise ErroSala(422, "unknown team")
        assert isinstance(time, str)
        return time

    def _cursor(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._na_selecao("time")
        j = self._jogadores[jogador]
        if j.escolheu:
            raise ErroSala(409, "team already locked")
        time = self._time_valido(dados.get("time"))
        if time == j.time:
            return []
        j.time = time
        return self._estados(agora)

    def _time(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Locks a team; `time: None` unlocks it (also from the kit step, back to the grid)."""
        self._na_selecao()
        j = self._jogadores[jogador]
        if dados.get("time") is None:
            j.escolheu = False
            j.idolos = []
            for k in self._jogadores:
                k.uniforme = None
                k.pronto = k.bot
            return self._estados(agora)
        if j.escolheu:
            raise ErroSala(409, "team already locked")
        j.time = self._time_valido(dados["time"])
        j.escolheu = True
        if self._etapa() == "uniforme":
            self._vestir()
        return self._estados(agora)

    def _uniforme(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """A player's kit; `do_bot`: the bot's, picked by who plays against it."""
        self._na_selecao("uniforme")
        if self._jogadores[jogador].pronto:
            raise ErroSala(409, "already ready")
        if dados.get("do_bot"):
            jogador = 1 - jogador
            if not self._jogadores[jogador].bot:
                raise ErroSala(409, "the other is not a bot")
        j = self._jogadores[jogador]
        uniforme = dados.get("uniforme")
        if not e_do_clube(j.time, uniforme):  # whose it is, the hub knows (`colecao`)
            raise ErroSala(422, "unknown kit")
        if uniforme == self._bloqueado(jogador):
            raise ErroSala(409, "the other wears that kit")
        if uniforme == j.uniforme:
            return []
        j.uniforme = uniforme
        return self._estados(agora)

    def _idolos(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """The idols who take this player's turns, in order."""
        self._na_selecao("uniforme")
        if self._jogadores[jogador].pronto:
            raise ErroSala(409, "already ready")
        self.escalar(jogador, dados.get("ordem"))
        return self._estados(agora)

    def escalar(self, jogador: int, ordem: object) -> None:
        """Also the tournament's way in, whose rooms have no selection."""
        escalar(self._jogadores[jogador], ordem)

    def _pronto(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._na_selecao("uniforme")
        self._jogadores[jogador].pronto = True
        if all(j.pronto for j in self._jogadores):
            return self._comecar_partida(agora)
        return self._estados(agora)

    def _selecao_venceu(self, agora: datetime) -> list[Evento]:
        """Out of time: the team on the cursor, the kit on screen (not a W.O.)."""
        if self._etapa() == "time":
            for j in self._jogadores:
                j.escolheu = True
            self._vestir()
        return self._comecar_partida(agora)

    def _comecar_partida(self, agora: datetime) -> list[Evento]:
        for j in self._jogadores:
            j.pronto = True
        self.partida_desde = agora
        return self._apresentar(agora)

    def _apresentar(self, agora: datetime) -> list[Evento]:
        """The match's presentation (dev, 2026-12-02): APRESENTACAO, then the first turn."""
        if not APRESENTACAO:  # (none: straight to it)
            return self._comecar_jogada(agora)
        self._fase = "apresentacao"
        self._prazo = agora + (self.APRESENTACAO_CURTA or APRESENTACAO)
        return self._estados(agora)

    def _foto_selecao(self, jogador: int) -> dict:
        return {
            "etapa": self._etapa(),
            "lados": [
                {
                    "cursor": j.time,
                    "time": j.time if j.escolheu else None,
                    "uniforme": j.uniforme,
                    "peca": peca(j.uniforme),
                    "pronto": j.pronto,
                    "bot": j.bot,
                }
                for j in self._jogadores
            ],
            "bloqueado": self._bloqueado(jogador),
        }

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
            "interrompida": self.interrompida,
        }

    def sumula(self) -> dict | None:
        """The current match's súmula once it is over; else None."""
        return self._sumula() if self._fase == "fim" else None

    def foto(self, jogador: int, agora: datetime) -> dict:
        if espectador(jogador):
            return self._foto_espectador(self._espectadores[jogador], agora)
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
        selecao = self._fase == "selecao"
        papel = None if selecao else self._papel(jogador)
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
            "selecao": self._foto_selecao(jogador) if selecao else None,
            "revanche": {
                "voce": self._jogadores[jogador].revanche,
                "outro": len(self._jogadores) > 1
                and (self._jogadores[outro].revanche or self._jogadores[outro].bot),
            },
            "sumula": f"{self.id}-{self._partida}" if self._fase == "fim" else None,
            "publica": self.publica,
            "espectadores": [
                {"id": e.id, "apelido": e.apelido, "pendente": e.pendente}
                for e in self._espectadores.values()
            ],
            # only the host: who asked to join
            "pedido": (
                {
                    "apelido": p.apelido,
                    "time": p.time,
                    "time_nome": TIMES[p.time] if p.time else None,
                }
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
                    "uniforme": j.uniforme,
                    "idolos": j.idolos,
                    "presente": j.bot or j.conexoes > 0,
                    "saiu": not j.bot and j.token not in self._tokens,
                }
                for j in self._jogadores
            ],
        }

    def _foto_espectador(self, e: _Espectador, agora: datetime) -> dict:
        """The stands' view: the room as everyone sees it, nothing secret (no one's choice)."""
        if e.pendente:
            return {
                "seq": self._seq,
                "voce": None,
                "espectador": True,
                "fase": "espectador_pedido",
                "agora": agora.isoformat(),
                "publica": self.publica,
            }
        return self.projecao(agora)

    def projecao(self, agora: datetime) -> dict:
        """The room as the stands see it (also the tournament's, for who watches a match)."""
        foto = self.foto(0, agora)  # player 0 always exists; its own part is wiped below
        return {
            **foto,
            "voce": None,
            "espectador": True,
            "papel": None,
            "escolha": None,
            "travou": {"voce": False, "outro": False},
            "revanche": {"voce": False, "outro": False},
            "pedido": None,
            "selecao": {**foto["selecao"], "bloqueado": None} if foto["selecao"] else None,
            # each player's role in the turn (the scene puts each man in his place)
            "papeis": [self._papel(j.id) for j in self._jogadores],
        }

    def _estados(self, agora: datetime) -> list[Evento]:
        """One `estado` per player still in the room (each sees their own view), one seq."""
        self._seq += 1
        quem = [j.id for j in self._jogadores if not j.bot and j.token in self._tokens]
        if self._pedido is not None:
            quem.append(PEDIDO)
        quem += list(self._espectadores)
        return [Evento("estado", self.foto(j, agora), para=j) for j in quem]

    def _evento(self, tipo: str, dados: dict) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq})
