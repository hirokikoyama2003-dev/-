"""売地チラシ（岡本3丁目・新町3丁目）の写真と図面を印刷サイズに整える共通部品。
現況写真は切り抜きと明るさ・色調の調整だけを行い、景色の加筆・消去はしない。"""
import os, sys
import cv2
import numpy as np
from PIL import Image, ImageCms
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cmyk
MM = 350 / 25.4
NAVY = np.array([19, 26, 34], np.float32) / 255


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


# 透かし：明るい面に建物のCGを淡い金茶で敷く（売却チラシの「高める」と同じ手法）。SHITA＝下地、KAGE＝透かしの一番濃い所（どちらもCMYK%）
SHITA, KAGE = np.array([5, 7, 15, 0], np.float32), np.array([21, 28, 44, 6], np.float32)
PPI = 250


def gin(m, ink=None):
    """透かしの濃さ m(0〜1) → インキ量(%)。ink＝上に刷る図のインキ量"""
    c = SHITA + (KAGE - SHITA) * m[..., None]
    return c if ink is None else 100 - (100 - ink) * (1 - c / 100)


def dump(c, path):
    """画面用PNGと、同じ画素数の印刷用CMYK（.tif）を並べて書き出す。印刷時は nyuko.py が .tif に差し替える"""
    q = Image.fromarray(cmyk.u8(cmyk.limit(c)), 'CMYK'); q.save(path[:-4] + '.tif', compression='tiff_deflate')
    ImageCms.applyTransform(q, cmyk._back).save(path); print(os.path.basename(path), q.size)


def sukashi(im, w, h, cx, cy, zoom, power, blur=.2):
    """写真から w×h mm の透かしの濃さを作る。cx,cy＝切り出しの中心(0〜1)、zoom＝写真の横幅のうち使う割合、power＝濃さ、blur＝ぼかしmm"""
    W, H = round(w / 25.4 * PPI), round(h / 25.4 * PPI); cw = im.width * zoom; ch = cw * h / w; assert ch <= im.height, (cw, ch, im.size)
    x, y = min(max(cx * im.width - cw / 2, 0), im.width - cw), min(max(cy * im.height - ch / 2, 0), im.height - ch)
    a = np.asarray(im.convert('L').resize((W, H), Image.LANCZOS, box=(x, y, x + cw, y + ch))).astype(np.float32) / 255
    lo, hi = np.percentile(a, [2, 97]); a = np.clip((a - lo) / (hi - lo), 0, 1) ** .62                     # 夜景のCGでも明暗が出るように広げる
    return cv2.GaussianBlur((1 - a) * power, (0, 0), blur / 25.4 * PPI)


def shiku(m, path, rows=0):
    """透かしの面を書き出す。ごく弱い粒子で階調の縞を防ぐ。rows＝同じ大きさの面を画素数で見分けるために足す行数（貼る寸法は変わらない）"""
    if rows: m = cv2.resize(m, (m.shape[1], m.shape[0] + rows), interpolation=cv2.INTER_LINEAR)
    dump(gin(np.clip(m + np.random.default_rng(4).normal(0, .012, m.shape).astype(np.float32), 0, 1)), path)


def kami(rgb, ink, path, m, x, y, w):
    """白地の図を透かしの面に刷った状態にする。図の外側の紙だけに透かしを通し、図の中は無地の下地にして見やすく保つ。
    m＝敷く面の濃さ、x,y,w＝その面の左上から図までの位置と図の幅(mm。flyer.html と同じ値)、ink＝図そのもののインキ量(%)"""
    a = np.asarray(rgb.convert('RGB')); H, W = a.shape[:2]
    s = (a.min(2) >= 247).astype(np.uint8); s = cv2.copyMakeBorder(s, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1); f = np.zeros((H + 4, W + 4), np.uint8)
    cv2.floodFill(s, f, (0, 0), 2); k = W / w
    out = np.clip((cv2.GaussianBlur((s == 2).astype(np.float32), (0, 0), .2 * k) - .5) * 5 + .55, 0, 1)[1:-1, 1:-1]          # 境目のギザギザをならす
    X = ((np.arange(W) + .5) / k + x) / 25.4 * PPI - .5; Y = ((np.arange(H) + .5) / k + y) / 25.4 * PPI - .5
    g = cv2.remap(m, np.repeat(X[None], H, 0).astype(np.float32), np.repeat(Y[:, None], W, 1).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    dump(gin(g * out, ink), path)
