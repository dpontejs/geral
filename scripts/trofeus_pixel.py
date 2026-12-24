"""The trophy room's 16-bit pieces, one per game: src/geral/static/geral/trofeus/<jogo>.png.

Drawn by code (spans per row, lit from the left), shown at a whole multiple with
`image-rendering: pixelated`. Render: `uv run --with pillow python scripts/trofeus_pixel.py`.
"""

import math
from pathlib import Path

from PIL import Image

L, A = 32, 34
DESTINO = Path(__file__).resolve().parents[1] / "src/geral/static/geral/trofeus"
OURO = ["#FFF0B8", "#FFD95A", "#E3B23C", "#C08A1E", "#8A5E10"]  # light to shade
VERDE = ["#5BB578", "#2F8F4E", "#1F7A3D", "#17602F", "#0F4522"]
PRETO = ["#4A4A44", "#2E2E2A", "#1F1F1C", "#141412", "#0B0B0A"]
PAPEL, SOMBRA_PAPEL, TINTA = "#F7EFDC", "#D8C9A4", "#14231A"

Mapa = dict[tuple[int, int], str]


def faixa(m: Mapa, y: int, x0: int, x1: int, tons: list[str]) -> None:
    """One row of a round thing, from x0 to x1: a glint near the left, the shade on the right."""
    for x in range(x0, x1 + 1):
        t = (x - x0 + 0.5) / (x1 - x0 + 1)
        tom = 1 if t < 0.14 else 0 if t < 0.28 else 1 if t < 0.42 else 2 if t < 0.68 else 3
        m[x, y] = tons[4 if t > 0.88 else tom]


def centrada(m: Mapa, y: int, meia: int, tons: list[str]) -> None:
    faixa(m, y, 16 - meia, 15 + meia, tons)


def desenho(m: Mapa, x0: int, y0: int, linhas: str, cores: dict[str, str]) -> None:
    for y, linha in enumerate(linhas.split()):
        for x, c in enumerate(linha):
            if c != ".":
                m[x0 + x, y0 + y] = cores[c]


def pedestal(m: Mapa, meia: int) -> None:
    """The black base with its little gold plate, the same under every piece."""
    centrada(m, 27, meia - 1, PRETO)
    for y in range(28, 34):
        centrada(m, y, meia, PRETO)
    for y in (30, 31):
        faixa(m, y, 12, 19, OURO)


def mano() -> Mapa:
    """The cup, with the goalkeeper's glove on it."""
    m: Mapa = {}
    for y in range(4, 14):  # handles, behind the bowl
        angulo = math.asin((y - 8.5) / 5.5)
        fora = round(9 + 5 * math.cos(angulo))
        for x in range(fora - 1, fora + 1):
            m[15 + x, y] = OURO[3]
            m[16 - x, y] = OURO[1]
    for x in (9, 10, 11):  # where they meet it
        for y in (4, 13):
            m[15 + x, y] = OURO[3]
            m[16 - x, y] = OURO[1]
    for y, meia in enumerate([10, 10, 9, 9, 9, 9, 9, 9, 9, 8, 8, 7, 6, 4], start=1):
        centrada(m, y, meia, OURO)
    for x in range(7, 25):
        m[x, 3] = OURO[4]  # under the rim
    for y, meia in enumerate([2, 1, 1, 2, 3, 2, 1, 2, 3, 5, 6, 6], start=15):
        centrada(m, y, meia, OURO)
    desenho(
        m,
        11,
        4,
        "..gPPgPPg. .gPPgPPgPP .gPPgPPgPP gPPgPPgPPP gPPPPPPPPS gPPPPPPPS. .gPPPPPS.. ..KKKKK...",
        {"g": OURO[4], "P": PAPEL, "S": SOMBRA_PAPEL, "K": TINTA},
    )
    pedestal(m, 8)
    return m


def garrincha() -> Mapa:
    """The bent legs, both to the same side, and the ball waiting."""
    m: Mapa = {}
    for y in range(1, 9):  # shorts
        faixa(m, y, 5 - (y > 5), 18 + (y > 5), OURO)
    for x in range(5, 19):
        m[x, 2] = OURO[4]  # the waistband
    for y in range(6, 9):
        m[11, y] = m[12, y] = OURO[4]
    for y in range(9, 24):
        curva = round(3.4 * math.sin(math.pi * (y - 9) / 16))
        meiao = VERDE if y > 16 else OURO  # socks
        faixa(m, y, 5 + curva, 9 + curva, meiao)
        faixa(m, y, 14 + curva, 18 + curva, meiao)
    for x0 in (6, 15):  # boots
        faixa(m, 24, x0, x0 + 5, OURO)
        faixa(m, 25, x0 - 1, x0 + 6, OURO)
        faixa(m, 26, x0 - 1, x0 + 6, [OURO[4]] * 5)
    desenho(
        m,
        23,
        19,
        "..PPPP.. .PPPPPP. PPPKKPPP PPKKKKPP PPPKKPPS PPPPPPPS .PPPPSS. ..PPSS..",
        {"P": PAPEL, "S": SOMBRA_PAPEL, "K": TINTA},
    )
    pedestal(m, 14)
    return m


def figurinha() -> Mapa:
    """A golden card on a stand: the player's portrait and the star of who took the room."""
    m: Mapa = {}
    for y in range(0, 27):
        faixa(m, y, 6, 25, OURO)
    for y in range(2, 25):
        for x in range(8, 24):
            m[x, y] = PAPEL if y < 19 else VERDE[2]
    for y in range(2, 19):
        m[23, y] = SOMBRA_PAPEL
    desenho(
        m,
        9,
        5,
        "....KKKKKK.... ....KKKKKKK... ....KFFFFK.... ....FFFFFF.... ....FFFFFF.... "
        ".....FFFF..... ......FD...... ...VVVFDVVV... .VVVVVVVVVVVV. VVVVVVVVVVVVVE "
        "VVVVVVVVVVVVVE VVVBVVVVVVBVVE VVVBVVVVVVBVVE VVVBVVVVVVBVVE",
        {"K": TINTA, "F": "#D79A5E", "D": "#A86F3A", "V": VERDE[1], "E": VERDE[3], "B": VERDE[4]},
    )
    desenho(m, 8, 2, "..G.. .GGG. GGGGG .GGG. .G.G.", {"G": OURO[3]})
    for x in range(10, 22):
        m[x, 21] = PAPEL  # the name
    for x in range(13, 19):
        m[x, 23] = OURO[1]
    pedestal(m, 8)
    return m


def leilao() -> Mapa:
    """The auctioneer's gavel, standing on its head's block, with a coin on the side."""
    m: Mapa = {}
    for y in range(1, 13):  # the head, lying across, with its two rings
        meia = 11 if 3 <= y <= 10 else 10
        centrada(m, y, meia, OURO)
    for x in (8, 9, 22, 23):
        for y in range(1, 13):
            m[x, y] = OURO[4]
    for x in range(10, 22):
        m[x, 1], m[x, 12] = OURO[1], OURO[4]
    for y in range(13, 26):  # the handle
        centrada(m, y, 2 if y < 22 else 3, VERDE)
    centrada(m, 13, 3, OURO)
    centrada(m, 26, 9, OURO)
    desenho(
        m,
        22,
        17,
        "..GGGG.. .GLLLLG. GLLKKLLG GLLKLLLG GLLLKLLG GLLKKLLG .GLLLLG. ..GGGG..",
        {"G": OURO[3], "L": OURO[1], "K": OURO[4]},
    )
    pedestal(m, 10)
    return m


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for desenhar in (mano, garrincha, figurinha, leilao):
        imagem = Image.new("RGBA", (L, A))
        for (x, y), cor in desenhar().items():
            imagem.putpixel((x, y), (*bytes.fromhex(cor[1:]), 255))
        imagem.save(DESTINO / f"{desenhar.__name__}.png", optimize=True)


if __name__ == "__main__":
    main()
