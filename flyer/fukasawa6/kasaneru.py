"""表面PDFの下帯だけを新しい下帯に差し替える。使い方: python3 kasaneru.py <元の表面.pdf> <下帯.pdf> <出力.pdf>

帯より上（写真・価格・間取り・物件概要）の描画命令には手を付けない。
"""
import os, sys
import numpy as np, pikepdf
from pikepdf import Array, Dictionary, Name, Operator
MM = 72 / 25.4
OLD_TOP = 26.6 * MM          # 元の下帯の上端（塗り足し込みの下端から）

def mat(o):
    return np.array([[float(o[0]), float(o[1]), 0], [float(o[2]), float(o[3]), 0], [float(o[4]), float(o[5]), 1]])

base, obi = pikepdf.open(sys.argv[1]), pikepdf.open(sys.argv[2])
pg = base.pages[0]
nop = pikepdf.ContentStreamInstruction([], Operator('n'))
out, ctm, st, ys, cut = [], np.eye(3), [], [], dict(shape=0, image=0, text=0)
lm = tm = np.eye(3)
for ins in pikepdf.parse_content_stream(pg):
    op, a = str(ins.operator), ins.operands
    if op == 'q': st.append(ctm)
    elif op == 'Q': ctm = st.pop()
    elif op == 'cm': ctm = mat(a) @ ctm
    elif op in ('m', 'l'): ys.append((np.array([float(a[0]), float(a[1]), 1]) @ ctm)[1])
    elif op == 'c': ys += [(np.array([float(a[k]), float(a[k + 1]), 1]) @ ctm)[1] for k in (0, 2, 4)]
    elif op == 're': ys += [(np.array([float(a[0]), float(a[1]) + h, 1]) @ ctm)[1] for h in (0, float(a[3]))]
    elif op in ('f', 'f*', 'S', 'n'):
        if op != 'n' and max(ys) < OLD_TOP: ins = nop; cut['shape'] += 1
        ys = []
    elif op == 'Do' and max((np.array([x, y, 1]) @ ctm)[1] for x in (0, 1) for y in (0, 1)) < OLD_TOP:
        cut['image'] += 1; continue
    elif op == 'BT': lm = tm = np.eye(3)
    elif op == 'Tm': lm = tm = mat(a)
    elif op == 'Td': lm = tm = mat([1, 0, 0, 1, a[0], a[1]]) @ lm
    elif op == 'Tj' and (tm @ ctm)[2, 1] < OLD_TOP: cut['text'] += 1; continue
    out.append(ins)
print('元の下帯から外したもの', cut)

# 新しい下帯を、仕上がり位置（TrimBoxの左下）を合わせて重ねる
o = obi.pages[0]
tx, ty = float(pg.TrimBox[0]) - 5 * MM, float(pg.TrimBox[1]) - 5 * MM
new = lambda n: Name('/Obi' + str(n)[1:])
body = []
for ins in pikepdf.parse_content_stream(o):
    op, a = str(ins.operator), list(ins.operands)
    if op in ('BDC', 'EMC'): continue
    if op in ('gs', 'Do', 'Tf') or (op in ('scn', 'SCN') and isinstance(a[-1], pikepdf.Name)):
        k = 0 if op == 'Tf' else -1; a[k] = new(a[k])
    body.append(pikepdf.ContentStreamInstruction(a, ins.operator))
for kind in ('/ExtGState', '/Font', '/XObject', '/Pattern'):
    if kind not in o.Resources: continue
    if kind not in pg.Resources: pg.Resources[kind] = Dictionary()
    for k, v in o.Resources[kind].items():
        c = base.copy_foreign(v if v.is_indirect else obi.make_indirect(v))
        if kind == '/Pattern':                    # 模様はページ座標で決まるので、ずらした分を足す
            m = [float(x) for x in c.get('/Matrix', [1, 0, 0, 1, 0, 0])]; c.Matrix = Array(m[:4] + [m[4] + tx, m[5] + ty])
        pg.Resources[kind][str(new(k))] = c
data = b'q\n' + pikepdf.unparse_content_stream(out) + b'\nQ\nq 1 0 0 1 %.4f %.4f cm\n' % (tx, ty) + pikepdf.unparse_content_stream(body) + b'\nQ\n'
pg.Contents = base.make_stream(data)
pg.remove_unreferenced_resources()
base.save(sys.argv[3])
print(sys.argv[3], round(os.path.getsize(sys.argv[3]) / 1e6, 1), 'MB')
