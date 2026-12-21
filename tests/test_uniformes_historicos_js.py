"""The historical kits (uniformes-historicos.js) as boneco-3d.js dresses them."""

import json
import re
import shutil
import subprocess
from pathlib import Path

from geral.games.mano.times import GRADE

ESTATICO = Path(__file__).resolve().parents[1] / "src/geral/static/geral"
TELA = """
globalThis.document = { createElement: () => ({ getContext: () => g }) };
const g = new Proxy({}, {
  get: (o, k) => o[k] ?? ((...a) => {
    if (a.some(Number.isNaN)) throw new Error(`NaN: ${String(k)}`);
  }),
  set: (o, k, v) => {
    if (/Style$/.test(k) && typeof v !== "string") throw new Error(`${k} = ${v}`);
    return (o[k] = v), true;
  },
});
"""


def _rodar(corpo: str):
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    h, b = ((ESTATICO / n).as_uri() for n in ("uniformes-historicos.js", "boneco-3d.js"))
    script = (
        f"{TELA} const H = await import({json.dumps(h)}); const B = await import({json.dumps(b)});"
        + corpo
    )
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


def test_cada_peca_e_de_um_clube_da_geral_e_se_veste_inteira():
    """Every pattern and detail exists and paints (no NaN, no missing colour), and the kit has
    every piece the doll wears."""
    ids = _rodar(
        "const ids = Object.keys(H.HISTORICOS);"
        "for (const id of ids) {"
        "  const kit = B.uniforme({ time: id.split('-')[0], uniforme: id });"
        "  for (const [e, p] of [kit.camisa, kit.costas, ...(kit.mangas ?? [])])"
        "    B.ESTAMPAS[e](g, p, 512, 640);"
        "  const detalhes = [...(kit.detalhes ?? []), ...(kit.detalhesCostas ?? [])];"
        "  for (const [d, p] of detalhes) H.DETALHES[d](g, p, 512, 640);"
        "  for (const k of ['lado', 'calcao', 'meia', 'gola', 'punho'])"
        "    if (!kit[k]) throw new Error(`${id}: ${k}`);"
        "}"
        "console.log(JSON.stringify(ids));"
    )
    assert len(ids) == 63
    clubes = {t["slug"] for t in GRADE}
    assert {re.match(r"([a-z]+)-\d{4}", i)[1] for i in ids} == clubes


def test_peca_de_outro_clube_ou_desconhecida_vira_a_titular():
    feito = _rodar(
        "const casa = B.uniforme({ time: 'vasco', uniforme: 'casa' });"
        "console.log(JSON.stringify(['flamengo-1981', 'vasco-1800', 'fora', 'vasco-1923']"
        ".map((u) => JSON.stringify(B.uniforme({ time: 'vasco', uniforme: u }))"
        " === JSON.stringify(casa))));"
    )
    assert feito == [True, True, False, False]


def test_goleiro_segue_com_a_camisa_de_goleiro():
    assert _rodar(
        "const um = (u) => JSON.stringify(B.uniforme({ time: 'vasco', uniforme: u }, 'goleiro'));"
        "console.log(JSON.stringify(um('vasco-1923') === um('casa')));"
    )


def test_sem_uniforme_escolhido_veste_a_titular():
    """A rematch zeroes the choice: who wins by the other leaving it still lifts the cup dressed."""
    assert _rodar(
        "const um = (u) => JSON.stringify(B.uniforme({ time: 'vasco', uniforme: u }));"
        "console.log(JSON.stringify(um(null) === um('casa')));"
    )


def test_faixa_do_vasco_desce_do_ombro_esquerdo_de_quem_veste():
    """As on the real shirt, under the crest: from your top right on the chest, mirrored behind."""
    feito = _rodar(
        "const alto = (costas) => { const p = [];"
        "  const c = { fillRect() {}, beginPath() {}, closePath() {}, fill() {},"
        "    lineTo: (x, y) => p.push([x, y]) };"
        "  const kit = B.uniforme({ time: 'vasco', uniforme: 'casa' });"
        "  const [e, params] = costas ? kit.costas : kit.camisa;"
        "  B.ESTAMPAS[e](c, params, 100, 100);"
        "  const topo = Math.min(...p.map(([, y]) => y));"
        "  return Math.max(...p.filter(([, y]) => y === topo).map(([x]) => x)); };"
        "console.log(JSON.stringify([alto(false), alto(true)]));"
    )
    assert feito[0] > 90 and feito[1] < 40


def test_emblemas_e_patrocinios_das_pecas_existem():
    """A kit's crest and sponsors are files: a wrong name would leave the chest bare, silently."""
    nomes = _rodar(
        "const nomes = Object.entries(H.HISTORICOS).flatMap(([id, k]) => {"
        "  const kit = B.uniforme({ time: id.split('-')[0], uniforme: id });"
        "  return [kit.escudo, ...(kit.patrocinios ?? []).map(([nome]) => nome)]; });"
        "console.log(JSON.stringify([...new Set(nomes.filter(Boolean))]));"
    )
    faltam = [n for n in nomes if not (ESTATICO / "escudos-16bit" / f"{n}.png").is_file()]
    assert faltam == []
    pasta = ESTATICO / "escudos-16bit/historicos"
    usados = {f"{n}.png" for n in nomes}
    sobram = [
        str(p.relative_to(ESTATICO / "escudos-16bit"))
        for p in pasta.rglob("*.png")
        if str(p.relative_to(ESTATICO / "escudos-16bit")) not in usados
    ]
    assert sobram == []
