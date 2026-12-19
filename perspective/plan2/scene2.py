# 代田2丁目 外観パース  Blender(bpy) scene builder
# 座標: x=東(+), y=北(+), z=上。敷地西境界 x=0、南境界 y=0。単位 m
import bpy, bmesh, math, random, sys
from mathutils import Vector, Matrix

VIEW = sys.argv[sys.argv.index('--view')+1] if '--view' in sys.argv else 'A'
TIME = sys.argv[sys.argv.index('--time')+1] if '--time' in sys.argv else 'day'
RES = int(sys.argv[sys.argv.index('--res')+1]) if '--res' in sys.argv else 1600
SAMPLES = int(sys.argv[sys.argv.index('--samples')+1]) if '--samples' in sys.argv else 128
OUT = sys.argv[sys.argv.index('--out')+1] if '--out' in sys.argv else '/tmp/out.png'
DUSK = TIME == 'dusk'
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.5, metal=0.0, bump=None, emis=None, trans=0.0, alpha=None):
    m = bpy.data.materials.new(name)
    nt = m.node_tree; P = nt.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (*color, 1)
    P.inputs['Roughness'].default_value = rough
    P.inputs['Metallic'].default_value = metal
    P.inputs['Transmission Weight'].default_value = trans
    if emis:
        P.inputs['Emission Color'].default_value = (*emis[0], 1)
        P.inputs['Emission Strength'].default_value = emis[1]
    return m

def srgb(r, g, b):
    f = lambda c: (c/255)/12.92 if c/255 <= 0.04045 else ((c/255+0.055)/1.055)**2.4
    return (f(r), f(g), f(b))

def add_tex(m, kind, scale=1.0, strength=0.2, color2=None, ribs=None, mix=0.3, grain=None):
    """kind: 'noise' stucco/concrete, 'ribs' vertical seams (x+y), 'roofribs' (x), 'hboards' (z)"""
    nt = m.node_tree; N = nt.nodes; L = nt.links; P = N['Principled BSDF']
    tc = N.new('ShaderNodeTexCoord')
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = strength
    if kind == 'noise':
        nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale
        nz.inputs['Detail'].default_value = 12; nz.inputs['Roughness'].default_value = 0.65
        L.new(tc.outputs['Object'], nz.inputs['Vector'])
        L.new(nz.outputs['Fac'], bump.inputs['Height'])
        if color2:
            nz2 = N.new('ShaderNodeTexNoise'); nz2.inputs['Scale'].default_value = scale*0.04
            nz2.inputs['Detail'].default_value = 4
            L.new(tc.outputs['Object'], nz2.inputs['Vector'])
            mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'
            mx.inputs['A'].default_value = P.inputs['Base Color'].default_value
            mx.inputs['B'].default_value = (*color2, 1)
            mr = N.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.35; mr.inputs['From Max'].default_value = 0.65
            L.new(nz2.outputs['Fac'], mr.inputs['Value'])
            L.new(mr.outputs['Result'], mx.inputs['Factor'])
            L.new(mx.outputs['Result'], P.inputs['Base Color'])
    else:
        sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
        comb = N.new('ShaderNodeCombineXYZ')
        if kind == 'ribs':
            add = N.new('ShaderNodeMath'); add.operation = 'ADD'
            L.new(sep.outputs['X'], add.inputs[0]); L.new(sep.outputs['Y'], add.inputs[1])
            L.new(add.outputs[0], comb.inputs['X'])
        elif kind == 'roofribs':
            L.new(sep.outputs['X'], comb.inputs['X'])
        elif kind == 'hboards':
            L.new(sep.outputs['Z'], comb.inputs['X'])
        elif kind == 'vboards':
            add = N.new('ShaderNodeMath'); add.operation = 'ADD'
            L.new(sep.outputs['X'], add.inputs[0]); L.new(sep.outputs['Y'], add.inputs[1])
            L.new(add.outputs[0], comb.inputs['X'])
        mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 1.0/ribs
        L.new(comb.outputs[0], mul.inputs[0])
        fr = N.new('ShaderNodeMath'); fr.operation = 'FRACT'; L.new(mul.outputs[0], fr.inputs[0])
        # rib profile: thin raised seam
        cr = N.new('ShaderNodeMapRange'); cr.interpolation_type = 'SMOOTHSTEP'
        cr.inputs['From Min'].default_value = 0.0; cr.inputs['From Max'].default_value = 0.06
        L.new(fr.outputs[0], cr.inputs['Value'])
        L.new(cr.outputs['Result'], bump.inputs['Height'])
        if grain:  # wood grain variation per board
            nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = grain
            nz.inputs['Detail'].default_value = 6
            vm = N.new('ShaderNodeCombineXYZ')
            fl = N.new('ShaderNodeMath'); fl.operation = 'FLOOR'; L.new(mul.outputs[0], fl.inputs[0])
            L.new(fl.outputs[0], vm.inputs['X']); L.new(sep.outputs['Z'] if kind != 'hboards' else sep.outputs['X'], vm.inputs['Y'])
            sc2 = N.new('ShaderNodeVectorMath'); sc2.operation = 'MULTIPLY'; sc2.inputs[1].default_value = (3.0, 0.15, 1)
            L.new(vm.outputs[0], sc2.inputs[0]); L.new(sc2.outputs[0], nz.inputs['Vector'])
            mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'
            mx.inputs['A'].default_value = P.inputs['Base Color'].default_value
            mx.inputs['B'].default_value = (*color2, 1)
            L.new(nz.outputs['Fac'], mx.inputs['Factor'])
            L.new(mx.outputs['Result'], P.inputs['Base Color'])
    L.new(bump.outputs['Normal'], P.inputs['Normal'])
    return m

M = {}
M['stucco'] = add_tex(mat('stucco', srgb(140, 135, 126), 0.92), 'noise', 38, 0.14, srgb(130, 126, 118))
M['plaster'] = add_tex(mat('plaster', srgb(222, 218, 209), 0.9), 'noise', 30, 0.1, srgb(212, 208, 199))
M['siding'] = add_tex(mat('siding', srgb(52, 54, 57), 0.42, 0.55), 'ribs', 1, 0.35, ribs=0.21)
M['roof'] = add_tex(mat('roof', srgb(46, 48, 51), 0.38, 0.6), 'roofribs', 1, 0.5, ribs=0.42)
M['fascia'] = mat('fascia', srgb(40, 41, 43), 0.4, 0.6)
M['alu'] = mat('alu', srgb(28, 28, 29), 0.35, 0.7)
M['wood'] = add_tex(mat('wood', srgb(128, 92, 64), 0.6), 'hboards', 1, 0.25, srgb(100, 72, 50), ribs=0.105, grain=4)
M['wooddoor'] = add_tex(mat('wooddoor', srgb(122, 86, 58), 0.55), 'vboards', 1, 0.15, srgb(96, 66, 44), ribs=0.12, grain=4)
M['yakisugi'] = add_tex(mat('yakisugi', srgb(48, 38, 30), 0.75), 'vboards', 1, 0.3, srgb(66, 52, 40), ribs=0.11, grain=5)
M['deck'] = add_tex(mat('deck', srgb(130, 100, 72), 0.7), 'vboards', 1, 0.2, srgb(105, 80, 58), ribs=0.12, grain=4)
M['glass'] = mat('glass', (0.8, 0.85, 0.85), 0.02, 0.0, trans=1.0)
ib = srgb(70, 62, 54) if not DUSK else srgb(255, 205, 150)
M['interior'] = mat('interior', srgb(60, 54, 48), 0.9, emis=(ib, 0.08 if not DUSK else 2.2) )
M['interior2'] = mat('interior2', srgb(90, 80, 68), 0.9, emis=(ib, 0.05 if not DUSK else 1.2))
M['concrete'] = add_tex(mat('concrete', srgb(178, 174, 166), 0.85), 'noise', 6, 0.08, srgb(158, 155, 148))
M['asphalt'] = add_tex(mat('asphalt', srgb(62, 62, 64), 0.95), 'noise', 55, 0.3, srgb(78, 77, 78))
M['gutter'] = add_tex(mat('gutter', srgb(150, 147, 140), 0.9), 'noise', 20, 0.15, srgb(120, 118, 112))
M['gravel'] = add_tex(mat('gravel', srgb(120, 116, 108), 0.95), 'noise', 90, 0.6, srgb(160, 155, 146))
M['blackgravel'] = add_tex(mat('blackgravel', srgb(40, 40, 42), 0.9), 'noise', 110, 0.6, srgb(70, 70, 72))
M['soil'] = add_tex(mat('soil', srgb(78, 66, 52), 1.0), 'noise', 25, 0.3, srgb(95, 84, 68))
M['grass'] = add_tex(mat('grass', srgb(70, 96, 48), 0.95), 'noise', 60, 0.5, srgb(96, 118, 60))
M['bark'] = mat('bark', srgb(120, 112, 100), 0.85)
M['bark2'] = mat('bark2', srgb(70, 58, 48), 0.85)
M['pole'] = add_tex(mat('pole', srgb(170, 168, 162), 0.8), 'noise', 8, 0.1, srgb(150, 148, 142))
M['wire'] = mat('wire', srgb(20, 20, 20), 0.6)
M['blockwall'] = add_tex(mat('blockwall', srgb(150, 148, 140), 0.9), 'noise', 14, 0.2, srgb(125, 122, 115))
M['nb_wall1'] = add_tex(mat('nb_wall1', srgb(205, 196, 178), 0.85), 'noise', 25, 0.08, srgb(190, 182, 165))
M['nb_wall2'] = add_tex(mat('nb_wall2', srgb(196, 200, 202), 0.8), 'noise', 25, 0.06, srgb(180, 184, 186))
M['nb_wall3'] = add_tex(mat('nb_wall3', srgb(214, 190, 140), 0.85), 'noise', 10, 0.1, srgb(196, 172, 125))
M['nb_wall4'] = add_tex(mat('nb_wall4', srgb(120, 112, 104), 0.85), 'noise', 25, 0.06, srgb(110, 104, 98))
M['tile'] = add_tex(mat('tile', srgb(70, 72, 76), 0.45, 0.2), 'roofribs', 1, 0.6, ribs=0.3)
M['nb_roof2'] = mat('nb_roof2', srgb(85, 80, 76), 0.6, 0.2)
M['nb_glass'] = mat('nb_glass', srgb(40, 46, 52), 0.08, 0.3)
M['fence_al'] = add_tex(mat('fence_al', srgb(90, 92, 94), 0.4, 0.6), 'hboards', 1, 0.3, ribs=0.12)
M['light'] = mat('light', (1, 1, 1), 0.5, emis=(srgb(255, 214, 170), 0.5 if not DUSK else 60.0))
M['car'] = mat('car', srgb(225, 226, 228), 0.25, 0.4)


# ---- 実写スキャン由来のPBR素材（Poly Haven, CC0）: 箱投影 + 実寸スケール
TEX = '/tmp/claude-0/s/745558819432/tex/'
def pbr(name, tid, size, rot=(0, 0, 0), tint=None, tint_mix=1.0, bright=1.0, sat=1.0,
        metal=0.0, rough_add=0.0, bump=0.4, bump_dist=0.01, emis=None):
    m = bpy.data.materials.new(name)
    nt = m.node_tree; N = nt.nodes; L = nt.links; P = N['Principled BSDF']
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1/size, 1/size, 1/size)
    mp.inputs['Rotation'].default_value = [math.radians(r) for r in rot]
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    def img(kind, noncolor):
        t = N.new('ShaderNodeTexImage'); t.projection = 'BOX'; t.projection_blend = 0.25
        t.image = bpy.data.images.load(TEX + f'{tid}_{kind}.jpg', check_existing=True)
        if noncolor: t.image.colorspace_settings.name = 'Non-Color'
        L.new(mp.outputs['Vector'], t.inputs['Vector']); return t
    d = img('Diffuse', False); r = img('Rough', True); h = img('Displacement', True)
    hsv = N.new('ShaderNodeHueSaturation'); hsv.inputs['Saturation'].default_value = sat
    hsv.inputs['Value'].default_value = bright
    L.new(d.outputs['Color'], hsv.inputs['Color'])
    col = hsv.outputs['Color']
    if tint:  # 写真の明暗ムラは残して色だけ置換
        bw = N.new('ShaderNodeRGBToBW'); L.new(d.outputs['Color'], bw.inputs['Color'])
        nrm = N.new('ShaderNodeMath'); nrm.operation = 'MULTIPLY'; nrm.inputs[1].default_value = 2.2
        L.new(bw.outputs[0], nrm.inputs[0])
        cl = N.new('ShaderNodeMath'); cl.operation = 'MULTIPLY_ADD'; cl.inputs[1].default_value = 0.35; cl.inputs[2].default_value = 0.65
        L.new(nrm.outputs[0], cl.inputs[0])
        mul = N.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
        mul.inputs['Factor'].default_value = 1.0
        mul.inputs['A'].default_value = (*tint, 1)
        cc = N.new('ShaderNodeCombineColor'); L.new(cl.outputs[0], cc.inputs[0]); L.new(cl.outputs[0], cc.inputs[1]); L.new(cl.outputs[0], cc.inputs[2])
        L.new(cc.outputs[0], mul.inputs['B'])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['Factor'].default_value = tint_mix
        L.new(col, mx.inputs['A']); L.new(mul.outputs['Result'], mx.inputs['B'])
        col = mx.outputs['Result']
    L.new(col, P.inputs['Base Color'])
    ra = N.new('ShaderNodeMath'); ra.operation = 'ADD'; ra.use_clamp = True; ra.inputs[1].default_value = rough_add
    L.new(r.outputs['Color'], ra.inputs[0]); L.new(ra.outputs[0], P.inputs['Roughness'])
    P.inputs['Metallic'].default_value = metal
    b = N.new('ShaderNodeBump'); b.inputs['Strength'].default_value = bump; b.inputs['Distance'].default_value = bump_dist
    L.new(h.outputs['Color'], b.inputs['Height']); L.new(b.outputs['Normal'], P.inputs['Normal'])
    return m

M['stucco'] = pbr('stucco', 'plaster_grey_04', 1.5, tint=srgb(150, 144, 134), tint_mix=0.7, bump=0.25)
M['plaster'] = pbr('plaster', 'plaster_grey_04', 1.5, tint=srgb(226, 222, 213), tint_mix=0.85, bump=0.2)
M['siding'] = pbr('siding', 'box_profile_metal_sheet', 2.0, tint=srgb(54, 56, 59), metal=0.55, rough_add=-0.05, bump=0.6, bump_dist=0.03)
M['roof'] = pbr('roof', 'box_profile_metal_sheet', 2.0, tint=srgb(48, 50, 53), metal=0.6, rough_add=-0.1, bump=0.6, bump_dist=0.03)
M['wooddoor'] = pbr('wooddoor', 'japanese_cedar_planks', 1.13, sat=0.75, bright=0.72)
M['wood'] = pbr('wood', 'japanese_cedar_planks', 1.13, rot=(90, 0, 0), sat=0.75, bright=0.68)
M['yakisugi'] = pbr('yakisugi', 'flamed_black_veneer', 1.0, rot=(0, 90, 0), bright=0.8, bump=0.5)
M['deck'] = pbr('deck', 'hinoki_planks', 1.89, sat=0.8, bright=0.8)
M['concrete'] = pbr('concrete', 'concrete_floor_01', 2.0, sat=0.6, bright=1.1, bump=0.2)
M['gutter'] = pbr('gutter', 'concrete_floor_01', 2.0, sat=0.5, bright=0.95, bump=0.3)
M['asphalt'] = pbr('asphalt', 'clean_asphalt', 2.1, sat=0.5, bump=0.5)
M['gravel'] = pbr('gravel', 'gravel_floor', 2.25, sat=0.25, bright=0.9, bump=0.8)
M['blockwall'] = pbr('blockwall', 'concrete_block_wall_03', 1.81, sat=0.35, bright=1.35, bump=0.4)
M['tile'] = pbr('tile', 'grey_roof_tiles', 3.0, sat=0.3, bright=0.85, bump=0.5)

def leafmat(name, c1, c2):
    m = bpy.data.materials.new(name)
    nt = m.node_tree; N = nt.nodes; L = nt.links; P = N['Principled BSDF']
    P.inputs['Roughness'].default_value = 0.55
    P.inputs['Subsurface Weight'].default_value = 0.0
    oi = N.new('ShaderNodeObjectInfo')
    at = N.new('ShaderNodeAttribute'); at.attribute_name = 'rnd'
    mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    mx.inputs['A'].default_value = (*c1, 1); mx.inputs['B'].default_value = (*c2, 1)
    L.new(at.outputs['Fac'], mx.inputs['Factor'])
    L.new(mx.outputs['Result'], P.inputs['Base Color'])
    tr = N.new('ShaderNodeBsdfTranslucent'); L.new(mx.outputs['Result'], tr.inputs['Color'])
    ms = N.new('ShaderNodeMixShader'); ms.inputs['Fac'].default_value = 0.3
    out = N['Material Output']
    L.new(P.outputs[0], ms.inputs[1]); L.new(tr.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs['Surface'])
    return m
M['leaf'] = leafmat('leaf', srgb(62, 98, 34), srgb(120, 150, 52))
M['leaf2'] = leafmat('leaf2', srgb(44, 74, 30), srgb(86, 116, 44))
M['leaf3'] = leafmat('leaf3', srgb(52, 80, 36), srgb(105, 128, 50))

# ---------------------------------------------------------------- helpers
def link(ob):
    sc.collection.objects.link(ob); return ob

def box(name, x0, x1, y0, y1, z0, z1, m, shadow=True):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1
        v.co.y = y0 if v.co.y < 0 else y1
        v.co.z = z0 if v.co.z < 0 else z1
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.data.materials.append(M[m] if isinstance(m, str) else m)
    if not shadow: ob.visible_shadow = False
    return ob

def prism_x(name, x0, x1, prof, m, roofm=None):
    """prof: list of (y,z) polygon (CCW seen from +x), extruded x0..x1"""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in prof]
    b = [bm.verts.new((x1, y, z)) for y, z in prof]
    n = len(prof)
    bm.faces.new(list(reversed(a))); bm.faces.new(b)
    for i in range(n):
        j = (i+1) % n
        bm.faces.new([a[i], a[j], b[j], b[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(M[m])
    if roofm:
        ob.data.materials.append(M[roofm])
        for p in ob.data.polygons:
            if p.normal.z > 0.3: p.material_index = 1
    return ob

def prism_y(name, y0, y1, prof, m):
    """prof (x,z) extruded along y"""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for x, z in prof]
    b = [bm.verts.new((x, y1, z)) for x, z in prof]
    n = len(prof)
    bm.faces.new(a); bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i+1) % n
        bm.faces.new([a[i], b[i], b[j], a[j]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.data.materials.append(M[m])
    return ob

def cut(target, cutter, keep=False):
    md = target.modifiers.new('b', 'BOOLEAN'); md.object = cutter; md.operation = 'DIFFERENCE'
    md.solver = 'EXACT'; md.material_mode = 'TRANSFER'
    bpy.context.view_layer.objects.active = target
    for o in bpy.context.view_layer.objects: o.select_set(False)
    target.select_set(True)
    bpy.ops.object.modifier_apply(modifier=md.name)
    if not keep: bpy.data.objects.remove(cutter)

def window(target, face, c, u0, u1, z0, z1, depth=0.6, inset=0.07, mullions=0, frame=0.04,
           interior='interior', glass=True, sill=True):
    """face: 'W','E','S','N'; c = face coordinate (x for W/E, y for S/N); u along face"""
    s = -1 if face in ('W', 'S') else 1   # outward normal sign
    if face in ('W', 'E'):
        cx0, cx1 = (c - 0.05*(-s), c - depth*s) if True else (0, 0)
        xa, xb = sorted([c + 0.05*s, c - depth*s])
        cutter = box('cut', xa, xb, u0, u1, z0, z1, interior)
    else:
        ya, yb = sorted([c + 0.05*s, c - depth*s])
        cutter = box('cut', u0, u1, ya, yb, z0, z1, interior)
    cut(target, cutter)
    gpos = c - inset*s
    def fr(ua, ub, za, zb, th=0.06):
        if face in ('W', 'E'):
            xa, xb = sorted([gpos - th*s*0.5, gpos + th*s*0.5]); box('fr', xa, xb, ua, ub, za, zb, 'alu')
        else:
            ya, yb = sorted([gpos - th*s*0.5, gpos + th*s*0.5]); box('fr', ua, ub, ya, yb, za, zb, 'alu')
    f = frame
    fr(u0, u1, z0, z0+f); fr(u0, u1, z1-f, z1); fr(u0, u0+f, z0, z1); fr(u1-f, u1, z0, z1)
    for k in range(1, mullions+1):
        um = u0 + (u1-u0)*k/(mullions+1); fr(um-0.02, um+0.02, z0, z1)
    if glass:
        g = gpos - 0.005*s
        if face in ('W', 'E'):
            xa, xb = sorted([g, g - 0.006*s]); ob = box('gl', xa, xb, u0+f, u1-f, z0+f, z1-f, 'glass')
        else:
            ya, yb = sorted([g, g - 0.006*s]); ob = box('gl', u0+f, u1-f, ya, yb, z0+f, z1-f, 'glass')
        ob.visible_shadow = False

def roof_slab(name, x0, x1, y_a, z_a, y_b, z_b, ov=0.12, th=0.07):
    # 斜面 (y_a,z_a)->(y_b,z_b) を ov だけ延長
    d = Vector((0, y_b - y_a, z_b - z_a)).normalized()
    pa = Vector((0, y_a, z_a)) - d*ov*(1 if True else 0)
    pb = Vector((0, y_b, z_b))
    nrm = Vector((0, -d.z, d.y))
    if nrm.z < 0: nrm = -nrm
    prof = [(pa.y, pa.z), (pb.y, pb.z), (pb.y + nrm.y*th, pb.z + nrm.z*th), (pa.y + nrm.y*th, pa.z + nrm.z*th)]
    ob = prism_x(name, x0 - 0.08, x1 + 0.08, prof, 'fascia')
    ob.data.materials.append(M['roof'])
    for p in ob.data.polygons:
        if p.normal.z > 0.3: p.material_index = 1
    return ob

# ================================================================ 案2: 容積最大・コの字パティオ・ビルトインガレージ
# 法規前提: 建ぺい60%(準防火地域×準耐火建築物の緩和) / 容積150% / 第一種高度地区 北側 H=5+0.6d
#           道路斜線 1.25×(道路幅4.0+後退距離×2) / 2階建て・軒高7m以下で日影対象外
# 配置: 外周 民法50cm確保 → 外形 6.07m × 18.44m、南に開く中庭を抜いて建築面積=82.4㎡(60%)
# ---- 色彩: パティオ画像（白い左官壁・オーク・黒の細い枠・淡いグレーの石）に合わせる
M['plaster'] = pbr('plaster', 'white_stucco_02', 1.8, tint=srgb(236, 232, 224), tint_mix=0.85, bump=0.35)
M['oak'] = pbr('oak', 'oak_wood_planks', 1.2, rot=(90, 0, 0), sat=0.85, bright=0.95)        # 横羽目（ガレージ扉）
M['oakv'] = pbr('oakv', 'white_oak_veneer', 0.5, sat=0.9, bright=1.0)                        # 縦目（玄関扉・軒天）
M['oakfence'] = pbr('oakfence', 'white_oak_veneer', 0.5, sat=0.9, bright=0.85)
M['deck'] = pbr('deck', 'oak_wood_planks', 1.2, sat=0.8, bright=0.85)
M['roof'] = pbr('roof', 'box_profile_metal_sheet', 2.0, tint=srgb(72, 72, 72), metal=0.55, rough_add=-0.05, bump=0.6, bump_dist=0.03)
M['stone'] = pbr('stone', 'concrete_floor_01', 2.0, sat=0.3, bright=1.25, bump=0.15)
M['fascia'] = mat('fascia', srgb(34, 34, 35), 0.4, 0.6)

# ---------------------------------------------------------------- site / ground
SD = 19.44; SW = 7.07
box('ground', -60, 80, -60, 80, -0.3, -0.02, 'grass')
box('road', -4.0, 0.0, -80, 80, -0.3, 0.0, 'asphalt')
box('gutterE', -0.35, 0.0, -80, 80, -0.3, 0.012, 'gutter')
box('gutterW', -4.0, -3.7, -80, 80, -0.3, 0.012, 'gutter')
box('site_gravel', 0, SD, 0, SW, -0.3, 0.015, 'gravel')
box('apron', 0.0, 0.5, 0.5, 4.3, -0.3, 0.03, 'stone')
box('approach', 0.0, 1.5, 4.45, 5.95, -0.3, 0.035, 'stone')
box('approach_gap', 0.0, 0.5, 4.3, 4.45, -0.3, 0.02, 'blackgravel')

# ---------------------------------------------------------------- building
X0, X1 = 0.5, 18.94          # 外形（東西）
Y0, Y1 = 0.5, 6.57           # 外形（南北）
XW, XE = 6.3, 13.7           # 中庭の東西範囲
YP = 4.5                     # 中庭の北端（北棟の南面）
YR = 2.57                    # 棟位置（北境界から4.5m）
H_N, H_R, H_S = 5.2, 7.55, 6.5   # 北軒(高度斜線5.3内) / 棟(7.7内) / 南軒
wing = [(Y0, 0.0), (Y1, 0.0), (Y1, H_N), (YR, H_R), (Y0, H_S)]
west = prism_x('Wwing', X0, XW, wing, 'plaster', 'roof')
east = prism_x('Ewing', XE, X1, wing, 'plaster', 'roof')
H_B = H_N + 0.6 * (Y1 - YP)  # 北棟: 北側の高度斜線と同じ勾配の片流れ
north = prism_x('Nbar', XW, XE, [(YP, 0.0), (Y1, 0.0), (Y1, H_N), (YP, H_B)], 'plaster', 'roof')

# 屋根の鼻先（薄い黒）
def edge(name, x0, x1, ya, za, yb, zb):
    roof_slab(name, x0, x1, ya, za, yb, zb, ov=0.06, th=0.05)
edge('Wr_s', X0, XW, Y0, H_S, YR, H_R); edge('Wr_n', X0, XW, Y1, H_N, YR, H_R)
edge('Er_s', XE, X1, Y0, H_S, YR, H_R); edge('Er_n', XE, X1, Y1, H_N, YR, H_R)
edge('Nr', XW - 0.08, XE + 0.08, Y1, H_N, YP, H_B)

# 道路斜線カット（西端）: z <= 1.25*(4.0 + a + x), a=0.5（後退距離）
def road_cut():
    return prism_y('rcut', -3, 10, [(-2.0, 1.25 * (4.0 + 0.5 + -2.0)), (8.0, 1.25 * (4.0 + 0.5 + 8.0)), (8.0, 40), (-2.0, 40)], 'roof')
for o in [west] + [ob for ob in list(sc.objects) if ob.name.startswith(('Wr_s', 'Wr_n'))]:
    cut(o, road_cut())

# ---- 西面（道路側）: ガレージ + 玄関ニッチ（深さ1.0）
cut(west, box('c', X0 - 0.05, X0 + 0.3, 0.75, 3.75, -0.1, 2.35, 'interior'))
box('gdoor', X0 + 0.25, X0 + 0.29, 0.75, 3.75, 0.0, 2.35, 'oak')
cut(west, box('c', X0 - 0.05, X0 + 1.0, 4.45, 5.95, -0.1, 2.5, 'plaster'))
box('edoor', X0 + 0.95, X0 + 0.99, 4.6, 5.5, 0.04, 2.45, 'oakv')
box('ehandle', X0 + 0.93, X0 + 0.95, 4.68, 4.70, 0.8, 1.8, 'alu')
box('eslit', X0 + 0.96, X0 + 1.0, 5.55, 5.9, 0.04, 2.45, 'glass')
box('esoffit', X0, X0 + 1.0, 4.45, 5.95, 2.48, 2.5, 'oakv')
box('elight', X0 + 0.35, X0 + 0.6, 5.05, 5.3, 2.46, 2.475, 'light')
box('estep', X0, X0 + 1.0, 4.45, 5.95, 0.0, 0.08, 'stone')
# 2F 西面: 縦スリット + 地窓的な横長窓（道路からの視線を避ける）
window(west, 'W', X0, 1.2, 1.6, 3.4, 5.6, depth=0.5)
window(west, 'W', X0, 4.0, 5.6, 3.3, 4.1, depth=0.5)
# 南面（西棟）2F
window(west, 'S', Y0, 1.6, 3.0, 3.8, 5.2, depth=0.5, mullions=1)
window(west, 'S', Y0, 4.0, 5.4, 3.8, 5.2, depth=0.5)
# 中庭側: ガレージと中庭のガラス間仕切り（ガレージビュー）、2F正方形窓
window(west, 'E', XW, 0.8, 3.7, 0.0, 2.4, depth=1.2, mullions=1, interior='interior2')
window(west, 'E', XW, 2.6, 3.6, 3.9, 4.9, depth=0.4)
# 北棟: 1F パティオギャラリー全面ガラス、2F 横連窓
window(north, 'S', YP, XW + 0.15, XE - 0.15, 0.0, 2.45, depth=1.4, mullions=3, interior='interior2')
window(north, 'S', YP, XW + 0.6, XE - 0.6, 3.9, 5.0, depth=0.5, mullions=2)
# 東棟: LDK → 中庭 大開口（引違い）、2F 正方形窓
window(east, 'W', XE, 0.75, 4.3, 0.0, 2.45, depth=1.6, mullions=1)
window(east, 'W', XE, 2.4, 3.4, 3.9, 4.9, depth=0.4)
# 東棟 南面
window(east, 'S', Y0, 14.4, 18.2, 0.0, 2.2, depth=1.4, mullions=2)
window(east, 'S', Y0, 14.3, 15.8, 3.8, 5.2, depth=0.5)
window(east, 'S', Y0, 16.8, 18.3, 3.8, 5.2, depth=0.5)
# 北面 小窓
window(west, 'N', Y1, 2.6, 3.4, 3.8, 4.5, depth=0.4)
window(east, 'N', Y1, 15.0, 16.6, 1.3, 1.9, depth=0.4)
window(north, 'N', Y1, 8.0, 9.6, 1.4, 2.0, depth=0.4)
# 縦樋（黒）
for (x, y) in ((XW - 0.04, Y0 + 0.03), (X1 - 0.04, Y0 + 0.03)):
    box('dp', x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.0, 6.4, 'alu')

# ---------------------------------------------------------------- 中庭（パティオ画像に合わせる）
box('deck', XW, XE, 2.1, YP, 0.0, 0.30, 'deck')
box('court_gravel', XW, XE, Y0, 2.1, -0.3, 0.03, 'gravel')
for i in range(4):
    box('stone', 7.2 + i * 1.5, 7.8 + i * 1.5, 1.0 + (i % 2) * 0.3, 1.45 + (i % 2) * 0.3, 0.0, 0.06, 'stone')
# 南面: オークの縦格子フェンス H2.0（光と風は通し、視線は切る）
for k in range(int((XE - XW) / 0.09)):
    x = XW + 0.02 + k * 0.09
    box('lv', x, x + 0.045, 0.12, 0.17, 0.0, 2.0, 'oakfence')
box('lvtop', XW, XE, 0.10, 0.19, 2.0, 2.04, 'fascia')
box('wall_s', 0.0, XW, 0.02, 0.15, 0.0, 0.4, 'blockwall')
box('wall_se', XE, SD, 0.02, 0.15, 0.0, 0.4, 'blockwall')
box('wall_n', 0.4, SD, 7.12, 7.27, 0.0, 0.5, 'blockwall')
box('fence_n', 0.4, SD, 7.17, 7.21, 0.5, 1.6, 'fence_al')

# ---------------------------------------------------------------- vegetation
def tree(name, loc, height=5.0, trunks=4, spread=1.6, leaves=4500, lm='leaf', bark='bark', leaf_size=0.07, crown_z=0.45):
    rnd = random.Random(hash(name) & 0xffff)
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    lme = bpy.data.meshes.new(name+'_l'); lbm = bmesh.new()
    pts = []
    def seg(p0, p1, r0, r1):
        d = (p1 - p0); L = d.length
        if L < 1e-4: return
        q = d.to_track_quat('Z', 'Y').to_matrix()
        sides = 5
        ra = [bm.verts.new(p0 + q @ Vector((math.cos(a)*r0, math.sin(a)*r0, 0))) for a in [i*2*math.pi/sides for i in range(sides)]]
        rb = [bm.verts.new(p1 + q @ Vector((math.cos(a)*r1, math.sin(a)*r1, 0))) for a in [i*2*math.pi/sides for i in range(sides)]]
        for i in range(sides):
            j = (i+1) % sides
            bm.faces.new([ra[i], ra[j], rb[j], rb[i]])
    def branch(p, d, length, r, depth):
        n = 4
        cur = p.copy(); dd = d.copy()
        for k in range(n):
            dd = (dd + Vector((rnd.uniform(-.25, .25), rnd.uniform(-.25, .25), rnd.uniform(-0.05, .12)))).normalized()
            nxt = cur + dd*length/n
            seg(cur, nxt, r*(1-k/n*0.5), r*(1-(k+1)/n*0.5))
            cur = nxt
            if depth > 0 and k >= 1:
                for _ in range(2 if depth > 1 else 1):
                    nd = (dd + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.1, 0.6)))).normalized()
                    branch(cur, nd, length*rnd.uniform(0.45, 0.65), r*0.5, depth-1)
            if depth == 0 or k == n-1:
                pts.append(cur.copy())
    base_p = Vector(loc)
    for t in range(trunks):
        a = t*2*math.pi/trunks + rnd.uniform(-.4, .4)
        tilt = rnd.uniform(0.12, 0.3)
        d = Vector((math.cos(a)*tilt, math.sin(a)*tilt, 1)).normalized()
        branch(base_p + Vector((math.cos(a)*0.05, math.sin(a)*0.05, 0)), d, height*rnd.uniform(0.75, 0.95), 0.035, 3)
    # leaves: clustered around tips, only upper crown
    cz = loc[2] + height*crown_z
    pts = [p for p in pts if p.z > cz] or pts
    rattr = lbm.faces.layers.float.new('rnd')
    for i in range(leaves):
        c = rnd.choice(pts)
        off = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 0.6)))*spread*0.11
        p = c + off
        rot = Matrix.Rotation(rnd.uniform(0, 6.28), 3, 'Z') @ Matrix.Rotation(rnd.uniform(-1.2, 1.2), 3, 'X')
        s = leaf_size*rnd.uniform(0.7, 1.3)
        vs = [lbm.verts.new(p + rot @ Vector(v)) for v in ((-s*0.5, 0, 0), (0, -s*0.28, 0), (s*0.5, 0, 0), (0, s*0.28, 0))]
        f = lbm.faces.new(vs); f[rattr] = rnd.random()
    bm.to_mesh(me); bm.free(); lbm.to_mesh(lme); lbm.free()
    # face attribute -> point domain via mesh attribute
    o1 = link(bpy.data.objects.new(name, me)); o1.data.materials.append(M[bark])
    o2 = link(bpy.data.objects.new(name+'_l', lme)); o2.data.materials.append(M[lm])
    for p in o1.data.polygons: p.use_smooth = True

def shrub(name, loc, r=0.45, n=1500, lm='leaf2', h=0.6):
    rnd = random.Random(hash(name) & 0xffff)
    lme = bpy.data.meshes.new(name); lbm = bmesh.new()
    rattr = lbm.faces.layers.float.new('rnd')
    for i in range(n):
        th = rnd.uniform(0, 6.28); ph = rnd.uniform(0, math.pi/2)
        rr = r*rnd.uniform(0.6, 1.0)
        p = Vector(loc) + Vector((math.cos(th)*math.cos(ph)*rr, math.sin(th)*math.cos(ph)*rr, math.sin(ph)*h*rnd.uniform(0.7, 1)))
        rot = Matrix.Rotation(rnd.uniform(0, 6.28), 3, 'Z') @ Matrix.Rotation(rnd.uniform(-1.4, 1.4), 3, 'X')
        s = 0.06*rnd.uniform(0.7, 1.3)
        vs = [lbm.verts.new(p + rot @ Vector(v)) for v in ((-s*0.5, 0, 0), (0, -s*0.3, 0), (s*0.5, 0, 0), (0, s*0.3, 0))]
        f = lbm.faces.new(vs); f[rattr] = rnd.random()
    lbm.to_mesh(lme); lbm.free()
    o = link(bpy.data.objects.new(name, lme)); o.data.materials.append(M[lm])

def grass_tufts(name, x0, x1, y0, y1, n=2500, h=0.35, lm='leaf3'):
    rnd = random.Random(hash(name) & 0xffff)
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rattr = bm.faces.layers.float.new('rnd')
    for i in range(n):
        p = Vector((rnd.uniform(x0, x1), rnd.uniform(y0, y1), 0.02))
        a = rnd.uniform(0, 6.28); lean = rnd.uniform(0.1, 0.5); hh = h*rnd.uniform(0.5, 1.1)
        tip = p + Vector((math.cos(a)*lean*hh, math.sin(a)*lean*hh, hh))
        w = 0.012
        side = Vector((-math.sin(a)*w, math.cos(a)*w, 0))
        f = bm.faces.new([bm.verts.new(p - side), bm.verts.new(p + side), bm.verts.new(tip)]); f[rattr] = rnd.random()
    bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me)); o.data.materials.append(M[lm])

# シンボルツリー（玄関脇・株立ちアオダモ）

# 植栽は最小限: 中庭のシンボルツリー1本（株立ち）と玄関脇の低木のみ
tree('patio_tree', (9.8, 3.1, 0.30), height=3.9, trunks=4, spread=1.1, leaves=8000, lm='leaf', leaf_size=0.07)
shrub('sh_e', (0.25, 5.85, 0.03), 0.22, n=500, h=0.35)
grass_tufts('g_p', 7.0, 12.9, 0.3, 1.9, 500, h=0.2)

# ---------------------------------------------------------------- context (近隣は控えめに・影を落とさない)
def house(name, x0, x1, y0, y1, h, wall, roof='tile', ridge='x', rh=1.6, shadow=True, hip=False):
    b = box(name, x0, x1, y0, y1, 0, h, wall, shadow)
    ov = 0.45
    if ridge == 'x':
        ym = (y0+y1)/2
        r = prism_x(name+'r', x0-ov, x1+ov, [(y0-ov, h-0.25), (y1+ov, h-0.25), (y1+ov, h-0.1), (ym, h+rh), (y0-ov, h-0.1)], roof)
    else:
        xm = (x0+x1)/2
        r = prism_y(name+'r', y0-ov, y1+ov, [(x0-ov, h-0.25), (x1+ov, h-0.25), (x1+ov, h-0.1), (xm, h+rh), (x0-ov, h-0.1)], roof)
    if not shadow: r.visible_shadow = False
    # 窓（簡易）
    if ridge in ('x', 'y'):
        for z in (0.9, 3.8) if h > 4 else (0.9,):
            for xx in range(int(x0)+1, int(x1)-1, 3):
                for yy, d in ((y0, -1),):
                    box('nw', xx, xx+1.6, y0-0.03, y0, z, z+1.2, 'nb_glass', shadow)
    return b

# 北隣（和瓦の2階建：現況写真の家）
house('nN', 1.6, 11.5, 8.0, 15.5, 5.6, 'nb_wall4', 'tile', 'x', 1.8)
box('nN_fence', 0.2, 11.5, 7.6, 7.7, 0, 1.4, 'fence_al')
house('nN2', 12.0, 20.0, 8.5, 15.0, 6.0, 'nb_wall1', 'nb_roof2', 'y', 1.5)
# 東隣（ベージュタイルのアパート）
house('nE', 21.0, 33.0, -2.0, 9.0, 8.6, 'nb_wall3', 'nb_roof2', 'x', 0.3)
# 南隣（グレーの2階建・影を落とさない）
house('nS', 14.0, 22.0, -14.0, -4.5, 5.8, 'nb_wall2', 'nb_roof2', 'x', 1.6, shadow=False)
box('nS_drive', 0.0, 14.0, -12.0, 0.0, -0.3, 0.02, 'concrete')
# removed: grass_tufts('gS', 0.6, 9.0, -3.0, -0.4, 2600, h=0.3)
# removed: for i,(xx,yy) in enumerate([(1.2,-1.0),(3.0,-0.9),(5.2,-1.2),(7.4,-0.9)]): shrub('shS%d'%i,(xx,yy,0.02),0.55,h=0.75)
# 道路向かい
house('nW1', -14.0, -5.5, 1.0, 9.0, 5.8, 'nb_wall1', 'tile', 'y', 1.7)
box('nW1_wall', -5.2, -4.4, -6.0, 12.0, 0, 1.2, 'blockwall')
box('nW1_fence', -5.0, -4.9, -6.0, 12.0, 1.2, 1.8, 'fence_al')
house('nW2', -13.0, -5.8, -9.5, -1.0, 5.6, 'nb_wall2', 'nb_roof2', 'y', 1.4)
house('nW3', -14.0, -5.5, 11.0, 19.0, 6.0, 'nb_wall3', 'tile', 'x', 1.6)
# 道路沿いの奥の家並み
for i, (yy, w) in enumerate([(17.0, 'nb_wall1'), (25.0, 'nb_wall2'), (33.0, 'nb_wall4'), (42.0, 'nb_wall1')]):
    house('nR%d' % i, 1.0, 10.0, yy, yy+6.5, 5.6 + (i % 2)*0.5, w, 'tile' if i % 2 == 0 else 'nb_roof2', 'x', 1.6)
    house('nRL%d' % i, -14.0, -5.5, yy + 4, yy + 10.5, 5.6, w, 'nb_roof2', 'y', 1.5)
    box('wallR%d' % i, 0.3, 10.0, yy-0.6, yy-0.45, 0, 1.3, 'blockwall')
for i, xx in enumerate([-30, -25]):
    pass
for i in range(6):  # 遠景
    house('far%d' % i, 22 + i*7, 28 + i*7, 12 + (i % 3)*4, 20 + (i % 3)*4, 6 + (i % 2)*3, ['nb_wall1', 'nb_wall2', 'nb_wall3'][i % 3], 'nb_roof2', 'x', 1.0)
house('farS', 18.0, 30.0, -16.0, -6.0, 9.0, 'nb_wall2', 'nb_roof2', 'x', 0.3)
# 街路樹的な遠景の緑
# removed: tree('bgtree1', (-6.0, 22.0, 0), height=6.5, trunks=2, spread=3.0, leaves=12000, lm='leaf2', bark='bark2', leaf_size=0.14)
tree('bgtree2', (12.0, 17.0, 0), height=7.0, trunks=2, spread=3.0, leaves=12000, lm='leaf2', bark='bark2', leaf_size=0.14)

# 電柱・電線（現況写真の位置：北西角）
def pole(name, x, y, h=12.0):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.17, radius2=0.11, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, h/2))
    bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me)); o.data.materials.append(M['pole'])
    for p in o.data.polygons: p.use_smooth = True
    box(name+'arm', x-0.05, x+0.05, y-0.9, y+0.9, h-1.0, h-0.9, 'alu')
    box(name+'arm2', x-0.05, x+0.05, y-0.7, y+0.7, h-2.2, h-2.1, 'alu')
    box(name+'tr', x+0.15, x+0.6, y-0.25, y+0.25, h-4.2, h-3.2, 'pole')
    return (x, y, h)
p1 = pole('pole1', -0.25, 7.6)
p2 = pole('pole2', -0.25, 37.6)
p0 = pole('pole0', -0.25, -22.4)
def wire(a, b, sag=0.5, r=0.012):
    cu = bpy.data.curves.new('w', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r
    sp = cu.splines.new('POLY'); n = 16; sp.points.add(n)
    for i in range(n+1):
        t = i/n; p = Vector(a).lerp(Vector(b), t); p.z -= sag*4*t*(1-t)
        sp.points[i].co = (*p, 1)
    o = link(bpy.data.objects.new('wire', cu)); o.data.materials.append(M['wire']); o.visible_shadow = False
for (pa, pb) in ((p0, p1), (p1, p2)):
    for dy, dz, s in ((-0.8, -0.95, 0.6), (0.8, -0.95, 0.6), (-0.6, -2.15, 0.7), (0.6, -2.15, 0.7), (0.0, -3.6, 0.9)):
        wire((pa[0], pa[1]+dy, pa[2]+dz), (pb[0], pb[1]+dy, pb[2]+dz), s)
# 引込線
wire((p1[0], p1[1]-0.6, p1[2]-2.15), (2.3, 5.8, 5.0), 0.25, 0.008)

# ---------------------------------------------------------------- lighting
world = bpy.data.worlds.new('sky'); sc.world = world
wn = world.node_tree.nodes; wl = world.node_tree.links
bg = wn['Background']; sky = wn.new('ShaderNodeTexSky')
sky.sky_type = 'MULTIPLE_SCATTERING'
if not DUSK:
    az, el = 215.0, 38.0
    sun_strength = 4.6; sky_strength = 0.15
else:
    az, el = 290.0, 0.5
    sun_strength = 0.0; sky_strength = 0.35
sky.sun_elevation = math.radians(el)
sky.sun_rotation = math.radians(90 - az)  # blender: 0 = +X(東) から反時計回り
sky.sun_disc = False
try:
    sky.air_density = 1.0; sky.aerosol_density = 1.6
except Exception: pass
tcw = wn.new('ShaderNodeTexCoord')
mp = wn.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.0, 1.0, 4.0)
wl.new(tcw.outputs['Generated'], mp.inputs['Vector'])
nzw = wn.new('ShaderNodeTexNoise'); nzw.inputs['Scale'].default_value = 2.2; nzw.inputs['Detail'].default_value = 10; nzw.inputs['Roughness'].default_value = 0.62
wl.new(mp.outputs['Vector'], nzw.inputs['Vector'])
crw = wn.new('ShaderNodeMapRange'); crw.inputs['From Min'].default_value = 0.56; crw.inputs['From Max'].default_value = 0.78
wl.new(nzw.outputs['Fac'], crw.inputs['Value'])
sepw = wn.new('ShaderNodeSeparateXYZ'); wl.new(tcw.outputs['Generated'], sepw.inputs['Vector'])
hz = wn.new('ShaderNodeMapRange'); hz.inputs['From Min'].default_value = 0.02; hz.inputs['From Max'].default_value = 0.25
wl.new(sepw.outputs['Z'], hz.inputs['Value'])
mm = wn.new('ShaderNodeMath'); mm.operation = 'MULTIPLY'
wl.new(crw.outputs['Result'], mm.inputs[0]); wl.new(hz.outputs['Result'], mm.inputs[1])
mm2 = wn.new('ShaderNodeMath'); mm2.operation = 'MULTIPLY'; mm2.inputs[1].default_value = 0.85
wl.new(mm.outputs[0], mm2.inputs[0])
cmx = wn.new('ShaderNodeMix'); cmx.data_type = 'RGBA'
wl.new(sky.outputs['Color'], cmx.inputs['A'])
cmx.inputs['B'].default_value = (6.0, 6.0, 6.2, 1) if not DUSK else (2.2, 1.1, 0.8, 1)
wl.new(mm2.outputs[0], cmx.inputs['Factor'])
wl.new(cmx.outputs['Result'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = sky_strength
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = sun_strength; sun.angle = math.radians(0.8)
sun.color = (1.0, 0.93, 0.84) if not DUSK else (1.0, 0.55, 0.30)
so = link(bpy.data.objects.new('sun', sun))
d = Vector((math.sin(math.radians(az))*math.cos(math.radians(el)), math.cos(math.radians(az))*math.cos(math.radians(el)), math.sin(math.radians(el))))
so.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
if DUSK:
    # 室内照明（窓の奥）と外構照明
    for (x, y, z, e) in [(4.5, 3.5, 4.6, 120), (15.8, 3.6, 4.6, 120), (16.0, 3.8, 1.3, 260), (10.0, 5.0, 1.4, 220), (10.0, 5.2, 4.9, 90), (4.0, 2.5, 1.3, 60)]:
        L = bpy.data.lights.new('pl', 'POINT'); L.energy = e; L.color = (1.0, 0.78, 0.55); L.shadow_soft_size = 0.4
        o = link(bpy.data.objects.new('pl', L)); o.location = (x, y, z)
    for (x, y) in [(9.3, 2.6), (12.5, 1.2), (7.5, 1.6)]:
        L = bpy.data.lights.new('up', 'SPOT'); L.energy = 40; L.color = (1.0, 0.8, 0.55); L.spot_size = math.radians(60)
        o = link(bpy.data.objects.new('up', L)); o.location = (x, y, 0.1); o.rotation_euler = (math.pi, 0, 0)
    L = bpy.data.lights.new('niche', 'SPOT'); L.energy = 60; L.color = (1.0, 0.8, 0.55); L.spot_size = math.radians(80)
    o = link(bpy.data.objects.new('niche', L)); o.location = (0.97, 5.18, 2.45); o.rotation_euler = (0, 0, 0)
    L = bpy.data.lights.new('street', 'SPOT'); L.energy = 400; L.color = (1.0, 0.92, 0.82); L.spot_size = math.radians(110)
    o = link(bpy.data.objects.new('street', L)); o.location = (-1.2, 7.6, 7.6); o.rotation_euler = (0, 0, 0)


if '--envelope' in sys.argv:   # 法規ボリューム（道路斜線・北側高度斜線・絶対高さ10m）を半透明で重ねる
    em = bpy.data.materials.new('env'); P = em.node_tree.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (0.9, 0.12, 0.08, 1); P.inputs['Alpha'].default_value = 0.22
    P.inputs['Emission Color'].default_value = (0.9, 0.12, 0.08, 1); P.inputs['Emission Strength'].default_value = 0.3
    def quad(name, pts):
        me = bpy.data.meshes.new(name); me.from_pydata(pts, [], [list(range(len(pts)))]); me.update()
        o = link(bpy.data.objects.new(name, me)); o.data.materials.append(em); o.visible_shadow = False
    # 道路斜線（反対側道路境界から1.25、後退緩和0.5m）
    f = lambda x: 1.25 * (4.0 + 0.5 + x)
    xr = (10.0 / 1.25) - 4.5
    quad('env_road', [(0.0, 0.0, f(0.0)), (0.0, SW, f(0.0)), (xr, SW, 10.0), (xr, 0.0, 10.0)])
    # 北側 第一種高度斜線 5+0.6d
    g = lambda y: 5.0 + 0.6 * (SW - y)
    yr = SW - (10.0 - 5.0) / 0.6
    quad('env_north', [(0.0, SW, g(SW)), (SD, SW, g(SW)), (SD, yr, 10.0), (0.0, yr, 10.0)])
    quad('env_abs', [(xr, 0.0, 10.0), (SD, 0.0, 10.0), (SD, yr, 10.0), (xr, yr, 10.0)])

# ---------------------------------------------------------------- camera
cam = bpy.data.cameras.new('cam'); co = link(bpy.data.objects.new('cam', cam)); sc.camera = co
cam.sensor_width = 36
def aim(loc, target, lens, shift_y, shift_x=0.0):
    co.location = loc
    dvec = Vector(target) - Vector(loc); dvec.z = 0  # 水平に保つ（2点透視）
    co.rotation_euler = dvec.to_track_quat('-Z', 'Y').to_euler()
    cam.lens = lens; cam.shift_y = shift_y; cam.shift_x = shift_x
if VIEW == 'A':   # 道路南西から：玄関・ガレージ＋南の中庭側
    aim((-3.4, -7.5, 1.6), (8.6, 4.6, 1.6), 22, 0.16, 0.0)
    rx, ry = RES, int(RES*2/3)
elif VIEW == 'B':  # 道路正面から：西ファサード（非対称切妻の妻面）
    aim((-9.5, 3.4, 1.55), (8.0, 3.4, 1.55), 22, 0.20)
    for o in sc.objects:
        if o.name.startswith(('nW1', 'nW2')) or (o.type == 'MESH' and max((o.matrix_world @ Vector(v)).x for v in o.bound_box) < -3.9 and o.name.startswith('nw')): o.hide_render = True
    rx, ry = RES, int(RES*2/3)
elif VIEW == 'C':  # 道路北西から（現況写真の電柱側）
    aim((-3.2, 14.5, 1.6), (6.0, 2.5, 1.6), 24, 0.16, 0.0)
    rx, ry = RES, int(RES*2/3)
elif VIEW == 'D':  # 俯瞰（南西上空）: 中庭構成の説明用
    co.location = (-14, -16, 16)
    co.rotation_euler = (Vector((9.5, 3.6, 2.5)) - Vector((-14, -16, 16))).to_track_quat('-Z', 'Y').to_euler()
    cam.lens = 32; rx, ry = RES, int(RES*2/3)

# ---------------------------------------------------------------- render
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.02
sc.cycles.use_denoising = True
try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
except Exception as e: print('denoiser', e)
sc.cycles.max_bounces = 6; sc.cycles.transmission_bounces = 4; sc.cycles.glossy_bounces = 3
sc.render.resolution_x = rx; sc.render.resolution_y = ry; sc.render.resolution_percentage = 100
try:
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Base Contrast' if not DUSK else 'AgX - Base Contrast'
except Exception as e:
    print('cm', e)
sc.view_settings.exposure = 0.0 if not DUSK else 0.4
# 撮影条件: 絞りF8（35mm換算）、ピントは建物
cam.dof.use_dof = True; cam.dof.aperture_fstop = 8.0
cam.dof.focus_distance = 10.0 if VIEW != 'D' else 25.0
if '--clay' in sys.argv:
    clay = mat('clay', (0.8, 0.8, 0.8), 0.9)
    sc.view_layers[0].material_override = clay
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = OUT
if '--blend' in sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=OUT.replace('.png', '.blend'))
bpy.ops.render.render(write_still=True)
print('DONE', OUT)
