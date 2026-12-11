"""Registro de presença: cada time da Geral em cada jogo, ou dispensado com motivo."""

from pathlib import Path

import pytest

from geral import presenca
from geral.presenca import ITENS, NAO_POR_TIME, PACOTE, carregar_dispensas, estado, faltas

NOMES = {"timeteste": "Time Teste"}


def arvore(raiz: Path, slug: str = "timeteste", sem: str = "") -> Path:
    """Uma árvore mínima com `slug` em tudo; `sem` tira um arquivo ou trecho (nome do item)."""
    static = raiz / "static"
    g = raiz / "games"
    arquivos = {
        f"static/{slug}/icon-512.png": "",
        f"static/{slug}/logo-email.png": "",
        f"static/{slug}/og-image.png": "",
        f"static/geral/escudos-16bit/{slug}.png": "",
        "static/geral/boneco-3d.js": (
            f'const KIT_COR = {{ flamengo: "#B3121B", "{slug}": "#000000" }};\n'
            f"const UNIFORMES = {{\n  {slug}: {{\n    casa: {{ calcao: BRANCO }},\n  }},\n}};\n"
            f'const GOLEIROS = {{\n  "{slug}": {{ base: "#1E1E1E" }},\n}};\n'
        ),
        "static/geral/visual-jogador.js": (
            f'export const ESTADIO_DO_TIME = {{ flamengo: "maracana", "{slug}": "aflitos" }};\n'
            f'export const CORES_TIME = {{\n  {slug}: ["#C60000", "#F2F2EE"],\n}};\n'
        ),
        f"games/craques/{slug}.toml": "",
        "games/figurinha/clubes.toml": f'[base]\n"{slug}" = 50\n',
        "games/figurinha/lendas.toml": f'[[lenda]]\nid = "Q1"\nclube = "{slug}"\nnome = "Bita"\n',
        "games/setea0/chaves.toml": f'[edicao."{slug}"]\nnome = "T"\npublicado = true\n',
        f"games/setea0/elencos/{slug}.toml": "",
        "games/setea0/idolos.toml": f'["{slug}"]\n"Q1" = 90  # Kuki\n',
        "games/carreira/mundo.toml": f'[[clube]]\nid = "x"\ntime = "{slug}"\n',
        "games/prancheta/palavras.toml": f'[[palavra]]\ntexto = "{NOMES.get(slug, slug)}"\n'
        'tipo = "clube"\n',
    }
    for nome, texto in arquivos.items():
        caminho = raiz / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto)
    if sem == "Prancheta: palavra":
        (g / "prancheta/palavras.toml").write_text("")
    if sem == "Uniforme 3D":
        js = static / "geral/boneco-3d.js"
        js.write_text(js.read_text().replace(f"  {slug}: {{\n    casa", "  outro: {\n    casa"))
    return raiz


def test_item_completo_some_das_faltas(tmp_path) -> None:
    raiz = arvore(tmp_path)
    assert faltas(["timeteste"], raiz=raiz, nomes=NOMES) == []


def test_falta_aparece_com_nome(tmp_path) -> None:
    raiz = arvore(tmp_path, sem="Prancheta: palavra")
    assert faltas(["timeteste"], raiz=raiz, nomes=NOMES) == [("timeteste", "Prancheta: palavra")]


def test_chave_aninhada_no_js_nao_conta(tmp_path) -> None:
    """`casa:` dentro do uniforme de outro clube não é o clube `casa`."""
    raiz = arvore(tmp_path, sem="Uniforme 3D")
    assert ("timeteste", "Uniforme 3D") in faltas(["timeteste"], raiz=raiz, nomes=NOMES)


def test_slug_com_hifen_no_js(tmp_path) -> None:
    raiz = arvore(tmp_path, slug="america-rn")
    assert faltas(["america-rn"], raiz=raiz, nomes={"america-rn": "america-rn"}) == []


def test_detalhe_lista_lendas_e_idolos(tmp_path) -> None:
    raiz = arvore(tmp_path)
    detalhes = {i.nome: d for i, _, d in estado("timeteste", raiz=raiz, nomes=NOMES)}
    assert detalhes["Figurinha: lendas"] == ["Bita"]
    assert detalhes["7a0: ídolos"] == ["Kuki"]


def test_dispensa_tira_da_falta_e_marca_dispensado(tmp_path) -> None:
    raiz = arvore(tmp_path, sem="Prancheta: palavra")
    dispensas = tmp_path / "presenca.toml"
    dispensas.write_text('[dispensa."Prancheta: palavra"]\ntimeteste = "nome pouco conhecido"\n')

    assert faltas(["timeteste"], raiz=raiz, nomes=NOMES, dispensas=dispensas) == []
    situacao = {i.nome: s for i, s, _ in estado("timeteste", raiz, NOMES, dispensas)}
    assert situacao["Prancheta: palavra"] == "dispensado: nome pouco conhecido"


def test_dispensa_sem_motivo_falha(tmp_path) -> None:
    dispensas = tmp_path / "presenca.toml"
    dispensas.write_text('[dispensa."Prancheta: palavra"]\ntimeteste = " "\n')
    with pytest.raises(ValueError, match="motivo"):
        carregar_dispensas(dispensas)


def test_dispensa_de_item_inexistente_falha(tmp_path) -> None:
    dispensas = tmp_path / "presenca.toml"
    dispensas.write_text('[dispensa."Pranxeta"]\ntimeteste = "x"\n')
    with pytest.raises(ValueError, match="Pranxeta"):
        carregar_dispensas(dispensas)


def test_todo_jogo_registrado() -> None:
    pastas = {
        p.name for p in (PACOTE / "games").iterdir() if p.is_dir() and p.name != "__pycache__"
    }
    registrados = {j for i in ITENS for j in i.jogos} | NAO_POR_TIME.keys()
    assert pastas <= registrados, f"jogo sem registro em presenca.py: {pastas - registrados}"


def test_todo_time_em_todo_item() -> None:
    falta = faltas()
    assert falta == [], "falta o time no item (preencher ou dispensar em presenca.toml):\n" + (
        "\n".join(f"  {slug}: {item}" for slug, item in falta)
    )


def test_dispensas_do_repositorio_carregam() -> None:
    carregar_dispensas(presenca.DISPENSAS)


def test_nomes_dos_idolos_sem_marcacao_da_wikipedia() -> None:
    """The page lists the idols by their idolos.toml comment: no {{...}} or <br> from infoboxes."""
    nomes = [n for slug in presenca._nomes(None) for n in presenca._idolos(PACOTE, slug)]
    assert [n for n in nomes if "{{" in n or "<" in n] == []
