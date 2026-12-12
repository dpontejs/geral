"""The 3D games ask for the new body behind CORPO_NOVO (corpo-novo.js reads data-corpo)."""

import pytest
from webkit import make_client


@pytest.mark.parametrize("pagina", ["/jogos/mano", "/jogos/garrincha", "/jogos/figurinha"])
def test_chave_chega_a_pagina_e_o_carregador_acha_o_three(store, mailer, clock, pagina):
    desligada = make_client(store, mailer, clock, FIGURINHA=True).get(pagina).text
    assert 'data-corpo=""' in desligada
    ligada = make_client(store, mailer, clock, FIGURINHA=True, CORPO_NOVO=True).get(pagina).text
    assert 'data-corpo="1"' in ligada
    # the vendored GLTFLoader imports the bare "three": the page's import map must map it
    assert '"three": "/static/vendor/three/three.module.js"' in ligada
    assert '"/static/geral/corpo-novo.js": "/static/geral/corpo-novo.js?v=' in ligada
