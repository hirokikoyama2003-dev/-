#!/usr/bin/env python3
"""売地チラシのRGB版下 → 入稿用CMYK。  python3 nyuko.py okamoto3 [shinmachi3]
img/ に同じ名前の .tif（印刷用CMYK）がある図は、PNGの代わりにそちらを使う（下地の生成りと配合をぴったりそろえるため）"""
import glob, os, sys
from PIL import Image
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, ROOT)
import cmyk, pikepdf
for n in sys.argv[1:]:
    cmyk.SWAP.clear()
    for t in sorted(glob.glob(f'{ROOT}/{n}/img/*.tif')):
        z = Image.open(t[:-4] + '.png').size; assert z == Image.open(t).size and z not in cmyk.SWAP, t; cmyk.SWAP[z] = t
    src = pikepdf.open(f'{ROOT}/{n}/out/{n}_A4_nuritashi3mm.pdf')
    z = {(int(o.Width), int(o.Height)) for o in src.pages[0].Resources.XObject.values() if o.get('/Filter') != pikepdf.Name.DCTDecode}
    assert z == set(cmyk.SWAP), ('印刷用に差し替わらない図がある', z ^ set(cmyk.SWAP))
    cmyk.single((f'{ROOT}/{n}/out/{n}_A4_nuritashi3mm.pdf', f'{ROOT}/nyuko/{n}_A4_CMYK_nuritashi3mm.pdf'))
