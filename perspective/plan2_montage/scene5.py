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
# 配置: 軒先・樋・けらば水切りを含む最外部を全境界から50cm以上 → 外壁面は60cm後退
#       外形 5.87m × 18.24m、中庭 7.4m × 3.4m を抜いて建築面積 81.91㎡(59.6%)
# ---- 色彩: パティオ画像（白い左官壁・オーク・黒の細い枠・淡いグレーの石）に合わせる
M['plaster'] = pbr('plaster', 'boardcon', 1.5, tint=srgb(194, 181, 162), tint_mix=0.55, sat=0.45, bright=1.35, bump=0.9, bump_dist=0.008)   # 杉板型枠コンクリート打放し（温かみのあるグレーベージュ）
M['sand'] = pbr('sand', 'plaster_grey_04', 1.5, tint=srgb(206, 186, 156), tint_mix=0.9, bump=0.15)          # 玄関ニッチ内: 砂色の左官
M['walnut'] = pbr('walnut', 'black_walnut_veneer_01', 0.6, tint=srgb(80, 50, 35), tint_mix=0.9, bump=0.2)  # 濃いウォルナット
M['walnut_d'] = pbr('walnut_d', 'black_walnut_veneer_01', 0.6, tint=srgb(52, 34, 24), tint_mix=0.9, bump=0.2)
M['lava'] = pbr('lava', 'volcanic_rock_tiles', 1.1, tint=srgb(40, 40, 41), tint_mix=0.6, sat=0.4, bump=1.0, bump_dist=0.02)  # 黒い溶岩石の割石積み
M['steel'] = mat('steel', srgb(38, 38, 40), 0.45, 0.7)
M['oak'] = pbr('oak', 'oak_wood_planks', 1.2, rot=(90, 0, 0), sat=0.85, bright=0.95)        # 横羽目（ガレージ扉）
M['oakv'] = pbr('oakv', 'white_oak_veneer', 0.5, sat=0.9, bright=1.0)                        # 縦目（玄関扉・軒天）
M['oakfence'] = pbr('oakfence', 'white_oak_veneer', 0.5, sat=0.9, bright=0.85)
M['deck'] = pbr('deck', 'oak_wood_planks', 1.2, sat=0.8, bright=0.85)
M['roof'] = pbr('roof', 'box_profile_metal_sheet', 2.0, tint=srgb(52, 52, 54), metal=0.55, rough_add=-0.05, bump=0.6, bump_dist=0.03)
M['stone'] = pbr('stone', 'concrete_floor_01', 2.0, sat=0.3, bright=1.05, bump=0.15)
M['fascia'] = mat('fascia', srgb(40, 40, 42), 0.45, 0.6)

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
RB = 0.7                     # 道路境界線: 2軒先の灰色ルーバーフェンス（道路側の面）に揃える＝現況縁石ラインから0.7m後退
X0, X1 = RB + 0.6, 18.84     # 外壁面（東西）: 道路境界・東境界から0.60m（最外部0.50m）
Y0, Y1 = 0.6, 6.47           # 外壁面（南北）: 境界から0.60m
XW, XE = 7.0, 14.0           # 中庭の東西範囲（ガレージ奥行き5.45m確保）
YP = 4.0                     # 中庭の北端（北棟の南面）: 建ぺい60%に収める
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
GY0, GY1 = 0.9, 3.9
cut(west, box('c', X0 - 0.05, X0 + 0.3, GY0, GY1, -0.1, 2.6, 'interior'))
box('gdoor', X0 + 0.25, X0 + 0.29, GY0, GY1, 0.0, 2.35, 'walnut_d')
_n = int((GY1 - GY0 - 0.04) / 0.05)
for k in range(_n):
    y = GY0 + 0.03 + k * 0.05
    box('gslat', X0 + 0.20, X0 + 0.25, y, y + 0.028, 0.0, 2.35, 'walnut')
box('glintel', X0 + 0.02, X0 + 0.3, GY0, GY1, 2.35, 2.6, 'steel')
cut(west, box('c', X0 - 0.05, X0 + 1.0, 4.45, 5.95, -0.1, 2.5, 'sand'))
box('edoor', X0 + 0.95, X0 + 0.99, 4.6, 5.5, 0.04, 2.45, 'walnut')
box('ehandle', X0 + 0.93, X0 + 0.95, 4.68, 4.70, 0.8, 1.8, 'alu')
box('eslit', X0 + 0.96, X0 + 1.0, 5.55, 5.9, 0.04, 2.45, 'glass')
box('esoffit', X0, X0 + 1.0, 4.45, 5.95, 2.48, 2.5, 'walnut')
box('elight', X0 + 0.35, X0 + 0.6, 5.05, 5.3, 2.46, 2.475, 'light')
box('estep', X0, X0 + 1.0, 4.45, 5.95, 0.0, 0.08, 'stone')
# 2F 西面: 縦スリット + 地窓的な横長窓（道路からの視線を避ける）
window(west, 'W', X0, 1.2, 1.6, 3.4, 5.6, depth=0.5)
window(west, 'W', X0, 4.0, 5.6, 3.3, 4.1, depth=0.5)
# 南面（西棟）2F
window(west, 'S', Y0, 2.0, 3.4, 3.8, 5.2, depth=0.5, mullions=1)
window(west, 'S', Y0, 4.6, 6.0, 3.8, 5.2, depth=0.5)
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
for (x, y) in ((XW - 0.04, Y0 - 0.035), (X1 - 0.04, Y0 - 0.035)):
    box('dp', x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.0, 6.4, 'alu')

M['pcon'] = mat('pcon', srgb(112, 106, 98), 0.6)
M['joint_c'] = mat('joint_c', srgb(120, 114, 104), 0.8)
def wall_top(y):   # 西棟の外形高さ（切妻）と道路斜線
    z = H_S + (H_R - H_S) * (y - Y0) / (YR - Y0) if y <= YR else H_R + (H_N - H_R) * (y - YR) / (Y1 - YR)
    return z
holes_W = [(GY0 - 0.1, GY1 + 0.1, -1, 2.7), (4.35, 6.05, -1, 2.65), (1.1, 1.7, 3.3, 5.7), (3.9, 5.7, 3.2, 4.2)]
holes_S = [(1.9, 3.5, 3.7, 5.3), (4.5, 6.1, 3.7, 5.3)]
def inside(h, u, z): return any(a <= u <= b and c <= z <= d for a, b, c, d in h)
r = 0.014
z = 0.3
while z < 7.6:
    for k in range(40):
        y = Y0 + 0.3 + k * 0.6
        if y > Y1 - 0.2: break
        top = min(wall_top(y), 1.25 * (4.5 + X0))
        if z < top - 0.25 and not inside(holes_W, y, z):
            box('pc', X0 - 0.003, X0 + 0.01, y - r, y + r, z - r, z + r, 'pcon')
    for k in range(40):
        x = X0 + 0.3 + k * 0.6
        if x > XW - 0.2: break
        top = min(H_S, 1.25 * (4.5 + x))
        if z < top - 0.25 and not inside(holes_S, x, z):
            box('pc', x - r, x + r, Y0 - 0.003, Y0 + 0.01, z - r, z + r, 'pcon')
    z += 0.45
# 打継ぎ（階高ライン）
for zj in (2.95, 5.85):
    box('jW', X0 - 0.002, X0 + 0.01, Y0, Y1, zj, zj + 0.012, 'joint_c')
    box('jS', X0, XW, Y0 - 0.002, Y0 + 0.01, zj, zj + 0.012, 'joint_c')

# ---------------------------------------------------------------- 中庭（パティオ画像に合わせる）
box('deck', XW, XE, 2.1, YP, 0.0, 0.30, 'deck')
box('court_gravel', XW, XE, Y0, 2.1, -0.3, 0.03, 'gravel')
for i in range(4):
    box('stone', 7.6 + i * 1.5, 7.8 + i * 1.5, 1.0 + (i % 2) * 0.3, 1.45 + (i % 2) * 0.3, 0.0, 0.06, 'stone')
# 南面: オークの縦格子フェンス H2.0（光と風は通し、視線は切る）
for k in range(int((XE - XW) / 0.09)):
    x = XW + 0.02 + k * 0.09
    box('lv', x, x + 0.045, 0.12, 0.17, 0.0, 2.0, 'oakfence')
box('lvtop', XW, XE, 0.10, 0.19, 2.0, 2.04, 'fascia')
# 中庭への動線を閉じる: 南フェンスの両端を建物まで折り返す（隙間 y0.17〜0.6 を縦格子で塞ぐ）
for xr in (XW - 0.05, XE):
    yy = 0.19
    while yy < Y0 - 0.02:
        box('lvr', xr, xr + 0.05, yy, yy + 0.045, 0.0, 2.0, 'oakfence'); yy += 0.09
    box('lvrtop', xr - 0.02, xr + 0.07, 0.10, Y0, 2.0, 2.04, 'fascia')
# 道路側: 南側通路の入口を打放しの袖壁で閉じる（H2.0、外壁面に揃える）
box('sgate_wall', X0, X0 + 0.18, 0.02, Y0, 0.0, 2.0, 'plaster')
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
                    nd = (dd + Vector((rnd.uniform(-.55, .55), rnd.uniform(-.55, .55), rnd.uniform(0.3, 0.9)))).normalized()   # 株立ちらしく縦に伸びる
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

def fern(name, loc, r=0.55, fronds=14, lm='leaf2', h=0.45):
    rnd = random.Random(hash(name) & 0xffff)
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rattr = bm.faces.layers.float.new('rnd')
    base = Vector(loc)
    for i in range(fronds):
        a = i * 2 * math.pi / fronds + rnd.uniform(-0.3, 0.3)
        L = r * rnd.uniform(0.7, 1.05); up = h * rnd.uniform(0.7, 1.1)
        d = Vector((math.cos(a), math.sin(a), 0)); side = Vector((-math.sin(a), math.cos(a), 0))
        n = 14; prev = None
        for k in range(n + 1):
            t = k / n
            p = base + d * (L * t) + Vector((0, 0, up * math.sin(t * math.pi * 0.85) * (1 - 0.35 * t)))
            if k > 0:
                w = 0.11 * L * math.sin(t * math.pi) + 0.008      # 小葉の長さ（中央が最大）
                tdir = (p - prev).normalized()
                for sg in (-1, 1):
                    tip = p + side * sg * w + tdir * w * 0.5 - Vector((0, 0, w * 0.35))
                    f = bm.faces.new([bm.verts.new(prev), bm.verts.new(p), bm.verts.new(tip)]); f[rattr] = rnd.random()
            prev = p
    bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me)); o.data.materials.append(M[lm])

# シンボルツリー（玄関脇・株立ちアオダモ）


import json
CAM = json.load(open('/tmp/claude-0/s/745558819432/mont/cam4.json'))
# 実写側にあるもの・不要な仮設物を削除
for nm in ('ground', 'road', 'gutterE', 'gutterW', 'wall_s', 'wall_se', 'wall_n', 'fence_n'):
    o = sc.objects.get(nm)
    if o: bpy.data.objects.remove(o)
# ---- 外構（参考写真2の構成: コンクリート平板＋黒砂利目地、砂利敷きに細身の株立ち・下草）
for nm in ('apron', 'approach', 'approach_gap'):
    o = sc.objects.get(nm)
    if o: bpy.data.objects.remove(o)
M['asph2'] = pbr('asph2', 'clean_asphalt', 2.1, sat=0.4, bright=0.62, bump=0.5)
box('setback_road', -0.1, RB, 0.0, SW, -0.3, 0.012, 'asph2')   # 道路境界の後退部分は道路として舗装
box('bcurb', RB - 0.02, RB + 0.1, 0.0, SW, -0.3, 0.05, 'stone')      # 境界見切り
for (y0, y1) in [(0.55, 1.45), (1.55, 2.45), (2.55, 3.45), (3.55, 4.25), (4.45, 5.25), (5.35, 5.95)]:
    box('slab', RB + 0.1, X0, y0, y1, -0.3, 0.04, 'stone')
for (y0, y1) in [(0.45, 0.55), (1.45, 1.55), (2.45, 2.55), (3.45, 3.55), (4.25, 4.45), (5.25, 5.35)]:
    box('joint', RB + 0.1, X0, y0, y1, -0.3, 0.02, 'blackgravel')
box('bed_sw', RB + 0.1, X0, 0.0, 0.45, -0.3, 0.03, 'gravel')
box('bed_nw', RB + 0.1, X0, 5.95, 7.07, -0.3, 0.03, 'gravel')
for i, (x, y) in enumerate([(RB + 0.4, 0.15)]):
    box('stone%d' % i, x - 0.12, x + 0.12, y - 0.1, y + 0.1, 0.0, 0.09, 'stone')
# 黒い溶岩石の低い袖壁（H1.1）: 道路から玄関脇の植栽を半分隠す
box('lavawall', RB + 0.12, RB + 0.42, 6.15, 7.02, 0.0, 1.15, 'lava')
tree('t1', (RB + 0.52, 6.62, 0.03), height=2.3, trunks=4, spread=0.6, leaves=5200, lm='leaf', leaf_size=0.05, crown_z=0.45)
tree('t2', (RB + 0.3, 6.05, 0.03), height=1.8, trunks=3, spread=0.5, leaves=3600, lm='leaf3', leaf_size=0.048, crown_z=0.4)
tree('patio_tree', (10.5, 2.6, 0.30), height=2.8, trunks=4, spread=1.0, leaves=6500, lm='leaf', leaf_size=0.06)
fern('f1', (RB + 0.3, 6.1, 0.03), r=0.42, fronds=13, h=0.38)
fern('f2', (RB + 0.5, 6.95, 0.03), r=0.4, fronds=11, h=0.4, lm='leaf3')
fern('f3', (RB + 0.3, 0.28, 0.03), r=0.36, fronds=12, h=0.34)
fern('f4', (RB + 0.46, 6.32, 0.03), r=0.3, fronds=9, h=0.3, lm='leaf3')
grass_tufts('gc1', RB + 0.12, X0 - 0.05, 0.02, 0.43, 160, h=0.2)
grass_tufts('gc2', RB + 0.44, X0 - 0.03, 6.3, 7.05, 260, h=0.22)
# 足元のアッパーライト（昼は消灯の器具のみ）
for (x, y) in [(RB + 0.45, 0.05), (RB + 0.5, 6.2)]:
    box('fix', x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.0, 0.12, 'alu')

# ---- 合成用: シャドウキャッチャー（道路・隣地の地面）とホールドアウト（実写の電柱・擁壁）
catch = box('catcher', -12, 40, -12, 30, -0.05, 0.0, 'concrete')
catch.is_shadow_catcher = True
def holdout(o): o.is_holdout = True; return o
hm = mat('hold', (0.5, 0.5, 0.5), 0.8)
me = bpy.data.meshes.new('pole'); bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.19, radius2=0.12, depth=13.0)
bmesh.ops.translate(bm, verts=bm.verts, vec=(-0.26, 7.32, 6.5)); bm.to_mesh(me); bm.free()
po = link(bpy.data.objects.new('pole_h', me)); po.data.materials.append(hm); holdout(po)
holdout(box('swall_h', 0.25, 19.44, -0.16, 0.0, -0.05, 0.80, hm))
# 南隣の生垣（右端の樹木）は建物より手前なので型抜き
holdout(box('nbtree_h', 18.5, 23.0, -3.0, -0.3, 0.0, 4.5, hm))

# ---- 照明: 撮影時刻に合わせる（冬の午後・西南西）
world = bpy.data.worlds.new('sky'); sc.world = world
wn = world.node_tree.nodes; wl = world.node_tree.links
bg = wn['Background']; sky = wn.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'
az, el = 248.0, 24.0
sky.sun_elevation = math.radians(el); sky.sun_rotation = math.radians(90 - az); sky.sun_disc = False
wl.new(sky.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 0.17
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 4.6; sun.angle = math.radians(0.6); sun.color = (1.0, 0.94, 0.86)
so = link(bpy.data.objects.new('sun', sun))
dv = Vector((math.sin(math.radians(az))*math.cos(math.radians(el)), math.cos(math.radians(az))*math.cos(math.radians(el)), math.sin(math.radians(el))))
so.rotation_euler = (-dv).to_track_quat('-Z', 'Y').to_euler()

# ---- カメラ: 消失点キャリブレーションの結果をそのまま入れる
W_IMG, H_IMG = 2336, 1752
PAD = 150   # 上方にキャンバスを拡張（屋根頂部が切れないように）
H_IMG += PAD
cam = bpy.data.cameras.new('cam'); co = link(bpy.data.objects.new('cam', cam)); sc.camera = co
R = Matrix(CAM['R'])               # world -> camera (x右, y上, z前)
right, up, fwd = Vector(R[0]), Vector(R[1]), Vector(R[2])
rot = Matrix((right, up, -fwd)).transposed()
co.matrix_world = Matrix.Translation(Vector(CAM['C'])) @ rot.to_4x4()
cam.sensor_fit = 'HORIZONTAL'; cam.sensor_width = 36.0
cam.lens = CAM['f'] / W_IMG * 36.0
cam.shift_x = (W_IMG/2 - CAM['pp'][0]) / W_IMG
cam.shift_y = (CAM['pp'][1] + PAD - H_IMG/2) / W_IMG
cam.clip_start = 0.1

sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6; sc.cycles.transmission_bounces = 4; sc.cycles.glossy_bounces = 3
sc.render.film_transparent = True
sc.render.resolution_x = W_IMG * RES // 2336; sc.render.resolution_y = H_IMG * RES // 2336; sc.render.resolution_percentage = 100
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
sc.render.filepath = OUT
if '--clay' in sys.argv:
    sc.view_layers[0].material_override = mat('clay', (0.8, 0.8, 0.8), 0.9)
bpy.ops.render.render(write_still=True)
print('DONE', OUT)
