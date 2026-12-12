"""The games' 16-bit crests: traced from the real crest, then redrawn by hand to be faithful.

1. Silhouette: the real crest's alpha, decided cell by cell by majority (no averaging).
2. Colours: each real pixel snapped to a short per-club palette; each cell takes the colour
   most of its pixels have (flat colours, no in-between tones).
3. Cleaning by hand: the trace is saved as a text map (scripts/escudos-pixel/<slug>.txt, one
   character per pixel, keys from `PALETAS`, "." empty) and edited there; the map is the source.
A 1-px paper outline goes around the drawing so dark crests read on black.
Redrawing (December 2026): geometry measured on the real crest, real letters kept wherever they
fit (at least 4 px a letter), text that cannot fit becomes evenly spaced dots, a shade per colour.

Trace (overwrites those maps): `uv run --with pillow python scripts/escudos_pixel.py --tracar <dir>`
with the real crests as `<slug>.png` (from `FONTES`); only the clubs in `<dir>` are traced.
Render the maps (to src/geral/static/geral/escudos-16bit/<slug>.png): the same command without
`--tracar <dir>`.
"""

import sys
from collections import Counter
from pathlib import Path

from PIL import Image

LADO = 48  # the PNG; the drawing is LADO - 2, inside the paper outline
N = LADO - 2
SUB = 12  # real pixels per cell side, after fitting
PAPEL = (0xEF, 0xE4, 0xCC)
MAPAS = Path(__file__).resolve().parent / "escudos-pixel"
DESTINO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/escudos-16bit"

FONTES = {  # where each real crest came from
    "abc": "https://upload.wikimedia.org/wikipedia/commons/e/e8/ABC_FC_%28E%29_-_RN.svg (500px)",
    "csa": "https://upload.wikimedia.org/wikipedia/commons/f/fa/Centro_Sportivo_Alagoano_logo.png",
    "flamengo": "https://a.espncdn.com/i/teamlogos/soccer/500/819.png",
    "nautico": "https://a.espncdn.com/i/teamlogos/soccer/500/7633.png",
    "bahia": "https://a.espncdn.com/i/teamlogos/soccer/500/9967.png",
    "palmeiras": "https://a.espncdn.com/i/teamlogos/soccer/500/2029.png",
    "vasco": "https://a.espncdn.com/i/teamlogos/soccer/500/3454.png",
}

PALETAS = {  # capitals are a colour's shade, for a little volume (light from the top left)
    "abc": {"k": (17, 17, 17), "w": (255, 255, 255), "y": (250, 196, 0)},
    "csa": {"n": (20, 36, 96), "w": (255, 255, 255), "y": (205, 150, 70)},
    "flamengo": {"k": (17, 17, 17), "r": (200, 30, 40), "R": (150, 18, 28), "w": (255, 255, 255)},
    "nautico": {"r": (215, 25, 35), "R": (160, 14, 24), "w": (255, 255, 255)},
    "palmeiras": {
        "g": (0, 110, 60),
        "w": (255, 255, 255),
        "l": (150, 200, 170),
        "c": (206, 228, 214),
    },
    "vasco": {
        "k": (17, 17, 17),
        "w": (255, 255, 255),
        "r": (210, 30, 40),
        "y": (230, 150, 40),
        "Y": (170, 100, 30),
    },
    "bahia": {
        "b": (0, 48, 128),
        "B": (0, 32, 90),
        "w": (255, 255, 255),
        "r": (210, 16, 10),
        "y": (245, 195, 0),
    },
}


def perto(cor: tuple[int, ...], paleta: dict[str, tuple[int, int, int]]) -> str:
    return min(paleta, key=lambda k: sum((a - b) ** 2 for a, b in zip(cor, paleta[k], strict=True)))


def tracar(fonte: Image.Image, paleta: dict) -> list[list[str]]:
    img = fonte.convert("RGBA")
    img = img.crop(img.getbbox())
    escala = N * SUB / max(img.size)
    w, h = round(img.width * escala), round(img.height * escala)
    img = img.resize((w, h), Image.LANCZOS)
    tela = Image.new("RGBA", (N * SUB, N * SUB), (0, 0, 0, 0))
    tela.paste(img, ((N * SUB - w) // 2, (N * SUB - h) // 2))
    px = tela.load()
    grade = []
    for cy in range(N):
        linha = []
        for cx in range(N):
            cores: Counter[str] = Counter()
            for y in range(cy * SUB, (cy + 1) * SUB):
                for x in range(cx * SUB, (cx + 1) * SUB):
                    r, g, b, a = px[x, y]
                    if a >= 128:
                        cores[perto((r, g, b), paleta)] += 1
            cheio = cores.total() * 2 > SUB * SUB
            linha.append(cores.most_common(1)[0][0] if cheio else ".")
        grade.append(linha)
    return grade


def desenhar(slug: str, grade: list[list[str]]) -> Image.Image:
    paleta = PALETAS[slug]
    assert len(grade) == N and all(len(linha) == N for linha in grade), slug
    img = Image.new("RGBA", (LADO, LADO), (0, 0, 0, 0))
    px = img.load()
    for y, linha in enumerate(grade):
        for x, k in enumerate(linha):
            if k != ".":
                px[x + 1, y + 1] = (*paleta[k], 255)
    cheios = {(x, y) for x in range(LADO) for y in range(LADO) if px[x, y][3]}
    for x, y in cheios:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                v = (x + dx, y + dy)
                if v not in cheios and 0 <= v[0] < LADO and 0 <= v[1] < LADO:
                    px[v] = (*PAPEL, 255)
    return img


def main(args: list[str]) -> None:
    MAPAS.mkdir(exist_ok=True)
    DESTINO.mkdir(parents=True, exist_ok=True)
    for slug in PALETAS:
        mapa = MAPAS / f"{slug}.txt"
        # only the crests in the folder: the others' maps were cleaned by hand
        if args[:1] == ["--tracar"] and (Path(args[1]) / f"{slug}.png").exists():
            grade = tracar(Image.open(Path(args[1]) / f"{slug}.png"), PALETAS[slug])
            mapa.write_text("".join("".join(linha) + "\n" for linha in grade))
        grade = [list(linha) for linha in mapa.read_text().splitlines()]
        desenhar(slug, grade).save(DESTINO / f"{slug}.png", optimize=True)


if __name__ == "__main__":
    main(sys.argv[1:])
