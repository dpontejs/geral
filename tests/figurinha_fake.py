"""A small Figurinha deck for the engine tests: two clubs, every position, a few legends."""

from geral.games.figurinha.modelos import Baralho, Carta, Habilidade


def carta(id_, clube="a", posicao="MEI", forca=70, epoca="atual", peso=1, habilidade=None):
    if epoca == "lenda" and habilidade is None:
        habilidade = Habilidade(gatilho="sempre", efeito="ataque", valor=1, texto="x")
    return Carta(id=id_, nome=id_, clube=clube, posicao=posicao, epoca=epoca, forca=forca,
                 peso=peso, habilidade=habilidade)  # fmt: skip


def baralho(*extras: Carta) -> Baralho:
    cartas = [
        carta(f"{clube}{pos}{n}", clube, pos)
        for clube in ("a", "b")
        for pos in ("GOL", "ZAG", "LAT", "MEI", "ATA")
        for n in range(2)
    ]
    cartas += [carta(f"L{n}", "a", "ATA", 92, "lenda") for n in range(3)]
    return Baralho(versao="t", cartas=cartas + list(extras))
