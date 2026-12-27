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

# ================================================================ 案2-R2: 提供間取り（2F コの字＋前面フレーム）を参考写真の素材で
# 法規前提（本物件）: 北側 第一種高度地区 H=5+0.6d / 道路斜線 1.25×(4.0+0.7+0.6+x) / 建ぺい60%(+準防火×準耐火) / 容積150%
# 道路境界は2軒先の灰色ルーバーフェンスの道路側面（RB）。外壁（最外部）は各境界から0.5m以上
import json, os
RB = 0.7
SD, SW = 19.44, 7.07
X0 = RB + 0.6          # 前面フレーム外面（間取りの出1.365m→1.0mに縮小して敷地に収める）
XF = X0 + 1.0          # 2階 西外壁面
XC = XF + 2.73         # 1階 西外壁面（2階より3モジュール後退＝カーポート・駐輪・ポーチ上部は2階）
XPW = XF + 7.424       # 中庭 西壁の中庭側面（西棟 8モジュール）
XPE = XF + 12.74       # 中庭 東壁の中庭側面（ブリッジ 6モジュール）
X1 = XF + 16.38 + 0.144   # 東外壁面
Y0 = 0.6
Y1 = Y0 + 5.46 + 0.144    # 北外壁面
YL = Y0 + 1.82            # 1階 LDK 南面（中庭奥）≈2.42
YB = Y0 + 2.73            # 2階 ブリッジ南面（バルコニー奥）
FT = 3.86                 # 前面フレーム天端
ZS = 2.86                 # カーポート開口・軒天の高さ
FL2 = 3.30                # 2階床
def zt(y):                # 片流れ屋根 上端（南高・北低, 6/10）
    return 8.46 - 0.6 * (y - Y0)
print('X1', round(X1, 3), 'Y1', round(Y1, 3), 'zt(Y1)', round(zt(Y1), 2), 'lim', round(5 + 0.6 * (SW - Y1), 2), 'road', round(1.25 * (XF + 4.6), 2))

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

# ---------------------------------------------------------------- 照明ヘルパ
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

# ---------------------------------------------------------------- 本体（2階 コの字＝西棟・ブリッジ・東棟、片流れ 6/10）
PROF = [(Y0, 0.0), (Y1, 0.0), (Y1, zt(Y1)), (Y0, zt(Y0))]
west = prism_x('Wwing', XF, XPW, PROF, 'con')
PROF_B = [(YL, 0.0), (Y1, 0.0), (Y1, zt(Y1)), (YB, zt(YB)), (YB, FL2), (YL, FL2)]
bridge = prism_x('Bridge', XPW, XPE, PROF_B, 'con')
east = prism_x('Ewing', XPE, X1, PROF, 'con')
# 西棟の1階西側を抜く（カーポート・駐輪・ポーチ。上部は2階）
cut(west, box('c', XF - 0.5, XC, Y0 - 0.5, Y1 + 0.5, -1, ZS, 'con_soffit'))

def opening(t, face, c, u0, u1, z0, z1, rev=0.22, depth=2.0, zr=(None, None), cur=1.0, W=6.0, mull=()):
    """face W/S。c=外壁面座標。rev=見込み、depth=奥の部屋、cur=カーテンの閉じ具合(0..1)"""
    zlo = z0 - 0.5 if zr[0] is None else zr[0]; zhi = z1 + 0.4 if zr[1] is None else zr[1]
    if face == 'W':
        cut(t, box('c', c - 0.5, c + rev, u0, u1, z0, z1, 'con'))
        cut(t, box('c', c + rev - 0.001, c + rev + depth, u0 - 0.6, u1 + 0.6, zlo, zhi, 'sand'))
        box('gl', c + rev - 0.04, c + rev - 0.03, u0, u1, z0, z1, 'glass')
        box('fr', c + rev - 0.045, c + rev - 0.02, u0, u1, z0, z0 + 0.03, 'alu')
        for um in mull: box('mu', c + rev - 0.05, c + rev - 0.02, um - 0.02, um + 0.02, z0, z1, 'alu')
        if cur > 0: box('cu', c + rev + 0.05, c + rev + 0.06, u1 - (u1 - u0 + 0.3) * cur, u1 + 0.3, z0 - 0.05, z1 + 0.1, 'curtain')
        box('fl', c + rev, c + rev + depth, u0 - 0.6, u1 + 0.6, zlo, zlo + 0.02, 'walnut')
        room_light((c + rev + depth * 0.55, (u0 + u1) / 2, zhi - 0.03), W, depth * 0.6, (u1 - u0) + 0.6)
    else:
        cut(t, box('c', u0, u1, c - 0.5, c + rev, z0, z1, 'con'))
        cut(t, box('c', u0 - 0.6, u1 + 0.6, c + rev - 0.001, c + rev + depth, zlo, zhi, 'sand'))
        box('gl', u0, u1, c + rev - 0.04, c + rev - 0.03, z0, z1, 'glass')
        box('fr', u0, u1, c + rev - 0.045, c + rev - 0.02, z0, z0 + 0.03, 'alu')
        for um in mull: box('mu', um - 0.02, um + 0.02, c + rev - 0.05, c + rev - 0.02, z0, z1, 'alu')
        if cur > 0: box('cu', u0 - 0.3, u0 + (u1 - u0 + 0.3) * cur, c + rev + 0.05, c + rev + 0.06, z0 - 0.05, z1 + 0.1, 'curtain')
        box('fl', u0 - 0.6, u1 + 0.6, c + rev, c + rev + depth, zlo, zlo + 0.02, 'walnut')
        room_light(((u0 + u1) / 2, c + rev + depth * 0.55, zhi - 0.03), W, (u1 - u0) + 0.6, depth * 0.6)

# 2階 西面: 洋室5.0Jの窓（ボイド上部、間取りどおりの位置）。深い見込みの縦長窓に
opening(west, 'W', XF, 2.64, 3.28, 4.02, 5.42, rev=0.30, depth=2.2, zr=(FL2, 6.1), cur=0.45, W=7)
# 2階 南面: 洋室3室の窓（間取りの位置）
for a in (1.104, 3.405, 5.663):
    opening(west, 'S', Y0, XF + a, XF + a + 0.66, 4.12, 5.40, rev=0.24, depth=2.0, zr=(FL2, 6.2), cur=0.85, W=5)
# 1階 南面: ホールのスリット窓
opening(west, 'S', Y0, XF + 4.32, XF + 4.96, 0.55, 2.45, rev=0.24, depth=1.3, zr=(0.35, 2.7), cur=0.6, W=4)
# 東棟 南面: 2階 横長窓・1階 ハイサイド（TVカウンター上）
opening(east, 'S', Y0, XF + 13.79, XF + 15.42, 4.55, 5.35, rev=0.24, depth=2.4, zr=(FL2, 6.3), cur=0.7, W=6)
opening(east, 'S', Y0, XF + 13.79, XF + 15.42, 1.55, 2.35, rev=0.24, depth=2.4, zr=(0.35, 2.75), cur=0.0, W=10)
# ブリッジ: 2階ホール（バルコニーへの掃き出し）・1階 LDK（中庭への掃き出し）
for a, b in ((8.27, 9.91), (10.07, 11.74)):
    opening(bridge, 'S', YB, XF + a, XF + b, FL2 + 0.02, FL2 + 2.1, rev=0.2, depth=1.6, zr=(FL2, FL2 + 2.45), cur=0.0, W=6)
    opening(bridge, 'S', YL, XF + a + 0.1, XF + b + 0.05, 0.38, 2.55, rev=0.2, depth=2.6, zr=(0.35, 2.75), cur=0.0, W=12)
# バルコニーの腰壁（打放し）
box('balc_wall', XPW, XPE, YL, YL + 0.2, FL2 - 0.05, FL2 + 1.1, 'con')
for o in (west, bridge, east):
    bevel(o)

# ---------------------------------------------------------------- 前面フレーム（間取りの「Void」「Flat Roof」の外枠。打放し）
FW = 0.17
YO0, YO1 = 2.60, 6.03                                   # 西面のカーポート開口
fr = [box('f_w', X0, X0 + FW, Y0, YO0, 0.0, FT, 'con'),          # 西面（駐輪スペースの道路側）
      box('f_h', X0, X0 + FW, YO0, YO1, ZS, FT, 'con'),          # 開口上の梁型
      box('f_n', X0, XF, YO1, Y1, 0.0, FT, 'con'),               # 北面
      box('f_s', X0 + FW, XF, Y0, Y0 + FW, ZS, FT, 'con'),            # 南面 梁型（下は駐輪スペースの出入り）
      box('f_b', X0 + FW, XF, 2.42, 2.62, ZS, FT, 'con'),        # ボイドとフラットルーフの間の梁
      box('f_r', X0 + FW, XF, Y0 + FW, 2.42, ZS, FT - 0.22, 'con')]  # フラットルーフ（駐輪上部）
for o in fr: bevel(o, 0.006)
# 天端のスチール笠木
for (a, b, c_, d_) in ((X0 - 0.01, X0 + FW + 0.01, Y0 - 0.01, YO1), (X0 - 0.01, XF, YO1, Y1 + 0.01), (X0 - 0.01, XF, Y0 - 0.01, Y0 + FW + 0.01), (X0 + FW, XF, 2.42, 2.62)):
    box('f_cap', a, b, c_, d_, FT, FT + 0.012, 'steel')

# ---------------------------------------------------------------- 屋根: 薄いダークスチールの屋根面（軒の出なし、端部 12mm）
def roof_cap(name, x0, x1, ya, yb):
    ya -= 0.012; yb += 0.012
    prism_x(name, x0 - 0.012, x1 + 0.012, [(ya, zt(ya) - 0.03), (yb, zt(yb) - 0.03), (yb, zt(yb) + 0.012), (ya, zt(ya) + 0.012)], 'steel')
roof_cap('cap_w', XF, XPW, Y0, Y1)
roof_cap('cap_b', XPW, XPE, YB, Y1)
roof_cap('cap_e', XPE, X1, Y0, Y1)

# ---------------------------------------------------------------- 1階 西側（カーポート・駐輪・ポーチ）
# 軒天（2階床下・フラットルーフ下）: ウォルナット羽目
for k in range(int((Y1 - Y0) / 0.12)):
    y = Y0 + 0.004 + k * 0.12
    box('soffit', XF, XC, y, y + 0.112, ZS - 0.021, ZS - 0.002, 'walnut_soffit')
    if Y0 + FW < y < 2.42 - 0.11:
        box('soffit', X0 + FW, XF, y, y + 0.112, ZS - 0.021, ZS - 0.002, 'walnut_soffit')
box('soffit_back', XF, XC, Y0, Y1, ZS - 0.002, ZS, 'walnut_back')
box('soffit_back2', X0 + FW, XF, Y0 + FW, 2.42, ZS - 0.002, ZS, 'walnut_back')
# カーポート奥壁（1階西面）: ウォルナットの縦羽目
for k in range(int((Y1 - 0.02 - 2.62) / 0.16)):
    y = 2.62 + k * 0.16
    box('cp_board', XC - 0.03, XC, y, y + 0.155, 0.03, ZS - 0.021, 'walnut')
box('cp_back', XC - 0.001, XC + 0.01, 2.6, Y1, 0.0, ZS, 'walnut_back')
# 玄関ポーチ: 溶岩石の袖壁（南・北）、砂色左官の奥壁、ウォルナットの扉
PX = XC - 0.93
stone_wall('s_porch_n', PX, XC, 2.40, 2.60, 0.0, ZS - 0.021)
stone_wall('s_porch_s', PX, XC, Y0, Y0 + 0.18, 0.0, ZS - 0.021)
box('ent_wall', XC - 0.02, XC, Y0 + 0.18, 2.40, 0.0, ZS, 'sand')
box('edoor', XC - 0.06, XC - 0.02, 1.20, 2.09, 0.36, 2.62, 'walnut')
box('ehandle', XC - 0.10, XC - 0.065, 1.29, 1.315, 0.95, 2.05, 'steel')
box('porch', PX, XC - 0.02, Y0 + 0.18, 2.40, -0.3, 0.36, 'setts')
box('step2', PX - 0.28, PX, Y0 + 0.18, 2.40, -0.3, 0.24, 'setts')
box('step1', PX - 0.59, PX - 0.28, Y0 + 0.18, 2.40, -0.3, 0.12, 'setts')

# ---------------------------------------------------------------- 中庭: 境界まで壁を延ばして道路側から入れない
box('pw_w', XPW - 0.144, XPW, 0.05, Y0, 0.0, 2.1, 'con')
box('pw_e', XPE, XPE + 0.144, 0.05, Y0, 0.0, 2.1, 'con')
stone_wall('s_patio', XPW, XPE, 0.05, 0.25, 0.0, 2.1)

# ---------------------------------------------------------------- Pコン（セパ穴）・打継ぎ目地
def inside(h, u, z): return any(a <= u <= b and c <= z <= d for a, b, c, d in h)
r = 0.013
holes_W2 = [(2.64 - 0.06, 3.28 + 0.06, 4.02 - 0.06, 5.42 + 0.06)]
holes_S2 = [(XF + a - 0.06, XF + a + 0.72, 4.06, 5.46) for a in (1.104, 3.405, 5.663)] + [(XF + 4.26, XF + 5.02, 0.0, 2.5)]
holes_SE = [(XF + 13.73, XF + 15.48, 4.49, 5.41), (XF + 13.73, XF + 15.48, 1.49, 2.41)]
z = FT + 0.3
while z < zt(Y0) - 0.15:
    for k in range(40):                                  # 2階 西面（フレーム天端より上）
        y = Y0 + 0.3 + k * 0.6
        if y > Y1 - 0.2: break
        if z < zt(y) - 0.2 and not inside(holes_W2, y, z):
            box('pc', XF - 0.003, XF + 0.01, y - r, y + r, z - r, z + r, 'pcon')
    z += 0.45
z = ZS + 0.3
while z < zt(Y0) - 0.15:
    for k in range(40):                                  # 西棟・東棟 南面
        x = XF + 0.3 + k * 0.6
        if x > X1 - 0.2: break
        if XPW - 0.15 < x < XPE + 0.15: continue
        if not inside(holes_S2 + holes_SE, x, z):
            box('pc', x - r, x + r, Y0 - 0.003, Y0 + 0.01, z - r, z + r, 'pcon')
    z += 0.45
z = 0.45
while z < FT - 0.15:                                     # フレーム西面
    for k in range(12):
        y = Y0 + 0.3 + k * 0.6
        if y > Y1 - 0.2: break
        if z < ZS or y < YO0 - 0.1 or y > YO1 + 0.05:
            if (y < YO0 - 0.1 or y > YO1 + 0.05) or z > ZS:
                if not (YO0 - 0.05 < y < YO1 + 0.05 and z < ZS + 0.15):
                    box('pc', X0 - 0.003, X0 + 0.01, y - r, y + r, z - r, z + r, 'pcon')
    z += 0.45
for zj in (6.08,):                                        # 打継ぎ目地
    yj = Y0 + (zt(Y0) - zj) / 0.6
    box('jW', XF - 0.002, XF + 0.01, Y0, yj, zj, zj + 0.012, 'joint_c')
    box('jS', XF, XPW, Y0 - 0.002, Y0 + 0.01, zj, zj + 0.012, 'joint_c')
    box('jE', XPE, X1, Y0 - 0.002, Y0 + 0.01, zj, zj + 0.012, 'joint_c')

# ---------------------------------------------------------------- 外構（舗装・植栽帯）
box('pave_ap', RB, X0 + FW, YO0, YO1, -0.3, 0.03, 'setts')          # カーポート前（道路境界まで）
box('pave_cp', X0 + FW, XC, 2.40, Y1, -0.3, 0.03, 'setts')          # カーポート（2階の下）
box('pave_bk', X0 + FW, PX - 0.59, Y0, 2.40, -0.3, 0.03, 'setts')   # 駐輪スペース
box('bed_sw', RB, X0, 0.02, YO0, -0.3, 0.06, 'mulch')               # フレーム前の植栽帯
box('bed_nw', RB, X0, YO1, SW - 0.02, -0.3, 0.06, 'mulch')
box('bed_nw2', X0, XF + 0.4, Y1, SW - 0.02, -0.3, 0.06, 'mulch')
box('bed_edge', RB, X0, YO0 - 0.02, YO0, -0.3, 0.07, 'steel')
box('bed_edge2', RB, X0, YO1, YO1 + 0.02, -0.3, 0.07, 'steel')
# 北側の境界フェンス（カーポート北側の抜け）と隣家外壁（抜けの背景）
for k in range(int((XC + 0.8 - XF) / 0.1)):
    x = XF + k * 0.1
    box('nfence', x, x + 0.075, 6.98, 7.03, 0.0, 1.8, 'walnut')
box('nb_wall', XF - 0.2, XC + 1.2, 8.1, 8.2, 0.0, 3.2, 'nb_wall4')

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

TREE = (0.98, 1.45)
plant('tree_small_02', None, (TREE[0], TREE[1], 0.06), 2.3 / 4.56, 1.9)          # フレーム前の樹木（樹高 約2.3m）
plant('fern_02', ['fern_02_b'], (1.02, 0.62, 0.06), 1.15, 0.4)
plant('fern_02', ['fern_02_c'], (1.08, 1.02, 0.06), 1.25, 2.1)
plant('anthurium_botany_01', ['anthurium_botany_01_b'], (1.0, 1.95, 0.06), 1.15, 2.6)
plant('fern_02', ['fern_02_b'], (1.08, 2.36, 0.06), 1.25, 4.0)
plant('fern_02', ['fern_02_c'], (1.0, 6.4, 0.06), 1.6, 1.0)
plant('calathea_orbifolia_01', ['calathea_orbifolia_01_a'], (1.5, 6.62, 0.06), 1.4, 0.9)
plant('fern_02', ['fern_02_b'], (2.15, 6.68, 0.06), 1.45, 3.0)
plant('fern_02', ['fern_02_d'], (0.98, 6.92, 0.06), 1.3, 0.2)

# ---------------------------------------------------------------- 照明（参考写真: ダウンライトの光だまり・壁のスカラップ・樹木のアッパー・室内の灯り）
for (x, y) in ((3.0, 3.55), (3.0, 5.15), (4.3, 3.55), (4.3, 5.15)):     # カーポート
    downlight('dl_cp', x, y, ZS - 0.021, 12)
for y in (3.15, 4.15, 5.15, 5.95):                                      # ウォルナット奥壁のスカラップ
    downlight('dl_wash', XC - 0.32, y, ZS - 0.021, 9, 70)
downlight('dl_po1', XC - 0.38, 1.0, ZS - 0.021, 9, 70)                 # 玄関ポーチ（扉と溶岩石）
downlight('dl_po2', XC - 0.38, 2.15, ZS - 0.021, 9, 70)
downlight('dl_bk', 2.9, 1.5, ZS - 0.021, 8, 80)                        # 駐輪スペース
downlight('dl_fr', 1.85, 1.5, ZS - 0.021, 6, 80)                       # フラットルーフ下
strip('led_lava', PX + 0.46, Y0 + 0.24, 0.09, 0.8, 0.03, 4)                # ポーチ溶岩石壁の足元
strip('led_door', XC - 0.16, 1.62, 0.42, 0.03, 0.9, 5)                 # 扉の足元
strip('led_frame', X0 - 0.07, (Y0 + YO0) / 2, 0.09, 0.03, YO0 - Y0 - 0.1, 9)   # フレーム西面のグレージング
strip('led_void', XF - 0.09, (YO0 + YO1) / 2, FT - 0.08, 0.03, YO1 - YO0 - 0.3, 7)  # ボイドから2階西面を照らし上げ
strip('led_nwall', (XF + XC) / 2, 6.93, 0.09, XC - XF - 0.4, 0.03, 7)  # 北側（カーポート抜け）の足元
spot('up_tree', (TREE[0] + 0.05, TREE[1] + 0.1, 0.09), 22, 50, 0.6, up=True)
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
SWX0 = float(sys.argv[sys.argv.index('--swx0') + 1]) if '--swx0' in sys.argv else 0.25   # 既存南側擁壁の道路側端（道路後退で切り詰め）
holdout(box('swall_h', SWX0, 19.44, -0.16, 0.0, -0.05, 0.80, hm))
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
if '--day' in sys.argv:   # 晴天の昼景：現況写真の撮影時刻（冬の午後・西南西の低い日差し）に合わせる
    skyn_ = wn.new('ShaderNodeTexSky'); skyn_.sky_type = 'MULTIPLE_SCATTERING'
    az, el = 248.0, 24.0
    skyn_.sun_elevation = math.radians(el); skyn_.sun_rotation = math.radians(90 - az); skyn_.sun_disc = False
    wl.new(skyn_.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = float(sys.argv[sys.argv.index('--daysky') + 1]) if '--daysky' in sys.argv else 0.17
    sun.energy = float(sys.argv[sys.argv.index('--sunk') + 1]) if '--sunk' in sys.argv else 4.6
    sun.angle = math.radians(0.6); sun.color = (1.0, 0.94, 0.86)
    dv = Vector((math.sin(math.radians(az)) * math.cos(math.radians(el)), math.cos(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))))
    so.rotation_euler = (-dv).to_track_quat('-Z', 'Y').to_euler()

# ---------------------------------------------------------------- カメラ（消失点キャリブレーション）
W_IMG, H_IMG = 2336, 1752
PAD = int(sys.argv[sys.argv.index('--pad') + 1]) if '--pad' in sys.argv else 150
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
if '--border' in sys.argv:   # 部分再レンダー（画素で u0 v0 u1 v1、出力は全体サイズのまま）
    i = sys.argv.index('--border'); u0, v0, u1, v1 = [float(x) for x in sys.argv[i + 1:i + 5]]
    Wr, Hr = sc.render.resolution_x, sc.render.resolution_y
    sc.render.use_border = True; sc.render.use_crop_to_border = False
    sc.render.border_min_x, sc.render.border_max_x = u0 / Wr, u1 / Wr
    sc.render.border_min_y, sc.render.border_max_y = 1 - v1 / Hr, 1 - v0 / Hr
if '--clay' in sys.argv:
    vl.material_override = mat('clay', (0.8, 0.8, 0.8), 0.9)
import time; t0 = time.time()
bpy.ops.render.render(write_still=True)
print('DONE', OUT, round(time.time() - t0), 's')
