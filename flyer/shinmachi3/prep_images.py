#!/usr/bin/env python3
"""新町3丁目: 写真と図面を印刷サイズに整える。
  python3 prep_images.py <現地写真（上端30px・下端168pxを除いて4倍）> <入稿済みチラシPDF（区画図2点を取り出す）>
外観CGと間取り図は img/moto/ の元画像を使う。現地写真は景色の加筆・消去をせず、切り抜きと明るさ・色調の調整だけを行う。"""
import os, sys
import cv2
import numpy as np
import pikepdf
from PIL import Image, ImageCms
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, '..'), os.path.join(HERE, '../common')]
import cmyk
from gazou import MM, NAVY, edge, ji, kami, save, shiku, smooth, sukashi, tone
OUT, MOTO = os.path.join(HERE, 'img'), os.path.join(HERE, 'img/moto')


def hero(im, H, name):
    """紙面上部 218×H mm（塗り足し込み）。現地写真を全幅で置き、見出しの載る上と左を深い紺に沈める"""
    w, h = round(218 * MM), round(H * MM)
    a = np.asarray(im.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255
    y = (np.arange(h) / MM - 4)[:, None, None]; x = (np.arange(w) / MM - 4)[None, :, None]
    Y = (a @ np.array([.299, .587, .114], np.float32))[..., None]
    a = Y + (a - Y) * 1.02                                                        # 青空は昼のまま。鮮やかさだけ少し抑える
    d = np.maximum((1 - smooth(y, 8, H - 14)) * .42, (1 - smooth(x, 70, 160)) * (1 - smooth(y, 42, H - 2)) * .68)
    a = a * (1 - d) + NAVY * np.array([.8, 1., 1.5], np.float32) * d
    a = np.clip(a, 0, 1) ** 1.10
    a = a + (NAVY - a) * (.55 * smooth(y, H - 13, H - 4))
    a += cv2.GaussianBlur(np.random.default_rng(1).normal(0, 1, a.shape[:2]), (0, 0), .8)[..., None] * .008
    save(a, os.path.join(OUT, name))


def michi(im, w, h, road, curb=685, keep=704, lw=50, rx=967):
    """一括の外観CG w×h mm：屋根の先から足元まで全部見せ、手前の道路を road mm 見せる。
    元のCGは道路が下端の23pxしかないので、路面だけを同じ色と粒子で手前へ延ばす。左右は隣家の無地の壁（左 lw px・右 rx px から先。画像の縁の線は使わない）を横に広げて合わせる。建物・植栽・空には手を加えない"""
    W, H = round(w * MM), round(h * MM); k = (H - round(road * MM)) / curb
    a = np.asarray(im).astype(np.float32); ext = (W / k - im.width) / 2
    x = np.arange(W) / k; L, R = lw + ext, rx + ext                                       # 仕上がりの各列が元のCGのどこに当たるか
    sx = np.where(x < L, 6 + x * (lw - 6) / L, np.where(x > R, rx + (x - R) * (im.width - 7 - rx) / (W / k - R), x - ext)).astype(np.float32)
    sy = np.minimum(np.arange(H) / k, keep).astype(np.float32)
    o = cv2.remap(a, np.repeat(sx[None], H, 0), np.repeat(sy[:, None], W, 1), cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    b = cv2.GaussianBlur(a[keep - 5:keep + 1].mean(0)[None], (0, 0), 9)[0]; b = np.stack([np.interp(sx, np.arange(im.width), b[:, c]) for c in range(3)], 1)
    b = cv2.GaussianBlur(b[None].astype(np.float32), (0, 0), 14)[0]; base = np.array([84, 81, 81], np.float32)
    y0 = round(keep * k); y = np.arange(H)[:, None, None]; d = np.clip((y - y0) / (H - y0), 0, 1)
    r = base + (b[None] - base) * np.exp(-1.7 * d)                                 # 灯りの照り返しは手前ほど弱く。印刷で沈まないよう手前を少し明るく
    g = np.random.default_rng(3); n = lambda s: (lambda q: q / q.std())(cv2.GaussianBlur(g.normal(0, 1, (H, W)).astype(np.float32), (0, 0), s))
    r = r + (n(.8) * 1.5 + n(2.2) * 1.3 + n(16) * .6)[..., None] * (.7 + .5 * d)          # 舗装の粒子
    m = smooth(y, y0 - 11, y0 - 1)
    return Image.fromarray(np.clip(o * (1 - m) + r * m, 0, 255).round().astype(np.uint8))


def kukaku(pdf, m):
    """区画図は、入稿済みチラシに載っている図をインキ量のまま取り出して使う"""
    icc = ImageCms.getOpenProfile(cmyk.ICC); t = ImageCms.buildTransform(icc, ImageCms.createProfile('sRGB'), 'CMYK', 'RGB', renderingIntent=1, flags=0x2000)
    doc = pikepdf.open(pdf)
    for o in list(doc.pages[1].Resources.XObject.values()):
        im = pikepdf.PdfImage(o).as_pil_image(); z = {(628, 515): ('kukaku-ikkatsu', 13, 1.3, 42), (774, 515): ('kukaku-bunkatsu', 111.6, 2.2, 48.6)}.get(im.size)
        if not z: continue
        a = np.asarray(im).astype(np.float32) / 2.55; a = np.where(a.sum(2, keepdims=True) < 7, 0, a)          # 白地のごく薄いむらだけを白に戻す
        kami(ImageCms.applyTransform(Image.fromarray((a * 2.55).round().astype(np.uint8), 'CMYK'), t), a, os.path.join(OUT, z[0] + '.png'), m, *z[1:])


def madori(m1, m2):
    """間取り図。位置は図面カードの左上から(mm)。印刷時の差し替えを画素数で見分けるので、同じ大きさの図は下端の白の行数を変えておく"""
    for n, (f, m, x, y, w) in enumerate((('ikkatsu-1f', m1, 1.6, 4.8, 33.4), ('ikkatsu-2f', m1, 36.8, 4.8, 33.4), ('ikkatsu-3f', m1, 71.6, 4.8, 20.5),
                                         ('bunkatsu-1f', m2, 7, 1.2, 39.6), ('bunkatsu-2f', m2, 52.4, 1.2, 39.6), ('bunkatsu-loft', m2, 7, 15.2, 39.6))):
        im = Image.open(os.path.join(MOTO, f + '.png')).convert('RGB'); c = Image.new('RGB', (im.width, im.height + 2 * n + 1), 'white'); c.paste(im, (0, 0))
        kami(c, cmyk.plan(c, 1000), os.path.join(OUT, f + '.png'), m, x, y, w)


if __name__ == '__main__':
    g = Image.open(sys.argv[1]).convert('RGB'); s = g.width / 928; f = lambda n: os.path.join(OUT, n)
    H = 77; top = 50; hero(g.crop((0, round(top * s), g.width, round((top + 928 * H / 218) * s))), H, 'hero.jpg')
    e1, e2 = (Image.open(os.path.join(MOTO, n)).convert('RGB') for n in ('ikkatsu-exterior.jpg', 'bunkatsu-exterior.jpg'))
    edge(michi(e1, 105, 67, 6.4), 105, 67, 0, f('ikkatsu-exterior.jpg'), 1., 1., 1., side='left')
    edge(e2, 105, 67, .45, f('bunkatsu-exterior.jpg'), 1., 1., 1.)
    ji([e1, e2], 40, f('ji.jpg'))
    a, b = sukashi(e1, 109, 37, .5, .55, .92, .72), sukashi(e2, 109, 37, .5, .42, .92, .72)          # 左＝一括、右＝分割の外観をそれぞれの下に透かす
    m = np.concatenate([a, b], 1); shiku(m, f('sk-land.png')); kukaku(sys.argv[2], m)
    m1, m2 = sukashi(e1, 93.4, 29, .5, .30, .9, .70), sukashi(e2, 93.4, 29, .5, .30, .9, .70); shiku(m1, f('sk-plan1.png')); shiku(m2, f('sk-plan2.png'), 2); madori(m1, m2)
    shiku(sukashi(e2, 218, 32, .5, .45, 1., .56, .3), f('sk-info.png'))
