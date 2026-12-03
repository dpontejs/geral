"""Rules of a Mano a Mano room: pure, synchronous, with the clock injected.

Two players (or one and the bot) take turns kicking and keeping. Each kick goes through
`barreira` (free kicks only: the keeper arms the wall) → `escolha` (both lock their choice in
secret) → `corrida` (the run-up, until `chute_em`) → `voo` (the keeper's exit window) →
`resultado` (the replay) → the next kick, or `fim`. Every method receives `agora` and returns
the events the hub must deliver; privacy (nobody sees the other's choice before `cobranca`) is
decided here.
"""

import random
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError

from geral.games.mano import bot
from geral.games.mano.regras import resolver
from geral.games.mano.tipos import (
    Barreira,
    Chute,
    Defesa,
    Lado,
    Lance,
    Modo,
    Nivel,
    Posicao,
    Trajetoria,
)
from geral.games.sala_de_dois import (  # noqa: F401 (the room's names, as the tests know them)
    AUSENCIA,
    ESPERA_FIM,
    INTERVALO_ACAO,
    PRAZO_ESCOLHA,
    SalaDeDois,
)
from geral.games.sala_de_dois import sortear_primeiro as _sorteio_da_base
from geral.games.salas import ErroSala, Evento

CORRIDA = timedelta(seconds=2.5)  # from both locked to `chute_em`
JANELA = timedelta(milliseconds=600)  # the keeper's exit counts from `chute_em` for this long
FOLGA = timedelta(milliseconds=150)  # plus this, for the network
RESULTADO = timedelta(seconds=3)  # the result on screen before the next kick
# after a goal, longer: the scorer's celebration (dev, 2026-12-02: it took the replay's place)
RESULTADO_GOL = timedelta(seconds=4)
# the cavadinha's flight is longer on screen (1150 ms against 600): the next kick waits for it
VOO_CAVADINHA_A_MAIS = timedelta(milliseconds=550)
LADOS: tuple[Lado, ...] = ("esquerda", "fica", "direita")
TRAJETORIAS: tuple[Trajetoria, ...] = ("rasteira", "por_cima", "pelo_lado")
POSICOES = ("meia_lua", "entrada_esquerda", "entrada_direita")
EM_JOGO = ("barreira", "escolha", "corrida", "voo", "resultado")


def sortear_primeiro(rng: random.Random) -> int:
    """Who kicks first in a match (the room's player 0 or 1), drawn from the match's Random."""
    return _sorteio_da_base(rng)


class Sala(SalaDeDois):
    """The Mano a Mano's turn: one kick, the kicker and the keeper locking in secret."""

    EM_JOGO = EM_JOGO

    def __init__(
        self,
        id: str,
        modo: Modo,
        bot: Nivel | None,
        agora: datetime,
        rng: random.Random,
        apelido_bot: str | None = None,
        time_bot: str | None = None,
        selecao: bool = False,
    ) -> None:
        if modo not in ("penaltis", "faltas"):
            raise ErroSala(422, "unknown mode")
        self.modo: Modo = modo
        self._lances: list[Lance] = []
        self._posicao: Posicao | None = None
        self._barreira: Barreira | None = None
        self._chute: Chute | None = None
        self._defesa: Defesa | None = None  # the bot's carries its exit; a human's is decided later
        self._chute_em: datetime | None = None
        self._saida: bool | None = None  # the human keeper's first press: None = not yet
        super().__init__(id, bot, agora, rng, apelido_bot, time_bot, selecao)

    def _sortear_primeiro(self) -> int:
        return sortear_primeiro(self._rng)  # this module's, so a test can fix it

    def _acoes(self) -> dict[str, Callable[[int, dict, datetime], list[Evento]]]:
        return {
            "barreira": self._armar,
            "chute": self._chutar,
            "defesa": self._defender,
            "saida": self._sair_do_gol,
        }

    def _nova_partida(self) -> None:
        self._lances = []

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        return self._iniciar_cobranca(agora)

    def _batedor(self) -> int:
        """The room's player who kicks now."""
        return self._da_vez()

    # --- ações ---

    def _armar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "barreira", "goleiro")
        try:
            barreira = Barreira(n=dados.get("n"), x=dados.get("x"))
        except ValidationError as erro:
            raise ErroSala(422, "invalid wall") from erro
        return self._ir_a_escolha(barreira, agora)

    def _chutar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "escolha", "batedor")
        if self._chute is not None:
            raise ErroSala(409, "already locked")
        campos = {"alvo": dados.get("alvo"), "barra": dados.get("barra")}
        if self.modo == "penaltis":  # a free kick drops the cavadinha
            campos["cavadinha"] = dados.get("cavadinha", False)
        else:  # and a penalty drops the trajectory and the curve
            if dados.get("trajetoria") is None:
                raise ErroSala(422, "a free kick needs a trajetoria")
            campos |= {"trajetoria": dados["trajetoria"], "curva": dados.get("curva", 0)}
        try:
            self._chute = Chute(**campos)
        except ValidationError as erro:
            raise ErroSala(422, "invalid kick") from erro
        return self._depois_de_travar(agora)

    def _defender(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "escolha", "goleiro")
        if self._defesa is not None:
            raise ErroSala(409, "already locked")
        if dados.get("lado") not in LADOS:
            raise ErroSala(422, "invalid side")
        self._defesa = Defesa(lado=dados["lado"], saida=False)
        return self._depois_de_travar(agora)

    def _sair_do_gol(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """The keeper's exit: the first press after both locked decides, in or out of the window.

        A press that arrives after the kick was resolved (a slow network) changes nothing.
        """
        if self._fase == "resultado" and self._papel(jogador) == "goleiro":
            return []
        if self._fase not in ("corrida", "voo"):
            raise ErroSala(409, f"not the time for this ({self._fase})")
        if self._papel(jogador) != "goleiro":
            raise ErroSala(409, "only the goleiro does this")
        if self._saida is None:
            assert self._chute_em is not None
            self._saida = self._chute_em <= agora <= self._chute_em + JANELA + FOLGA
        return []

    # --- fases ---

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        eventos: list[Evento] = []
        if self._fase == "barreira":
            barreira = Barreira(n=self._rng.randint(2, 5), x=self._rng.randint(0, 1000))
            eventos += self._ir_a_escolha(barreira, agora)
        elif self._fase == "escolha":
            if self._chute is None:
                self._chute = self._chute_ao_acaso()
            if self._defesa is None:
                self._defesa = Defesa(lado=self._rng.choice(LADOS), saida=False)
            eventos += self._depois_de_travar(agora)
        elif self._fase == "corrida":
            assert self._chute_em is not None
            self._fase = "voo"
            self._prazo = self._chute_em + JANELA + FOLGA
        elif self._fase == "voo":
            eventos += self._resolver(agora)
        elif self._fase == "resultado":
            if self._disputa.acabou():
                eventos += self._fim(agora)
            else:
                eventos += self._iniciar_cobranca(agora)
        return eventos

    def _iniciar_cobranca(self, agora: datetime) -> list[Evento]:
        self._chute = None
        self._defesa = None
        self._barreira = None
        self._posicao = None
        self._chute_em = None
        self._saida = None
        if self.modo == "penaltis":
            return self._ir_a_escolha(None, agora)
        self._posicao = Posicao(nome=self._rng.choice(POSICOES), desvio=self._rng.randint(-80, 80))
        goleiro = self._jogadores[1 - self._batedor()]
        if goleiro.bot:
            assert self.nivel is not None
            return self._ir_a_escolha(bot.armar(self.nivel, self._rng), agora)
        self._fase = "barreira"
        self._prazo = agora + PRAZO_ESCOLHA
        return self._estados(agora)

    def _ir_a_escolha(self, barreira: Barreira | None, agora: datetime) -> list[Evento]:
        self._barreira = barreira
        self._fase = "escolha"
        self._prazo = agora + PRAZO_ESCOLHA
        batedor = self._batedor()
        if self.nivel is not None:  # the bot (player 1) locks at once
            # what it reads: the human's kicks when it keeps, the human's dives when it kicks,
            # that is, the past kicks where the human held the role it faces now
            historico = [lance for quem, lance in self._lances_por_batedor() if quem == batedor]
            if batedor == 1:
                self._chute = bot.chutar(
                    self.nivel,
                    historico,
                    self._rng,
                    barreira=self._barreira,
                    posicao=self._posicao,
                )
            else:
                self._defesa = bot.defender(self.nivel, historico, self._rng)
        return self._estados(agora)

    def _lances_por_batedor(self) -> list[tuple[int, Lance]]:
        """Each kick of the match with the room's player who took it."""
        return [
            (self._sala(quem), lance)
            for (quem, _), lance in zip(self._disputa.cobrancas, self._lances, strict=True)
        ]

    def _depois_de_travar(self, agora: datetime) -> list[Evento]:
        if self._chute is None or self._defesa is None:
            return self._estados(agora)
        self._fase = "corrida"
        self._chute_em = agora + CORRIDA
        self._prazo = self._chute_em
        return [
            *self._estados(agora),
            self._evento(
                "cobranca_inicio",
                # the server's clock now, so the client can move `chute_em` to its own
                {"chute_em": self._chute_em.isoformat(), "agora": agora.isoformat()},
            ),
        ]

    def _chute_ao_acaso(self) -> Chute:
        alvo = (self._rng.randint(0, 1000), self._rng.randint(0, 1000))
        barra = self._rng.randint(0, 1000)
        if self.modo == "penaltis":
            return Chute(alvo=alvo, barra=barra)
        return Chute(
            alvo=alvo,
            barra=barra,
            trajetoria=self._rng.choice(TRAJETORIAS),
            curva=self._rng.uniform(-1, 1),
        )

    def _resolver(self, agora: datetime) -> list[Evento]:
        assert self._chute is not None and self._defesa is not None
        defesa = self._defesa
        if not self._jogadores[1 - self._batedor()].bot:
            defesa = Defesa(lado=defesa.lado, saida=bool(self._saida))
        lance = resolver(
            self._chute, defesa, self._rng, barreira=self._barreira, posicao=self._posicao
        )
        self._disputa.registrar(lance.resultado == "gol")
        self._lances.append(lance)
        self._fase = "resultado"
        self._prazo = agora + (RESULTADO_GOL if lance.resultado == "gol" else RESULTADO)
        if lance.chute.cavadinha:
            self._prazo += VOO_CAVADINHA_A_MAIS
        return [
            self._evento(
                "cobranca", {"lance": lance.model_dump(mode="json"), "placar": self._placar()}
            ),
            *self._estados(agora),
        ]

    # --- leitura ---

    def _papel(self, jogador: int) -> str | None:
        if len(self._jogadores) < 2 or self._fase in ("espera", "fim"):
            return None
        if self._fase == "resultado":  # the replay: the roles of the kick just taken
            batedor = self._sala(self._disputa.cobrancas[-1][0])
        else:
            batedor = self._batedor()
        return "batedor" if jogador == batedor else "goleiro"

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        travou = {"voce": False, "outro": False}
        escolha = None
        if self._fase in ("barreira", "escolha", "corrida", "voo"):
            meu, dele = (
                (self._chute, self._defesa) if papel == "batedor" else (self._defesa, self._chute)
            )
            travou = {"voce": meu is not None, "outro": dele is not None}
            if isinstance(meu, Chute):
                escolha = meu.model_dump(mode="json")
            elif isinstance(meu, Defesa):
                escolha = {"lado": meu.lado}
        return {
            "modo": self.modo,
            "chute_em": self._chute_em.isoformat() if self._chute_em else None,
            "posicao": self._posicao.model_dump() if self._posicao else None,
            "barreira": self._barreira.model_dump() if self._barreira else None,
            "travou": travou,
            "escolha": escolha,
            "ultimo": (
                self._lances[-1].model_dump(mode="json")
                if self._fase in ("resultado", "fim") and self._lances
                else None
            ),
        }

    def _sumula_jogo(self) -> dict:
        return {
            "modo": self.modo,
            "cobrancas": [
                {"batedor": quem, "resultado": lance.resultado, "onde": list(lance.onde)}
                for quem, lance in self._lances_por_batedor()
            ],
        }
