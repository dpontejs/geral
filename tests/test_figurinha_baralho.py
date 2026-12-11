import hashlib
import json
from collections import Counter

from geral.games.figurinha import dados
from geral.games.figurinha.forca import BASE_DO_CLUBE


def test_carrega_e_valida():
    assert dados.carregar().cartas


def test_8_lendas_por_clube():
    assert Counter(c.epoca for c in dados.carregar().cartas)["lenda"] == 8 * len(BASE_DO_CLUBE)


def test_baralho_abc_csa_atuais():
    atuais = Counter(c.clube for c in dados.carregar().cartas if c.epoca == "atual")
    assert atuais["abc"] >= 15
    assert atuais["csa"] >= 15


def test_versao_bate_com_as_cartas():
    baralho = dados.carregar()
    conteudo = json.dumps(
        [c.model_dump() for c in baralho.cartas], sort_keys=True, ensure_ascii=False
    )
    assert baralho.versao == hashlib.sha256(conteudo.encode()).hexdigest()[:12]
