import json
import tomllib
from collections import Counter
from pathlib import Path

from geral.games.figurinha.forca import BASE_DO_CLUBE
from geral.games.figurinha.modelos import Habilidade

GAMES = Path(__file__).parent.parent / "src/geral/games"
LENDAS = tomllib.loads((GAMES / "figurinha/lendas.toml").read_text())["lenda"]
HABILIDADES = tomllib.loads((GAMES / "figurinha/habilidades.toml").read_text())


def test_oito_lendas_por_clube():
    assert Counter(lenda["clube"] for lenda in LENDAS) == {c: 8 for c in BASE_DO_CLUBE}


def test_lenda_aparece_uma_vez():
    assert len({lenda["id"] for lenda in LENDAS}) == len(LENDAS) == 8 * len(BASE_DO_CLUBE)


def test_toda_lenda_tem_habilidade():
    assert [lenda["nome"] for lenda in LENDAS if lenda["id"] not in HABILIDADES] == []
    for habilidade in HABILIDADES.values():
        Habilidade(**habilidade)


def test_cada_clube_tem_goleiro_e_defensor_lenda():
    for clube in BASE_DO_CLUBE:
        posicoes = {lenda["posicao"] for lenda in LENDAS if lenda["clube"] == clube}
        assert "GOL" in posicoes, clube
        assert posicoes & {"ZAG", "LAT"}, clube


def test_forca_das_lendas_acima_dos_atuais():
    assert all(86 <= lenda["forca"] <= 95 for lenda in LENDAS)


def test_ids_das_lendas_existem_no_setea0_ou_na_carreira():
    setea0 = json.loads((GAMES / "setea0/setea0.json").read_text())["clubes"]
    carreira = tomllib.loads((GAMES / "carreira/lendas.toml").read_text())["lenda"]
    conhecidos = {j["id"] for c in setea0.values() for j in c["jogadores"]}
    conhecidos |= {lenda["wikidata"] for lenda in carreira}
    assert [lenda["nome"] for lenda in LENDAS if lenda["id"] not in conhecidos] == []
