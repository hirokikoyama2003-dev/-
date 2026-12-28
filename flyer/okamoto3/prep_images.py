#!/usr/bin/env python3
"""写真を印刷サイズに切り出し、紙面上部の一枚絵（写真が紺に溶け込む背景）を作る。
  python3 prep_images.py <現況写真4倍> <外観パース4倍> <リビングパース4倍>
現況写真は景色の加筆・消去をせず、切り抜き・明るさと色合いの調整・上下のぼかし込みだけを行う。"""
import os, sys
import cv2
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


def cut(im, box, mm, name, sat=1., gamma=1., gain=1., shade=0):
    w, h = (round(v / 25.4 * 350) for v in mm)
    c = im.crop(tuple(round(v) for v in box)); a = w / h
    assert abs(c.width / c.height - a) / a < .01, (name, c.width / c.height, a)
    c = tone(c.resize((w, h), Image.LANCZOS), sat, gamma, gain)
    if shade:                                                     # 下端を少し暗くして、写真の上の小さな文字を読みやすく
        a = np.asarray(c).astype(np.float32); k = smooth(np.arange(h) / h, .55, 1)[:, None, None]; c = Image.fromarray((a * (1 - k * shade)).round().astype(np.uint8))
    c.save(os.path.join(OUT, name), quality=93, subsampling=0); print(name, c.size)


NAVY = np.array([19, 26, 34], np.float32) / 255
MM = 350 / 25.4


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def guided(I, p, r, eps):
    f = lambda v: cv2.boxFilter(v, -1, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT)
    mi, mp = f(I), f(p); a = (f(I * p) - mi * mp) / (f(I * I) - mi * mi + eps); b = mp - a * mi
    return f(a) * I + f(b)


def clean_sky(a):
    """空に残ったJPEGのまだら・色むらだけをならす（輪郭と木々・建物はそのまま。描き足しはしない）"""
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB); L = lab[..., 0] / 100
    for c in (1, 2): lab[..., c] = guided(L, cv2.GaussianBlur(lab[..., c], (0, 0), 14), 40, 2e-3)
    s = guided(L, L, 14, 1.2e-3)
    dark = cv2.erode(cv2.GaussianBlur(L, (0, 0), 3), np.ones((17, 17)))             # 近くに暗い物（木・屋根）がある所は元のまま
    m = np.clip((dark - .38) / .14, 0, 1); m = cv2.GaussianBlur(m, (0, 0), 5)
    lab[..., 0] = (L + (s - L) * m) * 100
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), 0, 1)


def backdrop(im, name, fade, H):
    """紙面上部 218×H mm（塗り足し込み）。写真を全幅で上端から置き、上は夕方のように沈め（見出しの地）、下は fade(mm) で紺へ溶かす"""
    w, h = round(218 * MM), round(H * MM)
    im = im.convert('RGB').resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    a = clean_sky(np.asarray(im).astype(np.float32) / 255)
    cv = np.tile(NAVY, (h, w, 1)).astype(np.float32); n = min(h, a.shape[0]); cv[:n] = a[:n]
    y = (np.arange(h) / MM - 4)[:, None, None]; x = (np.arange(w) / MM - 4)[None, :, None]
    d = 1 - smooth(y, 38, 76)                                                       # 上ほど濃い
    d = d * (.80 + .20 * (1 - smooth(x, 95, 200)))
    cv = cv * (1 - d * .52) * (1 + d * np.array([-.16, -.02, .14], np.float32))        # 掛け算で沈めるので雲の表情が残る
    cv = cv + (NAVY * 1.25 - cv) * (.42 * (1 - smooth(y, -4, 34)))
    cv = cv + (NAVY - cv) * smooth(y, *fade)
    cv += cv2.GaussianBlur(np.random.default_rng(1).normal(0, 1, cv.shape[:2]), (0, 0), .8)[..., None] * .012   # 細かい粒子でなじませ、階調の縞も防ぐ
    Image.fromarray((np.clip(cv, 0, 1) * 255).round().astype(np.uint8)).save(os.path.join(OUT, name), quality=94, subsampling=0); print(name, (w, h))


if __name__ == '__main__':
    g, e, l = (Image.open(p).convert('RGB') for p in sys.argv[1:4])
    s = g.width / 1079
    backdrop(tone(g.crop(tuple(round(v * s) for v in (200, 0, 905, 460))), 1.12, .88, 1.03), 'top.jpg', (91, 114), 150)
    b = lambda k, x, y, w, r: (x * k, y * k, (x + w) * k, (y + w / r) * k)
    cut(e, b(e.width / 494, 0, 28, 494, 62 / 24), (62, 24), 'gaikan.jpg', 1.0, .78, 1.06, .5)
    cut(l, b(l.width / 497, 0, 90, 497, 62 / 17.6), (62, 17.6), 'living.jpg', .95, .68, 1.06, .5)
