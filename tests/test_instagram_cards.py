"""Instagram cards: the text rules, and the render that refuses a card whose text leaks."""

import io

import pytest

from geral.instagram import cards


def test_texto_com_travessao_recusado() -> None:
    cards.checar_texto("Flamengo campeão, Palmeiras vice.")
    for ruim in ("Flamengo — campeão", "Vasco – Madureira", "Gol! \N{SOCCER BALL}"):
        with pytest.raises(ValueError):
            cards.checar_texto(ruim)


def test_card_escapa_html() -> None:
    html = cards.miolo("<b>Time</b>", cards.linhas([("1", "<script>x</script>", "")]))

    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "&lt;b&gt;Time&lt;/b&gt;" in html


def _render():
    try:
        from geral.instagram import render
    except ImportError:  # the `instagram` dependency group is not installed
        pytest.skip("Playwright not installed")
    return render


def test_render_gera_jpeg_1080x1350() -> None:
    render = _render()
    try:
        jpegs = render.jpegs([cards.miolo("Cabe", "<p>ok</p>"), cards.fim("Jogue", "No site.")])
    except render.SemNavegador:
        pytest.skip("Chromium not installed")

    image = pytest.importorskip("PIL.Image")
    assert len(jpegs) == 2
    for jpeg in jpegs:
        assert jpeg.startswith(b"\xff\xd8\xff")
        assert image.open(io.BytesIO(jpeg)).size == (1080, 1350)


def test_render_recusa_card_que_vaza() -> None:
    render = _render()
    longo = cards.miolo("Vaza", "<p>" + "linha<br>" * 60 + "</p>")
    try:
        with pytest.raises(render.CardVazou) as erro:
            render.jpegs([cards.miolo("Cabe", "<p>ok</p>"), longo])
    except render.SemNavegador:
        pytest.skip("Chromium not installed")

    assert erro.value.n == 2


def test_fontes_do_css_existem() -> None:
    """The cards render offline only if every font the CSS names ships with the package (a
    `fonts/` line in .gitignore once kept them out of the repository: the CI never had them)."""
    import re

    css = (cards.HERE / "cards.css").read_text()
    fontes = re.findall(r'url\("(fonts/[^"]+)"\)', css)

    assert len(fontes) == 5
    faltando = [f for f in fontes if not (cards.HERE / f).is_file()]
    assert faltando == []
    assert (cards.HERE / "fonts" / "OFL-Barlow.txt").is_file()  # the licence goes with them


def test_capa_com_titulo_longo_usa_letra_menor() -> None:
    curto = cards.capa("Você sabia?", "", "x")
    longo = cards.capa("A trajetória e a despedida do CSA no Mutange", "", "x")

    assert 'class="topo"' in curto and 'class="topo longo"' in longo


def test_render_recusa_capa_espremida() -> None:
    """The centre circle is CSS decoration: a cover whose title leaves the scene too short must be
    refused (it once ran over the title and the yellow band)."""
    render = _render()
    espremida = (
        '<div class="topo"><h1>'
        + "Muito longo " * 12
        + '</h1></div><div class="cena"></div><div class="faixa">x</div>'
    )
    try:
        with pytest.raises(render.CardVazou):
            render.jpegs([espremida])
    except render.SemNavegador:
        pytest.skip("Chromium not installed")
