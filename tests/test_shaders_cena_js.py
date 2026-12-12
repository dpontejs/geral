"""The scene's shader tweaks (outline, crowd fade) replace three's chunks by name: a renamed
chunk would drop them silently, so the vendored three must still have them where we hook."""

import json
import shutil
import subprocess
from pathlib import Path

THREE = Path(__file__).resolve().parents[1] / "src/geral/static/vendor/three/three.module.js"


def test_ganchos_dos_shaders_existem_no_three_do_vendor():
    node = shutil.which("node")
    assert node, "node is needed to run the page's module (GitHub's runners have it)"
    script = f"""
import {{ ShaderLib }} from {json.dumps(THREE.as_uri())};
const tem = (s, c) => s.includes(c);
console.log(JSON.stringify({{
  contorno: tem(ShaderLib.basic.vertexShader, "#include <project_vertex>")
    && tem(ShaderLib.basic.vertexShader, "#include <skinnormal_vertex>"),
  torcida: ["#include <common>", "#include <begin_vertex>", "#include <project_vertex>"]
    .every((c) => tem(ShaderLib.lambert.vertexShader, c))
    && ["#include <common>", "#include <color_fragment>"]
      .every((c) => tem(ShaderLib.lambert.fragmentShader, c)),
}}));
"""
    feito = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert feito.returncode == 0, feito.stderr
    assert json.loads(feito.stdout) == {"contorno": True, "torcida": True}
