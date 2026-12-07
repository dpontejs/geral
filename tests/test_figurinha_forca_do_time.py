from figurinha_fake import baralho, carta

from geral.games.figurinha.forca_do_time import ENTROSAMENTO, ESTRELA, setores
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Habilidade


def e(id_: str, estrelas: int = 1) -> Escalado:
    return Escalado(carta=id_, estrelas=estrelas)


def hab(gatilho: str, efeito: str, valor: int) -> Habilidade:
    return Habilidade(gatilho=gatilho, efeito=efeito, valor=valor, texto="x")


B = baralho(
    carta("forte", "c", "ATA", 80, habilidade=hab("sempre", "ataque", 5)),
    carta("maestro", "c", "MEI", 70, habilidade=hab("sempre", "contagia", 3)),
    carta("xerife", "c", "ZAG", 70, habilidade=hab("sempre", "anula_atacante", 20)),
    carta("xerife2", "b", "ZAG", 70, habilidade=hab("sempre", "anula_atacante", 20)),
    carta("tardio", "c", "ATA", 70, habilidade=hab("segundo_tempo", "ataque", 9)),
    carta("lendaB", "b", "MEI", 90, "lenda"),
    carta("cATA", "c", "ATA", 70),
)
VAZIO = [None] * 5


def test_linha_no_gol_vale_metade():
    assert setores([e("aGOL0")] + [None] * 4, VAZIO, B).goleiro == 70
    assert setores([e("aMEI0")] + [None] * 4, VAZIO, B).goleiro == 35


def test_estrela_soma_8():
    assert ESTRELA == 8
    assert setores([None, e("aATA0", 3)] + [None] * 3, VAZIO, B).ataque == 70 + 16


def test_setor_pela_posicao():
    s = setores([e("aGOL0"), e("aZAG0"), e("bLAT0"), e("bMEI0"), e("cATA")], VAZIO, B)
    assert (s.defesa, s.meio, s.ataque) == (140, 70, 70)


def test_entrosamento_de_clube():
    s = setores([None, e("aZAG0"), e("aMEI0"), e("aATA0"), None], VAZIO, B)
    assert ENTROSAMENTO == 4
    assert (s.defesa, s.meio, s.ataque) == (74, 74, 74)


def test_tres_atuais_nao_entrosam():
    s = setores([None, e("aZAG0"), e("bMEI0"), e("aATA0"), e("bATA0")], VAZIO, B)
    assert s.ataque == 140


def test_tres_lendas_entrosam():
    s = setores([None, e("L0"), e("L1"), e("lendaB"), None], VAZIO, B)
    # L0, L1: clube a (2 cartas, sem clube); 3 lendas: +4 cada; habilidade sempre/ataque +1 cada
    assert (s.ataque, s.meio) == (92 + 4 + 1 + 92 + 4 + 1 + 1, 90 + 4)


def test_habilidade_sempre_soma_no_setor():
    s = setores([None, e("forte")] + [None] * 3, VAZIO, B)
    assert (s.ataque, s.ativas) == (85, ["forte"])


def test_contagia_os_do_clube():
    s = setores([None, e("maestro"), e("tardio"), None, None], VAZIO, B)
    assert (s.meio, s.ataque) == (70, 73)


def test_anula_nao_fica_negativo():
    meu = [None, e("aATA0")] + [None] * 3
    assert setores(meu, [None, e("xerife")] + [None] * 3, B).ataque == 30
    s = setores(meu, [None, e("xerife"), e("xerife2")] + [None] * 2, B)
    assert s.ataque == 0


def test_momento_fica_para_a_simulacao():
    s = setores([None, e("tardio")] + [None] * 3, VAZIO, B)
    assert (s.ataque, s.ativas) == (70, [])


def test_vaga_vazia_conta_zero():
    s = setores(VAZIO, VAZIO, B)
    assert (s.goleiro, s.defesa, s.meio, s.ataque) == (0, 0, 0, 0)


def test_quanto_de_cada_setor_vem_do_entrosamento():
    # three of club a: each one +ENTROSAMENTO in its own sector (the bars show that share)
    time = [e("aGOL0"), e("aZAG0"), e("aATA0"), e("bMEI0"), None]
    s = setores(time, VAZIO, B)
    assert s.entrosamento == {
        "goleiro": ENTROSAMENTO,
        "defesa": ENTROSAMENTO,
        "meio": 0,
        "ataque": ENTROSAMENTO,
    }
    sem = setores([e("aGOL0"), e("bZAG0"), None, None, None], VAZIO, B)
    assert set(sem.entrosamento.values()) == {0}
