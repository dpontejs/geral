"""A Figurinha room: up to eight players (or one and three bots), pure, clock injected.

Phases: `espera` (the host starts it with two or more), then rounds of `loja` (everyone shops at
once, 60 s) and `partida` (the round's matches, shown for 30 s), until one is left or the eighth
round (`fim`, with the súmula; a rematch starts once everyone still here asked for it). Who leaves
or drops keeps playing with the team left on the pitch (no W.O.). The ghosts (teams stored from
real rooms) come in through `buscar_fantasma` and `guardar_fantasma`, which the hub wires to
SQLite. Every method receives `agora` and returns the events the hub delivers (`geral.web.salas`);
each player sees only their own table.
"""

import logging
import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from random import Random
from typing import Literal

from geral.games.figurinha import mesa as m
from geral.games.figurinha.bot import jogar_loja
from geral.games.figurinha.forca import BASE_DO_CLUBE
from geral.games.figurinha.forca_do_time import setores
from geral.games.figurinha.mesa import Escalado, JogadaInvalida, Mesa, nova_mesa
from geral.games.figurinha.modelos import Baralho
from geral.games.figurinha.partida import simular
from geral.games.figurinha.torneio import RODADAS, VIDAS, Jogo, aplicar, campeao, parear
from geral.games.prancheta.filtro import tem_palavrao
from geral.games.sala_de_dois import validar_apelido
from geral.games.salas import CHAT_INTERVALO, ErroSala, Evento, texto_do_chat
from geral.games.uniformes import e_do_clube

logger = logging.getLogger(__name__)

MAX_JOGADORES = 8
MAX_ENTRADAS = 2 * MAX_JOGADORES  # seats ever taken while waiting (who leaves keeps the id)
PRAZO_LOJA = timedelta(seconds=60)  # it closes early when everyone is ready
PRAZO_PARTIDA = timedelta(seconds=30)  # the round's matches on screen
AUSENCIA = timedelta(seconds=10)  # no page open for this long: gone (a reload is shorter)
ESPERA_FIM = timedelta(minutes=10)  # a finished room waits this long for the rematch
INTERVALO_ACAO = timedelta(seconds=0.2)
BOTS_SOZINHO = 3
POR_COBRANCA = timedelta(seconds=3.2)  # each kick of a shootout on screen
POR_LANCE = timedelta(seconds=6.5)  # a goal past the 4 lances PRAZO_PARTIDA holds
LANCES_NO_PRAZO = 4  # figurinha-ui.js MAX_LANCES


def prazo_da_partida(resultados: list[dict]) -> timedelta:
    """The round's results stay on screen longer for a match with more than 4 goals (every goal
    is shown) or a shootout; each match plays on its own screen, so the longest decides."""

    def extra(r: dict) -> timedelta:
        gols = sum(lance["tipo"] == "gol" for lance in r["lances"])
        return POR_LANCE * max(0, gols - LANCES_NO_PRAZO) + POR_COBRANCA * len(r["cobrancas"] or [])

    return PRAZO_PARTIDA + max((extra(r) for r in resultados), default=timedelta())


NOMES_BOT = ("Bot Zezé", "Bot Tião", "Bot Lelé")

type Nivel = Literal["facil", "dificil"]
type Fase = Literal["espera", "loja", "partida", "fim"]


@dataclass
class _Jogador:
    id: int
    apelido: str
    token: str | None  # bots have none
    nivel: Nivel | None  # a bot's level
    camisa: str = ""  # the club whose kit this player's whole team wears on the 3D pitch
    uniforme: str = "casa"  # which of its kits (games/uniformes.py)
    mesa: Mesa = field(default_factory=nova_mesa)
    vidas: int = VIDAS
    vidas_antes: int = VIDAS  # before this round's results: the page shows these until the end
    visto: int = 0  # the last round whose match this person saw to the end
    caiu: int = 0  # the round they were eliminated in
    saldo: int = 0
    pronto: bool = False
    topou: bool = False  # asked for the rematch, at the end
    vitorias: int = 0  # games won in this room, over the rematches
    conexoes: int = 0
    desde: datetime | None = None
    ultima_acao: datetime | None = None
    ultimo_chat: datetime | None = None

    @property
    def bot(self) -> bool:
        return self.nivel is not None


class Sala:
    def __init__(
        self,
        id: str,
        bot: Nivel | None,
        agora: datetime,
        rng: random.Random,
        baralho: Baralho,
        buscar_fantasma: Callable[[int], list[Escalado] | None],
        guardar_fantasma: Callable[[int, list[Escalado | None]], None],
    ) -> None:
        if bot not in (None, "facil", "dificil"):
            raise ErroSala(422, "unknown bot level")
        self.id = id
        self.criada_em = agora
        self.partida_desde = agora
        self.encerrada = False
        self.interrompida = False  # closed by the server mid-match: its súmula pays no one
        self.publica = False
        self.aprova_entrada = False  # a private room's link lets in whoever has it
        self._nivel = bot
        self._rng = rng
        self._baralho = baralho
        self._buscar = buscar_fantasma
        self._guardar = guardar_fantasma
        self._jogadores: list[_Jogador] = []
        self._tokens: dict[str, int] = {}
        self._fase: Fase = "espera"
        self._prazo: datetime | None = None
        self._seq = 0
        self._partida = 1
        self._semente = str(rng.getrandbits(64))
        self._rodada = 0
        self._anterior: dict[int, int] = {}
        self._resultados: list[dict] = []
        self._aberto: datetime | None = None  # when the round's results opened (lances start)
        self._rodadas: list[list[dict]] = []  # every round's results, for the súmula
        self._campeao: int | None = None
        self._anfitriao = 0  # who starts and asks for the rematch: passes on when they leave

    # --- entrada e identidade ---

    def entrar(
        self, apelido: str, agora: datetime, time: str | None = None
    ) -> tuple[int, str, list[Evento]]:
        if self.encerrada or self._fase != "espera":
            raise ErroSala(409, "the game already started")
        if self.cheia():
            raise ErroSala(409, "room is full")
        if time is not None and time not in BASE_DO_CLUBE:
            raise ErroSala(422, "unknown club")
        apelido = validar_apelido(apelido, [j.apelido for j in self._jogadores])
        token = secrets.token_urlsafe(16)
        camisa = time or self._camisa()  # picked (as in the Garrincha), or drawn
        jogador = _Jogador(len(self._jogadores), apelido, token, None, camisa, desde=agora)
        self._jogadores.append(jogador)
        self._tokens[token] = jogador.id
        if self._nivel is not None:  # alone: three bots, and the first shop at once
            for nome in NOMES_BOT[:BOTS_SOZINHO]:
                camisa = self._camisa()
                self._jogadores.append(
                    _Jogador(len(self._jogadores), nome, None, self._nivel, camisa)
                )
            return jogador.id, token, self._nova_loja(agora)
        return jogador.id, token, self._estados(agora)

    def _camisa(self, evitar: str = "") -> str:
        """A club's kit for a new seat (dev, 2026-12-04: one kit per team): a club nobody wears
        yet, drawn; all taken, any club but `evitar`."""
        usadas = {j.camisa for j in self._jogadores} | {evitar}
        livres = [c for c in BASE_DO_CLUBE if c not in usadas] or [
            c for c in BASE_DO_CLUBE if c != evitar
        ]
        return self._rng.choice(livres)

    def pedir(
        self, apelido: str, agora: datetime, time: str | None = None
    ) -> tuple[int, str, list[Evento]]:
        """A private room's link lets in whoever has it (dev, 2026-12-03): no approval."""
        return self.entrar(apelido, agora, time)

    def assistir(self, apelido: str, agora: datetime) -> tuple[int, str, list[Evento]]:
        """The stands (docs/features/espectador.md) are not in the Figurinha yet."""
        raise ErroSala(409, "no spectators in this game yet")

    def na_lista(self) -> dict | None:
        if not self.publica or self.encerrada or self._fase != "espera" or self.cheia():
            return None
        return {
            "anfitriao": self._jogadores[self._anfitriao].apelido,
            "time": None,
            "jogadores": len(self._tokens),
        }

    def jogador(self, token: str) -> int:
        if token not in self._tokens:
            raise ErroSala(403, "invalid token")
        return self._tokens[token]

    def cheia(self) -> bool:
        if self._nivel is not None:
            return bool(self._jogadores)
        return len(self._tokens) >= MAX_JOGADORES or len(self._jogadores) >= MAX_ENTRADAS

    def esta(self, jogador: int) -> bool:
        return jogador in self._tokens.values()

    # --- ações ---

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]:
        if not self.esta(jogador):
            raise ErroSala(403, "player is not in the room")
        if self.encerrada:
            raise ErroSala(409, "room is over")
        j = self._jogadores[jogador]
        if acao.get("tipo") == "chat":
            return self._chat(j, acao, agora)
        tratar = {
            "comecar": self._comecar,
            "comprar": self._comprar,
            "vender": self._vender,
            "mover": self._mover,
            "trocar_loja": self._trocar,
            "pronto": self._pronto,
            "cancelar_pronto": self._cancelar_pronto,
            "uniforme": self._uniforme,
            "visto": self._visto,
            "revanche": self._revanche,
            "sair": self._sair,
        }.get(acao.get("tipo"))
        if tratar is None:
            raise ErroSala(422, "unknown action")
        if j.ultima_acao is not None and agora - j.ultima_acao < INTERVALO_ACAO:
            raise ErroSala(429, "too many actions")
        eventos = tratar(j, acao, agora)
        j.ultima_acao = agora
        return eventos

    def _uniforme(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """The kit the whole team wears, from the next match on."""
        if not e_do_clube(j.camisa, acao.get("uniforme")):
            raise ErroSala(422, "unknown kit")
        j.uniforme = acao["uniforme"]
        return self._estados(agora)

    def _kits(self, a: int, b: int | None) -> list[list[str]]:
        """[club, kit] of a match's two sides; the visitor changes when both would wear the same.
        `b` None: the ghost, in a drawn club's first kit."""
        casa = [self._jogadores[a].camisa, self._jogadores[a].uniforme]
        if b is None:
            return [casa, [self._camisa(evitar=casa[0]), "casa"]]
        fora = [self._jogadores[b].camisa, self._jogadores[b].uniforme]
        if fora == casa:
            fora[1] = "casa" if fora[1] == "fora" else "fora"
        return [casa, fora]

    def _chat(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        texto = texto_do_chat(acao.get("texto"))
        if texto is None:
            raise ErroSala(422, "message must have 1 to 200 characters")
        if j.ultimo_chat and agora - j.ultimo_chat < CHAT_INTERVALO:
            raise ErroSala(429, "talking too fast")
        j.ultimo_chat = agora
        evento = self._evento("chat", {"jogador": j.id, "apelido": j.apelido, "texto": texto})
        if tem_palavrao(texto):  # only who sent it sees it
            evento.para = j.id
        return [evento]

    def _comecar(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        if j.id != self._anfitriao or self._fase != "espera":
            raise ErroSala(409, "only the host starts, while waiting")
        aqui = [
            k for k in self._jogadores if k.token in self._tokens and not self._ausente(k, agora)
        ]
        if len(aqui) < 2:
            raise ErroSala(409, "waiting for a second player")
        for k in self._jogadores:  # who left (or closed the tab) while waiting is not in the game
            if k.token in self._tokens and self._ausente(k, agora):
                del self._tokens[k.token]
            if k.token not in self._tokens:
                k.vidas = 0
        return self._nova_loja(agora)

    def _na_loja(self, j: _Jogador) -> None:
        if self._fase != "loja":
            raise ErroSala(409, f"not the time for this ({self._fase})")
        if j.vidas <= 0:
            raise ErroSala(409, "eliminated")

    def _mudar(self, j: _Jogador, agora: datetime, fazer: Callable[[Mesa], Mesa]) -> list[Evento]:
        self._na_loja(j)
        try:
            j.mesa = fazer(j.mesa)
        except JogadaInvalida as erro:
            raise ErroSala(409, str(erro)) from erro
        return [self._estado(j.id, agora)]

    def _comprar(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        i = acao.get("i")
        if not isinstance(i, int) or isinstance(i, bool):
            raise ErroSala(422, "i must be a number")
        vaga = None if acao.get("vaga") is None else _vaga(acao.get("vaga"))
        return self._mudar(j, agora, lambda mesa: m.comprar(mesa, i, self._baralho, vaga))

    def _vender(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        vaga = _vaga(acao.get("vaga"))
        return self._mudar(j, agora, lambda mesa: m.vender(mesa, vaga, self._baralho))

    def _mover(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        de, para = _vaga(acao.get("de")), _vaga(acao.get("para"))
        return self._mudar(j, agora, lambda mesa: m.mover(mesa, de, para))

    def _trocar(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        return self._mudar(
            j,
            agora,
            lambda mesa: m.trocar_loja(mesa, self._baralho, self._semente, self._rodada, j.id),
        )

    def _pronto(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        self._na_loja(j)
        j.pronto = True
        if self._todos_prontos(agora):
            return self._resolver(agora)
        return self._estados(agora)

    def _cancelar_pronto(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        self._na_loja(j)
        j.pronto = False
        return self._estados(agora)

    def _visto(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """The page saw its match to the end: the next shop opens once everyone did (no fixed
        wait, dev 2026-12-07); the deadline stays as the limit for a page that never says so."""
        rodada = acao.get("rodada")
        if not isinstance(rodada, int) or isinstance(rodada, bool):
            raise ErroSala(422, "rodada must be a number")
        if self._fase != "partida" or rodada != self._rodada:
            return []  # late or early: nothing to do
        j.visto = rodada
        if self._todos_viram(agora):
            return self._depois_da_partida(agora)
        return self._estados(agora)  # the others may now show this match's result

    def _viu(self, j: _Jogador, agora: datetime) -> bool:
        """Nobody to wait for: saw this round's match, or a bot, gone, or out before the round."""
        return (
            j.visto == self._rodada
            or j.bot
            or j.vidas_antes <= 0
            or j.token not in self._tokens
            or self._ausente(j, agora)
        )

    def _todos_viram(self, agora: datetime) -> bool:
        return all(self._viu(j, agora) for j in self._jogadores)

    def _revanche(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """Each one asks for it; it starts once everyone still here did (dev, 2026-12-09)."""
        if self._fase != "fim":
            raise ErroSala(409, "a rematch is asked for at the end")
        if len(self._para_revanche(agora)) < 2:
            raise ErroSala(409, "waiting for a second player")
        j.topou = True
        return self._recomecar(agora) if self._todos_toparam(agora) else self._estados(agora)

    def _para_revanche(self, agora: datetime) -> list[_Jogador]:
        return [
            j
            for j in self._jogadores
            if j.bot or (j.token in self._tokens and not self._ausente(j, agora))
        ]

    def _todos_toparam(self, agora: datetime) -> bool:
        aqui = self._para_revanche(agora)
        gente = [j for j in aqui if not j.bot]
        return len(aqui) >= 2 and bool(gente) and all(j.topou for j in gente)

    def _recomecar(self, agora: datetime) -> list[Evento]:
        self._partida += 1
        self.partida_desde = agora
        self._semente = str(self._rng.getrandbits(64))
        self._rodada = 0
        self._anterior = {}
        self._rodadas = []
        self._resultados = []
        self._campeao = None
        for k in self._jogadores:
            k.mesa = nova_mesa()
            k.saldo = 0
            k.caiu = 0
            k.visto = 0  # the new game's round 1 is not the old one's
            # who left stays out, and who closed the tab without asking for it only watches
            k.vidas = VIDAS if k.bot or (k.topou and k.token in self._tokens) else 0
        return self._nova_loja(agora)

    def _sair(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """Leaves for good; the team keeps playing until eliminated (no W.O.)."""
        assert j.token is not None
        del self._tokens[j.token]
        if j.id == self._anfitriao and self._tokens:
            self._anfitriao = min(self._tokens.values())
        if not self._tokens:  # no human left: nobody to play for
            eventos = self._fim(agora) if self._fase in ("loja", "partida") else []
            self.encerrada = True
            self._prazo = None
            return eventos
        if self._fase == "loja" and self._todos_prontos(agora):
            return self._resolver(agora)
        return self._estados(agora)

    # --- rodadas ---

    def _vivos(self) -> list[_Jogador]:
        return [j for j in self._jogadores if j.vidas > 0]

    def _ausente(self, j: _Jogador, agora: datetime) -> bool:
        """A person with no page open for AUSENCIA: the room goes on without waiting for them."""
        return not j.bot and j.conexoes == 0 and j.desde is not None and agora - j.desde >= AUSENCIA

    def _saiu(self, j: _Jogador, agora: datetime) -> bool:
        return not j.bot and (j.token not in self._tokens or self._ausente(j, agora))

    def _todos_prontos(self, agora: datetime) -> bool:
        return all(
            j.pronto or j.token not in self._tokens or self._ausente(j, agora)
            for j in self._vivos()
            if not j.bot
        )

    def _passar_a_vez(self, agora: datetime) -> bool:
        """The host closed the tab: the first one still here starts the game."""
        host = self._jogadores[self._anfitriao]
        if host.token in self._tokens and not self._ausente(host, agora):
            return False
        presentes = [
            i for i in sorted(self._tokens.values()) if not self._ausente(self._jogadores[i], agora)
        ]
        if not presentes or presentes[0] == self._anfitriao:
            return False
        self._anfitriao = presentes[0]
        return True

    def _nova_loja(self, agora: datetime) -> list[Evento]:
        self._rodada += 1
        self._fase = "loja"
        self._prazo = agora + PRAZO_LOJA
        for j in self._jogadores:
            j.pronto = j.vidas <= 0 or j.bot
            if j.vidas <= 0:
                continue
            j.mesa = m.nova_rodada(j.mesa, self._baralho, self._semente, self._rodada, j.id)
            if j.nivel is not None:
                rng = Random(f"{self._semente}:{self._rodada}:{j.id}")
                j.mesa = jogar_loja(
                    j.mesa, self._baralho, j.nivel, rng, self._semente, self._rodada, j.id
                )
        if self._todos_prontos(agora):  # everyone in the room is out: the round plays itself
            return self._resolver(agora)
        return self._estados(agora)

    def _fantasma(self) -> list[Escalado | None]:
        """A stored team of this round, or a hard bot that shopped every round until now."""
        try:
            guardado = self._buscar(self._rodada)
        except Exception:  # the store failing must not stop the round: a bot plays
            logger.exception("Figurinha %s: reading a ghost failed", self.id)
            guardado = None
        if guardado:
            return (list(guardado) + [None] * m.TIME)[: m.TIME]
        mesa = nova_mesa()
        for rodada in range(1, self._rodada + 1):
            mesa = m.nova_rodada(mesa, self._baralho, f"{self._semente}:f", rodada, 0)
            rng = Random(f"{self._semente}:f:{rodada}")
            mesa = jogar_loja(mesa, self._baralho, "dificil", rng, f"{self._semente}:f", rodada, 0)
        return mesa.time

    def _resolver(self, agora: datetime) -> list[Evento]:
        rng = Random(f"{self._semente}:{self._rodada}")
        vivos = [j.id for j in self._vivos()]
        jogos: list[Jogo] = parear(vivos, self._anterior, rng)
        partidas, resultados = [], []
        for a, b in jogos:
            times = [
                self._jogadores[a].mesa.time,
                self._fantasma() if b is None else self._jogadores[b].mesa.time,
            ]
            partida = simular(
                times[0], times[1], self._baralho, Random(f"{self._semente}:{self._rodada}:{a}:{b}")
            )
            partidas.append(partida)
            gols = partida.placar[0] - partida.placar[1]
            self._jogadores[a].saldo += gols
            if b is not None:
                self._jogadores[b].saldo -= gols
            resultados.append(
                {
                    "a": a,
                    "b": b,
                    "fantasma": b is None,
                    "camisas": self._kits(a, b),
                    "times": [[e.model_dump() if e else None for e in t] for t in times],
                    "setores": [
                        self._setores(times[0], times[1]),
                        self._setores(times[1], times[0]),
                    ],
                    **partida.model_dump(),
                }
            )
        for j in self._jogadores:
            j.vidas_antes = j.vidas
        for j, vidas in zip(
            self._jogadores,
            aplicar([j.vidas for j in self._jogadores], jogos, partidas),
            strict=True,
        ):
            if j.vidas > 0 and vidas == 0:
                j.caiu = self._rodada
            j.vidas = vidas
        self._anterior = {a: b for a, b in jogos if b is not None} | {
            b: a for a, b in jogos if b is not None
        }
        for j in self._jogadores:  # who left keeps a frozen team: not a ghost again
            if j.token in self._tokens and j.id in vivos and any(j.mesa.time):
                try:
                    self._guardar(self._rodada, list(j.mesa.time))
                except Exception:  # losing a ghost is fine; the round goes on
                    logger.exception("Figurinha %s: storing a ghost failed", self.id)
        self._resultados = resultados
        self._rodadas.append(resultados)
        self._fase = "partida"
        self._aberto = agora
        self._prazo = agora + prazo_da_partida(resultados)
        return self._estados(agora)

    def _fim(self, agora: datetime) -> list[Evento]:
        self._fase = "fim"
        self._prazo = agora + ESPERA_FIM
        for j in self._jogadores:
            j.topou = False
        return [*self._estados(agora), self._evento("fim", {"sumula": self._sumula(agora)})]

    # --- relógio e conexão ---

    def conectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if 0 <= jogador < len(self._jogadores):
            self._jogadores[jogador].conexoes += 1
        return []

    def desconectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if 0 <= jogador < len(self._jogadores):
            j = self._jogadores[jogador]
            j.conexoes = max(0, j.conexoes - 1)
            if j.conexoes == 0:
                j.desde = agora
        return []

    def avancar(self, agora: datetime) -> list[Evento]:
        if self.encerrada:
            return []
        if self._fase == "espera" and self._passar_a_vez(agora):
            return self._estados(agora)
        if self._fase == "fim" and self._todos_toparam(agora):
            return self._recomecar(agora)  # the ones it was waiting for left
        if self._fase == "loja" and self._todos_prontos(agora):
            return self._resolver(agora)  # the ones still here are ready; the rest closed the tab
        if self._prazo is None or agora < self._prazo:
            return []
        if self._fase == "loja":
            return self._resolver(agora)
        if self._fase == "partida":
            return self._depois_da_partida(agora)
        if self._fase == "fim":
            self.encerrada = True
            self._prazo = None
        return []

    def _depois_da_partida(self, agora: datetime) -> list[Evento]:
        # against bots, the game is over once no person is still in it
        sem_gente = not any(not j.bot and j.vidas > 0 for j in self._jogadores)
        vencedor = campeao(
            [j.vidas for j in self._jogadores],
            RODADAS if sem_gente else self._rodada,
            [j.saldo for j in self._jogadores],
        )
        if vencedor is not None:
            self._campeao = vencedor
            self._jogadores[vencedor].vitorias += 1
            return self._fim(agora)
        return self._nova_loja(agora)

    def encerrar(self, agora: datetime) -> list[Evento]:
        """The hub's cleanup: a game in progress keeps its súmula as it stands."""
        if self.encerrada:
            return []
        self.interrompida = True
        eventos = self._fim(agora) if self._fase in ("loja", "partida") else []
        self.encerrada = True
        self._prazo = None
        return eventos

    # --- leitura ---

    def _colocacao(self) -> list[int]:
        ordem = sorted(
            self._jogadores,
            key=lambda j: (j.id != self._campeao, -j.vidas, -j.caiu, -j.saldo, j.id),
        )
        lugar = {j.id: n + 1 for n, j in enumerate(ordem)}
        return [lugar[j.id] for j in self._jogadores]

    def _sumula(self, agora: datetime) -> dict:
        colocacao = self._colocacao()
        return {
            "id": f"{self.id}-{self._partida}",
            "sala": self.id,
            "partida": self._partida,
            "rodadas": [
                [
                    {k: r[k] for k in ("a", "b", "fantasma", "placar", "penaltis", "vencedor")}
                    for r in rodada
                ]
                for rodada in self._rodadas
            ],
            "jogadores": [
                {
                    "apelido": j.apelido,
                    "bot": j.bot,
                    "vidas": j.vidas,
                    "vidas_antes": j.vidas if self._fase != "partida" else j.vidas_antes,
                    "saldo": j.saldo,
                    "colocacao": colocacao[j.id],
                    "saiu": self._saiu(j, agora),  # gets no ingressos, even if the team won
                }
                for j in self._jogadores
            ],
            "campeao": self._campeao,
            "interrompida": self.interrompida,
        }

    def _cartas(self, ids: set[str]) -> dict:
        return {
            c.id: c.model_dump() | {"preco": m.preco(c)}
            for c in self._baralho.cartas
            if c.id in ids
        }

    def _setores(self, time: list[Escalado | None], adversario: list[Escalado | None]) -> dict:
        return setores(time, adversario, self._baralho).model_dump(exclude={"ativas"})

    def foto(self, jogador: int, agora: datetime) -> dict:
        eu = self._jogadores[jogador]
        ids = {c for c in eu.mesa.loja if c} | {e.carta for e in eu.mesa.time + eu.mesa.banco if e}
        for r in self._resultados:
            ids |= {e["carta"] for t in r["times"] for e in t if e}
        colocacao = self._colocacao()
        campeao = None
        if self._fase == "fim" and self._campeao is not None:
            campeao = self._jogadores[self._campeao].mesa.time
            ids |= {e.carta for e in campeao if e}
        return {
            "seq": self._seq,
            "voce": jogador,
            "fase": self._fase,
            "partida": self._partida,
            "rodada": self._rodada,
            "prazo": self._prazo.isoformat() if self._prazo else None,
            "aberto": self._aberto.isoformat()
            if self._fase == "partida" and self._aberto
            else None,
            "agora": agora.isoformat(),
            "publica": self.publica,
            "anfitriao": self._anfitriao,
            "jogadores": [
                {
                    "apelido": j.apelido,
                    "bot": j.bot,
                    "vidas": j.vidas,
                    "vidas_antes": j.vidas if self._fase != "partida" else j.vidas_antes,
                    "saldo": j.saldo,
                    "pronto": j.pronto,
                    "viu": self._viu(j, agora),
                    "topou": j.topou,
                    "vitorias": j.vitorias,
                    "colocacao": colocacao[j.id],
                    "camisa": j.camisa,
                    "uniforme": j.uniforme,
                    "presente": j.bot or j.conexoes > 0,
                    "saiu": self._saiu(j, agora),
                }
                for j in self._jogadores
            ],
            "mesa": eu.mesa.model_dump(),
            "setores": self._setores(eu.mesa.time, [None] * m.TIME),
            "cartas": self._cartas(ids),
            # who is out spends the shop looking at the last round, not at a dead table
            "resultados": self._resultados
            if self._fase in ("partida", "fim") or eu.vidas <= 0
            else [],
            "campeao": self._campeao,
            "time_campeao": [e.model_dump() if e else None for e in campeao] if campeao else None,
            "sumula": f"{self.id}-{self._partida}" if self._fase == "fim" else None,
        }

    def _estado(self, jogador: int, agora: datetime) -> Evento:
        self._seq += 1
        return Evento("estado", self.foto(jogador, agora), para=jogador)

    def _estados(self, agora: datetime) -> list[Evento]:
        """One `estado` per human still in the room, each with their own table, one seq."""
        self._seq += 1
        return [
            Evento("estado", self.foto(j, agora), para=j) for j in sorted(self._tokens.values())
        ]

    def _evento(self, tipo: str, dados: dict) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq})


def _vaga(cru: object) -> m.Vaga:
    if (
        not isinstance(cru, list | tuple)
        or len(cru) != 2
        or cru[0] not in ("time", "banco")
        or not isinstance(cru[1], int)
        or isinstance(cru[1], bool)
    ):
        raise ErroSala(422, 'a slot is ["time" | "banco", n]')
    return (cru[0], cru[1])
