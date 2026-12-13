# O corpo cartum dos jogos 3D, de uma peça só, com esqueleto nas mesmas juntas do boneco do
# código (boneco-3d.js). Gera boneco.glb e o molde de sombra boneco-ao.png. Roda sem janela, com o
# Blender 5.3.1 (outra versão pode mudar a malha; tests/test_boneco_glb.py confere o resultado):
#   blender --background --factory-startup --python scripts/boneco/boneco.py -- \
#     src/geral/static/geral/modelos/boneco.glb
# Eixos: Blender Z para cima, frente em -Y (o exportador glTF vira isso em +Y para cima, frente +Z).
import hashlib
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

SAIDA = sys.argv[sys.argv.index("--") + 1]
ABRE = 0.7  # braços abertos no repouso (A-pose), rad: o braço não encosta no tronco ao pesar

bpy.ops.wm.read_factory_settings(use_empty=True)

# ---- juntas (as do boneco-3d.js, em metros, já em coordenadas do Blender) ----
QUADRIL, CINTURA = 0.95, 1.17


def braco_dir(lado):  # lado -1 = E (-x, direita do jogador)
    return Vector((lado * math.sin(ABRE), 0, -math.cos(ABRE)))


OMBRO = {sl: Vector((sl * 0.23, 0, 1.55)) for sl in (-1, 1)}
COTOVELO = {sl: OMBRO[sl] + braco_dir(sl) * 0.29 for sl in (-1, 1)}
PUNHO = {sl: COTOVELO[sl] + braco_dir(sl) * 0.24 for sl in (-1, 1)}
MAO = {sl: COTOVELO[sl] + braco_dir(sl) * 0.31 for sl in (-1, 1)}

# ---- o corpo pelo modificador Skin: um grafo de pontos com raio, depois subdivisão ----
# (ponto, raio x, raio y): o raio y é a profundidade (peito achatado como o do boneco: 0.72)
pts, arestas = [], []


def ponto(p, rx, ry=None):
    pts.append((Vector(p), rx, ry if ry is not None else rx))
    return len(pts) - 1


def ligar(*ids):
    for a, b in zip(ids, ids[1:], strict=False):
        arestas.append((a, b))


pelve = ponto((0, 0, 0.90), 0.19, 0.14)
cintura = ponto((0, 0, 1.10), 0.18, 0.125)
peito = ponto((0, 0, 1.36), 0.22, 0.14)
ombros = ponto((0, 0, 1.52), 0.19, 0.125)  # a base do pescoço: o trapézio desce dela aos ombros
pescoco = ponto((0, 0, 1.65), 0.072, 0.07)
nuca = ponto((0, 0, 1.76), 0.066, 0.064)
ligar(pelve, cintura, peito, ombros, pescoco, nuca)
for sl in (-1, 1):
    # clavícula e deltoide: o ombro é uma massa redonda e o braço nasce dela, não do lado do peito
    cl = ponto((sl * 0.13, 0, 1.545), 0.095, 0.092)
    s = ponto(
        OMBRO[sl] + Vector((-sl * 0.005, 0, -0.02)), 0.098, 0.092
    )  # deltoide: a junção não afina
    bi = ponto(
        OMBRO[sl] + braco_dir(sl) * 0.13, 0.078, 0.074
    )  # bíceps: afina devagar até o cotovelo
    c = ponto(COTOVELO[sl], 0.06)
    p = ponto(PUNHO[sl], 0.05)
    m = ponto(MAO[sl], 0.068, 0.046)
    ligar(ombros, cl, s, bi, c, p, m)
    q = ponto((sl * 0.1, 0, 0.84), 0.095)
    j = ponto((sl * 0.1, 0, 0.49), 0.062)
    pa = ponto((sl * 0.1, 0.005, 0.30), 0.068)  # panturrilha
    t = ponto((sl * 0.1, 0, 0.1), 0.046)
    ligar(pelve, q, j, pa, t)
    # o pé na mesma malha (a chuteira solta descolava): calcanhar atrás, peito do pé e bico à frente
    calc = ponto((sl * 0.1, 0.035, 0.045), 0.042, 0.04)
    pe = ponto((sl * 0.1, -0.07, 0.045), 0.05, 0.042)
    bico = ponto((sl * 0.1, -0.165, 0.035), 0.043, 0.033)
    ligar(t, calc)
    ligar(t, pe, bico)

malha = bpy.data.meshes.new("corpo")
malha.from_pydata([p for p, _, _ in pts], arestas, [])
corpo = bpy.data.objects.new("corpo", malha)
bpy.context.collection.objects.link(corpo)
bpy.context.view_layer.objects.active = corpo
corpo.select_set(True)
skin = corpo.modifiers.new("skin", "SKIN")
skin.use_smooth_shade = True
for i, (_, rx, ry) in enumerate(pts):
    corpo.data.skin_vertices[0].data[i].radius = (rx, ry)
corpo.data.skin_vertices[0].data[pelve].use_root = True
sub = corpo.modifiers.new("sub", "SUBSURF")
sub.levels = 2
bpy.ops.object.modifier_apply(modifier="skin")
bpy.ops.object.modifier_apply(modifier="sub")
bpy.ops.object.shade_smooth()

# ---- bordas retas: corta a malha onde uma peça do uniforme acaba (barra, calção, meia, manga),
# para a troca de material cair numa aresta limpa e não em zigue-zague ----
bm = bmesh.new()
bm.from_mesh(corpo.data)


def cortar(co, no, lado=None):
    """Corta a malha no plano; com `lado`, só do lado desse braço (x * lado > 0.1): os planos da
    manga são infinitos e, na malha toda, se cruzavam no meio das costas (triângulos finíssimos
    ali entortavam a normal: uma mancha na camisa, dev 12/12)."""
    faces = [f for f in bm.faces if lado is None or f.calc_center_median().x * lado > 0.1]
    vs = {v for f in faces for v in f.verts}
    es = {e for f in faces for e in f.edges}
    bmesh.ops.bisect_plane(bm, geom=[*vs, *es, *faces], plane_co=co, plane_no=no)


cortar((0, 0, 1.3), (0, 1, 0))  # a costura lateral: frente e costas se encontram numa linha reta
for z in (0.97, 0.66, 0.55, 0.115):  # 0.115: a boca da chuteira
    cortar((0, 0, z), (0, 0, 1))
for sl in (-1, 1):
    for t in (0.02, 0.17, 0.52):  # 0.02: a cava, a costura reta entre manga e tronco
        cortar(OMBRO[sl] + braco_dir(sl) * t, braco_dir(sl), lado=sl)
bm.to_mesh(corpo.data)
bm.free()

botas = []  # (o pé agora é da própria malha da perna)


# ---- frisos com volume: gola, punhos e barra. Cada anel é medido na malha (o raio do corpo onde
# ele assenta), para encaixar justo; no código eles vestem a cor do friso pintado no molde ----
def raio_no_plano(co, no, perto=0.012, alcance=0.3):
    """Os raios (largura, profundidade) da malha no corte pelo plano (co, no)."""
    co, no = Vector(co), Vector(no).normalized()
    eixo_y = Vector((0, 1, 0)) - no * no.y
    eixo_y.normalize()
    eixo_x = eixo_y.cross(no)
    xs, ys = [], []
    for v in corpo.data.vertices:
        d = v.co - co
        if abs(d.dot(no)) < perto and d.length < alcance:
            xs.append(abs(d.dot(eixo_x)))
            ys.append(abs(d.dot(eixo_y)))
    return max(xs), max(ys)


aneis = []


def anel(nome, co, no, grosso, folga=0.006, tombo=0.0, nseg=32, nmin=6, alcance=0.3):
    """Um friso: tubo de raio `grosso` em volta do corte (co, no), com a forma medida da malha.
    `tombo` inclina o anel em torno de x (a gola desce na frente).
    Malha montada à mão (sem operador)."""
    rx, ry = raio_no_plano(co, no, alcance=alcance)
    co, no = Vector(co), Vector(no).normalized()
    ey = Vector((0, 1, 0)) - no * no.y
    ey.normalize()
    ex = ey.cross(no)
    if tombo:
        from mathutils import Matrix

        rot = Matrix.Rotation(tombo, 3, "X")
        ex, ey, no = rot @ ex, rot @ ey, rot @ no
    vs, fs = [], []
    for i in range(nseg):
        a = 2 * math.pi * i / nseg
        radial = ex * math.cos(a) + ey * math.sin(a)
        base = co + ex * ((rx + folga) * math.cos(a)) + ey * ((ry + folga) * math.sin(a))
        for k in range(nmin):
            b = 2 * math.pi * k / nmin
            vs.append(base + radial * (grosso * math.cos(b)) + no * (grosso * math.sin(b)))
    for i in range(nseg):
        for k in range(nmin):
            i2, k2 = (i + 1) % nseg, (k + 1) % nmin
            fs.append((i * nmin + k, i2 * nmin + k, i2 * nmin + k2, i * nmin + k2))
    m = bpy.data.meshes.new(nome)
    m.from_pydata([tuple(v) for v in vs], [], fs)
    m.uv_layers.new(name="UVMap")
    o = bpy.data.objects.new(nome, m)
    bpy.context.collection.objects.link(o)
    for f in m.polygons:
        f.use_smooth = True
    aneis.append((o, nome))


# A gola careca de verdade: atrás ela abraça o pescoço, na frente desce num U até o peito.
GOLA_TOPO, GOLA_DESCE = 1.668, 0.06


def gola_z(x, y):
    """A altura da borda da gola em volta do pescoço: desce na frente (-y), mais funda no meio."""
    frente = max(0.0, -y) / max(1e-6, math.hypot(x, y))
    return GOLA_TOPO - GOLA_DESCE * frente**2.2


def gola_curva(grosso=0.016, nseg=48, nmin=6):
    """O tubo da gola assentado na superfície: para cada ângulo, um raio do eixo do pescoço até a
    malha (BVH), na altura gola_z; o tubo fica rente, um pouco para fora."""
    from mathutils.bvhtree import BVHTree

    bm_ = bmesh.new()
    bm_.from_mesh(corpo.data)
    arvore = BVHTree.FromBMesh(bm_)
    pontos = []
    for i in range(nseg):
        a = 2 * math.pi * i / nseg
        radial = Vector((math.cos(a), math.sin(a), 0))
        z = gola_z(radial.x, radial.y)
        hit = arvore.ray_cast(Vector((0, 0, z)) + radial * 0.4, -radial)
        pontos.append((hit[0] if hit[0] else Vector((0, 0, z)) + radial * 0.08, radial))
    bm_.free()
    vs, fs = [], []
    for i, (p0, radial) in enumerate(pontos):
        tang = (pontos[(i + 1) % nseg][0] - pontos[i - 1][0]).normalized()
        sobe = tang.cross(radial).normalized()
        if sobe.z < 0:
            sobe = -sobe
        base = p0 + radial * (grosso * 0.6)
        for k in range(nmin):
            b = 2 * math.pi * k / nmin
            vs.append(base + radial * (grosso * math.cos(b)) + sobe * (grosso * math.sin(b)))
    for i in range(nseg):
        for k in range(nmin):
            i2, k2 = (i + 1) % nseg, (k + 1) % nmin
            fs.append((i * nmin + k, i2 * nmin + k, i2 * nmin + k2, i * nmin + k2))
    m = bpy.data.meshes.new("gola")
    m.from_pydata([tuple(v) for v in vs], [], fs)
    m.uv_layers.new(name="UVMap")
    o = bpy.data.objects.new("gola", m)
    bpy.context.collection.objects.link(o)
    for f in m.polygons:
        f.use_smooth = True
    aneis.append((o, "gola"))


gola_curva()
for sl in (-1, 1):
    anel("punho", OMBRO[sl] + braco_dir(sl) * 0.17, braco_dir(sl), 0.011, alcance=0.11)


# ---- rosto e polegar: elipsoides montados à mão (o mesmo jeito dos anéis, sem operador) ----
def elipsoide(nome, c, r, seg=16, aneis_=10, moldar=None):
    bmx = bmesh.new()
    bmesh.ops.create_uvsphere(bmx, u_segments=seg, v_segments=aneis_, radius=1)
    for v in bmx.verts:
        p = Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2]))
        if moldar:
            p = moldar(p)
        v.co = Vector(c) + p
    m = bpy.data.meshes.new(nome)
    bmx.to_mesh(m)
    bmx.free()
    m.uv_layers.new(name="UVMap")
    o = bpy.data.objects.new(nome, m)
    bpy.context.collection.objects.link(o)
    for f in m.polygons:
        f.use_smooth = True
    aneis.append((o, nome))


CABECA = Vector((0, 0, 1.82))  # o centro da cabeça do boneco-3d.js (0.87 acima do quadril)


def queixo(p):
    """Afina e adianta a metade de baixo da esfera: maxilar e queixo."""
    if p.z < -0.02:
        k = min(1.0, (-0.02 - p.z) / 0.11)
        p.x *= 1 - 0.18 * k
        p.y -= 0.012 * k if p.y < 0 else 0
    return p


elipsoide("rosto", CABECA, (0.12, 0.13, 0.1365), seg=24, aneis_=16, moldar=queixo)
elipsoide("rosto", CABECA + Vector((0, -0.127, -0.018)), (0.021, 0.03, 0.03))  # nariz
for sl in (-1, 1):
    elipsoide(
        "rosto",
        CABECA + Vector((sl * 0.117, 0.006, -0.005)),
        (0.017, 0.028, 0.038),
        seg=10,
        aneis_=8,
    )  # orelha
    elipsoide(
        "sobrancelha",
        CABECA + Vector((sl * 0.045, -0.112, 0.05)),
        (0.028, 0.01, 0.0075),
        seg=10,
        aneis_=6,
    )
    elipsoide(
        "olho",
        CABECA + Vector((sl * 0.042, -0.118, 0.012)),
        (0.012, 0.008, 0.015),
        seg=10,
        aneis_=8,
    )  # um ponto, de desenho
    # polegar: na frente da mão, um pouco para dentro
    d = braco_dir(sl)
    elipsoide(
        "mao",
        MAO[sl] + Vector((-sl * 0.025, -0.045, 0.0)) - d * 0.02,
        (0.022, 0.022, 0.04),
        seg=10,
        aneis_=8,
    )

# (a barra na cintura virou boia: barra de camisa é plana, fica só o corte do material)

# ---- acabamento: travas sob a sola e as luvas do goleiro (o código esconde as luvas no jogador
# de linha e as mãos no goleiro) ----
for sl in (-1, 1):
    for y in (0.03, -0.02, -0.075, -0.13):  # do calcanhar ao bico, dois a dois
        for dx in (-0.022, 0.022):
            elipsoide("sola", (sl * 0.1 + dx, y, 0.006), (0.009, 0.009, 0.009), seg=6, aneis_=4)
    d = braco_dir(sl)
    c = MAO[sl] + d * 0.015
    elipsoide("luva", c, (0.06, 0.042, 0.085), seg=10, aneis_=6)  # a mão aberta, larga e chata
    elipsoide("luva", c + d * -0.07, (0.055, 0.055, 0.03), seg=10, aneis_=3)  # o punho de velcro
    elipsoide(
        "luva",
        c + Vector((-sl * 0.045, -0.04, 0.0)) - d * 0.01,
        (0.024, 0.024, 0.045),
        seg=6,
        aneis_=5,
    )  # polegar

# ---- materiais por zona (os nomes são os de j.mats no boneco-3d.js) ----
NOMES = [
    "camisa",
    "lado",
    "calcao",
    "pele",
    "meia",
    "botas",
    "mao",
    "antebraco",
    "gola",
    "punho",
    "barra",
    "rosto",
    "sobrancelha",
    "olho",
    "sola",
    "luva",
]
for o, nome in aneis:
    for n in NOMES:
        o.data.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n))
    for f in o.data.polygons:
        f.material_index = NOMES.index(nome)
for o in [corpo, *botas]:
    for n in NOMES:
        o.data.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n))
for b in botas:
    for f in b.data.polygons:
        f.material_index = NOMES.index("botas")


def no_braco(c):
    """(lado, t ao longo do braço) se o ponto c é do braço; None se não."""
    for sl in (-1, 1):
        d = braco_dir(sl)
        t = (c - OMBRO[sl]).dot(d)
        perto = (c - (OMBRO[sl] + d * max(0.0, t))).length
        if (
            t > 0.02 and perto < 0.12
        ):  # depois da cava e perto do eixo do braço (a axila é do tronco)
            return sl, t
    return None


def zona(c):
    br = no_braco(c)
    if br:
        _, t = br
        return (
            "camisa" if t < 0.17 else ("mao" if t > 0.52 else "antebraco")
        )  # manga no molde; antebraço: manga longa no goleiro
    if c.z > gola_z(c.x, c.y) - 0.012:  # o pescoço e o decote: pele acima da borda da gola
        return "pele"
    if c.z > 0.97:
        return "camisa"
    if c.z > 0.66:
        return "calcao"
    if c.z > 0.55:
        return "pele"
    if c.z > 0.115:
        return "meia"
    return "sola" if c.z < 0.02 else "botas"  # a sola: o fundo da chuteira, escuro


for f in corpo.data.polygons:
    f.material_index = NOMES.index(zona(f.center))

# ---- o molde da camisa (atlas 1024 px, origem no canto de cima, como o canvas que o pinta):
#   frente  x 0-512,    y 0-640   (projeção de frente: as listras ficam paralelas)
#   costas  x 512-1024, y 0-640   (de trás: a direita da tela é o -x do jogador)
#   mangas  E x 0-512 / D x 512-1024, y 640-1024 (embrulhadas no braço, costura atrás)
# No Blender v = y/1024: o glTF inverte v e a tela do código usa flipY,
# e as duas inversões se anulam.
LARG, TOPO, BASE = 0.32, 1.67, 0.97
i_camisa = NOMES.index("camisa")
bm = bmesh.new()
bm.from_mesh(corpo.data)
uv = bm.loops.layers.uv.new("UVMap")
FRENTE = Vector((0, -1, 0))
for f in bm.faces:
    if f.material_index != i_camisa:
        for lp in f.loops:
            lp[uv].uv = (0.999, 0.999)
        continue
    br = no_braco(f.calc_center_median())
    if br:
        sl, _ = br
        d = braco_dir(sl)
        b = d.cross(FRENTE)
        x0 = 0 if sl < 0 else 512
        us, vs = [], []
        for lp in f.loops:
            p = lp.vert.co - OMBRO[sl]
            fi = math.atan2(p.dot(b), p.dot(FRENTE))
            us.append(fi / (2 * math.pi) + 0.5)
            vs.append(640 + min(max(p.dot(d), 0) / 0.2, 1) * 384)
        if max(us) - min(us) > 0.5:
            us = [u + 1 if u < 0.5 else u for u in us]
        for lp, u, y in zip(f.loops, us, vs, strict=True):
            lp[uv].uv = ((x0 + min(u, 1) * 512) / 1024, y / 1024)
        continue
    frente = f.calc_center_median().y < 0  # de que lado da costura lateral (y = 0) a face está
    for lp in f.loops:
        co = lp.vert.co
        k = (co.x + LARG) / (2 * LARG) if frente else (LARG - co.x) / (2 * LARG)
        x = (0 if frente else 512) + min(max(k, 0), 1) * 512
        y = min(max((TOPO - co.z) / (TOPO - BASE), 0), 1) * 640
        lp[uv].uv = (x / 1024, y / 1024)
bm.to_mesh(corpo.data)
bm.free()

# junta tudo num objeto só
bpy.ops.object.select_all(action="DESELECT")
for o in [corpo, *botas, *(a for a, _ in aneis)]:
    o.select_set(True)
bpy.context.view_layer.objects.active = corpo
bpy.ops.object.join()

# os frisos amostram o molde: gola e punho na faixa de friso (topo e pé do atlas),
# a barra no pé da frente
FRISO_UV = {
    "gola": (0.5, 1008 / 1024),
    "punho": (0.5, 1008 / 1024),
    "barra": (0.25, 625 / 1024),
}  # o friso fica no pé do atlas, que nenhuma face usa (a manga vai até y 966)
bm = bmesh.new()
bm.from_mesh(corpo.data)
uvl = bm.loops.layers.uv["UVMap"]
for f in bm.faces:
    nome = NOMES[f.material_index]
    if nome == "camisa":
        continue
    for lp in f.loops:  # sem molde: tudo num canto do atlas (o AO não pinta por cima da camisa)
        lp[uvl].uv = FRISO_UV.get(nome, (0.999, 0.999))
bm.to_mesh(corpo.data)
bm.free()

# ---- esqueleto: um osso por junta do código, com o mesmo nome ----
arm = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")


def osso(nome, cabeca, cauda, pai=None):
    b = arm.edit_bones.new(nome)
    b.head, b.tail = Vector(cabeca), Vector(cauda)
    if pai:
        b.parent = arm.edit_bones[pai]
    return b


osso("corpo", (0, 0, QUADRIL), (0, 0, CINTURA))
osso("peito", (0, 0, CINTURA), (0, 0, 1.64), "corpo")
osso("cabeca", (0, 0, 1.64), (0, 0, 1.95), "peito")
for sl, s in ((-1, "E"), (1, "D")):
    # osso auxiliar do ombro: o código o gira metade do que o braço gira (segura o deltoide)
    osso(f"ombro{s}", (sl * 0.12, 0, 1.565), OMBRO[sl], "peito")
    osso(f"braco{s}", OMBRO[sl], COTOVELO[sl], "peito")
    osso(f"cotovelo{s}", COTOVELO[sl], MAO[sl] + braco_dir(sl) * 0.03, f"braco{s}")
    osso(f"perna{s}", (sl * 0.1, 0, 0.91), (sl * 0.1, 0, 0.49), "corpo")
    osso(f"joelho{s}", (sl * 0.1, 0, 0.49), (sl * 0.1, 0, 0.07), f"perna{s}")
    osso(f"tornozelo{s}", (sl * 0.1, 0, 0.07), (sl * 0.1, -0.2, 0.04), f"joelho{s}")
bpy.ops.object.mode_set(mode="OBJECT")

# pesos automáticos (calor) e depois as chuteiras presas 100% no tornozelo
bpy.ops.object.select_all(action="DESELECT")
corpo.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
# pesos mais espalhados nas juntas (o ombro não murcha ao levantar o braço), depois somando 1
bpy.ops.object.select_all(action="DESELECT")
corpo.select_set(True)
bpy.context.view_layer.objects.active = corpo
with bpy.context.temp_override(object=corpo, active_object=corpo, selected_objects=[corpo]):
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=2)
    bpy.ops.object.mode_set(mode="OBJECT")
# O meio do tronco é só do peito: o braço (e o ombro auxiliar) não puxa o centro da camisa, senão
# o escudo estica e abre um rasgo entre a gola e o ombro quando o braço sobe. Entre |x| 0.10 e 0.17
# a influência do braço cresce aos poucos, e a deformação fica no ombro.
gr = {g.name: g for g in corpo.vertex_groups}
for v in corpo.data.vertices:
    if v.co.z < 1.0 or v.co.z > 1.75:
        continue
    k = min(1.0, max(0.0, (abs(v.co.x) - 0.10) / 0.07))
    if k >= 1.0:
        continue
    for nome in ("bracoE", "bracoD", "ombroE", "ombroD", "cotoveloE", "cotoveloD"):
        g = gr.get(nome)
        if not g:
            continue
        try:
            w = g.weight(v.index)
        except RuntimeError:
            continue
        if k <= 0:
            g.remove([v.index])
        else:
            g.add([v.index], w * k, "REPLACE")
with bpy.context.temp_override(object=corpo, active_object=corpo, selected_objects=[corpo]):
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
# peças rígidas presas inteiras a um osso: chuteira no tornozelo, gola no peito, punho no braço
grupos = {g.name: g for g in corpo.vertex_groups}
for f in corpo.data.polygons:
    nome = NOMES[f.material_index]
    lado = "E" if f.center.x < 0 else "D"
    osso = {
        "gola": "peito",
        "punho": f"braco{lado}",
        "rosto": "cabeca",
        "sobrancelha": "cabeca",
        "olho": "cabeca",
        "sola": f"tornozelo{lado}",
        "luva": f"cotovelo{lado}",
    }.get(nome)
    if not osso:
        continue
    for vi in f.vertices:
        for g in grupos.values():
            g.remove([vi])
        grupos[osso].add([vi], 1.0, "REPLACE")

# ---- sombra de contato (ambient occlusion) no molde da camisa: o Cycles calcula uma vez onde o
# tecido fica escondido (gola, axilas, laterais) e grava numa imagem; o código multiplica a
# pintura por ela. As outras peças não têm molde: assam num canto do atlas que ninguém usa ----
AO = bpy.data.images.new("ao", 1024, 1024)
for mat in corpo.data.materials:
    mat.use_nodes = True
    no = mat.node_tree.nodes.new("ShaderNodeTexImage")
    no.image = AO
    mat.node_tree.nodes.active = no
cena = bpy.context.scene
cena.world = bpy.data.worlds.new("mundo")  # a cena vazia não tem mundo: sem ele o AO sai todo preto
cena.world.light_settings.distance = (
    0.25  # o alcance da sombra: dobras e axilas, não o corpo inteiro
)
cena.render.engine = "CYCLES"
cena.cycles.device = "CPU"
cena.cycles.samples = 48
cena.render.bake.margin = 8
bpy.ops.object.select_all(action="DESELECT")
corpo.select_set(True)
bpy.context.view_layer.objects.active = corpo
with bpy.context.temp_override(object=corpo, active_object=corpo, selected_objects=[corpo]):
    bpy.ops.object.bake(type="AO")
px = list(AO.pixels)
print("ao: media", sum(px[0::4]) / (len(px) // 4), "alfa", sum(px[3::4]) / (len(px) // 4))
AO.filepath_raw = SAIDA.replace(".glb", "-ao.png")
AO.file_format = "PNG"
AO.save()
for mat in corpo.data.materials:  # o GLB não leva a imagem: ela vai à parte
    mat.use_nodes = False

# ---- forma corretiva do ombro (pose space deformation): com o braço erguido, a pele linear
# achata o deltoide numa reta do pescoço ao braço. Estas formas empurram o ombro para fora e o
# trapézio para cima; o código (boneco-3d.js) as aplica na medida em que o braço passa da
# horizontal.
corpo.shape_key_add(name="Basis", from_mix=False)
for sl, s_ in ((-1, "E"), (1, "D")):
    chave = corpo.shape_key_add(name=f"ombro{s_}", from_mix=False)
    centro = Vector((sl * 0.2, 0, 1.53))
    for v in corpo.data.vertices:
        if v.co.x * sl < 0.08:
            continue
        d = (v.co - centro).length
        if d > 0.16:
            continue
        k = (1 - d / 0.16) ** 2
        # para fora pela normal (volume do deltoide) e um pouco para cima (trapézio, clavícula)
        chave.data[v.index].co = v.co + v.normal * (0.045 * k) + Vector((0, 0, 0.03 * k))

# ---- a barra da camisa ao vento (movimento secundário): a parte de baixo da camisa vai para
# trás e abre um pouco; o código (corpo-novo.js) a aplica pela velocidade do corpo, que atrasa
barra = corpo.shape_key_add(name="barra", from_mix=False)
i_camisa = NOMES.index("camisa")
na_camisa = {vi for f in corpo.data.polygons if f.material_index == i_camisa for vi in f.vertices}
for v in corpo.data.vertices:
    if v.index not in na_camisa or not 0.9 < v.co.z < 1.22 or abs(v.co.x) > 0.3:
        continue
    k = ((1.22 - v.co.z) / 0.27) ** 1.5
    lado = Vector((v.co.x, 0, 0)) * 0.12
    barra.data[v.index].co = v.co + Vector((0, 0.05 * k, -0.01 * k)) + lado * k


# ---- o braço erguido (pose space deformation por delta mush): com o braço acima da cabeça a pele
# linear dobra a junção da manga com o tronco num degrau e afunda a axila (dev 12/12, a festa).
# A forma corretiva sai da própria pose: o braço erguido como no jogo (o osso auxiliar com metade do
# swing e a clavícula subindo, como no corpo-novo.js), o Corrective Smooth alisa só o ombro, e a
# diferença volta ao repouso pela matriz de pele de cada vértice. O código a aplica do braço na
# horizontal até lá em cima.
def pose_cima(sl, alvo):
    pb = {b.name: b for b in rig.pose.bones}
    s_ = "E" if sl < 0 else "D"
    d0 = braco_dir(sl)
    d1 = Vector((sl * alvo[0], alvo[1], alvo[2])).normalized()
    giro = d0.rotation_difference(d1)
    sobe = math.acos(max(-1.0, min(1.0, -d1.z)))

    def em_volta(ponto, rot):
        return Matrix.Translation(ponto) @ rot.to_matrix().to_4x4() @ Matrix.Translation(-ponto)

    pb[f"braco{s_}"].matrix = em_volta(OMBRO[sl], giro) @ pb[f"braco{s_}"].bone.matrix_local
    # a clavícula: gira em volta do esterno até o ombro subir (o mesmo 0.4 por radiano do código)
    esterno = Vector((sl * 0.04, 0, OMBRO[sl].z))
    encolhe = 0.4 * max(0.0, sobe - math.pi / 2)
    cl = None
    for sinal in (1, -1):
        c = em_volta(esterno, Quaternion((0, 1, 0), sinal * encolhe))
        if cl is None or (c @ OMBRO[sl]).z > (cl @ OMBRO[sl]).z:
            cl = c
    meio = Quaternion().slerp(giro, 0.5)
    pb[f"ombro{s_}"].matrix = cl @ em_volta(OMBRO[sl], meio) @ pb[f"ombro{s_}"].bone.matrix_local


def posicoes():
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = corpo.evaluated_get(dg)
    m = ev.to_mesh()
    ps = [v.co.copy() for v in m.vertices]
    ev.to_mesh_clear()
    return ps


nomes_grupos = {g.index: g.name for g in corpo.vertex_groups}
# dois alvos, misturados no código pela direção do braço: "cima", erguido e aberto (a festa),
# e "topo", reto para cima e um pouco para dentro (o levantador da taça)
ALVOS = {"cima": (0.3, -0.1, 1.0), "topo": (-0.15, -0.05, 1.0)}
for (sl, s_), (forma, alvo) in [(lado, a) for lado in ((-1, "E"), (1, "D")) for a in ALVOS.items()]:
    regiao = corpo.vertex_groups.new(name=f"regiao{s_}")
    for v in corpo.data.vertices:
        d = (v.co - OMBRO[sl]).length
        # o ombro e o tronco; o tubo da manga não (o punho é rígido no braço e descolaria dele)
        t = (v.co - OMBRO[sl]).dot(braco_dir(sl)) / 0.29
        manga = min(1.0, max(0.0, (0.1 - t) / 0.08))
        if v.co.x * sl > 0.04 and d < 0.36 and manga > 0:
            regiao.add([v.index], min(1.0, (0.36 - d) / 0.14) * manga, "REPLACE")
    pose_cima(sl, alvo)
    lbs = posicoes()
    cs = corpo.modifiers.new("cs", "CORRECTIVE_SMOOTH")
    cs.iterations = 40
    cs.smooth_type = "LENGTH_WEIGHTED"
    cs.rest_source = "ORCO"
    cs.vertex_group = regiao.name
    liso = posicoes()
    corpo.modifiers.remove(cs)
    pb = {b.name: b for b in rig.pose.bones}
    pele = {n: pb[n].matrix @ pb[n].bone.matrix_local.inverted() for n in pb}
    chave = corpo.shape_key_add(name=f"{forma}{s_}", from_mix=False)
    for v in corpo.data.vertices:
        delta = liso[v.index] - lbs[v.index]
        if delta.length < 5e-4:  # under half a millimetre: invisible, and the GLB stores it sparse
            continue
        m = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
        soma = 0.0
        for g in v.groups:
            nome = nomes_grupos.get(g.group)
            if nome in pele and g.weight > 0:
                m += pele[nome].to_3x3() * g.weight
                soma += g.weight
        if soma <= 0:
            continue
        m = m * (1 / soma)
        chave.data[v.index].co = v.co + m.inverted() @ delta
    for b in rig.pose.bones:
        b.matrix_basis = Matrix()
    corpo.vertex_groups.remove(regiao)

# o nó da malha não pode chamar "corpo", o nome do osso do quadril (o GLTFLoader renomearia um)
corpo.name = "malha"
print(
    "tris", sum(len(p.vertices) - 2 for p in corpo.data.polygons), "verts", len(corpo.data.vertices)
)
# a impressão digital deste script vai no GLB: o teste acusa um GLB que não foi regerado
bpy.context.scene["fonte_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
bpy.ops.export_scene.gltf(
    filepath=SAIDA,
    export_format="GLB",
    export_morph=True,
    export_morph_normal=True,
    use_selection=False,
    export_animations=False,
    export_skins=True,
    export_yup=True,
    export_extras=True,
)
print("ok", SAIDA)
