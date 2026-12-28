#!/usr/bin/env python3
"""写真を印刷サイズに切り出す。
  python3 prep_images.py <現況写真4倍> <現地（更地）4倍> <砧公園> <外観パース4倍> <リビングパース4倍>
写真は景色の加筆・消去をせず、切り抜きと明るさ・彩度の調整だけを行う。"""
import os, sys
from PIL import Image, ImageEnhance
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'img')


def cut(im, box, mm, name, bright=1., color=1., contrast=1.):
    w, h = (round(v / 25.4 * 350) for v in mm)
    c = im.crop(tuple(round(v) for v in box)); a = w / h
    assert abs(c.width / c.height - a) / a < .01, (name, c.width / c.height, a)
    c = c.resize((w, h), Image.LANCZOS)
    for E, v in ((ImageEnhance.Brightness, bright), (ImageEnhance.Contrast, contrast), (ImageEnhance.Color, color)): c = E(c).enhance(v)
    c.save(os.path.join(OUT, name), quality=93, subsampling=0); print(name, c.size)


if __name__ == '__main__':
    g, o, k, e, l = (Image.open(p).convert('RGB') for p in sys.argv[1:6])
    b = lambda s, x, y, w, r: (x * s, y * s, (x + w) * s, (y + w / r) * s)
    cut(g, b(g.width / 1079, 50, 0, 916, 218 / 90), (218, 90), 'hero.jpg', 1.08, 1.04)
    cut(o, b(o.width / 497, 0, 12, 497, 39.6 / 19), (39.6, 19), 'genchi.jpg', 1.15)
    cut(k, b(1, 74, 80, 415, 39.6 / 19), (39.6, 19), 'kinuta.jpg', 1.05)
    cut(e, b(e.width / 495, 0, 27, 495, 47 / 20.6), (47, 20.6), 'gaikan.jpg', 1.03)
    cut(l, b(l.width / 497, 0, 42, 497, 47 / 20.6), (47, 20.6), 'living.jpg', 1.35)
