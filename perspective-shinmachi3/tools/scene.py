# -*- coding: utf-8 -*-
"""世田谷区新町3丁目 A/B区画（等分割）外観パース — Blender (Cycles) シーン生成

座標系: X = 東（道路から敷地奥へ）, Y = 北, Z = 上。単位 m。
道路境界線 X = 0、私道（幅3.7m）は X ∈ [-3.7, 0]。
B区画（南）Y ∈ [0, 5.39]、A区画（北）Y ∈ [5.39, 10.69]、奥行 14.3m。

建物（原本間取り図 S=1/100 より）:
  2F 外壁 12,740 × 4,150、1F は同じ外形で西端に車庫・玄関ポーチ。
  2F 西側にバルコニー 810。道路境界から建物（2F外壁）まで約 940。
  高度地区（第一種：北側 5m + 0.6L）に合わせ、北下がりの片流れ屋根。
  車庫はビルトイン化（シャッター付き、1F外壁ライン上）。
"""
import bpy, bmesh, math, random, sys, os, time
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
A = dict(a.split('=', 1) for a in argv)
RES_X = int(A.get('w', 960)); RES_Y = int(A.get('h', 520))
SAMPLES = int(A.get('s', 32)); OUT = A.get('out', '/tmp/out.png')
CLAY = A.get('clay', '0') == '1'
CAM = A.get('cam', 'main')
CAR_PATH = A.get('car', '')
EXPOSURE = float(A.get('ev', '0'))
TIME = A.get('time', 'dusk')
CL_LO = float(A.get('cl_lo', '0.38')); CL_HI = float(A.get('cl_hi', '0.7')); CL_SZ = float(A.get('cl_sz', '6.0'))
BLEND = A.get('blend', '')
BORDER = A.get('border', '')   # x0,x1,y0,y1（0-1, 下が0）: 部分レンダリング
SKYONLY = A.get('skyonly', '0') == '1'
FILL = float(A.get('fill', '0')); SKY_EL = float(A.get('skyel', '-2.2'))
LOFT = A.get('loft', '1') == '1'   # 0: ロフトなし
SENSOR = A.get('sensor', '')       # 横のセンサー幅 mm（既定 36。小さくすると画角が狭まる＝別の縦横比で同じ大きさに収める用）
SHIFT_X = A.get('sx', ''); SHIFT_Y = A.get('sy', '')   # レンズシフト（既定はカメラごとの値）

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
COL = scene.collection

# ------------------------------------------------------------------ helpers

def link(ob):
    COL.objects.link(ob)
    return ob


def fix_normals(me):
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()


def mesh_obj(name, verts, faces, mat=None, parent=None, recalc=False, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate(); me.update()
    if recalc:
        fix_normals(me)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    if mat is not None:
        me.materials.append(mat)
    link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def box(name, x0, x1, y0, y1, z0, z1, mat, parent=None):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return mesh_obj(name, v, f, mat, parent)


def prism_x(name, poly, x0, x1, mat, parent=None):
    """YZ 平面の多角形を X 方向に押し出す"""
    n = len(poly)
    v = [(x0, y, z) for y, z in poly] + [(x1, y, z) for y, z in poly]
    f = [tuple(range(n)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    return mesh_obj(name, v, f, mat, parent, recalc=True)


def quad(name, pts, mat, parent=None):
    return mesh_obj(name, pts, [tuple(range(len(pts)))], mat, parent)


def boolean_cut(ob, cutters):
    for i, c in enumerate(cutters):
        c.hide_render = True
        c.display_type = 'WIRE'
        mod = ob.modifiers.new(f'cut{i}', 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'
        mod.object = c


def kelvin_rgb(k):
    t = k / 100.0
    if t <= 66:
        r = 255; g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255
    def lin(c):
        c = max(0.0, min(255.0, c)) / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    rgb = [lin(r), lin(g), lin(b)]
    m = max(rgb)
    return tuple(c / m for c in rgb)

# ------------------------------------------------------------------ materials

MATS = {}


def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    MATS[name] = m
    return m, nt, out


def P(nt, color, rough=0.5, metal=0.0, **kw):
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return b


def ramp(nt, fac, stops):
    r = nt.nodes.new('ShaderNodeValToRGB')
    el = r.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
    el[1].position, el[1].color = stops[-1][0], (*stops[-1][1], 1)
    for pos, col in stops[1:-1]:
        e = el.new(pos); e.color = (*col, 1)
    nt.links.new(fac, r.inputs['Fac'])
    return r


def noise(nt, vec, scale, detail=4.0, rough=0.5, distortion=0.0):
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail
    n.inputs['Roughness'].default_value = rough
    n.inputs['Distortion'].default_value = distortion
    if vec is not None:
        nt.links.new(vec, n.inputs['Vector'])
    return n


def bump(nt, height, strength, distance, normal=None):
    b = nt.nodes.new('ShaderNodeBump')
    b.inputs['Strength'].default_value = strength
    b.inputs['Distance'].default_value = distance
    nt.links.new(height, b.inputs['Height'])
    if normal is not None:
        nt.links.new(normal, b.inputs['Normal'])
    return b


def math_node(nt, op, a, b=None, clamp=False):
    m = nt.nodes.new('ShaderNodeMath'); m.operation = op; m.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    return m.outputs[0]


def texco(nt):
    return nt.nodes.new('ShaderNodeTexCoord').outputs['Object']


def scaled_vec(nt, vec, sx, sy, sz):
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (sx, sy, sz)
    nt.links.new(vec, mp.inputs['Vector'])
    return mp.outputs[0]


def mat_simple(name, color, rough=0.5, metal=0.0, **kw):
    m, nt, out = new_mat(name)
    b = P(nt, color, rough, metal, **kw)
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_plaster(name, color, var=0.04):
    m, nt, out = new_mat(name)
    tc = texco(nt)
    n1 = noise(nt, tc, 1.2, 3)
    c = ramp(nt, n1.outputs['Fac'], [(0.3, tuple(max(0, x * (1 - var)) for x in color)),
                                       (0.7, tuple(min(1, x * (1 + var)) for x in color))])
    n2 = noise(nt, tc, 55, 10, 0.65)
    n3 = noise(nt, tc, 6, 6, 0.6)
    h = math_node(nt, 'ADD', n2.outputs['Fac'], math_node(nt, 'MULTIPLY', n3.outputs['Fac'], 0.6))
    b = P(nt, color, 0.88)
    nt.links.new(c.outputs[0], b.inputs['Base Color'])
    bp = bump(nt, h, 0.12, 0.004)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_wall_aged(name, color, var=0.035, streak=0.1, grime=0.16):
    """隣家の吹付け外壁: 色むら + 雨だれ（縦に伸びた汚れ）+ 足元の汚れ + 細かい凹凸"""
    m, nt, out = new_mat(name)
    tc = texco(nt)
    n1 = noise(nt, tc, 1.2, 3)
    c = ramp(nt, n1.outputs['Fac'], [(0.3, tuple(max(0, x * (1 - var)) for x in color)),
                                       (0.7, tuple(min(1, x * (1 + var)) for x in color))])
    ns = noise(nt, scaled_vec(nt, tc, 9.0, 9.0, 0.45), 1.0, 3, 0.55)
    sm = nt.nodes.new('ShaderNodeMapRange'); sm.inputs['From Min'].default_value = 0.52
    sm.inputs['From Max'].default_value = 0.78
    nt.links.new(ns.outputs['Fac'], sm.inputs['Value'])
    st = math_node(nt, 'MULTIPLY', sm.outputs[0], streak)
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc, sep.inputs[0])
    gm = nt.nodes.new('ShaderNodeMapRange'); gm.inputs['From Min'].default_value = 0.0
    gm.inputs['From Max'].default_value = 0.8; gm.inputs['To Min'].default_value = 1.0; gm.inputs['To Max'].default_value = 0.0
    nt.links.new(sep.outputs[2], gm.inputs['Value'])
    gn = noise(nt, tc, 4.0, 4)
    g = math_node(nt, 'MULTIPLY', gm.outputs[0], math_node(nt, 'MULTIPLY', gn.outputs['Fac'], 2 * grime))
    dirt = math_node(nt, 'ADD', st, g, clamp=True)
    avg = sum(color) / 3
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    nt.links.new(dirt, mx.inputs[0]); nt.links.new(c.outputs[0], mx.inputs[6])
    mx.inputs[7].default_value = (*[(0.7 * x + 0.3 * avg) * 0.55 for x in color], 1)
    n2 = noise(nt, tc, 70, 10, 0.65)
    n3 = noise(nt, tc, 7, 6, 0.6)
    h = math_node(nt, 'ADD', n2.outputs['Fac'], math_node(nt, 'MULTIPLY', n3.outputs['Fac'], 0.5))
    b = P(nt, color, 0.9)
    nt.links.new(mx.outputs[2], b.inputs['Base Color'])
    bp = bump(nt, h, 0.14, 0.004)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_frost(name, glow=0.0, kelvin=3000):
    """すりガラス: 拡散透過 + フレネル反射（点灯時は内側から発光）"""
    m, nt, out = new_mat(name)
    tl = nt.nodes.new('ShaderNodeBsdfTranslucent'); tl.inputs[0].default_value = (0.7, 0.71, 0.71, 1)
    gl = P(nt, (1, 1, 1), 0.05, 1.0)
    fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.52
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(fr.outputs[0], mx.inputs[0]); nt.links.new(tl.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2])
    last = mx
    if glow > 0:
        e = nt.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = (*kelvin_rgb(kelvin), 1)
        e.inputs[1].default_value = glow
        ad = nt.nodes.new('ShaderNodeAddShader')
        nt.links.new(mx.outputs[0], ad.inputs[0]); nt.links.new(e.outputs[0], ad.inputs[1]); last = ad
    nt.links.new(last.outputs[0], out.inputs[0])
    return m


def mat_ribbed(name, color, pitch=0.12):
    """ガルバリウム角波（縦張り）: リブは (x + y) 方向に並ぶ"""
    m, nt, out = new_mat(name)
    tc = texco(nt)
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc, sep.inputs[0])
    s = math_node(nt, 'ADD', sep.outputs[0], sep.outputs[1])
    s = math_node(nt, 'DIVIDE', s, pitch)
    fr = math_node(nt, 'FRACT', s)
    # 台形リブ: 0..1 の中で 0.15-0.35 が山
    tri = math_node(nt, 'PINGPONG', math_node(nt, 'MULTIPLY', fr, 2.0), 1.0)
    sm = nt.nodes.new('ShaderNodeMapRange'); sm.inputs['From Min'].default_value = 0.25
    sm.inputs['From Max'].default_value = 0.55
    nt.links.new(tri, sm.inputs['Value'])
    n1 = noise(nt, tc, 0.8, 2)
    c = ramp(nt, n1.outputs['Fac'], [(0.3, tuple(x * 0.9 for x in color)), (0.7, tuple(x * 1.12 for x in color))])
    b = P(nt, color, 0.42, 0.55)
    nt.links.new(c.outputs[0], b.inputs['Base Color'])
    bp = bump(nt, sm.outputs[0], 0.55, 0.012)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_stone_tile(name, c1, c2, mortar=(0.1, 0.1, 0.1), w=0.6, h=0.15, rough=0.75, offset=0.5, mortar_size=0.006):
    """割肌調の横長タイル。前面 (y,z)・側面 (x,z) どちらでも横目地になるよう (x+y, z) を使う"""
    m, nt, out = new_mat(name)
    tc = texco(nt)
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc, sep.inputs[0])
    u = math_node(nt, 'ADD', sep.outputs[0], sep.outputs[1])
    cmb = nt.nodes.new('ShaderNodeCombineXYZ')
    nt.links.new(u, cmb.inputs[0]); nt.links.new(sep.outputs[2], cmb.inputs[1])
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = offset; br.offset_frequency = 2
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Brick Width'].default_value = w
    br.inputs['Row Height'].default_value = h
    br.inputs['Mortar Size'].default_value = mortar_size
    br.inputs['Mortar Smooth'].default_value = 0.2
    br.inputs['Color1'].default_value = (*c1, 1)
    br.inputs['Color2'].default_value = (*c2, 1)
    br.inputs['Mortar'].default_value = (*mortar, 1)
    br.inputs['Bias'].default_value = 0.0
    nt.links.new(cmb.outputs[0], br.inputs['Vector'])
    n = noise(nt, tc, 18, 8, 0.7)
    n2 = noise(nt, tc, 3, 4, 0.5)
    col = nt.nodes.new('ShaderNodeMix'); col.data_type = 'RGBA'; col.blend_type = 'MULTIPLY'
    col.inputs[0].default_value = 0.35
    nt.links.new(br.outputs['Color'], col.inputs[6]); nt.links.new(n2.outputs['Color'], col.inputs[7])
    b = P(nt, c1, rough)
    nt.links.new(col.outputs[2], b.inputs['Base Color'])
    hgt = math_node(nt, 'SUBTRACT', math_node(nt, 'MULTIPLY', n.outputs['Fac'], 0.5),
                    math_node(nt, 'MULTIPLY', br.outputs['Fac'], 0.8))
    bp = bump(nt, hgt, 0.6, 0.01)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_tile_floor(name, c1, c2, size=0.6, rough=0.3):
    m, nt, out = new_mat(name)
    tc = texco(nt)
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = 0.0
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Brick Width'].default_value = size
    br.inputs['Row Height'].default_value = size
    br.inputs['Mortar Size'].default_value = 0.004
    br.inputs['Color1'].default_value = (*c1, 1)
    br.inputs['Color2'].default_value = (*c2, 1)
    br.inputs['Mortar'].default_value = (0.05, 0.05, 0.05, 1)
    nt.links.new(tc, br.inputs['Vector'])
    n = noise(nt, tc, 9, 6, 0.6)
    b = P(nt, c1, rough)
    rr = ramp(nt, n.outputs['Fac'], [(0.35, (rough * 0.7,) * 3), (0.65, (rough * 1.5,) * 3)])
    nt.links.new(rr.outputs[0], b.inputs['Roughness'])
    nt.links.new(br.outputs['Color'], b.inputs['Base Color'])
    bp = bump(nt, math_node(nt, 'MULTIPLY', br.outputs['Fac'], -1.0), 0.4, 0.004)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_wood(name, light, dark, axis='Z', rough=0.55, grooves=None):
    """木目: axis 方向に伸びるストリーク。grooves=(軸, ピッチ) で目地溝"""
    m, nt, out = new_mat(name)
    tc = texco(nt)
    s = {'X': (0.15, 6, 6), 'Y': (6, 0.15, 6), 'Z': (6, 6, 0.15)}[axis]
    v = scaled_vec(nt, tc, *s)
    n = noise(nt, v, 14, 6, 0.55, distortion=1.5)
    n2 = noise(nt, v, 2.5, 3, 0.5)
    mix = math_node(nt, 'ADD', math_node(nt, 'MULTIPLY', n.outputs['Fac'], 0.7),
                    math_node(nt, 'MULTIPLY', n2.outputs['Fac'], 0.3))
    c = ramp(nt, mix, [(0.35, dark), (0.5, tuple((a + b) / 2 for a, b in zip(light, dark))), (0.68, light)])
    b = P(nt, light, rough)
    hgt = math_node(nt, 'MULTIPLY', n.outputs['Fac'], 0.3)
    if grooves:
        gax, pitch = grooves
        sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc, sep.inputs[0])
        comp = sep.outputs['XYZ'.index(gax)]
        fr = math_node(nt, 'FRACT', math_node(nt, 'DIVIDE', comp, pitch))
        d = math_node(nt, 'MINIMUM', fr, math_node(nt, 'SUBTRACT', 1.0, fr))
        g = math_node(nt, 'GREATER_THAN', d, 0.012 / pitch)
        hgt = math_node(nt, 'ADD', hgt, g)
        cm = nt.nodes.new('ShaderNodeMix'); cm.data_type = 'RGBA'; cm.blend_type = 'MULTIPLY'
        nt.links.new(math_node(nt, 'SUBTRACT', 1.0, g), cm.inputs[0])
        nt.links.new(c.outputs[0], cm.inputs[6]); cm.inputs[7].default_value = (0.25, 0.25, 0.25, 1)
        nt.links.new(cm.outputs[2], b.inputs['Base Color'])
    else:
        nt.links.new(c.outputs[0], b.inputs['Base Color'])
    bp = bump(nt, hgt, 0.25, 0.004)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_glass(name, tint=(0.9, 0.95, 0.94), refl=1.0):
    """薄板ガラス: 透過 + フレネル反射（厚みなしでも屈折ズレが出ない）"""
    m, nt, out = new_mat(name)
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.inputs[0].default_value = (*tint, 1)
    gl = P(nt, (1, 1, 1), 0.02, 1.0)
    fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.52
    fac = math_node(nt, 'MULTIPLY', fr.outputs[0], refl, clamp=True)
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(fac, mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    try:
        m.surface_render_method = 'DITHERED'
    except Exception:
        pass
    return m


def mat_emit(name, kelvin, strength, color=None):
    m, nt, out = new_mat(name)
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (*(color or kelvin_rgb(kelvin)), 1)
    e.inputs['Strength'].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def mat_sheer(name, kelvin=2900, glow=0.0, base=(0.85, 0.82, 0.76)):
    """レースカーテン: 半透明 + 拡散透過（室内光で柔らかく光る）"""
    m, nt, out = new_mat(name)
    col = kelvin_rgb(kelvin)
    tl = nt.nodes.new('ShaderNodeBsdfTranslucent'); tl.inputs[0].default_value = (*[0.9 * c for c in col], 1)
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.inputs[0].default_value = (1, 1, 1, 1)
    df = P(nt, base, 0.9)
    m1 = nt.nodes.new('ShaderNodeMixShader'); m1.inputs[0].default_value = 0.45
    nt.links.new(tl.outputs[0], m1.inputs[1]); nt.links.new(df.outputs[0], m1.inputs[2])
    m2 = nt.nodes.new('ShaderNodeMixShader'); m2.inputs[0].default_value = 0.35
    nt.links.new(m1.outputs[0], m2.inputs[1]); nt.links.new(tr.outputs[0], m2.inputs[2])
    last = m2
    if glow > 0:
        e = nt.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = (*col, 1); e.inputs[1].default_value = glow
        ad = nt.nodes.new('ShaderNodeAddShader')
        nt.links.new(m2.outputs[0], ad.inputs[0]); nt.links.new(e.outputs[0], ad.inputs[1])
        last = ad
    nt.links.new(last.outputs[0], out.inputs[0])
    return m


def mat_asphalt(name):
    m, nt, out = new_mat(name)
    tc = texco(nt)
    n = noise(nt, tc, 260, 2, 0.5)
    n2 = noise(nt, tc, 0.6, 3)
    c = ramp(nt, n.outputs['Fac'], [(0.45, (0.035, 0.035, 0.038)), (0.62, (0.075, 0.075, 0.078)), (0.72, (0.16, 0.155, 0.15))])
    b = P(nt, (0.05, 0.05, 0.05), 0.82)
    cm = nt.nodes.new('ShaderNodeMix'); cm.data_type = 'RGBA'; cm.blend_type = 'MULTIPLY'; cm.inputs[0].default_value = 0.5
    nt.links.new(c.outputs[0], cm.inputs[6]); nt.links.new(n2.outputs['Color'], cm.inputs[7])
    nt.links.new(cm.outputs[2], b.inputs['Base Color'])
    rr = ramp(nt, n2.outputs['Fac'], [(0.35, (0.42,) * 3), (0.65, (0.8,) * 3)])
    nt.links.new(rr.outputs[0], b.inputs['Roughness'])
    bp = bump(nt, n.outputs['Fac'], 0.4, 0.003)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_concrete(name, color=(0.42, 0.41, 0.39), rough=0.7, brush=True):
    m, nt, out = new_mat(name)
    tc = texco(nt)
    n = noise(nt, tc, 2.0, 5, 0.6)
    c = ramp(nt, n.outputs['Fac'], [(0.3, tuple(x * 0.85 for x in color)), (0.7, tuple(min(1, x * 1.1) for x in color))])
    b = P(nt, color, rough)
    nt.links.new(c.outputs[0], b.inputs['Base Color'])
    v = scaled_vec(nt, tc, 1.0, 40.0, 1.0) if brush else tc
    n2 = noise(nt, v, 30, 4, 0.6)
    bp = bump(nt, n2.outputs['Fac'], 0.15, 0.003)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_gravel(name, color=(0.32, 0.3, 0.27)):
    m, nt, out = new_mat(name)
    tc = texco(nt)
    vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 55
    nt.links.new(tc, vor.inputs['Vector'])
    try:
        vor.feature = 'DISTANCE_TO_EDGE'
    except Exception:
        pass
    vc = nt.nodes.new('ShaderNodeTexVoronoi'); vc.inputs['Scale'].default_value = 55
    nt.links.new(tc, vc.inputs['Vector'])
    c = ramp(nt, math_node(nt, 'MULTIPLY', vc.outputs['Color'], 1.0), [(0.0, tuple(x * 0.55 for x in color)), (0.5, color), (1.0, tuple(min(1, x * 1.35) for x in color))])
    b = P(nt, color, 0.85)
    nt.links.new(c.outputs[0], b.inputs['Base Color'])
    bp = bump(nt, vor.outputs['Distance'], 0.9, 0.02)
    nt.links.new(bp.outputs[0], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_leaf(name, c_dark, c_light, trans=0.35, rough=0.45):
    m, nt, out = new_mat(name)
    at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'lv'; at.attribute_type = 'GEOMETRY'
    c = ramp(nt, at.outputs['Fac'], [(0.0, c_dark), (1.0, c_light)])
    b = P(nt, c_dark, rough)
    nt.links.new(c.outputs[0], b.inputs['Base Color'])
    tl = nt.nodes.new('ShaderNodeBsdfTranslucent')
    nt.links.new(c.outputs[0], tl.inputs[0])
    mx = nt.nodes.new('ShaderNodeMixShader'); mx.inputs[0].default_value = trans
    nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tl.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    return m


def build_materials():
    M = {}
    M['plaster_w'] = mat_plaster('plaster_white', (0.76, 0.72, 0.66))
    M['ribbed_c'] = mat_ribbed('ribbed_charcoal', (0.075, 0.075, 0.078))
    M['stone_l'] = mat_stone_tile('stone_light', (0.36, 0.34, 0.31), (0.27, 0.255, 0.235), (0.16, 0.15, 0.14))
    M['stone_d'] = mat_stone_tile('stone_dark', (0.15, 0.143, 0.135), (0.105, 0.1, 0.095), (0.05, 0.05, 0.05))
    M['oak'] = mat_wood('oak', (0.55, 0.36, 0.2), (0.33, 0.19, 0.09), 'X')
    M['oak_y'] = mat_wood('oak_y', (0.55, 0.36, 0.2), (0.33, 0.19, 0.09), 'Y')
    M['oak_z'] = mat_wood('oak_z', (0.5, 0.32, 0.17), (0.28, 0.16, 0.075), 'Z')
    M['walnut_z'] = mat_wood('walnut_z', (0.2, 0.12, 0.07), (0.09, 0.05, 0.03), 'Z', 0.45)
    M['garage_door'] = mat_wood('garage_door_oak', (0.46, 0.29, 0.15), (0.25, 0.14, 0.065), 'Y', 0.5, grooves=('Z', 0.46))
    M['ceil_oak'] = mat_wood('ceiling_oak', (0.62, 0.45, 0.28), (0.42, 0.28, 0.15), 'X', 0.6)
    M['floor_oak'] = mat_wood('floor_oak', (0.5, 0.36, 0.22), (0.32, 0.21, 0.11), 'X', 0.35)
    M['white'] = mat_simple('int_white', (0.78, 0.77, 0.74), 0.85)
    M['garage_wall'] = mat_simple('garage_wall', (0.58, 0.57, 0.55), 0.8)
    M['garage_floor'] = mat_concrete('garage_floor', (0.38, 0.375, 0.36), 0.28, brush=False)
    M['metal_d'] = mat_simple('metal_dark', (0.025, 0.025, 0.027), 0.35, 0.7)
    M['metal_b'] = mat_simple('metal_bronze', (0.06, 0.045, 0.035), 0.35, 0.8)
    M['steel'] = mat_simple('steel', (0.6, 0.6, 0.62), 0.25, 1.0)
    M['glass'] = mat_glass('glass')
    M['glass_rail'] = mat_glass('glass_rail', (0.88, 0.93, 0.92), 1.0)
    M['sheer'] = mat_sheer('sheer', 2900)
    M['curtain_glow'] = mat_sheer('curtain_glow', 2800, glow=1.2)
    M['curtain_glow_dim'] = mat_sheer('curtain_glow_dim', 2700, glow=0.35)
    M['asphalt'] = mat_asphalt('asphalt')
    M['concrete'] = mat_concrete('concrete', (0.43, 0.42, 0.4), 0.72)
    M['curb'] = mat_concrete('curb', (0.5, 0.49, 0.47), 0.7, brush=False)
    M['tile_porch'] = mat_tile_floor('tile_porch', (0.16, 0.155, 0.15), (0.13, 0.125, 0.12), 0.6, 0.28)
    M['tile_balc'] = mat_tile_floor('tile_balc', (0.3, 0.29, 0.28), (0.27, 0.26, 0.25), 0.3, 0.5)
    M['gravel'] = mat_gravel('gravel')
    M['soil'] = mat_simple('soil', (0.05, 0.04, 0.03), 0.95)
    M['ground'] = mat_concrete('ground_far', (0.2, 0.2, 0.19), 0.85)
    M['block'] = mat_concrete('block_wall', (0.38, 0.37, 0.35), 0.85, brush=False)
    M['bark'] = mat_simple('bark', (0.12, 0.105, 0.09), 0.9)
    M['leaf'] = mat_leaf('leaf', (0.045, 0.09, 0.022), (0.17, 0.26, 0.065), 0.45)
    M['leaf_dark'] = mat_leaf('leaf_dark', (0.02, 0.045, 0.015), (0.06, 0.11, 0.035), 0.25)
    M['leaf_shrub'] = mat_leaf('leaf_shrub', (0.025, 0.055, 0.02), (0.08, 0.15, 0.04), 0.3, 0.4)
    M['grass'] = mat_leaf('grass_blade', (0.05, 0.08, 0.03), (0.16, 0.2, 0.08), 0.3, 0.5)
    M['rock'] = mat_concrete('rock', (0.3, 0.29, 0.27), 0.75, brush=False)
    M['n_white'] = mat_simple('neighbor_white', (0.3, 0.3, 0.29), 0.8)
    M['n_beige'] = mat_simple('neighbor_beige', (0.27, 0.25, 0.22), 0.8)
    M['n_gray'] = mat_simple('neighbor_gray', (0.22, 0.22, 0.22), 0.8)
    M['n_win'] = mat_simple('neighbor_window', (0.02, 0.022, 0.025), 0.08, 0.0)
    M['n_glow'] = mat_emit('neighbor_glow', 2900, 0.55)
    M['n_glow2'] = mat_emit('neighbor_glow2', 3400, 0.3)
    M['fabric'] = mat_simple('sofa_fabric', (0.42, 0.39, 0.35), 0.9)
    M['dark_furn'] = mat_simple('dark_furniture', (0.05, 0.04, 0.035), 0.5)
    M['lamp'] = mat_emit('lamp_warm', 2700, 14.0)
    M['lamp_soft'] = mat_emit('lamp_soft', 2800, 5.0)
    M['led'] = mat_emit('led_strip', 3000, 18.0)
    M['downlight'] = mat_emit('downlight', 3000, 25.0)
    M['sign'] = mat_emit('sign_panel', 3200, 2.5)
    M['car_dark'] = mat_simple('rubber', (0.02, 0.02, 0.02), 0.6)
    # 現地写真に合わせた周辺
    M['nb_cream'] = mat_wall_aged('nb_cream', (0.62, 0.56, 0.4))
    M['nb_brown'] = mat_wall_aged('nb_brown', (0.2, 0.15, 0.125), streak=0.06, grime=0.1)
    M['nb_white'] = mat_wall_aged('nb_white', (0.66, 0.645, 0.61))
    M['nb_sash_w'] = mat_simple('nb_sash_white', (0.66, 0.66, 0.64), 0.35, 0.3)
    M['nb_sash_s'] = mat_simple('nb_sash_silver', (0.55, 0.55, 0.55), 0.3, 0.9)
    M['nb_sash_d'] = mat_simple('nb_sash_dark', (0.03, 0.03, 0.032), 0.4, 0.6)
    M['nb_pipe'] = mat_simple('nb_pipe', (0.6, 0.59, 0.56), 0.45)
    M['nb_roof'] = mat_simple('nb_roof', (0.045, 0.045, 0.05), 0.45, 0.5)
    M['nb_louver_g'] = mat_simple('nb_louver_green', (0.14, 0.19, 0.155), 0.5, 0.3)
    M['nb_lace'] = mat_sheer('nb_lace', 2900, base=(0.42, 0.41, 0.39))
    M['nb_lace_dim'] = mat_sheer('nb_lace_dim', 2750, glow=0.3)
    M['nb_lace_lit'] = mat_sheer('nb_lace_lit', 2850, glow=1.0)
    M['nb_drape'] = mat_simple('nb_drape', (0.3, 0.25, 0.19), 0.9)
    M['nb_room'] = mat_simple('nb_room', (0.035, 0.032, 0.03), 0.9)
    M['nb_room_dim'] = mat_emit('nb_room_dim', 2800, 0.12)
    M['nb_room_lit'] = mat_emit('nb_room_lit', 2800, 0.6)
    M['nb_frost'] = mat_frost('nb_frost')
    M['nb_frost_lit'] = mat_frost('nb_frost_lit', 0.5, 3200)
    M['nb_door'] = mat_simple('nb_door', (0.07, 0.05, 0.035), 0.5)
    M['nb_lamp'] = mat_emit('nb_lamp', 2800, 10.0)
    M['nb_fascia'] = mat_simple('nb_fascia', (0.06, 0.06, 0.065), 0.5, 0.3)
    M['nb_tile'] = mat_stone_tile('nb_tile', (0.55, 0.55, 0.54), (0.52, 0.52, 0.51), (0.3, 0.3, 0.3), 0.23, 0.23, 0.4, 0.0, 0.03)
    M['pc_fence'] = mat_stone_tile('pc_fence', (0.3, 0.29, 0.27), (0.27, 0.26, 0.245), (0.16, 0.155, 0.15), 1.8, 0.3, 0.9, 0.0, 0.012)
    M['block_light'] = mat_stone_tile('block_light', (0.48, 0.475, 0.46), (0.43, 0.425, 0.41), (0.33, 0.33, 0.32), 0.4, 0.2, 0.85, 0.5, 0.02)
    M['retaining'] = mat_concrete('retaining', (0.5, 0.5, 0.48), 0.85, brush=False)
    M['slat_black'] = mat_simple('slat_black', (0.018, 0.02, 0.026), 0.45, 0.6)
    M['nb_louver'] = mat_simple('nb_louver', (0.12, 0.07, 0.045), 0.6)
    M['mesh_white'] = mat_simple('mesh_white', (0.6, 0.6, 0.6), 0.4, 0.5)
    M['ac_unit'] = mat_simple('ac_unit', (0.45, 0.44, 0.42), 0.6)
    return M

# ------------------------------------------------------------------ lights

def area_light(name, loc, direction, size, size_y=None, power=50.0, kelvin=3000, parent=None, spread=None):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = power
    ld.color = kelvin_rgb(kelvin)
    if size_y is None:
        ld.shape = 'SQUARE'; ld.size = size
    else:
        ld.shape = 'RECTANGLE'; ld.size = size; ld.size_y = size_y
    if spread is not None:
        ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld); link(ob)
    ob.location = loc
    ob.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    if parent is not None:
        ob.parent = parent
    return ob


def spot_light(name, loc, direction, power, angle=60, blend=0.6, kelvin=3000, radius=0.03, parent=None):
    ld = bpy.data.lights.new(name, 'SPOT')
    ld.energy = power
    ld.color = kelvin_rgb(kelvin)
    ld.spot_size = math.radians(angle)
    ld.spot_blend = blend
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld); link(ob)
    ob.location = loc
    ob.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    if parent is not None:
        ob.parent = parent
    return ob


def point_light(name, loc, power, kelvin=2800, radius=0.05, parent=None):
    ld = bpy.data.lights.new(name, 'POINT')
    ld.energy = power; ld.color = kelvin_rgb(kelvin); ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld); link(ob); ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


def disc(name, center, r, mat, parent=None, n=16, normal_down=True):
    cx, cy, cz = center
    v = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n), cz) for i in range(n)]
    f = [tuple(range(n))[::-1]] if normal_down else [tuple(range(n))]
    return mesh_obj(name, v, f, mat, parent)

# ------------------------------------------------------------------ vegetation

def leaf_mesh(name, leaves, mat, rng, parent=None):
    """leaves: list of (pos, normal, axis, length, width)"""
    verts, faces, lv = [], [], []
    for (p, nrm, ax, ln, wd) in leaves:
        side = nrm.cross(ax).normalized() * (wd / 2)
        a = ax.normalized() * ln
        base = p
        tip = p + a
        mid = p + a * 0.45
        fold = nrm * (wd * 0.15)
        i = len(verts)
        verts += [base, mid + side + fold * 0.0, tip, mid - side, mid + fold]
        faces += [(i, i + 1, i + 4), (i + 4, i + 1, i + 2), (i, i + 4, i + 3), (i + 4, i + 2, i + 3)]
        val = rng.random()
        lv += [val] * 4
    ob = mesh_obj(name, verts, faces, mat, parent)
    me = ob.data
    attr = me.attributes.new('lv', 'FLOAT', 'FACE')
    attr.data.foreach_set('value', lv)
    for pl in me.polygons:
        pl.use_smooth = True
    return ob


def rand_perp(v, rng):
    a = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
    p = a - v * a.dot(v)
    if p.length < 1e-4:
        p = Vector((1, 0, 0)) - v * v.x
    return p.normalized()


def make_tree(name, base, height, stems, seed, mat_leaf, mat_bark, leaf_count=4000,
              leaf_len=0.075, spread=0.5, crown_start=0.35, branchiness=7):
    rng = random.Random(seed)
    base = Vector(base)
    cu = bpy.data.curves.new(name + '_br', 'CURVE')
    cu.dimensions = '3D'; cu.bevel_depth = 1.0; cu.bevel_resolution = 2; cu.use_fill_caps = True
    cu.materials.append(mat_bark)
    twigs = []

    def add_spline(pts, rads):
        sp = cu.splines.new('NURBS')
        sp.points.add(len(pts) - 1)
        for i, (p, r) in enumerate(zip(pts, rads)):
            sp.points[i].co = (p.x, p.y, p.z, 1.0)
            sp.points[i].radius = r
        sp.order_u = 3; sp.use_endpoint_u = True

    def grow(p0, d, length, r0, depth):
        n = max(4, int(length / 0.18) + 2)
        pts = [p0.copy()]; rads = [r0]; dirs = [d.copy()]
        p = p0.copy(); dd = d.normalized()
        up = Vector((0, 0, 1))
        for i in range(1, n + 1):
            jitter = Vector((rng.gauss(0, 0.16), rng.gauss(0, 0.16), rng.gauss(0, 0.06)))
            dd = (dd + jitter + up * (0.05 if depth == 0 else 0.07)).normalized()
            p = p + dd * (length / n)
            pts.append(p.copy()); rads.append(max(r0 * (1 - 0.8 * i / n), 0.003)); dirs.append(dd.copy())
        add_spline(pts, rads)
        if depth == 0:
            nch = branchiness
        elif depth == 1:
            nch = rng.randint(3, 5)
        elif depth == 2:
            nch = rng.randint(1, 3)
        else:
            nch = 0
        if depth >= 2:
            twigs.append((pts, dirs))
        if depth >= 3:
            return
        for k in range(nch):
            t = rng.uniform(crown_start if depth == 0 else 0.25, 0.95)
            idx = min(n, max(1, int(t * n)))
            q = pts[idx]
            pd = dirs[idx]
            perp = rand_perp(pd, rng)
            ang = math.radians(rng.uniform(30, 60) if depth == 0 else rng.uniform(25, 55))
            cd = (pd * math.cos(ang) + perp * math.sin(ang)).normalized()
            cd = (cd + Vector((0, 0, 0.25))).normalized()
            cl = length * (rng.uniform(0.38, 0.55) if depth == 0 else rng.uniform(0.45, 0.65)) * (1.15 - 0.4 * t)
            grow(q, cd, cl, rads[idx] * 0.55, depth + 1)

    for s in range(stems):
        a = 2 * math.pi * s / stems + rng.uniform(-0.4, 0.4)
        off = Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(0.04, 0.12)
        d = Vector((math.cos(a) * spread * rng.uniform(0.15, 0.35), math.sin(a) * spread * rng.uniform(0.15, 0.35), 1)).normalized()
        grow(base + off, d, height * rng.uniform(0.62, 0.78), rng.uniform(0.035, 0.055) * (height / 5.0), 0)

    br = bpy.data.objects.new(name + '_branches', cu); link(br)
    # leaves along twigs（房状にまとめて密度を出す）
    leaves = []
    per = max(2, (leaf_count // 8) // max(1, len(twigs)))
    for pts, dirs in twigs:
        m = len(pts)
        for k in range(per):
            t = rng.uniform(0.3, 1.0)
            i = min(m - 1, int(t * (m - 1)))
            cc = pts[i] + Vector((rng.gauss(0, 0.06), rng.gauss(0, 0.06), rng.gauss(0, 0.05)))
            for j in range(rng.randint(6, 10)):
                p = cc + Vector((rng.gauss(0, 0.09), rng.gauss(0, 0.09), rng.gauss(0, 0.06)))
                nrm = Vector((rng.gauss(0, 0.6), rng.gauss(0, 0.6), 1.0)).normalized()
                ax = rand_perp(nrm, rng)
                ax = (ax + Vector((0, 0, -0.3))).normalized()
                ax = (ax - nrm * ax.dot(nrm)).normalized()
                ln = leaf_len * rng.uniform(0.7, 1.25)
                leaves.append((p, nrm, ax, ln, ln * 0.45))
    lf = leaf_mesh(name + '_leaves', leaves, mat_leaf, rng)
    return br, lf


def make_shrub(name, center, rx, ry, rz, count, seed, mat, leaf_len=0.05):
    rng = random.Random(seed)
    c = Vector(center)
    leaves = []
    for i in range(count):
        while True:
            v = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0, 1)))
            if v.length <= 1 and v.length > 0.55:
                break
        p = c + Vector((v.x * rx, v.y * ry, v.z * rz))
        nrm = Vector((v.x, v.y, v.z + 0.8)).normalized()
        ax = rand_perp(nrm, rng)
        ln = leaf_len * rng.uniform(0.7, 1.3)
        leaves.append((p, nrm, ax, ln, ln * 0.5))
    return leaf_mesh(name, leaves, mat, rng)


def make_grass(name, center, radius, n, height, seed, mat):
    rng = random.Random(seed)
    verts, faces = [], []
    cx, cy, cz = center
    for i in range(n):
        a = rng.uniform(0, 2 * math.pi); r = rng.uniform(0, radius)
        bx, by = cx + r * math.cos(a), cy + r * math.sin(a)
        dirv = Vector((math.cos(a), math.sin(a), 0))
        h = height * rng.uniform(0.6, 1.1); lean = rng.uniform(0.25, 0.7)
        w = 0.008
        segs = 5
        side = Vector((-dirv.y, dirv.x, 0)) * w
        idx0 = len(verts)
        for s in range(segs + 1):
            t = s / segs
            p = Vector((bx, by, cz)) + Vector((0, 0, h * math.sin(t * math.pi / 2 * 0.95))) + dirv * (lean * h * t * t)
            ww = (1 - t) + 0.05
            verts += [p + side * ww, p - side * ww]
        for s in range(segs):
            i0 = idx0 + 2 * s
            faces.append((i0, i0 + 1, i0 + 3, i0 + 2))
    ob = mesh_obj(name, verts, faces, mat)
    attr = ob.data.attributes.new('lv', 'FLOAT', 'FACE')
    attr.data.foreach_set('value', [rng.random() for _ in faces])
    return ob


def make_rock(name, loc, size, seed, mat):
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], max(v.co.z, -0.2) * size[2])) * (1 + rng.uniform(-0.07, 0.07))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); link(ob); ob.location = loc
    ob.rotation_euler.z = rng.uniform(0, 6.28)
    return ob

# ------------------------------------------------------------------ house

W, L, T = 4.15, 12.74, 0.15
XF = -0.85           # バルコニー（フレーム）前面
ZB = 2.95            # 2F床スラブ下端 = フレーム下端
FL2 = 3.30
ZS, ZN = 7.55, 5.30  # 屋根上端（南壁 / 北壁）
RT = 0.32
GAR_Y0, GAR_Y1 = 0.15, 2.45
DIV_Y1 = 2.57
DOOR_Y0, DOOR_Y1 = 2.72, 3.62
PORCH_X = 0.91
GAR_H = 2.45
G0, G1 = 0.95, 3.17   # 2F 西面開口（掃き出し＋上部FIX）


def zr(y):
    return ZS - (ZS - ZN) * y / W


def zu(y):
    return zr(y) - RT


def build_house(name, ox, oy, M, scheme):
    up = M[scheme['upper']]; low = M[scheme['lower']]
    root = bpy.data.objects.new(name, None); link(root); root.location = (ox, oy, 0)
    R = root

    def B(n, *a, mat):
        return box(f'{name}_{n}', *a, mat, parent=R)

    def PX(n, poly, x0, x1, mat):
        return prism_x(f'{name}_{n}', poly, x0, x1, mat, parent=R)

    # --- 外壁
    south = PX('wall_S', [(0, 0), (T, 0), (T, zu(T)), (0, zu(0))], 0, L, up)
    north = PX('wall_N', [(W - T, 0), (W, 0), (W, zu(W)), (W - T, zu(W - T))], 0, L, up)
    PX('wall_E', [(T, 0), (W - T, 0), (W - T, zu(W - T)), (T, zu(T))], L - T, L, up)
    PX('roof', [(0, zu(0)), (W, zu(W)), (W, zr(W)), (0, zr(0))], XF, L + 0.1, up)
    PX('roof_cap', [(-0.015, zr(-0.015) - 0.005), (W + 0.015, zr(W + 0.015) - 0.005),
                    (W + 0.015, zr(W + 0.015) + 0.03), (-0.015, zr(-0.015) + 0.03)], XF - 0.015, L + 0.115, M['metal_d'])
    # フレーム袖壁
    PX('fin_S', [(0, ZB), (0.18, ZB), (0.18, zu(0.18) + 0.001), (0, zu(0) + 0.001)], XF, 0.0005, up)
    PX('fin_N', [(W - 0.18, ZB), (W, ZB), (W, zu(W) + 0.001), (W - 0.18, zu(W - 0.18) + 0.001)], XF, 0.0005, up)
    # バルコニースラブ
    B('balc_slab', XF, 0, 0.18, W - 0.18, ZB, FL2 - 0.04, mat=up)
    B('balc_floor', XF + 0.02, 0, 0.18, W - 0.18, FL2 - 0.04, FL2 - 0.03, mat=M['tile_balc'])
    # 軒天（フレーム内・木）
    PX('soffit_frame', [(0.18, zu(0.18) - 0.012), (W - 0.18, zu(W - 0.18) - 0.012),
                        (W - 0.18, zu(W - 0.18)), (0.18, zu(0.18))], XF, 0, M['oak_y'])
    B('soffit_balc', XF, 0, 0.18, W - 0.18, ZB - 0.012, ZB, mat=M['oak_y'])

    # --- 2F 西面（LDK 開口）
    front2 = PX('wall_W2F', [(T, ZB), (W - T, ZB), (W - T, zu(W - T)), (T, zu(T))], 0, T, up)
    cut = prism_x(f'{name}_cut_W2F', [(G0, FL2), (G1, FL2), (G1, zu(G1) - 0.1), (G0, zu(G0) - 0.1)], -0.2, T + 0.2, None, R)
    boolean_cut(front2, [cut])
    md = M['metal_d']; fx0, fx1 = 0.04, 0.10
    top0, top1 = zu(G0) - 0.1, zu(G1) - 0.1
    B('win_jamb0', fx0, fx1, G0, G0 + 0.05, FL2, top0, mat=md)
    B('win_jamb1', fx0, fx1, G1 - 0.05, G1, FL2, top1, mat=md)
    B('win_sill', fx0, fx1, G0, G1, FL2, FL2 + 0.04, mat=md)
    B('win_transom', fx0, fx1, G0, G1, FL2 + 2.2, FL2 + 2.25, mat=md)
    B('win_mull', fx0, fx1, (G0 + G1) / 2 - 0.025, (G0 + G1) / 2 + 0.025, FL2, FL2 + 2.2, mat=md)
    PX('win_head', [(G0, top0 - 0.05), (G1, top1 - 0.05), (G1, top1), (G0, top0)], fx0, fx1, md)
    quad(f'{name}_win_glass', [(0.07, G0, FL2), (0.07, G1, FL2), (0.07, G1, top1), (0.07, G0, top0)], M['glass'], R)

    # --- 1F 西面
    B('gar_header', 0, T, T, DIV_Y1, GAR_H, ZB, mat=low)
    B('divider', 0, PORCH_X + T, GAR_Y1, DIV_Y1, 0, ZB, mat=low)
    B('front_S_pier', -0.001, T, 0.001, GAR_Y0, 0, ZB, mat=low)
    B('front_N_pier', -0.001, T, W - T, W - 0.001, 0, ZB, mat=low)
    porch_back = B('porch_back', PORCH_X, PORCH_X + T, DIV_Y1, W - T, 0, ZB, mat=M[scheme['porch']])
    dcut = box(f'{name}_cut_door', PORCH_X - 0.1, PORCH_X + T + 0.1, DOOR_Y0, DOOR_Y1, 0.25, 2.55, None, R)
    boolean_cut(porch_back, [dcut])
    B('porch_clad_N', 0, PORCH_X, W - T - 0.02, W - T, 0, ZB, mat=M[scheme['porch']])
    B('porch_clad_S', 0, PORCH_X, DIV_Y1, DIV_Y1 + 0.02, 0, ZB, mat=M[scheme['porch']])
    B('porch_soffit', 0, PORCH_X, DIV_Y1, W - T, ZB - 0.012, ZB, mat=M['oak_y'])
    # 2F 床（構造）
    B('slab2F', T, L - T, T, W - T, ZB, FL2 - 0.01, mat=M['white'])
    # 玄関ドア
    B('door', PORCH_X + 0.05, PORCH_X + 0.1, DOOR_Y0, DOOR_Y1, 0.25, 2.55, mat=M[scheme['door']])
    B('door_handle', PORCH_X - 0.01, PORCH_X + 0.05, DOOR_Y0 + 0.1, DOOR_Y0 + 0.13, 0.85, 2.0, mat=M['steel'])
    B('door_frame_t', PORCH_X + 0.03, PORCH_X + 0.11, DOOR_Y0 - 0.03, DOOR_Y1 + 0.03, 2.55, 2.59, mat=md)
    B('door_frame_l', PORCH_X + 0.03, PORCH_X + 0.11, DOOR_Y0 - 0.03, DOOR_Y0, 0.25, 2.59, mat=md)
    B('door_frame_r', PORCH_X + 0.03, PORCH_X + 0.11, DOOR_Y1, DOOR_Y1 + 0.03, 0.25, 2.59, mat=md)
    B('entry_inner', PORCH_X + 0.11, PORCH_X + 1.5, DOOR_Y0, DOOR_Y1, 0.25, 0.26, mat=M['tile_porch'])
    # ポーチ床（2段）+ 段鼻下の間接照明
    B('porch_pad_top', -0.54, PORCH_X, DIV_Y1 - 0.04, W - 0.02, 0.085, 0.13, mat=M['tile_porch'])
    B('porch_pad_base', -0.47, PORCH_X, DIV_Y1 - 0.02, W - 0.04, 0.0, 0.085, mat=M['tile_porch'])
    B('porch_step2', PORCH_X - 0.42, PORCH_X, DIV_Y1, W - T - 0.02, 0.13, 0.25, mat=M['tile_porch'])
    B('step_led', -0.475, -0.465, DIV_Y1, W - 0.06, 0.06, 0.075, mat=M['led'])
    area_light(f'{name}_L_step', (-0.5, (DIV_Y1 + W) / 2, 0.07), (-0.6, 0, -1), 1.45, 0.02, 6.0, 3000, parent=R)
    B('step2_led', PORCH_X - 0.425, PORCH_X - 0.415, DIV_Y1 + 0.02, W - T - 0.04, 0.17, 0.18, mat=M['led'])

    # --- 車庫（ビルトイン）
    B('gar_floor', 0, 4.9, GAR_Y0, GAR_Y1, 0, 0.05, mat=M['garage_floor'])
    B('gar_ceiling', T, 4.9, GAR_Y0, GAR_Y1, 2.6, 2.62, mat=M['garage_wall'])
    B('gar_wall_S', T, 4.9, GAR_Y0, GAR_Y0 + 0.01, 0.05, 2.6, mat=M['garage_wall'])
    B('gar_wall_N', T, 4.9, GAR_Y1 - 0.01, GAR_Y1, 0.05, 2.6, mat=M['garage_wall'])
    B('gar_storage', 2.73, 4.9, GAR_Y0, GAR_Y1, 1.38, 2.6, mat=M['garage_wall'])
    B('gar_storage_door_line', 2.725, 2.73, (GAR_Y0 + GAR_Y1) / 2 - 0.003, (GAR_Y0 + GAR_Y1) / 2 + 0.003, 1.42, 2.56, mat=md)
    B('gar_back', 4.9, 5.0, GAR_Y0, GAR_Y1, 0, 2.6, mat=M['garage_wall'])
    B('gar_ceiling_void', T, 4.9, GAR_Y0, GAR_Y1, 2.62, ZB, mat=M['white'])
    if scheme['garage_open']:
        B('shutter_rail', 0.05, 0.11, GAR_Y0, GAR_Y1, GAR_H - 0.07, GAR_H, mat=md)
        for i, gx in enumerate((0.9, 2.2)):
            disc(f'{name}_gar_dl{i}', (gx, (GAR_Y0 + GAR_Y1) / 2, 2.598), 0.05, M['downlight'], R)
            spot_light(f'{name}_L_gar{i}', (gx, (GAR_Y0 + GAR_Y1) / 2, 2.57), (0, 0, -1), 38, 130, 0.8, 3500, 0.05, R)
        area_light(f'{name}_L_garfill', (2.0, (GAR_Y0 + GAR_Y1) / 2, 1.2), (-1, 0, 0), 0.4, None, 8, 3500, parent=R)
    else:
        B('garage_door', 0.05, 0.10, GAR_Y0, GAR_Y1, 0.05, GAR_H, mat=M['garage_door'])
        B('garage_door_bar', 0.035, 0.05, GAR_Y0 + 0.02, GAR_Y1 - 0.02, 0.05, 0.1, mat=md)

    # --- バルコニー手すり
    if scheme['balcony'] == 'glass':
        quad(f'{name}_rail_glass', [(XF + 0.07, 0.19, FL2 - 0.03), (XF + 0.07, W - 0.19, FL2 - 0.03),
                                    (XF + 0.07, W - 0.19, FL2 + 1.05), (XF + 0.07, 0.19, FL2 + 1.05)], M['glass_rail'], R)
        B('rail_shoe', XF + 0.04, XF + 0.1, 0.18, W - 0.18, FL2 - 0.04, FL2 + 0.02, mat=md)
    else:
        y = 0.18 + 0.035
        i = 0
        while y + 0.035 < W - 0.18 - 0.02:
            B(f'louver{i}', XF + 0.03, XF + 0.10, y, y + 0.035, FL2 - 0.04, zu(y + 0.035), mat=M['oak_z'])
            y += 0.105; i += 1
    # 壁面ウォッシャー（軒天の線照明）
    ang = math.atan((ZS - ZN) / W)
    for k, (xx, pw) in enumerate(((-0.14, 55.0),)):
        ymid = W / 2
        lt = area_light(f'{name}_L_wash{k}', (xx, ymid, zu(ymid) - 0.03), (0, 0, -1), 0.03, W - 0.45, pw, 2900, parent=R)
        lt.rotation_euler = Euler((-ang, 0, 0))
        PX(f'wash_led{k}', [(0.25, zu(0.25) - 0.03), (W - 0.25, zu(W - 0.25) - 0.03), (W - 0.25, zu(W - 0.25) - 0.012), (0.25, zu(0.25) - 0.012)], xx - 0.012, xx + 0.012, M['led'])

    # 軒下ダウンライト（車庫前・ポーチ前）
    for i, (yy, pw) in enumerate((((GAR_Y0 + GAR_Y1) / 2, 30), (3.35, 26))):
        disc(f'{name}_soffit_dl{i}', (-0.42, yy, ZB - 0.013), 0.04, M['downlight'], R)
        spot_light(f'{name}_L_soffit{i}', (-0.42, yy, ZB - 0.03), (0, 0, -1), pw, 110, 0.9, 3000, 0.04, R)
    disc(f'{name}_porch_dl', (0.45, 3.2, ZB - 0.013), 0.04, M['downlight'], R)
    spot_light(f'{name}_L_porch', (0.45, 3.2, ZB - 0.03), (0.15, 0, -1), 28, 90, 0.9, 2900, 0.04, R)

    # --- 2F LDK 内部（窓越しに見える範囲）
    B('ldk_floor', T, 9.0, T, W - T, FL2 - 0.01, FL2, mat=M['floor_oak'])
    PX('ldk_ceiling', [(T, zu(T) - 0.02), (W - T, zu(W - T) - 0.02), (W - T, zu(W - T)), (T, zu(T))], T, 9.0, M['ceil_oak'] if scheme.get('ceil', 'oak') == 'oak' else M['white'])
    PX('ldk_inS', [(T, FL2), (T + 0.01, FL2), (T + 0.01, zu(T + 0.01)), (T, zu(T))], T, 9.0, M['white'])
    PX('ldk_inN', [(W - T - 0.01, FL2), (W - T, FL2), (W - T, zu(W - T)), (W - T - 0.01, zu(W - T - 0.01))], T, 9.0, M['white'])
    PX('ldk_back', [(T, FL2), (W - T, FL2), (W - T, zu(W - T)), (T, zu(T))], 9.0, 9.1, M['walnut_z'])
    # 階段手すり壁（北側）
    B('stair_wall', 3.46, 6.3, W - 1.08, W - 1.0, FL2, FL2 + 1.0, mat=M['white'])
    # 家具
    B('sofa_seat', 0.7, 2.85, 2.6, 3.75, FL2, FL2 + 0.42, mat=M['fabric'])
    B('sofa_back', 0.7, 2.85, 3.58, 3.85, FL2, FL2 + 0.75, mat=M['fabric'])
    B('sofa_arm', 0.6, 0.78, 2.6, 3.85, FL2, FL2 + 0.6, mat=M['fabric'])
    B('tv_board', 0.8, 3.2, 0.2, 0.62, FL2, FL2 + 0.38, mat=M['walnut_z'])
    B('dining', 5.1, 6.7, 0.9, 1.8, FL2 + 0.7, FL2 + 0.74, mat=M['walnut_z'])
    B('kitchen_island', 6.9, 9.0, 1.35, 2.1, FL2, FL2 + 0.9, mat=M['white'])
    # 照明: ペンダント、ダウンライト、フロアランプ
    for i, px in enumerate((5.5, 5.9, 6.3)):
        B(f'pend_cord{i}', px - 0.004, px + 0.004, 1.35 - 0.004, 1.35 + 0.004, FL2 + 1.75, zu(1.35), mat=md)
        mesh = bpy.data.meshes.new(f'{name}_pend{i}')
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.11)
        bm.to_mesh(me := mesh); bm.free()
        me.materials.append(M['lamp'])
        for pl in me.polygons:
            pl.use_smooth = True
        ob = bpy.data.objects.new(f'{name}_pend{i}', me); link(ob); ob.parent = R
        ob.location = (px, 1.35, FL2 + 1.65)
        point_light(f'{name}_L_pend{i}', (px, 1.35, FL2 + 1.65), 12, 2700, 0.1, R)
    # ロフト（南側の高い天井の下。窓から少し下げ、窓越しに床の縁と手すりが見える）
    LX0, LX1, LY1, LZ = 0.75, 3.35, 1.85, 5.5
    if LOFT:
        B('loft_slab', LX0, LX1, T, LY1, LZ - 0.12, LZ - 0.015, mat=M['white'])
        B('loft_floor', LX0, LX1, T, LY1, LZ - 0.015, LZ, mat=M['floor_oak'])
        RH = 0.68                                   # 手すり高さ（北端の天井高 約0.73m に収める）
        y = T + 0.08; i = 0
        while y < LY1 - 0.03:
            B(f'loft_bal_w{i}', LX0 + 0.004, LX0 + 0.016, y, y + 0.012, LZ, LZ + RH, mat=md)
            y += 0.11; i += 1
        x = LX0 + 0.08; i = 0
        while x < LX1 - 0.03:
            B(f'loft_bal_n{i}', x, x + 0.012, LY1 - 0.016, LY1 - 0.004, LZ, LZ + RH, mat=md)
            x += 0.11; i += 1
        B('loft_rail_w', LX0, LX0 + 0.04, T, LY1, LZ + RH, LZ + RH + 0.03, mat=md)
        B('loft_rail_n', LX0, LX1, LY1 - 0.04, LY1, LZ + RH, LZ + RH + 0.03, mat=md)
        # 固定はしご（東端）
        for yy in (0.4, 0.82):
            B(f'loft_ladder_r{yy}', LX1 + 0.02, LX1 + 0.06, yy, yy + 0.03, FL2, LZ + 0.55, mat=md)
        zz = FL2 + 0.3; i = 0
        while zz < LZ + 0.3:
            B(f'loft_ladder_s{i}', LX1 + 0.025, LX1 + 0.055, 0.43, 0.82, zz, zz + 0.025, mat=md)
            zz += 0.28; i += 1
        point_light(f'{name}_L_loft', (2.1, 0.85, LZ + 0.5), 9, 2700, 0.08, R)
        area_light(f'{name}_L_underloft', (2.05, (T + LY1) / 2, LZ - 0.13), (0, 0, -1), 2.3, 1.4, 55, 2800, parent=R)
    for i, (dx, dy) in enumerate(((1.2, 1.2), (1.2, 2.9), (2.6, 1.2), (2.6, 2.9), (4.2, 1.3), (7.5, 1.7))):
        dz = LZ - 0.122 if (LOFT and LX0 < dx < LX1 and dy < LY1) else zu(dy) - 0.025
        disc(f'{name}_ldk_dl{i}', (dx, dy, dz), 0.045, M['downlight'], R)
    if LOFT:
        area_light(f'{name}_L_ldk1', (1.8, 2.75, zu(2.75) - 0.12), (0, 0, -1), 2.2, 1.7, 150, 2800, parent=R)
    else:
        area_light(f'{name}_L_ldk1', (1.8, 2.0, zu(2.0) - 0.15), (0, 0, -1), 2.2, 2.6, 170, 2800, parent=R)
    area_light(f'{name}_L_ldk2', (5.8, 1.8, zu(1.8) - 0.15), (0, 0, -1), 2.2, 2.6, 120, 2800, parent=R)
    area_light(f'{name}_L_ldk3', (8.6, 2.0, FL2 + 1.4), (-1, 0, 0), 1.6, 1.2, 40, 2800, parent=R)
    # フロアランプ（窓際）
    B('flamp_pole', 3.35, 3.37, 3.55, 3.57, FL2, FL2 + 1.45, mat=md)
    mesh = bpy.data.meshes.new(f'{name}_flamp')
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=20, radius1=0.2, radius2=0.14, depth=0.28)
    bm.to_mesh(mesh); bm.free(); mesh.materials.append(M['lamp_soft'])
    ob = bpy.data.objects.new(f'{name}_flamp', mesh); link(ob); ob.parent = R; ob.location = (3.36, 3.56, FL2 + 1.55)
    point_light(f'{name}_L_flamp', (3.36, 3.56, FL2 + 1.5), 18, 2700, 0.12, R)
    # レースカーテン（北側に寄せる）
    if scheme.get('curtain', True):
        verts, faces = [], []
        y0c, y1c, nseg = 2.35, G1 - 0.06, 28
        for i in range(nseg + 1):
            yy = y0c + (y1c - y0c) * i / nseg
            xx = 0.22 + 0.04 * math.sin(i * math.pi / 1.5)
            verts += [(xx, yy, FL2 + 0.02), (xx, yy, FL2 + 2.18)]
        for i in range(nseg):
            faces.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
        mesh_obj(f'{name}_curtain', verts, faces, M['sheer'], R)

    # --- 側面の窓（南壁）
    cutters = []
    wins = [(1.3, 3.0, FL2 + 2.35, FL2 + 2.95, 'ldk'), (5.6, 7.6, FL2 + 0.95, FL2 + 2.15, 'ldk'),
            (6.2, 7.3, 1.25, 2.25, 'bed'), (9.6, 10.7, 1.25, 2.25, 'bed'), (10.2, 11.4, FL2 + 1.0, FL2 + 2.1, 'bed')]
    for i, (x0, x1, z0, z1, kind) in enumerate(wins):
        c = box(f'{name}_cut_s{i}', x0, x1, -0.1, T + 0.1, z0, z1, None, R)
        cutters.append(c)
        quad(f'{name}_sglass{i}', [(x0, 0.07, z0), (x1, 0.07, z0), (x1, 0.07, z1), (x0, 0.07, z1)], M['glass'], R)
        B(f'sframe{i}a', x0, x1, 0.03, 0.1, z0, z0 + 0.035, mat=md)
        B(f'sframe{i}b', x0, x1, 0.03, 0.1, z1 - 0.035, z1, mat=md)
        B(f'sframe{i}c', x0, x0 + 0.035, 0.03, 0.1, z0, z1, mat=md)
        B(f'sframe{i}d', x1 - 0.035, x1, 0.03, 0.1, z0, z1, mat=md)
        if kind == 'bed' or x0 > 9.0:
            quad(f'{name}_scurt{i}', [(x0, T + 0.04, z0), (x1, T + 0.04, z0), (x1, T + 0.04, z1), (x0, T + 0.04, z1)],
                 M['curtain_glow_dim'] if i % 2 else M['curtain_glow'], R)
    boolean_cut(south, cutters)
    # 北壁にも小窓（Bの北面がAから見える位置）
    ncut = []
    for i, (x0, x1, z0, z1) in enumerate([(7.0, 7.9, 1.4, 2.2), (4.0, 4.8, FL2 + 1.0, FL2 + 1.7)]):
        c = box(f'{name}_cut_n{i}', x0, x1, W - T - 0.1, W + 0.1, z0, z1, None, R); ncut.append(c)
        quad(f'{name}_nglass{i}', [(x1, W - 0.07, z0), (x0, W - 0.07, z0), (x0, W - 0.07, z1), (x1, W - 0.07, z1)], M['glass'], R)
        quad(f'{name}_ncurt{i}', [(x1, W - T - 0.04, z0), (x0, W - T - 0.04, z0), (x0, W - T - 0.04, z1), (x1, W - T - 0.04, z1)], M['curtain_glow_dim'], R)
    boolean_cut(north, ncut)

    # --- 門柱（表札・ポスト・照明）
    gy = scheme['post_y']
    B('post', -0.78, -0.66, gy - 0.13, gy + 0.13, 0, 1.25, mat=md)
    B('post_sign', -0.785, -0.78, gy - 0.09, gy + 0.09, 0.8, 1.15, mat=M['sign'])
    B('post_slot', -0.785, -0.78, gy - 0.08, gy + 0.08, 0.6, 0.63, mat=M['steel'])
    area_light(f'{name}_L_post', (-0.8, gy, 1.2), (-0.3, 0, -1), 0.06, 0.15, 3, 3000, parent=R)
    return root

# ------------------------------------------------------------------ site

LOT_B = (0.0, 5.39)
LOT_A = (5.39, 10.69)
DEPTH = 14.3
OX = 0.94                 # 道路境界 → 2F外壁
OY_B = 0.60
OY_A = 5.39 + 0.60


def build_site(M):
    # 遠景地面
    box('ground_far', -60, 80, -60, 80, -0.02, -0.001, M['ground'])
    # 私道 3.7m（両側L型側溝）
    box('road', -3.7, 0.0, -40, 50, -0.001, 0.0, M['asphalt'])
    box('gutter_E', -0.35, 0.0, -40, 50, 0.0, 0.004, M['curb'])
    box('gutter_W', -3.7, -3.35, -40, 50, 0.0, 0.004, M['curb'])
    box('opposite_apron', -30, -3.7, -40, 50, 0.0, 0.01, M['concrete'])
    for y0, y1 in (LOT_B, LOT_A):
        # 敷地前面（駐車・アプローチ）
        box(f'apron_{y0}', 0.0, OX + 0.01, y0 + 0.0, y1, 0.0, 0.012, M['concrete'])
        # 側庭（砂利）
    box('side_S', OX, DEPTH, 0.0, OY_B, 0.0, 0.03, M['gravel'])
    box('side_mid', 0.0, DEPTH, OY_B + W, OY_A, 0.0, 0.03, M['gravel'])
    box('side_N', OX, DEPTH, OY_A + W, LOT_A[1], 0.0, 0.03, M['gravel'])
    # 区画境界（A/B 間）の見切り
    box('lot_line', 0.0, DEPTH, 5.385, 5.395, 0.03, 0.045, M['curb'])
    # 中央の植栽帯
    box('bed_mid_edge', 0.02, 0.06, OY_B + W + 0.02, OY_A - 0.02, 0.0, 0.08, M['curb'])
    box('bed_mid_soil', 0.06, OX + 0.4, OY_B + W + 0.02, OY_A - 0.02, 0.0, 0.05, M['soil'])
    # 北側境界: 古いコンクリート塀（PC板・柱）
    yy = LOT_A[1] + 0.06
    box('pcwall_N', 1.0, DEPTH, yy - 0.03, yy + 0.03, 0.0, 1.55, M['pc_fence'])
    x = 1.0
    while x <= DEPTH + 0.01:
        box(f'pcpost_N_{x:.1f}', x - 0.06, x + 0.06, yy - 0.06, yy + 0.06, 0.0, 1.62, M['pc_fence'])
        x += 1.8
    # 南側境界: ブロック塀4段 + 黒の横格子フェンス
    yy = -0.08
    box('block_S', 0.4, DEPTH, yy - 0.06, yy + 0.06, 0.0, 0.8, M['block_light'])
    z = 0.86
    while z < 2.0:
        box(f'slat_S_{z:.2f}', 0.4, DEPTH, yy - 0.012, yy + 0.012, z, z + 0.085, M['slat_black'])
        z += 0.105
    x = 0.4
    while x <= DEPTH:
        box(f'slatpost_S_{x:.1f}', x, x + 0.05, yy - 0.025, yy + 0.025, 0.8, 2.0, M['slat_black'])
        x += 2.0
    # 奥: 擁壁 + 白メッシュフェンス（隣地が一段高い）
    box('retaining_E', DEPTH, DEPTH + 0.2, -6, 16, 0.0, 1.15, M['retaining'])
    box('raised_ground_E', DEPTH + 0.2, 45, -12, 22, 0.0, 1.15, M['ground'])
    for z in (1.2, 1.55, 1.9):
        box(f'mesh_rail_{z}', DEPTH + 0.05, DEPTH + 0.08, -6, 16, z, z + 0.03, M['mesh_white'])
    y = -6.0
    while y < 16:
        box(f'mesh_bar_{y:.1f}', DEPTH + 0.055, DEPTH + 0.075, y, y + 0.012, 1.15, 1.93, M['mesh_white'])
        y += 0.1


def window_grid(name, plane, axis_pos, u_range, z_levels, w, h, mat_dark, mat_glow, rng, glow_p=0.35, normal='-Y'):
    glow_p *= 0.5
    """隣家の窓: plane='Y' → y=axis_pos の面に (x,z)、'X' → x=axis_pos の面に (y,z)"""
    u0, u1, n = u_range
    for zi, z in enumerate(z_levels):
        for i in range(n):
            u = u0 + (u1 - u0) * (i + 0.5) / n
            mat = mat_glow if rng.random() < glow_p else mat_dark
            if plane == 'Y':
                off = -0.02 if normal == '-Y' else 0.02
                box(f'{name}_w{zi}_{i}', u - w / 2, u + w / 2, axis_pos + off - 0.01, axis_pos + off + 0.01, z, z + h, mat)
            else:
                box(f'{name}_w{zi}_{i}', axis_pos - 0.03, axis_pos - 0.01, u - w / 2, u + w / 2, z, z + h, mat)


def win(name, plane, pos, u0, u1, z0, z1, M, kind='dark'):
    """隣家の窓: plane='S' は y=pos の南向き面、'N' は北向き面、'W' は x=pos の西向き面"""
    mat = {'dark': M['n_win'], 'lit': M['n_glow'], 'dim': M['n_glow2'], 'louver': M['nb_louver']}[kind]
    if plane == 'S':
        box(name, u0, u1, pos - 0.04, pos - 0.01, z0, z1, mat)
        box(name + '_f', u0 - 0.04, u1 + 0.04, pos - 0.05, pos - 0.035, z0 - 0.04, z0, M['mesh_white'])
    elif plane == 'N':
        box(name, u0, u1, pos + 0.01, pos + 0.04, z0, z1, mat)
        box(name + '_f', u0 - 0.04, u1 + 0.04, pos + 0.035, pos + 0.05, z0 - 0.04, z0, M['mesh_white'])
    else:
        box(name, pos - 0.04, pos - 0.01, u0, u1, z0, z1, mat)


# 壁面ローカル座標: u = 壁に沿う水平, d = 壁の奥（+ で建物内部）, z = 高さ
# face 'W' = x=pos の西向き面, 'E' = 東向き, 'S' = y=pos の南向き面, 'N' = y=pos の北向き面

def fl(face, pos, u, d, z):
    if face == 'W':
        return (pos + d, u, z)
    if face == 'E':
        return (pos - d, u, z)
    if face == 'S':
        return (u, pos + d, z)
    return (u, pos - d, z)


def fbox(name, face, pos, u0, u1, d0, d1, z0, z1, mat):
    a = fl(face, pos, u0, d0, z0); b = fl(face, pos, u1, d1, z1)
    return box(name, a[0], b[0], a[1], b[1], a[2], b[2], mat)


def fprism(name, face, pos, poly_dz, u0, u1, mat):
    """(d, z) の多角形を u 方向に押し出す（ルーバー羽根など）"""
    n = len(poly_dz)
    v = [fl(face, pos, u0, d, z) for d, z in poly_dz] + [fl(face, pos, u1, d, z) for d, z in poly_dz]
    f = [tuple(range(n)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    return mesh_obj(name, v, f, mat, recalc=True)


def cyl(name, p0, p1, r, mat, n=12):
    p0 = Vector(p0); p1 = Vector(p1); ax = (p1 - p0).normalized()
    ref = Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))
    e1 = ax.cross(ref).normalized(); e2 = ax.cross(e1)
    v = []
    for p in (p0, p1):
        for i in range(n):
            t = 2 * math.pi * i / n
            v.append(tuple(p + r * (math.cos(t) * e1 + math.sin(t) * e2)))
    f = [tuple(range(n)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    ob = mesh_obj(name, v, f, mat, recalc=True)
    for p in ob.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return ob


def downpipe(name, x, y, z0, z1, mat, r=0.03):
    """竪樋 + 支持金具"""
    cyl(name, (x, y, z0), (x, y, z1), r, mat)
    z = z0 + 0.6; i = 0
    while z < z1 - 0.25:
        cyl(f'{name}_b{i}', (x, y, z), (x, y, z + 0.03), r + 0.008, mat)
        z += 1.6; i += 1


def add_bevel(ob, w=0.012):
    bv = ob.modifiers.new('bevel', 'BEVEL'); bv.width = w; bv.segments = 2
    bv.limit_method = 'ANGLE'
    return ob


def nb_cut(walls, name, face, pos, u0, u1, z0, z1, depth):
    c = fbox(name + '_cut', face, pos, u0, u1, -0.4, depth, z0, z1, None)
    c.hide_render = True; c.display_type = 'WIRE'
    for w in walls:
        mod = w.modifiers.new(name, 'BOOLEAN'); mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'; mod.object = c


def pleat(name, face, pos, u0, u1, z0, z1, d, amp, period, mat):
    """ひだのあるカーテン"""
    n = max(4, int((u1 - u0) / period * 8))
    v = []
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        dd = d + amp * math.sin(2 * math.pi * (u - u0) / period)
        v.append(fl(face, pos, u, dd, z0)); v.append(fl(face, pos, u, dd, z1))
    f = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n)]
    return mesh_obj(name, v, f, mat, smooth=True)


def nb_window(walls, name, face, pos, u0, u1, z0, z1, M, frame='nb_sash_w', kind='slide2',
              curtain='lace', light='off', drapes=False, shutter_box=False, depth=0.75):
    """日本の住宅用アルミサッシ（半外付け）: 壁の切り欠き・額縁・水切り・引違い障子・ガラス・カーテン・室内"""
    fm = M[frame]; t = 0.035; fd = 0.10
    nb_cut(walls, name, face, pos, u0, u1, z0, z1, depth)
    fbox(name + '_fh', face, pos, u0, u1, -0.025, fd, z1 - t, z1, fm)
    fbox(name + '_fb', face, pos, u0, u1, -0.025, fd, z0, z0 + t, fm)
    fbox(name + '_fl', face, pos, u0, u0 + t, -0.025, fd, z0 + t, z1 - t, fm)
    fbox(name + '_fr', face, pos, u1 - t, u1, -0.025, fd, z0 + t, z1 - t, fm)
    fbox(name + '_sill', face, pos, u0 - 0.02, u1 + 0.02, -0.055, 0.0, z0 - 0.02, z0 + 0.003, fm)
    a0, a1, b0, b1 = u0 + t, u1 - t, z0 + t, z1 - t
    if kind == 'frost':
        glass = M['nb_frost_lit'] if light != 'off' else M['nb_frost']
    else:
        glass = M['glass']
    if kind == 'slide2':
        mid = (a0 + a1) / 2; s = 0.03
        for i, (p, q, d) in enumerate(((a0, mid + 0.018, 0.02), (mid - 0.018, a1, 0.05))):
            fbox(f'{name}_s{i}h', face, pos, p, q, d, d + 0.028, b1 - s, b1, fm)
            fbox(f'{name}_s{i}b', face, pos, p, q, d, d + 0.028, b0, b0 + s, fm)
            fbox(f'{name}_s{i}l', face, pos, p, p + s, d, d + 0.028, b0 + s, b1 - s, fm)
            fbox(f'{name}_s{i}r', face, pos, q - s, q, d, d + 0.028, b0 + s, b1 - s, fm)
            fbox(f'{name}_g{i}', face, pos, p + s, q - s, d + 0.012, d + 0.015, b0 + s, b1 - s, glass)
    else:
        fbox(name + '_g', face, pos, a0, a1, 0.04, 0.043, b0, b1, glass)
    if curtain != 'none' and kind != 'frost':
        lace = M[{'off': 'nb_lace', 'dim': 'nb_lace_dim', 'on': 'nb_lace_lit'}[light]]
        pleat(name + '_lace', face, pos, u0 + 0.01, u1 - 0.01, z0 + 0.02, z1, 0.2, 0.018, 0.07, lace)
        if drapes:
            w = (u1 - u0) * 0.2
            pleat(name + '_dl', face, pos, u0, u0 + w, z0 + 0.02, z1, 0.15, 0.03, 0.11, M['nb_drape'])
            pleat(name + '_dr', face, pos, u1 - w, u1, z0 + 0.02, z1, 0.15, 0.03, 0.11, M['nb_drape'])
    room = {'on': M['nb_room_lit'], 'dim': M['nb_room_dim']}.get(light, M['nb_room'])
    fbox(name + '_room', face, pos, u0, u1, depth - 0.02, depth - 0.002, z0, z1, room)
    if shutter_box:
        fbox(name + '_sbox', face, pos, u0 - 0.05, u1 + 0.05, -0.2, 0.0, z1 + 0.01, z1 + 0.27, M['nb_sash_s'])


def nb_louver(walls, name, face, pos, u0, u1, z0, z1, M, mat='nb_louver_g', pitch=0.07):
    """換気ガラリ（横羽根）"""
    nb_cut(walls, name, face, pos, u0, u1, z0, z1, 0.3)
    fm = M[mat]; t = 0.035
    fbox(name + '_fh', face, pos, u0, u1, -0.03, 0.08, z1 - t, z1, fm)
    fbox(name + '_fb', face, pos, u0, u1, -0.03, 0.08, z0, z0 + t, fm)
    fbox(name + '_fl', face, pos, u0, u0 + t, -0.03, 0.08, z0 + t, z1 - t, fm)
    fbox(name + '_fr', face, pos, u1 - t, u1, -0.03, 0.08, z0 + t, z1 - t, fm)
    fbox(name + '_back', face, pos, u0, u1, 0.28, 0.298, z0, z1, M['nb_room'])
    z = z1 - t - 0.005; i = 0
    while z - 0.06 > z0 + t:
        fprism(f'{name}_sl{i}', face, pos, [(-0.02, z - 0.06), (0.0, z - 0.06), (0.07, z), (0.05, z)], u0 + t, u1 - t, fm)
        z -= pitch; i += 1


def nb_shade(name, face, pos, u0, u1, z0, z1, M, pitch=0.06):
    """窓の前の可動ルーバー面格子"""
    fm = M['nb_sash_w']
    fbox(name + '_pl', face, pos, u0, u0 + 0.03, -0.14, -0.025, z0, z1, fm)
    fbox(name + '_pr', face, pos, u1 - 0.03, u1, -0.14, -0.025, z0, z1, fm)
    z = z1 - 0.02; i = 0
    while z - 0.045 > z0:
        fprism(f'{name}_sl{i}', face, pos, [(-0.13, z - 0.045), (-0.115, z - 0.045), (-0.04, z), (-0.055, z)],
               u0 + 0.03, u1 - 0.03, fm)
        z -= pitch; i += 1


def build_nb_north(M):
    """北隣: 3階建。西面（道路側）は 1F 駐車スペース＋黒の縦格子門扉、2F ブラウン＋バルコニー、3F クリーム。
       屋根は南の軒からゆるく上がり、北端で急勾配に下がる（北側斜線）"""
    XW, XE = 1.6, 10.2
    Y0, Y1 = 11.4, 17.8
    cream, brown = M['nb_cream'], M['nb_brown']
    up = add_bevel(prism_x('nbN_up', [(Y0, 2.75), (Y1, 2.75), (Y1, 7.6), (16.4, 8.95), (Y0, 8.45)], XW, XE, cream))
    f1 = add_bevel(box('nbN_1f', 5.6, XE, Y0, Y1, 0.0, 2.75, cream))
    f1s = add_bevel(box('nbN_1f_s', XW - 0.1, 5.6, Y0, Y0 + 0.15, 0.0, 2.75, cream))
    br2 = add_bevel(box('nbN_brown2f', XW - 0.1, XW, Y0, Y1, 2.75, 5.55, brown), 0.008)
    add_bevel(box('nbN_brown1f', XW - 0.1, 5.6, 16.3, Y1, 0.0, 2.75, brown), 0.008)
    # 屋根（薄い軒・けらばの見切り）
    k = 0.5 / (16.4 - Y0)
    ze = 8.45 - 0.3 * k
    prism_x('nbN_roof', [(Y0 - 0.3, ze), (16.4, 8.95), (Y1 + 0.15, 7.455), (Y1 + 0.15, 7.6), (16.4, 9.1), (Y0 - 0.3, ze + 0.15)],
            XW - 0.06, XE + 0.06, M['nb_roof'])
    cyl('nbN_gutter', (XW - 0.05, Y0 - 0.34, 8.36), (XE + 0.05, Y0 - 0.34, 8.36), 0.055, M['nb_pipe'])
    cyl('nbN_dp_top', (XW + 0.2, Y0 - 0.34, 8.32), (XW + 0.2, Y0 - 0.06, 8.05), 0.028, M['nb_pipe'])
    downpipe('nbN_dp', XW + 0.2, Y0 - 0.06, 0.0, 8.06, M['nb_pipe'])
    # 2F バルコニー（ブラウンの腰壁、端部も同色、アルミ笠木、物干し金物）
    bx0, bx1, by0, by1 = 0.7, XW - 0.1, Y0 - 0.3, 16.75
    add_bevel(box('nbN_balc_slab', bx0, bx1, by0, by1, 2.72, 2.95, brown), 0.008)
    add_bevel(box('nbN_balc_front', bx0, bx0 + 0.12, by0, by1, 2.95, 4.05, brown), 0.008)
    add_bevel(box('nbN_balc_endS', bx0, bx1, by0, by0 + 0.12, 2.95, 4.05, brown), 0.008)
    add_bevel(box('nbN_balc_endN', bx0, bx1, by1 - 0.12, by1, 2.95, 4.05, brown), 0.008)
    box('nbN_balc_cap', bx0 - 0.02, bx0 + 0.14, by0 - 0.02, by1 + 0.02, 4.05, 4.09, M['nb_sash_s'])
    box('nbN_balc_capS', bx0, bx1, by0 - 0.02, by0 + 0.14, 4.05, 4.09, M['nb_sash_s'])
    fbox('nbN_balc_vent', 'W', bx0, 11.75, 11.9, -0.012, 0.0, 3.35, 3.5, M['nb_sash_d'])
    for i, yy in enumerate((11.5, 16.4)):
        cyl(f'nbN_rail_p{i}', (bx0 + 0.07, yy, 4.09), (bx0 + 0.07, yy, 4.38), 0.012, M['nb_sash_s'])
    cyl('nbN_rail', (bx0 + 0.07, 11.42, 4.36), (bx0 + 0.07, 16.48, 4.36), 0.014, M['nb_sash_s'])
    # 西面の窓: 2F 掃き出し（在室・点灯）, 3F 引違い（レース）
    nb_window([br2, up], 'nbN_w2W', 'W', XW - 0.1, 13.05, 14.85, 3.05, 4.95, M, light='on', drapes=True)
    nb_window([up], 'nbN_w3W', 'W', XW, 13.15, 14.75, 6.1, 7.25, M)
    # 南面（敷地側）
    nb_louver([up], 'nbN_vent3', 'S', Y0, 2.05, 2.4, 6.35, 7.6, M)
    nb_window([up], 'nbN_w2Sn', 'S', Y0, 2.05, 2.33, 3.7, 4.8, M, kind='fix', curtain='none')
    nb_window([up], 'nbN_w3S', 'S', Y0, 5.0, 6.5, 6.15, 7.3, M)
    nb_shade('nbN_w3S_shade', 'S', Y0, 6.0, 6.5, 6.15, 7.3, M)
    nb_window([up], 'nbN_w2S', 'S', Y0, 5.0, 6.5, 3.45, 4.65, M, light='dim')
    fbox('nbN_seclight', 'S', Y0, 4.72, 4.84, -0.12, 0.0, 4.62, 4.74, M['nb_sash_d'])
    nb_window([f1], 'nbN_w1S', 'S', Y0, 6.3, 7.3, 1.2, 2.25, M, shutter_box=True)
    nb_window([up], 'nbN_w2Se', 'S', Y0, 8.3, 9.2, 3.6, 4.6, M, curtain='none')
    nb_window([up], 'nbN_w3Se', 'S', Y0, 8.5, 9.2, 6.6, 7.25, M, kind='frost')
    # 1F: 奥に引っ込んだ駐車スペース（床・奥の扉・天井灯）と黒の縦格子門扉
    box('nbN_apron', 0.0, 5.6, 10.82, Y1, 0.0, 0.015, M['concrete'])
    fbox('nbN_door', 'W', 5.6, 14.9, 15.8, -0.03, 0.0, 0.05, 2.1, M['nb_door'])
    fbox('nbN_door_lamp', 'W', 5.6, 16.0, 16.08, -0.07, 0.0, 1.85, 2.0, M['nb_lamp'])
    disc('nbN_cp_lamp', (3.5, 13.9, 2.745), 0.07, M['nb_lamp'])
    point_light('L_nbN_cp', (3.5, 13.9, 2.6), 9, 2800, 0.05)
    gx = XW - 0.16
    box('nbN_gate_t', gx, gx + 0.04, 11.6, 16.25, 1.38, 1.42, M['slat_black'])
    box('nbN_gate_b', gx, gx + 0.04, 11.6, 16.25, 0.06, 0.1, M['slat_black'])
    for yy in (11.55, 16.25):
        box(f'nbN_gate_post{yy}', gx - 0.02, gx + 0.06, yy - 0.04, yy + 0.04, 0.0, 1.5, M['slat_black'])
    y = 11.66
    while y < 16.2:
        box(f'nbN_gate_bar{y:.2f}', gx, gx + 0.04, y, y + 0.035, 0.1, 1.38, M['slat_black'])
        y += 0.09


def build_nb_south(M):
    """南隣: 白い2階建。こちら（北面）に軒樋、南へ上がる片流れ。東側に一段低い棟。縦スリット窓"""
    XW, XM, XE = 2.4, 9.6, 14.6
    YN, YS = -1.9, -9.0
    white = M['nb_white']
    main = add_bevel(prism_x('nbS_main', [(YS, 0.0), (YN, 0.0), (YN, 6.25), (YS, 7.9)], XW, XM, white))
    yl = -2.5
    low = add_bevel(prism_x('nbS_low', [(-8.0, 0.0), (yl, 0.0), (yl, 5.75), (-8.0, 7.0)], XM, XE, white))
    k = 1.65 / (YN - YS)
    prism_x('nbS_roof', [(YN + 0.35, 6.25 - 0.35 * k), (YS - 0.12, 7.9 + 0.12 * k),
                         (YS - 0.12, 7.9 + 0.12 * k + 0.17), (YN + 0.35, 6.25 - 0.35 * k + 0.17)],
            XW - 0.12, XM + 0.05, M['nb_roof'])
    k2 = 1.25 / (yl + 8.0)
    prism_x('nbS_roof_low', [(yl + 0.3, 5.75 - 0.3 * k2), (-8.1, 7.0 + 0.1 * k2),
                             (-8.1, 7.0 + 0.1 * k2 + 0.15), (yl + 0.3, 5.75 - 0.3 * k2 + 0.15)],
            XM - 0.05, XE + 0.12, M['nb_roof'])
    cyl('nbS_gutter', (XW - 0.1, YN + 0.4, 6.12), (XM, YN + 0.4, 6.12), 0.06, M['nb_roof'])
    cyl('nbS_gutter_low', (XM, yl + 0.35, 5.62), (XE + 0.1, yl + 0.35, 5.62), 0.055, M['nb_roof'])
    cyl('nbS_dp_top', (XW + 0.15, YN + 0.4, 6.08), (XW + 0.15, YN + 0.07, 5.8), 0.028, M['nb_pipe'])
    downpipe('nbS_dp', XW + 0.15, YN + 0.07, 0.0, 5.81, M['nb_pipe'])
    downpipe('nbS_dp2', XM - 0.2, YN + 0.07, 0.0, 6.08, M['nb_pipe'])
    downpipe('nbS_dp3', 11.6, yl + 0.07, 0.0, 5.6, M['nb_pipe'])
    # 北面のスリット窓（階段の灯りがすりガラス越しに）
    nb_window([main], 'nbS_slit1', 'N', YN, 4.0, 4.26, 2.25, 3.9, M, frame='nb_sash_d', kind='frost', light='dim')
    nb_window([main], 'nbS_sq', 'N', YN, 7.0, 7.6, 4.4, 5.0, M, frame='nb_sash_d', kind='frost')
    nb_window([low], 'nbS_slit2', 'N', yl, 10.55, 10.75, 3.5, 5.0, M, frame='nb_sash_d', kind='frost')
    nb_window([low], 'nbS_slit3', 'N', yl, 13.9, 14.1, 3.5, 5.0, M, frame='nb_sash_d', kind='frost')
    # 西面（道路側）: 2F 引違い（点灯）とスリット
    nb_window([main], 'nbS_w2W', 'W', XW, -3.95, -2.95, 4.25, 5.15, M, frame='nb_sash_d', light='on')
    nb_window([main], 'nbS_slitW', 'W', XW, -2.42, -2.22, 3.2, 5.0, M, frame='nb_sash_d', kind='frost', light='dim')
    fbox('nbS_wlamp', 'W', XW, -2.0, -1.93, -0.09, 0.0, 2.1, 2.3, M['nb_lamp'])
    # 西面の奥側（斜めのアングルで見える）: 1F 腰窓（雨戸ボックス付き・薄明かり）、2F 引違い、1F すりガラスの小窓
    nb_window([main], 'nbS_w1W', 'W', XW, -6.7, -5.1, 0.95, 2.05, M, frame='nb_sash_d', light='dim', shutter_box=True)
    nb_window([main], 'nbS_w2W2', 'W', XW, -7.9, -6.6, 4.5, 5.45, M, frame='nb_sash_d')
    nb_window([main], 'nbS_w1Wf', 'W', XW, -3.7, -3.1, 1.3, 2.0, M, frame='nb_sash_d', kind='frost')


def build_neighbors(M):
    build_nb_north(M)
    build_nb_south(M)
    # 奥: 白タイル張りの2階建アパート（一段高い敷地）
    g = 1.15
    box('nbE', 16.6, 26.0, -1.5, 12.5, g, g + 6.3, M['nb_tile'])
    box('nbE_par', 16.5, 26.1, -1.6, 12.6, g + 6.3, g + 6.55, M['nb_tile'])
    box('nbE_balc', 16.0, 16.6, 8.5, 12.5, g + 3.1, g + 3.25, M['nb_tile'])
    box('nbE_balc_w', 16.0, 16.05, 8.5, 12.5, g + 3.25, g + 4.25, M['nb_tile'])
    win('nbE_w2a', 'W', 16.6, 2.0, 3.0, g + 4.0, g + 5.0, M, 'louver')
    win('nbE_w2b', 'W', 16.6, 5.5, 6.8, g + 4.0, g + 5.1, M, 'lit')
    win('nbE_w1a', 'W', 16.6, 2.0, 3.2, g + 1.0, g + 1.9, M, 'dark')
    win('nbE_w1b', 'W', 16.6, 5.5, 6.8, g + 1.0, g + 1.9, M, 'dim')
    win('nbE_w2c', 'W', 16.0, 9.0, 10.5, g + 3.3, g + 5.4, M, 'dim')
    box('nbE_ant', 21.0, 21.05, 4.0, 4.05, g + 6.55, g + 8.0, M['nb_fascia'])
    # 北東の古い2階建（ベージュのサイディング、切妻）
    box('nbNE', 14.2, 21.5, 13.2, 19.5, 0, 5.6, M['n_beige'])
    prism_x('nbNE_roof', [(13.0, 5.6), (19.7, 5.6), (16.35, 7.4)], 14.0, 21.7, M['n_gray'])
    box('nbNE_balc', 13.7, 14.2, 14.0, 17.5, 3.2, 4.2, M['slat_black'])
    # 遠景の屋根並み
    for i, (y0, y1, h, x0) in enumerate(((-30, -12, 7.5, 6), (20, 34, 8.2, 4), (-12, -6, 6.0, 30), (16, 26, 9.5, 30))):
        box(f'far{i}', x0, x0 + 10, y0, y1, 0, h, M['n_gray'])


def build_vegetation(M):
    # 中央（A/B間）の株立ち
    make_tree('treeM', (0.5, 5.45, 0.05), 5.6, 4, 11, M['leaf'], M['bark'], leaf_count=36000, leaf_len=0.085, spread=0.6)
    spot_light('L_upM1', (0.22, 5.32, 0.08), (0.25, 0.1, 1), 380, 50, 0.7, 3000, 0.03)
    spot_light('L_upM2', (0.25, 5.62, 0.08), (0.2, -0.1, 1), 220, 60, 0.7, 3000, 0.03)
    make_shrub('shrubM1', (0.78, 5.05, 0.05), 0.26, 0.2, 0.42, 1100, 3, M['leaf_shrub'], 0.045)
    make_grass('grassM', (0.3, 5.78, 0.05), 0.18, 70, 0.45, 5, M['grass'])
    make_rock('rockM', (0.68, 5.7, 0.04), (0.22, 0.16, 0.13), 2, M['rock'])
    # 左右の額縁となる高木（隣地側）
    make_tree('treeL', (0.6, 11.0, 0.0), 6.8, 3, 23, M['leaf'], M['bark'], leaf_count=42000, leaf_len=0.09, spread=0.7)
    spot_light('L_upL', (0.3, 11.0, 0.05), (0.2, -0.1, 1), 380, 55, 0.7, 3000, 0.03)
    make_tree('treeR', (0.45, -0.45, 0.0), 6.2, 3, 41, M['leaf'], M['bark'], leaf_count=40000, leaf_len=0.09, spread=0.65)
    spot_light('L_upR', (0.15, -0.35, 0.05), (0.25, 0.1, 1), 380, 55, 0.7, 3000, 0.03)
    # 足元
    make_shrub('shrubN', (0.75, 10.52, 0.03), 0.22, 0.14, 0.4, 900, 8, M['leaf_shrub'], 0.045)
    make_grass('grassN', (0.55, 10.28, 0.03), 0.15, 60, 0.4, 9, M['grass'])
    make_shrub('shrubS', (0.35, 0.28, 0.03), 0.28, 0.2, 0.38, 850, 12, M['leaf_shrub'], 0.045)
    make_rock('rockS', (0.7, 0.2, 0.03), (0.2, 0.14, 0.1), 13, M['rock'])
    make_shrub('shrubL2', (0.3, 11.7, 0.0), 0.5, 0.4, 0.7, 1800, 15, M['leaf_dark'], 0.05)
    make_shrub('shrubR2', (0.25, -1.2, 0.0), 0.5, 0.4, 0.65, 1700, 16, M['leaf_dark'], 0.05)


def import_car(M, path, front_x, center_y):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before]
    rig = bpy.data.objects.new('CarRig', None); link(rig)
    for o in objs:
        if o.parent is None:
            o.parent = rig
    bpy.context.view_layer.update()
    w = {o.name.split('.')[0]: o for o in objs if o.name.startswith('wheel_')}
    fl = w['wheel_fl'].matrix_world.translation.copy(); rl = w['wheel_rl'].matrix_world.translation.copy()
    fwd = fl - rl; fwd.z = 0
    ang = math.atan2(fwd.y, fwd.x)
    rig.rotation_euler.z = math.pi - ang
    bpy.context.view_layer.update()
    mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != 'MESH':
            continue
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, p)); mx = Vector(map(max, mx, p))
    rig.location = Vector((front_x - mn.x, center_y - (mn.y + mx.y) / 2, 0.05 - mn.z))
    print('car dims', mx - mn)
    # 塗装: シルバーメタリック + クリア
    for m in bpy.data.materials:
        if m.name.startswith('Body_Color') and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == 'BSDF_PRINCIPLED':
                    n.inputs['Base Color'].default_value = (0.42, 0.43, 0.45, 1)
                    n.inputs['Metallic'].default_value = 0.85
                    n.inputs['Roughness'].default_value = 0.3
                    n.inputs['Coat Weight'].default_value = 1.0
                    n.inputs['Coat Roughness'].default_value = 0.02
    return rig



def add_facade_fill(power):
    """2棟の正面だけに当てる補助光（ライトリンクで隣家・空には効かせない）"""
    coll = bpy.data.collections.new('houses'); COL.children.link(coll)
    roots = [bpy.data.objects[n] for n in ('A', 'B') if n in bpy.data.objects]
    for o in bpy.data.objects:
        p = o.parent
        while p is not None and p not in roots:
            p = p.parent
        if (p in roots or o in roots) and o.type == 'MESH':
            coll.objects.link(o)
    lt = area_light('L_facade_fill', (-20.0, 5.4, 7.0), (20.0, 0.0, -3.5), 16.0, 9.0, power, 4600)
    lt.data.spread = math.radians(60)
    lt.visible_glossy = False; lt.visible_transmission = False; lt.visible_volume_scatter = False
    lt.light_linking.receiver_collection = coll
    return lt

# ------------------------------------------------------------------ world / camera / render

def build_world():
    w = bpy.data.worlds.new('sky'); scene.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree; nt.nodes.clear()
    sky = nt.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'
    if TIME == 'day':
        sky.sun_elevation = math.radians(28); sky.sun_rotation = math.radians(235)
        strength = 0.35
    else:
        sky.sun_elevation = math.radians(SKY_EL); sky.sun_rotation = math.radians(235)
        strength = 1.0
    try:
        sky.sun_disc = False
    except Exception:
        pass
    bg = nt.nodes.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputWorld')
    # 薄雲: 方向ベクトルのノイズ。地平線付近だけに出し、夕焼け側の色で明るく
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.0, 1.0, CL_SZ)
    mp.inputs['Location'].default_value = (0.3, 0.1, 0.0)
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector'])
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.2
    nz.inputs['Detail'].default_value = 8; nz.inputs['Roughness'].default_value = 0.62
    nz.inputs['Distortion'].default_value = 0.4
    nt.links.new(mp.outputs[0], nz.inputs['Vector'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); el = cr.color_ramp.elements
    el[0].position = CL_LO; el[0].color = (0, 0, 0, 1); el[1].position = CL_HI; el[1].color = (1, 1, 1, 1)
    nt.links.new(nz.outputs['Fac'], cr.inputs['Fac'])
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    band = nt.nodes.new('ShaderNodeMapRange'); band.interpolation_type = 'SMOOTHSTEP'
    band.inputs['From Min'].default_value = 0.04; band.inputs['From Max'].default_value = 0.14
    band.inputs['To Min'].default_value = 0.0; band.inputs['To Max'].default_value = 1.0
    nt.links.new(sep.outputs[2], band.inputs['Value'])
    band2 = nt.nodes.new('ShaderNodeMapRange'); band2.interpolation_type = 'SMOOTHSTEP'
    band2.inputs['From Min'].default_value = 0.75; band2.inputs['From Max'].default_value = 0.35
    nt.links.new(sep.outputs[2], band2.inputs['Value'])
    m1 = nt.nodes.new('ShaderNodeMath'); m1.operation = 'MULTIPLY'
    nt.links.new(band.outputs[0], m1.inputs[0]); nt.links.new(band2.outputs[0], m1.inputs[1])
    m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'
    nt.links.new(m1.outputs[0], m2.inputs[0]); nt.links.new(cr.outputs[0], m2.inputs[1])
    m3 = nt.nodes.new('ShaderNodeMath'); m3.operation = 'MULTIPLY'; m3.inputs[1].default_value = 0.85 if TIME != 'day' else 0.6
    nt.links.new(m2.outputs[0], m3.inputs[0])
    tint = nt.nodes.new('ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'; tint.inputs[0].default_value = 1.0
    nt.links.new(sky.outputs[0], tint.inputs[6])
    tint.inputs[7].default_value = (1.55, 1.18, 1.22, 1) if TIME != 'day' else (1.6, 1.6, 1.6, 1)
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    nt.links.new(m3.outputs[0], mix.inputs[0]); nt.links.new(sky.outputs[0], mix.inputs[6]); nt.links.new(tint.outputs[2], mix.inputs[7])
    nt.links.new(mix.outputs[2], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])


CAMERAS = {
    # name: (location, look-at XY, lens, shift_y)
    'main': ((-15.5, 3.6, 1.5), (0.0, 5.45), 34.0, 0.152),
    'front': ((-15.5, 5.35, 1.5), (0.0, 5.35), 30.0, 0.155),
    'wide': ((-11.0, 2.6, 1.5), (0.0, 5.6), 24.0, 0.16),
    'nw': ((-12.1, 12.4, 1.5), (0.0, 5.4), 36.0, 0.156),      # 北西から斜め（A区画を手前に）
}


def build_camera():
    loc, look, lens, shift = CAMERAS[CAM]
    cd = bpy.data.cameras.new('cam'); cd.lens = lens; cd.sensor_width = float(SENSOR or 36); cd.sensor_fit = 'HORIZONTAL'
    cd.shift_y = float(SHIFT_Y) if SHIFT_Y else shift; cd.shift_x = float(SHIFT_X or 0); cd.clip_start = 0.1; cd.clip_end = 300
    co = bpy.data.objects.new('cam', cd); link(co); scene.camera = co
    co.location = loc
    phi = math.atan2(look[1] - loc[1], look[0] - loc[0])
    co.rotation_euler = (math.pi / 2, 0, phi - math.pi / 2)   # 水平（2点透視: 縦線は垂直のまま）


def setup_render():
    r = scene.render
    r.engine = 'CYCLES'
    r.resolution_x = RES_X; r.resolution_y = RES_Y; r.resolution_percentage = 100
    c = scene.cycles
    c.device = 'CPU'
    c.samples = SAMPLES
    c.use_adaptive_sampling = True; c.adaptive_threshold = 0.015
    c.use_denoising = True
    try:
        c.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    c.max_bounces = 10; c.diffuse_bounces = 4; c.glossy_bounces = 4
    c.transmission_bounces = 8; c.transparent_max_bounces = 24
    c.caustics_reflective = False; c.caustics_refractive = False
    c.sample_clamp_indirect = 8.0
    c.blur_glossy = 1.0
    r.filter_size = 1.2
    vs = scene.view_settings
    vs.view_transform = 'AgX'
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast', 'AgX - Base Contrast'):
        try:
            vs.look = look; break
        except Exception:
            continue
    vs.exposure = EXPOSURE
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_depth = '8'
    r.filepath = OUT
    if BORDER:
        x0, x1, y0, y1 = (float(v) for v in BORDER.split(','))
        r.use_border = True; r.use_crop_to_border = True
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0, x1, y0, y1


def clay_override():
    m = mat_simple('clay', (0.6, 0.6, 0.6), 0.8)
    scene.view_layers[0].material_override = m


# ------------------------------------------------------------------ build
t0 = time.time()
M = build_materials()
build_world()
if not SKYONLY:
    build_site(M)
    build_neighbors(M)
SCHEME_A = dict(upper='plaster_w', lower='stone_l', porch='stone_l', door='walnut_z', garage_open=True,
                balcony='glass', post_y=W + 0.32, curtain=True)
SCHEME_B = dict(upper='ribbed_c', lower='stone_d', porch='oak_z', door='walnut_z', garage_open=False,
                balcony='louver', post_y=W + 0.32, curtain=False)
if not SKYONLY:
    build_house('A', OX, OY_A, M, SCHEME_A)
    build_house('B', OX, OY_B, M, SCHEME_B)
    build_vegetation(M)
if not SKYONLY and CAR_PATH and os.path.exists(CAR_PATH):
    import_car(M, CAR_PATH, OX + 0.12, OY_A + (GAR_Y0 + GAR_Y1) / 2)
if FILL > 0 and not SKYONLY:
    add_facade_fill(FILL)
if TIME == 'day':
    for o in bpy.data.objects:
        if o.type == 'LIGHT':
            o.hide_render = True
build_camera()
setup_render()
if CLAY:
    clay_override()
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 3
    so = bpy.data.objects.new('sun', sun); link(so); so.rotation_euler = (math.radians(50), 0, math.radians(-120))
print('build time', round(time.time() - t0, 1), 'objects', len(bpy.data.objects))
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
t1 = time.time()
bpy.ops.render.render(write_still=True)
print('render time', round(time.time() - t1, 1))
