"""The HTML of the Instagram cards (1080×1350) and the text rules every card and caption follows.

Builders take plain text for titles and escape it; `*_html` arguments are markup built here.
"""

import re
from html import escape
from pathlib import Path

import geral

HERE = Path(__file__).parent
CSS = (HERE / "cards.css").as_uri()
LOGO = (Path(geral.__file__).parent / "static" / "geral" / "logo-email.png").as_uri()
SITE = "geral.diegoponte.dev"
# No dash and no emoji, in cards and captions: the Geral's voice (the profile's bio has neither).
PROIBIDO = re.compile(r"[—–\U0001F000-\U0001FAFF☀-➿]")


def checar_texto(*textos: str) -> None:
    for texto in textos:
        if achado := PROIBIDO.findall(texto):
            raise ValueError(f"travessão ou emoji {achado} em: {texto[:60]!r}")


def pagina(corpo_html: str) -> str:
    """A whole card page (the render loads it from a file, so the CSS and fonts are files too)."""
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        f'<link rel="stylesheet" href="{CSS}"></head><body>{corpo_html}</body></html>'
    )


LONGO = 26  # characters: a cover title past this gets the smaller size (4 lines ate the scene)


def capa(titulo: str, cena_html: str, assunto: str, foto: bool = False) -> str:
    cena = "cena foto" if foto else "cena"
    topo = "topo longo" if len(titulo) > LONGO else "topo"
    return (
        f'<div class="{topo}"><h1>{escape(titulo)}</h1></div>'
        f'<div class="{cena}">{cena_html}</div><div class="faixa">{escape(assunto)}</div>'
    )


def miolo(titulo: str, corpo_html: str, rodape: str = "@jogageral.br") -> str:
    return (
        f'<div class="topo"><h2>{escape(titulo)}</h2></div>'
        f'<div class="papel">{corpo_html}</div><div class="rodape">{escape(rodape)}</div>'
    )


def fim(chamada: str, apoio: str) -> str:
    return (
        f'<div class="papel fim"><img src="{LOGO}" alt="Geral"><h1>{escape(chamada)}</h1>'
        f'<p>{escape(apoio)}</p><div class="url">{SITE}</div></div>'
        '<div class="faixa" style="text-align:center">Link na bio</div>'
    )


def linhas(itens: list[tuple[str, str, str]]) -> str:
    """Ruled rows: (small tag on the left, the big text, a note on the right)."""
    corpo = "".join(
        f'<div class="l"><i>{escape(a)}</i><b>{escape(b)}</b><span>{escape(c)}</span></div>'
        for a, b, c in itens
    )
    return f'<div class="linhas">{corpo}</div>'


def placar(*linhas_: str, nome: bool = False) -> str:
    """The lamp board, centred; `nome`: one big word (an answer)."""
    classe = "placar meio nome" if nome else "placar meio"
    return f'<div class="{classe}">{"<br>".join(escape(x) for x in linhas_)}</div>'


def p(texto: str) -> str:
    return f"<p>{escape(texto)}</p>"
