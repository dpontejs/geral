"""The Geral's own drawing for each news story, by its subject: never the outlet's photo.

The files are static/geral/noticias/<subject>.png, 1024×576.
"""

import re
import unicodedata

# The first that matches wins: a signing beats the match it is mentioned with.
ASSUNTOS = (
    ("jogo", r"onde assistir|melhores momentos|atuacoes"),
    ("medico", r"\bles(ao|oes|iona)|\bdores\b|cirurgia|departamento medico|fratur|desfalque"),
    ("torcida", r"\btorcid|\btorcedor|ingresso|\bpublico|arquibancada|socio.torcedor|camarote"),
    (
        "mercado",
        r"contrata|reforcos?\b|emprestimo|transferencia|janela|renova|\banuncia\b|negocia"
        r"|proposta|demiti|rescis|mercado|(novo|nao e mais) tecnico|\bvendas?\b",
    ),
    ("treino", r"\btrein(o|os|a|am)\b|escala|preparacao|pre-temporada|amistoso|convoca|relacionad"),
    (
        "jogo",
        r"\bx\b|\bvenc|vitoria|derrota|empat|golei|\bgols?\b|virada|rodada|expuls|analise:"
        r"|\b(semi)?final\b|classifica|rebaixa|tabela|estreia|\bbate\b|\bperde\b",
    ),
)


def assunto(titulo: str) -> str:
    """The subject of a headline: one of the drawings' names ("radio" for what fits none)."""
    texto = unicodedata.normalize("NFD", titulo.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return next((nome for nome, padrao in ASSUNTOS if re.search(padrao, texto)), "radio")


def arte(titulo: str) -> str:
    """The drawing's path in the site."""
    return f"/static/geral/noticias/{assunto(titulo)}.png"
