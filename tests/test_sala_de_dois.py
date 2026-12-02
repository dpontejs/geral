"""The two-player room (games/sala_de_dois.py) with a toy game: whoever's turn picks a number."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.sala_de_dois import AUSENCIA, PRAZO_ESCOLHA, SalaDeDois
from geral.games.salas import ErroSala, Evento

T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)


class Par(SalaDeDois):
    """An even number scores; the deadline picks an odd one."""

    EM_JOGO = ("vez",)

    def __init__(self, *args) -> None:
        self.novas = 0
        super().__init__(*args)

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        self._fase = "vez"
        self._prazo = agora + PRAZO_ESCOLHA
        if self._jogadores[self._da_vez()].bot:
            return self._marcar(self._da_vez(), {"n": 2}, agora)
        return self._estados(agora)

    def _acoes(self):
        return {"numero": self._numero}

    def _numero(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._exigir(jogador, "vez", "vez")
        return self._marcar(jogador, dados, agora)

    def _marcar(self, jogador: int, dados: dict, agora: datetime) -> list[Evento]:
        self._disputa.registrar(dados["n"] % 2 == 0)
        if self._disputa.acabou():
            return self._fim(agora)
        return self._comecar_jogada(agora)

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        return self._marcar(self._da_vez(), {"n": 1}, agora)

    def _nova_partida(self) -> None:
        self.novas += 1

    def _papel(self, jogador: int) -> str | None:
        if len(self._jogadores) < 2 or self._fase != "vez":
            return None
        return "vez" if jogador == self._da_vez() else "espera"

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        return {"jogo": "par"}

    def _sumula_jogo(self) -> dict:
        return {"jogo": "par"}


def _sala(bot=None) -> Par:
    return Par("abc123", bot, T0, random.Random(1))


def test_base_entra_com_bot_e_comeca():
    sala = _sala("facil")
    jogador, token, eventos = sala.entrar("Ana", T0, "flamengo")
    assert jogador == 0 and sala.jogador(token) == 0 and sala.cheia()
    foto = sala.foto(0, T0)
    assert foto["fase"] == "vez" and foto["jogo"] == "par"
    assert foto["jogadores"][1]["bot"] and foto["jogadores"][1]["time"] != "flamengo"


def test_base_wo_por_ausencia():
    sala = _sala()
    sala.entrar("Ana", T0, "flamengo")
    sala.entrar("Bia", T0, "abc")
    sala.conectou(0, T0)  # Bia never opens the events: she loses after AUSENCIA
    eventos = sala.avancar(T0 + AUSENCIA)
    fim = next(e for e in eventos if e.tipo == "fim")
    assert fim.dados["sumula"]["wo"] and fim.dados["sumula"]["vencedor"] == 0
    assert fim.dados["sumula"]["jogo"] == "par"


def test_base_revanche_chama_nova_partida():
    sala = _sala("facil")
    _, token, _ = sala.entrar("Ana", T0, "flamengo")
    agora = T0
    while sala.sumula() is None:  # the human always loses by deadline, the bot scores
        agora += PRAZO_ESCOLHA
        sala.avancar(agora)
    agora += timedelta(seconds=1)
    sala.agir(0, {"tipo": "revanche"}, agora)
    assert sala.novas == 1
    assert sala.foto(0, agora)["partida"] == 2


def test_base_acao_desconhecida_422():
    sala = _sala("facil")
    sala.entrar("Ana", T0, "flamengo")
    with pytest.raises(ErroSala) as erro:
        sala.agir(0, {"tipo": "voar"}, T0)
    assert erro.value.status == 422
