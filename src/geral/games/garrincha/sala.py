"""Rules of a Garrincha room: pure, synchronous, with the clock injected.

Two players (or one and the bot) take turns attacking from midfield. A possession goes through
`duelo` (both lock in secret: the attacker's dribble, the defender's tackle) → `drible` (the
duel on screen) → a second duel → `chute` (both lock: the attacker's aim and bar, the defender's
keeper side) → `resultado` (the finish on screen) → the next possession, or `fim`. A won ball
goes from `drible` straight to the next possession. Nobody sees the other's choice before the
`duelo` or `finalizacao` event.
"""

import random
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import get_args

from pydantic import ValidationError

from geral.games.garrincha import bot
from geral.games.garrincha.regras import (
    chegou_limpo,
    duelar,
    fase_da_posse,
    finalizar,
    zagueiros_no_chute,
)
from geral.games.garrincha.tipos import Bote, Drible, Duelo, Posse, Zagueiro
from geral.games.mano.tipos import Chute, Lado, Lance, Nivel
from geral.games.sala_de_dois import PRAZO_ESCOLHA, SalaDeDois
from geral.games.salas import ErroSala, Evento

DRIBLE = timedelta(seconds=2.5)  # a duel on screen before the next phase
CORRIDA = timedelta(seconds=2.5)  # from both locked to the strike (`chute_em`)
VOO = timedelta(milliseconds=600)  # the ball's flight
RESULTADO = timedelta(seconds=3)  # the finish on screen before the next possession
# after a goal, longer: the scorer's celebration (dev, 2026-12-02: it took the replay's place)
RESULTADO_GOL = timedelta(seconds=4)
DRIBLES: tuple[Drible, ...] = get_args(Drible)
BOTES: tuple[Bote, ...] = get_args(Bote)
LADOS: tuple[Lado, ...] = ("esquerda", "fica", "direita")
EM_JOGO = ("duelo", "drible", "chute", "resultado")

__all__ = ["CORRIDA", "DRIBLE", "PRAZO_ESCOLHA", "RESULTADO", "RESULTADO_GOL", "VOO", "Sala"]


class Sala(SalaDeDois):
    EM_JOGO = EM_JOGO

    def __init__(
        self,
        id: str,
        bot: Nivel | None,
        agora: datetime,
        rng: random.Random,
        selecao: bool = False,
        apelido_bot: str | None = None,
        time_bot: str | None = None,
    ) -> None:
        self._posses: list[Posse] = []  # the match's finished possessions, in order
        self._atacante = 0  # the room's player attacking in the current possession
        self._duelos: list[Duelo] = []  # the current possession's resolved duels
        self._drible: Drible | None = None
        self._bote: Bote | None = None
        self._chute: Chute | None = None
        self._lado: Lado | None = None
        self._lance: Lance | None = None  # the current possession's finish
        self._chute_em: datetime | None = None
        self._bloqueio: list[Zagueiro] = []  # the defenders in front of the finish
        super().__init__(id, bot, agora, rng, apelido_bot, time_bot, selecao)

    def _acoes(self) -> dict[str, Callable[[int, dict, datetime], list[Evento]]]:
        return {
            "drible": self._driblar,
            "bote": self._marcar,
            "chute": self._chutar,
            "defesa": self._defender,
        }

    def _nova_partida(self) -> None:
        self._posses = []

    # --- posse ---

    def _apresentar(self, agora: datetime) -> list[Evento]:
        # who attacks first, already: the presentation shows him with the ball, dressed
        self._atacante = self._da_vez()
        return super()._apresentar(agora)

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        self._atacante = self._da_vez()
        self._duelos = []
        self._lance = None
        self._chute_em = None
        self._bloqueio = []
        return self._ir_ao_duelo(agora)

    def _ir_ao_duelo(self, agora: datetime) -> list[Evento]:
        self._fase = "duelo"
        self._prazo = agora + PRAZO_ESCOLHA
        self._drible = self._bote = None
        if self.nivel is not None:  # the bot (player 1) locks at once, reading the human
            if self._atacante == 1:
                botes = [d.bote for d in self._duelos_de(atacante=1)]
                self._drible = bot.driblar(self.nivel, botes, self._rng)
            else:
                dribles = [d.drible for d in self._duelos_de(atacante=0)]
                self._bote = bot.marcar(self.nivel, dribles, self._rng)
        return self._estados(agora)

    def _ir_ao_chute(self, agora: datetime) -> list[Evento]:
        self._fase = "chute"
        self._prazo = agora + PRAZO_ESCOLHA
        self._chute = self._lado = None
        self._bloqueio = zagueiros_no_chute(self._duelos, self._rng)
        if self.nivel is not None:
            # the past finishes where the human held the role the bot faces now
            chutes = self._finalizacoes_de(atacante=self._atacante)
            if self._atacante == 1:
                self._chute = bot.chutar(self.nivel, chutes, self._rng)
            else:
                self._lado = bot.defender(self.nivel, chutes, self._rng)
        return self._estados(agora)

    def _duelos_de(self, atacante: int) -> list[Duelo]:
        """Every duel of the match (finished possessions and the current one) by that attacker."""
        duelos = [d for p in self._posses if p.atacante == atacante for d in p.duelos]
        return duelos + (self._duelos if self._atacante == atacante else [])

    def _finalizacoes_de(self, atacante: int) -> list[Lance]:
        return [p.chute for p in self._posses if p.atacante == atacante and p.chute is not None]

    # --- ações ---

    def _driblar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "duelo", "atacante")
        if self._drible is not None:
            raise ErroSala(409, "already locked")
        if dados.get("drible") not in DRIBLES:
            raise ErroSala(422, "invalid dribble")
        self._drible = dados["drible"]
        return self._depois_do_duelo(agora)

    def _marcar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "duelo", "defensor")
        if self._bote is not None:
            raise ErroSala(409, "already locked")
        if dados.get("bote") not in BOTES:
            raise ErroSala(422, "invalid tackle")
        self._bote = dados["bote"]
        return self._depois_do_duelo(agora)

    def _chutar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "chute", "atacante")
        if self._chute is not None:
            raise ErroSala(409, "already locked")
        try:
            self._chute = Chute(alvo=dados.get("alvo"), barra=dados.get("barra"))
        except ValidationError as erro:
            raise ErroSala(422, "invalid kick") from erro
        return self._depois_do_chute(agora)

    def _defender(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "chute", "defensor")
        if self._lado is not None:
            raise ErroSala(409, "already locked")
        if dados.get("lado") not in LADOS:
            raise ErroSala(422, "invalid side")
        self._lado = dados["lado"]
        return self._depois_do_chute(agora)

    # --- resolução ---

    def _depois_do_duelo(self, agora: datetime) -> list[Evento]:
        if self._drible is None or self._bote is None:
            return self._estados(agora)
        passagem = duelar(self._drible, self._bote)
        self._duelos.append(Duelo(drible=self._drible, bote=self._bote, passagem=passagem))
        self._fase = "drible"
        self._prazo = agora + DRIBLE
        return [
            self._evento(
                "duelo",
                {
                    "duelo": self._duelos[-1].model_dump(),
                    "posse": len(self._posses) + 1,
                    "duelos": [d.model_dump() for d in self._duelos],
                },
            ),
            *self._estados(agora),
        ]

    def _depois_do_chute(self, agora: datetime) -> list[Evento]:
        if self._chute is None or self._lado is None:
            return self._estados(agora)
        self._lance = finalizar(self._chute, self._lado, self._duelos, self._rng, self._bloqueio)
        self._chute_em = agora + CORRIDA
        self._registrar()
        self._fase = "resultado"
        pausa = RESULTADO_GOL if self._lance.resultado == "gol" else RESULTADO
        self._prazo = self._chute_em + VOO + pausa
        return [
            self._evento(
                "finalizacao",
                {
                    "lance": self._lance.model_dump(mode="json"),
                    "placar": self._placar(),
                    # the server's clock now, so the client can move `chute_em` to its own
                    "chute_em": self._chute_em.isoformat(),
                    "agora": agora.isoformat(),
                },
            ),
            *self._estados(agora),
        ]

    def _registrar(self) -> None:
        """The possession into the match: a goal only from a finish that went in."""
        self._posses.append(
            Posse(atacante=self._atacante, duelos=list(self._duelos), chute=self._lance)
        )
        self._disputa.registrar(self._lance is not None and self._lance.resultado == "gol")

    def _seguir(self, agora: datetime) -> list[Evento]:
        return self._fim(agora) if self._disputa.acabou() else self._comecar_jogada(agora)

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        if self._fase == "duelo":
            self._drible = self._drible or self._rng.choice(DRIBLES)
            self._bote = self._bote or self._rng.choice(BOTES)
            return self._depois_do_duelo(agora)
        if self._fase == "drible":
            proxima = fase_da_posse(self._duelos)
            if proxima == "duelo":
                return self._ir_ao_duelo(agora)
            if proxima == "chute":
                return self._ir_ao_chute(agora)
            self._registrar()  # the ball was won
            return self._seguir(agora)
        if self._fase == "chute":
            if self._chute is None:
                alvo = (self._rng.randint(0, 1000), self._rng.randint(0, 1000))
                self._chute = Chute(alvo=alvo, barra=self._rng.randint(0, 1000))
            self._lado = self._lado or self._rng.choice(LADOS)
            return self._depois_do_chute(agora)
        if self._fase == "resultado":
            return self._seguir(agora)
        raise AssertionError(f"no deadline in {self._fase}")

    # --- leitura ---

    def _papel(self, jogador: int) -> str | None:
        if len(self._jogadores) < 2 or self._fase in ("espera", "fim"):
            return None
        return "atacante" if jogador == self._atacante else "defensor"

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        travou = {"voce": False, "outro": False}
        escolha = None
        if self._fase in ("duelo", "chute"):
            if self._fase == "duelo":
                ataque, defesa = (
                    ({"drible": self._drible} if self._drible else None),
                    ({"bote": self._bote} if self._bote else None),
                )
            else:
                ataque = (
                    self._chute.model_dump(mode="json", include={"alvo", "barra"})
                    if self._chute
                    else None
                )
                defesa = {"lado": self._lado} if self._lado else None
            meu, dele = (ataque, defesa) if papel == "atacante" else (defesa, ataque)
            travou = {"voce": meu is not None, "outro": dele is not None}
            escolha = meu
        em_posse = self._fase in EM_JOGO
        # (in the presentation too: the page dresses the men and gives the ball before the pan)
        atacante = self._atacante if em_posse or self._fase == "apresentacao" else None
        return {
            "posse": len(self._posses) + (0 if self._fase in ("resultado", "fim") else 1),
            "atacante": atacante,
            "duelos": [d.model_dump() for d in self._duelos] if em_posse else [],
            "limpo": chegou_limpo(self._duelos) if self._fase in ("chute", "resultado") else None,
            "chute_em": self._chute_em.isoformat() if self._chute_em else None,
            "bloqueio": (
                [z.model_dump() for z in self._bloqueio]
                if self._fase in ("chute", "resultado")
                else []
            ),
            "travou": travou,
            "escolha": escolha,
            "ultimo": (
                self._lance.model_dump(mode="json")
                if self._fase in ("resultado", "fim") and self._lance
                else None
            ),
        }

    def _sumula_jogo(self) -> dict:
        return {
            "posses": [
                {
                    "atacante": p.atacante,
                    "duelos": [d.model_dump() for d in p.duelos],
                    "resultado": p.chute.resultado if p.chute else "roubada",
                }
                for p in self._posses
            ]
        }
