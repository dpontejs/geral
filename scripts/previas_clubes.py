"""The link preview of each club's page (1200×630): its idols, its historical kits and the address.

Usage: uv run --with playwright python scripts/previas_clubes.py [slug]
(needs `playwright install chromium`). Writes static/<slug>/previa.jpg.
"""

import sys
import tempfile
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

from geral.games import idolos, uniformes
from geral.teams import load_teams
from geral.web.palette import club_palette

PACOTE = Path(__file__).resolve().parents[1] / "src/geral"
GERAL = (PACOTE / "static/geral").as_uri()
FONTES = (PACOTE / "instagram/fonts").as_uri()
CSS = """
@font-face{font-family:D;src:url("%s/BigShouldersDisplay.ttf");font-weight:100 900}
*{box-sizing:border-box;margin:0}body{width:1200px;height:630px;overflow:hidden;display:flex;
flex-direction:column;color:#fff;font:900 104px/.95 D;text-transform:uppercase}
h1{font-size:96px;padding:30px 0 0;text-align:center;white-space:nowrap;
text-shadow:4px 4px 0 var(--t)}
.i{display:flex;justify-content:center;margin-top:auto}.i img{width:246px;margin:0 -6px}
.c{background:#EFE4CC;display:flex;justify-content:center;gap:10px;padding:8px 0 2px}
.c img{height:112px}.p{background:#FFC21A;color:#14231A;font-size:66px;line-height:1;
text-align:center;padding:12px 0 14px;text-transform:none}
"""


def cartao(time) -> str:
    cor = club_palette(time)
    deles = [i for i in idolos.CATALOGO if i["clube"] == time.slug and not i.get("fora")]
    lenda, *outros = deles
    fila = [*outros[:2], lenda, *outros[2:]]
    camisas = [c for c in uniformes.CATALOGO if c["clube"] == time.slug][:8]
    listras = f"repeating-linear-gradient(90deg,{cor.pitch} 0 120px,{cor.pitch_2} 120px 240px)"
    return (
        f"<!doctype html><meta charset=utf-8><style>{CSS % FONTES}"
        f"body{{--t:{cor.turf};background:{listras}}}</style>"
        f"<h1>Tudo do {escape(time.name)} num lugar só</h1><div class=i>"
        + "".join(f'<img src="{GERAL}/idolos/{i["id"]}.webp">' for i in fila)
        + "</div><div class=c>"
        + "".join(f'<img src="{GERAL}/uniformes/{c["id"]}.webp">' for c in camisas)
        + f"</div><div class=p>jogageral.com.br/t/{time.slug}</div>"
    )


def main(so: str = "") -> None:
    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(viewport={"width": 1200, "height": 630})
        for time in load_teams().values():
            if not time.listed or so not in ("", time.slug):
                continue
            arquivo = Path(tmp) / f"{time.slug}.html"
            arquivo.write_text(cartao(time), encoding="utf-8")
            pagina.goto(arquivo.as_uri())
            pagina.evaluate("document.fonts.ready")
            altura, largura = pagina.evaluate(
                "[document.body.scrollHeight, document.body.scrollWidth]"
            )
            assert altura <= 630 and largura <= 1200, f"{time.slug}: {largura}x{altura}"
            destino = PACOTE / "static" / time.slug / "previa.jpg"
            pagina.screenshot(path=destino, type="jpeg", quality=86)
            print(destino, destino.stat().st_size)
        navegador.close()


if __name__ == "__main__":
    main(*sys.argv[1:2])
