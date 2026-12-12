"""Encaixa o corpo da Human Base Meshes (Blender Studio, CC0) nas juntas do nosso boneco e corta
cabeça, mãos e pés: gera scripts/boneco/corpo-base.obj, que o boneco.py usa como corpo.

Fonte: https://download.blender.org/demo/asset-bundles/human-base-meshes/human-base-meshes-bundle-v1.4.1.zip
(licença CC0 na página https://www.blender.org/download/demo-files/ e nos metadados do .blend;
sha256 do zip 811f43accbb31a88266d932f8f5563b2d13586fca0ba2693aad1f5fe582b3515).
    blender --background --factory-startup --disable-autoexec \
      <pasta>/human_base_meshes_bundle.blend --python scripts/boneco/encaixar_corpo.py -- \
      scripts/boneco/corpo-base.obj <prévia.glb>
"""

import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1 :]
SAIDA_OBJ, SAIDA_GLB = args
src = bpy.data.objects["GEO-body_male_stylized"]
for o in list(bpy.data.objects):
    if o != src:
        bpy.data.objects.remove(o)
src.data = src.data.copy()
# centraliza e alarga 20% (o nosso boneco tem ombros e quadril mais largos)
src.data.transform(src.matrix_world)
src.matrix_world = Matrix()
src.data.transform(Matrix.Translation((0.27, 0, 0)))
# alarga por altura (a base é atlética, em V; o nosso boneco é um tronco quase reto): pouco no
# peito e no ombro (o braço vai à nossa largura pelo osso), mais na cintura e no quadril
PERFIL = [
    (0.0, 1.2),
    (0.85, 1.25),
    (1.0, 1.32),
    (1.12, 1.3),
    (1.25, 1.15),
    (1.38, 1.05),
    (2.0, 1.05),
]


def escala_x(z):
    for (z0, s0), (z1, s1) in zip(PERFIL, PERFIL[1:], strict=False):
        if z <= z1:
            k = min(1.0, max(0.0, (z - z0) / (z1 - z0)))
            k = k * k * (3 - 2 * k)
            return s0 + (s1 - s0) * k
    return PERFIL[-1][1]


def alargar(p):
    return Vector((p[0] * escala_x(p[2]), p[1], p[2]))


for v in src.data.vertices:
    v.co = alargar(v.co)

ABRE = 1.2  # repouso do braço quase em T: o maior giro, para cima ou para baixo, fica em ~70°


def bd(sl):
    return Vector((sl * math.sin(ABRE), 0, -math.cos(ABRE)))


OMBRO = {sl: Vector((sl * 0.23, 0, 1.55)) for sl in (-1, 1)}
COT = {sl: OMBRO[sl] + bd(sl) * 0.29 for sl in (-1, 1)}
PUNHO = {sl: COT[sl] + bd(sl) * 0.24 for sl in (-1, 1)}
# (nome, base cabeça, base cauda, alvo cabeça, alvo cauda): as juntas medidas na base, sem alargar
OSSOS = [("tronco", (0, 0, 0.88), (0, 0, 1.42), (0, 0, 0.91), (0, 0, 1.55))]
for sl in (-1, 1):
    OSSOS += [
        (f"braco{sl}", (sl * 0.185, 0.01, 1.42), (sl * 0.305, 0.03, 1.17), OMBRO[sl], COT[sl]),
        (f"ante{sl}", (sl * 0.305, 0.03, 1.17), (sl * 0.396, 0.0, 0.962), COT[sl], PUNHO[sl]),
        (
            f"mao{sl}",
            (sl * 0.396, 0.0, 0.962),
            (sl * 0.41, 0.0, 0.75),
            PUNHO[sl],
            PUNHO[sl] + bd(sl) * 0.2,
        ),
        (
            f"perna{sl}",
            (sl * 0.085, 0, 0.88),
            (sl * 0.086, 0, 0.50),
            (sl * 0.1, 0, 0.91),
            (sl * 0.1, 0, 0.49),
        ),
        (
            f"canela{sl}",
            (sl * 0.086, 0, 0.50),
            (sl * 0.097, 0.01, 0.10),
            (sl * 0.1, 0, 0.49),
            (sl * 0.1, 0, 0.07),
        ),
        (
            f"pe{sl}",
            (sl * 0.097, 0.01, 0.10),
            (sl * 0.1, -0.12, 0.03),
            (sl * 0.1, 0, 0.07),
            (sl * 0.1, -0.12, 0.0),
        ),
    ]
arm = bpy.data.armatures.new("encaixe")
rig = bpy.data.objects.new("encaixe", arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for nome, h, t, _, _ in OSSOS:
    b = arm.edit_bones.new(nome)
    b.head, b.tail = alargar(h), alargar(t)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.select_all(action="DESELECT")
src.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
print("grupos", len(src.vertex_groups))
bpy.ops.object.mode_set(mode="POSE")
for nome, h, t, th, tt in OSSOS:
    h, t, th, tt = alargar(h), alargar(t), Vector(th), Vector(tt)
    d0, d1 = (t - h), (tt - th)
    k = d1.length / d0.length
    u = d0.normalized()
    S = Matrix.Identity(3) + (k - 1) * Matrix(
        (
            (u.x * u.x, u.x * u.y, u.x * u.z),
            (u.y * u.x, u.y * u.y, u.y * u.z),
            (u.z * u.x, u.z * u.y, u.z * u.z),
        )
    )
    R = d0.normalized().rotation_difference(d1.normalized()).to_matrix()
    M = Matrix.Translation(th) @ (R @ S).to_4x4() @ Matrix.Translation(-h)
    pb = rig.pose.bones[nome]
    pb.matrix = M @ pb.bone.matrix_local
    bpy.context.view_layer.update()
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.objects.active = src
bpy.ops.object.modifier_apply(modifier=src.modifiers[0].name)
# corta: a cabeça (a nossa cobre o pescoço acima de 1.68), as mãos (além do punho) e os pés
bm = bmesh.new()
bm.from_mesh(src.data)


def fora(c):
    if c.z < 0.10:
        return True
    for sl in (-1, 1):
        if c.x * sl > 0.3 and (c - COT[sl]).dot(bd(sl)) > 0.245:
            return True
    return False


bmesh.ops.delete(bm, geom=[f for f in bm.faces if fora(f.calc_center_median())], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
# só o maior pedaço conectado: sai o interior da boca e da garganta que o corte soltou
pedacos, visto = [], set()
for f in bm.faces:
    if f in visto:
        continue
    pilha, ped = [f], []
    visto.add(f)
    while pilha:
        g = pilha.pop()
        ped.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h not in visto:
                    visto.add(h)
                    pilha.append(h)
    pedacos.append(ped)
pedacos.sort(key=len, reverse=True)
print("pedacos", [len(x) for x in pedacos[:5]])
bmesh.ops.delete(bm, geom=[f for ped in pedacos[1:] for f in ped], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
# o pescoço: o queixo da base vai para trás (fica na linha da garganta) e um corte reto a 1.62,
# abaixo da mandíbula; o boneco.py põe o pescoço dele de dentro deste até a cabeça
for v in bm.verts:
    if v.co.z > 1.5 and v.co.y < -0.07:
        k = min(1.0, (v.co.z - 1.5) / 0.08)
        v.co.y = v.co.y + (-0.07 - v.co.y) * k
geo = bm.verts[:] + bm.edges[:] + bm.faces[:]
bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(0, 0, 1.62), plane_no=(0, 0, 1), clear_outer=True)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(src.data)
bm.free()
src.vertex_groups.clear()
src.parent = None
while src.data.uv_layers:  # o boneco.py faz o próprio molde (o da base não serve)
    src.data.uv_layers.remove(src.data.uv_layers[0])
# ---- estilo cartum: alisa a musculatura (a malha-base é anatômica) sem mexer na topologia, e
# engrossa ao longo das normais até o volume do boneco de antes. As bordas (pescoço, punhos,
# tornozelos) ficam paradas: é onde a cabeça, as mãos e as chuteiras se encaixam.
lis = src.modifiers.new("lisa", "LAPLACIANSMOOTH")
lis.iterations = 12
lis.lambda_factor = 0.8
lis.lambda_border = 0.0
lis.use_volume_preserve = True
lis.use_normalized = True
bpy.context.view_layer.objects.active = src
bpy.ops.object.modifier_apply(modifier="lisa")
bm = bmesh.new()
bm.from_mesh(src.data)
bm.normal_update()
for v in bm.verts:
    if v.is_boundary:
        continue

    def suave(a, b, x):
        k = min(1.0, max(0.0, (x - a) / (b - a)))
        return k * k * (3 - 2 * k)

    # quanto é tronco: some aos poucos no quadril, no pescoço e para os lados (sem degrau)
    w = (
        suave(0.82, 1.02, v.co.z)
        * (1 - suave(1.52, 1.64, v.co.z))
        * (1 - suave(0.16, 0.27, abs(v.co.x)))
    )
    pescoco = suave(1.5, 1.58, v.co.z)  # o pescoço não engrossa (viraria um funil na borda)
    v.co += v.normal * (0.014 + 0.008 * w) * (1 - pescoco)
    v.co.y *= 1 + 0.1 * w  # o peito e as costas mais cheios de perfil
# o pescoço da base é grosso: afina para cima até a largura do pescoço do boneco.py (~0,075 m),
# que sai de dentro dele e entra na cabeça
for v in bm.verts:
    if v.co.z > 1.46 and abs(v.co.x) < 0.17:
        k = min(1.0, (v.co.z - 1.46) / 0.14)
        f = 1 - 0.38 * k * k * (3 - 2 * k)
        v.co.x *= f
        v.co.y = 0.01 + (v.co.y - 0.01) * f
# a virilha da base marca o calção: alisa só ali
virilha = [v for v in bm.verts if abs(v.co.x) < 0.09 and 0.78 < v.co.z < 0.98 and not v.is_boundary]
for _ in range(12):
    bmesh.ops.smooth_vert(
        bm, verts=virilha, factor=0.6, use_axis_x=True, use_axis_y=True, use_axis_z=True
    )
bm.to_mesh(src.data)
bm.free()
bpy.data.objects.remove(rig)
print("faces", len(src.data.polygons), "tris", sum(len(p.vertices) - 2 for p in src.data.polygons))
for o in bpy.data.objects:
    o.select_set(o == src)
bpy.ops.wm.obj_export(
    filepath=SAIDA_OBJ,
    export_selected_objects=True,
    export_materials=False,
    export_normals=False,
    export_uv=False,
    forward_axis="Y",
    up_axis="Z",
)
bpy.ops.export_scene.gltf(
    filepath=SAIDA_GLB, export_format="GLB", use_selection=True, export_materials="NONE"
)
print("ok")
