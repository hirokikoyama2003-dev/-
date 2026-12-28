#!/usr/bin/env python3
"""写真を印刷サイズに切り出し、紙面上部の一枚絵を作る。
  python3 prep_images.py <現況写真4倍> <外観パース4倍> <リビングパース4倍> <販売資料の区画図>
現況写真は景色の加筆・消去をせず、切り抜き・明るさと色合いの調整・上下のぼかし込みだけを行う。"""
import os, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cmyk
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


def edge(im, w, h, top, name, sat, gamma, gain, zoom=1.):
    """右の紙端まで届かせるCG。仕上がり w×h mm に絵の横幅を全部入れ、塗り足し4mmは端を折り返して足す。top＝上下のはみ出しのうち上を切る割合"""
    W, H = round(w * 350 / 25.4), round(h * 350 / 25.4); k = max(W / im.width, H / im.height) * zoom
    c = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = c.width - W, round((c.height - H) * top); c = tone(c.crop((x, y, x + W, y + H)), sat, gamma, gain)
    a = np.pad(np.asarray(c), ((0, 0), (0, round(4 * 350 / 25.4)), (0, 0)), 'reflect')
    Image.fromarray(a).save(os.path.join(OUT, name), quality=93, subsampling=0); print(name, a.shape[1::-1])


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
    """紙面上部 218×H mm（塗り足し込み）。現地の空と緑を全幅で大きく置く。空は上ほど深い紺に沈め、下端は価格帯の紺へなじませる（明るさ・色調の調整だけ）"""
    w, h = round(218 * MM), round(H * MM)
    cv = clean_sky(np.asarray(im.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255)
    y = (np.arange(h) / MM - 4)[:, None, None]; x = (np.arange(w) / MM - 4)[None, :, None]
    Y = cv @ np.array([.299, .587, .114], np.float32); Y = Y[..., None]
    d = (1 - smooth(y, 42, 66)) * (.84 + .16 * (1 - smooth(x, 100, 190)))
    cv = cv * (1 - d * .56) * (1 + d * np.array([-.15, -.03, .12], np.float32))         # 掛け算で沈めるので雲の表情が残る
    cv = cv + (NAVY * 1.2 - cv) * (.46 * (1 - smooth(y, -4, 34)))
    g = smooth(y, 42, 60) * smooth(Y, .55, .9); cv = cv * (1 + g * np.array([.03, -.005, -.07], np.float32))   # 地平線近くの明るい雲だけ、ほんのり暖かく
    cv = cv + (NAVY - cv) * (.6 * smooth(y, H - 14, H - 3))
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
    dark(cv2.cvtColor(a, cv2.COLOR_BGR2RGB).astype(np.float32))


PANEL, ROAD, CREAM = '#21303e', ('#34424f', (54, 34, 22, 60)), '#f7f4ee'


def dark(a):
    """濃紺の面に置く区画図。線・文字・方位・樹木は資料のまま、敷地の外の紙色→濃紺、道路の薄灰→明るい紺、外の黒文字→生成りに置き換える。
    RGB版（kukaku.png）と、下地の濃紺と配合をそろえた印刷用CMYK版（kukaku.tif）を同じ形で作る"""
    h, w = a.shape[:2]
    def mask(pts):
        m = Image.new('L', (w * 4, h * 4)); ImageDraw.Draw(m).polygon([(x * 4, y * 4) for x, y in pts], fill=255)
        return np.asarray(m.resize((w, h), Image.BOX)).astype(np.float32)[..., None] / 255
    lot = [(1220, 223), (1676, 232), (1656, 1191), (372, 1191), (1152, 270)]
    inn, road = mask(lot), mask([(1025, 12), (1676, 12), (1676, 232), (1220, 223), (1152, 270), (372, 1191), (8, 1191)])
    near = cv2.dilate((inn[..., 0] > 0).astype(np.uint8), np.ones((13, 13)))[..., None]               # 敷地の外形線の外側にはみ出した分
    paper = 255 + (244 - 255) * road; ink = np.clip((paper * .955 - a.max(2, keepdims=True)) / (paper * .955 - 40), 0, 1) * (1 - near)
    warm = a * np.array([.975, .945, .875], np.float32)                                                # 敷地の白は、まぶしくないよう生成りに寄せる
    hx = lambda c: np.array([int(c[k:k + 2], 16) for k in (1, 3, 5)], np.float32)
    def comp(panel, rd, cream, inside):
        out = panel + (rd - panel) * road; out = out + (cream - out) * ink
        return out * (1 - inn) + inside * inn
    rgb = comp(hx(PANEL), hx(ROAD[0]), hx(CREAM), warm)
    f = lambda c: np.array(c, np.float32)
    c = comp(f(cmyk.FILL[PANEL]), f(ROAD[1]), f(cmyk.FILL[CREAM]), cmyk.zu(Image.fromarray(warm.round().astype(np.uint8))))
    Image.fromarray(rgb.round().astype(np.uint8)).save(os.path.join(OUT, 'kukaku.png'))
    Image.fromarray(cmyk.u8(cmyk.limit(c)), 'CMYK').save(os.path.join(OUT, 'kukaku.tif'), compression='tiff_deflate'); print('kukaku', (w, h))


if __name__ == '__main__':
    g, e, l = (Image.open(p).convert('RGB') for p in sys.argv[1:4])
    s = g.width / 1079; k = e.width / 494
    H = 90; hero(tone(g.crop(tuple(round(v * s) for v in (200, 40, 905, 40 + 705 * H / 218))), 1.24, .86, 1.04, .05), H, 'hero.jpg')
    edge(e, 86.4, 54, .5, 'gaikan.jpg', 1.0, .80, 1.05, 1.03)              # 3%だけ寄せて左端の電柱を外す
    edge(l, 71, 38.4, .4, 'living.jpg', .95, .78, 1.05)
    kukaku(sys.argv[4])
