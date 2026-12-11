"""Cards to JPEG with a headless Chromium (Playwright, the `instagram` dependency group).

A card whose text leaks (past the card, out of its band, or wider than its box) is refused with
`CardVazou`, and with it the whole post: a broken card never reaches the queue.
"""

import tempfile
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from geral.instagram.cards import pagina

LARGURA, ALTURA = 1080, 1350
VAZA = """() => [...document.querySelectorAll('body *')].filter(e => {
  if (!e.getClientRects().length) return false;  // display: none, not drawn
  const r = e.getBoundingClientRect();
  const s = e.closest('.topo,.cena,.papel,.faixa,.rodape').getBoundingClientRect();
  return r.left < -1 || r.right > 1081 || r.top < s.top - 1 || r.bottom > s.bottom + 1
    || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline';
}).map(e => e.tagName + '.' + e.className + ': ' + e.textContent.trim().slice(0, 40))
  .concat([...document.querySelectorAll('.cena')]
    .filter(c => c.getBoundingClientRect().height < 480).map(() => 'cena espremida pelo título'))"""
# The display face must have loaded (fonts load when used; the body face is on every card).
FONTES = "[...document.fonts].some(f => f.family.includes('Big Shoulders') && f.status == 'loaded')"


class CardVazou(ValueError):
    def __init__(self, n: int, itens: list[str]) -> None:
        super().__init__(f"card {n}: texto vazando {itens}")
        self.n, self.itens = n, itens


class SemNavegador(RuntimeError):
    """Chromium is not installed (`playwright install chromium`)."""


def jpegs(cards: list[str], qualidade: int = 90) -> list[bytes]:
    saida = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except PlaywrightError as e:
            raise SemNavegador(str(e).splitlines()[0]) from e
        pagina_ = navegador.new_page(viewport={"width": LARGURA, "height": ALTURA})
        for n, card in enumerate(cards, 1):
            arquivo = Path(tmp) / f"{n:02d}.html"
            arquivo.write_text(pagina(card), encoding="utf-8")
            pagina_.goto(arquivo.as_uri(), wait_until="load")
            pagina_.evaluate("document.fonts.ready")
            if not pagina_.evaluate(FONTES):
                raise RuntimeError(f"card {n}: as fontes não carregaram")
            if vaza := pagina_.evaluate(VAZA):
                raise CardVazou(n, vaza)
            saida.append(pagina_.screenshot(type="jpeg", quality=qualidade))
        navegador.close()
    return saida
