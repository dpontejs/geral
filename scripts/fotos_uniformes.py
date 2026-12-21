"""The photos of the kits, from the 3D doll, for the shop and the games' kit choice.

Usage: uv run --with playwright python scripts/fotos_uniformes.py [filtro]
(needs `playwright install chromium`). Writes in static/geral/uniformes, for each id with `filtro`
in it, `<id>.webp` (the shirt alone; also `<clube>-casa` and `-fora`, today's kits) and
`<id>-giro.webp` (the doll in 12 frames, side by side).
"""

import base64
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PACOTE = Path(__file__).resolve().parents[1] / "src/geral"
DESTINO = PACOTE / "static/geral/uniformes"
PAGINA = """<!doctype html>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@900">
<script type="importmap">{"imports":{"three":"/static/vendor/three/three.module.js"}}</script>
<script type="module">
import * as THREE from "/static/vendor/three/three.module.js";
import * as B from "/static/geral/boneco-3d.js";
import { pedirCorpoNovo } from "/static/geral/corpo-novo.js";
import { HISTORICOS } from "/static/geral/uniformes-historicos.js";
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
window.foto = async (id) => {
  const [time, lado] = id.split("-");
  const kit = B.uniforme({ time, uniforme: /^(casa|fora)$/.test(lado) ? lado : id });
  const j = B.montarJogador({ camisa: 0, calcao: 0, meia: 0 });
  pedirCorpoNovo(j);
  B.aplicarVisual(j, { pele: "#8a5a3a", cabelo: "curto", corCabelo: "#1a1210" });
  B.vestirJogador(j, kit, 10);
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
  const inteiro = camera(24, w, h, [1.04, 4.95], 0.965);
  for (let i = 0; i < n; i++) {
    j.grupo.rotation.y = (i / n) * Math.PI * 2;
    tela.render(cena, inteiro);
    folha.getContext("2d").drawImage(tela.domElement, i * w, 0);
  }
  j.grupo.rotation.y = 0;
  // the outline is a second mesh on the same geometry: it goes with its part
  const camisa = new Set();
  j.grupo.traverse((o) => {
    if (["camisa", "gola", "punho", "barra"].includes(o.userData.peca)) camisa.add(o.geometry);
  });
  j.grupo.traverse((o) => o.isMesh && !camisa.has(o.geometry) && (o.visible = false));
  tela.render(cena, camera(12, 300, 280, [1.36, 4], 1.27));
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
    DESTINO.mkdir(exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        pagina = navegador.new_page()
        pagina.route(f"{base}/", lambda r: r.fulfill(body=PAGINA, content_type="text/html"))
        pagina.goto(f"{base}/")
        pagina.wait_for_function("document.title === 'pronto'")
        ids = [i for i in pagina.evaluate("ids") if filtro in i]
        for id_ in ids:
            fotos = pagina.evaluate("(id) => foto(id)", id_)
            de_hoje = id_.endswith(("-casa", "-fora"))  # the games show only the shirt
            for fim, foto in zip(("",) if de_hoje else ("", "-giro"), fotos, strict=False):
                dados = base64.b64decode(foto.partition(",")[2])
                (DESTINO / f"{id_}{fim}.webp").write_bytes(dados)
        navegador.close()
    print(f"{len(ids)} uniformes em {DESTINO}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
