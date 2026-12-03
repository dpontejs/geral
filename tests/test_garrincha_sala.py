"""The Garrincha's room: possessions of two dribble duels and a finish, in secret, on a clock."""

import random
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.garrincha import sala as sala_mod
from geral.games.garrincha.sala import CORRIDA, DRIBLE, RESULTADO_GOL, VOO, Sala
from geral.games.garrincha.tipos import Zagueiro
from geral.games.sala_de_dois import AUSENCIA, PRAZO_ESCOLHA
from geral.games.salas import ErroSala

T0 = datetime(2026, 12, 2, 21, 0, tzinfo=UTC)
PASSO = timedelta(seconds=1)  # past the actions' rate limit
GOL = {"alvo": [150, 300], "barra": 500}  # left third, low, mid bar: only "esquerda" saves it


@pytest.fixture(autouse=True)
def ana_ataca_primeiro(monkeypatch):
    monkeypatch.setattr(Sala, "_sortear_primeiro", lambda self: 0)


@pytest.fixture(autouse=True)
def zagueiros_longe_do_gol(monkeypatch):
    """The defenders at the finish stand on the right, away from GOL's low left aim."""
    monkeypatch.setattr(
        sala_mod,
        "zagueiros_no_chute",
        lambda duelos, rng: [Zagueiro(x=850, d=5)] * (len(duelos) - 1),
    )


class Jogo:
    def __init__(self, bot=None) -> None:
        self.agora = T0
        self.sala = Sala("sala01", bot, T0, random.Random(1))
        self.eventos: list = []
        self.eventos += self.sala.entrar("Ana", T0, "flamengo")[2]
        if bot is None:
            self.eventos += self.sala.entrar("Bia", T0, "abc")[2]
        for jogador in (0, 1):  # both with the events open: no W.O. while the clock runs
            self.sala.conectou(jogador, T0)

    def andar(self, delta: timedelta) -> list:
        self.agora += delta
        novos = self.sala.avancar(self.agora)
        self.eventos += novos
        return novos

    def agir(self, jogador: int, tipo: str, **dados) -> list:
        self.agora += PASSO
        novos = self.sala.agir(jogador, {"tipo": tipo, **dados}, self.agora)
        self.eventos += novos
        return novos

    def atacante(self) -> int:
        return 0 if self.sala.foto(0, self.agora)["papel"] == "atacante" else 1

    def duelo(self, drible: str, bote: str) -> dict:
        a = self.atacante()
        self.agir(a, "drible", drible=drible)
        evento = next(e for e in self.agir(1 - a, "bote", bote=bote) if e.tipo == "duelo")
        self.andar(DRIBLE)
        return evento.dados

    def posse(self, gol: bool) -> None:
        if not gol:
            self.duelo("esquerda", "esquerda")
            return
        self.duelo("esquerda", "direita")
        self.duelo("caneta", "esquerda")
        a = self.atacante()
        self.agir(a, "chute", **GOL)
        self.agir(1 - a, "defesa", lado="direita")
        self.andar(CORRIDA + VOO + RESULTADO_GOL)

    def foto(self, jogador: int) -> dict:
        return self.sala.foto(jogador, self.agora)


def test_posse_completa_com_gol():
    j = Jogo()
    primeiro = j.duelo("esquerda", "direita")
    assert primeiro["duelo"] == {"drible": "esquerda", "bote": "direita", "passagem": "limpo"}
    j.duelo("caneta", "direita")
    assert j.foto(0)["fase"] == "chute" and j.foto(0)["limpo"] is True
    j.agir(0, "chute", **GOL)
    fin = next(e for e in j.agir(1, "defesa", lado="direita") if e.tipo == "finalizacao")
    assert fin.dados["lance"]["resultado"] == "gol"
    assert fin.dados["placar"] == [1, 0]
    assert datetime.fromisoformat(fin.dados["chute_em"]) == j.agora + CORRIDA
    j.andar(CORRIDA + VOO + RESULTADO_GOL)
    assert j.foto(1)["papel"] == "atacante"  # Bia's turn


def test_chute_tem_zagueiros_na_foto():
    j = Jogo()
    assert j.foto(0)["bloqueio"] == []
    j.duelo("esquerda", "direita")
    j.duelo("caneta", "direita")
    assert j.foto(0)["bloqueio"] == j.foto(1)["bloqueio"] == [{"x": 850, "d": 5}]
    j.agir(0, "chute", alvo=[850, 100], barra=500)
    fin = next(e for e in j.agir(1, "defesa", lado="esquerda") if e.tipo == "finalizacao")
    assert fin.dados["lance"]["resultado"] == "barreira"
    assert j.foto(0)["fase"] == "resultado" and j.foto(0)["bloqueio"] == [{"x": 850, "d": 5}]


def test_roubo_passa_a_vez():
    j = Jogo()
    dados = j.duelo("direita", "direita")
    assert dados["duelo"]["passagem"] == "rouba"
    foto = j.foto(0)
    assert foto["papel"] == "defensor" and foto["fase"] == "duelo"
    assert foto["serie"] == [[False], []]


def test_escolha_e_secreta():
    j = Jogo()
    j.agir(0, "drible", drible="caneta")
    defensor = j.foto(1)
    assert defensor["travou"] == {"voce": False, "outro": True}
    assert defensor["escolha"] is None
    assert j.foto(0)["escolha"] == {"drible": "caneta"}
    assert not any(e.tipo == "duelo" for e in j.eventos)


def test_acao_fora_de_fase():
    j = Jogo()
    for jogador, tipo, dados in [
        (1, "defesa", {"lado": "fica"}),
        (0, "chute", GOL),
        (1, "drible", {"drible": "caneta"}),
        (0, "bote", {"bote": "de_pe"}),
    ]:
        with pytest.raises(ErroSala) as erro:
            j.agir(jogador, tipo, **dados)
        assert erro.value.status == 409
    with pytest.raises(ErroSala) as erro:
        j.agir(0, "drible", drible="pedalada")
    assert erro.value.status == 422
    assert j.foto(0)["travou"] == {"voce": False, "outro": False}


def test_prazo_completa_o_que_falta():
    j = Jogo()
    j.agir(1, "bote", bote="de_pe")
    duelo = next(e for e in j.andar(PRAZO_ESCOLHA) if e.tipo == "duelo")
    assert duelo.dados["duelo"]["bote"] == "de_pe"
    assert duelo.dados["duelo"]["drible"] in ("esquerda", "direita", "caneta")


def test_bot_dificil_le_o_humano_na_sala():
    """After Ana nutmegs twice, the hard bot marking her next duel mostly stays on its feet."""
    botes = Counter()
    for semente in range(60):
        sala = Sala("sala01", "dificil", T0, random.Random(semente))
        sala.entrar("Ana", T0, "flamengo")
        sala.conectou(0, T0)
        agora, canetas = T0, 0
        while sala.sumula() is None:
            foto = sala.foto(0, agora)
            agora += PASSO
            if foto["fase"] == "duelo" and foto["papel"] == "atacante":
                if canetas >= 2:
                    botes[sala._bote] += 1  # locked by the bot when the duel began
                    break
                sala.agir(0, {"tipo": "drible", "drible": "caneta"}, agora)
                canetas += 1
            elif foto["fase"] == "chute" and foto["papel"] == "atacante":
                sala.agir(0, {"tipo": "chute", **GOL}, agora)
            else:
                sala.avancar(agora + PRAZO_ESCOLHA)
                agora += PRAZO_ESCOLHA
    assert sum(botes.values()) >= 40
    assert botes["de_pe"] >= 0.7 * sum(botes.values())


def test_wo_no_meio_da_posse():
    j = Jogo()
    j.posse(gol=True)
    j.duelo("esquerda", "direita")  # Bia attacking, one duel in
    j.sala.desconectou(0, j.agora)  # Ana's tab closes
    fim = next(e for e in j.andar(AUSENCIA) if e.tipo == "fim")
    sumula = fim.dados["sumula"]
    assert sumula["wo"] and sumula["vencedor"] == 1
    assert [p["resultado"] for p in sumula["posses"]] == ["gol"]


def test_revanche_recomeca():
    j = Jogo()
    for _ in range(3):
        j.posse(gol=True)  # Ana scores her 3
        j.posse(gol=False)
    assert j.sala.sumula() is not None
    j.agir(0, "revanche")
    j.agir(1, "revanche")
    foto = j.foto(0)
    assert foto["partida"] == 2 and foto["fase"] == "duelo"
    assert foto["serie"] == [[], []] and foto["duelos"] == []


def test_cinco_posses_e_morte_subita():
    j = Jogo()
    for _ in range(10):
        j.posse(gol=False)
    assert j.sala.sumula() is None and j.foto(0)["placar"] == [0, 0]
    j.posse(gol=True)  # Ana, the 6th: sudden death
    j.posse(gol=False)
    sumula = j.sala.sumula()
    assert sumula is not None and sumula["vencedor"] == 0 and sumula["placar"] == [1, 0]
    assert len(sumula["posses"]) == 12
    assert sumula["posses"][-1] == {
        "atacante": 1,
        "duelos": [{"drible": "esquerda", "bote": "esquerda", "passagem": "rouba"}],
        "resultado": "roubada",
    }


def test_modulo_exporta_os_tempos():
    assert DRIBLE.total_seconds() == 2.5 and sala_mod.PRAZO_ESCOLHA == PRAZO_ESCOLHA


def test_bot_dificil_le_os_chutes_do_humano():
    """Ana always aims at the left third: the hard bot keeping her finishes dives left."""
    lados = Counter()
    for semente in range(40):
        sala = Sala("sala01", "dificil", T0, random.Random(semente))
        sala.entrar("Ana", T0, "flamengo")
        sala.conectou(0, T0)
        agora, chutes = T0, 0
        ana = random.Random(1000 + semente)  # her dribbles at random: the bot can't read them
        while sala.sumula() is None:
            foto = sala.foto(0, agora)
            agora += PASSO
            if foto["papel"] == "atacante" and foto["fase"] == "duelo":
                drible = ana.choice(("esquerda", "direita", "caneta"))
                sala.agir(0, {"tipo": "drible", "drible": drible}, agora)
            elif foto["papel"] == "atacante" and foto["fase"] == "chute":
                if chutes >= 1:
                    lados[sala._lado] += 1  # locked by the bot when the finish began
                sala.agir(0, {"tipo": "chute", "alvo": [150, 300], "barra": 500}, agora)
                chutes += 1
            else:
                sala.avancar(agora + PRAZO_ESCOLHA)
                agora += PRAZO_ESCOLHA
    assert sum(lados.values()) >= 20
    assert lados["esquerda"] >= 0.65 * sum(lados.values())


@pytest.mark.apresentacao
def test_apresentacao_ja_diz_quem_ataca_para_vestir_os_bonecos():
    # bug (dev, 2026-12-03): in the presentation the men wore white or the last match's kits:
    # the photo had no attacker, so the page could not dress them
    from geral.games.sala_de_dois import APRESENTACAO

    jogo = Jogo()
    foto = jogo.sala.foto(0, jogo.agora)
    assert foto["fase"] == "apresentacao"
    assert foto["atacante"] == 0  # Ana attacks first (ana_ataca_primeiro)
    assert foto["posse"] == 1
    jogo.andar(APRESENTACAO + timedelta(milliseconds=100))
    depois = jogo.sala.foto(0, jogo.agora)
    assert depois["fase"] == "duelo"
    assert (depois["atacante"], depois["posse"]) == (foto["atacante"], foto["posse"])


@pytest.mark.apresentacao
def test_apresentacao_mostra_a_posse_de_quem_ataca_primeiro(monkeypatch):
    # bug (dev, 2026-12-03): the presentation showed the ball with the wrong man; Bia first
    from geral.games.sala_de_dois import APRESENTACAO

    monkeypatch.setattr(Sala, "_sortear_primeiro", lambda self: 1)
    jogo = Jogo()
    antes = [jogo.sala.foto(j, jogo.agora) for j in (0, 1)]
    assert antes[0]["fase"] == "apresentacao"
    jogo.andar(APRESENTACAO + timedelta(milliseconds=100))
    depois = [jogo.sala.foto(j, jogo.agora) for j in (0, 1)]
    assert depois[1]["papel"] == "atacante"
    assert [f["papel"] for f in antes] == [f["papel"] for f in depois]
    assert antes[0]["atacante"] == depois[0]["atacante"] == 1
