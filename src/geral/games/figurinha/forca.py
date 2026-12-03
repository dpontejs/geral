"""A current player's sticker strength, comparable across the six clubs.

The 7a0's strength is relative to the club (fame inside its own squad); here each club has a base
and the player adds up to AMPLITUDE by his percentile inside the club, so the best of the ABC
beats the worst of the Flamengo. Above TETO_ATUAL only the legends (their strength is written by
hand in `lendas.toml`). First calibration; the engine slice may retune it.
"""

BASE_DO_CLUBE = {"flamengo": 66, "palmeiras": 66, "vasco": 62, "nautico": 56, "abc": 54, "csa": 54}
AMPLITUDE = 22
TETO_ATUAL = 85


def forca_atual(clube: str, percentil: float) -> int:
    return max(1, min(TETO_ATUAL, round(BASE_DO_CLUBE[clube] + AMPLITUDE * percentil)))
