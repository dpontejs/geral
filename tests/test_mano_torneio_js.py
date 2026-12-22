"""The tournament's screens (mano-torneio.js): the bracket, the summary line and the crests."""

import json
import shutil
import subprocess
from pathlib import Path

from geral.games.mano.times import GRADE

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/mano-torneio.js"
ESCUDOS = {t["slug"]: t["escudo"] for t in GRADE}


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"import * as T from {json.dumps(MODULO.as_uri())};" + corpo
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def _lado(jogador: int, apelido: str, time: str = "flamengo", bot: bool = False) -> dict:
    nomes = {t["slug"]: t["nome"] for t in GRADE}
    return {"jogador": jogador, "apelido": apelido, "bot": bot, "time": time,
            "time_nome": nomes[time]}  # fmt: skip


def _jogo(id_, fase, a, b, placar, vencedor=None, situacao="vivo") -> dict:
    return {
        "id": id_,
        "fase": fase,
        "a": a,
        "b": b,
        "placar": placar,
        "serie": [[True] * placar[0], [True] * placar[1]],
        "situacao": situacao,
        "vencedor": vencedor,
        "sumula": f"{id_}-1" if vencedor is not None else None,
    }


ANA, BIA, CAU, BOT = (
    _lado(0, "Ana"),
    _lado(1, "Bia", "vasco"),
    _lado(2, "Cau", "abc"),
    _lado(3, "Bot 1", "csa", bot=True),
)
QUARTAS = {
    "fase": "semi",
    "proxima_em": None,
    "dono": 0,
    "inscritos": [ANA, BIA, CAU],
    "jogos": [
        _jogo("k-s1", "semi", ANA, BOT, [4, 2], vencedor=0, situacao="fim"),
        _jogo("k-s2", "semi", BIA, CAU, [1, 1]),
    ],
    "campeao": None,
}


def test_rodadas_desenham_as_vagas_futuras_com_quem_ja_passou():
    colunas = _rodar(f"console.log(JSON.stringify(T.rodadas({json.dumps(QUARTAS)})))")
    assert [c["nome"] for c in colunas] == ["Semifinal", "Final"]
    assert len(colunas[0]["jogos"]) == 2 and len(colunas[1]["jogos"]) == 1
    final = colunas[1]["jogos"][0]
    assert final["a"]["apelido"] == "Ana" and final["b"] is None  # Ana is through, the other TBD


def test_rodadas_de_chave_de_16():
    jogos = [
        _jogo(f"k-o{n}", "oitavas", _lado(2 * n, f"P{n}"), _lado(2 * n + 1, f"Q{n}"), [0, 0])
        for n in range(8)
    ]
    chave = QUARTAS | {"fase": "oitavas", "jogos": jogos}
    colunas = _rodar(f"console.log(JSON.stringify(T.rodadas({json.dumps(chave)})))")
    assert [len(c["jogos"]) for c in colunas] == [8, 4, 2, 1]
    assert [c["fase"] for c in colunas] == ["oitavas", "quartas", "semi", "final"]


def test_escudo_real_na_chave():
    """The bracket uses the clubs' 16-bit crests (times.GRADE), with the initials under them."""
    html = _rodar(
        f"console.log(JSON.stringify(T.htmlChave({json.dumps(QUARTAS)},"
        f" {{eu: 0, escudos: {json.dumps(ESCUDOS)}}})))"
    )
    for time in ("flamengo", "vasco", "abc", "csa"):
        assert f'src="{ESCUDOS[time]}"' in html
    assert 'data-sigla="FLA"' in html
    assert "Ao vivo" in html and 'href="/jogos/mano/s/k-s1-1"' in html  # a finished one links
    assert "a definir" in html and "você" in html


def test_escudo_real_nas_inscricoes():
    est = {"torneio": QUARTAS | {"fase": "inscricoes", "jogos": []}, "dono": True,
           "publica": False, "pedidos": []}  # fmt: skip
    html = _rodar(
        f"const times = {json.dumps(GRADE)};"
        f"console.log(JSON.stringify(T.htmlInscricoes({json.dumps(est)},"
        " {eu: 0, sala: 'k3x9q2', link: 'https://geral.test/jogos/mano/t/k3x9q2', times,"
        f" escudos: {json.dumps(ESCUDOS)}}})))"
    )
    assert f'src="{ESCUDOS["vasco"]}"' in html
    assert "K3X9Q2" in html and "chave de 4" in html and "1 vaga vira bot médio" in html
    assert (
        'data-tn="comecar"' in html and " disabled" not in html.split('data-tn="comecar"')[1][:12]
    )
    assert 'aria-pressed="true"' in html  # my team marked on the grid


def test_resumo_de_quem_passou_e_de_quem_caiu():
    r = _rodar(
        f"const c = {json.dumps(QUARTAS)};"
        "console.log(JSON.stringify([T.resumo(c, 0), T.resumo(c, 3), T.resumo(c, 1),"
        " T.resumo({...c, jogos: []}, 0)]))"
    )
    passou, caiu, jogando, nada = r
    assert passou["titulo"] == "Você passou: 4 × 2 no Bot 1" and passou["sumula"] == "k-s1-1"
    assert "final começa 10 s depois do último jogo da semifinal" in passou["texto"]
    assert caiu["titulo"] == "Você caiu: 2 × 4 para Ana"
    assert jogando["titulo"].startswith("Jogando: 1 × 1")
    assert nada is None


def test_campeao_com_o_nome_do_time():
    final = _jogo("k-f1", "final", ANA, BIA, [5, 4], vencedor=1, situacao="fim")
    final["serie"] = [[True, False, True, True, True, False], [True] * 5 + [True]]
    chave = QUARTAS | {"fase": "fim", "jogos": [final], "campeao": BIA}
    html = _rodar(
        f"console.log(JSON.stringify(T.htmlCampeao({json.dumps(chave)},"
        f" {{escudos: {json.dumps(ESCUDOS)}}})))"
    )
    assert "VASCO CAMPEÃO" in html
    assert "Bia levou o Torneio do Mano · final 4 × 5 nas alternadas contra Ana (Flamengo)" in html


def test_garrincha_com_seus_nomes_e_links():
    """The same screens serve the Garrincha's tournament: its name, its súmulas' links."""
    final = _jogo("k-f1", "final", ANA, BIA, [3, 1], vencedor=0, situacao="fim")
    chave = QUARTAS | {"fase": "fim", "jogos": [final], "campeao": ANA}
    est = {"torneio": QUARTAS | {"fase": "inscricoes", "jogos": []}, "dono": True,
           "publica": False, "pedidos": []}  # fmt: skip
    chave_html, campeao, cab, insc = _rodar(
        f"const c = {json.dumps(chave)}, o = {{jogo: 'garrincha'}};"
        "console.log(JSON.stringify([T.htmlChave(c, o), T.htmlCampeao(c, o),"
        " T.htmlCabecalho(c, o),"
        f" T.htmlInscricoes({json.dumps(est)}, {{eu: 0, sala: 'k3x9q2', link: 'l', times: [],"
        " jogo: 'garrincha'})]))"
    )
    assert 'href="/jogos/garrincha/s/k-f1-1"' in chave_html
    assert "Ana levou o Torneio do Garrincha" in campeao
    assert "Torneio do Garrincha" in cab
    assert "Torneio do Garrincha" in insc and "Mano" not in insc


def test_recibos_do_torneio_de_cada_um():
    """The ingressos notice: my last match while the cup goes on; at the end, the final's two and
    the champion's title, under the keys the ledger has."""
    final = _jogo("k-f1", "final", ANA, BIA, [5, 4], vencedor=0, situacao="fim")
    fim = QUARTAS | {"fase": "fim", "jogos": [*QUARTAS["jogos"], final], "campeao": ANA}
    ana, bia = ANA["jogador"], BIA["jogador"]
    andando, campea, vice, caiu = _rodar(
        f"const q = {json.dumps(QUARTAS)}, f = {json.dumps(fim)};"
        "console.log(JSON.stringify([T.recibos(q, 0, 'k'),"
        f" T.recibos(f, {ana}, 'k'), T.recibos(f, {bia}, 'k'), T.recibos(f, 3, 'k')]))"
    )
    assert andando == ["mano/k-s1-1"]
    assert campea == ["mano/k-f1-1", "mano/k-t"] and vice == ["mano/k-f1-1"] and caiu == []
