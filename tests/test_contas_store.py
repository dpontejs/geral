"""Accounts, codes and sessions in the SQLite (docs/features/contas.md), without HTTP."""

import sqlite3
from datetime import timedelta

import pytest
from webkit import NOW

from geral.web.contas_store import Conta, ContaStore, ErroConta

SENHA = "bola na rede"


@pytest.fixture
def contas(tmp_path) -> ContaStore:
    return ContaStore(tmp_path / "geral.db")


def criar(contas: ContaStore, email="ana@example.com", apelido="Ana", senha=SENHA) -> Conta:
    pedido, codigo = contas.pedir_conta(email, senha, apelido, NOW)
    return contas.confirmar_conta(pedido, codigo, NOW)


def errado(codigo: str) -> str:
    return f"{(int(codigo) + 1) % 1_000_000:06d}"


def test_confirmar_cria_e_autentica(contas) -> None:
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, " Ana ", NOW)
    assert len(codigo) == 6 and codigo.isdigit()
    assert contas.autenticar("ana@example.com", SENHA) is None  # not before the code
    conta = contas.confirmar_conta(pedido, codigo, NOW)
    assert (conta.email, conta.apelido) == ("ana@example.com", "Ana")
    assert contas.autenticar("ana@example.com", SENHA) == conta
    assert contas.autenticar("ana@example.com", "outra senha") is None
    assert contas.autenticar("bia@example.com", SENHA) is None


def test_codigo_so_vale_uma_vez(contas) -> None:
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    contas.confirmar_conta(pedido, codigo, NOW)
    with pytest.raises(ErroConta):
        contas.confirmar_conta(pedido, codigo, NOW)


def test_email_com_maiusculas_e_espacos_e_a_mesma_conta(contas) -> None:
    conta = criar(contas, email="  Ana@Example.COM ")
    assert conta.email == "ana@example.com"
    assert contas.autenticar("ANA@example.com ", SENHA) == conta


@pytest.mark.parametrize("senha", ["1234567", "x" * 129])
def test_senha_fora_do_tamanho(contas, senha) -> None:
    with pytest.raises(ErroConta) as erro:
        contas.pedir_conta("ana@example.com", senha, "Ana", NOW)
    assert erro.value.campo == "senha"


def test_banco_nao_guarda_segredo_em_claro(contas) -> None:
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    conta = contas.confirmar_conta(pedido, codigo, NOW)
    token = contas.abrir_sessao(conta.id, NOW)
    despejo = "\n".join(sqlite3.connect(contas.path).iterdump())
    assert "ana@example.com" in despejo
    assert SENHA not in despejo and token not in despejo and f"'{codigo}'" not in despejo


def test_codigo_vence_em_15_minutos(contas) -> None:
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    with pytest.raises(ErroConta):
        contas.confirmar_conta(pedido, codigo, NOW + timedelta(minutes=15))
    assert contas.confirmar_conta(pedido, codigo, NOW + timedelta(minutes=14))


def test_quinta_tentativa_errada_trava_ate_o_codigo_certo(contas) -> None:
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    for _ in range(5):
        with pytest.raises(ErroConta):
            contas.confirmar_conta(pedido, errado(codigo), NOW)
    with pytest.raises(ErroConta):
        contas.confirmar_conta(pedido, codigo, NOW)


def test_pedido_de_outro_nao_troca_a_minha_senha(contas) -> None:
    meu, meu_codigo = contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    dele, codigo_dele = contas.pedir_conta("ana@example.com", "senha do outro", "Outro", NOW)
    if codigo_dele != meu_codigo:
        with pytest.raises(ErroConta):
            contas.confirmar_conta(meu, codigo_dele, NOW)
    conta = contas.confirmar_conta(meu, meu_codigo, NOW)
    assert conta.apelido == "Ana" and contas.autenticar("ana@example.com", SENHA)
    with pytest.raises(ErroConta) as erro:  # the e-mail is taken by then
        contas.confirmar_conta(dele, codigo_dele, NOW)
    assert erro.value.campo == "email"


def test_email_com_conta_ganha_pedido_sem_codigo(contas) -> None:
    criar(contas)
    pedido, codigo = contas.pedir_conta("ana@example.com", SENHA, "Outra", NOW)
    assert pedido and codigo is None
    for tentativa in ("", "000000"):
        with pytest.raises(ErroConta):
            contas.confirmar_conta(pedido, tentativa, NOW)


def test_apelido_de_outra_conta_e_recusado_ao_pedir_e_ao_confirmar(contas) -> None:
    pedido, codigo = contas.pedir_conta("bia@example.com", SENHA, "josé", NOW)
    criar(contas, apelido="José")
    with pytest.raises(ErroConta) as erro:
        contas.confirmar_conta(pedido, codigo, NOW)
    assert erro.value.campo == "apelido"
    with pytest.raises(ErroConta) as erro:
        contas.pedir_conta("bia@example.com", SENHA, "JOSE", NOW)
    assert erro.value.campo == "apelido"


@pytest.mark.parametrize("apelido", ["🔥🔥", "A", "x" * 17, "...."])
def test_apelido_que_nao_vale(contas, apelido) -> None:
    with pytest.raises(ErroConta) as erro:
        contas.pedir_conta("ana@example.com", SENHA, apelido, NOW)
    assert erro.value.campo == "apelido"


def test_sessao_vence_em_90_dias_e_renova_uma_vez_por_dia(contas) -> None:
    conta = criar(contas)
    token = contas.abrir_sessao(conta.id, NOW)
    assert contas.sessao(token, NOW + timedelta(hours=1)) == (conta, False)
    assert contas.sessao(token, NOW + timedelta(days=1)) == (conta, True)
    assert contas.sessao(token, NOW + timedelta(days=1, hours=1)) == (conta, False)
    assert contas.sessao(token, NOW + timedelta(days=90, hours=1)) == (conta, True)  # renewed
    assert contas.sessao(token, NOW + timedelta(days=181)) is None
    assert contas.sessao("inventado", NOW) is None


def test_fechar_a_sessao(contas) -> None:
    conta = criar(contas)
    uma, outra = contas.abrir_sessao(conta.id, NOW), contas.abrir_sessao(conta.id, NOW)
    contas.fechar_sessao(uma)
    assert contas.sessao(uma, NOW) is None and contas.sessao(outra, NOW)


def test_codigo_troca_a_senha_e_desconecta_todos(contas) -> None:
    conta = criar(contas)
    token = contas.abrir_sessao(conta.id, NOW)
    pedido, codigo = contas.pedir_senha("Ana@example.com", NOW)
    with pytest.raises(ErroConta) as erro:  # a bad new password does not spend the code
        contas.trocar_com_codigo(pedido, codigo, "curta", NOW)
    assert erro.value.campo == "senha"
    assert contas.trocar_com_codigo(pedido, codigo, "senha novinha", NOW) == conta
    assert contas.sessao(token, NOW) is None
    assert contas.autenticar("ana@example.com", SENHA) is None
    assert contas.autenticar("ana@example.com", "senha novinha") == conta


def test_codigo_de_uma_finalidade_nao_serve_na_outra(contas) -> None:
    criar(contas)
    pedido, codigo = contas.pedir_senha("ana@example.com", NOW)
    with pytest.raises(ErroConta):
        contas.confirmar_conta(pedido, codigo, NOW)


def test_esqueci_de_email_sem_conta_ganha_pedido_sem_codigo(contas) -> None:
    pedido, codigo = contas.pedir_senha("ninguem@example.com", NOW)
    assert pedido and codigo is None
    with pytest.raises(ErroConta):
        contas.trocar_com_codigo(pedido, "000000", "senha novinha", NOW)


def test_trocar_a_senha_pede_a_atual_e_desconecta_todos(contas) -> None:
    conta = criar(contas)
    token = contas.abrir_sessao(conta.id, NOW)
    assert not contas.trocar_senha(conta.id, "chute errado", "senha novinha")
    assert contas.sessao(token, NOW)
    assert contas.trocar_senha(conta.id, SENHA, "senha novinha")
    assert contas.sessao(token, NOW) is None
    assert contas.autenticar("ana@example.com", "senha novinha")


def test_trocar_o_apelido(contas) -> None:
    conta = criar(contas)
    criar(contas, email="bia@example.com", apelido="Bia")
    with pytest.raises(ErroConta):
        contas.trocar_apelido(conta.id, "BIA")
    contas.trocar_apelido(conta.id, "ANA")  # its own, in another case
    contas.trocar_apelido(conta.id, "Aninha")
    assert contas.dono_do_apelido("aninha") == conta.id
    assert contas.dono_do_apelido("Ana") is None
    assert contas.dono_do_apelido("🔥") is None


def test_apagar_exige_a_senha_e_libera_o_apelido(contas) -> None:
    conta = criar(contas)
    token = contas.abrir_sessao(conta.id, NOW)
    contas.pedir_senha("ana@example.com", NOW)
    assert not contas.apagar(conta.id, "chute errado")
    assert contas.apagar(conta.id, SENHA)
    assert contas.sessao(token, NOW) is None
    assert "ana@example.com" not in "\n".join(sqlite3.connect(contas.path).iterdump())
    assert criar(contas, email="outra@example.com").apelido == "Ana"


def test_teto_do_dia_conta_os_emails_enviados(contas) -> None:
    criar(contas)  # used: it was sent all the same
    pedido, _ = contas.pedir_senha("ana@example.com", NOW)
    contas.pedir_conta("ana@example.com", SENHA, "Outra", NOW)  # "you already have an account"
    contas.pedir_senha("ninguem@example.com", NOW)  # sends nothing
    assert contas.pedidos_desde(NOW - timedelta(days=1)) == 3
    contas.esquecer_pedido(pedido)  # the sending failed
    assert contas.pedidos_desde(NOW - timedelta(days=1)) == 2


def test_pedidos_velhos_sao_apagados(contas) -> None:
    contas.pedir_conta("ana@example.com", SENHA, "Ana", NOW)
    contas.pedir_conta("bia@example.com", SENHA, "Bia", NOW + timedelta(days=2))
    assert "ana@example.com" not in "\n".join(sqlite3.connect(contas.path).iterdump())
