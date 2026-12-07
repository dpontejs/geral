import pytest

from geral.games.figurinha.forca import TETO_ATUAL, forca_atual


def test_melhor_do_abc_passa_o_pior_do_flamengo():
    assert forca_atual("abc", 1.0) > forca_atual("flamengo", 0.0)


def test_melhor_do_flamengo_passa_o_melhor_do_abc():
    assert forca_atual("flamengo", 1.0) > forca_atual("abc", 1.0)


def test_atual_nunca_passa_85():
    assert TETO_ATUAL == 85
    assert all(forca_atual(c, 1.0) <= 85 for c in ("flamengo", "palmeiras", "vasco"))


def test_clube_desconhecido_keyerror():
    with pytest.raises(KeyError):
        forca_atual("sport", 0.5)
