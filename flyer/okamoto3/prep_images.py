#!/usr/bin/env python3
"""写真を印刷サイズに切り出し、紙面上部の一枚絵を作る。
  python3 prep_images.py <現況写真4倍> <外観パース4倍> <リビングパース4倍> <販売資料の区画図>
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
    for c in (1, 2): lab[..., c] = guided(L, cv2.GaussianBlur(lab[..., c], (0, 0), 14), 40, 2e-3)
    s = guided(L, L, 14, 1.2e-3)
    dark = cv2.erode(cv2.GaussianBlur(L, (0, 0), 3), np.ones((17, 17)))             # 近くに暗い物（木・屋根）がある所は元のまま
    m = np.clip((dark - .38) / .14, 0, 1); m = cv2.GaussianBlur(m, (0, 0), 5)
    lab[..., 0] = (L + (s - L) * m) * 100
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), 0, 1)


def hero(im, y0, fade, H, name):
    """紙面上部 218×H mm（塗り足し込み）。外観パースを全幅で置く。写真の上端は y0 mm、その上は空を延ばして紺へ、下端は fade mm の範囲で紺へ溶かす"""
    w, h, p = round(218 * MM), round(H * MM), round((y0 + 4) * MM)
    a = np.asarray(im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)).astype(np.float32) / 255
    cv = np.concatenate([np.flipud(a[:p]), a])[:h].copy()
    soft = cv2.GaussianBlur(cv, (0, 0), 70); y = (np.arange(h) / MM - 4)[:, None, None]
    k = smooth(y, y0 - 1, y0 + 9); cv = soft * (1 - k) + cv * k                      # 延ばした空は形の残らないぼかしにする
    cv = cv + (NAVY - cv) * (.80 * (1 - smooth(y, -2, y0 + 17)))                     # 見出しの地
    cv = cv + (NAVY - cv) * smooth(y, *fade)
    cv += cv2.GaussianBlur(np.random.default_rng(1).normal(0, 1, cv.shape[:2]), (0, 0), .8)[..., None] * .008   # 階調の縞を防ぐ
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
    hero(tone(e.crop((round(18 * k), 0, e.width, e.height)), 1.0, .84, 1.05), 31 - 40 * 218 / 476, (110, 116.6), 120, 'hero.jpg')
    cut(l, (0, 0, l.width, l.height), (32 * l.width / l.height, 32), 'living.jpg', .95, .78, 1.05)
    w = 65.4                                                                         # 空と緑（塗り足し込みの幅）。空の色むらをならしてから切り出す
    c = tone(g.crop(tuple(round(v * s) for v in (200, 48, 905, 48 + 705 * 32 / w))), 1.08, .9, 1.02).resize((round(w * MM), round(32 * MM)), Image.LANCZOS)
    Image.fromarray((clean_sky(np.asarray(c).astype(np.float32) / 255) * 255).round().astype(np.uint8)).save(os.path.join(OUT, 'genkyo.jpg'), quality=94, subsampling=0); print('genkyo.jpg', c.size)
    kukaku(sys.argv[4])
