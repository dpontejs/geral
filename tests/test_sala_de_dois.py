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


# --- sala privada: o anfitrião aprova quem entra; sala pública: lista de salas abertas ---


def _privada() -> tuple[Par, str]:
    sala = _sala()
    _, token, _ = sala.entrar("Ana", T0, "flamengo")
    return sala, token


def test_pedido_espera_o_anfitriao_e_entra_quando_aceito():
    sala, _ = _privada()
    pedido, token, eventos = sala.pedir("Bia", T0, "abc")
    assert pedido == 1 and sala.jogador(token) == 1 and sala.esta(1)
    assert not sala.cheia()
    assert {e.para for e in eventos} == {0, 1}
    assert sala.foto(1, T0) | {"seq": 0} == {
        "seq": 0,
        "voce": 1,
        "fase": "pedido",
        "agora": T0.isoformat(),
        "apelido": "Bia",
        "anfitriao": "Ana",
        "publica": False,
    }
    assert sala.foto(0, T0)["pedido"] == {"apelido": "Bia", "time": "abc", "time_nome": "ABC"}
    with pytest.raises(ErroSala) as erro:
        sala.agir(1, {"tipo": "numero", "n": 2}, T0)
    assert erro.value.status == 409  # a request waiting acts on nothing
    eventos = sala.agir(0, {"tipo": "aceitar"}, T0)
    assert sala.cheia() and sala.foto(1, T0)["fase"] == "vez"
    assert {e.para for e in eventos} == {0, 1}
    assert sala.foto(0, T0)["pedido"] is None


def test_recusado_sai_e_outro_pode_pedir():
    sala, _ = _privada()
    _, token, _ = sala.pedir("Bia", T0, "abc")
    eventos = sala.agir(0, {"tipo": "recusar"}, T0)
    assert [e.tipo for e in eventos if e.para == 1] == ["recusado"]
    assert not sala.esta(1)
    with pytest.raises(ErroSala) as erro:
        sala.jogador(token)
    assert erro.value.status == 403
    assert sala.pedir("Cris", T0, "abc")[0] == 1


def test_um_pedido_por_vez_e_so_o_anfitriao_responde():
    sala, _ = _privada()
    with pytest.raises(ErroSala) as erro:
        sala.agir(0, {"tipo": "aceitar"}, T0)
    assert erro.value.status == 409  # nobody asked
    sala.pedir("Bia", T0, "abc")
    with pytest.raises(ErroSala) as erro:
        sala.pedir("Cris", T0, "abc")
    assert erro.value.status == 409
    with pytest.raises(ErroSala) as erro:
        sala.pedir("Ana", T0, "abc")  # the host's nickname is taken
    assert erro.value.status in (409, 422)


def test_pedido_sem_conexao_cai():
    sala, _ = _privada()
    sala.conectou(0, T0)
    sala.pedir("Bia", T0, "abc")
    sala.conectou(1, T0)
    sala.desconectou(1, T0)
    assert sala.avancar(T0 + AUSENCIA - timedelta(seconds=1)) == []
    eventos = sala.avancar(T0 + AUSENCIA)
    assert not sala.esta(1) and {e.para for e in eventos} == {0}


def test_aceito_herda_a_conexao_do_pedido():
    sala, _ = _privada()
    sala.conectou(0, T0)
    sala.pedir("Bia", T0, "abc")
    sala.conectou(1, T0)  # the request's events tab becomes the player's
    sala.agir(0, {"tipo": "aceitar"}, T0)
    assert sala.foto(0, T0)["jogadores"][1]["presente"]


def test_na_lista_so_publica_esperando_gente():
    sala, _ = _privada()
    assert sala.na_lista() is None  # private
    publica = _sala()
    publica.publica = True
    assert publica.na_lista() is None  # nobody in it yet
    publica.entrar("Ana", T0, "flamengo")
    assert publica.na_lista() == {"anfitriao": "Ana", "time": "Flamengo"}
    assert publica.foto(0, T0)["publica"] is True
    publica.entrar("Bia", T0, "abc")  # full: the match is on, to watch
    assert publica.na_lista() == {"anfitriao": "Ana × Bia", "time": None, "assistir": True}
    com_bot = _sala("facil")
    com_bot.publica = True
    com_bot.entrar("Ana", T0, "flamengo")
    assert com_bot.na_lista() is None


# --- chat ---


def _dupla() -> Par:
    sala = _sala()
    sala.entrar("Ana", T0, "flamengo")
    sala.entrar("Bia", T0, "abc")
    return sala


def test_chat_vai_para_todos_com_apelido():
    sala = _dupla()
    eventos = sala.agir(1, {"tipo": "chat", "texto": "  boa sorte "}, T0)
    assert [(e.tipo, e.para) for e in eventos] == [("chat", None)]
    assert eventos[0].dados["jogador"] == 1 and eventos[0].dados["apelido"] == "Bia"
    assert eventos[0].dados["texto"] == "boa sorte"


def test_chat_nao_gasta_a_vez_de_agir():
    sala = _dupla()
    sala.agir(0, {"tipo": "chat", "texto": "vai"}, T0)
    with pytest.raises(ErroSala) as erro:  # the chat's own limit
        sala.agir(0, {"tipo": "chat", "texto": "de novo"}, T0 + timedelta(seconds=0.5))
    assert erro.value.status == 429
    sala.agir(0, {"tipo": "chat", "texto": "agora sim"}, T0 + timedelta(seconds=1))


def test_chat_com_palavrao_so_volta_para_quem_mandou():
    sala = _dupla()
    eventos = sala.agir(0, {"tipo": "chat", "texto": "que merda"}, T0)
    assert [(e.tipo, e.para) for e in eventos] == [("chat", 0)]


@pytest.mark.parametrize("texto", ["", "   ", "x" * 201, None])
def test_chat_invalido_422(texto):
    sala = _dupla()
    with pytest.raises(ErroSala) as erro:
        sala.agir(0, {"tipo": "chat", "texto": texto}, T0)
    assert erro.value.status == 422
