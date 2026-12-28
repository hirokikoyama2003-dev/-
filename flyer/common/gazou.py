"""売地チラシ（岡本3丁目・新町3丁目）の写真と図面を印刷サイズに整える共通部品。
現況写真は切り抜きと明るさ・色調の調整だけを行い、景色の加筆・消去はしない。"""
import os, sys
import cv2
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cmyk
MM = 350 / 25.4
NAVY = np.array([19, 26, 34], np.float32) / 255
KAMI = '#f7f4ee'                                                   # 生成りの地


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


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def save(a, path):
    im = a if isinstance(a, Image.Image) else Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8))
    im.save(path, quality=94, subsampling=0); print(os.path.basename(path), im.size)


def edge(im, w, h, top, path, sat, gamma, gain, zoom=1., side='right'):
    """紙端まで届かせるCG。仕上がり w×h mm に絵の横幅を全部入れ、塗り足し4mmは端を折り返して足す。top＝上下のはみ出しのうち上を切る割合"""
    W, H, B = round(w * MM), round(h * MM), round(4 * MM); k = max(W / im.width, H / im.height) * zoom
    c = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (c.width - W if side == 'right' else 0), round((c.height - H) * top); c = tone(c.crop((x, y, x + W, y + H)), sat, gamma, gain)
    save(Image.fromarray(np.pad(np.asarray(c), ((0, 0), (0, B) if side == 'right' else (B, 0), (0, 0)), 'reflect')), path)


def ji(ims, h, path, dark=.80, blur=9.):
    """参考プランの暗い地 218×h mm：写真を大きくぼかして沈める（売却チラシと同じ手法）。ims＝左から並べる写真"""
    W, H = round(218 * MM / 4), round(h * MM / 4); n = len(ims)
    a = np.concatenate([np.asarray(im.convert('RGB').resize((W // n + (k < W % n), H), Image.LANCZOS)) for k, im in enumerate(ims)], 1).astype(np.float32) / 255
    a = cv2.GaussianBlur(a, (0, 0), blur * MM / 4)
    a = cv2.resize(a, (W * 4, H * 4), interpolation=cv2.INTER_CUBIC)
    y = (a @ np.array([.299, .587, .114], np.float32))[..., None]; a = y + (a - y) * .8
    a = NAVY * 1.08 * dark + a * (1 - dark) * 1.25
    a += cv2.GaussianBlur(np.random.default_rng(2).normal(0, 1, a.shape[:2]), (0, 0), .8)[..., None] * .008      # 階調の縞を防ぐ
    save(a, path)


def kami(rgb, ink, path):
    """白地の図を生成りの紙に置いた状態にする。画面用PNGと、下地の生成りと同じ配合の印刷用CMYK（.tif）を同じ形で作る。ink＝図そのもののインキ量(%)"""
    k = np.array([int(KAMI[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255
    a = np.asarray(rgb.convert('RGB')).astype(np.float32); Image.fromarray((a * k).round().astype(np.uint8)).save(path)
    c = 100 - (100 - ink) * (1 - np.array(cmyk.FILL[KAMI], np.float32) / 100)
    Image.fromarray(cmyk.u8(cmyk.limit(c)), 'CMYK').save(path[:-4] + '.tif', compression='tiff_deflate'); print(os.path.basename(path), rgb.size)
