"""A current player's sticker strength, comparable across the six clubs.

The 7a0's strength is relative to the club (fame inside its own squad); here each club has a base
(`clubes.toml`) and the player adds up to AMPLITUDE by his percentile inside the club, so the
best of a small club beats the worst of a big one. Above TETO_ATUAL only the legends (their
strength is written by hand in `lendas.toml`). First calibration; the engine slice may retune it.
"""

import tomllib
from pathlib import Path

BASE_DO_CLUBE: dict[str, int] = tomllib.loads(
    (Path(__file__).parent / "clubes.toml").read_text(encoding="utf-8")
)["base"]
AMPLITUDE = 22
TETO_ATUAL = 85


def forca_atual(clube: str, percentil: float) -> int:
    return max(1, min(TETO_ATUAL, round(BASE_DO_CLUBE[clube] + AMPLITUDE * percentil)))
