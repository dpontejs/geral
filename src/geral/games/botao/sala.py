"""Rules of a Futebol de Botão room: pure, synchronous, with the clock injected.

A `SalaDeDois` where the selection is the team and then three idols, one of each style, and the
table's `Partida` takes the place of the `Disputa` (which only keeps the W.O.). A turn is `vez`: who
has it kicks in 20 s. The whole play is worked out at once and goes in one `lance` event; until it
has passed on the screens (the `lance` phase) the photo shows the score from before it, and the
play itself for who has just arrived. The bot's kick takes too long for the hub's loop: the hub
asks what to think about (`pensar`), does it in a thread and hands the kick back (`robo`).
"""

import random
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError

from geral.games.botao.mesa import (
    LIMITE,
    QUADROS_POR_SEGUNDO,
    Chute,
    Mesa,
    Partida,
    Quadro,
    jogar,
    nova_partida,
    passar_a_vez,
    vencedor,
)
from geral.games.estilos import POR_ID, da_semana
from geral.games.mano.tipos import Nivel
from geral.games.sala_de_dois import AUSENCIA, SalaDeDois
from geral.games.salas import ErroSala, Evento

TRIO = 3
TEMPO = timedelta(seconds=20)
APRESENTACAO = timedelta(seconds=2)  # who plays whom: there is no stadium to show
FESTA = timedelta(seconds=2)  # after a goal, before the next turn (or the end): time to celebrate
PARADAS = 6  # turns in a row nobody played: both are gone with the page open, the match is void
ESPERA_ROBO = (1.5, 3.5)  # seconds the bot looks at the table, as a person would
FORA = ("uniforme", "idolos")  # what the other games' seats have


def trilhas(quadros: list[Quadro]) -> dict[int, list[float]]:
    """Only the pieces that move, each one's x, y, x, y... frame by frame until it stops."""
    r = {}
    for peca, trilha in enumerate(zip(*quadros, strict=True)):
        n = len(trilha)
        while n > 1 and trilha[n - 1] == trilha[n - 2]:
            n -= 1
        if n > 1:
            r[peca] = [c for xy in trilha[:n] for c in xy]
    return r


def _emprestados(ids: list[str]) -> list[dict]:
    return [{"id": i, "estilo": POR_ID[i]["estilos"][0]} for i in ids]


class SalaBotao(SalaDeDois):
    EM_JOGO = ("vez", "lance")
    APRESENTACAO_CURTA = APRESENTACAO

    def __init__(self, id: str, bot: Nivel | None, agora: datetime, rng: random.Random) -> None:
        self._semana: list[str] = []
        self._n = 0  # the turn's number: an action for another one is late
        self._nova_partida()
        super().__init__(id, bot, agora, rng, selecao=True)

    def _acoes(self) -> dict[str, Callable[[int, dict, datetime], list[Evento]]]:
        return {"estilos": self._estilos, "chute": self._chute}

    def _nova_partida(self) -> None:
        self._escolhas: list[list[dict]] = [[], []]  # each one's idols: {"id", "estilo"}
        self._jogo: Partida | None = None  # as the screens show it
        self._depois: Partida | None = None  # and once the play has passed
        self._lance: dict | None = None  # the play passing
        self._gols: list[dict] = []
        self._chutes = 0
        self._paradas = 0
        self._robo_em: datetime | None = None
        self._robo_chute: Chute | None = None
        self._a_pensar = False
        self.interrompida = False  # a void match may still have its rematch

    # --- the team and the idols ---

    def _abrir_selecao(self, agora: datetime) -> list[Evento]:
        self._semana = da_semana(agora)
        return super()._abrir_selecao(agora)

    def _time(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """The base's, but each one goes on alone: unlocking a team touches nobody else."""
        self._na_selecao()
        if self._jogadores[jogador].pronto:
            raise ErroSala(409, "already ready")
        if dados["time"] is None:
            self._jogadores[jogador].escolheu = False
            return self._estados(agora)
        return super()._time(jogador, dados, agora)

    def _estilos(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        """The three idols; whose they are, the hub knows (`AcaoEstilos`)."""
        self._na_selecao()
        j = self._jogadores[jogador]
        if j.pronto:
            raise ErroSala(409, "already ready")
        if not j.escolheu:
            raise ErroSala(409, "the team comes first")
        idolos = dados["idolos"]
        if len(idolos) != TRIO or len({i["estilo"] for i in idolos}) != TRIO:
            raise ErroSala(422, "three idols, one of each style")
        self._escolhas[jogador] = idolos
        j.pronto = True
        if all(j.pronto for j in self._jogadores):
            return self._comecar_partida(agora)
        return self._estados(agora)

    def _comecar_partida(self, agora: datetime) -> list[Evento]:
        """Who did not choose in time plays with the week's first three; the bot, with any."""
        for j in self._jogadores:
            if not self._escolhas[j.id]:
                ids = self._rng.sample(self._semana, TRIO) if j.bot else self._semana[:TRIO]
                self._escolhas[j.id] = _emprestados(ids)
        a, b = (tuple(i["estilo"] for i in trio) for trio in self._escolhas)
        self._jogo = nova_partida((a, b), self._primeiro)
        return super()._comecar_partida(agora)

    def _foto_selecao(self, jogador: int) -> dict:
        return {
            "semana": self._semana,
            "escolha": self._escolhas[jogador] or None,
            "lados": [
                {
                    "cursor": j.time,
                    "time": j.time if j.escolheu else None,
                    "pronto": j.pronto,
                    "bot": j.bot,
                }
                for j in self._jogadores
            ],
        }

    # --- turns and plays ---

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        """The next turn, or the end when the last play decided the match."""
        assert self._jogo is not None
        if self._decidida():
            return self._fim(agora)
        self._fase = "vez"
        self._n += 1
        self._prazo = agora + TEMPO
        self._robo_chute = None
        self._a_pensar = self._jogadores[self._jogo.vez].bot
        if self._a_pensar:
            self._robo_em = agora + timedelta(seconds=self._rng.uniform(*ESPERA_ROBO))
        return self._estados(agora)

    def _decidida(self) -> bool:
        return self._jogo is not None and vencedor(self._jogo.gols, self._jogo.jogadas) is not None

    def _chute(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "vez", "chuta")
        if dados["vez"] != self._n:
            raise ErroSala(409, "another turn")
        assert self._prazo is not None
        if agora >= self._prazo:  # the loop's next step ends it
            raise ErroSala(409, "time is up")
        try:
            chute = Chute(**{k: dados[k] for k in ("botao", "angulo", "forca")})
        except ValidationError as erro:
            raise ErroSala(422, "kick out of bounds") from erro
        return self._chutar(chute, agora)

    def _chutar(self, chute: Chute, agora: datetime) -> list[Evento]:
        assert self._jogo is not None
        self._depois, lance = jogar(self._jogo, chute, self._rng)
        self._chutes += 1
        self._paradas = 0
        self._fase = "lance"
        self._prazo = agora + timedelta(seconds=(len(lance.quadros) - 1) / QUADROS_POR_SEGUNDO)
        if lance.gol is not None:
            self._prazo += FESTA
        self._lance = {
            "vez": self._n,
            "jogador": self._jogo.vez,
            "botao": chute.botao,
            "inicio": agora.isoformat(),
            "prazo": self._prazo.isoformat(),
            "quadros": len(lance.quadros),
            "trilhas": trilhas(lance.quadros),
            "gol": lance.gol,
            "de_novo": lance.de_novo,
        }
        return [self._evento("lance", {**self._lance, "agora": agora.isoformat()})]

    def _assentar(self) -> None:
        """The play has passed: the score and the table are the ones after it."""
        if self._lance is None:
            return
        lance, self._jogo = self._lance, self._depois
        self._lance = self._depois = None
        assert self._jogo is not None
        if lance["gol"] is not None:
            self._gols.append(
                {
                    "lado": lance["gol"],  # whose goal it is: not `por`'s in an own goal
                    "por": lance["jogador"],
                    "botao": lance["botao"],
                    "jogada": self._jogo.jogadas,
                }
            )

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        if self._fase == "lance":
            self._assentar()
        else:
            assert self._jogo is not None
            self._jogo = passar_a_vez(self._jogo)
            self._paradas += 1
            if self._paradas >= PARADAS and not self._decidida():
                return self._anular(agora)
        return self._comecar_jogada(agora)

    # --- the bot ---

    def pensar(self) -> tuple[int, Mesa, random.Random] | None:
        """The bot's turn to think about, once each: the turn, the table (frozen) and its luck."""
        if self._fase != "vez" or not self._a_pensar:
            return None
        self._a_pensar = False
        assert self._jogo is not None
        return self._n, self._jogo.mesa, random.Random(self._rng.getrandbits(64))

    def robo(self, vez: int, chute: Chute) -> None:
        """What it chose; too late for that turn, it is dropped."""
        if self._fase == "vez" and vez == self._n:
            self._robo_chute = chute

    def avancar(self, agora: datetime) -> list[Evento]:
        eventos = super().avancar(agora)
        if self._fase == "vez" and self._robo_chute is not None:
            assert self._robo_em is not None
            if agora >= self._robo_em:
                eventos += self._chutar(self._robo_chute, agora)
        return eventos

    # --- the end ---

    def _anular(self, agora: datetime) -> list[Evento]:
        """Nobody is playing: no winner, and it pays no one."""
        self.interrompida = True
        return self._fim(agora)

    def _wo(self, perdedor: int, agora: datetime) -> list[Evento]:
        """The base's, but only who is there wins it: with both away, whoever comes back within
        the same 30 s does, and with nobody the match is void."""
        outro = self._jogadores[1 - perdedor]
        ninguem = self.esta(perdedor) and not outro.bot and not outro.conexoes
        if ninguem and agora - outro.desde < AUSENCIA:
            return []
        self._assentar()  # leaving does not undo a goal already on its way
        if self._decidida():
            return self._fim(agora)
        return self._anular(agora) if ninguem else super()._wo(perdedor, agora)

    def _fim(self, agora: datetime) -> list[Evento]:
        self._assentar()
        return super()._fim(agora)

    def _vencedor(self) -> int | None:
        if self._decidida():
            assert self._jogo is not None
            return vencedor(self._jogo.gols, self._jogo.jogadas)
        return super()._vencedor()  # a W.O.

    def _placar(self) -> list[int]:
        return list(self._jogo.gols) if self._jogo else [0, 0]

    def _sumula_jogo(self) -> dict:
        return {
            "trios": self._escolhas,
            "gols": list(self._gols),
            "jogadas": self._jogo.jogadas if self._jogo else 0,
            "chutes": self._chutes,  # without the turns that ran out
        }

    # --- the photo ---

    def _papel(self, jogador: int) -> str | None:
        if self._fase != "vez" or self._jogo is None:
            return None
        return "chuta" if jogador == self._jogo.vez else "espera"

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        jogo = self._jogo
        return {
            "vez": self._n,
            "da_vez": jogo.vez if jogo and self._fase in self.EM_JOGO else None,
            "jogadas": jogo.jogadas if jogo else 0,
            "gol_de_ouro": jogo is not None and jogo.jogadas >= LIMITE,
            "mesa": jogo.mesa.posicoes if jogo else None,
            "trios": self._escolhas if jogo else None,  # secret until both have chosen
            "gols": list(self._gols),
            "lance": self._lance,
        }

    def foto(self, jogador: int, agora: datetime) -> dict:
        foto = super().foto(jogador, agora)
        if "serie" not in foto:  # a request waiting, or the stands (`projecao` came from here)
            return foto
        del foto["serie"]
        return {
            **foto,
            "jogadores": [{k: v for k, v in j.items() if k not in FORA} for j in foto["jogadores"]],
        }

    def projecao(self, agora: datetime) -> dict:
        foto = super().projecao(agora)
        selecao = foto["selecao"]
        return {**foto, "selecao": selecao and {**selecao, "escolha": None}}
