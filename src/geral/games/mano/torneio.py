"""A Mano a Mano tournament: a knockout of 3 to 16 people in one room, pure, clock injected.

The owner (the oldest one still in) starts it; the empty places become medium bots up to 4, 8 or
16, drawn so that no bot meets another in the first round. Each match is a Mano room (`Sala`,
penalties) with id `{torneio}-{fase}{n}`; a phase's matches run at once and the next phase starts
10 s after its last one ends. A bots' match is simulated at once. The tournament maps each match's
players (0/1) to its own ids, delivers a match's events only to its two, numbers every event with
its own `seq` and adds `chave` (the bracket, for everyone) whenever a score or the phase changes.
It follows the hub's `SalaDeJogo` (`geral.web.salas`), so the hub runs it as any room.
The game is a `Jogo` (its room, its bots' match, its súmula's score line): the Mano's by default,
the Garrincha's in `geral.games.garrincha.torneio`.
"""

import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from geral.games.mano import bot
from geral.games.mano.disputa import SERIE, Disputa
from geral.games.mano.regras import resolver
from geral.games.mano.sala import Sala
from geral.games.mano.times import ESCUDOS, TIMES
from geral.games.prancheta.tipos import normalizar
from geral.games.sala_de_dois import (
    AUSENCIA,
    ESPERA_FIM,
    INTERVALO_ACAO,
    SalaDeDois,
    _Jogador,
    chat,
    escalar,
    validar_apelido,
)
from geral.games.salas import ErroSala, Evento

MINIMO, MAXIMO = 3, 16  # people in a tournament
PROXIMA_FASE = timedelta(seconds=10)  # from a phase's last match to the next phase
NIVEL_BOT = "medio"
FASES = {16: "oitavas", 8: "quartas", 4: "semi", 2: "final"}  # by players in the phase
NINGUEM = -1  # an event no connection gets: a bots' match súmula, only for the hub to keep


def tamanho_da_chave(pessoas: int) -> int:
    """The bracket's size: the smallest of 4, 8 and 16 that fits everyone."""
    if not MINIMO <= pessoas <= MAXIMO:
        raise ValueError(f"a tournament takes {MINIMO} to {MAXIMO} people")
    return next(t for t in (4, 8, 16) if pessoas <= t)


def sortear(pessoas: list[int], rng: random.Random) -> list[tuple[int | None, int | None]]:
    """The first round's matches; None is a bot, never (None, None).

    The first ones drawn face the bots, the rest pair up: with `n` people and a bracket of `T`,
    `n > T/2`, so there are fewer bots than people."""
    bots = tamanho_da_chave(len(pessoas)) - len(pessoas)
    ordem = list(pessoas)
    rng.shuffle(ordem)
    resto = ordem[bots:]
    confrontos: list[tuple[int | None, int | None]] = [(p, None) for p in ordem[:bots]]
    confrontos += list(zip(resto[::2], resto[1::2], strict=True))
    rng.shuffle(confrontos)
    return confrontos


@dataclass(frozen=True)
class Jogo:
    """What the tournament needs from its game."""

    # a match's room: (id, the bot's level or None, agora, rng, the bot's nickname, its team)
    sala: Callable[[str, str | None, datetime, random.Random, str | None, str | None], SalaDeDois]
    # two medium bots' match at once: its Disputa (player 0 is the first side) and the súmula's
    # game part, as the room's `_sumula_jogo`
    simular: Callable[[random.Random], tuple[Disputa, dict]]
    # a finished match's goals by the room's player, in order, from its súmula
    serie: Callable[[dict], list[list[bool]]]


def _sala_mano(id, nivel, agora, rng, apelido_bot, time_bot) -> Sala:
    return Sala(id, "penaltis", nivel, agora, rng, apelido_bot=apelido_bot, time_bot=time_bot)


def _simular_mano(rng: random.Random) -> tuple[Disputa, dict]:
    """Two medium bots' shootout: the same rules, no scene."""
    disputa, lances = Disputa(), []
    while not disputa.acabou():
        chute = bot.chutar(NIVEL_BOT, [], rng, barreira=None)
        lance = resolver(chute, bot.defender(NIVEL_BOT, [], rng), rng)
        disputa.registrar(lance.resultado == "gol")
        lances.append(lance)
    cobrancas = [
        {"batedor": quem, "resultado": lance.resultado, "onde": list(lance.onde)}
        for (quem, _), lance in zip(disputa.cobrancas, lances, strict=True)
    ]
    return disputa, {"modo": "penaltis", "cobrancas": cobrancas}


def _serie_mano(sumula: dict) -> list[list[bool]]:
    return [
        [k["resultado"] == "gol" for k in sumula["cobrancas"] if k["batedor"] == i] for i in (0, 1)
    ]


MANO = Jogo(_sala_mano, _simular_mano, _serie_mano)


@dataclass
class _Confronto:
    id: str  # {torneio}-{o|q|s|f}{n}
    fase: str
    lados: tuple[int, int]  # the tournament's ids of its two sides (a, b), bots too
    sala: SalaDeDois | None = None  # None: two bots, simulated at once
    ids: list[int] = field(default_factory=list)  # the room's players 0 and 1, as ours
    sumula: dict | None = None  # the bots' match súmula

    def resultado(self) -> dict | None:
        """Its súmula once over; else None."""
        return self.sumula if self.sala is None else self.sala.sumula()


class Torneio:
    def __init__(self, id: str, agora: datetime, rng: random.Random, jogo: Jogo = MANO) -> None:
        self.id = id
        self._regras = jogo
        self.criada_em = agora
        self.partida_desde = agora  # when it began (the súmulas' `criada_em`)
        self.encerrada = False
        self.publica = False  # listed among the open rooms; private: the owner approves
        self._rng = rng
        self._seq = 0
        self._jogadores: list[_Jogador] = []  # people by arrival (ids), then the bots
        self._tokens: dict[str, int] = {}  # whoever is still in, requests included
        self._pedidos: set[int] = set()  # waiting for the owner's answer
        self._fase = "inscricoes"
        self._confrontos: list[_Confronto] = []  # every phase's, in bracket order
        self._proxima_em: datetime | None = None
        self._fecha_em: datetime | None = None  # after the final, the room waits this long
        self._ultima_chave: dict | None = None
        # who watches which match from the stands (docs/features/espectador.md): their own
        # match over, or never in this phase; the final opens by itself
        self._assistindo: dict[int, str] = {}

    # --- quem está ---

    def _inscritos(self) -> list[_Jogador]:
        return [
            j
            for j in self._jogadores
            if not j.bot and j.token in self._tokens and j.id not in self._pedidos
        ]

    def _dono(self) -> int | None:
        """The oldest one still in."""
        return next((j.id for j in self._inscritos()), None)

    def jogador(self, token: str) -> int:
        if token not in self._tokens:
            raise ErroSala(403, "invalid token")
        return self._tokens[token]

    def esta(self, jogador: int) -> bool:
        return 0 <= jogador < len(self._jogadores) and (
            self._jogadores[jogador].token in self._tokens
        )

    def cheia(self) -> bool:
        vagas = MAXIMO - len(self._inscritos()) - len(self._pedidos)
        return self._fase != "inscricoes" or vagas <= 0

    def na_lista(self) -> dict | None:
        """The open rooms list's line: a public tournament still taking people."""
        dono = self._dono()
        if not self.publica or self.encerrada or self._fase != "inscricoes" or dono is None:
            return None
        inscritos = self._inscritos()
        return {
            "anfitriao": self._jogadores[dono].apelido,
            "time": TIMES[self._jogadores[dono].time],
            "tipo": "torneio",
            "inscritos": len(inscritos),
            "times": [j.time for j in inscritos],
            "escudos": [ESCUDOS[j.time] for j in inscritos],  # the 16-bit crests (times.GRADE)
        }

    # --- entrada ---

    def entrar(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        j = self._inscrever(apelido, agora, time)
        assert j.token is not None
        return j.id, j.token, self._depois(agora)

    def assistir(self, apelido: str, agora: datetime) -> tuple[int, str, list[Evento]]:
        """Watching a tournament from outside comes with docs/features/espectador.md's 4c."""
        raise ErroSala(409, "a tournament cannot be watched yet")

    def pedir(self, apelido: str, agora: datetime, time: str) -> tuple[int, str, list[Evento]]:
        """Asks a private tournament's owner to join: the token listens, acts on nothing."""
        dono = self._dono()
        if dono is None:
            raise ErroSala(409, "nobody to ask")
        j = self._inscrever(apelido, agora, time)
        assert j.token is not None
        self._pedidos.add(j.id)
        return j.id, j.token, [self._estado(dono, agora)]

    def _inscrever(self, apelido: str, agora: datetime, time: str) -> _Jogador:
        if self.encerrada or self._fase != "inscricoes":
            raise ErroSala(409, "the tournament has begun")
        if self.cheia():
            raise ErroSala(409, "the tournament is full")
        em_uso = [j.apelido for j in self._jogadores if j.token in self._tokens]
        apelido = validar_apelido(apelido, em_uso)
        if time not in TIMES:
            raise ErroSala(422, "unknown team")
        j = _Jogador(len(self._jogadores), apelido, secrets.token_urlsafe(16), time, False, agora)
        self._jogadores.append(j)
        self._tokens[j.token] = j.id  # type: ignore[index]
        return j

    # --- ações ---

    def agir(self, jogador: int, acao: dict, agora: datetime) -> list[Evento]:
        if not self.esta(jogador):
            raise ErroSala(403, "player is not in the tournament")
        if self.encerrada:
            raise ErroSala(409, "the tournament is over")
        if jogador in self._pedidos:
            raise ErroSala(409, "waiting for the owner")
        j = self._jogadores[jogador]
        if acao.get("tipo") == "chat":  # to the whole tournament, with its own limit
            return chat(j, acao, agora, self._evento)
        if j.ultima_acao is not None and agora - j.ultima_acao < INTERVALO_ACAO:
            raise ErroSala(429, "too many actions")
        proprias = {
            "comecar": self._comecar,
            "trocar_time": self._trocar_time,
            "idolos": self._idolos,
            "novo": self._novo,
            "sair": self._sair,
            "aceitar": self._aceitar,
            "recusar": self._recusar,
            "assistir": self._assistir,
        }
        tipo = acao.get("tipo")
        dados = {k: v for k, v in acao.items() if k != "tipo"}
        if tipo == "revanche":
            raise ErroSala(409, "no rematch in a tournament")
        if tipo in proprias:
            eventos = proprias[tipo](jogador, dados, agora)
        else:  # the game's own: to the match being played
            c = self._jogando(jogador)
            if c is None:
                raise ErroSala(409, "not playing now")
            assert c.sala is not None
            eventos = self._repassar(c, c.sala.agir(c.ids.index(jogador), acao, agora), agora)
        j.ultima_acao = agora
        return eventos + self._depois(agora)

    def _assistir(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """A match on, from the stands; `confronto: None` goes back to the bracket."""
        alvo = dados.get("confronto")
        if alvo is None:
            self._assistindo.pop(jogador, None)
            return [self._estado(jogador, agora)]
        if self._jogando(jogador) is not None:
            raise ErroSala(409, "playing now")
        c = next((c for c in self._atuais() if c.id == alvo), None)
        if c is None or c.sala is None or c.resultado() is not None:
            raise ErroSala(409, "no such match on")
        self._assistindo[jogador] = c.id
        return [self._estado(jogador, agora)]

    def _assistido(self, jogador: int) -> _Confronto | None:
        """The match this one watches, while not playing one of their own."""
        alvo = self._assistindo.get(jogador)
        if alvo is None or self._jogando(jogador) is not None:
            return None
        return next((c for c in self._atuais() if c.id == alvo and c.sala is not None), None)

    def _comecar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        if self._fase != "inscricoes":
            raise ErroSala(409, "the tournament has begun")
        if jogador != self._dono():
            raise ErroSala(403, "only the owner starts it")
        pessoas = [j.id for j in self._inscritos()]
        if len(pessoas) < MINIMO:
            raise ErroSala(409, f"a tournament needs {MINIMO} people")
        eventos = [e for p in sorted(self._pedidos) for e in self._dispensar(p)]
        em_uso = {normalizar(j.apelido) for j in self._inscritos()}
        bots, n = [], 0
        for _ in range(tamanho_da_chave(len(pessoas)) - len(pessoas)):
            n += 1
            while normalizar(f"Bot {n}") in em_uso:  # someone took the name: skip it
                n += 1
            time = self._rng.choice(list(TIMES))
            bots.append(_Jogador(len(self._jogadores), f"Bot {n}", None, time, False, agora))
            self._jogadores.append(bots[-1])
        vagas = iter(b.id for b in bots)
        lados = [
            (a if a is not None else next(vagas), b if b is not None else next(vagas))
            for a, b in sortear(pessoas, self._rng)
        ]
        self.partida_desde = agora
        return eventos + self._nova_fase(lados, agora)

    def _trocar_time(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        if self._fase != "inscricoes":
            raise ErroSala(409, "the tournament has begun")
        if dados.get("time") not in TIMES:
            raise ErroSala(422, "unknown team")
        j = self._jogadores[jogador]
        if j.time != dados["time"]:
            j.time, j.idolos = dados["time"], []
        return []

    def _idolos(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Who takes this one's turns, in order, from the next match on."""
        escalar(self._jogadores[jogador], dados.get("ordem"))
        return []

    def _novo(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """The owner made another tournament: everyone still here gets its id."""
        if self._fase != "fim":
            raise ErroSala(409, "the tournament is not over")
        if jogador != self._dono():
            raise ErroSala(403, "only the owner does this")
        if not isinstance(dados.get("id"), str) or not dados["id"]:
            raise ErroSala(422, "invalid id")
        return [self._evento("novo_torneio", {"id": dados["id"]})]

    def _sair(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """Leaves for good: in a match, W.O.; still in the bracket, W.O. in the next one."""
        eventos: list[Evento] = []
        if (c := self._jogando(jogador)) is not None:
            assert c.sala is not None
            sair = c.sala.agir(c.ids.index(jogador), {"tipo": "sair"}, agora)
            eventos = self._repassar(c, sair, agora)
        del self._tokens[self._jogadores[jogador].token]  # type: ignore[arg-type]
        if not self._inscritos():  # nobody left
            eventos += self.encerrar(agora)
        return eventos

    def _pedido(self, jogador: int, dados: dict) -> int:
        if jogador != self._dono():
            raise ErroSala(403, "only the owner answers")
        pedido = dados.get("jogador")
        if pedido not in self._pedidos:
            raise ErroSala(409, "no such request")
        return pedido

    def _aceitar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        pedido = self._pedido(jogador, dados)
        self._pedidos.discard(pedido)
        return [self._estado(pedido, agora)]

    def _recusar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        return self._dispensar(self._pedido(jogador, dados))

    def _dispensar(self, pedido: int) -> list[Evento]:
        """A request refused (or still waiting when it starts): its token falls."""
        self._pedidos.discard(pedido)
        del self._tokens[self._jogadores[pedido].token]  # type: ignore[arg-type]
        return [self._evento("recusado", {}, para=pedido)]

    # --- conexão e relógio ---

    def conectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if not 0 <= jogador < len(self._jogadores):
            return []
        self._jogadores[jogador].conexoes += 1
        if (c := self._confronto_de(jogador)) is not None:
            assert c.sala is not None
            return self._repassar(c, c.sala.conectou(c.ids.index(jogador), agora), agora)
        return []

    def desconectou(self, jogador: int, agora: datetime) -> list[Evento]:
        if not 0 <= jogador < len(self._jogadores):
            return []
        j = self._jogadores[jogador]
        j.conexoes = max(j.conexoes - 1, 0)
        if j.conexoes == 0:
            j.desde = agora
        if (c := self._confronto_de(jogador)) is not None:
            assert c.sala is not None
            return self._repassar(c, c.sala.desconectou(c.ids.index(jogador), agora), agora)
        return []

    def avancar(self, agora: datetime) -> list[Evento]:
        if self.encerrada:
            return []
        eventos: list[Evento] = []
        for p in sorted(self._pedidos):
            j = self._jogadores[p]
            if j.conexoes == 0 and agora - j.desde >= AUSENCIA:  # gave up waiting
                self._pedidos.discard(p)
                del self._tokens[j.token]  # type: ignore[arg-type]
                if (dono := self._dono()) is not None:
                    eventos.append(self._estado(dono, agora))
        for c in self._atuais():
            if c.sala is not None and c.resultado() is None:
                eventos += self._repassar(c, c.sala.avancar(agora), agora)
        if self._proxima_em is not None and agora >= self._proxima_em:
            vencedores = [self._vencedor(c) for c in self._atuais()]
            pares = list(zip(vencedores[::2], vencedores[1::2], strict=True))
            eventos += self._nova_fase(pares, agora)
        if self._fecha_em is not None and agora >= self._fecha_em:
            self.encerrada = True
        return eventos + self._depois(agora)

    def encerrar(self, agora: datetime) -> list[Evento]:
        """The hub's cleanup, for good: the matches on keep their súmulas as they stand."""
        if self.encerrada:
            return []
        eventos: list[Evento] = []
        for c in self._atuais():
            if c.sala is not None and c.resultado() is None:
                eventos += self._repassar(c, c.sala.encerrar(agora), agora)
        self.encerrada = True
        return eventos

    # --- fases ---

    def _atuais(self) -> list[_Confronto]:
        """The last phase's matches (the final's, after the end)."""
        if not self._confrontos:
            return []
        return [c for c in self._confrontos if c.fase == self._confrontos[-1].fase]

    def _confronto_de(self, jogador: int) -> _Confronto | None:
        """The player's match with a room in the current phase, over or not."""
        return next((c for c in self._atuais() if c.sala and jogador in c.ids), None)

    def _jogando(self, jogador: int) -> _Confronto | None:
        c = self._confronto_de(jogador)
        return c if c is not None and c.resultado() is None else None

    def _vencedor(self, c: _Confronto) -> int | None:
        """None while on, or closed by the hub mid-match."""
        resultado = c.resultado()
        if resultado is None or resultado["vencedor"] is None:
            return None
        return c.ids[resultado["vencedor"]]

    def _nova_fase(self, lados: list[tuple[int, int]], agora: datetime) -> list[Evento]:
        fase = FASES[2 * len(lados)]
        self._fase = fase
        self._proxima_em = None
        eventos: list[Evento] = []
        for n, par in enumerate(lados, 1):
            c = _Confronto(f"{self.id}-{fase[0]}{n}", fase, par)
            self._confrontos.append(c)
            eventos += self._abrir(c, agora)
        self._assistindo.clear()  # a new phase: back to the bracket
        final = self._confrontos[-1]
        if fase == "final" and final.sala is not None:  # the final opens by itself
            for j in self._inscritos():
                if j.id not in final.ids:
                    self._assistindo[j.id] = final.id
        # who is not playing now sees the bracket (the ones playing see their match)
        return eventos + [self._estado(j.id, agora) for j in self._inscritos()]

    def _abrir(self, c: _Confronto, agora: datetime) -> list[Evento]:
        lados = [self._jogadores[i] for i in c.lados]
        pessoas = [j for j in lados if not j.bot]
        if not pessoas:
            c.ids = list(c.lados)
            c.sumula = self._simular(c)
            return [self._evento("fim", {"sumula": c.sumula}, para=NINGUEM)]
        rival = next((j for j in lados if j.bot), None)
        c.sala = self._regras.sala(
            c.id,
            NIVEL_BOT if rival else None,
            agora,
            self._rng,
            rival.apelido if rival else None,
            rival.time if rival else None,
        )
        c.ids = [j.id for j in pessoas] + ([rival.id] if rival else [])
        eventos: list[Evento] = []
        for p in pessoas:
            quem, _, entrou = c.sala.entrar(p.apelido, agora, p.time)
            c.sala.escalar(quem, p.idolos)
            eventos += entrou
        for i, p in enumerate(pessoas):  # the tabs already open, or away since when
            for _ in range(p.conexoes):
                c.sala.conectou(i, agora)
            if p.conexoes == 0:
                c.sala.desconectou(i, p.desde)  # the room's W.O. counts from then
        eventos = self._repassar(c, eventos, agora)
        for p in sorted(pessoas, key=lambda p: p.desde):
            if p.token not in self._tokens and c.resultado() is None:  # left while waiting
                sair = c.sala.agir(c.ids.index(p.id), {"tipo": "sair"}, agora)
                eventos += self._repassar(c, sair, agora)
        return eventos

    def _simular(self, c: _Confronto) -> dict:
        """Two medium bots' match, at once: the same rules, no scene."""
        disputa, parte = self._regras.simular(self._rng)
        return {
            "id": f"{c.id}-1",
            "sala": c.id,
            "partida": 1,
            **parte,
            "jogadores": [
                {k: v for k, v in self._lado(i).items() if k != "jogador"} for i in c.ids
            ],
            "placar": list(disputa.placar()),
            "vencedor": disputa.vencedor(),
            "wo": False,
        }

    def _depois(self, agora: datetime) -> list[Evento]:
        """After anything: a phase over sets the next (or the champion); a new bracket goes out."""
        eventos: list[Evento] = []
        acabou = False
        atuais = self._atuais()
        if (
            self._fase not in ("inscricoes", "fim")
            and self._proxima_em is None
            and all(c.resultado() for c in atuais)
        ):
            if self._fase == "final":
                self._fase, self._fecha_em, acabou = "fim", agora + ESPERA_FIM, True
            else:
                self._proxima_em = agora + PROXIMA_FASE
        chave = self._chave(agora)
        if chave != self._ultima_chave:
            self._ultima_chave = chave
            eventos.append(self._evento("chave", chave))
        if acabou:
            sumula = {
                "id": f"{self.id}-t",
                "sala": self.id,
                "tipo": "torneio",
                "chave": chave,
                "campeao": chave["campeao"],
            }
            eventos.append(self._evento("fim", {"sumula": sumula}))
        return eventos

    # --- leitura ---

    def _lado(self, jogador: int) -> dict:
        j = self._jogadores[jogador]
        return {
            "jogador": j.id,
            "apelido": j.apelido,
            "bot": j.bot,
            "time": j.time,
            "time_nome": TIMES[j.time],
        }

    def _jogo(self, c: _Confronto, agora: datetime) -> dict:
        resultado = c.resultado()
        if resultado is None:  # on: the score so far
            assert c.sala is not None
            foto = c.sala.foto(0, agora)
            placar, serie, vencedor = foto["placar"], foto["serie"], None
            situacao = "alternadas" if sum(map(len, serie)) >= 2 * SERIE else "vivo"
        else:
            placar, vencedor = resultado["placar"], self._vencedor(c)
            serie = self._regras.serie(resultado)
            situacao = "wo" if resultado["wo"] else "fim"
        if c.ids[0] != c.lados[0]:  # the room's order is not the bracket's
            placar, serie = placar[::-1], serie[::-1]
        return {
            "id": c.id,
            "fase": c.fase,
            "a": self._lado(c.lados[0]),
            "b": self._lado(c.lados[1]),
            "placar": list(placar),
            "serie": serie,
            "situacao": situacao,
            "vencedor": vencedor,
            "sumula": f"{c.id}-1" if resultado else None,
        }

    def _chave(self, agora: datetime) -> dict:
        final = self._confrontos[-1] if self._fase == "fim" else None
        campeao = self._vencedor(final) if final else None  # 0 is the first one in, not nobody
        return {
            "fase": self._fase,
            "proxima_em": self._proxima_em.isoformat() if self._proxima_em else None,
            "dono": self._dono(),
            "inscritos": [self._lado(j.id) for j in self._inscritos()],
            "jogos": [self._jogo(c, agora) for c in self._confrontos],
            "campeao": self._lado(campeao) if campeao is not None else None,
        }

    def foto(self, jogador: int, agora: datetime) -> dict:
        """In a match, its photo (`voce` is 0 or 1 there); else `{"fase": "torneio"}`. Plus the
        bracket, and the requests waiting for the owner."""
        dono = self._dono()
        if jogador in self._pedidos:
            return {
                "seq": self._seq,
                "voce": jogador,
                "fase": "pedido",
                "agora": agora.isoformat(),
                "apelido": self._jogadores[jogador].apelido,
                "anfitriao": self._jogadores[dono].apelido if dono is not None else None,
                "publica": self.publica,
            }
        c = self._confronto_de(jogador)
        if (vendo := self._assistido(jogador)) is not None:
            assert vendo.sala is not None
            base = {**vendo.sala.projecao(agora), "assistindo": vendo.id}
        elif c is not None and c.sala is not None:
            base = c.sala.foto(c.ids.index(jogador), agora)
        else:
            base = {"fase": "torneio", "agora": agora.isoformat()}
        return {
            **base,
            "seq": self._seq,
            "torneio": self._chave(agora),
            "dono": jogador == dono,
            "publica": self.publica,
            "pedidos": [
                {k: v for k, v in self._lado(p).items() if k != "bot"}
                for p in sorted(self._pedidos)
            ]
            if jogador == dono
            else [],
        }

    def _repassar(self, c: _Confronto, eventos: list[Evento], agora: datetime) -> list[Evento]:
        """A match's events as the tournament's, with the tournament's seq: to its people, and
        what is everyone's to who watches it (a new photo of theirs with each change)."""
        saida = []
        vendo = [j for j in self._assistindo if (v := self._assistido(j)) is not None and v is c]
        pessoas = [i for i in c.ids if not self._jogadores[i].bot]
        for e in eventos:
            for alvo in pessoas + vendo if e.para is None else [c.ids[e.para]]:
                if e.tipo == "estado":
                    saida.append(self._estado(alvo, agora))
                else:
                    saida.append(self._evento(e.tipo, e.dados, para=alvo))
        if any(e.tipo == "estado" for e in eventos):  # the room's photos are each player's
            saida += [self._estado(j, agora) for j in vendo]
        return saida

    def _estado(self, jogador: int, agora: datetime) -> Evento:
        self._seq += 1
        return Evento("estado", self.foto(jogador, agora), para=jogador)

    def _evento(self, tipo: str, dados: dict, para: int | None = None) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq}, para=para)
