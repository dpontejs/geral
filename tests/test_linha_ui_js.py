"""The Linha de Passe's screen helpers (linha-ui.js), run with node like the other page modules."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from geral.games.linha import dados, elos

MODULO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/linha-ui.js"
ZICO = {"id": "zico", "estilos": ["cobrador", "maestro"]}
CATALOGO = [
    ZICO,
    {"id": "pet", "estilos": ["cobrador"]},
    {"id": "romario", "estilos": ["matador"]},
    {"id": "dudu", "estilos": ["driblador"]},
    {"id": "galvao", "estilos": ["paredao"]},
]


def rodar(expressao: str, **valores):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = (
        f"import * as ui from {json.dumps(MODULO.as_uri())};import fs from 'node:fs';"
        "const v = JSON.parse(fs.readFileSync(0, 'utf8'));"
        f"console.log(JSON.stringify({expressao}));"
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=json.dumps(valores),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_busca_na_mesma_ordem_do_servidor():
    linhas = [[i, j.nome, *j.anos] for i, j in dados.carregar().jogadores.items()]
    buscas = ["romário", "ROMARIO", "messi", "juninho", "ze ro", "  joao   p", "ß", "ø", "ć", "o'"]
    buscas += ["petkovic", "a", "de", "júnior baiano", "(", "zzzz", " "]
    achados = rodar(
        "((l) => v.buscas.map((b) => ui.buscar(l, b).map((j) => j.id)))(ui.indice(v.linhas))",
        linhas=linhas,
        buscas=buscas,
    )
    assert dict(zip(buscas, achados, strict=True)) == {b: elos.buscar(b) for b in buscas}


def test_normaliza_todos_os_nomes_como_o_servidor():
    nomes = [j.nome for j in dados.carregar().jogadores.values()]
    assert rodar("v.nomes.map(ui.normalizar)", nomes=nomes) == [elos.normalize(n) for n in nomes]


@pytest.mark.parametrize(
    ("custo", "fala"),
    [(5, " Menos 5 segundos."), (1, " Menos 1 segundo."), (2.3, " Menos 2,3 segundos."), (0, "")],
)
def test_recusa_mostra_so_o_que_o_relogio_perdeu(custo, fala):
    recusa = {"motivo": "sem_elo", "jogador": {"nome": "Kuki"}, "clube": None, "custo": custo}
    texto = rodar('ui.textoRecusa(v.r, { nome: "Figo" }, "Bia")', r=recusa)
    assert texto == f"Nos nossos dados, Kuki não esteve com Figo.{fala}"


def test_fila_nao_repete_o_jogador_de_quem_pulou_a_vez():
    def passo(nome, como, **k):
        return {"jogador": {"nome": nome}, "como": como, "clube": None, "ano": None} | k

    linha = [
        passo("Figo", "comeco"),
        passo("Mica (Dalmir)", "passe", clube="Benfica", ano=2001),
        passo("Mica (Dalmir)", "maestro"),
        passo("Deco", "driblador"),
        passo("Kuki", "var", clube="Porto"),
    ]
    assert rodar("ui.nos(v.linha)", linha=linha) == [
        {"nome": "Figo", "elo": "Começo"},
        {"nome": "Mica", "elo": "Benfica · 2001"},
        {"nome": "Deco", "elo": "Drible"},
        {"nome": "Kuki", "elo": "Porto · VAR"},
    ]


def test_trio_um_de_cada_estilo():
    toques = (
        "((m) => v.toques.reduce((t, id) => ui.tocar(t, v.c.find((i) => i.id === id), m), []))"
        "(new Set(v.minha))"
    )

    def trio(*ids, minha=("zico",)):
        feito = rodar(toques, toques=ids, c=CATALOGO, minha=list(minha))
        return [(i["id"], i["estilo"]) for i in feito]

    assert trio("zico", "romario") == [("zico", "cobrador"), ("romario", "matador")]
    assert trio("pet", "zico") == [("pet", "cobrador"), ("zico", "maestro")]  # his free style
    assert trio("pet", "zico", minha=()) == [("zico", "cobrador")]  # borrowed: only the first
    assert trio("pet", "pet") == []
    cheio = trio("pet", "romario", "dudu", "galvao")
    assert [i for i, _ in cheio] == ["romario", "dudu", "galvao"]
    troca = rodar(
        'ui.escalar([{ id: "zico", estilo: "maestro" }, { id: "pet", estilo: "cobrador" }],'
        ' "zico", "cobrador")'
    )
    assert troca == [{"id": "zico", "estilo": "cobrador"}]


def test_ultimo_trio_so_volta_se_ainda_vale():
    trio = [{"id": "zico", "estilo": "maestro"}, {"id": "romario", "estilo": "matador"}]
    trio.append({"id": "dudu", "estilo": "driblador"})
    semana = ["romario", "dudu", "zico"]

    def volta(guardado, minha):
        return rodar(
            "ui.trioValido(v.g, v.c, v.s, new Set(v.m))",
            g=guardado,
            c=CATALOGO,
            s=semana,
            m=minha,
        )

    assert volta(trio, ["zico"]) == trio
    assert volta(trio, []) == []  # borrowed, Zico has only his first style
    assert volta([*trio[:2], {"id": "galvao", "estilo": "paredao"}], ["zico"]) == []
    assert volta([trio[1]] * 3, []) == volta(None, []) == volta([None] * 3, []) == []
