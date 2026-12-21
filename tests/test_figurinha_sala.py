import random
from datetime import UTC, datetime, timedelta

import pytest
from figurinha_fake import baralho

from geral.games.figurinha.forca import BASE_DO_CLUBE
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.sala import MAX_JOGADORES, PRAZO_LOJA, PRAZO_PARTIDA, Sala
from geral.games.figurinha.torneio import VIDAS
from geral.games.salas import ErroSala
from geral.games.uniformes import CATALOGO

T0 = datetime(2026, 12, 3, 20, 0, tzinfo=UTC)
B = baralho()
TIME = [Escalado(carta=c) for c in ("bGOL0", "bZAG0", "bLAT0", "bMEI0", "bATA0")]


class Fantasmas:
    def __init__(self, guardados: dict[int, list[Escalado]] | None = None) -> None:
        self.guardados = dict(guardados or {})
        self.novos: list[tuple[int, list[Escalado]]] = []

    def buscar(self, rodada: int) -> list[Escalado] | None:
        return self.guardados.get(rodada)

    def guardar(self, rodada: int, time: list[Escalado]) -> None:
        self.novos.append((rodada, time))


def nova(bot=None, fantasmas: Fantasmas | None = None) -> tuple[Sala, Fantasmas]:
    f = fantasmas or Fantasmas()
    return Sala("abc123", bot, T0, random.Random(5), B, f.buscar, f.guardar), f


def com(n: int, fantasmas: Fantasmas | None = None) -> tuple[Sala, list[str], Fantasmas]:
    s, f = nova(fantasmas=fantasmas)
    tokens = [s.entrar(f"Jog{i}", T0, None)[1] for i in range(n)]
    for i in range(n):  # each one's page is open (a closed tab is AUSENCIA's tests)
        s.conectou(i, T0)
    return s, tokens, f


def comecar(s: Sala) -> list:
    return s.agir(0, {"tipo": "comecar"}, T0)


def acao(s: Sala, j: int, segundos: float = 1, **dados) -> list:
    return s.agir(j, dados, T0 + timedelta(seconds=segundos))


def test_anfitriao_comeca_com_dois():
    s, _ = nova()
    s.entrar("Ana", T0, None)
    with pytest.raises(ErroSala) as erro:
        comecar(s)
    assert erro.value.status == 409
    s.entrar("Bia", T0, None)
    with pytest.raises(ErroSala):
        s.agir(1, {"tipo": "comecar"}, T0)
    comecar(s)
    foto = s.foto(0, T0)
    assert (foto["fase"], foto["rodada"], foto["mesa"]["moedas"]) == ("loja", 1, 15)


def test_sozinho_tres_bots_e_loja():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    foto = s.foto(0, T0)
    assert foto["fase"] == "loja"
    assert [j["bot"] for j in foto["jogadores"]] == [False, True, True, True]
    assert s.cheia()


def test_entrar_depois_de_comecar_409():
    s, _, _ = com(2)
    comecar(s)
    with pytest.raises(ErroSala) as erro:
        s.entrar("Caio", T0, None)
    assert erro.value.status == 409


def test_nove_nao_entram():
    s, _, _ = com(MAX_JOGADORES)
    assert s.cheia()
    with pytest.raises(ErroSala):
        s.entrar("Nono", T0, None)


def test_loja_da_foto_e_a_mesma_ao_reconectar():
    s, _, _ = com(2)
    comecar(s)
    antes = s.foto(0, T0)["mesa"]
    s.desconectou(0, T0)
    s.conectou(0, T0)
    assert s.foto(0, T0)["mesa"] == antes
    acao(s, 0, tipo="comprar", i=0)
    assert s.foto(0, T0)["mesa"]["moedas"] == 15 - 3  # the fake deck's cards cost 3


def test_compra_sem_moeda_409():
    s, _, _ = com(2)
    comecar(s)
    for n, i in enumerate((0, 1, 2, 3)):
        acao(s, 0, n + 1, tipo="comprar", i=i)  # 15 − 4 × 3 = 3 left
    acao(s, 0, 6, tipo="trocar_loja")  # 2 left
    with pytest.raises(ErroSala) as erro:
        acao(s, 0, 9, tipo="comprar", i=0)
    assert erro.value.status == 409


def test_acao_invalida_422():
    s, _, _ = com(2)
    comecar(s)
    with pytest.raises(ErroSala) as erro:
        acao(s, 0, tipo="vender", vaga="time")
    assert erro.value.status == 422


def test_loja_dos_outros_e_secreta():
    s, _, _ = com(3)
    eventos = comecar(s) + acao(s, 1, tipo="comprar", i=0) + acao(s, 2, 2, tipo="pronto")
    for evento in eventos:
        if evento.tipo == "estado":
            assert evento.para == evento.dados["voce"]
            for jogador in evento.dados["jogadores"]:
                assert not {"mesa", "loja", "banco", "moedas", "time"} & set(jogador)


def test_todos_prontos_encerram_a_loja():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="pronto")
    assert s.foto(0, T0)["fase"] == "loja"
    acao(s, 1, tipo="pronto")
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida" and len(foto["resultados"]) == 1


def test_prazo_encerra_a_loja():
    s, _, _ = com(2)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    assert s.foto(0, T0)["fase"] == "partida"


def test_impar_ganha_fantasma_guardado():
    s, _, _ = com(3, Fantasmas({1: TIME}))
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = [r for r in s.foto(0, T0)["resultados"] if r["fantasma"]]
    assert len(contra) == 1 and contra[0]["times"][1] == [e.model_dump() for e in TIME]


def test_sem_fantasma_vira_bot():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = [r for r in s.foto(0, T0)["resultados"] if r["fantasma"]]
    assert len(contra) == 1 and sum(e is not None for e in contra[0]["times"][1]) >= 1


def test_guarda_o_time_de_cada_humano():
    s, _, f = com(2)
    comecar(s)
    for j in (0, 1):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    s.avancar(T0 + PRAZO_LOJA)
    assert [r for r, _ in f.novos] == [1, 1]


def test_quem_saiu_segue_jogando():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 1, tipo="sair")
    acao(s, 0, tipo="pronto")
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida"
    assert foto["jogadores"][1]["saiu"] and foto["resultados"][0]["b"] in (0, 1)


def test_eliminado_nao_compra_mas_conversa():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    s._jogadores[2].vidas = 0
    s.avancar(T0 + PRAZO_LOJA + PRAZO_PARTIDA)
    with pytest.raises(ErroSala) as erro:
        acao(s, 2, 100, tipo="comprar", i=0)
    assert erro.value.status == 409
    assert acao(s, 2, 101, tipo="chat", texto="boa sorte")[0].tipo == "chat"


def jogar_ate_o_fim(s: Sala) -> list:
    eventos, agora = [], T0
    for _ in range(40):
        agora += max(PRAZO_LOJA, PRAZO_PARTIDA)
        eventos += s.avancar(agora)
        if s.foto(0, agora)["fase"] == "fim":
            break
    return eventos


def test_ultimo_de_pe_vai_ao_fim_com_sumula():
    s, _, _ = com(2)
    comecar(s)
    fim = [e for e in jogar_ate_o_fim(s) if e.tipo == "fim"]
    sumula = fim[0].dados["sumula"]
    assert sumula["id"] == "abc123-1" and sumula["campeao"] in (0, 1)
    assert sorted(j["colocacao"] for j in sumula["jogadores"]) == [1, 2]


def test_sem_humano_encerra():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="sair")
    assert not s.encerrada
    acao(s, 1, tipo="sair")
    assert s.encerrada


def test_revanche_recomeca():
    s, _, _ = com(2)
    comecar(s)
    jogar_ate_o_fim(s)
    acao(s, 0, 10_000, tipo="revanche")
    foto = s.foto(1, T0)
    assert foto["fase"] == "fim"  # nobody is taken to a new game without asking (dev, 2026-12-09)
    assert [j["topou"] for j in foto["jogadores"]] == [True, False]
    acao(s, 1, 10_001, tipo="revanche")
    foto = s.foto(0, T0)
    assert (foto["fase"], foto["rodada"], foto["partida"]) == ("loja", 1, 2)
    assert {j["vidas"] for j in foto["jogadores"]} == {VIDAS}


def test_publica_na_lista_so_na_espera():
    s, _, _ = com(2)
    assert s.na_lista() is None
    s.publica = True
    assert s.na_lista() == {"anfitriao": "Jog0", "time": None, "jogadores": 2}
    comecar(s)
    assert s.na_lista() is None


class Quebrado(Fantasmas):
    def buscar(self, rodada):
        raise RuntimeError("database is locked")

    def guardar(self, rodada, time):
        raise RuntimeError("database is locked")


def test_fantasmas_com_erro_nao_aplicam_a_rodada_duas_vezes():
    s, _, _ = com(3, Quebrado())
    comecar(s)
    for j in range(3):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    s.avancar(T0 + PRAZO_LOJA)
    foto = s.foto(0, T0)
    assert foto["fase"] == "partida"

    assert sum(VIDAS - j["vidas"] for j in foto["jogadores"]) == 2  # two matches, one loser each


def test_anfitriao_sai_na_espera_e_passa_a_vez():
    s, _, _ = com(3)
    s.publica = True
    acao(s, 0, tipo="sair")
    assert s.na_lista() == {"anfitriao": "Jog1", "time": None, "jogadores": 2}
    s.agir(1, {"tipo": "comecar"}, T0)
    foto = s.foto(1, T0)
    assert foto["fase"] == "loja" and foto["jogadores"][0]["vidas"] == 0


def test_quem_saiu_na_espera_nao_conta_para_comecar():
    s, _, _ = com(2)
    acao(s, 1, tipo="sair")
    with pytest.raises(ErroSala):
        comecar(s)


def test_quem_saiu_nao_vira_fantasma_de_novo():
    s, _, f = com(2)
    comecar(s)
    for j in (0, 1):
        acao(s, j, tipo="comprar", i=0)
        acao(s, j, 2, tipo="mover", de=["banco", 0], para=["time", 0])
    acao(s, 1, 3, tipo="sair")
    s.avancar(T0 + PRAZO_LOJA)
    assert len(f.novos) == 1


def test_foto_diz_quem_e_o_anfitriao():
    s, _, _ = com(3)
    assert s.foto(2, T0)["anfitriao"] == 0
    acao(s, 0, tipo="sair")
    assert s.foto(2, T0)["anfitriao"] == 1


def test_camisas_diferentes_ate_acabar():
    s, _, _ = com(8)
    camisas = [j["camisa"] for j in s.foto(0, T0)["jogadores"]]
    assert len(set(camisas[:6])) == 6  # the six clubs first
    assert set(camisas) <= set(BASE_DO_CLUBE)


def test_bots_tem_camisa():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    camisas = [j["camisa"] for j in s.foto(0, T0)["jogadores"]]
    assert len(set(camisas)) == 4


def test_resultado_traz_as_camisas():
    s, _, _ = com(2)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    foto = s.foto(0, T0)
    r = foto["resultados"][0]
    camisa = {i: j["camisa"] for i, j in enumerate(foto["jogadores"])}
    assert r["camisas"] == [[camisa[r["a"]], "casa"], [camisa[r["b"]], "casa"]]


def test_mesma_camisa_no_jogo_vira_fora():
    s, _, _ = com(2)
    s._jogadores[1].camisa = s._jogadores[0].camisa
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    r = s.foto(0, T0)["resultados"][0]
    assert r["camisas"][0][0] == r["camisas"][1][0] and r["camisas"][1][1] == "fora"


def test_fantasma_tem_camisa():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    contra = next(r for r in s.foto(0, T0)["resultados"] if r["fantasma"])
    assert contra["camisas"][1][0] in BASE_DO_CLUBE
    assert contra["camisas"][1][0] != contra["camisas"][0][0]


def test_prazo_da_loja_e_um_minuto():
    assert PRAZO_LOJA == timedelta(seconds=60)


def test_partida_mostra_as_vidas_de_antes_da_rodada():
    s, _, _ = com(2)
    comecar(s)
    assert [j["vidas_antes"] for j in s.foto(0, T0)["jogadores"]] == [3, 3]
    s.avancar(T0 + PRAZO_LOJA)
    foto = s.foto(0, T0 + PRAZO_LOJA)
    assert [j["vidas_antes"] for j in foto["jogadores"]] == [3, 3]
    assert sorted(j["vidas"] for j in foto["jogadores"]) == [2, 3]


def test_foto_traz_preco_e_setores_do_meu_time():
    s, _, _ = com(2)
    comecar(s)
    s._jogadores[0].mesa = s._jogadores[0].mesa.model_copy(update={"time": TIME})
    foto = s.foto(0, T0)
    assert all(c["preco"] == 3 for c in foto["cartas"].values())  # the fake deck is all 70
    assert set(foto["setores"]) == {"goleiro", "defesa", "meio", "ataque", "entrosamento"}
    assert foto["setores"]["goleiro"] == 70 + 4  # five of club b: chemistry


def test_resultado_traz_os_setores_dos_dois():
    s, _, _ = com(2)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    r = s.foto(0, T0 + PRAZO_LOJA)["resultados"][0]
    assert len(r["setores"]) == 2
    assert set(r["setores"][0]) == {"goleiro", "defesa", "meio", "ataque", "entrosamento"}


def test_contra_bots_acaba_quando_o_humano_cai():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    s._jogadores[0].vidas = 1
    s._jogadores[0].mesa = s._jogadores[0].mesa.model_copy(update={"time": [None] * 5})
    agora = T0
    for _ in range(10):
        agora += timedelta(minutes=5)  # past any deadline (many goals and a shootout: longer)
        s.avancar(agora)
        foto = s.foto(0, agora)
        if foto["jogadores"][0]["vidas"] == 0:
            agora += timedelta(minutes=5)
            s.avancar(agora)
            foto = s.foto(0, agora)
            break
    assert foto["fase"] == "fim" and foto["campeao"] in (1, 2, 3)


def test_comprar_numa_vaga_pela_sala():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="comprar", i=0, vaga=["time", 2])
    assert s.foto(0, T0)["mesa"]["time"][2] is not None


def test_penaltis_dao_tempo_a_mais():
    from geral.games.figurinha.sala import prazo_da_partida

    sem = [{"lances": [], "cobrancas": None}]
    com_ = [{"lances": [], "cobrancas": None}, {"lances": [], "cobrancas": [{}] * 10}]
    assert prazo_da_partida(sem) == PRAZO_PARTIDA
    assert prazo_da_partida(com_) > PRAZO_PARTIDA + timedelta(seconds=10)


def test_fim_traz_o_time_do_campeao():
    s, _, _ = com(2)
    comecar(s)
    s._jogadores[1].mesa = s._jogadores[1].mesa.model_copy(update={"time": TIME})
    s._jogadores[0].vidas = 0
    s.avancar(T0 + PRAZO_LOJA)
    s.avancar(T0 + PRAZO_LOJA * 4)
    foto = s.foto(0, T0 + PRAZO_LOJA * 4)
    assert foto["fase"] == "fim" and foto["campeao"] == 1
    assert [e["carta"] for e in foto["time_campeao"]] == [e.carta for e in TIME]
    assert all(e.carta in foto["cartas"] for e in TIME)


def test_partida_diz_quando_abriu():
    s, _, _ = com(2)
    comecar(s)
    assert s.foto(0, T0)["aberto"] is None
    s.avancar(T0 + PRAZO_LOJA)
    assert (
        s.foto(0, T0 + PRAZO_LOJA + timedelta(seconds=5))["aberto"] == (T0 + PRAZO_LOJA).isoformat()
    )


def test_muitos_gols_dao_tempo_a_mais():
    from geral.games.figurinha.sala import prazo_da_partida

    def jogo(gols: int, cobrancas: int = 0) -> dict:
        return {"lances": [{"tipo": "gol"}] * gols, "cobrancas": [{}] * cobrancas or None}

    assert prazo_da_partida([jogo(4), jogo(2)]) == PRAZO_PARTIDA
    assert prazo_da_partida([jogo(9)]) >= PRAZO_PARTIDA + timedelta(seconds=5 * 6.5)
    # each match plays on its own screen: the longest decides, not the sum
    assert prazo_da_partida([jogo(9), jogo(0, 10)]) == max(
        prazo_da_partida([jogo(9)]), prazo_da_partida([jogo(0, 10)])
    )


# --- who closes the tab (review, 2026-12-06): absent for AUSENCIA counts as gone for waiting ---


def _fecha_a_aba(s: Sala, j: int, quando: datetime) -> None:
    s.conectou(j, T0)
    s.desconectou(j, quando)


def test_loja_nao_espera_quem_fechou_a_aba():
    from geral.games.figurinha.sala import AUSENCIA

    s, _, _ = com(3)
    comecar(s)
    s.desconectou(2, T0)
    acao(s, 0, tipo="pronto")
    acao(s, 1, 2, tipo="pronto")
    assert s.foto(0, T0)["fase"] == "loja"  # just closed: maybe a reload
    s.avancar(T0 + AUSENCIA + timedelta(seconds=1))
    assert s.foto(0, T0 + AUSENCIA)["fase"] == "partida"


def test_anfitriao_que_fechou_a_aba_passa_a_vez():
    from geral.games.figurinha.sala import AUSENCIA

    s, _, _ = com(3)
    s.desconectou(0, T0)
    s.avancar(T0 + AUSENCIA + timedelta(seconds=1))
    assert s.foto(1, T0 + AUSENCIA)["anfitriao"] == 1
    s.agir(1, {"tipo": "comecar"}, T0 + AUSENCIA + timedelta(seconds=2))
    assert s.foto(1, T0 + AUSENCIA)["fase"] == "loja"


def test_quem_fechou_a_aba_antes_de_comecar_nao_joga():
    from geral.games.figurinha.sala import AUSENCIA

    s, _, _ = com(3)
    s.desconectou(2, T0)
    s.agir(0, {"tipo": "comecar"}, T0 + AUSENCIA + timedelta(seconds=1))
    foto = s.foto(0, T0 + AUSENCIA)
    assert foto["jogadores"][2]["vidas"] == 0 and foto["jogadores"][2]["saiu"]


def test_quem_volta_a_tempo_continua():
    from geral.games.figurinha.sala import AUSENCIA

    s, _, _ = com(2)
    comecar(s)
    s.desconectou(1, T0)
    s.conectou(1, T0 + timedelta(seconds=5))  # a reload
    acao(s, 0, tipo="pronto")
    s.avancar(T0 + AUSENCIA + timedelta(seconds=1))
    assert s.foto(0, T0 + AUSENCIA)["fase"] == "loja"


def test_nao_comeca_so_com_quem_fechou_a_aba():
    from geral.games.figurinha.sala import AUSENCIA

    s, _, _ = com(2)
    s.desconectou(1, T0)
    depois = T0 + AUSENCIA + timedelta(seconds=1)
    assert s.foto(0, depois)["jogadores"][1]["saiu"]  # the page shows who is really here
    with pytest.raises(ErroSala) as erro:
        s.agir(0, {"tipo": "comecar"}, depois)
    assert erro.value.status == 409


# --- the next shop as soon as everyone saw their match (dev, 2026-12-07): no fixed wait ---


def _na_partida(n: int = 2):
    s, tokens, f = com(n)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    assert s.foto(0, T0 + PRAZO_LOJA)["fase"] == "partida"
    return s


def test_loja_abre_quando_todos_viram_o_jogo():
    s = _na_partida()
    agora = T0 + PRAZO_LOJA + timedelta(seconds=12)
    s.agir(0, {"tipo": "visto", "rodada": 1}, agora)
    assert s.foto(0, agora)["fase"] == "partida"  # the other one is still watching
    s.agir(1, {"tipo": "visto", "rodada": 1}, agora)
    foto = s.foto(0, agora)
    assert (foto["fase"], foto["rodada"]) == ("loja", 2)


def test_contra_bots_a_loja_abre_quando_o_humano_ve():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    s.conectou(0, T0)
    s.agir(0, {"tipo": "pronto"}, T0)
    assert s.foto(0, T0)["fase"] == "partida"
    s.agir(0, {"tipo": "visto", "rodada": 1}, T0 + timedelta(seconds=8))
    assert s.foto(0, T0)["fase"] in ("loja", "fim")


def test_visto_de_outra_rodada_nao_conta():
    s = _na_partida()
    agora = T0 + PRAZO_LOJA + timedelta(seconds=5)
    s.agir(0, {"tipo": "visto", "rodada": 7}, agora)
    s.agir(1, {"tipo": "visto", "rodada": 1}, agora)
    assert s.foto(0, agora)["fase"] == "partida"


def test_visto_fora_da_partida_nao_quebra():
    s, _, _ = com(2)
    comecar(s)
    assert s.agir(0, {"tipo": "visto", "rodada": 1}, T0 + timedelta(seconds=1)) == []


def test_eliminado_de_antes_e_quem_fechou_a_aba_nao_seguram():
    s, _, _ = com(4)
    comecar(s)
    s._jogadores[3].vidas = 0  # out since an earlier round: only watching
    s.avancar(T0 + PRAZO_LOJA)
    s.desconectou(2, T0 + PRAZO_LOJA)  # closed the tab mid-round
    agora = T0 + PRAZO_LOJA + timedelta(seconds=20)
    s.agir(0, {"tipo": "visto", "rodada": 1}, agora)
    s.agir(1, {"tipo": "visto", "rodada": 1}, agora)
    assert s.foto(0, agora)["fase"] == "loja"


def test_sem_visto_o_prazo_continua_valendo():
    s = _na_partida()
    from geral.games.figurinha.sala import prazo_da_partida

    fim = T0 + PRAZO_LOJA + prazo_da_partida(s._resultados)
    s.avancar(fim)
    assert s.foto(0, fim)["fase"] == "loja"


def test_revanche_zera_o_visto():
    s, _, _ = com(2)
    comecar(s)
    jogar_ate_o_fim(s)
    rodada_final = s.foto(0, T0)["rodada"]
    for j in s._jogadores:
        j.visto = 1 if rodada_final != 1 else rodada_final
    acao(s, 0, 10_000, tipo="revanche")
    acao(s, 1, 10_000, tipo="revanche")
    agora = T0 + timedelta(seconds=10_000) + PRAZO_LOJA
    s.avancar(agora)
    assert s.foto(0, agora)["fase"] == "partida"  # round 1 again: nobody saw it yet
    s.agir(0, {"tipo": "visto", "rodada": 1}, agora + timedelta(seconds=1))
    assert s.foto(0, agora)["fase"] == "partida"


# --- each one picks the club they wear (dev, 2026-12-07, as in the Garrincha) ---


def test_quem_escolhe_o_clube_veste_ele():
    s, _ = nova()
    s.entrar("Ana", T0, "flamengo")
    s.entrar("Bia", T0, "flamengo")  # the same club: allowed (the match swaps to "fora")
    assert [j["camisa"] for j in s.foto(0, T0)["jogadores"]] == ["flamengo", "flamengo"]


def test_clube_desconhecido_e_recusado():
    s, _ = nova()
    with pytest.raises(ErroSala) as erro:
        s.entrar("Ana", T0, "barcelona")
    assert erro.value.status == 422


def test_bots_ficam_com_os_clubes_que_sobram():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, "abc")
    camisas = [j["camisa"] for j in s.foto(0, T0)["jogadores"]]
    assert camisas[0] == "abc" and "abc" not in camisas[1:] and len(set(camisas)) == 4


def test_sem_escolha_continua_sorteando():
    s, _ = nova()
    s.entrar("Ana", T0, None)
    assert s.foto(0, T0)["jogadores"][0]["camisa"] in BASE_DO_CLUBE


# --- the dev's list of 2026-12-09 ---


def test_cancelar_o_pronto():
    s, _, _ = com(2)
    comecar(s)
    acao(s, 0, tipo="pronto")
    eventos = acao(s, 0, 2, tipo="cancelar_pronto")
    assert {e.para for e in eventos} == {0, 1}  # the others see it too
    assert not s.foto(1, T0)["jogadores"][0]["pronto"]
    acao(s, 1, 3, tipo="pronto")
    assert s.foto(0, T0)["fase"] == "loja"  # 0 is shopping again
    acao(s, 0, 4, tipo="pronto")
    assert s.foto(0, T0)["fase"] == "partida"
    with pytest.raises(ErroSala) as erro:
        acao(s, 0, 5, tipo="cancelar_pronto")
    assert erro.value.status == 409


def _no_fim(n: int) -> tuple[Sala, datetime]:
    s, _, _ = com(n)
    comecar(s)
    jogar_ate_o_fim(s)
    foto = s.foto(0, T0)
    assert foto["fase"] == "fim"
    return s, datetime.fromisoformat(foto["prazo"]) - timedelta(minutes=9)  # just ended


def test_revanche_nao_espera_quem_saiu_ou_fechou_a_aba():
    from geral.games.figurinha.sala import AUSENCIA

    s, agora = _no_fim(4)
    s.agir(0, {"tipo": "revanche"}, agora)
    s.agir(1, {"tipo": "revanche"}, agora)
    s.agir(2, {"tipo": "sair"}, agora)
    s.desconectou(3, agora)
    s.avancar(agora + timedelta(seconds=1))
    assert s.foto(0, agora)["fase"] == "fim"  # 3 may be reloading
    depois = agora + AUSENCIA
    s.avancar(depois)
    foto = s.foto(0, depois)
    assert foto["fase"] == "loja"
    assert [j["vidas"] for j in foto["jogadores"]] == [VIDAS, VIDAS, 0, 0]


def test_revanche_sem_adversario_409():
    s, agora = _no_fim(2)
    s.agir(1, {"tipo": "sair"}, agora)
    with pytest.raises(ErroSala) as erro:
        s.agir(0, {"tipo": "revanche"}, agora)
    assert erro.value.status == 409


def test_revanche_de_quem_ficou_so_nao_comeca():
    s, agora = _no_fim(2)
    s.agir(0, {"tipo": "revanche"}, agora)
    s.agir(1, {"tipo": "sair"}, agora)
    s.avancar(agora + timedelta(seconds=1))
    assert s.foto(0, agora)["fase"] == "fim"


def test_revanche_contra_bots_comeca_na_hora():
    s, _ = nova(bot="facil")
    s.entrar("Ana", T0, None)
    s.conectou(0, T0)
    jogar_ate_o_fim(s)
    agora = T0 + timedelta(seconds=10_000)
    s.agir(0, {"tipo": "revanche"}, agora)
    foto = s.foto(0, agora)
    assert foto["fase"] == "loja" and {j["vidas"] for j in foto["jogadores"]} == {VIDAS}


def test_vitorias_da_sala_somam_nas_revanches():
    s, agora = _no_fim(2)
    primeiro = s.foto(0, agora)["campeao"]
    assert [j["vitorias"] for j in s.foto(0, agora)["jogadores"]] == [
        int(primeiro == 0),
        int(primeiro == 1),
    ]
    for j in (0, 1):
        s.agir(j, {"tipo": "revanche"}, agora)
    while s.foto(0, agora)["fase"] != "fim":
        agora += timedelta(minutes=5)
        s.avancar(agora)
    foto = s.foto(0, agora)
    assert sum(j["vitorias"] for j in foto["jogadores"]) == 2
    assert foto["jogadores"][foto["campeao"]]["vitorias"] >= 1
    assert not any(j["topou"] for j in foto["jogadores"])  # asked again after every game


def test_todos_sabem_quem_ja_viu_o_proprio_jogo():
    s = _na_partida(4)
    agora = T0 + PRAZO_LOJA + timedelta(seconds=5)
    assert not any(j["viu"] for j in s.foto(0, agora)["jogadores"])
    eventos = s.agir(2, {"tipo": "visto", "rodada": 1}, agora)
    assert {e.para for e in eventos} == {0, 1, 2, 3}
    assert [j["viu"] for j in s.foto(0, agora)["jogadores"]] == [False, False, True, False]


def test_eliminado_ve_a_ultima_rodada_durante_a_loja():
    s, _, _ = com(3)
    comecar(s)
    s.avancar(T0 + PRAZO_LOJA)
    s._jogadores[2].vidas = 0
    agora = T0 + PRAZO_LOJA * 4
    s.avancar(agora)
    assert s.foto(2, agora)["fase"] == "loja"
    assert len(s.foto(2, agora)["resultados"]) == 2
    assert s.foto(0, agora)["resultados"] == []


def test_quem_cai_depois_fica_na_frente():
    s, _, _ = com(4)
    comecar(s)
    for j in s._jogadores:
        j.vidas = 1
    s.avancar(T0 + PRAZO_LOJA)
    primeiros = {i for i, j in enumerate(s._jogadores) if j.vidas == 0}
    assert len(primeiros) == 2
    for i in primeiros:
        s._jogadores[i].saldo = 50  # goal difference does not beat lasting longer
    agora = T0
    while s.foto(0, agora)["fase"] != "fim":
        agora += timedelta(minutes=5)
        s.avancar(agora)
    foto = s.foto(0, agora)
    lugares = [j["colocacao"] for j in foto["jogadores"]]
    assert lugares[foto["campeao"]] == 1
    assert {lugares[i] for i in primeiros} == {3, 4}


def test_camisa_escolhida_vai_para_o_campo():
    s, _, _ = com(2)
    clube = s.foto(0, T0)["jogadores"][0]["camisa"]
    de_outro = "vasco-1923" if clube != "vasco" else "abc-1915"
    for ruim in (de_outro, "listrado", None):
        with pytest.raises(ErroSala) as erro:
            acao(s, 0, tipo="uniforme", uniforme=ruim)
        assert erro.value.status == 422
    dele = next(p["id"] for p in CATALOGO if p["clube"] == clube)
    acao(s, 0, tipo="uniforme", uniforme=dele)
    assert s.foto(1, T0)["jogadores"][0]["uniforme"] == dele
    assert [clube, dele] in s._kits(0, 1) and [clube, dele] == s._kits(0, None)[0]


@pytest.mark.parametrize(
    ("a", "b", "visitante"),
    [
        ("casa", "casa", "fora"),
        ("fora", "fora", "casa"),
        ("abc-1915", "abc-1915", "fora"),
        ("abc-1915", "abc-2001", "abc-2001"),
        ("fora", "casa", "casa"),
    ],
)
def test_mesmo_clube_nunca_com_a_mesma_camisa(a, b, visitante):
    s, _ = nova()
    s.entrar("Ana", T0, "abc")
    s.entrar("Bia", T0, "abc")
    s._jogadores[0].uniforme, s._jogadores[1].uniforme = a, b
    assert s._kits(0, 1) == [["abc", a], ["abc", visitante]]


def test_sumula_marca_quem_saiu_e_a_sala_interrompida():
    """Quem saiu não ganha ingresso (docs/features/ingressos.md): a súmula diz quem foi."""
    s, _, _ = com(3)
    comecar(s)
    acao(s, 1, tipo="sair")
    sumula = [e for e in jogar_ate_o_fim(s) if e.tipo == "fim"][0].dados["sumula"]
    assert [j["saiu"] for j in sumula["jogadores"]] == [False, True, False]
    assert sumula["interrompida"] is False
    s, _, _ = com(2)
    comecar(s)
    (fim,) = [e for e in s.encerrar(T0) if e.tipo == "fim"]
    assert fim.dados["sumula"]["interrompida"] is True
