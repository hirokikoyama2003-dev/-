#!/usr/bin/env python3
"""写真を印刷サイズに切り出し、紙面上部の一枚絵を作る。
  python3 prep_images.py <現況写真4倍> <外観パース4倍> <リビングパース4倍> <販売資料の区画図>
現況写真は景色の加筆・消去をせず、切り抜き・明るさと色合いの調整・上下のぼかし込みだけを行う。"""
import os, sys
import cv2
import numpy as np
from PIL import Image
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'img')


def tone(im, sat, gamma, gain=1., deep=.16):
    """深沢・新町のチラシと写真の調子をそろえる：鮮やかさを抑え、暗部を紺、明部を生成りに寄せる"""
    a = np.asarray(im).astype(np.float32) / 255
    y = (a @ np.array([.299, .587, .114], np.float32))[..., None]
    a = y + (a - y) * sat
    a = np.clip(a, 0, 1) ** gamma * gain
    navy, warm = np.array([22, 33, 44]) / 255, np.array([1.02, .992, .952])
    a = a + (navy - a) * deep * (1 - y) ** 2                       # 暗部
    a = a * (1 + (warm - 1) * np.clip(y * 1.3 - .2, 0, 1))        # 明部
    return Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8))


def cut(im, box, mm, name, sat=1., gamma=1., gain=1.):
    w, h = (round(v / 25.4 * 350) for v in mm)
    c = im.crop(tuple(round(v) for v in box)); a = w / h
    assert abs(c.width / c.height - a) / a < .01, (name, c.width / c.height, a)
    c = tone(c.resize((w, h), Image.LANCZOS), sat, gamma, gain)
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
    s = guided(L, L, 14, 1.2e-3)
    dark = cv2.erode(cv2.GaussianBlur(L, (0, 0), 3), np.ones((17, 17)))             # 近くに暗い物（木・屋根）がある所は元のまま
    m = np.clip((dark - .38) / .14, 0, 1); m = cv2.GaussianBlur(m, (0, 0), 5)
    lab[..., 0] = (L + (s - L) * m) * 100
    t = cv2.GaussianBlur(np.clip((L - .50) / .16, 0, 1), (0, 0), 2.5)                # 色は空だけをならす。木々は元の緑を残し、すき間の紫のにじみだけ抑える
    for c in (1, 2):
        o = cv2.GaussianBlur(lab[..., c], (0, 0), 5); o = np.minimum(o, 0) if c == 1 else np.maximum(o, 1.5)
        lab[..., c] = o * (1 - t) + guided(L, cv2.GaussianBlur(lab[..., c], (0, 0), 14), 40, 2e-3) * t
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), 0, 1)


def hero(im, H, name):
    """紙面上部 218×H mm（塗り足し込み）。現地の空と緑を全幅で大きく置く。空は上ほど深い紺に沈め、下端は価格帯の紺へ溶かす（明るさ・色調の調整だけ）"""
    w, h = round(218 * MM), round(H * MM)
    cv = clean_sky(np.asarray(im.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255)
    y = (np.arange(h) / MM - 4)[:, None, None]; x = (np.arange(w) / MM - 4)[None, :, None]
    Y = cv @ np.array([.299, .587, .114], np.float32); Y = Y[..., None]
    L = 1 - smooth(x, 88, 150)                                                       # 左は見出しと添え書きの地になるので、少し下まで沈める
    d = np.maximum((1 - smooth(y, 44, 72)) * (.86 + .14 * L), L * .80 * (1 - smooth(y, 66, 80)))
    cv = cv * (1 - d * .56) * (1 + d * np.array([-.15, -.03, .12], np.float32))         # 掛け算で沈めるので雲の表情が残る
    cv = cv + (NAVY * 1.2 - cv) * (.46 * (1 - smooth(y, -4, 34)))
    g = smooth(y, 46, 68) * smooth(Y, .55, .9); cv = cv * (1 + g * np.array([.03, -.005, -.07], np.float32))   # 地平線近くの明るい雲だけ、ほんのり暖かく
    cv = cv + (NAVY - cv) * smooth(y, 80, 94)
    cv += cv2.GaussianBlur(np.random.default_rng(1).normal(0, 1, cv.shape[:2]), (0, 0), .8)[..., None] * .010   # 階調の縞を防ぐ
    Image.fromarray((np.clip(cv, 0, 1) * 255).round().astype(np.uint8)).save(os.path.join(OUT, name), quality=94, subsampling=0); print(name, (w, h))


def kukaku(path):
    """販売資料の区画図をそのまま使う。Wordの改行マーク（編集記号）と画像左端の線だけを消す"""
    a = cv2.imread(path); assert a.shape[:2] == (638, 871), a.shape
    m = np.zeros(a.shape[:2], np.uint8)
    for x, y, w, h in ((808, 68, 18, 17), (439, 188, 15, 19), (684, 317, 20, 19), (757, 377, 25, 22), (455, 415, 14, 12), (766, 422, 20, 19)): m[y - 1:y + h + 1, x:x + w + 1] = 255
    g = a.astype(np.float32); ok = ((a.min(2) > 225) & (m == 0)).astype(np.float32)              # 地色（文字・線以外）の平均
    f = lambda v: cv2.GaussianBlur(v, (0, 0), 9)
    bg = f(g * ok[..., None]) / np.maximum(f(ok), 1e-4)[..., None]; a = np.where(m[..., None] > 0, bg, g).round().astype(np.uint8)
    a = a[12:614, 6:851]
    a = cv2.resize(a, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC); a = (255 - np.clip(255. - a - 3, 0, 255)).round().astype(np.uint8)   # 白地のごく薄いむらだけを白に戻す
    cv2.imwrite(os.path.join(OUT, 'kukaku.png'), a); print('kukaku.png', a.shape)


if __name__ == '__main__':
    g, e, l = (Image.open(p).convert('RGB') for p in sys.argv[1:4])
    s = g.width / 1079; k = e.width / 494
    H = 116.2; hero(tone(g.crop(tuple(round(v * s) for v in (200, 13, 905, 13 + 705 * H / 218))), 1.24, .86, 1.04, .05), H, 'hero.jpg')
    W, h = 108.7, 61                                                                 # CGは紙幅いっぱいに2枚（外側4mmは塗り足し）
    cut(e, (0, 0, e.width, e.width * h / W), (W, h), 'gaikan.jpg', 1.0, .80, 1.05)
    y = (l.height - l.width * h / W) * .35; cut(l, (0, y, l.width, y + l.width * h / W), (W, h), 'living.jpg', .95, .78, 1.05)
    kukaku(sys.argv[4])
