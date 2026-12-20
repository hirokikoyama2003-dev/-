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


import json

# ================================================================ 案2-R: 参考写真の空間構成（浮いた打放しボックス＋奥まった1階）
# 法規前提（本物件）: 北側 第一種高度地区 H=5+0.6d / 道路斜線 1.25×(4.0+0.5+x) / 軒高7m以下（日影規制対象外）
#                    建ぺい60%(準防火×準耐火) / 容積150%
# 道路境界は2軒先の灰色ルーバーフェンスの道路側面（現況縁石ラインから0.7m後退）
import json, os
RB = 0.7
SD, SW = 19.44, 7.07
X0, X1 = RB + 0.6, 18.84
Y0, Y1 = 0.6, 6.47
XW, XE = 7.0, 14.0
YP = 4.0
TOP = 6.95                      # パラペット天端（軒高7m以下）
FL2 = 2.6                       # 2階ボックスの下端（キャンチ下端）
def ztop(y):                    # 北側高度斜線に沿った上端（外形+0.05の出も含めて0.08余裕）
    return min(TOP, 4.92 + 0.6 * (SW - y))
YK = SW - (TOP - 4.92) / 0.6    # 水平→勾配の切替位置 (≈3.69)
PROF = [(Y0, 0.0), (Y1, 0.0), (Y1, ztop(Y1)), (YK, TOP), (Y0, TOP)]
PROF_N = [(YP, 0.0), (Y1, 0.0), (Y1, ztop(Y1)), (YK, TOP), (YP, TOP)] if YK > YP else [(YP, 0.0), (Y1, 0.0), (Y1, ztop(Y1)), (YP, ztop(YP))]
print('YK', round(YK, 2), 'ztop(Y1)', round(ztop(Y1), 2))

# ---------------------------------------------------------------- 材料（参考写真: 杉板型枠打放し / ウォルナット縦格子 / 黒い溶岩石 / ダークスチール / 砂色左官）
def node(N, t, **kw):
    n = N.new(t)
    for k, v in kw.items():
        n.inputs[k].default_value = v
    return n

def boardcon(name, tint, size=1.5, board=0.105):
    m = bpy.data.materials.new(name); nt = m.node_tree; N = nt.nodes; L = nt.links; P = N['Principled BSDF']
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1/size,)*3
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    def img(kind, nc):
        t = N.new('ShaderNodeTexImage'); t.projection = 'BOX'; t.projection_blend = 0.2
        t.image = bpy.data.images.load(TEX + f'boardcon_{kind}.jpg', check_existing=True)
        if nc: t.image.colorspace_settings.name = 'Non-Color'
        L.new(mp.outputs['Vector'], t.inputs['Vector']); return t
    d = img('Diffuse', False); r = img('Rough', True); h = img('Displacement', True)
    bw = N.new('ShaderNodeRGBToBW'); L.new(d.outputs['Color'], bw.inputs['Color'])
    # 写真の明暗ムラ（コントラスト強め）× 指定色
    mr = node(N, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.12; mr.inputs['From Max'].default_value = 0.42
    mr.inputs['To Min'].default_value = 0.66; mr.inputs['To Max'].default_value = 1.18
    L.new(bw.outputs[0], mr.inputs['Value'])
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
    # 杉板1枚ごとの色ムラ
    dv = node(N, 'ShaderNodeMath'); dv.operation = 'DIVIDE'; dv.inputs[1].default_value = board
    L.new(sep.outputs['Z'], dv.inputs[0])
    fl = N.new('ShaderNodeMath'); fl.operation = 'FLOOR'; L.new(dv.outputs[0], fl.inputs[0])
    wn = N.new('ShaderNodeTexWhiteNoise'); wn.noise_dimensions = '1D'; L.new(fl.outputs[0], wn.inputs['W'])
    bv = node(N, 'ShaderNodeMapRange'); bv.inputs['To Min'].default_value = 0.89; bv.inputs['To Max'].default_value = 1.07
    L.new(wn.outputs['Value'], bv.inputs['Value'])
    # 縦の雨だれ（ごく弱く）
    sc_ = N.new('ShaderNodeVectorMath'); sc_.operation = 'MULTIPLY'; sc_.inputs[1].default_value = (7.0, 7.0, 0.35)
    L.new(tc.outputs['Object'], sc_.inputs[0])
    nz = node(N, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; nz.inputs['Detail'].default_value = 3
    L.new(sc_.outputs[0], nz.inputs['Vector'])
    st = node(N, 'ShaderNodeMapRange'); st.inputs['From Min'].default_value = 0.45; st.inputs['From Max'].default_value = 0.7
    st.inputs['To Min'].default_value = 1.0; st.inputs['To Max'].default_value = 0.9
    L.new(nz.outputs['Fac'], st.inputs['Value'])
    # 入隅の汚れ（AO）
    ao = N.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.35; ao.samples = 8
    aom = node(N, 'ShaderNodeMapRange'); aom.inputs['To Min'].default_value = 0.8; aom.inputs['To Max'].default_value = 1.0
    L.new(ao.outputs['AO'], aom.inputs['Value'])
    f = N.new('ShaderNodeMath'); f.operation = 'MULTIPLY'; L.new(mr.outputs['Result'], f.inputs[0]); L.new(bv.outputs['Result'], f.inputs[1])
    f2 = N.new('ShaderNodeMath'); f2.operation = 'MULTIPLY'; L.new(f.outputs[0], f2.inputs[0]); L.new(st.outputs['Result'], f2.inputs[1])
    f3 = N.new('ShaderNodeMath'); f3.operation = 'MULTIPLY'; L.new(f2.outputs[0], f3.inputs[0]); L.new(aom.outputs['Result'], f3.inputs[1])
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 1.0
    mix.inputs['A'].default_value = (*tint, 1)
    cc = N.new('ShaderNodeCombineColor'); [L.new(f3.outputs[0], cc.inputs[i]) for i in range(3)]
    L.new(cc.outputs[0], mix.inputs['B'])
    # 元写真の色味を少しだけ残す
    keep = N.new('ShaderNodeMix'); keep.data_type = 'RGBA'; keep.inputs['Factor'].default_value = 0.22
    L.new(mix.outputs['Result'], keep.inputs['A']); L.new(d.outputs['Color'], keep.inputs['B'])
    L.new(keep.outputs['Result'], P.inputs['Base Color'])
    ra = node(N, 'ShaderNodeMath'); ra.operation = 'ADD'; ra.use_clamp = True; ra.inputs[1].default_value = 0.12
    L.new(r.outputs['Color'], ra.inputs[0]); L.new(ra.outputs[0], P.inputs['Roughness'])
    # 杉板の目地（細い溝）＋ 写真の凹凸
    fr = N.new('ShaderNodeMath'); fr.operation = 'FRACT'; L.new(dv.outputs[0], fr.inputs[0])
    gr = node(N, 'ShaderNodeMapRange'); gr.interpolation_type = 'SMOOTHSTEP'
    gr.inputs['From Min'].default_value = 0.0; gr.inputs['From Max'].default_value = 0.05
    L.new(fr.outputs[0], gr.inputs['Value'])
    hh = N.new('ShaderNodeMath'); hh.operation = 'MULTIPLY_ADD'; hh.inputs[1].default_value = 0.6
    L.new(h.outputs['Color'], hh.inputs[0]); L.new(gr.outputs['Result'], hh.inputs[2])
    b = node(N, 'ShaderNodeBump'); b.inputs['Strength'].default_value = 0.75; b.inputs['Distance'].default_value = 0.005
    L.new(hh.outputs[0], b.inputs['Height']); L.new(b.outputs['Normal'], P.inputs['Normal'])
    return m

def woodmat(name, tid, tint, size=0.6, rot=(0, 0, 0), var=0.22, rough=0.55):
    m = pbr(name, tid, size, rot=rot, tint=tint, tint_mix=0.9, bump=0.25)
    N = m.node_tree.nodes; L = m.node_tree.links; P = N['Principled BSDF']
    # 部材（オブジェクト）ごとに明度を変える＝無垢材の色ムラ
    oi = N.new('ShaderNodeObjectInfo')
    mr = node(N, 'ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 1 - var; mr.inputs['To Max'].default_value = 1 + var * 0.6
    L.new(oi.outputs['Random'], mr.inputs['Value'])
    src = P.inputs['Base Color'].links[0].from_socket
    mul = N.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 1.0
    L.new(src, mul.inputs['A'])
    cc = N.new('ShaderNodeCombineColor'); [L.new(mr.outputs['Result'], cc.inputs[i]) for i in range(3)]
    L.new(cc.outputs[0], mul.inputs['B']); L.new(mul.outputs['Result'], P.inputs['Base Color'])
    return m

def stonemat(name, tid, size, tint, disp=0.035, mix_=0.55):
    m = pbr(name, tid, size, tint=tint, tint_mix=mix_, sat=0.35, bump=0.6, bump_dist=0.01)
    N = m.node_tree.nodes; L = m.node_tree.links
    h = [n for n in N if n.type == 'TEX_IMAGE' and 'Displacement' in n.image.name][0]
    dn = N.new('ShaderNodeDisplacement'); dn.inputs['Midlevel'].default_value = 0.5; dn.inputs['Scale'].default_value = disp
    L.new(h.outputs['Color'], dn.inputs['Height']); L.new(dn.outputs['Displacement'], N['Material Output'].inputs['Displacement'])
    try: m.displacement_method = 'BOTH'
    except Exception: m.cycles.displacement_method = 'BOTH'
    return m

M['con'] = boardcon('con', srgb(192, 177, 154))
M['con_soffit'] = boardcon('con_soffit', srgb(150, 142, 130))
M['walnut'] = woodmat('walnut', 'black_walnut_veneer_01', srgb(96, 58, 38))
M['walnut_soffit'] = woodmat('walnut_soffit', 'black_walnut_veneer_01', srgb(104, 66, 44), rot=(0, 0, 90), var=0.12)
M['walnut_back'] = mat('walnut_back', srgb(18, 14, 12), 0.8)
M['lava'] = stonemat('lava', 'volcanic_rock_tiles', 1.0, srgb(44, 43, 42))
M['sand'] = pbr('sand', 'plaster_grey_04', 1.5, tint=srgb(204, 182, 150), tint_mix=0.9, bump=0.15)
M['steel'] = mat('steel', srgb(30, 30, 31), 0.42, 0.75)
M['pcon'] = mat('pcon', srgb(96, 90, 82), 0.7)
M['joint_c'] = mat('joint_c', srgb(96, 90, 82), 0.8)
M['setts'] = pbr('setts', 'cobblestone_square', 1.0, tint=srgb(70, 69, 67), tint_mix=0.85, sat=0.3, bump=0.7, bump_dist=0.01)
M['mulch'] = pbr('mulch', 'gravel_floor', 1.2, tint=srgb(52, 44, 38), tint_mix=0.8, bump=0.8)
M['asph2'] = pbr('asph2', 'clean_asphalt', 2.1, tint=srgb(84, 84, 85), tint_mix=0.8, sat=0.3, bright=0.78, rough_add=0.4, bump=0.5)
M['glass'] = bpy.data.materials.new('glass2')
_P = M['glass'].node_tree.nodes['Principled BSDF']
_P.inputs['Base Color'].default_value = (0.9, 0.93, 0.93, 1); _P.inputs['Roughness'].default_value = 0.0
_P.inputs['Transmission Weight'].default_value = 1.0; _P.inputs['IOR'].default_value = 1.52
WARM = srgb(255, 196, 132)
def emis_mat(name, base, col, strength, rough=0.8):
    m = mat(name, base, rough); P = m.node_tree.nodes['Principled BSDF']
    P.inputs['Emission Color'].default_value = (*col, 1); P.inputs['Emission Strength'].default_value = strength
    return m
M['interior'] = emis_mat('interior_w', srgb(120, 100, 80), WARM, 1.6)
M['interior2'] = emis_mat('interior2_w', srgb(110, 95, 80), WARM, 1.0)
M['curtain'] = bpy.data.materials.new('curtain')
_c = M['curtain'].node_tree; _N = _c.nodes; _L = _c.links
_tr = _N.new('ShaderNodeBsdfTranslucent'); _tr.inputs['Color'].default_value = (*srgb(250, 236, 214), 1)
_em = _N.new('ShaderNodeEmission'); _em.inputs['Color'].default_value = (*srgb(255, 218, 178), 1); _em.inputs['Strength'].default_value = 0.4
_ad = _N.new('ShaderNodeAddShader'); _L.new(_tr.outputs[0], _ad.inputs[0]); _L.new(_em.outputs[0], _ad.inputs[1])
_L.new(_ad.outputs[0], _N['Material Output'].inputs['Surface'])
M['lamp'] = emis_mat('lamp', (1, 1, 1), srgb(255, 220, 185), 14.0, 0.4)
M['alu'] = mat('alu6', srgb(24, 24, 25), 0.35, 0.7)
M['soil'] = pbr('soil2', 'gravel_floor', 1.0, tint=srgb(40, 34, 28), tint_mix=0.9, bump=0.5)

def dense(ob, cuts=60):
    """真の変位用に面を細分割"""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    bm.to_mesh(ob.data); bm.free()
    return ob

def stone_wall(name, x0, x1, y0, y1, z0, z1):
    ob = box(name, x0, x1, y0, y1, z0, z1, 'lava')
    L = max(x1 - x0, y1 - y0, z1 - z0)
    return dense(ob, cuts=max(12, min(110, int(L / 0.025))))

def bevel(ob, w=0.008):
    md = ob.modifiers.new('bv', 'BEVEL'); md.width = w; md.segments = 2; md.limit_method = 'ANGLE'
    md.harden_normals = False
    return ob

# ---------------------------------------------------------------- 地面
# 境界後退部分（道路）は合成時に写真の路面を再投影して表現（comp3.py）
box('site_gravel', RB, SD, 0, SW, -0.3, 0.015, 'gravel')


# ---------------------------------------------------------------- 本体（2階ボックス: 杉板型枠打放し）
west = prism_x('Wbox', X0, XW, PROF, 'con')
north = prism_x('Nbox', XW, XE, PROF_N, 'con')
east = prism_x('Ebox', XE, X1, PROF, 'con')
# 道路斜線（後退緩和込み 1.25×(0.6+4.7+0.6)=7.37 > 6.95）。念のため切っておく
cut(west, prism_y('rcut', -3, 10, [(-2.0, 1.25 * 2.5), (8.0, 1.25 * 12.5), (8.0, 40), (-2.0, 40)], 'con'))
# 西棟: 1階を抜いてボックスを浮かせる（キャンチ下はウォルナット軒天）
cut(west, box('c', X0 - 0.5, XW - 0.3, Y0 - 0.5, Y1 + 0.5, -1, FL2, 'con_soffit'))

# ---- 2階 南西角のロッジア（道路と南に開く。腰はプランター）
LGX, LGY = X0 + 2.2, Y0 + 2.6          # ロッジアの奥行き・幅
PT = FL2 + 1.25                         # プランター天端（腰高）
cut(west, box('c', X0 - 0.5, LGX, Y0 - 0.5, LGY, PT, TOP - 0.38, 'con'))
cut(west, box('c', X0 + 0.45, LGX, Y0 + 0.45, LGY, FL2 + 0.35, TOP - 0.38, 'con'))
cut(west, box('c', X0 + 0.08, X0 + 0.45, Y0 + 0.08, LGY, FL2 + 0.9, PT + 0.1, 'con'))
cut(west, box('c', X0 + 0.08, LGX, Y0 + 0.08, Y0 + 0.45, FL2 + 0.9, PT + 0.1, 'con'))
# ロッジア奥の居室（ガラス越しに見える）
cut(west, box('c', LGX - 0.01, LGX + 3.0, Y0 + 0.45, LGY + 0.9, FL2 + 0.35, TOP - 0.55, 'sand'))
# 西面2階: ウォルナット縦格子で覆った開口（凹み）
WY0, WY1, WZ0, WZ1 = 4.15, 5.85, FL2 + 0.6, 5.25
cut(west, box('c', X0 - 0.5, X0 + 0.32, WY0, WY1, WZ0, WZ1, 'con_soffit'))
# 中庭側（北棟の南面）: 2階の横長開口
cut(north, box('c', XW + 0.6, XE - 0.6, YP - 0.5, YP + 0.3, FL2 + 0.45, 5.6, 'con_soffit'))
# 東棟: 1階 南面の大開口（深い庇の奥にガラス・室内）, 2階 横長開口（格子）
cut(east, box('c', XE + 0.4, X1 - 0.4, Y0 - 0.5, Y0 + 0.9, 0.0, FL2 - 0.3, 'sand'))
cut(east, box('c', XE + 0.5, X1 - 0.5, Y0 + 0.85, Y0 + 3.4, 0.0, FL2 - 0.4, 'sand'))
cut(east, box('c', XE + 0.5, X1 - 0.5, Y0 - 0.5, Y0 + 0.32, FL2 + 0.8, TOP - 1.0, 'con_soffit'))
for o in (west, north, east):
    bevel(o)

# ---- ロッジア仕上げ: ウォルナットの天井ルーバー、デッキ、土、奥のガラス
for k in range(int((LGY - Y0) / 0.15)):
    y = Y0 + 0.04 + k * 0.15
    box('lg_slat', X0 + 0.02, LGX, y, y + 0.06, TOP - 0.47, TOP - 0.38, 'walnut')
box('lg_ceil', X0, LGX, Y0, LGY, TOP - 0.39, TOP - 0.38, 'walnut_back')
for k in range(int((LGY - Y0 - 0.45) / 0.125)):
    y = Y0 + 0.46 + k * 0.125
    box('lg_deck', X0 + 0.46, LGX, y, y + 0.118, FL2 + 0.35, FL2 + 0.38, 'walnut')
box('lg_soil1', X0 + 0.08, X0 + 0.45, Y0 + 0.08, LGY, FL2 + 0.9, PT - 0.06, 'soil')
box('lg_soil2', X0 + 0.08, LGX, Y0 + 0.08, Y0 + 0.45, FL2 + 0.9, PT - 0.06, 'soil')
box('lg_glass', LGX - 0.06, LGX - 0.05, Y0 + 0.45, LGY, FL2 + 0.38, TOP - 0.55, 'glass')
for ym in (Y0 + 0.45, Y0 + 1.52, LGY - 0.04):
    box('lg_mull', LGX - 0.08, LGX - 0.03, ym, ym + 0.04, FL2 + 0.38, TOP - 0.55, 'alu')
box('lg_curtain', LGX + 0.12, LGX + 0.13, Y0 + 1.6, LGY + 0.9, FL2 + 0.38, TOP - 0.6, 'curtain')
box('rm_floor', LGX - 0.01, LGX + 3.0, Y0 + 0.45, LGY + 0.9, FL2 + 0.35, FL2 + 0.38, 'walnut')
box('rm_table', LGX + 0.7, LGX + 2.1, Y0 + 0.9, Y0 + 1.75, FL2 + 0.38 + 0.68, FL2 + 0.38 + 0.72, 'walnut')
box('rm_shelf', LGX + 2.9, LGX + 2.99, Y0 + 0.5, LGY + 0.8, FL2 + 0.38, FL2 + 2.3, 'walnut')

# ---- 西面2階の縦格子とその奥の灯り
box('w2_glass', X0 + 0.26, X0 + 0.27, WY0, WY1, WZ0, WZ1, 'glass')
box('w2_curtain', X0 + 0.30, X0 + 0.31, WY0, WY1, WZ0, WZ1, 'curtain')
for k in range(int((WY1 - WY0 - 0.02) / 0.055)):
    y = WY0 + 0.02 + k * 0.055
    box('w2_slat', X0 + 0.02, X0 + 0.065, y, y + 0.028, WZ0, WZ1, 'walnut')

# ---- 北棟（中庭側）と東棟の開口
box('n2_glass', XW + 0.6, XE - 0.6, YP + 0.24, YP + 0.25, FL2 + 0.45, 5.6, 'glass')
box('n2_curtain', XW + 0.6, XE - 0.6, YP + 0.29, YP + 0.3, FL2 + 0.45, 5.6, 'curtain')
box('e1_glass', XE + 0.4, X1 - 0.4, Y0 + 0.85, Y0 + 0.86, 0.15, FL2 - 0.3, 'glass')
for xm in (XE + 0.4, (XE + X1) / 2, X1 - 0.45):
    box('e1_mull', xm, xm + 0.05, Y0 + 0.83, Y0 + 0.88, 0.15, FL2 - 0.3, 'alu')
box('e1_floor', XE + 0.4, X1 - 0.4, Y0 - 0.0, Y0 + 3.4, 0.0, 0.15, 'setts')
box('e1_inner', XE + 0.5, X1 - 0.5, Y0 + 0.86, Y0 + 3.4, 0.0, 0.16, 'walnut')
box('e1_curtain', XE + 2.6, X1 - 0.5, Y0 + 3.3, Y0 + 3.31, 0.16, FL2 - 0.4, 'curtain')
box('e_band', XE, X1, Y0 - 0.02, Y0 + 0.3, FL2 - 0.3, FL2, 'steel')
for k in range(int((X1 - XE - 1.0) / 0.055)):
    x = XE + 0.52 + k * 0.055
    box('e2_slat', x, x + 0.028, Y0 + 0.02, Y0 + 0.065, FL2 + 0.8, TOP - 1.0, 'walnut')
box('e2_glass', XE + 0.5, X1 - 0.5, Y0 + 0.26, Y0 + 0.27, FL2 + 0.8, TOP - 1.0, 'glass')
box('e2_curtain', XE + 0.5, X1 - 0.5, Y0 + 0.30, Y0 + 0.31, FL2 + 0.8, TOP - 1.0, 'curtain')

# ---- 西棟 1階（奥まった構成）
CY0, CY1 = Y0 + 0.4, 3.9
stone_wall('s_south', X0 + 0.25, XW - 0.3, Y0 + 0.1, Y0 + 0.4, 0.0, FL2 - 0.3)   # 南面: 溶岩石
box('band_w', X0 + 0.04, X0 + 0.3, Y0, Y1, FL2 - 0.3, FL2, 'steel')               # キャンチ梁（ダークスチール）
box('band_s', X0, XW - 0.3, Y0 + 0.04, Y0 + 0.3, FL2 - 0.3, FL2, 'steel')
box('col', X0 + 0.25, X0 + 0.37, Y0 + 0.1, Y0 + 0.4, 0.0, FL2 - 0.3, 'steel')       # 角の細いスチール柱
# カーポート: 奥壁はウォルナットの縦羽目
box('cp_back', XW - 0.6, XW - 0.3, CY0, YP + 0.2, 0.0, FL2, 'con')
for k in range(int((CY1 - CY0) / 0.16)):
    y = CY0 + 0.02 + k * 0.16
    box('cp_board', XW - 0.63, XW - 0.6, y, y + 0.155, 0.0, FL2 - 0.3, 'walnut')
# 玄関: 溶岩石の目隠し壁（H2.0）、砂色左官の奥壁、ウォルナットの扉
SX0, SX1 = 2.0, 2.32
DX = 3.9
box('div', SX1, XW - 0.6, CY1, CY1 + 0.15, 0.0, FL2 - 0.3, 'con')
stone_wall('s_entry', SX0, SX1, 4.75, Y1, 0.0, 2.0)
box('ent_wall', DX, XW - 0.3, CY1 + 0.15, Y1, 0.0, FL2 - 0.3, 'sand')
box('ent_n', SX1, DX, Y1 - 0.15, Y1, 0.0, FL2 - 0.3, 'sand')
box('ent_fill', SX1, XW - 0.3, CY1, Y1, FL2 - 0.3, FL2, 'sand')
box('edoor', DX - 0.04, DX, 4.75, 5.85, 0.15, FL2 - 0.3, 'walnut')
box('ehandle', DX - 0.08, DX - 0.045, 4.84, 4.865, 0.75, 1.95, 'steel')
box('porch', SX1, DX, CY1 + 0.15, Y1 - 0.15, -0.3, 0.15, 'setts')
# 軒天（キャンチ下）: ウォルナット羽目
for k in range(int((Y1 - Y0 - 0.4) / 0.12)):
    y = Y0 + 0.42 + k * 0.12
    box('soffit', X0 + 0.3, XW - 0.6, y, y + 0.112, FL2 - 0.32, FL2 - 0.3, 'walnut_soffit')
box('soffit_back', X0 + 0.3, XW - 0.6, Y0 + 0.4, Y1, FL2 - 0.3, FL2, 'walnut_back')

# ---- 中庭: 南は溶岩石の塀 H2.1 で閉じる（道路側から中庭へは入れない）
stone_wall('s_patio', XW - 0.3, XE + 0.05, 0.35, 0.7, 0.0, 2.1)
box('deck', XW, XE, 1.6, YP, 0.0, 0.30, 'deck')
# 南側通路の入口: 溶岩石の袖壁 H2.0
stone_wall('s_gate', X0, X0 + 0.25, 0.04, Y0 + 0.1, 0.0, 2.0)

# ---- Pコン（セパ穴）・打継ぎ目地
def inside(h, u, z): return any(a <= u <= b and c <= z <= d for a, b, c, d in h)
r = 0.013
holes_W = [(Y0 - 1, LGY + 0.05, PT - 0.05, 99), (WY0 - 0.05, WY1 + 0.05, WZ0 - 0.05, WZ1 + 0.05)]
holes_S = [(X0 - 1, LGX + 0.05, PT - 0.05, 99)]
holes_E = [(XE + 0.45, X1 - 0.45, FL2 + 0.75, TOP - 0.95)]
z = FL2 + 0.25
while z < TOP - 0.15:
    for k in range(40):
        y = Y0 + 0.3 + k * 0.6
        if y > Y1 - 0.2: break
        if z < ztop(y) - 0.2 and not inside(holes_W, y, z):
            box('pc', X0 - 0.003, X0 + 0.01, y - r, y + r, z - r, z + r, 'pcon')
    for k in range(40):
        x = X0 + 0.3 + k * 0.6
        if x > XW - 0.2: break
        if not inside(holes_S, x, z):
            box('pc', x - r, x + r, Y0 - 0.003, Y0 + 0.01, z - r, z + r, 'pcon')
    for k in range(40):
        x = XE + 0.3 + k * 0.6
        if x > X1 - 0.2: break
        if not inside(holes_E, x, z):
            box('pc', x - r, x + r, Y0 - 0.003, Y0 + 0.01, z - r, z + r, 'pcon')
    z += 0.45
for zj in (4.82,):
    box('jW', X0 - 0.002, X0 + 0.01, LGY, Y1, zj, zj + 0.012, 'joint_c')
    box('jS', LGX, XW, Y0 - 0.002, Y0 + 0.01, zj, zj + 0.012, 'joint_c')
    box('jE', XE, X1, Y0 - 0.002, Y0 + 0.01, zj, zj + 0.012, 'joint_c')
# 屋上パラペットの笠木（細いスチール見切り）
box('cap_w', X0 - 0.01, X0 + 0.02, Y0, YK, TOP - 0.005, TOP + 0.003, 'steel')

# ---------------------------------------------------------------- 外構（舗装・植栽帯）
box('pave_front', RB, X0, Y0 - 0.2, 4.75, -0.3, 0.03, 'setts')
box('pave_cp', X0, XW - 0.6, CY0, CY1, -0.3, 0.03, 'setts')
box('pave_path', X0, SX1, CY1, 4.75, -0.3, 0.03, 'setts')
box('bed_n', RB, SX0, 4.75, SW - 0.02, -0.3, 0.06, 'mulch')
box('bed_s', RB, X0 + 0.25, 0.02, Y0 - 0.2, -0.3, 0.06, 'mulch')
box('bed_s2', X0, X0 + 0.25, Y0 - 0.2, Y0 + 0.1, -0.3, 0.06, 'mulch')
box('bed_edge', RB, SX0, 4.73, 4.75, -0.3, 0.07, 'steel')

# ---------------------------------------------------------------- 植栽（Poly Haven 実写スキャン, CC0）
MODELS = '/tmp/claude-0/s/745558819432/models/'
_lib = {}
def load_model(m):
    if m in _lib: return _lib[m]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f'{MODELS}{m}/{m}.gltf')
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    d = {o.name: (o.data, o.matrix_world.copy()) for o in new if o.type == 'MESH'}
    for o in new:
        bpy.data.objects.remove(o)
    _lib[m] = d
    print('model', m, list(d))
    return d

def plant(m, parts, loc, scale=1.0, rz=0.0, rx=0.0, ry=0.0):
    d = load_model(m)
    keys = [k for k in d if (parts is None or any(k.startswith(p) for p in parts))]
    allv = []
    for k in keys:
        me, mw = d[k]
        st = max(1, len(me.vertices) // 600)
        allv += [mw @ me.vertices[i].co for i in range(0, len(me.vertices), st)]
    cx = sum(v.x for v in allv) / len(allv); cy = sum(v.y for v in allv) / len(allv); cz = min(v.z for v in allv)
    T = (Matrix.Translation(Vector(loc)) @ Matrix.Rotation(rz, 4, 'Z') @ Matrix.Rotation(rx, 4, 'X')
         @ Matrix.Rotation(ry, 4, 'Y') @ Matrix.Scale(scale, 4) @ Matrix.Translation(Vector((-cx, -cy, -cz))))
    for k in keys:
        me, mw = d[k]
        o = link(bpy.data.objects.new(f'{m}_{k}', me)); o.matrix_world = T @ mw

# 玄関前: シダを主役に、カラテア・アンスリウムで葉の大小（参考写真の足元）
plant('fern_02', ['fern_02_b'], (1.05, 5.05, 0.06), 1.6, 0.4)
plant('fern_02', ['fern_02_c'], (1.62, 5.7, 0.06), 1.7, 2.1)
plant('fern_02', ['fern_02_b'], (0.98, 6.5, 0.06), 1.5, 4.0)
plant('fern_02', ['fern_02_c'], (1.7, 6.7, 0.06), 1.4, 1.0)
plant('calathea_orbifolia_01', ['calathea_orbifolia_01_a'], (1.65, 5.12, 0.06), 1.5, 0.9)
plant('anthurium_botany_01', ['anthurium_botany_01_b'], (1.3, 6.05, 0.06), 1.4, 2.6)
plant('fern_02', ['fern_02_d'], (1.02, 0.3, 0.06), 1.3, 0.2)
plant('fern_02', ['fern_02_a'], (1.35, 0.55, 0.06), 1.3, 2.2)
# 玄関脇の樹木（樹高 約2.3m。キャンチの下に収まる）
plant('tree_small_02', None, (1.15, 5.95, 0.06), 2.3 / 4.56, 1.2)
# ロッジアのプランター: 腰壁から緑がこぼれる（シダを連続させて垂らす）
for i, (yy, sc_, rr) in enumerate([(Y0 + 0.55, 1.45, 0.3), (Y0 + 1.25, 1.6, 2.0), (Y0 + 1.95, 1.5, 4.1), (LGY - 0.25, 1.35, 1.2)]):
    plant('fern_02', ['fern_02_b' if i % 2 == 0 else 'fern_02_c'], (X0 + 0.22, yy, PT - 0.12), sc_, rr, ry=-0.55)
for i, (xx, sc_, rr) in enumerate([(X0 + 0.7, 1.4, 1.0), (X0 + 1.5, 1.5, 3.0)]):
    plant('fern_02', ['fern_02_c' if i % 2 == 0 else 'fern_02_b'], (xx, Y0 + 0.24, PT - 0.12), sc_, rr, rx=0.55)
plant('anthurium_botany_01', ['anthurium_botany_01_a'], (X0 + 0.3, Y0 + 0.35, PT - 0.1), 1.1, 0.3)
plant('calathea_orbifolia_01', ['calathea_orbifolia_01_a'], (X0 + 1.1, Y0 + 0.28, PT - 0.1), 1.3, 1.7)
plant('pachira_aquatica_01', ['pachira_aquatica_01_bark_a', 'pachira_aquatica_01_leaves_a'], (LGX - 0.55, LGY - 0.45, FL2 + 0.38), 1.0, 0.6)
# 中庭の木（塀の上に梢がのぞく）
plant('tree_small_02', None, (10.6, 2.3, 0.3), 3.0 / 4.56, 2.4)

# ---------------------------------------------------------------- 照明（参考写真: ダウンライトの光だまり、壁のグレージング、樹木のアッパー、室内の灯り）
def spot(name, loc, W, size_deg=70, blend=0.55, up=False, col=WARM, radius=0.02):
    L = bpy.data.lights.new(name, 'SPOT'); L.energy = W; L.spot_size = math.radians(size_deg); L.spot_blend = blend
    L.color = col; L.shadow_soft_size = radius
    o = link(bpy.data.objects.new(name, L)); o.location = loc
    if up: o.rotation_euler = (math.pi, 0, 0)
    return o
def downlight(name, x, y, z, W=14, deg=80):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=20, radius=0.04)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, z - 0.003)); bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name + '_d', me)); o.data.materials.append(M['lamp']); o.visible_shadow = False
    spot(name, (x, y, z - 0.03), W, deg)
def strip(name, cx, cy, z, sx, sy, W, rot=(math.pi, 0, 0)):
    L = bpy.data.lights.new(name, 'AREA'); L.shape = 'RECTANGLE'; L.size = sx; L.size_y = sy
    L.energy = W; L.color = WARM
    o = link(bpy.data.objects.new(name, L)); o.location = (cx, cy, z); o.rotation_euler = rot
    return o
def room_light(loc, W, sx, sy):
    o = strip('room', loc[0], loc[1], loc[2], sx, sy, W, rot=(0, 0, 0)); o.visible_camera = False; o.visible_glossy = False; o.visible_transmission = False
    return o

ZS = FL2 - 0.32                       # 軒天下端
for x in (2.4, 4.0):                  # カーポート（中央）
    downlight('dl_cp', x, 2.45, ZS, 12)
for y in (1.45, 2.45, 3.45):          # ウォルナット奥壁を照らすスカラップ
    downlight('dl_wash', XW - 0.92, y, ZS, 11, 70)
for x in (2.9, 4.4):                  # 北側の打放し壁を照らすスカラップ
    downlight('dl_wash2', x, CY1 - 0.28, ZS, 9, 70)
downlight('dl_po1', DX - 0.3, 5.0, ZS, 10, 70)      # 玄関ポーチ（扉と左官壁のスカラップ）
downlight('dl_po2', DX - 0.3, 5.9, ZS, 10, 70)
downlight('dl_pl1', 1.65, 5.2, ZS, 9, 60)   # キャンチ下の植栽
downlight('dl_pl2', 1.65, 6.25, ZS, 9, 60)
downlight('dl_fr', 1.75, 4.3, ZS, 9, 70)    # アプローチ
strip('led_stone', SX0 - 0.07, (4.8 + Y1) / 2, 0.09, 0.03, Y1 - 4.85, 14)   # 溶岩石壁のグレージング
strip('led_door', DX - 0.10, 5.3, 0.18, 0.03, 1.3, 6)                         # 玄関扉の足元
strip('led_gate', X0 - 0.06, 0.32, 0.09, 0.03, 0.5, 4)                        # 南袖壁
spot('up_tree', (1.3, 5.75, 0.09), 22, 50, 0.6, up=True)
spot('up_tree2', (10.4, 2.0, 0.35), 12, 55, 0.6, up=True)
for (x, y) in ((X0 + 0.9, Y0 + 1.0), (X0 + 0.9, Y0 + 2.0), (X0 + 1.8, Y0 + 1.5)):   # ロッジア
    downlight('dl_lg', x, y, TOP - 0.47, 9, 80)
strip('led_planter', X0 + 0.5, Y0 + 1.5, PT - 0.02, 0.03, 2.0, 5)              # プランター内の間接光
room_light((LGX + 1.4, Y0 + 1.6, TOP - 0.58), 9, 1.6, 1.2)                     # ロッジア奥の居室
spot('rm_pend', (LGX + 1.4, Y0 + 1.32, FL2 + 1.9), 7, 100, 0.8)
strip('led_south', (X0 + 0.45 + XW - 0.4) / 2, Y0 + 0.04, 0.09, XW - X0 - 0.85, 0.03, 16)   # 南面 溶岩石のグレージング
room_light((XE + 2.4, Y0 + 2.2, FL2 - 0.45), 40, 3.0, 1.4)                      # 東棟1階
room_light((X0 + 0.4, (WY0 + WY1) / 2, WZ1 - 0.05), 4, 0.15, 1.5)              # 格子窓の内側
for x in (XE + 1.0, XE + 2.4, XE + 3.8):                                        # 東棟の深い庇の下
    downlight('dl_e', x, Y0 + 0.4, FL2 - 0.3, 8, 80)

LAMPK = float(sys.argv[sys.argv.index('--lampk') + 1]) if '--lampk' in sys.argv else 1.0
for L in bpy.data.lights:
    if L.name != 'sun': L.energy *= LAMPK
M['lamp'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value *= LAMPK
_em.inputs['Strength'].default_value *= LAMPK
# ---------------------------------------------------------------- 合成用
CAM = json.load(open('/tmp/claude-0/s/745558819432/mont/cam4.json'))
catch = box('catcher', -12, 40, -12, 30, -0.05, 0.0, 'concrete')
catch.is_shadow_catcher = True
def holdout(o): o.is_holdout = True; return o
hm = mat('hold', (0.5, 0.5, 0.5), 0.8)
me = bpy.data.meshes.new('pole'); bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.19, radius2=0.12, depth=13.0)
bmesh.ops.translate(bm, verts=bm.verts, vec=(-0.26, 7.32, 6.5)); bm.to_mesh(me); bm.free()
po = link(bpy.data.objects.new('pole_h', me)); po.data.materials.append(hm); holdout(po)
holdout(box('swall_h', 0.25, 19.44, -0.16, 0.0, -0.05, 0.80, hm))
holdout(box('nbtree_h', 18.5, 23.0, -3.0, -0.3, 0.0, 4.5, hm))

# ---------------------------------------------------------------- 環境光: ブルーアワー（日没後20分ほど）
world = bpy.data.worlds.new('sky'); sc.world = world
wn = world.node_tree.nodes; wl = world.node_tree.links
bg = wn['Background']
tcw = wn.new('ShaderNodeTexCoord'); sepw = wn.new('ShaderNodeSeparateXYZ')
wl.new(tcw.outputs['Generated'], sepw.inputs['Vector'])
ramp = wn.new('ShaderNodeValToRGB')
ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (*srgb(92, 90, 86), 1)   # 地面側
ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = (*srgb(118, 152, 196), 1)  # 天頂
e = ramp.color_ramp.elements.new(0.5); e.color = (*srgb(214, 208, 198), 1)                            # 地平線
e2 = ramp.color_ramp.elements.new(0.58); e2.color = (*srgb(176, 190, 208), 1)
mz = wn.new('ShaderNodeMapRange'); mz.inputs['From Min'].default_value = -1; mz.inputs['From Max'].default_value = 1
wl.new(sepw.outputs['Z'], mz.inputs['Value']); wl.new(mz.outputs['Result'], ramp.inputs['Fac'])
wl.new(ramp.outputs['Color'], bg.inputs['Color'])
SKY = float(sys.argv[sys.argv.index('--sky') + 1]) if '--sky' in sys.argv else 0.035
bg.inputs['Strength'].default_value = SKY
# 西の地平線に残る弱い夕日（ごく弱く）
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 0.05; sun.angle = math.radians(3); sun.color = (1.0, 0.62, 0.42)
so = link(bpy.data.objects.new('sun', sun))
az, el = 252.0, 2.0
dv = Vector((math.sin(math.radians(az)) * math.cos(math.radians(el)), math.cos(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))))
so.rotation_euler = (-dv).to_track_quat('-Z', 'Y').to_euler()

# ---------------------------------------------------------------- カメラ（消失点キャリブレーション）
W_IMG, H_IMG = 2336, 1752
PAD = 150
H_IMG += PAD
cam = bpy.data.cameras.new('cam'); co = link(bpy.data.objects.new('cam', cam)); sc.camera = co
R = Matrix(CAM['R'])
right, up, fwd = Vector(R[0]), Vector(R[1]), Vector(R[2])
rot = Matrix((right, up, -fwd)).transposed()
co.matrix_world = Matrix.Translation(Vector(CAM['C'])) @ rot.to_4x4()
cam.sensor_fit = 'HORIZONTAL'; cam.sensor_width = 36.0
cam.lens = CAM['f'] / W_IMG * 36.0
cam.shift_x = (W_IMG / 2 - CAM['pp'][0]) / W_IMG
cam.shift_y = (CAM['pp'][1] + PAD - H_IMG / 2) / W_IMG
cam.clip_start = 0.1

sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.015
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 8; sc.cycles.diffuse_bounces = 4; sc.cycles.transmission_bounces = 6; sc.cycles.glossy_bounces = 3
sc.cycles.transparent_max_bounces = 16
sc.cycles.light_sampling_threshold = 0.01
sc.cycles.film_exposure = 1.0
sc.render.film_transparent = True
sc.render.resolution_x = W_IMG * RES // 2336; sc.render.resolution_y = H_IMG * RES // 2336; sc.render.resolution_percentage = 100
vl = sc.view_layers[0]
vl.cycles.use_pass_shadow_catcher = True
sc.view_settings.view_transform = 'Standard'
sc.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'; sc.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
sc.render.image_settings.color_depth = '32'
sc.render.image_settings.exr_codec = 'ZIP'
sc.render.filepath = OUT
if '--clay' in sys.argv:
    vl.material_override = mat('clay', (0.8, 0.8, 0.8), 0.9)
import time; t0 = time.time()
bpy.ops.render.render(write_still=True)
print('DONE', OUT, round(time.time() - t0), 's')
