#!/usr/bin/env python3
"""写真を印刷サイズに切り出す。
  python3 prep_images.py <現況写真4倍> <現地（更地）4倍> <砧公園> <外観パース4倍> <リビングパース4倍>
写真は景色の加筆・消去をせず、切り抜きと明るさ・彩度の調整だけを行う。"""
import os, sys
import numpy as np
from PIL import Image
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'img')


def tone(im, sat, gamma, gain=1.):
    """深沢・新町のチラシと写真の調子をそろえる：鮮やかさを抑え、暗部を紺、明部を生成りに寄せる"""
    a = np.asarray(im).astype(np.float32) / 255
    y = (a @ np.array([.299, .587, .114], np.float32))[..., None]
    a = y + (a - y) * sat
    a = np.clip(a, 0, 1) ** gamma * gain
    navy, warm = np.array([22, 33, 44]) / 255, np.array([1.02, .992, .952])
    a = a + (navy - a) * .16 * (1 - y) ** 2                       # 暗部
    a = a * (1 + (warm - 1) * np.clip(y * 1.3 - .2, 0, 1))        # 明部
    return Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8))


def cut(im, box, mm, name, sat=1., gamma=1., gain=1.):
    w, h = (round(v / 25.4 * 350) for v in mm)
    c = im.crop(tuple(round(v) for v in box)); a = w / h
    assert abs(c.width / c.height - a) / a < .01, (name, c.width / c.height, a)
    c = tone(c.resize((w, h), Image.LANCZOS), sat, gamma, gain)
    c.save(os.path.join(OUT, name), quality=93, subsampling=0); print(name, c.size)


if __name__ == '__main__':
    g, o, k, e, l = (Image.open(p).convert('RGB') for p in sys.argv[1:6])
    b = lambda s, x, y, w, r: (x * s, y * s, (x + w) * s, (y + w / r) * s)
    cut(g, b(g.width / 1079, 50, 0, 916, 218 / 90), (218, 90), 'hero.jpg', .68, 1.0, 1.03)
    cut(o, b(o.width / 497, 0, 12, 497, 39.6 / 19), (39.6, 19), 'genchi.jpg', .62, .95)
    cut(k, b(1, 74, 80, 415, 39.6 / 19), (39.6, 19), 'kinuta.jpg', .8, 1.0)
    cut(e, b(e.width / 494, 0, 31, 494, 47 / 20.6), (47, 20.6), 'gaikan.jpg', .8, .82)
    cut(l, b(l.width / 497, 0, 42, 497, 47 / 20.6), (47, 20.6), 'living.jpg', .95, .8)
