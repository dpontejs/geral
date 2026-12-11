"""Draw a newsletter mascot with Nano Banana Pro, in the style of the ones in brand_src/.

    uv run python scripts/gerar_mascote.py <slug> "<o mascote, em português>" [--modelo=...]

Writes brand_src/<slug>.jpg; then scripts/make_brand.py cuts it into static/<slug>/. Three
existing mascots go along as the style reference, so the family stays one (circle badge, thick
black outline, two club colours, the fake transparency checkerboard make_brand.py cuts away).
Needs GEMINI_API_KEY (.env). The owner approves it on /revisao/times; if not, run again.
"""

import sys
from pathlib import Path

from google import genai
from google.genai import types

from geral.config import get_settings

RAIZ = Path(__file__).parents[1]
REFERENCIAS = ("nautico", "csa", "abc")
MODELO = "gemini-3-pro-image"  # Nano Banana Pro (Gemini 3), the newest the key lists (2026-12-11)
PEDIDO = (
    "Crie o mascote de uma newsletter de futebol no MESMO estilo destas três imagens: selo "
    "redondo, contorno preto grosso, ilustração em vetor chapado com poucas cores (as do clube, "
    "preto e branco), mascote de busto com expressão brava e confiante, sem texto, sem letras, "
    "sem escudo de clube. Dentro do círculo, fundo LISO de uma cor só (creme ou uma cor do "
    "clube), sem quadriculado. Fora do círculo, quadriculado cinza e branco de transparência, "
    "como nas referências, com o selo centralizado. O mascote: {descricao}"
)


def gerar(slug: str, descricao: str, modelo: str = MODELO) -> Path:
    client = genai.Client(api_key=get_settings().GEMINI_API_KEY)
    refs = [
        types.Part.from_bytes(
            data=(RAIZ / "brand_src" / f"{r}.jpg").read_bytes(), mime_type="image/jpeg"
        )
        for r in REFERENCIAS
    ]
    resposta = client.models.generate_content(
        model=modelo,
        contents=[*refs, PEDIDO.format(descricao=descricao)],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="16:9")
        ),
    )
    imagens = [p.inline_data for p in resposta.candidates[0].content.parts if p.inline_data]
    if not imagens:
        raise RuntimeError(f"o modelo não devolveu imagem: {resposta.text!r}")
    destino = RAIZ / "brand_src" / f"{slug}.jpg"
    destino.write_bytes(imagens[0].data)
    return destino


if __name__ == "__main__":
    slug, descricao = sys.argv[1:3]
    opcoes = dict(a[2:].split("=", 1) for a in sys.argv[3:] if a.startswith("--") and "=" in a)
    print(gerar(slug, descricao, opcoes.get("modelo", MODELO)))
