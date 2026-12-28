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
from gazou import MM, NAVY, edge, ji, kami, save, smooth, tone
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


def kukaku(pdf):
    """区画図は、入稿済みチラシに載っている図をインキ量のまま取り出して使う"""
    icc = ImageCms.getOpenProfile(cmyk.ICC); t = ImageCms.buildTransform(icc, ImageCms.createProfile('sRGB'), 'CMYK', 'RGB', renderingIntent=1, flags=0x2000)
    doc = pikepdf.open(pdf)
    for o in list(doc.pages[1].Resources.XObject.values()):
        im = pikepdf.PdfImage(o).as_pil_image(); name = {(628, 515): 'kukaku-ikkatsu', (774, 515): 'kukaku-bunkatsu'}.get(im.size)
        if not name: continue
        a = np.asarray(im).astype(np.float32) / 2.55; a = np.where(a.sum(2, keepdims=True) < 7, 0, a)          # 白地のごく薄いむらだけを白に戻す
        kami(ImageCms.applyTransform(Image.fromarray((a * 2.55).round().astype(np.uint8), 'CMYK'), t), a, os.path.join(OUT, name + '.png'))


def madori():
    """間取り図。印刷時の差し替えを画素数で見分けるので、同じ大きさの図は下端の白の行数を変えておく"""
    for n, f in enumerate(('ikkatsu-1f', 'ikkatsu-2f', 'ikkatsu-3f', 'bunkatsu-1f', 'bunkatsu-2f', 'bunkatsu-loft')):
        im = Image.open(os.path.join(MOTO, f + '.png')).convert('RGB'); c = Image.new('RGB', (im.width, im.height + 2 * n + 1), 'white'); c.paste(im, (0, 0))
        kami(c, cmyk.plan(c, 1000), os.path.join(OUT, f + '.png'))


if __name__ == '__main__':
    g = Image.open(sys.argv[1]).convert('RGB'); s = g.width / 928; f = lambda n: os.path.join(OUT, n)
    H = 77; top = 50; hero(g.crop((0, round(top * s), g.width, round((top + 928 * H / 218) * s))), H, 'hero.jpg')
    e1, e2 = (Image.open(os.path.join(MOTO, n)).convert('RGB') for n in ('ikkatsu-exterior.jpg', 'bunkatsu-exterior.jpg'))
    edge(e1, 105, 67, .64, f('ikkatsu-exterior.jpg'), 1., 1., 1., side='left')
    edge(e2, 105, 67, .45, f('bunkatsu-exterior.jpg'), 1., 1., 1.)
    ji([e1, e2], 40, f('ji.jpg'))
    kukaku(sys.argv[2]); madori()
