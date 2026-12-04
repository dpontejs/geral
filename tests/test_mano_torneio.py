"""The Mano a Mano tournament: a knockout of 3 to 16 people, one Mano room per match.

The clock is injected: `Copa.andar` moves it and runs the tournament's `avancar`, as the hub's loop.
"""

import random
from datetime import UTC, datetime, timedelta

import pytest

from geral.games.mano.sala import CORRIDA, FOLGA, JANELA, Sala
from geral.games.mano.times import ESCUDOS, TIMES
from geral.games.mano.torneio import PROXIMA_FASE, Torneio, sortear, tamanho_da_chave
from geral.games.sala_de_dois import AUSENCIA, validar_apelido
from geral.games.salas import ErroSala, Evento

# past the run-up and the keeper's exit window (sala.py), whatever they are tuned to
DEPOIS_DA_JANELA = (CORRIDA + JANELA + FOLGA).total_seconds() + 0.1

T0 = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)
NOMES = [f"Pessoa {i}" for i in range(17)]
SLUGS = list(TIMES)


class Copa:
    """A tournament with `n` people in, each with an events tab open."""

    def __init__(self, n: int = 0, seed: int = 1, publica: bool = True) -> None:
        self.t = 0.0
        self.torneio = Torneio("tor234", self.agora, random.Random(seed))
        self.torneio.publica = publica
        self.eventos: list[Evento] = []
        self.tokens: dict[int, str] = {}
        for i in range(n):
            self.entrar(NOMES[i], SLUGS[i % len(SLUGS)])

    @property
    def agora(self) -> datetime:
        return T0 + timedelta(seconds=self.t)

    def entrar(self, apelido: str, time: str = "flamengo") -> int:
        jogador, token, eventos = self.torneio.entrar(apelido, self.agora, time)
        self.tokens[jogador] = token
        self.eventos += eventos + self.torneio.conectou(jogador, self.agora)
        return jogador

    def andar(self, segundos: float) -> list[Evento]:
        self.t += segundos
        eventos = self.torneio.avancar(self.agora)
        self.eventos += eventos
        return eventos

    def agir(self, quem: int, tipo: str, **campos) -> list[Evento]:
        self.t += 0.5  # past the rate limit
        eventos = self.torneio.agir(quem, {"tipo": tipo, **campos}, self.agora)
        self.eventos += eventos
        return eventos

    def chave(self) -> dict:
        return self.torneio.foto(0, self.agora)["torneio"]

    def jogos(self, fase: str | None = None) -> list[dict]:
        fase = fase or self.chave()["fase"]
        return [j for j in self.chave()["jogos"] if j["fase"] == fase]

    def jogo_de(self, jogador: int) -> dict:
        fase = self.chave()["fase"]
        return next(
            j
            for j in self.chave()["jogos"]
            if j["fase"] == fase and jogador in (j["a"]["jogador"], j["b"]["jogador"])
        )

    def de(self, jogador: int) -> list[Evento]:
        return [e for e in self.eventos if e.para in (None, jogador)]


def comecada(n: int, seed: int = 1) -> Copa:
    copa = Copa(n, seed)
    copa.agir(0, "comecar")
    copa.t += 0.5  # past the rate limit
    return copa


def humanos(jogo: dict) -> list[int]:
    return [lado["jogador"] for lado in (jogo["a"], jogo["b"]) if not lado["bot"]]


# --- chave e sorteio ---


def test_tamanho_da_chave():
    assert [tamanho_da_chave(n) for n in (3, 4, 5, 8, 9, 16)] == [4, 4, 8, 8, 16, 16]
    for n in (2, 17):
        with pytest.raises(ValueError):
            tamanho_da_chave(n)


def test_sorteio_nunca_bot_contra_bot():
    for n in range(3, 17):
        for semente in range(200):
            confrontos = sortear(list(range(n)), random.Random(semente))
            assert len(confrontos) == tamanho_da_chave(n) // 2
            assert (None, None) not in confrontos
            pessoas = [p for par in confrontos for p in par if p is not None]
            assert sorted(pessoas) == list(range(n))


# --- inscrições ---


def test_so_o_dono_comeca_e_com_tres():
    copa = Copa(2)
    with pytest.raises(ErroSala) as erro:
        copa.agir(1, "comecar")
    assert erro.value.status == 403
    with pytest.raises(ErroSala) as erro:
        copa.agir(0, "comecar")
    assert erro.value.status == 409
    copa.entrar("Terceira", "abc")
    copa.agir(0, "comecar")
    chave = copa.chave()
    assert chave["fase"] == "semi"
    lados = [lado for j in chave["jogos"] for lado in (j["a"], j["b"])]
    assert [lado["apelido"] for lado in lados if lado["bot"]] == ["Bot 1"]
    assert all(lado["time"] in TIMES for lado in lados)


def test_dono_sai_antes_o_mais_antigo_assume():
    copa = Copa(3)
    assert copa.chave()["dono"] == 0
    assert copa.torneio.foto(0, copa.agora)["dono"] is True
    copa.agir(0, "sair")
    assert not copa.torneio.esta(0)
    assert copa.chave()["dono"] == 1
    assert [i["apelido"] for i in copa.chave()["inscritos"]] == NOMES[1:3]
    with pytest.raises(ErroSala) as erro:
        copa.agir(1, "comecar")  # two people only
    assert erro.value.status == 409


def test_dono_sai_antes_o_mais_antigo_assume_e_comeca():
    copa = Copa(4)
    copa.agir(0, "sair")
    copa.agir(1, "comecar")
    assert copa.chave()["fase"] == "semi"


def test_ninguem_entra_depois_de_comecar():
    copa = comecada(3)
    with pytest.raises(ErroSala) as erro:
        copa.entrar("Atrasada")
    assert erro.value.status == 409


def test_dezessete_nao_entra():
    copa = Copa(16)
    with pytest.raises(ErroSala) as erro:
        copa.entrar(NOMES[16])
    assert erro.value.status == 409


def test_apelido_repetido_e_time_desconhecido():
    copa = Copa(1)
    with pytest.raises(ErroSala) as erro:
        copa.entrar("pessoa 0")
    assert erro.value.status == 422
    with pytest.raises(ErroSala) as erro:
        copa.entrar("Outra", "barcelona")
    assert erro.value.status == 422


def test_trocar_time_so_ate_comecar():
    copa = Copa(3)
    copa.agir(1, "trocar_time", time="abc")
    assert copa.chave()["inscritos"][1]["time"] == "abc"
    with pytest.raises(ErroSala):
        copa.agir(1, "trocar_time", time="barcelona")
    copa.agir(0, "comecar")
    with pytest.raises(ErroSala) as erro:
        copa.agir(1, "trocar_time", time="flamengo")
    assert erro.value.status == 409


def test_bots_tem_nome_unico_e_time_sorteado():
    copa = Copa(4)
    copa.entrar("Bot 1")  # a person named like a bot: the bots skip the name
    copa.agir(0, "comecar")
    lados = [lado for j in copa.chave()["jogos"] for lado in (j["a"], j["b"])]
    assert sorted(lado["apelido"] for lado in lados if lado["bot"]) == ["Bot 2", "Bot 3", "Bot 4"]


def test_na_lista_so_publico_nas_inscricoes():
    copa = Copa(3)
    assert copa.torneio.na_lista() == {
        "anfitriao": "Pessoa 0",
        "time": TIMES[SLUGS[0]],
        "tipo": "torneio",
        "inscritos": 3,
        "times": SLUGS[:3],
        "escudos": [ESCUDOS[t] for t in SLUGS[:3]],
    }
    copa.agir(0, "comecar")
    assert copa.torneio.na_lista() is None
    assert Copa(3, publica=False).torneio.na_lista() is None


# --- privado: o dono aprova ---


def test_privado_pede_e_o_dono_aceita_ou_recusa():
    copa = Copa(2, publica=False)
    pedido, token, eventos = copa.torneio.pedir("Visita", copa.agora, "abc")
    assert copa.torneio.jogador(token) == pedido
    assert copa.torneio.foto(pedido, copa.agora)["fase"] == "pedido"
    assert [e.para for e in eventos if e.tipo == "estado"] == [0]
    assert copa.torneio.foto(0, copa.agora)["pedidos"] == [
        {"jogador": pedido, "apelido": "Visita", "time": "abc", "time_nome": TIMES["abc"]}
    ]
    assert copa.torneio.foto(1, copa.agora)["pedidos"] == []
    with pytest.raises(ErroSala):
        copa.agir(pedido, "comecar")  # waiting: acts on nothing
    with pytest.raises(ErroSala):
        copa.agir(1, "aceitar", jogador=pedido)  # only the owner
    copa.agir(0, "aceitar", jogador=pedido)
    assert len(copa.chave()["inscritos"]) == 3

    outro, _, _ = copa.torneio.pedir("Penetra", copa.agora, "abc")
    eventos = copa.agir(0, "recusar", jogador=outro)
    assert any(e.tipo == "recusado" and e.para == outro for e in eventos)
    assert not copa.torneio.esta(outro)
    assert len(copa.chave()["inscritos"]) == 3


def test_pedido_sem_conexao_cai():
    copa = Copa(2, publica=False)
    pedido, _, _ = copa.torneio.pedir("Visita", copa.agora, "abc")
    copa.andar(AUSENCIA.total_seconds())
    assert not copa.torneio.esta(pedido)


# --- fases ---


def travar(copa: Copa, quem: int) -> None:
    """Locks the player's choice for their role in their match, at the copa's instant."""
    papel = copa.torneio.foto(quem, copa.agora)["papel"]
    acao = (
        {"tipo": "chute", "alvo": [150, 300], "barra": 500}
        if papel == "batedor"
        else {"tipo": "defesa", "lado": "fica"}
    )
    copa.eventos += copa.torneio.agir(quem, acao, copa.agora)


def test_confrontos_da_fase_rodam_juntos():
    copa = comecada(4)
    jogos = copa.jogos()
    assert len(jogos) == 2 and all(j["situacao"] == "vivo" for j in jogos)
    copa.eventos = []
    for jogo in jogos:  # all lock at the same instant, each in their own match
        for quem in humanos(jogo):
            travar(copa, quem)
    copa.andar(DEPOIS_DA_JANELA)  # past the run-up and the exit window
    cobrancas = [e for e in copa.eventos if e.tipo == "cobranca"]
    assert sorted(e.para for e in cobrancas) == [0, 1, 2, 3]  # each kick reaches its two
    for jogo in jogos:
        quem = humanos(jogo)
        lances = [e.dados["lance"] for e in cobrancas if e.para in quem]
        assert lances[0] == lances[1]


def test_acao_de_quem_nao_esta_jogando_409():
    copa = Copa(3)
    with pytest.raises(ErroSala) as erro:
        copa.agir(0, "chute", alvo=[150, 300], barra=500)
    assert erro.value.status == 409


def test_escolha_nao_vaza_para_o_resto_do_torneio():
    copa = comecada(8)
    copa.eventos = []
    for jogo in copa.jogos():
        for quem in humanos(jogo):
            travar(copa, quem)
    copa.andar(DEPOIS_DA_JANELA)
    assert any(e.tipo == "cobranca" for e in copa.eventos)
    for e in copa.eventos:
        if e.tipo == "chave":  # the bracket goes to everyone: scores, never choices
            assert e.para is None and "escolha" not in str(e.dados)
            continue
        assert e.para is not None, e
        if "jogadores" in e.dados:  # a match's photo: only of the player's own match
            meu = copa.jogo_de(e.para)
            apelidos = {j["apelido"] for j in e.dados["jogadores"]}
            assert apelidos == {meu["a"]["apelido"], meu["b"]["apelido"]}


def test_seq_sobe_sempre_para_cada_jogador():
    copa = comecada(4)
    vencedores = []
    for jogo in copa.jogos():
        quem = humanos(jogo)
        copa.agir(quem[1], "sair")
        vencedores.append(quem[0])
    copa.andar(PROXIMA_FASE.total_seconds())
    assert copa.chave()["fase"] == "final"
    for jogador in range(4):
        seqs = [e.dados["seq"] for e in copa.de(jogador)]
        assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
        assert copa.torneio.foto(jogador, copa.agora)["seq"] == max(
            e.dados["seq"] for e in copa.eventos
        )


def test_proxima_fase_10s_depois_do_ultimo():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    copa.agir(humanos(primeiro)[1], "sair")
    copa.andar(20)
    assert copa.chave()["fase"] == "semi"  # the other semi is still on
    copa.agir(humanos(segundo)[1], "sair")
    assert copa.chave()["proxima_em"] == (copa.agora + PROXIMA_FASE).isoformat()
    copa.andar(PROXIMA_FASE.total_seconds() - 0.1)
    assert copa.chave()["fase"] == "semi"
    copa.andar(0.1)
    final = copa.jogos()
    assert copa.chave()["fase"] == "final" and len(final) == 1
    assert sorted(humanos(final[0])) == sorted([humanos(primeiro)[0], humanos(segundo)[0]])
    assert final[0]["id"] == "tor234-f1"


def test_quem_caiu_ve_a_chave_e_quem_passou_joga():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    caiu = humanos(primeiro)[1]
    copa.torneio.desconectou(caiu, copa.agora)
    copa.andar(AUSENCIA.total_seconds())  # W.O.
    copa.torneio.conectou(caiu, copa.agora)  # back to watch
    copa.agir(humanos(segundo)[1], "sair")
    copa.andar(PROXIMA_FASE.total_seconds())
    assert copa.torneio.esta(caiu)
    visto = copa.torneio.foto(caiu, copa.agora)  # the final opens by itself in the stands
    assert visto["espectador"] is True and visto["torneio"]["fase"] == "final"
    assert copa.torneio.foto(humanos(primeiro)[0], copa.agora)["fase"] == "escolha"


def test_wo_de_30s_elimina_e_o_outro_avanca():
    copa = comecada(4)
    jogo = copa.jogos()[0]
    a, b = humanos(jogo)
    copa.torneio.desconectou(b, copa.agora)
    copa.andar(AUSENCIA.total_seconds() - 1)
    assert copa.jogo_de(a)["situacao"] != "wo"
    copa.andar(1)
    assert copa.jogo_de(a)["situacao"] == "wo"
    assert copa.jogo_de(a)["vencedor"] == a


def test_os_dois_somem_avanca_quem_ficou_mais():
    copa = comecada(4)
    jogo = copa.jogos()[0]
    a, b = humanos(jogo)
    copa.torneio.desconectou(a, copa.agora)
    copa.andar(5)
    copa.torneio.desconectou(b, copa.agora)
    copa.andar(AUSENCIA.total_seconds())
    assert copa.jogo_de(b)["vencedor"] == b


def test_sair_no_meio_e_wo():
    copa = comecada(4)
    jogo = copa.jogos()[0]
    a, b = humanos(jogo)
    eventos = copa.agir(a, "sair")
    assert not copa.torneio.esta(a)
    depois = copa.jogo_de(b)
    assert depois["situacao"] == "wo" and depois["vencedor"] == b
    assert any(e.tipo == "fim" and e.para == b for e in eventos)


def test_quem_saiu_esperando_perde_o_proximo_por_wo():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    copa.agir(humanos(primeiro)[1], "sair")
    vencedor = humanos(primeiro)[0]
    copa.agir(vencedor, "sair")  # left while waiting for the final
    copa.agir(humanos(segundo)[1], "sair")
    copa.andar(PROXIMA_FASE.total_seconds())
    final = copa.jogos("final")[0]
    assert final["situacao"] == "wo" and final["vencedor"] == humanos(segundo)[0]
    assert copa.chave()["fase"] == "fim"
    assert copa.chave()["campeao"]["jogador"] == humanos(segundo)[0]


def test_revanche_no_torneio_409():
    copa = comecada(4)
    jogo = copa.jogos()[0]
    a, b = humanos(jogo)
    copa.agir(a, "sair")
    with pytest.raises(ErroSala) as erro:
        copa.agir(b, "revanche")
    assert erro.value.status == 409


def test_bot_contra_bot_e_simulado_na_hora():
    copa = comecada(5)
    for jogo in copa.jogos():
        quem = humanos(jogo)
        if len(quem) == 1:  # the bots win their quartas by W.O.
            copa.agir(quem[0], "sair")
        else:
            copa.agir(quem[1], "sair")
    eventos = copa.andar(PROXIMA_FASE.total_seconds())
    semis = copa.jogos("semi")
    entre_bots = [j for j in semis if not humanos(j)]
    assert entre_bots
    for jogo in entre_bots:
        assert jogo["situacao"] == "fim"
        assert jogo["placar"][0] != jogo["placar"][1]
        assert jogo["vencedor"] in (jogo["a"]["jogador"], jogo["b"]["jogador"])
    sumulas = [e.dados["sumula"] for e in eventos if e.tipo == "fim"]
    assert {s["id"] for s in sumulas} >= {f"{j['id']}-1" for j in entre_bots}
    assert all(e.para is not None for e in eventos if e.tipo == "fim")


def test_torneio_inteiro_ate_o_campeao():
    copa = comecada(3, seed=4)
    for _ in range(2000):
        if copa.chave()["fase"] == "fim":
            break
        copa.andar(1)  # every choice locks itself at the deadline
    chave = copa.chave()
    assert chave["fase"] == "fim"
    final = copa.jogos("final")[0]
    assert chave["campeao"]["jogador"] == final["vencedor"]
    fim = [e for e in copa.eventos if e.tipo == "fim" and e.dados["sumula"]["id"] == "tor234-t"]
    assert len(fim) == 1 and fim[0].para is None
    sumula = fim[0].dados["sumula"]
    assert sumula["tipo"] == "torneio" and sumula["sala"] == "tor234"
    assert [j["sumula"] for j in sumula["chave"]["jogos"]] == [
        f"{j['id']}-1" for j in chave["jogos"]
    ]
    assert copa.torneio.foto(0, copa.agora)["fase"] in ("fim", "torneio")


def derrubar(copa: Copa, quem: list[int]) -> None:
    """Their tabs close for 30 s (W.O.) and open again: they lose and keep watching."""
    for q in quem:
        copa.torneio.desconectou(q, copa.agora)
    copa.andar(AUSENCIA.total_seconds())
    for q in quem:
        copa.torneio.conectou(q, copa.agora)


def test_novo_torneio_so_o_dono_no_fim():
    copa = comecada(4)
    with pytest.raises(ErroSala) as erro:
        copa.agir(0, "novo", id="nov234")
    assert erro.value.status == 409
    derrubar(copa, [humanos(j)[1] for j in copa.jogos()])
    copa.andar(PROXIMA_FASE.total_seconds())
    derrubar(copa, [humanos(copa.jogos()[0])[1]])
    assert copa.chave()["fase"] == "fim"
    assert copa.chave()["dono"] == 0
    with pytest.raises(ErroSala) as erro:
        copa.agir(1, "novo", id="nov234")
    assert erro.value.status == 403
    eventos = copa.agir(0, "novo", id="nov234")
    assert [(e.tipo, e.dados["id"], e.para) for e in eventos] == [("novo_torneio", "nov234", None)]


def test_encerrar_no_meio_guarda_as_sumulas_dos_confrontos():
    copa = comecada(4)
    eventos = copa.torneio.encerrar(copa.agora)
    assert copa.torneio.encerrada
    assert len({e.dados["sumula"]["id"] for e in eventos if e.tipo == "fim"}) == 2


# --- a sala de dois do torneio ---


def test_sala_com_bot_de_nome_e_time_dados():
    sala = Sala("x", "penaltis", "medio", T0, random.Random(1), apelido_bot="Bot 3", time_bot="abc")
    sala.entrar("Ana", T0, "abc")
    jogadores = sala.foto(0, T0)["jogadores"]
    assert [(j["apelido"], j["time"], j["uniforme"]) for j in jogadores] == [
        ("Ana", "abc", "casa"),
        ("Bot 3", "abc", "fora"),
    ]


def test_validar_apelido():
    assert validar_apelido("  Ana ", ["Bia"]) == "Ana"
    for ruim in ("A", "x" * 17, "bia"):
        with pytest.raises(ErroSala):
            validar_apelido(ruim, ["Bia"])


def test_campeao_com_id_zero_aparece_na_chave():
    """The first one in (id 0) winning is a champion too, not a falsy nobody."""
    for seed in range(1, 30):
        copa = comecada(3, seed=seed)
        while copa.chave()["fase"] != "fim" and copa.t < 2000:
            copa.andar(1)
        if copa.jogos("final")[0]["vencedor"] == 0:
            break
    else:
        raise AssertionError("no seed where 0 wins")
    assert copa.chave()["campeao"]["jogador"] == 0


# --- arquibancada (docs/features/espectador.md, 4c) ---


def test_quem_caiu_assiste_um_jogo_vivo_sem_ver_escolha():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    caiu = humanos(primeiro)[1]
    derrubar(copa, [caiu])  # lost by W.O., still in the tournament
    copa.agir(caiu, "assistir", confronto=segundo["id"])
    foto = copa.torneio.foto(caiu, copa.agora)
    assert foto["espectador"] is True and foto["assistindo"] == segundo["id"]
    apelidos = {j["apelido"] for j in foto["jogadores"]}
    assert apelidos == {segundo["a"]["apelido"], segundo["b"]["apelido"]}
    quem = humanos(segundo)
    while (f := copa.torneio.foto(quem[0], copa.agora))["fase"] != "escolha" or f["travou"]["voce"]:
        copa.andar(0.5)  # the W.O.'s 30 s ran this match on: the next kick's choice
    copa.eventos = []
    travar(copa, quem[0])
    assert copa.torneio.foto(caiu, copa.agora)["escolha"] is None
    assert "150" not in str([e.dados for e in copa.de(caiu)])  # no one's aim before the kick
    travar(copa, quem[1])
    copa.andar(DEPOIS_DA_JANELA)
    assert [e.para for e in copa.eventos if e.tipo == "cobranca"].count(caiu) == 1


def test_quem_esta_jogando_nao_assiste_e_jogo_acabado_nao_se_assiste():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    with pytest.raises(ErroSala) as erro:
        copa.agir(humanos(primeiro)[0], "assistir", confronto=segundo["id"])
    assert erro.value.status == 409
    caiu = humanos(primeiro)[1]
    derrubar(copa, [caiu])
    with pytest.raises(ErroSala) as erro:
        copa.agir(caiu, "assistir", confronto=primeiro["id"])  # over
    assert erro.value.status == 409


def test_quem_assiste_volta_para_a_chave():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    caiu = humanos(primeiro)[1]
    derrubar(copa, [caiu])
    copa.agir(caiu, "assistir", confronto=segundo["id"])
    copa.agir(caiu, "assistir", confronto=None)
    foto = copa.torneio.foto(caiu, copa.agora)
    assert "espectador" not in foto and foto["fase"] == "fim"  # its own match, over


def test_final_abre_sozinha_para_quem_nao_joga():
    copa = comecada(4)
    primeiro, segundo = copa.jogos()
    caidos = [humanos(primeiro)[1], humanos(segundo)[1]]
    derrubar(copa, caidos)
    copa.andar(PROXIMA_FASE.total_seconds())
    final = copa.jogos()[0]
    assert final["fase"] == "final"
    for caiu in caidos:
        foto = copa.torneio.foto(caiu, copa.agora)
        assert foto["espectador"] is True and foto["assistindo"] == final["id"]
