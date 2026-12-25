"""The Christmas pictures, from the 3D doll: the idols in Santa hats and the kits under the tree.

Usage: uv run --group instagram python scripts/fotos_natal.py [pasta da arte]
(needs `playwright install chromium`). Writes in static/geral/natal, for each club,
`<clube>-idolos.jpg` and `<clube>-camisas.jpg` (the special edition, web/natal.py) and, with the
folder, `feliz-natal.png` there: the Geral's card for Instagram and WhatsApp, a legend per club.
"""

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from fotos_uniformes import PACOTE, Servidor
from playwright.sync_api import sync_playwright

from geral.web.natal import CAMISAS, idolos_do_clube

DESTINO = PACOTE / "static/geral/natal"
# the club's colour, a little lighter than its `accent` where that would go black in the dark
GORRO = {
    "flamengo": "#C8141F", "vasco": "#232323", "palmeiras": "#0A7A42", "bahia": "#0F62C4",
    "nautico": "#D01020", "csa": "#2A62BE", "abc": "#232323",
}  # fmt: skip
PAGINA = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")


def main(pasta_da_arte: str = "") -> None:
    servidor = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Servidor, directory=str(PACOTE))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_port}"
    fonte = next((PACOTE / "instagram/fonts").glob("BigShouldersDisplay*")).name
    DESTINO.mkdir(exist_ok=True)

    def ficha(i: dict) -> dict:
        kit = i["camisa"] if "-" in i["camisa"] else f"{i['clube']}-{i['camisa']}"
        return {"id": i["id"], "kit": kit, "cor": GORRO[i["clube"]]}

    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        pagina = navegador.new_page(viewport={"width": 1200, "height": 1400})
        pagina.on("pageerror", lambda e: print("erro na página:", e))
        html = PAGINA.replace("FONTE", fonte)
        pagina.route(f"{base}/", lambda r: r.fulfill(body=html, content_type="text/html"))
        pagina.goto(f"{base}/")
        pagina.wait_for_function("document.title === 'pronto'")
        quadro = pagina.locator("#q")
        for clube, camisas in CAMISAS.items():
            gente = [ficha(i) for i in idolos_do_clube(clube)]
            pagina.evaluate("([g, cor]) => idolos(g, cor)", [gente, GORRO[clube]])
            quadro.screenshot(path=DESTINO / f"{clube}-idolos.jpg", type="jpeg", quality=84)
            pagina.evaluate("([ids, cor]) => camisas(ids, cor)", [camisas, GORRO[clube]])
            quadro.screenshot(path=DESTINO / f"{clube}-camisas.jpg", type="jpeg", quality=84)
        if pasta_da_arte:
            # the legend of each club; alphabetical, so that no club is the favourite
            lendas = [idolos_do_clube(c)[2] for c in sorted(CAMISAS)]
            pagina.evaluate("(g) => arte(g)", [ficha(i) for i in lendas])
            Path(pasta_da_arte).mkdir(parents=True, exist_ok=True)
            quadro.screenshot(path=Path(pasta_da_arte) / "feliz-natal.png")
        navegador.close()
    print(json.dumps(sorted(f.name for f in DESTINO.iterdir())))


if __name__ == "__main__":
    main(*sys.argv[1:2])
