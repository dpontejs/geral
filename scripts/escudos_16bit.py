"""Makes the 16-bit crests the games' team selection shows (static/geral/escudos-16bit/{slug}.png).

Run once by hand when a crest changes; the PNGs are committed and nothing is generated or fetched
at runtime or in tests. Each crest is shrunk in a headless browser's canvas to 30×30, with hard
alpha (no anti-aliasing) and at most 15 colours by median cut, then gets a 1 px light outline
(paper, #EFE4CC), SNES-sprite style, so dark crests (ABC, Vasco) still read on the black
scoreboard: 32×32 in all. Shown scaled up with `image-rendering: pixelated`.

Playwright is not a project dependency:
    uv run --with playwright python scripts/escudos_16bit.py
"""

import base64
import mimetypes
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

DESTINO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/escudos-16bit"
LADO, CORES = 32, 15
CONTORNO = (0xEF, 0xE4, 0xCC)  # the paper token: the outline that lifts dark crests off black
# The inputs: ESPN's logos (Team.logo) where current; ABC's from the club's own site and CSA's
# 2026 crest (navy, from the club, on Wikimedia Commons), both newer than ESPN's.
FONTES = {
    "abc": "https://www.abcfc.com.br/escudo.svg",
    "csa": "https://upload.wikimedia.org/wikipedia/commons/f/fa/Centro_Sportivo_Alagoano_logo.png",
    "flamengo": "https://a.espncdn.com/i/teamlogos/soccer/500/819.png",
    "nautico": "https://a.espncdn.com/i/teamlogos/soccer/500/7633.png",
    "palmeiras": "https://a.espncdn.com/i/teamlogos/soccer/500/2029.png",
    "vasco": "https://a.espncdn.com/i/teamlogos/soccer/500/3454.png",
}

PIXELAR = """async ({ src, lado, cores, contorno }) => {
  const img = new Image();
  img.src = src;
  await img.decode();
  const dentro = lado - 2; // room for the outline
  const tela = document.createElement("canvas");
  tela.width = tela.height = lado;
  const ctx = tela.getContext("2d", { willReadFrequently: true });
  ctx.imageSmoothingQuality = "high";
  const iw = img.naturalWidth || 512, ih = img.naturalHeight || 512;
  const k = dentro / Math.max(iw, ih);
  ctx.drawImage(img, (lado - iw * k) / 2, (lado - ih * k) / 2, iw * k, ih * k);
  const dados = ctx.getImageData(0, 0, lado, lado);
  const px = dados.data;
  const opaco = (i) => px[i + 3] >= 110;
  const pixels = [];
  for (let i = 0; i < px.length; i += 4) if (opaco(i)) pixels.push([px[i], px[i + 1], px[i + 2]]);
  // median cut: split the box with the widest channel at its median
  let caixas = [pixels];
  while (caixas.length < cores) {
    let melhor = -1, eixo = 0, largura = 0;
    caixas.forEach((c, n) => {
      if (c.length < 2) return;
      for (let e = 0; e < 3; e++) {
        let min = 255, max = 0;
        for (const p of c) { min = Math.min(min, p[e]); max = Math.max(max, p[e]); }
        if (max - min > largura) { largura = max - min; melhor = n; eixo = e; }
      }
    });
    if (melhor < 0) break;
    const c = caixas[melhor].sort((a, b) => a[eixo] - b[eixo]);
    caixas.splice(melhor, 1, c.slice(0, c.length >> 1), c.slice(c.length >> 1));
  }
  const media = (c, e) => Math.round(c.reduce((s, p) => s + p[e], 0) / c.length);
  const pal = caixas.map((c) => [0, 1, 2].map((e) => media(c, e)));
  const perto = (r, g, b) => pal.reduce((m, p) => {
    const d = (p[0] - r) ** 2 * 3 + (p[1] - g) ** 2 * 4 + (p[2] - b) ** 2 * 2;
    return d < m[1] ? [p, d] : m;
  }, [pal[0], Infinity])[0];
  const cheio = new Uint8Array(lado * lado);
  for (let i = 0; i < px.length; i += 4) {
    if (!opaco(i)) { px[i + 3] = 0; continue; } // hard edge: no half-transparent pixels
    const [r, g, b] = perto(px[i], px[i + 1], px[i + 2]);
    px[i] = r; px[i + 1] = g; px[i + 2] = b; px[i + 3] = 255;
    cheio[i / 4] = 1;
  }
  // 1 px outline: every empty pixel touching the crest (4-neighbourhood)
  for (let y = 0; y < lado; y++) for (let x = 0; x < lado; x++) {
    const n = y * lado + x;
    if (cheio[n]) continue;
    const vizinho = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => {
      const a = x + dx, b = y + dy;
      return a >= 0 && b >= 0 && a < lado && b < lado && cheio[b * lado + a];
    });
    if (vizinho) { px.set([...contorno, 255], n * 4); }
  }
  ctx.putImageData(dados, 0, 0);
  return tela.toDataURL("image/png");
}"""


def _data_url(url: str) -> str:
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        corpo = resposta.read()
        tipo = resposta.headers.get_content_type()
    if tipo in ("application/octet-stream", "text/plain"):
        tipo = mimetypes.guess_type(url)[0] or tipo
    return f"data:{tipo};base64,{base64.b64encode(corpo).decode()}"


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page()
        for slug, url in FONTES.items():
            feito = pagina.evaluate(
                PIXELAR,
                {"src": _data_url(url), "lado": LADO, "cores": CORES, "contorno": list(CONTORNO)},
            )
            (DESTINO / f"{slug}.png").write_bytes(base64.b64decode(feito.split(",", 1)[1]))
            print(slug, "ok")
        navegador.close()


if __name__ == "__main__":
    main()
