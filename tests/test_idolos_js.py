"""The idols' looks (idolos.js, idolos-3d.js) on the shared doll (docs/features/idolos.md)."""

import re
from collections import Counter

import pytest
from test_corpo_novo_js import ESTATICO, rodar
from test_mano_batidas_js import CHAPA, _rodar

from geral.games.mano.times import GRADE

FESTAS = {
    "flamengo-zico": "alto",
    "flamengo-junior": "garoto",
    "flamengo-gabigol": "muque",
    "flamengo-petkovic": "aviao",
    "vasco-dinamite": "aviao",
    "vasco-edmundo": "vassoura",
    "palmeiras-evair": "aviao",
    "bahia-beijoca": "beijinhos",
    "bahia-raudinei": "ceu",
    "csa-dida": "punhos",
    "csa-catanha": "gaivota",
    "csa-didira": "coracao",
}
IDOLOS = (ESTATICO / "geral/idolos.js").as_uri()
PREPARO = f"""
const {{ IDOLOS, visualDoIdolo }} = await import("{IDOLOS}");
const {{ aplicarVisual, vestirJogador, uniforme }} = await import(
  "{(ESTATICO / "geral/boneco-3d.js").as_uri()}");
const visiveis = (j) => {{
  const n = [];
  j.partes.cabeca.traverse((o) => {{
    if (o.isMesh && o.visible && o.layers.isEnabled(0)) n.push(o);
  }});
  return n;
}};
"""


def test_cinco_idolos_por_clube_e_cada_um_se_desenha():
    saida = rodar(
        PREPARO
        + """
const fichas = {};
for (const id of Object.keys(IDOLOS)) {
  const j = novo();
  const jeito = { corrida: "reta", festa: 3 };
  const base = { jeito, numero: 99, cabelo: "topo", faixa: "#FFFFFF" };
  const v = visualDoIdolo(id, base);
  aplicarVisual(j, v);
  let pontos = 0;
  for (const m of j.tracos) {
    const p = m.geometry.attributes.position;
    for (const x of p.array) if (!Number.isFinite(x)) throw new Error(`${id}: ${x}`);
    // on the head: nothing floats off, nothing hangs past the shoulders
    m.geometry.computeBoundingSphere();
    if (m.geometry.boundingSphere.radius > 0.32) throw new Error(`${id}: big`);
    pontos += p.count;
  }
  const { calota, faixa } = j.cabelo;
  fichas[id] = { ...v, pontos, calota: calota.visible, faixaNoBoneco: faixa.visible };
}
console.log(JSON.stringify(fichas));
"""
    )
    clubes = Counter(id_.split("-")[0] for id_ in saida)
    assert clubes == {t["slug"]: 5 for t in GRADE}
    for id_, f in saida.items():
        assert f["idolo"] == id_ and f["nome"] and f["nome"] == f["nome"].upper(), id_
        assert 1 <= f["numero"] <= 99 and f["numero"] != 1, id_
        assert 0.9 <= f["escala"] <= 1.05, id_
        assert re.fullmatch(r"#[0-9A-F]{6}", f["pele"]), id_
        assert f["pontos"] > 0 and not f["calota"] and not f["faixaNoBoneco"], id_
        # how he kicks is the kick's; how he celebrates, his own when there is a source for it
        assert f["jeito"] == {"corrida": "reta", "festa": FESTAS.get(id_, 3)}, id_


def test_idolo_desconhecido_nao_e_ninguem():
    assert rodar(
        PREPARO + "console.log(JSON.stringify([visualDoIdolo('vasco-zico', {}),"
        " visualDoIdolo('constructor', {}), visualDoIdolo(undefined, {})]));"
    ) == [None, None, None]


def test_boneco_volta_ao_normal_depois_do_idolo():
    # the scene has one kicker, dressed again each kick
    saida = rodar(
        PREPARO
        + """
const comum = { pele: "#B97E55", cabelo: "curto", corCabelo: "#15110E", faixa: null, escala: 1 };
const j = novo();
aplicarVisual(j, comum);
const antes = visiveis(j).length;
aplicarVisual(j, visualDoIdolo("bahia-beijoca", comum));
const idolo = visiveis(j).length;
aplicarVisual(j, visualDoIdolo("flamengo-zico", comum));
aplicarVisual(j, comum);
console.log(JSON.stringify({
  antes, idolo, depois: visiveis(j).length, nome: j.nome ?? null, escala: j.grupo.scale.y,
}));
"""
    )
    assert saida["idolo"] > saida["antes"] == saida["depois"]
    assert saida["nome"] is None and saida["escala"] == 1


def test_cabelo_do_idolo_fica_quando_o_corpo_novo_chega_depois():
    # the capsules go to a hidden layer when the model arrives: his hair and beard must not
    saida = rodar(
        PREPARO
        + """
const contar = (antes) => {
  const j = novo();
  if (antes) vestirCorpo(j, modelo);
  aplicarVisual(j, visualDoIdolo("bahia-beijoca", {}));
  if (!antes) vestirCorpo(j, modelo);
  return j.tracos.filter((m) => m.layers.isEnabled(0)).length;
};
console.log(JSON.stringify([contar(true), contar(false)]));
"""
    )
    assert saida[0] == saida[1] > 1


def test_nome_do_idolo_na_camisa_e_so_na_dele():
    saida = rodar(
        PREPARO
        + """
const escritos = [];
const g = new Proxy({}, {
  get: (o, k) => o[k] ?? ((...a) => {
    if (k === "fillText") escritos.push(a[0]);
    if (k === "createImageData") return { data: [] };
    if (k === "getImageData") return { data: { length: 0 } };
  }),
  set: (o, k, v) => ((o[k] = v), true),
});
globalThis.document = { createElement: () => ({ getContext: () => g }) };
const kit = uniforme({ time: "flamengo", uniforme: "casa" });
const veste = (v, numero) => {
  const j = novo();
  vestirCorpo(j, modelo);
  aplicarVisual(j, v);
  escritos.length = 0;
  vestirJogador(j, kit, numero);
  return [...new Set(escritos)];
};
const comum = { pele: "#B97E55", cabelo: "curto", corCabelo: "#15110E" };
console.log(JSON.stringify([veste(visualDoIdolo("flamengo-zico", comum), 10), veste(comum, 10)]));
"""
    )
    assert sorted(saida[0]) == ["10", "ZICO"]
    assert saida[1] == ["10"]


@pytest.mark.parametrize("escala", [0.9, 1.05])
def test_a_bota_chega_na_bola_no_mais_baixo_e_no_mais_alto(escala):
    # Jacozinho (1.62 m) is shorter than any drawn kicker: his boot must still meet the ball
    longe = _rodar(
        f"b3.aplicarVisual(j, {{ escala: {escala}, pele: '#B97E55', corCabelo: '#15110E',"
        f" cabelo: 'curto' }}); const passo = cobranca({CHAPA});"
        "passo(2100); return bota().distanceTo(bola);"
    )
    assert longe < 0.2


def test_toda_festa_de_idolo_existe():
    modulo = (ESTATICO / "geral/comemoracao-3d.js").as_uri()
    feitas = rodar(
        f'const cm = await import("{modulo}"); console.log(JSON.stringify(cm.COMEMORACOES));'
    )
    assert set(FESTAS.values()) <= set(feitas)
