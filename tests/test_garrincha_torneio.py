"""The Garrincha's tournament: the Mano's `Torneio` running Garrincha rooms and bots' matches."""

import random
from datetime import UTC, datetime, timedelta

from geral.games.garrincha.sala import Sala
from geral.games.garrincha.torneio import JOGO, serie, simular
from geral.games.mano.torneio import PROXIMA_FASE, Torneio

T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)


def test_simular_dois_bots_termina_com_vencedor_e_sumula_valida():
    for seed in range(30):
        disputa, parte = simular(random.Random(seed))
        assert disputa.acabou() and disputa.vencedor() in (0, 1)
        posses = parte["posses"]
        assert [p["atacante"] for p in posses] == [quem for quem, _ in disputa.cobrancas]
        for p in posses:
            assert p["resultado"] in ("gol", "defesa", "fora", "trave", "roubada")
            assert 1 <= len(p["duelos"]) <= 2
            if p["resultado"] != "roubada":  # got past both
                assert len(p["duelos"]) == 2
        gols = [sum(g) for g in serie({"posses": posses})]
        assert tuple(gols) == disputa.placar()


def jogar(n: int, seed: int) -> tuple[Torneio, list]:
    t, eventos = 0.0, []
    torneio = Torneio("tor234", T0, random.Random(seed), JOGO)
    for i in range(n):
        jogador, _, ev = torneio.entrar(f"Pessoa {i}", T0, "flamengo")
        eventos += ev + torneio.conectou(jogador, T0)
    t += 1
    eventos += torneio.agir(0, {"tipo": "comecar"}, T0 + timedelta(seconds=t))
    for _ in range(3000):
        if torneio.foto(0, T0 + timedelta(seconds=t))["torneio"]["fase"] == "fim":
            break
        t += 1
        eventos += torneio.avancar(T0 + timedelta(seconds=t))  # choices lock at the deadline
    return torneio, eventos


def test_torneio_inteiro_com_salas_do_garrincha():
    torneio, eventos = jogar(3, seed=4)
    assert all(isinstance(c.sala, Sala) for c in torneio._confrontos if c.sala)
    chave = torneio.foto(0, T0)["torneio"]
    assert chave["fase"] == "fim" and chave["campeao"] is not None
    for jogo in chave["jogos"]:
        assert jogo["situacao"] in ("fim", "wo")
        assert [sum(s) for s in jogo["serie"]] == jogo["placar"]
    sumulas = {e.dados["sumula"]["id"]: e.dados["sumula"] for e in eventos if e.tipo == "fim"}
    assert "tor234-t" in sumulas
    assert all("posses" in s for i, s in sumulas.items() if i != "tor234-t")


def test_bot_contra_bot_vira_sumula_do_garrincha():
    torneio, eventos = Torneio("tor234", T0, random.Random(1), JOGO), []
    for i in range(5):
        jogador, _, ev = torneio.entrar(f"Pessoa {i}", T0, "flamengo")
        eventos += ev
    agora = T0 + timedelta(seconds=1)
    torneio.agir(0, {"tipo": "comecar"}, agora)
    agora += timedelta(seconds=1)
    for jogo in torneio.foto(0, agora)["torneio"]["jogos"]:  # the bots win their quartas
        humanos = [lado["jogador"] for lado in (jogo["a"], jogo["b"]) if not lado["bot"]]
        torneio.agir(humanos[-1], {"tipo": "sair"}, agora)
    eventos = torneio.avancar(agora + PROXIMA_FASE)
    sumulas = [e.dados["sumula"] for e in eventos if e.tipo == "fim"]
    assert sumulas and all("posses" in s and s["vencedor"] in (0, 1) for s in sumulas)
