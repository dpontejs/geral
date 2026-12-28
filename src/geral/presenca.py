"""Registro de presença: em que jogos e peças visuais cada time da Geral está.

Cada `Item` responde "o time `slug` está aqui?" lendo direto o arquivo de dados do jogo. Um jogo
novo entra em `ITENS` (ou em `NAO_POR_TIME`); um time novo que falte em algum item faz
`tests/test_presenca.py` falhar com a lista. Roteiro: docs/novo-time.md.
"""

import re
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

PACOTE = Path(__file__).parent
DISPENSAS = PACOTE / "presenca.toml"

# Pastas de games/ que não têm os times da Geral, com o motivo.
NAO_POR_TIME = {
    "velha": "clubes genéricos da Série A e grandes históricos, não os da Geral",
    "altinha": "só o motor por enquanto; os itens por time entram com a cena",
    "linha": "carreiras de jogadores de qualquer clube, não os times da Geral",
    "botao": "só o motor por enquanto; os itens por time entram com a sala e as telas",
}


@dataclass(frozen=True)
class Item:
    nome: str
    jogos: tuple[str, ...]  # pastas em games/ (ou "newsletter") que dependem disto
    tem: Callable[[Path, str, str], bool]  # (raiz, slug, nome do time)
    detalhe: Callable[[Path, str], list[str]] | None = None  # o que a página lista


def _toml(raiz: Path, rel: str) -> dict:
    caminho = raiz / rel
    return tomllib.loads(caminho.read_text()) if caminho.exists() else {}


def _chaves_js(raiz: Path, rel: str, objeto: str) -> set[str]:
    """Chaves do primeiro nível de `const <objeto> = { ... }` num arquivo JS.

    shortcut: lê o JS por texto (chave `nome:` ou `"nome":` no nível 1 das chaves); trocar por
    arquivo de dados quando uniformes e estádios saírem do JS.
    """
    caminho = raiz / rel
    texto = caminho.read_text() if caminho.exists() else ""
    m = re.search(rf"const {objeto} = \{{", texto)
    if not m:
        return set()
    nivel1, profundidade = [], 1
    for c in texto[m.end() :]:
        if c == "{":
            profundidade += 1
        elif c == "}":
            profundidade -= 1
            if profundidade == 0:
                break
        elif profundidade == 1:
            nivel1.append(c)
    # Só o nível 1: valores aninhados somem; listas ficam, mas não têm `chave:` dentro.
    return set(re.findall(r'(?:^|[,\s])"?([\w-]+)"?\s*:', "".join(nivel1)))


def _arquivos(*modelos: str) -> Callable[[Path, str, str], bool]:
    return lambda raiz, slug, _: all((raiz / m.format(slug=slug)).exists() for m in modelos)


def _no_js(rel: str, *objetos: str) -> Callable[[Path, str, str], bool]:
    return lambda raiz, slug, _: all(slug in _chaves_js(raiz, rel, o) for o in objetos)


def _lendas(raiz: Path, slug: str) -> list[str]:
    lendas = _toml(raiz, "games/figurinha/lendas.toml").get("lenda", [])
    return [lenda["nome"] for lenda in lendas if lenda.get("clube") == slug]


def _idolos(raiz: Path, slug: str) -> list[str]:
    """Os nomes vêm do comentário de cada linha (`"Q..." = 90  # Bita`): o TOML só tem os ids."""
    caminho = raiz / "games/setea0/idolos.toml"
    if not caminho.exists():
        return []
    nomes, dentro = [], False
    for linha in caminho.read_text().splitlines():
        if linha.startswith("["):
            dentro = linha.strip().strip("[]").strip('"') == slug
        elif dentro and "#" in linha and "=" in linha:
            nomes.append(linha.split("#", 1)[1].strip())
    return nomes


def _palavra(raiz: Path, _: str, nome: str) -> bool:
    palavras = _toml(raiz, "games/prancheta/palavras.toml").get("palavra", [])
    return any(p.get("tipo") == "clube" and p.get("texto") == nome for p in palavras)


BONECO = "static/geral/boneco-3d.js"
VISUAL = "static/geral/visual-jogador.js"
ITENS: tuple[Item, ...] = (
    Item(
        "Marca",
        ("newsletter",),
        _arquivos(*(f"static/{{slug}}/{f}.png" for f in ("icon-512", "logo-email", "og-image"))),
    ),
    Item(
        "Escudo 16-bit", ("mano", "garrincha"), _arquivos("static/geral/escudos-16bit/{slug}.png")
    ),
    Item(
        "Uniforme 3D",
        ("mano", "garrincha", "figurinha", "leilao"),
        _no_js(BONECO, "KIT_COR", "UNIFORMES", "GOLEIROS"),
    ),
    Item("Estádio", ("mano", "garrincha"), _no_js(VISUAL, "ESTADIO_DO_TIME")),
    Item("Cores da torcida", ("mano", "garrincha"), _no_js(VISUAL, "CORES_TIME")),
    Item("Craque do dia", ("craques",), _arquivos("games/craques/{slug}.toml")),
    Item(
        "Figurinha: força",
        ("figurinha", "leilao"),
        lambda raiz, slug, _: slug in _toml(raiz, "games/figurinha/clubes.toml").get("base", {}),
    ),
    Item(
        "Figurinha: lendas",
        ("figurinha", "leilao"),
        lambda raiz, slug, _: bool(_lendas(raiz, slug)),
        _lendas,
    ),
    Item(
        "7a0: edição",
        ("setea0",),
        # `publicado` is the owner's switch on approval (docs/novo-time.md), like `listed`
        lambda raiz, slug, _: slug in _toml(raiz, "games/setea0/chaves.toml").get("edicao", {}),
    ),
    Item("7a0: elenco", ("setea0",), _arquivos("games/setea0/elencos/{slug}.toml")),
    Item(
        "7a0: ídolos",
        ("setea0",),
        lambda raiz, slug, _: slug in _toml(raiz, "games/setea0/idolos.toml"),
        _idolos,
    ),
    Item(
        "Carreira: clube",
        ("carreira",),
        lambda raiz, slug, _: any(
            c.get("time") == slug for c in _toml(raiz, "games/carreira/mundo.toml").get("clube", [])
        ),
    ),
    Item("Prancheta: palavra", ("prancheta",), _palavra),
)


def carregar_dispensas(path: Path = DISPENSAS) -> dict[tuple[str, str], str]:
    """(slug, nome do item) -> motivo. Item desconhecido ou motivo vazio é erro."""
    nomes = {i.nome for i in ITENS}
    dispensas = {}
    for item, times in (
        (tomllib.loads(path.read_text()) if path.exists() else {}).get("dispensa", {}).items()
    ):
        if item not in nomes:
            raise ValueError(f"presenca.toml: item {item!r} não existe; itens: {sorted(nomes)}")
        for slug, motivo in times.items():
            if not str(motivo).strip():
                raise ValueError(f"presenca.toml: dispensa de {slug} em {item!r} sem motivo")
            dispensas[slug, item] = motivo
    return dispensas


def _nomes(nomes: dict[str, str] | None) -> dict[str, str]:
    if nomes is not None:
        return nomes
    from geral.teams import load_teams

    return {slug: t.name for slug, t in load_teams().items()}


def estado(
    slug: str,
    raiz: Path = PACOTE,
    nomes: dict[str, str] | None = None,
    dispensas: Path = DISPENSAS,
) -> list[tuple[Item, str, list[str]]]:
    """Cada item com "ok", "falta" ou "dispensado: <motivo>" e o detalhe (lendas, ídolos)."""
    nome = _nomes(nomes).get(slug, slug)
    dispensado = carregar_dispensas(dispensas)
    linhas = []
    for item in ITENS:
        if item.tem(raiz, slug, nome):
            situacao = "ok"
        elif (slug, item.nome) in dispensado:
            situacao = f"dispensado: {dispensado[slug, item.nome]}"
        else:
            situacao = "falta"
        linhas.append((item, situacao, item.detalhe(raiz, slug) if item.detalhe else []))
    return linhas


def faltas(
    slugs: Iterable[str] | None = None,
    raiz: Path = PACOTE,
    nomes: dict[str, str] | None = None,
    dispensas: Path = DISPENSAS,
) -> list[tuple[str, str]]:
    """(slug, nome do item) de cada time ausente de um item e não dispensado."""
    nomes = _nomes(nomes)
    return [
        (slug, item.nome)
        for slug in (nomes if slugs is None else slugs)
        for item, situacao, _ in estado(slug, raiz, nomes, dispensas)
        if situacao == "falta"
    ]
