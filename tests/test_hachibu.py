"""The Hachibu's workouts: the link between accounts, what they pay and the notice
(docs/features/ingressos-hachibu.md)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest

# ruff: noqa: F811 (the fixtures come from test_partidas)
from test_partidas import SENHA, banco, contas, criar, partidas  # noqa: F401 (fixtures)
from webkit import NOW

from geral.web.hachibu import Aviso, HachibuStore, Ticket, ler_ticket

HOJE = date(2026, 11, 10)
ALUNO = 7
SEGREDO = "s" * 32
# the same vector is in the Hachibu's tests: who signs and who reads must agree
VETOR = (
    "eyJhbHVubyI6NywiZW1haWwiOiJkXHUyMDIyXHUyMDIyXHUyMDIyQGdtYWlsLmNvbSIsInZlbmNlIjo0MTAyNDQ0ODAwfQ"
    ".f3e20e70ada1fbf1cca943b33c9cc9c8af9d9b6106caa4dd0e61c8a8319ec3f7"
)


@pytest.fixture
def ana(contas):
    return criar(contas)


@pytest.fixture
def hachibu(partidas) -> HachibuStore:
    return HachibuStore(partidas.path)


@pytest.fixture
def ligada(ana, hachibu):
    hachibu.ligar(ana.id, ALUNO, NOW)
    return ana


def test_cada_atividade_paga_15(ligada, hachibu, partidas) -> None:
    hachibu.treino(ALUNO, 1, HOJE, NOW)
    assert partidas.saldo(ligada.id) == 15
    assert [(e["texto"], e["valor"]) for e in partidas.extrato(ligada.id)] == [
        ("Treino no Hachibu", 15)
    ]


def test_teto_de_30_por_data_do_treino(ligada, hachibu, partidas) -> None:
    for sessao in (1, 2, 3):
        hachibu.treino(ALUNO, sessao, HOJE, NOW)
    assert partidas.saldo(ligada.id) == 30
    hachibu.treino(ALUNO, 4, HOJE + timedelta(days=1), NOW)
    assert partidas.saldo(ligada.id) == 45


def test_avisos_simultaneos_respeitam_o_teto(ligada, hachibu, partidas) -> None:
    with ThreadPoolExecutor(8) as varios:
        list(varios.map(lambda s: hachibu.treino(ALUNO, s, HOJE, NOW), range(8)))
    assert partidas.saldo(ligada.id) == 30


def test_mesmo_treino_paga_uma_vez(ligada, hachibu, partidas) -> None:
    for _ in range(3):
        hachibu.treino(ALUNO, 1, HOJE, NOW)
    assert partidas.saldo(ligada.id) == 15


def test_treino_antes_da_ligacao_nao_paga(ana, hachibu, partidas) -> None:
    # 01:00 UTC of the 11th is still the 10th in Brasília
    hachibu.ligar(ana.id, ALUNO, datetime(2026, 11, 11, 1, tzinfo=UTC))
    hachibu.treino(ALUNO, 1, HOJE - timedelta(days=1), NOW)
    assert partidas.saldo(ana.id) == 0
    hachibu.treino(ALUNO, 2, HOJE, NOW)
    assert partidas.saldo(ana.id) == 15


def test_treino_sem_vinculo_nao_paga(ligada, hachibu, partidas) -> None:
    hachibu.treino(99, 1, HOJE, NOW)
    hachibu.desligar(ALUNO)
    hachibu.treino(ALUNO, 1, HOJE, NOW)
    assert hachibu.apelido(ALUNO) is None
    assert partidas.saldo(ligada.id) == 0


def test_conta_apagada_leva_o_vinculo(ligada, hachibu, contas, partidas) -> None:
    assert hachibu.apelido(ALUNO) == "Ana"
    assert contas.apagar(ligada.id, SENHA)
    assert hachibu.apelido(ALUNO) is None
    hachibu.treino(ALUNO, 1, HOJE, NOW)
    assert partidas.saldo(ligada.id) == 0


def test_ligar_de_novo_troca_o_vinculo(ligada, contas, hachibu) -> None:
    bia = criar(contas, "Bia")
    hachibu.ligar(bia.id, ALUNO, NOW)  # the same student, another account
    assert hachibu.apelido(ALUNO) == "Bia"
    hachibu.ligar(bia.id, 8, NOW)  # the same account, another student
    assert (hachibu.apelido(ALUNO), hachibu.apelido(8)) == (None, "Bia")
    hachibu.ligar(ligada.id, ALUNO, NOW)
    hachibu.ligar(ligada.id, 8, NOW)  # both sides already linked, to different ones
    assert (hachibu.apelido(ALUNO), hachibu.apelido(8)) == (None, "Ana")


def test_ligar_o_mesmo_par_mantem_a_data(ligada, hachibu, partidas) -> None:
    hachibu.ligar(ligada.id, ALUNO, NOW + timedelta(days=2))
    hachibu.treino(ALUNO, 1, HOJE + timedelta(days=1), NOW)
    assert partidas.saldo(ligada.id) == 15


def test_aviso_soma_os_creditos_e_some_ao_fechar(ligada, hachibu) -> None:
    assert hachibu.aviso(ligada.id) is None
    hachibu.treino(ALUNO, 1, HOJE, NOW)
    hachibu.treino(ALUNO, 2, HOJE, NOW)
    aviso = hachibu.aviso(ligada.id)
    assert (aviso.treinos, aviso.valor) == (2, 30)
    # one more arrives while the notice is open: it is told next time
    hachibu.treino(ALUNO, 3, HOJE + timedelta(days=1), NOW)
    hachibu.visto(ligada.id, aviso.ate, NOW)
    hachibu.visto(ligada.id, aviso.ate, NOW)
    outro = hachibu.aviso(ligada.id)
    assert outro == Aviso(1, 15, outro.ate)
    hachibu.visto(ligada.id, outro.ate, NOW)
    assert hachibu.aviso(ligada.id) is None


def test_ticket() -> None:
    assert ler_ticket(VETOR, SEGREDO, NOW) == Ticket(ALUNO, "d•••@gmail.com")
    vencido = datetime.fromtimestamp(4102444800, UTC)
    assert ler_ticket(VETOR, SEGREDO, vencido) is None
    assert ler_ticket(VETOR, "x" * 32, NOW) is None
    for ruim in ("", ".", "é.é", "a.b", "x" + VETOR[1:], VETOR[:-1] + "0", VETOR + "."):
        assert ler_ticket(ruim, SEGREDO, NOW) is None, ruim
