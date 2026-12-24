"""A Leilão room: up to eight people (or one and three bots) bidding live. Pure, clock injected.

Phases: `espera` (the host starts it with two or more), then rounds of sales (`venda`, the clock
running, and `vendido`, the strength and the verdict on screen) and `partida` (the teams play by
themselves), until one is left or the eighth round (`fim`, with the súmula and the rematch). Who
leaves or drops is out of the sales and keeps playing with the team they have. Every method
receives `agora` and returns the events the hub delivers (`geral.web.salas`).

The strength of the player on sale is the game's secret: `foto` shows it only once sold.
"""

import random
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from random import Random
from typing import Literal

from geral.games.figurinha.forca import BASE_DO_CLUBE
from geral.games.figurinha.forca_do_time import entrosados, setores
from geral.games.figurinha.mesa import Escalado, JogadaInvalida
from geral.games.figurinha.modelos import Baralho, Carta
from geral.games.figurinha.partida import simular
from geral.games.figurinha.sala import prazo_da_partida
from geral.games.figurinha.torneio import RODADAS, VIDAS, aplicar, campeao
from geral.games.leilao import pregao
from geral.games.leilao.bot import PERFIS, Perfil, limite_do_bot
from geral.games.leilao.elenco import (
    VAGAS,
    Time,
    baralho_da_sala,
    bonus,
    contratar,
    forca_total,
    para_a_partida,
    reservas,
    vendas_da_rodada,
)
from geral.games.leilao.pregao import INICIO, PASSOS, RELOGIO, RELOGIO_LANCE, RENDA, VEREDITO, Lote
from geral.games.leilao.torneio import confrontos
from geral.games.prancheta.filtro import tem_palavrao
from geral.games.sala_de_dois import validar_apelido
from geral.games.salas import CHAT_INTERVALO, ErroSala, Evento, texto_do_chat
from geral.games.uniformes import e_do_clube

MAX_JOGADORES = 8
MAX_ENTRADAS = 2 * MAX_JOGADORES  # seats ever taken while waiting (who leaves keeps the id)
AUSENCIA = timedelta(seconds=10)  # no page open for this long: gone (a reload is shorter)
ESPERA_FIM = timedelta(minutes=10)  # a finished room waits this long for the rematch
INTERVALO_ACAO = timedelta(seconds=0.2)
ROBO_PENSA = (0.9, 3.5)  # seconds until a bot answers a bid
ROBO_SO = (0.3, 0.8)  # the same with no person left in the sale: nobody to wait for
CHANCE_DE_PULAR = 0.25  # a bot far from its limit raises by the bigger step

type Fase = Literal["espera", "venda", "vendido", "partida", "fim"]


@dataclass
class _Jogador:
    id: int
    apelido: str
    token: str | None  # bots have none
    perfil: Perfil | None = None  # a bot's
    camisa: str = ""  # the club whose kit this player's whole team wears
    uniforme: str = "casa"
    time: Time = field(default_factory=lambda: [None] * len(VAGAS))
    moedas: int = 0
    vidas: int = VIDAS
    vidas_antes: int = VIDAS  # before this round's results: the page shows these until the end
    visto: int = 0  # the last round whose match this person saw to the end
    caiu: int = 0  # the round they were eliminated in
    saldo: int = 0
    topou: bool = False  # asked for the rematch, at the end
    vitorias: int = 0  # games won in this room, over the rematches
    conexoes: int = 0
    desde: datetime | None = None
    ultima_acao: datetime | None = None
    ultimo_chat: datetime | None = None

    @property
    def bot(self) -> bool:
        return self.perfil is not None


class Sala:
    def __init__(
        self, id: str, bots: bool, agora: datetime, rng: random.Random, baralho: Baralho
    ) -> None:
        self.id = id
        self.criada_em = agora
        self.partida_desde = agora
        self.encerrada = False
        self.interrompida = False  # closed by the server mid-match: its súmula pays no one
        self.publica = False
        self.aprova_entrada = False  # a private room's link lets in whoever has it
        self._bots = bots
        self._rng = rng
        self._base = baralho
        self._jogadores: list[_Jogador] = []
        self._tokens: dict[str, int] = {}
        self._fase: Fase = "espera"
        self._prazo: datetime | None = None
        self._seq = 0
        self._partida = 1
        self._campeao: int | None = None
        self._anfitriao = 0  # who starts: passes on when they leave
        self._lote_id = 0  # never repeats in the room: a late bid cannot fall on the next sale
        self._zerar()

    def _zerar(self) -> None:
        """A new game's deck and draws."""
        self._semente = str(self._rng.getrandbits(64))
        self._baralho = baralho_da_sala(self._base, self._semente)
        self._cartas: dict[str, Carta] = {c.id: c for c in self._baralho.cartas}
        self._usadas: set[str] = set()
        self._rodada = 0
        self._fila: list[str] = []  # this round's sales still to come
        self._da_rodada = 0  # how many sales this round has
        self._lote: Lote | None = None
        self._limites: dict[int, int] = {}  # the bots', secret
        self._robo_em: datetime | None = None
        self._vendas: list[dict] = []  # every sale of the game, for the page and the súmula
        self._anterior: dict[int, int] = {}
        self._folga: int | None = None
        self._resultados: list[dict] = []
        self._rodadas: list[list[dict]] = []
        self._aberto: datetime | None = None  # when the round's matches opened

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
        jogador = _Jogador(
            len(self._jogadores), apelido, token, camisa=time or self._camisa(), desde=agora
        )
        self._jogadores.append(jogador)
        self._tokens[token] = jogador.id
        if self._bots:  # alone: three bots, and the first sale at once
            for perfil in PERFIS:
                self._jogadores.append(
                    _Jogador(len(self._jogadores), perfil.nome, None, perfil, self._camisa())
                )
            return jogador.id, token, self._comecar_jogo(agora)
        return jogador.id, token, self._estados(agora)

    def _camisa(self) -> str:
        """A club's kit for a new seat: one nobody wears yet, drawn; all taken, any."""
        usadas = {j.camisa for j in self._jogadores}
        return self._rng.choice([c for c in BASE_DO_CLUBE if c not in usadas] or [*BASE_DO_CLUBE])

    def pedir(
        self, apelido: str, agora: datetime, time: str | None = None
    ) -> tuple[int, str, list[Evento]]:
        """A private room's link lets in whoever has it: no approval."""
        return self.entrar(apelido, agora, time)

    def assistir(self, apelido: str, agora: datetime) -> tuple[int, str, list[Evento]]:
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
        if self._bots:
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
            "lance": self._lance,
            "fora": self._fora,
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

    def _uniforme(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """The kit the whole team wears, from the next match on."""
        if not e_do_clube(j.camisa, acao.get("uniforme")):
            raise ErroSala(422, "unknown kit")
        j.uniforme = acao["uniforme"]
        return self._estados(agora)

    def _comecar(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        if j.id != self._anfitriao or self._fase != "espera":
            raise ErroSala(409, "only the host starts, while waiting")
        if sum(k is j or not self._saiu(k, agora) for k in self._jogadores) < 2:
            raise ErroSala(409, "waiting for a second player")
        for k in self._jogadores:  # who left (or closed the tab) while waiting is not in the game
            if k is not j and self._saiu(k, agora):
                self._tokens.pop(k.token or "", None)
                k.vidas = 0
        return self._comecar_jogo(agora)

    def _na_venda(self, j: _Jogador, acao: dict, agora: datetime) -> Lote:
        if type(acao.get("lote")) is not int:
            raise ErroSala(422, "lote must be a number")
        atrasado = self._prazo is not None and agora >= self._prazo
        if self._fase != "venda" or self._lote is None or atrasado:
            raise ErroSala(409, f"not the time for this ({self._fase})")
        if acao["lote"] != self._lote_id:
            raise ErroSala(409, "that sale is over")
        if j.vidas <= 0:
            raise ErroSala(409, "eliminated")
        return self._lote

    def _lance(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        lote = self._na_venda(j, acao, agora)
        try:
            self._lote = pregao.dar_lance(lote, j.id, acao.get("valor"), j.moedas)
        except JogadaInvalida as erro:
            raise ErroSala(409, str(erro)) from erro
        return self._depois_do_lance(agora)

    def _fora(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        lote = self._na_venda(j, acao, agora)
        try:
            self._lote = pregao.sair(lote, j.id)
        except JogadaInvalida as erro:
            raise ErroSala(409, str(erro)) from erro
        return self._conferir(agora) or self._estados(agora)

    def _visto(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """The page saw its match to the end: the next round opens once everyone did."""
        rodada = acao.get("rodada")
        if type(rodada) is not int:
            raise ErroSala(422, "rodada must be a number")
        if self._fase != "partida" or rodada != self._rodada:
            return []  # late or early: nothing to do
        j.visto = rodada
        if self._todos_viram(agora):
            return self._depois_da_partida(agora)
        return self._estados(agora)  # the others may now show this match's result

    def _revanche(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """Each one asks for it; it starts once everyone still here did."""
        if self._fase != "fim":
            raise ErroSala(409, "a rematch is asked for at the end")
        if len(self._para_revanche(agora)) < 2:
            raise ErroSala(409, "waiting for a second player")
        j.topou = True
        return self._recomecar(agora) if self._todos_toparam(agora) else self._estados(agora)

    def _para_revanche(self, agora: datetime) -> list[_Jogador]:
        return [j for j in self._jogadores if not self._saiu(j, agora)]

    def _todos_toparam(self, agora: datetime) -> bool:
        aqui = self._para_revanche(agora)
        gente = [j for j in aqui if not j.bot]
        return len(aqui) >= 2 and bool(gente) and all(j.topou for j in gente)

    def _recomecar(self, agora: datetime) -> list[Evento]:
        self._partida += 1
        self.partida_desde = agora
        self._campeao = None
        self._zerar()
        for k in self._jogadores:
            k.saldo = k.caiu = k.visto = k.moedas = 0
            k.time = []  # also of who is out: his old cards have a new, secret form
            # who left stays out, and who closed the tab without asking for it only watches
            k.vidas = VIDAS if k.bot or (k.topou and k.token in self._tokens) else 0
        return self._comecar_jogo(agora)

    def _sair(self, j: _Jogador, acao: dict, agora: datetime) -> list[Evento]:
        """Leaves for good; the team keeps playing until eliminated (no W.O.)."""
        assert j.token is not None
        del self._tokens[j.token]
        if j.id == self._anfitriao and self._tokens:
            self._anfitriao = min(self._tokens.values())
        if not self._tokens:  # no human left: nobody to play for
            eventos = self._fim(agora) if self._jogando() else []
            self.encerrada = True
            self._prazo = None
            return eventos
        return self._conferir(agora) or self._estados(agora)

    # --- vendas ---

    def _vivos(self) -> list[_Jogador]:
        return [j for j in self._jogadores if j.vidas > 0]

    def _ausente(self, j: _Jogador, agora: datetime) -> bool:
        """A person with no page open for AUSENCIA: the room goes on without waiting for them."""
        return not j.bot and j.conexoes == 0 and j.desde is not None and agora - j.desde >= AUSENCIA

    def _saiu(self, j: _Jogador, agora: datetime) -> bool:
        return not j.bot and (j.token not in self._tokens or self._ausente(j, agora))

    def _jogando(self) -> bool:
        return self._fase in ("venda", "vendido", "partida")

    def _comecar_jogo(self, agora: datetime) -> list[Evento]:
        rng = Random(f"{self._semente}:reservas")
        for j in self._vivos():
            j.moedas = INICIO
            j.time = reservas(self._base, self._usadas, rng)
            self._usadas |= {e.carta for e in j.time if e}
            j.vidas_antes = j.vidas
        return self._nova_rodada(agora)

    def _nova_rodada(self, agora: datetime) -> list[Evento]:
        self._rodada += 1
        self._resultados = []
        vivos = self._vivos()
        if self._rodada > 1:
            for j in vivos:
                j.moedas += RENDA
        rng = Random(f"{self._semente}:{self._rodada}:vendas")
        self._fila = vendas_da_rodada(self._baralho, self._usadas, len(vivos), rng)
        self._da_rodada = len(self._fila)
        return self._nova_venda(agora)

    def _mini(self, *times: Time) -> Baralho:
        """A deck with only these teams: the engine scans it at every call."""
        ids = {e.carta for t in times for e in t if e}
        return Baralho.model_construct(
            versao=self._baralho.versao, cartas=[self._cartas[i] for i in ids]
        )

    def _nova_venda(self, agora: datetime) -> list[Evento]:
        carta = self._cartas[self._fila.pop(0)]
        self._usadas.add(carta.id)
        self._lote_id += 1
        self._lote = Lote(carta=carta.id)
        self._fase = "venda"
        self._prazo = agora + RELOGIO
        rng = Random(f"{self._semente}:{self._lote_id}:limites")
        self._limites = {
            j.id: limite_do_bot(carta, j.time, j.moedas, j.perfil, self._mini(j.time), rng)
            for j in self._vivos()
            if j.perfil
        }
        self._agendar_robo(agora)
        return self._conferir(agora) or self._estados(agora)

    def _depois_do_lance(self, agora: datetime) -> list[Evento]:
        self._prazo = agora + RELOGIO_LANCE
        self._agendar_robo(agora)
        return self._conferir(agora) or self._estados(agora)

    def _conferir(self, agora: datetime) -> list[Evento]:
        """Takes out who cannot raise (no coins, gone); sells once nobody is left to."""
        if self._fase != "venda" or self._lote is None:
            return []
        minimo = self._lote.valor + PASSOS[0]
        for j in self._vivos():
            if j.id != self._lote.lider and (j.moedas < minimo or self._saiu(j, agora)):
                self._lote = pregao.sair(self._lote, j.id)
        if pregao.decidido(self._lote, [j.id for j in self._vivos()]):
            return self._vender(agora)
        return []

    def _agendar_robo(self, agora: datetime) -> None:
        assert self._lote is not None
        gente = any(not j.bot and j.id not in self._lote.fora for j in self._vivos())
        self._robo_em = agora + timedelta(
            seconds=self._rng.uniform(*ROBO_PENSA if gente else ROBO_SO)
        )

    def _robo(self, agora: datetime) -> list[Evento]:
        """The bots' turn: who is past the limit leaves, and one of the others may bid."""
        assert self._lote is not None
        valor, passo = self._lote.valor, PASSOS[0]
        animados = []
        antes = self._lote
        for id_, limite in self._limites.items():
            if id_ == self._lote.lider or id_ in self._lote.fora:
                continue
            if limite >= valor + passo:
                animados.append(id_)
            else:
                self._lote = pregao.sair(self._lote, id_)
        if animados:
            id_ = self._rng.choice(animados)
            longe = self._limites[id_] >= valor + 2 * PASSOS[1]
            passo = PASSOS[1] if longe and self._rng.random() < CHANCE_DE_PULAR else passo
            self._lote = pregao.dar_lance(
                self._lote, id_, valor + passo, self._jogadores[id_].moedas
            )
            return self._depois_do_lance(agora)
        self._robo_em = None  # nothing changes for them until someone bids
        return self._conferir(agora) or (self._estados(agora) if self._lote != antes else [])

    def _vender(self, agora: datetime) -> list[Evento]:
        assert self._lote is not None
        lote, carta = self._lote, self._cartas[self._lote.carta]
        venda = {
            "carta": carta.id,
            "rodada": self._rodada,
            "valor": lote.valor,
            "lider": lote.lider,
            "forca": carta.forca,
            "fase": carta.forca - next(c.forca for c in self._base.cartas if c.id == carta.id),
            "veredito": None,
            "entrou": False,
            "saiu": None,
        }
        if lote.lider is not None:
            j = self._jogadores[lote.lider]
            j.moedas -= lote.valor
            antes = j.time
            mini = self._mini(j.time, [Escalado(carta=carta.id)])
            j.time, venda["entrou"] = contratar(j.time, carta, mini)
            if venda["entrou"]:
                fica = {e.carta for e in j.time if e}
                venda["saiu"] = next((e.carta for e in antes if e and e.carta not in fica), None)
            venda["veredito"] = pregao.veredito(carta.forca + bonus(carta), lote.valor)
        self._vendas.append(venda)
        self._fase = "vendido"
        self._prazo = agora + VEREDITO
        self._robo_em = None
        return self._estados(agora)

    # --- partidas ---

    def _kits(self, a: int, b: int) -> list[list[str]]:
        """[club, kit] of a match's two sides; the visitor changes when both would wear the same."""
        casa, fora = ([self._jogadores[i].camisa, self._jogadores[i].uniforme] for i in (a, b))
        if fora == casa:
            fora[1] = "casa" if fora[1] == "fora" else "fora"
        return [casa, fora]

    def _jogar(self, agora: datetime) -> list[Evento]:
        self._lote = None
        rng = Random(f"{self._semente}:{self._rodada}:jogos")
        jogos, self._folga = confrontos(
            [j.id for j in self._vivos()], self._anterior, self._folga, rng
        )
        partidas = []
        self._resultados = []
        for a, b in jogos:
            times = [self._jogadores[a].time, self._jogadores[b].time]
            mini = self._mini(*times)
            partida = simular(
                times[0],
                times[1],
                para_a_partida(mini),
                Random(f"{self._semente}:{self._rodada}:{a}:{b}"),
            )
            partidas.append(partida)
            gols = partida.placar[0] - partida.placar[1]
            self._jogadores[a].saldo += gols
            self._jogadores[b].saldo -= gols
            self._resultados.append(
                {
                    "a": a,
                    "b": b,
                    "fantasma": False,  # the shape of the Figurinha's results: same 3D scene
                    "camisas": self._kits(a, b),
                    "times": [[e.model_dump() if e else None for e in t] for t in times],
                    "setores": [
                        setores(times[x], times[1 - x], mini).model_dump(exclude={"ativas"})
                        for x in (0, 1)
                    ],
                    **partida.model_dump(),
                }
            )
        vidas = aplicar([j.vidas for j in self._jogadores], list(jogos), partidas)
        for j, depois in zip(self._jogadores, vidas, strict=True):
            j.vidas_antes = j.vidas
            if j.vidas > 0 and depois == 0:
                j.caiu = self._rodada
            j.vidas = depois
        self._anterior = {a: b for a, b in jogos} | {b: a for a, b in jogos}
        self._rodadas.append(self._resultados)
        self._fase = "partida"
        self._aberto = agora
        self._prazo = agora + prazo_da_partida(self._resultados)  # sooner, once everyone saw it
        return self._estados(agora)

    def _viu(self, j: _Jogador, agora: datetime) -> bool:
        """Nobody to wait for: saw the round (who rests watches a match too), or a bot, gone, or
        already out."""
        return j.visto == self._rodada or j.vidas_antes <= 0 or j.bot or self._saiu(j, agora)

    def _todos_viram(self, agora: datetime) -> bool:
        return all(self._viu(j, agora) for j in self._jogadores)

    def _depois_da_partida(self, agora: datetime) -> list[Evento]:
        # against bots, the game is over once no person is still in it
        sem_gente = not any(not j.bot and j.vidas > 0 for j in self._jogadores)
        vencedor = campeao(
            [j.vidas for j in self._jogadores],
            RODADAS if sem_gente else self._rodada,
            [j.saldo for j in self._jogadores],
        )
        if vencedor is None:
            return self._nova_rodada(agora)
        self._campeao = vencedor
        self._jogadores[vencedor].vitorias += 1
        return self._fim(agora)

    def _fim(self, agora: datetime) -> list[Evento]:
        self._fase = "fim"
        self._lote = None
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

    def _passar_a_vez(self, agora: datetime) -> bool:
        """The host closed the tab: the first one still here starts the game."""
        presentes = [
            i for i in sorted(self._tokens.values()) if not self._ausente(self._jogadores[i], agora)
        ]
        if not presentes or self._anfitriao in presentes:
            return False
        self._anfitriao = presentes[0]
        return True

    def avancar(self, agora: datetime) -> list[Evento]:
        if self.encerrada:
            return []
        if self._fase == "espera" and self._passar_a_vez(agora):
            return self._estados(agora)
        if self._fase == "fim" and self._todos_toparam(agora):
            return self._recomecar(agora)  # the ones it was waiting for left
        venceu = self._prazo is not None and agora >= self._prazo
        if self._fase == "venda":
            if venceu:
                return self._vender(agora)
            if self._robo_em is not None and agora >= self._robo_em:
                return self._robo(agora)
            antes = self._lote
            return self._conferir(agora) or (self._estados(agora) if self._lote != antes else [])
        if self._fase == "partida" and (venceu or self._todos_viram(agora)):
            return self._depois_da_partida(agora)
        if not venceu:
            return []
        if self._fase == "vendido":
            return self._nova_venda(agora) if self._fila else self._jogar(agora)
        if self._fase == "fim":
            self.encerrada = True
            self._prazo = None
        return []

    def encerrar(self, agora: datetime) -> list[Evento]:
        """The hub's cleanup: a game in progress keeps its súmula as it stands."""
        if self.encerrada:
            return []
        self.interrompida = True
        eventos = self._fim(agora) if self._jogando() else []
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

    def _destaques(self) -> dict[str, dict | None]:
        """The game's best and worst buys, among the ones that earned the verdict."""

        def folga(v: dict) -> float:
            return pregao.valor_justo(v["forca"] + bonus(self._cartas[v["carta"]])) - v["valor"]

        china = [v for v in self._vendas if v["veredito"] == "china"]
        caro = [v for v in self._vendas if v["veredito"] == "caro"]
        return {
            "china": max(china, key=folga, default=None),
            "caro": min(caro, key=folga, default=None),
        }

    def _ficha(self, id_: str) -> dict:
        c = self._cartas[id_]
        return {"nome": c.nome, "clube": c.clube, "posicao": c.posicao, "forca": c.forca}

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
            "vendas": [v | self._ficha(v["carta"]) for v in self._vendas],
            "jogadores": [
                {
                    "apelido": j.apelido,
                    "bot": j.bot,
                    "vidas": j.vidas,
                    "saldo": j.saldo,
                    "colocacao": colocacao[j.id],
                    "saiu": self._saiu(j, agora),  # gets no ingressos, even if the team won
                    "time": [self._ficha(e.carta) for e in j.time if e],
                }
                for j in self._jogadores
            ],
            "destaques": {
                k: v and v | self._ficha(v["carta"]) for k, v in self._destaques().items()
            },
            "campeao": self._campeao,
            "interrompida": self.interrompida,
        }

    def _publica(self, id_: str, segredo: bool) -> dict:
        """A card for the page. The deck's `peso` stays here: it hints at how good he is."""
        campos = {"id", "nome", "clube", "posicao", "epoca", "habilidade"}
        return self._cartas[id_].model_dump(include=campos if segredo else campos | {"forca"})

    def foto(self, jogador: int, agora: datetime) -> dict:
        a_venda = self._lote.carta if self._fase == "venda" and self._lote else None
        ids = {e.carta for j in self._jogadores for e in j.time if e}
        ids |= {e["carta"] for r in self._resultados for t in r["times"] for e in t if e}
        # every sale only at the end: it is a lot to send at each bid
        vendas = self._vendas if self._fase == "fim" else self._vendas[-1:]
        ids |= {x for v in vendas for x in (v["carta"], v["saiu"]) if x}
        ids |= {a_venda} if a_venda else set()
        colocacao = self._colocacao()
        mostra_venda = self._fase == "vendido" and self._vendas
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
                    "moedas": j.moedas,
                    "time": [e.carta for e in j.time if e],
                    "forca": round(forca_total(j.time, self._mini(j.time))),
                    "entrosados": sorted(entrosados(j.time, self._mini(j.time))),
                    "vidas": j.vidas,
                    "vidas_antes": j.vidas_antes if self._fase == "partida" else j.vidas,
                    "saldo": j.saldo,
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
            "lote": {
                **self._lote.model_dump(),
                "id": self._lote_id,
                "numero": self._da_rodada - len(self._fila),
                "total": self._da_rodada,
                "passos": PASSOS,
                "relogio": (RELOGIO if self._lote.lider is None else RELOGIO_LANCE).total_seconds(),
            }
            if self._lote and self._fase in ("venda", "vendido")
            else None,
            "venda": self._vendas[-1] if mostra_venda else None,
            "vendas": vendas if self._fase == "fim" else [],
            "cartas": {i: self._publica(i, segredo=i == a_venda) for i in sorted(ids)},
            "resultados": self._resultados if self._fase in ("partida", "fim") else [],
            "folga": self._folga if self._fase == "partida" else None,
            "destaques": self._destaques() if self._fase == "fim" else None,
            "campeao": self._campeao,
            "sumula": f"{self.id}-{self._partida}" if self._fase == "fim" else None,
        }

    def _estados(self, agora: datetime) -> list[Evento]:
        """One `estado` per human still in the room, one seq."""
        self._seq += 1
        return [
            Evento("estado", self.foto(j, agora), para=j) for j in sorted(self._tokens.values())
        ]

    def _evento(self, tipo: str, dados: dict) -> Evento:
        self._seq += 1
        return Evento(tipo, {**dados, "seq": self._seq})
