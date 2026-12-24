from random import Random

import pytest
from figurinha_fake import carta

from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Baralho
from geral.games.leilao.bot import PERFIS, Perfil, limite_do_bot

VAGAS = ("GOL", "ZAG", "MEI", "ATA", "ATA")
TIME_CARTAS = [carta(f"t{i}", f"c{i}", pos, 60) for i, pos in enumerate(VAGAS)]
CRAQUE, MEDIO, RUIM = (carta(n, "z", "ATA", f) for n, f in (("c", 92), ("m", 74), ("r", 55)))
B = Baralho(versao="t", cartas=[*TIME_CARTAS, CRAQUE, MEDIO, RUIM])
TIME = [Escalado(carta=c.id) for c in TIME_CARTAS]
EXATO = Perfil("exato", 1, 0, 0)


@pytest.mark.parametrize("perfil", PERFIS, ids=lambda p: p.nome)
def test_limite_cabe_no_bolso(perfil):
    for s in range(500):
        limite = limite_do_bot(CRAQUE, TIME, 43, perfil, B, Random(s))
        assert 0 <= limite <= 43
        assert limite % 5 == 0


def test_so_paga_por_quem_melhora():
    for s in range(100):
        ruim, medio, craque = (
            limite_do_bot(c, TIME, 200, EXATO, B, Random(s)) for c in (RUIM, MEDIO, CRAQUE)
        )
        assert ruim == 0 < medio < craque


def test_blefe_encarece_quem_nao_serve():
    cheio = [*TIME[:3], Escalado(carta="c"), Escalado(carta="c2")]
    baralho = Baralho(versao="t", cartas=[*B.cartas, carta("c2", "y", "ATA", 92)])
    assert limite_do_bot(MEDIO, cheio, 200, EXATO, baralho, Random(1)) == 0
    blefador = Perfil("blefador", 1, 0, 1)
    assert limite_do_bot(MEDIO, cheio, 200, blefador, baralho, Random(1)) >= 10


def test_reproduzivel():
    um, dois = (limite_do_bot(CRAQUE, TIME, 80, PERFIS[1], B, Random(9)) for _ in range(2))
    assert um == dois
