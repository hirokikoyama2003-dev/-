#!/usr/bin/env python3
"""塗り足し付きRGB版下PDF → 印刷入稿用CMYK PDF

使い方:  python3 cmyk.py 表裏まとめ.pdf 入力1.pdf=単体1.pdf 入力2.pdf=単体2.pdf
準備  :  apt-get install icc-profiles poppler-utils / pip install pikepdf pillow numpy scikit-image
基準色:  Japan Color 2011 Coated（コート紙・枚葉オフセット）

やっていること
 - 小さい濃色の文字は墨(K)1色。版ずれしてもにじまない
 - ブランドの朱・紺・金は下の表の掛け合わせに固定（機械変換の濁りを避ける）
 - 写真は半透明の帯・影ごと350dpiに統合してからICC変換し、インキ総量を300%以内に（JPEG圧縮の揺れを見込み292%で制限）
 - 間取り図は無彩色の線と文字をK1色に、色面だけCMYに
 - 文字はすべてアウトライン化。透明効果・RGBは残さない
"""
import datetime, io, os, subprocess, sys, tempfile, zlib
import numpy as np, pikepdf
from pikepdf import Name, Array, Dictionary
from PIL import Image, ImageCms

ICC = os.environ.get('CMYK_ICC', '/usr/share/color/icc/JapanColor2011Coated.icc')
DPI, TAC, MM = 350, 292, 72 / 25.4
W, H = 216 * MM, 303 * MM

NAVY = (60, 35, 25, 90)
RED = (0, 90, 95, 0)
# 面・罫線・10pt以上の文字
FILL = {'#ffffff': (0, 0, 0, 0), '#000000': (0, 0, 0, 100), '#16212c': NAVY, '#1f2a35': NAVY, '#1d232a': NAVY,
        '#0e151c': (65, 45, 35, 95),   # 写真の下敷き（表に出ない）
        '#e73c17': RED, '#d8c39a': (17, 24, 44, 0), '#b8995f': (30, 40, 72, 0), '#e0875a': (8, 57, 67, 0),
        '#f7f4ee': (3, 3, 7, 0), '#efe6d2': (6, 9, 19, 0), '#d9d2c3': (0, 3, 9, 17), '#c9c2b3': (0, 4, 11, 26),
        '#b3a88f': (0, 5, 16, 38), '#cfd3d6': (0, 0, 0, 22), '#c9ced4': (0, 0, 0, 25), '#d6dadf': (0, 0, 0, 18),
        '#d0d4d9': (0, 0, 0, 20), '#b9bfc6': (0, 0, 0, 32), '#5d6670': (0, 0, 0, 80), '#5b646d': (0, 0, 0, 80),
        '#55606a': (0, 0, 0, 80), '#6a727a': (0, 0, 0, 72), '#39414a': (0, 0, 0, 90), '#3c4853': (0, 0, 0, 90),
        '#33404c': (0, 0, 0, 92), '#333333': (0, 0, 0, 90),
        # ベクターの間取り図・区画図（岡本3丁目）。深沢・新町の間取り図の実測インキ値にそろえる
        '#f3e6c0': (5, 9, 30, 0), '#d1eae4': (20, 0, 12, 0), '#f0ddc6': (6, 14, 24, 0), '#f7dbd6': (2, 18, 12, 0),
        '#a7abae': (0, 0, 0, 42), '#e7d6a8': (10, 15, 40, 0),
        '#bcd0ac': (28, 6, 38, 4), '#90a893': (42, 16, 42, 14),
        # 岡本3丁目：濃紺の面と、その上に置く間取り図（白を使わず生成り〜砂色にする）
        '#21303e': (66, 44, 30, 70), '#dcc594': (10, 19, 44, 3), '#b9d0c8': (28, 6, 20, 5), '#d9bd98': (9, 24, 40, 5),
        '#e6bfb2': (5, 28, 24, 3), '#a0978a': (0, 6, 14, 42), '#cbb27c': (13, 24, 52, 9)}
# 10pt未満の文字だけ差し替え
SMALL = {'#16212c': (0, 0, 0, 100), '#1f2a35': (0, 0, 0, 100), '#1d232a': (0, 0, 0, 100)}

_srgb = ImageCms.createProfile('sRGB')
_out = ImageCms.getOpenProfile(ICC)
_fwd = ImageCms.buildTransform(_srgb, _out, 'RGB', 'CMYK', renderingIntent=1, flags=0x2000)
_back = ImageCms.buildTransform(_out, _srgb, 'CMYK', 'RGB', renderingIntent=1, flags=0x2000)


def cmyk(im):
    return np.array(ImageCms.applyTransform(im.convert('RGB'), _fwd)).astype(np.float32) / 2.55


def limit(a, tac=TAC):
    """総量オーバー分はCMYを等分に減らし、その1/3をKで補う"""
    over = np.clip(a.sum(2) - tac, 0, None)
    a = a.copy()
    k2 = np.minimum(100, a[..., 3] + over / 3)
    cut = over + (k2 - a[..., 3])
    s = np.maximum(a[..., :3].sum(2), 1e-6)
    a[..., :3] *= (1 - cut / s)[..., None]
    a[..., 3] = k2
    return a


def u8(a):
    return np.clip(np.floor(a * 2.55 + 1e-3), 0, 255).astype(np.uint8)


def grey_curve():
    from skimage.color import rgb2lab
    k = np.zeros((1, 256, 4), np.uint8); k[0, :, 3] = np.arange(256)
    lk = rgb2lab(np.array(ImageCms.applyTransform(Image.fromarray(k, 'CMYK'), _back)) / 255.)[0, :, 0]
    g = rgb2lab(np.repeat(np.arange(256)[None, :, None], 3, 2) / 255.)[0, :, 0]
    lo = lk.min(); g = lo + (g - 0) / 100 * (lk.max() - lo) if g.min() < lo else g
    return np.interp(-g, -lk, np.arange(256) / 2.55)


def plan(im, ppi):
    """間取り図: RGB = 明るい色味 × 濃さ に分け、濃さはKだけで刷る"""
    a = np.array(im.convert('RGB')).astype(np.float32)
    mx, sat = a.max(2), a.max(2) - a.min(2)
    floor = 225.                                           # 床などの色面はこれより明るい。そこにはKを入れない
    v = np.where(sat < 10, mx / 255, np.minimum(1, mx / floor))
    hue = np.where(sat[..., None] < 10, 255, np.minimum(255, a / np.maximum(v, 1e-2)[..., None]))
    out = cmyk(Image.fromarray(hue.round().astype(np.uint8)))
    out[..., 3] = grey_curve()[(v * 255).round().astype(int)]
    out[v >= 252 / 255, 3] = 0
    # 色を約0.1mmだけ黒い線・文字の下へ広げる。版がずれても白いすき間が出ない
    from PIL import ImageFilter
    n = 2 * max(1, round(ppi * 0.12 / 25.4)) + 1
    dark = out[..., 3] > 20
    for k in range(3):
        wide = np.array(Image.fromarray(u8(out[..., k])).filter(ImageFilter.MaxFilter(n))) / 2.55
        out[..., k] = np.where(dark, wide, out[..., k])
    return out


SWAP = {}    # 画素数 → 印刷用に作っておいたCMYK画像（TIFF）。下地の濃色とぴったり同じ配合にしたい図に使う
ZU = set()   # 販売資料の図（ぼかしのある絵＋黒い文字）として扱うPNGの画素数


def zu(im):
    """販売資料の図: 絵や薄い地色は写真と同じICC変換、黒・灰色の文字と線だけKで刷る（版ずれでにじまない）"""
    a = np.array(im.convert('RGB')).astype(np.float32); mx, sat = a.max(2), a.max(2) - a.min(2)
    w = (np.clip((44 - sat) / 16, 0, 1) * np.clip((228 - mx) / 40, 0, 1))[..., None]
    k = np.zeros(a.shape[:2] + (4,), np.float32); k[..., 3] = grey_curve()[mx.round().astype(int)]
    out = cmyk(im) * (1 - w) + k * w
    out[a.min(2) >= 254] = 0
    return out


def mat(o):
    return np.array([[float(o[0]), float(o[1]), 0], [float(o[2]), float(o[3]), 0], [float(o[4]), float(o[5]), 1]])


def hexof(a):
    return '#%02x%02x%02x' % tuple(round(float(x) * 255) for x in a)


def parse_glyph(stream):
    segs = []
    for ins in pikepdf.parse_content_stream(stream):
        op = str(ins.operator); a = [float(x) for x in ins.operands]
        if op in ('d0', 'd1'):
            continue
        if op == 'y':
            op, a = 'c', a + a[2:]
        assert op in ('m', 'l', 'c', 'h', 'f'), op
        segs.append((op, a))
    return segs


class Page:
    def __init__(self, path):
        self.path = path
        self.pdf = pikepdf.open(path)
        self.pg = self.pdf.pages[0]
        self.R = self.pg.Resources
        self.ins = list(pikepdf.parse_content_stream(self.pg))
        self.box = [float(v) for v in self.pg.MediaBox]
        self.fonts, self.glyphs = {}, {}

    # ---- 1回目: 画像と半透明の位置を集める
    def scan(self):
        ctm, ca, CA, sm, pat, col, clip = np.eye(3), 1., 1., False, None, '#000000', None
        st, path, self.images, self.alpha, self.state = [], [], [], [], {}
        def bb(p):
            q = np.array([[x, y, 1] for x, y in p]) @ ctm
            return [q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()]
        def cut(a, b):
            return a if b is None else [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
        for i, ins in enumerate(self.ins):
            op, a = str(ins.operator), ins.operands
            if op == 'q': st.append((ctm, ca, CA, sm, pat, col, clip))
            elif op == 'Q': ctm, ca, CA, sm, pat, col, clip = st.pop()
            elif op == 'cm': ctm = mat(a) @ ctm
            elif op == 'gs':
                g = self.R.ExtGState[str(a[0])]
                ca, CA = float(g.get('/ca', ca)), float(g.get('/CA', CA))
                if '/SMask' in g: sm = not isinstance(g.SMask, pikepdf.Name)
            elif op == 'rg': col, pat = hexof(a), None
            elif op == 'scn': pat = str(a[0])
            elif op in ('m', 'l'): path.append((float(a[0]), float(a[1])))
            elif op == 'c': path += [(float(a[k]), float(a[k + 1])) for k in (0, 2, 4)]
            elif op == 're':
                x, y, w, h = map(float, a); path += [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
            elif op in ('W', 'W*'): clip = cut(bb(path), clip)
            elif op == 'n': path = []
            elif op in ('f', 'f*', 'S'):
                al = CA if op == 'S' else ca
                b = cut(bb(path), clip); path = []
                self.state[i] = dict(alpha=al, sm=sm, pat=pat, col=col, box=b, clear=al == 1 and not sm and not pat)
                if not self.state[i]['clear']: self.alpha.append(i)
            elif op == 'BT': self.state[i] = dict(alpha=ca, sm=sm, col=col, pat=pat)
            elif op == 'Do':
                o = self.R.XObject[str(a[0])]
                assert o.Subtype == Name.Image
                self.images.append(dict(i=i, name=str(a[0]), o=o, box=cut(bb([(0, 0), (1, 0), (0, 1), (1, 1)]), clip), ctm=ctm))

    # ---- 写真＋半透明だけの版を描画
    def background(self):
        out, skip = [], False
        for i, ins in enumerate(self.ins):
            op = str(ins.operator)
            if op == 'BT': skip = True
            if not skip:
                if op in ('f', 'f*', 'S') and self.state[i]['clear']:
                    out.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator('n')))
                else:
                    out.append(ins)
            if op == 'ET': skip = False
        tmp = pikepdf.open(self.path)
        p = tmp.pages[0]
        out = [x for x in out if str(x.operator) not in ('BDC', 'EMC')]
        p.Contents = tmp.make_stream(pikepdf.unparse_content_stream(out))
        for k in ('/TrimBox', '/BleedBox', '/CropBox', '/ArtBox'):
            if k in p: del p[k]
        with tempfile.TemporaryDirectory() as d:
            tmp.save(d + '/b.pdf')
            subprocess.run(['pdftocairo', '-png', '-singlefile', '-r', str(DPI), d + '/b.pdf', d + '/b'], check=True)
            return Image.open(d + '/b.png').convert('RGB').copy()

    def regions(self):
        """画像の種類（写真・間取り図）と、写真に統合する半透明を決める"""
        self.skip, self.place = set(), {}
        photos = []
        for im in self.images:
            o = im['o']
            assert '/SMask' not in o, '透過画像はベクターか写真に置き換えてから変換する'
            im['kind'] = 'photo' if o.get('/Filter') == Name.DCTDecode else 'plan'      # 写真はJPEG、間取り図はPNGで置いている
            if im['kind'] != 'photo': continue
            photos.append(im)
        for i in self.alpha:
            b = self.state[i]['box']; area = max((b[2] - b[0]) * (b[3] - b[1]), 1e-6)
            for p in photos:
                c = p['box']
                iv = max(0, min(b[2], c[2]) - max(b[0], c[0])) * max(0, min(b[3], c[3]) - max(b[1], c[1]))
                if iv / area > .9: self.skip.add(i); break
            else:
                assert not self.state[i]['sm'] and not self.state[i]['pat'], ('写真の外に影やグラデーション', i)
        self.photos = photos

    def glyph(self, fname, code):
        if fname not in self.fonts:
            f = self.R.Font[fname]; enc, n = {}, 0
            for x in f.Encoding.Differences:
                if isinstance(x, pikepdf.Name): enc[n] = str(x); n += 1
                else: n = int(x)
            self.fonts[fname] = (f, enc, mat(f.FontMatrix), [float(w) for w in f.Widths], int(f.FirstChar))
        f, enc, fm, wd, fc = self.fonts[fname]
        key = (fname, code)
        if key not in self.glyphs: self.glyphs[key] = parse_glyph(f.CharProcs[enc[code]])
        return self.glyphs[key], fm, wd[code - fc]


def colour(h, small=False):
    if small and h in SMALL: return SMALL[h]
    if h not in FILL: raise SystemExit('配合表にない色: ' + h)
    return FILL[h]


def num(v):
    s = '%.4f' % v
    return s.rstrip('0').rstrip('.') if '.' in s else s


def path_ops(segs, M):
    o = []
    for op, a in segs:
        if op in ('h', 'f'): o.append(op if op == 'h' else 'f'); continue
        p = [np.array([a[k], a[k + 1], 1]) @ M for k in range(0, len(a), 2)]
        o.append(' '.join(num(v) for q in p for v in q[:2]) + ' ' + op)
    if o and o[-1] != 'f': o.append('f')
    return ' '.join(x for j, x in enumerate(o))


def add_image(pdf, a, jpeg):
    h, w = a.shape[:2]
    if jpeg:
        b = io.BytesIO(); Image.fromarray(a, 'CMYK').save(b, 'JPEG', quality=96, subsampling=0)
        s = pdf.make_stream(b.getvalue()); s.Filter = Name.DCTDecode
        s.Decode = Array([1, 0] * 4)                        # PillowのCMYK JPEGは反転保存
    else:
        s = pdf.make_stream(b''); s.write(zlib.compress(a.tobytes(), 9), filter=Name.FlateDecode)
    s.Type, s.Subtype, s.Width, s.Height = Name.XObject, Name.Image, w, h
    s.ColorSpace, s.BitsPerComponent = Name.DeviceCMYK, 8
    return s


def convert(path, pdf):
    P = Page(path); P.scan(); P.regions()
    bg = P.background()
    x0, y0, x1, y1 = P.box
    sx, sy = W / (x1 - x0), H / (y1 - y0)                   # 表裏とも正確に216×303mmへ（±0.05%以内）
    assert abs(sx - 1) < 1e-3 and abs(sy - 1) < 1e-3
    px = DPI / 72
    xobj, info = Dictionary(), []
    for n, p in enumerate(P.photos):
        b = p['box']
        b = [max(b[0], x0), max(b[1], y0), min(b[2], x1), min(b[3], y1)]
        l, r = int(np.floor((b[0] - x0) * px + 1e-6)), int(np.ceil((b[2] - x0) * px - 1e-6))
        t, m = int(np.floor((y1 - b[3]) * px + 1e-6)), int(np.ceil((y1 - b[1]) * px - 1e-6))
        r, m = min(r, bg.width), min(m, bg.height)
        crop = np.array(bg.crop((l, t, r, m)))
        # 端の半端な画素は下地の白が混じるので、1つ内側の画素で埋める
        crop[0], crop[-1] = crop[1], crop[-2]; crop[:, 0], crop[:, -1] = crop[:, 1], crop[:, -2]
        a = u8(limit(cmyk(Image.fromarray(crop))))
        xobj['/Ph%d' % n] = add_image(pdf, a, True)
        P.place[p['i']] = ('q %s re W n %s cm /Ph%d Do Q' % (
            ' '.join(num(v) for v in (b[0], b[1], b[2] - b[0], b[3] - b[1])),
            ' '.join(num(v) for v in ((r - l) / px, 0, 0, (m - t) / px, x0 + l / px, y1 - m / px)), n))
        info.append(('写真', a.shape[1], a.shape[0], DPI))
    done = {}
    for p in P.images:
        if p['kind'] == 'plan':
            if p['name'] not in done:
                im = pikepdf.PdfImage(p['o']).as_pil_image()
                done[p['name']] = '/Pl%d' % len(done)
                ppi = im.width / (np.hypot(*p['ctm'][0, :2]) / 72)
                xobj[done[p['name']]] = add_image(pdf, np.array(Image.open(SWAP[im.size])) if im.size in SWAP else u8(limit(zu(im) if im.size in ZU else plan(im, ppi))), False)
                info.append(('間取り', im.width, im.height, round(ppi)))

    # ---- 2回目: 書き出し
    out = ['%.8f 0 0 %.8f %.6f %.6f cm' % (sx, sy, -x0 * sx, -y0 * sy)]
    ctm, st, start, col, gone = np.eye(3), [], None, '#000000', 0
    tm = lm = np.eye(3); font, fs = None, 1.; intext = False
    for i, ins in enumerate(P.ins):
        op, a = str(ins.operator), ins.operands
        if op in ('BDC', 'EMC', 'RG', 'CS', 'cs', 'SCN', 'scn'): continue
        if op == 'rg': col = hexof(a); continue
        if op == 'gs':
            g = P.R.ExtGState[str(a[0])]
            if '/LW' in g: out.append('%s w %d J %d j %s M' % (num(float(g.LW)), int(g.LC), int(g.LJ), num(float(g.ML))))
            continue
        if op == 'BT': intext, tm, lm, ts = True, np.eye(3), np.eye(3), P.state[i]; continue
        if op == 'ET': intext = False; continue
        if intext:
            if op == 'Tf': font, fs = str(a[0]), float(a[1])
            elif op == 'Tm': tm = lm = mat(a)
            elif op == 'Td': lm = mat([1, 0, 0, 1, a[0], a[1]]) @ lm; tm = lm
            elif op == 'Tj':
                if ts['alpha'] == 0: continue                # 影用の見えない文字
                assert ts['alpha'] == 1 and not ts['sm']
                m = tm @ ctm; size = fs * np.hypot(m[1, 0], m[1, 1])
                c = colour(col, size < 9.95)
                g = []
                for code in bytes(a[0]):
                    segs, fm, w = P.glyph(font, code)
                    if any(s[0] != 'f' for s in segs):
                        g.append(path_ops(segs, fm @ np.diag([fs, fs, 1.]) @ tm))
                    tm = mat([1, 0, 0, 1, w * fm[0, 0] * fs, 0]) @ tm
                if g: out.append(' '.join(num(v / 100) for v in c) + ' k\n' + '\n'.join(g))
            else: raise SystemExit('未対応の文字命令 ' + op)
            continue
        if op == 'q': st.append((ctm, col))
        elif op == 'Q': ctm, col = st.pop()
        elif op == 'cm': ctm = mat(a) @ ctm
        elif op == 'Do':
            p = next(p for p in P.images if p['i'] == i)
            if i in P.skip: continue
            if p['kind'] == 'plan': out.append(done[p['name']] + ' Do')
            else:                                            # ページ座標で置く
                inv = np.linalg.inv(ctm)
                out.append('q %s cm %s Q' % (' '.join('%.8f' % v for v in (inv[0, 0], inv[0, 1], inv[1, 0], inv[1, 1], inv[2, 0], inv[2, 1])), P.place[i]))
            continue
        if op in ('m', 're') and start is None: start = len(out)
        if op in ('f', 'f*', 'S'):
            s = P.state[i]
            if i in P.skip: del out[start:]; start = None; gone += 1; continue
            if s['alpha'] == 0: del out[start:]; start = None; continue
            c = np.array(colour(s['col']), float)
            if s['alpha'] < 1:                               # 紺ベタ上の半透明罫 → 版ごとに混ぜて不透明に
                under = P.under(s['box'])
                c = c * s['alpha'] + np.array(colour(under), float) * (1 - s['alpha'])
            out.insert(start, ' '.join(num(v / 100) for v in c) + (' K' if op == 'S' else ' k')); start = None
        if op == 'n': start = None
        if op == 'd':                                     # 点線
            out.append('[%s] %s d' % (' '.join(num(float(v)) for v in a[0]), num(float(a[1])))); continue
        out.append((' '.join(num(float(v)) if op != 'cm' else '%.8f' % float(v) for v in a) + ' ' + op).strip())
    page = Dictionary(Type=Name.Page, MediaBox=Array([0, 0, round(W, 4), round(H, 4)]),
                      BleedBox=Array([0, 0, round(W, 4), round(H, 4)]),
                      TrimBox=Array([round(v * MM, 4) for v in (3, 3, 213, 300)]),
                      Resources=Dictionary(XObject=xobj, ProcSet=Array([Name.PDF, Name.ImageC])),
                      Contents=pdf.make_stream('\n'.join(out).encode()))
    pdf.pages.append(pikepdf.Page(pdf.make_indirect(page)))
    print(os.path.basename(path), '半透明の統合', gone, ' / 画像', info)


def under(self, b):
    """半透明罫の下地の色（文字と罫を除いた版で、罫のすぐ外側を拾う）"""
    if not hasattr(self, '_flat'):
        tmp = pikepdf.open(self.path); p = tmp.pages[0]; out, skip = [], False
        for i, ins in enumerate(self.ins):
            op = str(ins.operator)
            if op == 'BT': skip = True
            if not skip and op not in ('BDC', 'EMC'):
                out.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator('n')) if i in self.state and op != 'BT' and not self.state[i]['clear'] else ins)
            if op == 'ET': skip = False
        p.Contents = tmp.make_stream(pikepdf.unparse_content_stream(out))
        for k in ('/TrimBox', '/BleedBox', '/CropBox'):
            if k in p: del p[k]
        with tempfile.TemporaryDirectory() as d:
            tmp.save(d + '/b.pdf'); subprocess.run(['pdftoppm', '-png', '-singlefile', '-r', '144', d + '/b.pdf', d + '/b'], check=True)
            self._flat = np.array(Image.open(d + '/b.png').convert('RGB'))
    y1, x0 = self.box[3], self.box[0]
    X = [int((b[0] + (b[2] - b[0]) * f - x0) * 2) for f in (.1, .5, .9)]; Y = [int((y1 - (b[1] + (b[3] - b[1]) * f)) * 2) for f in (.1, .5, .9)]
    px = np.median([self._flat[y, x] for y in Y for x in X], axis=0)
    best = min(FILL, key=lambda h: sum(abs(int(h[1 + 2 * k:3 + 2 * k], 16) - px[k]) for k in range(3)))
    assert sum(abs(int(best[1 + 2 * k:3 + 2 * k], 16) - px[k]) for k in range(3)) < 12, (px, best)
    return best


Page.under = under

def finish(pdf, dst):
    if '/OutputIntents' not in pdf.Root:
        icc = pdf.make_stream(open(ICC, 'rb').read()); icc.N = 4
        pdf.Root.OutputIntents = Array([Dictionary(Type=Name.OutputIntent, S=Name('/GTS_PDFX'), OutputConditionIdentifier='JC201103',
            OutputCondition='Japan Color 2011 Coated', RegistryName='http://www.color.org', Info='Japan Color 2011 Coated', DestOutputProfile=icc)])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("D:%Y%m%d%H%M%S+00'00'")
    for k, v in {'/Title': os.path.splitext(os.path.basename(dst))[0], '/Creator': 'flyer/cmyk.py', '/CreationDate': now, '/ModDate': now, '/Trapped': Name('/False')}.items():
        pdf.docinfo[k] = v
    pdf.save(dst, force_version='1.3', object_stream_mode=pikepdf.ObjectStreamMode.disable, compress_streams=True)
    print(dst, round(os.path.getsize(dst) / 1e6, 1), 'MB')


def single(job):
    pdf = pikepdf.new(); convert(job[0], pdf); finish(pdf, job[1])


if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    jobs = [a.split('=') for a in sys.argv[2:]]
    with ProcessPoolExecutor(2) as ex: list(ex.map(single, jobs))
    book = pikepdf.new()
    for _, f in jobs: book.pages.extend(pikepdf.open(f).pages)
    finish(book, sys.argv[1])
