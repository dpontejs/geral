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
from mathutils import Matrix, Vector

SAIDA = sys.argv[sys.argv.index("--") + 1]
# braços no repouso, rad da vertical: quase em T (a 0.7, a pele não segurava o braço erguido)
ABRE = 1.2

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


# Chuteiras pelo Skin (o corpo vem da malha-base encaixada, corpo-base.obj, e as mãos de
# mao-base.obj, abaixo): cada chuteira do tornozelo ao calcanhar e ao bico.
raizes = []
for sl in (-1, 1):
    t = ponto((sl * 0.1, 0, 0.1), 0.046)
    # o pé: calcanhar atrás, peito do pé e bico à frente
    calc = ponto((sl * 0.1, 0.035, 0.045), 0.042, 0.04)
    pe = ponto((sl * 0.1, -0.07, 0.045), 0.05, 0.042)
    bico = ponto((sl * 0.1, -0.165, 0.035), 0.043, 0.033)
    ligar(t, calc)
    ligar(t, pe, bico)
    raizes.append(t)
# o pescoço: sai de dentro do pescoço da malha-base (cortado abaixo da mandíbula) e entra na cabeça
pescoco = ponto((0, 0, 1.56), 0.074, 0.072)
nuca = ponto((0, 0, 1.76), 0.066, 0.064)
ligar(pescoco, nuca)
raizes.append(pescoco)

malha = bpy.data.meshes.new("extremos")
malha.from_pydata([p for p, _, _ in pts], arestas, [])
extremos = bpy.data.objects.new("extremos", malha)
bpy.context.collection.objects.link(extremos)
bpy.context.view_layer.objects.active = extremos
extremos.select_set(True)
skin = extremos.modifiers.new("skin", "SKIN")
skin.use_smooth_shade = True
for i, (_, rx, ry) in enumerate(pts):
    extremos.data.skin_vertices[0].data[i].radius = (rx, ry)
for r in raizes:
    extremos.data.skin_vertices[0].data[r].use_root = True
sub = extremos.modifiers.new("sub", "SUBSURF")
sub.levels = 2
bpy.ops.object.modifier_apply(modifier="skin")
bpy.ops.object.modifier_apply(modifier="sub")

# ---- o corpo: a malha-base humana (Human Base Meshes, Blender Studio, CC0) encaixada nas juntas
# deste boneco por encaixar_corpo.py. É ela que tem a topologia de deformação: anéis concentrados
# nas juntas e a axila (o Skin fazia o braço nascer de um anel só: um buraco embaixo da manga).
CORPO_BASE = Path(__file__).with_name("corpo-base.obj")
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.wm.obj_import(filepath=str(CORPO_BASE), forward_axis="Y", up_axis="Z")
corpo = bpy.context.selected_objects[0]
corpo.name = "corpo"
while corpo.data.uv_layers:  # o molde é o deste script (abaixo), nunca o da malha-base
    corpo.data.uv_layers.remove(corpo.data.uv_layers[0])
extremos.select_set(True)
bpy.context.view_layer.objects.active = corpo
bpy.ops.object.join()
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
# os cortes atravessam a malha densa e deixam lascas (faces de área quase nula, vértices quase
# coincidentes): com elas o cálculo dos pesos por calor não converge e a malha fica sem peso
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-4)
# a boca do antebraço: o corte da malha-base é em dente de serra. Corta reto antes do punho e deixa
# aberto: a mão é costurada ali (abaixo), com o pulso entre os dois anéis
BOCA = 0.49  # do ombro, ao longo do braço
for sl in (-1, 1):
    faces = [f for f in bm.faces if f.calc_center_median().x * sl > 0.3]
    geo = (
        list({v for f in faces for v in f.verts})
        + list({e for f in faces for e in f.edges})
        + faces
    )
    d = braco_dir(sl)
    bmesh.ops.bisect_plane(
        bm, geom=geo, plane_co=OMBRO[sl] + d * BOCA, plane_no=d, clear_outer=True
    )
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(corpo.data)
bm.free()


# O braço da malha-base não está no eixo dos ossos: de 12 cm do ombro ao cotovelo ele sobe ~15°
# acima do eixo e o antebraço passa 5-6 cm acima dele, paralelo. Erguido, a pele vinha torta (o
# braço para dentro, o antebraço para fora: o cotovelo apontando para a cabeça, dev 13/12). Cada
# anel desliza, sem mudar de forma, até o centro (o da caixa: a média puxa para onde há mais
# vértices) cair no eixo; até 12 cm do ombro nada muda (a cava e a axila ficam).
def centro_do_anel(sl, t, folga=0.006):
    d = braco_dir(sl)
    anel = [
        r - d * r.dot(d)
        for r in (v.co - OMBRO[sl] for v in corpo.data.vertices if v.co.x * sl > 0.25)
        if abs(r.dot(d) - t) < folga and (r - d * r.dot(d)).length < 0.13
    ]
    return Vector([(max(r[i] for r in anel) + min(r[i] for r in anel)) / 2 for i in range(3)])


for sl in (-1, 1):
    d = braco_dir(sl)
    ts = [0.12 + 0.03 * k for k in range(13)]  # até a boca (0.48)
    cs = [centro_do_anel(sl, t) for t in ts]
    cs = [cs[0], *((a + b + c) / 3 for a, b, c in zip(cs, cs[1:], cs[2:], strict=False)), cs[-1]]
    cs = [c - cs[0] for c in cs]  # a 12 cm, nenhum deslize

    def desvio(t, ts=ts, cs=cs):
        if t <= ts[0]:
            return Vector()
        for t0, t1, c0, c1 in zip(ts, ts[1:], cs, cs[1:], strict=False):
            if t <= t1:
                return c0.lerp(c1, (t - t0) / (t1 - t0))
        return cs[-1]

    for v in corpo.data.vertices:
        r = v.co - OMBRO[sl]
        if v.co.x * sl > 0.25 and (r - d * r.dot(d)).length < 0.13:
            v.co -= desvio(r.dot(d))

botas = []  # (o pé agora é da própria malha da perna)


# ---- frisos com volume: gola, punhos e barra. Cada anel é medido na malha (o raio do corpo onde
# ele assenta), para encaixar justo; no código eles vestem a cor do friso pintado no molde ----
def raio_no_plano(co, no, perto=0.012, alcance=0.3):
    """O corte da malha pelo plano (co, no): os raios (largura, profundidade) e o centro. O centro
    é o da seção de verdade (o braço da malha-base não passa exatamente pelo eixo do osso)."""
    co, no = Vector(co), Vector(no).normalized()
    eixo_y = Vector((0, 1, 0)) - no * no.y
    eixo_y.normalize()
    eixo_x = eixo_y.cross(no)
    pts = [
        v.co
        for v in corpo.data.vertices
        if abs((v.co - co).dot(no)) < perto and (v.co - co).length < alcance
    ]
    centro = sum(pts, Vector()) / len(pts)
    centro -= no * (centro - co).dot(no)  # no plano do corte
    xs = [abs((p - centro).dot(eixo_x)) for p in pts]
    ys = [abs((p - centro).dot(eixo_y)) for p in pts]
    return max(xs), max(ys), centro


aneis = []


def anel(nome, co, no, grosso, folga=0.006, tombo=0.0, nseg=32, nmin=6, alcance=0.3):
    """Um friso: tubo de raio `grosso` em volta do corte (co, no), com a forma medida da malha.
    `tombo` inclina o anel em torno de x (a gola desce na frente).
    Malha montada à mão (sem operador)."""
    rx, ry, co = raio_no_plano(co, no, alcance=alcance)
    no = Vector(no).normalized()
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
# (o punho é pintado no molde, corpo-novo.js: um anel rígido não acompanha a ponta da manga)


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

# ---- as mãos: a mão estilizada da Human Base Meshes (encaixar_mao.py), costurada na boca do
# antebraço numa pele só. Peça separada enfiada no antebraço, a emenda aparecia: duas superfícies
# se cruzando, cada uma com a sua luz (dev 13/12). Agora o domo do pulso da mão sai e os dois anéis
# se ligam por anéis suavizados (bridge edge loops), que afinam do antebraço à mão
MAO_BASE = Path(__file__).with_name("mao-base.obj")
MAO_EM = 0.51  # o pulso da mão, do ombro ao longo do braço (o antebraço acaba em BOCA)


def centro_da_boca(sl):
    """O desvio do centro da boca do antebraço (o anel do corte) para o eixo do braço: a malha
    passa 2-3 cm acima dele (um filtro de raio cortava parte do anel: o centro saía 3,5 cm fora)."""
    d = braco_dir(sl)
    anel = [
        v.co - OMBRO[sl]
        for v in corpo.data.vertices
        if v.co.x * sl > 0.3 and abs((v.co - OMBRO[sl]).dot(d) - BOCA) < 0.003
    ]
    c = sum(anel, Vector()) / len(anel)
    return c - d * c.dot(d)


def borda(bm, sl, t0):
    """As arestas de borda do braço `sl` no anel a t0 do ombro."""
    d = braco_dir(sl)
    return [
        e
        for e in bm.edges
        if e.is_boundary
        and e.verts[0].co.x * sl > 0.3
        and abs(((e.verts[0].co + e.verts[1].co) / 2 - OMBRO[sl]).dot(d) - t0) < 0.02
    ]


def contorno(pontos, centro, d):
    """O raio do anel `pontos` em volta de `centro` por ângulo (perpendicular a d), interpolado."""
    a = d.orthogonal().normalized()
    b = d.cross(a)
    amostras = sorted(
        (
            math.atan2((p - centro).dot(b), (p - centro).dot(a)),
            (p - centro - d * (p - centro).dot(d)).length,
        )
        for p in pontos
    )
    amostras = (
        [(f - 2 * math.pi, r) for f, r in amostras[-1:]]
        + amostras
        + [(f + 2 * math.pi, r) for f, r in amostras[:1]]
    )

    def raio(p):
        f = math.atan2((p - centro).dot(b), (p - centro).dot(a))
        for (f0, r0), (f1, r1) in zip(amostras, amostras[1:], strict=False):
            if f0 <= f <= f1:
                return r0 + (r1 - r0) * (f - f0) / max(f1 - f0, 1e-9)
        return amostras[0][1]

    return raio


def afinar_antebraco(sl, m):
    """O antebraço (redondo, 10 cm na boca) afina do cotovelo à boca, ângulo a ângulo, até o
    contorno da boca da mão (6,8 x 5,8): largo até a boca, a ponte virava para dentro de uma vez
    e o pulso ficava um degrau; afinando só nos últimos 10 cm, sobrava um calombo (dev 13/12)."""
    d = braco_dir(sl)
    centro = OMBRO[sl] + d * BOCA + centro_da_boca(sl)
    bm = bmesh.new()
    bm.from_mesh(m)
    mao = contorno([v.co for v in bm.verts if v.is_boundary], centro, d)
    bm.free()
    perto = [
        v
        for v in corpo.data.vertices
        if v.co.x * sl > 0.3
        and BOCA - 0.175 < (v.co - OMBRO[sl]).dot(d)
        and (v.co - centro - d * (v.co - centro).dot(d)).length < 0.12
    ]
    boca = contorno([v.co for v in perto if (v.co - OMBRO[sl]).dot(d) > BOCA - 0.003], centro, d)
    for v in perto:
        t = (v.co - OMBRO[sl]).dot(d)
        k = min(1.0, max(0.0, (t - (BOCA - 0.17)) / 0.17))
        k = k * k * (3 - 2 * k)
        eixo = centro + d * (v.co - centro).dot(d)
        r = v.co - eixo
        v.co = eixo + r * (1 + k * (mao(v.co) / boca(v.co) - 1))


for sl in (-1, 1):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.obj_import(filepath=str(MAO_BASE), forward_axis="Y", up_axis="Z")
    o = bpy.context.selected_objects[0]
    m = o.data
    while m.uv_layers:
        m.uv_layers.remove(m.uv_layers[0])
    # 10% maior: com a base da malha ficava pequena para o antebraço cartum; com 30%, gigante
    m.transform(Matrix.Scale(1.1, 4))
    if sl < 0:  # a mão da base é a esquerda do jogador (+x): a outra é o espelho
        m.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
        m.flip_normals()
    d = braco_dir(sl)
    R = Vector((0, 0, -1)).rotation_difference(d).to_matrix().to_4x4()  # do braço caído ao repouso
    origem = OMBRO[sl] + d * MAO_EM + centro_da_boca(sl)
    m.transform(Matrix.Translation(origem) @ R)
    bm = bmesh.new()
    bm.from_mesh(m)
    bmesh.ops.bisect_plane(  # o domo do pulso sai: fica a boca da mão, já com a seção cheia
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=origem + d * 0.005,
        plane_no=d,
        clear_inner=True,
    )
    bm.to_mesh(m)
    bm.free()
    for f in m.polygons:
        f.use_smooth = True
    afinar_antebraco(sl, m)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    corpo.select_set(True)
    bpy.context.view_layer.objects.active = corpo
    bpy.ops.object.join()
    # o pulso: 3 anéis da boca do antebraço à da mão, curvados pela superfície dos dois lados
    with bpy.context.temp_override(object=corpo, active_object=corpo):
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(corpo.data)
        for g in (bm.verts, bm.edges, bm.faces):
            for x in g:
                x.select = False
        for e in borda(bm, sl, BOCA) + borda(bm, sl, MAO_EM + 0.005):
            e.select = True
        bmesh.update_edit_mesh(corpo.data)
        bpy.ops.mesh.bridge_edge_loops(
            number_cuts=3, interpolation="SURFACE", smoothness=0.5, profile_shape_factor=0
        )
        bpy.ops.object.mode_set(mode="OBJECT")

# (a barra na cintura virou boia: barra de camisa é plana, fica só o corte do material)

# ---- acabamento: travas sob a sola e o punho de velcro da luva (o código o esconde no jogador de
# linha) ----
for sl in (-1, 1):
    for y in (0.03, -0.02, -0.075, -0.13):  # do calcanhar ao bico, dois a dois
        for dx in (-0.022, 0.022):
            elipsoide("sola", (sl * 0.1 + dx, y, 0.006), (0.009, 0.009, 0.009), seg=6, aneis_=4)
    # a luva do goleiro é a própria mão (corpo-novo.js: o material das luvas e o osso 20% maior);
    # aqui só o punho de velcro, abraçando o pulso onde ele afina
    d = braco_dir(sl)
    anel("luva", PUNHO[sl] - d * 0.015, d, 0.009, folga=0.002, nseg=16, nmin=4, alcance=0.09)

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
        # depois da cava e perto do eixo do braço (a axila é do tronco); do cotovelo em diante
        # o tronco já está longe, e o cotovelo da malha-base sai até ~0,15 m do eixo
        if t > 0.02 and perto < (0.12 if t < 0.25 else 0.18):
            return sl, t
    return None


def zona(c):
    br = no_braco(c)
    if br:
        _, t = br
        return (
            "camisa" if t < 0.17 else ("mao" if t > 0.5 else "antebraco")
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
# os pesos saem por calor de uma cópia só da pele (antes de juntar gola, punhos, rosto, luvas e
# travas): essas peças atravessam a pele, e com elas o calor não converge (o braço ficava preso
# ao peito). Depois a malha toda os recebe por proximidade.
pele = corpo.copy()
pele.data = corpo.data.copy()
pele.name = "pele"
bpy.context.collection.objects.link(pele)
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
bpy.ops.object.parent_set(type="ARMATURE_NAME")  # os grupos com os nomes dos ossos, vazios
bpy.ops.object.select_all(action="DESELECT")
pele.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
sem_peso = sum(1 for v in pele.data.vertices if not v.groups)
assert sem_peso == 0, f"{sem_peso} vértices da pele sem peso: o calor não convergiu"
dt = corpo.modifiers.new("pesos", "DATA_TRANSFER")
dt.object = pele
dt.use_vert_data = True
dt.data_types_verts = {"VGROUP_WEIGHTS"}
dt.vert_mapping = "POLYINTERP_NEAREST"
dt.layers_vgroup_select_src = "ALL"
dt.layers_vgroup_select_dst = "NAME"
bpy.context.view_layer.objects.active = corpo
with bpy.context.temp_override(object=corpo, active_object=corpo):
    bpy.ops.object.modifier_move_to_index(modifier="pesos", index=0)
    bpy.ops.object.modifier_apply(modifier="pesos")
bpy.data.objects.remove(pele)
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
# Torção no antebraço (twist joints): o código tira a torção do braço (ela afinava a manga na
# emenda com o tronco) e a devolve aqui, aos poucos, do cotovelo (nenhuma) à mão (toda), como a
# pronação do antebraço. O peso do cotovelo se reparte em 4 estações ao longo do antebraço.
# Os ossos de torção ficam no centro de verdade do antebraço, que passa 2-3 cm acima do eixo do
# cotovelo: girando em volta do eixo, a ponta do antebraço saía de lado e ele entortava.
TORCAO = ("cotovelo", "torcao1", "torcao2", "mao")


def centro(sl, origem, t0, pecas, raio):
    """O centro de verdade da seção do braço a t0 de `origem` (a malha passa fora do eixo)."""
    eixo, soma, n = braco_dir(sl), Vector(), 0
    for f in corpo.data.polygons:
        if NOMES[f.material_index] not in pecas or f.center.x * sl < 0.2:
            continue
        for vi in f.vertices:
            d = corpo.data.vertices[vi].co - origem
            t = d.dot(eixo)
            if abs(t - t0) < 0.02 and (d - eixo * t).length < raio:
                soma, n = soma + d - eixo * t, n + 1
    return origem + eixo * t0 + soma / n


def repartir(sl, s, nomes, origem, comprimento):
    """O peso do primeiro osso se reparte, ao longo do braço, entre as 4 estações de `nomes`."""
    grupos_ = {g.name: g for g in corpo.vertex_groups}
    estacoes = [grupos_.get(f"{n}{s}") or corpo.vertex_groups.new(name=f"{n}{s}") for n in nomes]
    eixo = braco_dir(sl)
    for v in corpo.data.vertices:
        try:
            w = estacoes[0].weight(v.index)
        except RuntimeError:
            continue
        f = min(3.0, max(0.0, (v.co - origem).dot(eixo) / comprimento * 3))
        i = min(2, int(f))
        estacoes[0].remove([v.index])
        estacoes[i].add([v.index], w * (i + 1 - f), "ADD")
        estacoes[i + 1].add([v.index], w * (f - i), "ADD")


# Torção também no braço (upperarm twist): ela cresce de nenhuma no ombro (na emenda com o tronco
# afinava a manga) a toda no cotovelo, onde a ponta do cotovelo tem de ficar do lado em que ele
# dobra (com a torção toda no antebraço, o braço parecia dobrar para trás, dev 13/12)
UMERO = ("braco", "umero1", "umero2", "cotovelo")
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for sl, s in ((-1, "E"), (1, "D")):
    comprimento = (COTOVELO[sl] - OMBRO[sl]).length
    for i, nome in enumerate(UMERO[1:3], 1):
        c = centro(sl, OMBRO[sl], comprimento * i / 3, ("camisa", "antebraco"), 0.1)
        osso(f"{nome}{s}", c, c + braco_dir(sl) * 0.06, f"{UMERO[i - 1]}{s}")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.objects.active = corpo
for sl, s in ((-1, "E"), (1, "D")):
    repartir(sl, s, UMERO, OMBRO[sl], (COTOVELO[sl] - OMBRO[sl]).length)
gr = {g.name: g for g in corpo.vertex_groups}

bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for sl, s in ((-1, "E"), (1, "D")):
    comprimento = (PUNHO[sl] - COTOVELO[sl]).length
    for i, nome in enumerate(TORCAO[1:], 1):
        c = centro(sl, COTOVELO[sl], comprimento * i / 3, ("antebraco", "mao"), 0.09)
        osso(f"{nome}{s}", c, c + braco_dir(sl) * 0.06, f"{TORCAO[i - 1]}{s}")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.objects.active = corpo
for sl, s in ((-1, "E"), (1, "D")):
    repartir(sl, s, TORCAO, COTOVELO[sl], (PUNHO[sl] - COTOVELO[sl]).length)
# peças rígidas presas inteiras a um osso: chuteira no tornozelo, gola no peito (o punho não: ele
# leva os pesos da pele por baixo, e se deforma junto com a ponta da manga)
grupos = {g.name: g for g in corpo.vertex_groups}
for f in corpo.data.polygons:
    nome = NOMES[f.material_index]
    lado = "E" if f.center.x < 0 else "D"
    osso = {
        "gola": "peito",
        "rosto": "cabeca",
        "sobrancelha": "cabeca",
        "olho": "cabeca",
        "sola": f"tornozelo{lado}",
        "luva": f"mao{lado}",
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

corpo.shape_key_add(name="Basis", from_mix=False)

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


# (as formas corretivas do ombro do corpo antigo saíram: com a axila da malha-base elas só
# amassavam a camisa nas costas com o braço erguido)
# o nó da malha não pode chamar "corpo", o nome do osso do quadril (o GLTFLoader renomearia um)
corpo.name = "malha"
print(
    "tris", sum(len(p.vertices) - 2 for p in corpo.data.polygons), "verts", len(corpo.data.vertices)
)
# a impressão digital do script e da malha-base vai no GLB: o teste acusa um GLB não regerado
bpy.context.scene["fonte_sha256"] = hashlib.sha256(
    Path(__file__).read_bytes() + CORPO_BASE.read_bytes() + MAO_BASE.read_bytes()
).hexdigest()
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
