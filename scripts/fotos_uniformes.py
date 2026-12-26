"""The photos of the kits and of the idols, from the 3D doll, for the shop and the games.

Usage: uv run --with playwright python scripts/fotos_uniformes.py [filtro]
(needs `playwright install chromium`). Writes in static/geral, for each `<folder>/<id>` with
`filtro` in it (`idolos/`, `bahia`):
- uniformes: `<id>.webp` (the shirt alone; also `<clube>-casa` and `-fora`, today's kits);
- idolos (games/idolos.json): `<id>.webp` (his bust);
- both: `<id>-giro.webp` (the doll in 12 frames, side by side).
"""

import base64
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PACOTE = Path(__file__).resolve().parents[1] / "src/geral"
DESTINO = PACOTE / "static/geral"
PAGINA = """<!doctype html>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@900">
<script type="importmap">{"imports":{"three":"/static/vendor/three/three.module.js"}}</script>
<script type="module">
import * as THREE from "/static/vendor/three/three.module.js";
import * as B from "/static/geral/boneco-3d.js";
import { pedirCorpoNovo } from "/static/geral/corpo-novo.js";
import { HISTORICOS } from "/static/geral/uniformes-historicos.js";
import { visualDoIdolo } from "/static/geral/idolos.js";
const tela = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
tela.setClearColor(0, 0);
const cena = new THREE.Scene();
cena.add(new THREE.HemisphereLight(0xfff6e0, 0x0e3320, 1.8));
const sol = new THREE.DirectionalLight(0xffffff, 2.2);
sol.position.set(2, 4, 3);
cena.add(sol);
await document.fonts.load('900 40px "Big Shoulders Display"');
const camera = (graus, w, h, [y, z], olha) => {
  const c = new THREE.PerspectiveCamera(graus, w / h, 0.1, 50);
  c.position.set(0, y, z);
  c.lookAt(0, olha, 0);
  tela.setSize(w, h);
  return c;
};
const espera = (pronto) => new Promise((ok) => {
  const olha = () => (pronto() ? ok() : setTimeout(olha, 20));
  olha();
});
const clubes = [...new Set(Object.keys(HISTORICOS).map((id) => id.split("-")[0]))];
window.ids = [...Object.keys(HISTORICOS), ...clubes.flatMap((c) => [`${c}-casa`, `${c}-fora`])];
// `idolo`: him in the kit `id`, a bust instead of the shirt
window.foto = async (id, idolo) => {
  const [time, lado] = id.split("-");
  const kit = B.uniforme({ time, uniforme: /^(casa|fora)$/.test(lado) ? lado : id });
  const comum = { pele: "#8a5a3a", cabelo: "curto", corCabelo: "#1a1210", numero: 10 };
  const v = idolo ? visualDoIdolo(idolo, comum) : comum;
  const j = B.montarJogador({ camisa: 0, calcao: 0, meia: 0 });
  pedirCorpoNovo(j);
  B.aplicarVisual(j, v);
  B.vestirJogador(j, kit, v.numero);
  B.descansar(j);
  j.grupo.position.y = j.quadril ?? 0.86;
  cena.add(j.grupo);
  const imagens = [kit.escudo, ...(kit.patrocinios ?? []).map((p) => p[0])];
  await espera(() => j.molde && imagens.every((m) => !m || B.escudoCarregado(m)));
  await new Promise((ok) => setTimeout(ok, 20));
  const [w, h, n] = [200, 400, 12];
  const folha = document.createElement("canvas");
  folha.width = w * n;
  folha.height = h;
  // the idols have their own heights: the frame leaves room over the tallest one's hair
  const quadro = idolo ? [25.8, w, h, [1.12, 4.95], 1.045] : [24, w, h, [1.04, 4.95], 0.965];
  const inteiro = camera(...quadro);
  for (let i = 0; i < n; i++) {
    j.grupo.rotation.y = (i / n) * Math.PI * 2;
    tela.render(cena, inteiro);
    folha.getContext("2d").drawImage(tela.domElement, i * w, 0);
  }
  j.grupo.rotation.y = idolo ? 0.35 : 0;
  // the outline is a second mesh on the same geometry: it goes with its part
  const camisa = new Set();
  j.grupo.traverse((o) => {
    if (["camisa", "gola", "punho", "barra"].includes(o.userData.peca)) camisa.add(o.geometry);
  });
  if (!idolo) j.grupo.traverse((o) => o.isMesh && !camisa.has(o.geometry) && (o.visible = false));
  const sobe = (j.grupo.position.y - 0.95) * 1.95; // the bust follows his height
  const camisaSo = [12, 300, 280, [1.36, 4], 1.27];
  const busto = [17, 300, 280, [1.82 + sobe, 2.3], 1.72 + sobe];
  tela.render(cena, camera(...(idolo ? busto : camisaSo)));
  const fotos = [tela.domElement.toDataURL("image/webp", 0.86), folha.toDataURL("image/webp", 0.8)];
  cena.remove(j.grupo);
  B.largarJogador(j);
  return fotos;
};
document.title = "pronto";
</script>"""


class Servidor(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
    }

    def log_message(self, *_args) -> None:
        pass


def main(filtro: str = "") -> None:
    pasta = functools.partial(Servidor, directory=str(PACOTE))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), pasta)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_port}"
    idolos = json.loads((PACOTE / "games/idolos.json").read_text(encoding="utf-8"))
    for pasta_ in ("uniformes", "idolos"):
        (DESTINO / pasta_).mkdir(exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        pagina = navegador.new_page()
        pagina.route(f"{base}/", lambda r: r.fulfill(body=PAGINA, content_type="text/html"))
        pagina.goto(f"{base}/")
        pagina.wait_for_function("document.title === 'pronto'")
        lista = [("uniformes", i, i, None) for i in pagina.evaluate("ids")]
        for i in (i for i in idolos if not i.get("fora")):
            camisa = i["camisa"] if "-" in i["camisa"] else f"{i['clube']}-{i['camisa']}"
            lista.append(("idolos", i["id"], camisa, i["id"]))
        lista = [item for item in lista if filtro in f"{item[0]}/{item[1]}"]
        for pasta_, id_, camisa, idolo in lista:
            fotos = pagina.evaluate("([id, idolo]) => foto(id, idolo)", [camisa, idolo])
            de_hoje = id_.endswith(("-casa", "-fora"))  # the games show only the shirt
            for fim, foto in zip(("",) if de_hoje else ("", "-giro"), fotos, strict=False):
                dados = base64.b64decode(foto.partition(",")[2])
                (DESTINO / pasta_ / f"{id_}{fim}.webp").write_bytes(dados)
        navegador.close()
    print(f"{len(lista)} em {DESTINO}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
