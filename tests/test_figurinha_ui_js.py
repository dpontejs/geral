"""The Figurinha's screen helpers (figurinha-ui.js), run with node like the other page modules."""

import json
import shutil
import subprocess
from pathlib import Path

from figurinha_fake import baralho, carta

from geral.games.figurinha.forca_do_time import entrosados
from geral.games.figurinha.mesa import Escalado
from geral.games.figurinha.modelos import Habilidade

ROOT = Path(__file__).resolve().parents[1]
MODULO = ROOT / "src/geral/static/geral/figurinha-ui.js"
HAB = Habilidade(gatilho="falta", efeito="lance_extra", valor=2, texto="Falta do Zico")
B = baralho(
    carta("zico", "a", "MEI", 95, "lenda", habilidade=HAB),
    carta("<b>x</b>", "b", "ATA"),
    carta("Lb", "b", "ATA", 91, "lenda"),  # a legend of another club (the fake's are all of a)
)
CARTAS = {c.id: c.model_dump() for c in B.cartas}


def rodar(expressao: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as ui from {json.dumps(MODULO.as_uri())};"
        f"const cartas = {json.dumps(CARTAS)};"
        f"console.log(JSON.stringify({expressao}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_carta_escapa_o_nome():
    html = rodar('ui.cartaHtml(cartas["<b>x</b>"])')
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html


def test_carta_lenda_tem_tarja_e_habilidade():
    html = rodar("ui.cartaHtml(cartas.zico)")
    assert "LENDA" in html and "Falta do Zico" in html and ">95<" in html
    assert "★" not in html  # no repeated stickers, no stars (dev, 2026-12-09)


def test_carta_com_a_cor_do_clube():
    assert 'style="--cor:#B3121B"' in rodar('ui.cartaHtml(cartas.aMEI0, { cor: "#B3121B" })')
    assert "--cor" not in rodar('ui.cartaHtml(cartas.aMEI0, { cor: "red;}" })')  # only #hex


def lance(**kw) -> dict:
    base = {"minuto": 37, "time": 0, "tipo": "gol", "origem": "falta", "autor": "zico"}
    return base | {"goleiro": "bGOL0", "habilidade": "zico"} | kw


def test_narracao_de_gol_com_habilidade():
    assert rodar(f"ui.narracao({json.dumps(lance())}, cartas)") == "zico, 37': gol de falta."


def test_narracao_de_defesa_e_trave():
    defesa = rodar(f"ui.narracao({json.dumps(lance(tipo='defesa', origem='jogada'))}, cartas)")
    trave = rodar(f"ui.narracao({json.dumps(lance(tipo='trave', origem='penalti'))}, cartas)")
    assert defesa == "zico, 37': bGOL0 defende."
    assert trave == "zico, 37': pênalti na trave."


def test_narracao_sem_autor():
    sem = lance(autor=None, tipo="defesa", origem="jogada", goleiro=None)
    assert rodar(f"ui.narracao({json.dumps(sem)}, cartas)") == "37': defendida."


def test_selos_batem_com_o_entrosamento_do_python():
    times = [
        ["aGOL0", "aZAG0", "aMEI0", "bATA0", None],
        ["L0", "L1", "L2", "bATA0", "bGOL0"],
        ["aGOL0", "bZAG0", None, None, None],
    ]
    nomes = {"a": "Clube A", "b": "Clube B"}
    for time in times:
        escalados = [{"carta": c, "estrelas": 1} if c else None for c in time]
        selos = rodar(f"ui.selos({json.dumps(escalados)}, cartas, {json.dumps(nomes)})")
        acesos = {s["clube"] for s in selos if s["aceso"] and s.get("clube")}
        esperado = entrosados([Escalado(carta=c) if c else None for c in time], B)
        assert acesos == esperado
        lendas = sum(c is not None and CARTAS[c]["epoca"] == "lenda" for c in time)
        bolas = "●" * min(lendas, 3) + "○" * (3 - min(lendas, 3))
        assert {
            "texto": f"LENDAS {bolas}" + (" +4" if lendas >= 3 else ""),
            "aceso": lendas >= 3,
        } in selos


def test_depois_da_queda():
    casos = {
        "fechou": {"pagina": 404, "sumula": False, "token": 404},
        "sumula": {"pagina": 200, "sumula": True, "token": 404},
        "entrar": {"pagina": 200, "sumula": False, "token": 403},
        "reconectar": {"pagina": 200, "sumula": False, "token": 200},
    }
    for esperado, caso in casos.items():
        assert rodar(f"ui.depoisDaQueda({json.dumps(caso)})") == esperado, caso
    assert rodar('ui.depoisDaQueda({"pagina": 0, "sumula": false, "token": 0})') == "reconectar"


def test_seletor_do_foco():
    vaga = rodar('ui.seletorDoFoco({ vaga: "time,1" })')
    assert vaga == '[data-vaga="time,1"]'
    assert rodar('ui.seletorDoFoco({ acao: "pronto" })') == '[data-acao="pronto"]'
    assert rodar('ui.seletorDoFoco({ comprar: "2" })') == '[data-comprar="2"]'
    assert rodar("ui.seletorDoFoco({})") is None
    assert rodar('ui.seletorDoFoco({ vaga: "x\\"]" })') is None  # only what the page writes


def test_inicio_dos_lances_pelo_relogio_do_servidor():
    # the round's results opened at `aberto`; this page got the estado (agora) 12 s into it,
    # at its own clock 5000 ms: the lances started 12 s - 1 s of lead-in before that
    estado = {"aberto": "2026-12-04T20:00:00+00:00", "agora": "2026-12-04T20:00:12+00:00"}
    inicio = rodar(f"ui.inicioDosLances({json.dumps(estado)}, 5000)")
    assert inicio == 5000 - 12_000 + 1_000
    cedo = {"aberto": "2026-12-04T20:00:00+00:00", "agora": "2026-12-04T20:00:00+00:00"}
    assert rodar(f"ui.inicioDosLances({json.dumps(cedo)}, 5000)") == 6000


def test_penaltis_de_outro_jogo_nao_atrasam_os_lances():
    # a shootout elsewhere in the round makes the deadline longer: my lances still start now
    estado = {
        "aberto": "2026-12-04T20:00:00+00:00",
        "agora": "2026-12-04T20:00:00+00:00",
        "prazo": "2026-12-04T20:01:02+00:00",
    }
    assert rodar(f"ui.inicioDosLances({json.dumps(estado)}, 5000)") == 6000


def _lance(minuto, tipo, habilidade=None):
    return {"minuto": minuto, "time": 0, "tipo": tipo, "habilidade": habilidade}


def test_todo_gol_aparece_na_tela():
    # 3 × 6: nine goals and four other moments; every goal on screen, in minute order
    lances = [_lance(m, "gol") for m in (5, 12, 14, 17, 20, 33, 50, 61, 88)]
    lances += [_lance(m, "defesa") for m in (2, 40, 70, 80)]
    vistos = rodar(f"ui.lancesNaTela({json.dumps(lances)})")
    assert [lance["minuto"] for lance in vistos] == [5, 12, 14, 17, 20, 33, 50, 61, 88]


def test_poucos_gols_completam_ate_quatro():
    lances = [_lance(30, "gol"), _lance(10, "defesa"), _lance(60, "trave"), _lance(70, "defesa")]
    lances += [_lance(80, "defesa", habilidade="x"), _lance(85, "defesa")]
    vistos = rodar(f"ui.lancesNaTela({json.dumps(lances)})")
    assert [lance["minuto"] for lance in vistos] == [10, 30, 60, 80]  # goal, ability, post, save


def test_placar_antes_de_dois_gols_no_mesmo_minuto():
    lances = [
        {"minuto": 37, "time": 0, "tipo": "gol"},
        {"minuto": 37, "time": 1, "tipo": "gol"},
        {"minuto": 50, "time": 0, "tipo": "defesa"},
    ]
    todos = json.dumps(lances)
    antes = rodar(f"{todos}.map((x, i, l) => ui.placarAntes(l, x))")
    assert antes == [[0, 0], [1, 0], [1, 1]]


def _time(*ids):
    return [{"carta": c, "estrelas": 1} if c else None for c in ids]


def test_selos_mostram_o_progresso_em_bolinhas():
    nomes = {"a": "Clube A"}
    dois = rodar(
        f"ui.selos({json.dumps(_time('aGOL0', 'aZAG0', 'bMEI0'))}, cartas, {json.dumps(nomes)})"
    )
    assert {"clube": "a", "texto": "CLUBE A ●●○", "aceso": False} in dois
    tres = rodar(
        f"ui.selos({json.dumps(_time('aGOL0', 'aZAG0', 'aMEI0'))}, cartas, {json.dumps(nomes)})"
    )
    assert {"clube": "a", "texto": "CLUBE A ●●● +4", "aceso": True} in tres


def test_tarja_de_entrosamento_na_loja():
    def tarja(time, carta):
        return rodar(f"ui.entrosaCom({json.dumps(time)}, cartas, {json.dumps(carta)})")

    assert tarja(_time("aGOL0"), "aATA0") == "ENTROSA 2/3"
    assert tarja(_time("aGOL0", "aZAG0"), "aATA0") == "ENTROSA 3/3"
    assert tarja(_time("bGOL0"), "aATA0") == ""  # nobody of club a yet
    assert tarja(_time("aGOL0", "aZAG0", "aMEI0"), "aATA0") == ""  # already entrosado
    assert tarja(_time("L0", "L1"), "Lb") == "LENDAS 3/3"


def test_cartas_entrosadas_no_campo():
    vagas = rodar(
        f"ui.vagasEntrosadas({json.dumps(_time('aGOL0', 'aZAG0', 'bMEI0', 'aATA0'))}, cartas)"
    )
    assert vagas == [0, 1, 3]
    assert rodar(f"ui.vagasEntrosadas({json.dumps(_time('L0', 'L1', 'L2', 'bMEI0'))}, cartas)") == [
        0,
        1,
        2,
    ]


def _dica(mesa: dict, vistas=(), rodada=1):
    estado = {"mesa": mesa, "cartas": CARTAS, "rodada": rodada}
    return rodar(f"ui.dicaDaLoja({json.dumps(estado)}, {json.dumps(list(vistas))})")


def _mesa(time=(), banco=(), loja=("aMEI0", "bATA0", "aGOL0", None, None)):
    def pad(ids, n):
        return [{"carta": c, "estrelas": 1} if c else None for c in ids] + [None] * (n - len(ids))

    return {"time": pad(time, 5), "banco": pad(banco, 3), "loja": list(loja), "moedas": 10}


def test_primeira_dica_e_arrastar():
    d = _dica(_mesa())
    assert d["id"] == "arrastar" and d["onde"] == "loja"


def test_dica_do_goleiro_quando_a_area_esta_vazia():
    d = _dica(_mesa(time=(None, "aMEI0")), vistas=["arrastar"])
    assert d["id"] == "goleiro" and d["onde"] == "time"
    assert _dica(_mesa(time=("aGOL0", "aMEI0")), vistas=["arrastar"]) is None or (
        _dica(_mesa(time=("aGOL0", "aMEI0")), vistas=["arrastar"])["id"] != "goleiro"
    )


def test_dica_de_entrosamento_quando_aparece():
    entrosa = _mesa(time=("aGOL0", "aZAG0"), loja=("aATA0", None, None, None, None))
    assert _dica(entrosa, vistas=["arrastar"])["id"] == "entrosa"


def test_dica_do_pronto_com_o_time_montado():
    cheio = _mesa(time=("aGOL0", "bZAG0", "bMEI0", None, None), loja=(None,) * 5)
    assert _dica(cheio, vistas=["arrastar", "goleiro", "entrosa"])["id"] == "pronto"


def test_dica_vista_nao_volta():
    todas = ["arrastar", "goleiro", "entrosa", "pronto"]
    assert _dica(_mesa(), vistas=todas) is None


def _aberto(r: dict, viu: list[bool], revelada: bool, na_tela: bool = False) -> bool:
    jogadores = json.dumps([{"viu": v} for v in viu])
    ctx = f"{{ naTela: {json.dumps(na_tela)}, revelada: {json.dumps(revelada)} }}"
    return rodar(f"ui.resultadoAberto({json.dumps(r)}, {jogadores}, {ctx})")


def test_resultado_dos_outros_so_quando_eles_terminam_de_ver():
    outro = {"a": 1, "b": 2}
    assert not _aberto(outro, [True, True, False], revelada=True)  # 2 is still watching
    assert _aberto(outro, [True, True, True], revelada=True)
    assert not _aberto(outro, [False, True, True], revelada=False)  # my own match first
    assert _aberto({"a": 1, "b": None}, [True, True], revelada=True)  # a ghost sees nothing


def test_resultado_do_jogo_na_tela_abre_com_a_cena():
    meu = {"a": 0, "b": 1}
    assert _aberto(meu, [False, False], revelada=True, na_tela=True)
    assert not _aberto(meu, [True, True], revelada=False, na_tela=True)
