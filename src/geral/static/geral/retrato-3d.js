// The sticker's portrait (Figurinha): the games' own 3D doll in the club's kit, seen from the back
// with the shirt number (the dolls have no face: dev approved the back, 2026-12-04). One small
// renderer for the whole page; each card's picture is made once and kept as a data URL.
import * as THREE from "../vendor/three/three.module.js";
import { aplicarVisual, montarJogador, uniforme, vestirJogador } from "./boneco-3d.js";
import { visual } from "./visual-jogador.js";

const LADO = 300;
const feitos = new Map();
let palco = null; // { renderer, cena, camera }, built on first use; false: no WebGL here

function montar() {
  try {
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setSize(LADO, LADO);
    const cena = new THREE.Scene();
    cena.add(new THREE.HemisphereLight(0xfff1d0, 0x1a2a1f, 1.6));
    const sol = new THREE.DirectionalLight(0xffe6b0, 1.8);
    sol.position.set(-2, 4, -5);
    const contra = new THREE.DirectionalLight(0xd6e2ff, 0.9);
    contra.position.set(3, 3, 4);
    cena.add(sol, contra);
    const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 50);
    camera.position.set(-0.3, 1.72, -2.25);
    camera.lookAt(0, 1.52, 0);
    return { renderer, cena, camera };
  } catch {
    return false;
  }
}

/** The club's main colour, the photo's background: the home shirt's first colour that is not
 * white (Vasco's sash, ABC's stripes), so a white shirt still stands out. */
export function corDoClube(time) {
  const params = uniforme({ time, uniforme: "casa" }, "batedor")?.camisa?.[1] ?? {};
  const hex = (c) => (typeof c === "number" ? `#${c.toString(16).padStart(6, "0")}` : String(c));
  const cores = [...(params.cores ?? []), params.cor, params.base].filter((c) => c != null).map(hex);
  return cores.find((c) => c.toUpperCase() !== "#FFFFFF") ?? "#3a3a3a";
}

/**
 * The portrait of `carta` (an estado's card) as a data URL, or null without WebGL. The look comes
 * from the card's id, so the same player looks the same in every browser and every round.
 */
export function retrato(carta, numero) {
  if (feitos.has(carta.id)) return feitos.get(carta.id);
  if (palco === null) palco = montar();
  if (!palco) return null;
  const goleiro = carta.posicao === "GOL";
  const papel = goleiro ? "goleiro" : "batedor";
  const j = montarJogador({ camisa: 0xffffff, calcao: 0x111111, meia: 0xffffff, luvas: goleiro ? 0xffffff : null });
  aplicarVisual(j, visual(carta.id, 0, papel));
  const kit = uniforme({ time: carta.clube, uniforme: carta.uniforme ?? "casa" }, papel); // "fora": /revisao/times
  if (kit) vestirJogador(j, kit, numero ?? (goleiro ? 1 : null));
  palco.cena.add(j.grupo);
  palco.renderer.render(palco.cena, palco.camera);
  const url = palco.renderer.domElement.toDataURL("image/png");
  palco.cena.remove(j.grupo);
  j.grupo.traverse((o) => {
    o.geometry?.dispose();
    for (const m of [].concat(o.material ?? [])) m.dispose();
  });
  feitos.set(carta.id, url);
  return url;
}
