"""A mão do boneco: a mão estilizada de bloqueio da Human Base Meshes (Blender Studio, CC0; a mesma
fonte do corpo, ver encaixar_corpo.py), com os dedos dobrados num punho frouxo e o polegar ao longo
do indicador. Gera scripts/boneco/mao-base.obj, que o boneco.py encaixa nos dois punhos.

    blender --background --factory-startup --disable-autoexec \
      <pasta>/human_base_meshes_bundle.blend --python scripts/boneco/encaixar_mao.py -- \
      scripts/boneco/mao-base.obj

A mão sai na pose de quem está com o braço caído: o punho na origem, os dedos para baixo (-z), a
palma para -x e o polegar para a frente (-y). É a mão esquerda do jogador (+x); o boneco.py espelha.
"""

import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SAIDA = sys.argv[sys.argv.index("--") + 1]
mao = bpy.data.objects["GEO-hand_male_primitive_stylized.L"]
punho = mao.matrix_world.translation.copy()  # a origem da palma é o punho
PALMA = Vector((-1, 0, 0))
# (fração do dedo a partir do nó, giro em rad): os três nós de cada dedo, num punho frouxo
DEDO = [(0.0, 0.8), (0.45, 1.25), (0.72, 0.8)]
POLEGAR = Vector((-0.22, -0.4, -0.89)).normalized()  # desce ao longo do indicador, para a palma


def dobrar(b, no, eixo, juntas):
    """Dobra os vértices além de cada junta em volta dela, da ponta para a base (cada pivô ainda
    no lugar de repouso), com 8 mm de transição para a junta não virar quina."""
    L = max((v.co - no).length for v in b.verts)
    dobra = eixo.cross(PALMA).normalized()
    for frac, ang in reversed(juntas):
        p = no + eixo * (L * frac)
        R = Matrix.Translation(p) @ Matrix.Rotation(ang, 4, dobra) @ Matrix.Translation(-p)
        for v in b.verts:
            k = min(1.0, max(0.0, ((v.co - no).dot(eixo) - L * frac + 0.004) / 0.008))
            if k > 0:
                v.co = v.co.lerp(R @ v.co, k)


bm = bmesh.new()
for o in [mao, *mao.children]:
    m = o.data.copy()
    m.transform(o.matrix_world)
    b = bmesh.new()
    b.from_mesh(m)
    if o != mao:
        no = o.matrix_world.translation.copy()  # o nó do dedo
        ponta = max(b.verts, key=lambda v: (v.co - no).length).co
        eixo = (ponta - no).normalized()
        if "thumb" in o.name:
            R = eixo.rotation_difference(POLEGAR).to_matrix().to_4x4()
            for v in b.verts:
                v.co = no + R @ (v.co - no)
            dobrar(b, no, POLEGAR, [(0.55, 0.5)])
        else:
            dobrar(b, no, eixo, DEDO)
    b.to_mesh(m)
    b.free()
    bm.from_mesh(m)
bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new("mao")
bm.to_mesh(me)
bm.free()
me.transform(Matrix.Translation(-punho))
ob = bpy.data.objects.new("mao", me)
bpy.context.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
# Sem subdivisão (os quadrados do bloqueio, ~900 triângulos: o modelo tem teto de 20 mil), mas com
# a luz de uma mão lisa: as normais vêm de uma cópia subdividida (normal transfer). Reduzir uma
# malha subdividida deixava facetas irregulares; sem as normais, a mão de bloqueio parecia de pedra.
lisa = ob.copy()
lisa.data = me.copy()
bpy.context.collection.objects.link(lisa)
sub = lisa.modifiers.new("sub", "SUBSURF")
sub.levels = 2
for f in me.polygons:
    f.use_smooth = True
dt = ob.modifiers.new("normais", "DATA_TRANSFER")
dt.object = lisa
dt.use_loop_data = True
dt.data_types_loops = {"CUSTOM_NORMAL"}
dt.loop_mapping = "POLYINTERP_NEAREST"
bpy.ops.object.modifier_apply(modifier="normais")
bpy.data.objects.remove(lisa)
print("tris", sum(len(p.vertices) - 2 for p in me.polygons), "dim", tuple(ob.dimensions))
bpy.ops.wm.obj_export(
    filepath=SAIDA,
    export_selected_objects=True,
    export_materials=False,
    export_normals=True,
    export_uv=False,
    forward_axis="Y",
    up_axis="Z",
)
