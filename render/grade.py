#!/usr/bin/env python3
"""現地写真のテイストだけを変える加工（AI・API・ネットワーク不使用。numpy と Pillow のみ）。

建物・外構・周辺の形は動かさず、次の処理だけを行う。
  空の差し替え（色で判定した空の部分だけ）／全体の光の色と明るさ／窓・ガレージ・照明の点灯／
  路面の照り返し／光のにじみ・周辺減光・シャープネス
  CGパースの構図：写真から解いたカメラで縦線を垂直に直し、16:9 に切り出す（frame。--keep-frame で元の構図）／
  細かなざらつきをならす／仮置きの物を周りの画素で埋める（remove）／他人の車のナンバーをぼかす（privacy）
窓や照明の位置は presets.json の photos.<写真>.grade に、写真の幅・高さに対する比率（0〜1）で登録する。
--with foliage,car を付けると、既存の木に葉を付け、ガレージをCGで描き直して高級車を置く（staging.py。注記にその旨が入る）。

  python3 render/grade.py --photos 写真のフォルダ --image 1727 --light twilight
  python3 render/grade.py --photos 写真のフォルダ --light all          （登録済みの全写真×全テイスト）
  python3 render/grade.py --photos 写真のフォルダ --light all --with foliage,car --ref   （--ref は compare 用の元写真）
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cg_prompt import add_caption, notice  # noqa: E402

# テイストごとの空と色調。色は sRGB の 0〜255。
LOOKS = {
    "twilight": {
        "sky": [(0.00, (50, 64, 126)), (0.32, (92, 100, 166)), (0.58, (170, 132, 174)),
                (0.82, (236, 168, 150)), (1.00, (252, 202, 142))],
        "cloud_top": (122, 104, 152), "cloud_low": (255, 178, 136), "cloud_cover": 0.50,
        "exposure": 0.80, "tint": (0.95, 0.95, 1.02), "sat": 1.0, "flatten": 0.55,
        "glow": 1.0, "win": 1.6, "garage_gain": 5.0, "garage_fill": 0.24, "lamp": 1.0, "wet": 0.55, "bloom": 0.6,
        "vignette": 0.30, "ambient": (0.012, 0.014, 0.026), "levels": (0.05, 0.86, 0.30), "even_pct": 15,
    },
    "daylight": {
        "sky": [(0.00, (66, 140, 214)), (0.45, (104, 170, 230)), (0.80, (158, 202, 240)),
                (1.00, (206, 226, 244))],
        "cloud_top": (255, 255, 255), "cloud_low": (236, 241, 248), "cloud_cover": 0.40,
        "cloud_base": 4, "cloud_stretch": 2.2, "cloud_soft": 0.22, "cloud_lit": -0.06, "cloud_core": 0.04,
        "exposure": 1.08, "tint": (1.02, 1.00, 0.98), "sat": 1.0, "flatten": 0.62,
        "levels": (0.02, 0.96, 0.12), "even_pct": 55,
        "glow": 0.22, "win": 0.9, "garage_gain": 2.2, "garage_fill": 0.05, "lamp": 0.15, "wet": 0.0, "bloom": 0.25,
        "vignette": 0.16,
        "ambient": (0.0, 0.0, 0.0),
    },
    "cinematic": {
        "sky": [(0.00, (62, 122, 134)), (0.50, (112, 164, 170)), (0.85, (168, 200, 200)),
                (1.00, (206, 220, 214))],
        "cloud_top": (226, 236, 236), "cloud_low": (236, 240, 234), "cloud_cover": 0.42,
        "cloud_base": 3, "cloud_stretch": 4.5, "cloud_soft": 0.22, "cloud_lit": 0.0, "cloud_core": 0.10,
        "exposure": 0.86, "tint": (0.95, 1.00, 1.03), "sat": 0.72, "flatten": 0.60,
        "levels": (0.04, 0.93, 0.22), "even_pct": 30,
        "glow": 0.55, "win": 1.2, "garage_gain": 3.2, "garage_fill": 0.09, "lamp": 0.45, "wet": 0.30, "bloom": 0.40,
        "vignette": 0.30,
        "ambient": (0.0, 0.004, 0.006), "teal_orange": 0.35, "contrast": 1.18,
    },
}
WARM = np.array([1.00, 0.70, 0.38], np.float32)    # 2700K 前後の電球色（線形）
SPOT = np.array([1.00, 0.70, 0.40], np.float32)


# ---------- 基本処理 ----------

def lin(a):
    return np.power(np.clip(a, 0, 1), 2.2)


def srgb(a):
    return np.power(np.clip(a, 0, 1), 1 / 2.2)


def _box(a, r, axis):
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def blur(a, sigma):
    """ガウスぼかしの近似（縮小→箱型ぼかし3回→拡大）。a は (H,W) か (H,W,C)。"""
    if sigma < 0.6:
        return a
    h, w = a.shape[:2]
    f = max(1, int(sigma // 6))
    chans = [a] if a.ndim == 2 else [a[..., i] for i in range(a.shape[2])]
    out = []
    for ch in chans:
        small = ch
        if f > 1:
            small = np.asarray(Image.fromarray(ch, "F").resize((max(1, w // f), max(1, h // f)), Image.BOX))
        r = max(1, int(round(sigma / f - 0.5)))
        for _ in range(3):
            small = _box(_box(small, r, 0), r, 1)
        if f > 1:
            small = np.asarray(Image.fromarray(small, "F").resize((w, h), Image.BILINEAR))
        out.append(small)
    return out[0] if a.ndim == 2 else np.stack(out, -1)


def vblur(a, r):
    for _ in range(3):
        a = _box(a, max(1, int(r)), 0)
    return a


def _vrank(a, k, fn):
    r = k // 2
    p = np.pad(a, ((r, r), (0, 0)), mode="edge")
    out = p[0:a.shape[0]].copy()
    for i in range(1, k):
        fn(out, p[i:i + a.shape[0]], out=out)
    return out


def deshadow(rgb, mask, k):
    """電線などの細い影の線を消す。縦方向の「閉じ処理」なので、斜め・水平の細い暗線は消え、
    縦の建築の線（リブの端・サッシ）は残る。mask の範囲だけ。小さな凹凸（質感）は残す。"""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
    closed = _vrank(_vrank(lum, k, np.maximum), k, np.minimum)
    ratio = blur(closed, 3.0) / blur(lum, 3.0)
    ratio = 1 + (ratio - 1) * smooth(1.03, 1.10, ratio)  # 質感による小さな差は無視する
    core = closed / lum
    core = blur((1 + (core - 1) * smooth(1.08, 1.20, core)).astype(np.float32), 0.8)
    ratio = np.clip(np.maximum(ratio, core), 1, 2.5)
    return rgb * (1 + (ratio[..., None] - 1) * mask[..., None])


def road_flatten(L, mask, w):
    """路面・土間に落ちた日なたと日かげの差（電柱・電線・建物の影）をならす。白線は残す。
    近くの日なたの明るさを基準に、暗い所だけを持ち上げる。"""
    h = L.shape[0]
    lum = L @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.002
    f = 4
    small = Image.fromarray(lum, "F").resize((w // f, h // f), Image.BOX)
    k = max(3, int(w * 0.02 / f) | 1)
    opened = small.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))  # 白線など細い明部を除く
    tiny = opened.resize((w // 16, h // 16), Image.BOX)
    big = max(3, int(w * 0.20 / 16) | 1)
    ref = np.asarray(tiny.filter(ImageFilter.MaxFilter(big)), np.float32)
    ref = blur(ref, big / 2)
    ref = np.asarray(Image.fromarray(ref, "F").resize((w, h), Image.BILINEAR))
    lb = np.asarray(opened.resize((w, h), Image.BILINEAR))
    lb = blur(lb, w * 0.002)
    corr = np.clip(ref / (lb + 1e-4), 1.0, 5.0)
    return L * (1 + (corr[..., None] - 1) * mask[..., None])


def ground_even(L, mask, w, pct=50):
    """路面・土間の日なたと日かげ（撮影者や建物の影も）を、その範囲の明るさの pct パーセンタイルにそろえる。
    夕景は低め（日なたを日かげ側へ下げる）、青空は中間。白線のような細い明部は残す。
    大きく持ち上げる所は、ノイズと色むらが出ないよう、なめらかにして路面の平均の色に寄せる。"""
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = L @ wts + 1e-4
    m_big = blur(lum, w * 0.02)
    lb = blur(np.minimum(lum, m_big * 1.4), w * 0.0015)  # 白線など、周りより明るい所は基準にしない
    m3 = mask > 0.5
    if not m3.any():
        return L
    lvl = float(np.percentile(lb[m3], pct))
    corr = np.clip(lvl / (lb + 1e-4), 0.05, 20.0)
    near = m3 & (np.abs(lb / lvl - 1) < 0.25)  # 基準の明るさに近い所の色（日かげの青みを持ち込まない）
    src = near if near.sum() > 100 else m3
    col = np.array([np.median(L[..., c][src]) for c in range(3)], np.float32)
    col = col / (col @ wts + 1e-6)  # 路面の平均の色（明るさ1）
    deep = smooth(1.8, 3.5, corr)[..., None]
    lum_s = blur(lum, max(1.0, w / 900))
    mid = L * corr[..., None]
    tint = smooth(1.15, 1.8, corr)[..., None] * 0.85  # 持ち上げた日かげの青みを、路面の色に寄せる
    mid = mid * (1 - tint) + col * (mid @ wts)[..., None] * tint
    res = mid * (1 - deep) + col * (lum_s * corr)[..., None] * deep
    # ほとんど黒くつぶれた影（撮影者の影など）は、同じ路面の日なたの質感で埋める
    black = smooth(3.0, 6.0, corr) * m3
    if black.max() > 0.5:
        h = L.shape[0]
        tex = np.clip(lum / (blur(lum, w * 0.006) + 1e-4), 0.4, 2.0)
        dark_rows = ((corr > 1.5) & m3).sum(1) / np.maximum(m3.sum(1), 1)  # 影がかかっていない行を手本に
        inside = m3.mean(1) > 0.6
        rowmed = np.array([np.median(r[m]) if m.any() else 0 for r, m in zip(lum, m3)], np.float32)
        ref = float(np.median(rowmed[inside & (dark_rows < 0.01)])) if (inside & (dark_rows < 0.01)).any() else 1.0
        flatrow = np.abs(blur(rowmed[:, None], 2.0)[:, 0] / (ref + 1e-6) - 1) < 0.12  # 白線のある行は除く
        good = inside & (dark_rows < 0.01) & flatrow
        good = np.convolve(good.astype(np.float32), np.ones(9) / 9, "same") > 0.99  # 白線の縁も避ける
        runs, start = [], None
        for y, g in enumerate(np.append(good, False)):
            if g and start is None:
                start = y
            if not g and start is not None:
                runs.append((start, y - 1)); start = None
        runs = [r for r in runs if r[1] - r[0] > h * 0.02]
        if runs:
            y0, y1 = max(runs, key=lambda r: r[1])  # いちばん手前（下）の、影のない帯
            y0 = max(y0, y1 - int(h * 0.08))
            band = tex[y0:y1 + 1]
            n = band.shape[0]
            idx = np.arange(h) % (2 * n)
            idx = np.where(idx < n, idx, 2 * n - 1 - idx)  # 折り返して並べ、継ぎ目を目立たせない
            fill = band[idx]
            synth = col * (lvl * fill)[..., None]
            b = np.clip(blur(black.astype(np.float32), w * 0.004) * 3.0, 0, 1)[..., None] * m3[..., None]  # 影の縁（半影）まで覆う
            res = res * (1 - b) + synth * b
    return L * (1 - mask[..., None]) + res * mask[..., None]


def guided(p, r, eps):
    """縁を残してならす（自己ガイドのガイデッドフィルタ）。p は (H,W)。"""
    def bx(a):
        return _box(_box(a, r, 0), r, 1)
    m = bx(p)
    v = bx(p * p) - m * m
    a = v / (v + eps)
    return bx(a) * p + bx(m - a * m)


def clean(rgb, cfg):
    """仮置きの物（コーン・ホースなど）をとなりの画素で埋め、他人の車のナンバーとエンブレムをぼかす。
    remove の from：up / down / left / right はその側の折り返し、[dx, dy] はずらした所から写す。"""
    h, w = rgb.shape[:2]
    for item in cfg.get("remove", []):
        poly = item["poly"]
        x0, x1 = int(min(q[0] for q in poly) * w) - 3, int(max(q[0] for q in poly) * w) + 4
        y0, y1 = int(min(q[1] for q in poly) * h) - 3, int(max(q[1] for q in poly) * h) + 4
        ys, xs = np.mgrid[y0:y1, x0:x1]
        side = item.get("from", "up")
        if isinstance(side, list):  # 縁の向きに沿ってずらした所から写す
            xs, ys = xs + int(round(side[0] * w)), ys + int(round(side[1] * h))
        elif side == "up":
            ys = 2 * y0 - 1 - ys
        elif side == "down":
            ys = 2 * y1 - 1 - ys
        elif side == "left":
            xs = 2 * x0 - 1 - xs
        else:
            xs = 2 * x1 - 1 - xs
        fill = rgb[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)]
        m = poly_mask((h, w), [poly], w * 0.0012)[y0:y1, x0:x1, None]
        rgb[y0:y1, x0:x1] = rgb[y0:y1, x0:x1] * (1 - m) + fill * m
    for poly in cfg.get("privacy", []):
        m = poly_mask((h, w), [poly], w * 0.002)[..., None]
        rgb = rgb * (1 - m) + blur(rgb, w * 0.005) * m
    return rgb


def sample(img, xs, ys):
    """双線形の読み出し（xs, ys は画素の座標。範囲外は端の色）。"""
    h, w = img.shape[:2]
    xs = np.clip(xs, 0, w - 1.001)
    ys = np.clip(ys, 0, h - 1.001)
    x0, y0 = xs.astype(int), ys.astype(int)
    fx, fy = (xs - x0)[..., None].astype(np.float32), (ys - y0)[..., None].astype(np.float32)
    top = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    bot = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return (top * (1 - fy) + bot * fy).astype(np.float32)


def reframe_map(w, h, cfg):
    """縦線を垂直にし（あおりの補正。シフトレンズと同じ）、16:9 に切り出す写像。
    戻り値：出力の (幅, 高さ) と、出力の各画素が元の写真のどこを読むか（xs, ys）。"""
    fr = cfg.get("frame", {})
    f = np.hypot(w, h) * fr.get("f35", 14) / 43.27
    pitch = fr.get("pitch")
    if pitch is None and cfg.get("stage", {}).get("camera"):
        import staging
        cam, _ = staging.solve_camera(w, h, cfg["stage"]["camera"])
        f, fwd = cam.f, cam.R[2]
        pitch = np.degrees(np.arcsin(-fwd[1]))
    pitch = np.radians(pitch or 0.0)
    roll = np.radians(fr.get("roll", 0.0))
    cp, sp = np.cos(pitch), np.sin(pitch)
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])   # 水平のカメラ → 元のカメラ
    cr, sr = np.cos(roll), np.sin(roll)
    Rx = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]]) @ Rx
    q = Rx.T @ np.array([0, 0, 1.0])
    cx2, cy2 = w / 2 - f * q[0] / q[2], h / 2 - f * q[1] / q[2]   # 元の画面の中心が、補正後も中心に来るように
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]])
    K2i = np.linalg.inv(np.array([[f, 0, cx2], [0, f, cy2], [0, 0, 1]]))
    Hm = K @ Rx @ K2i
    W, H = w, int(round(w * 9 / 16))
    zoom = fr.get("zoom", 1.0)

    def grid(z, step=1):
        cw = w / z
        ch = cw * 9 / 16
        left = (w - cw) * fr.get("x", 0.5)
        top = (h - ch) * fr.get("y", 0.3)
        u, v = np.meshgrid(np.arange(0, W, step) + 0.5, np.arange(0, H, step) + 0.5)
        P = np.stack([left + u / W * cw, top + v / H * ch, np.ones_like(u)], -1) @ Hm.T
        return P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]

    for _ in range(40):  # 補正で欠けた隅が入らないところまで寄る
        xs, ys = grid(zoom, 16)
        if (xs >= 0).all() and (xs <= w - 1).all() and (ys >= 0).all() and (ys <= h - 1).all():
            break
        zoom *= 1.01
    xs, ys = grid(zoom)
    return (W, H), xs.astype(np.float32), ys.astype(np.float32)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def poly_mask(shape, polys, feather):
    h, w = shape
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon([(x * w, y * h) for x, y in p], fill=255)
    a = np.asarray(m, np.float32) / 255
    return blur(a, feather) if feather else a


def fbm(h, w, seed, base=6, octaves=5, stretch=3.0):
    """横に伸びた雲用のフラクタルノイズ（0〜1）。"""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gh = base * 2 ** o
        gw = int(gh * w / h / stretch) + 3
        g = rng.random((gh + 2, gw)).astype(np.float32)
        acc += amp * np.asarray(Image.fromarray(g, "F").resize((w, h), Image.BICUBIC))
        tot += amp
        amp *= 0.5
    acc /= tot
    return (acc - acc.min()) / (acc.max() - acc.min() + 1e-6)


# ---------- 各工程 ----------

def sky_alpha(rgb, sky_max):
    """色から空らしさ（0〜1）を出す。電線・木の枝・建物は空にならない。"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = rgb.shape[0]
    a = smooth(0.10, 0.26, b - r) * smooth(0.30, 0.50, b) * smooth(-0.02, 0.06, b - g)
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    return a * (1 - smooth(sky_max - 0.04, sky_max, y))


def make_sky(h, w, look, horizon, seed):
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None] / max(horizon, 0.05)
    y = np.clip(y, 0, 1)
    stops = look["sky"]
    col = np.zeros((h, 1, 3), np.float32)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        k = np.clip((y - t0) / (t1 - t0), 0, 1)[..., None]
        seg = (y >= t0)[..., None] & (y <= t1)[..., None]
        val = np.array(c0, np.float32) / 255 * (1 - k) + np.array(c1, np.float32) / 255 * k
        col = np.where(seg, val, col)
    sky = lin(np.broadcast_to(col, (h, w, 3)).copy())
    hs, ws = h // 4, w // 4
    n = fbm(hs, ws, seed, base=look.get("cloud_base", 3), octaves=6, stretch=look.get("cloud_stretch", 3.2))
    c = 1 - look["cloud_cover"]
    d = smooth(c, c + look.get("cloud_soft", 0.16), n)
    sh = max(2, hs // 60)
    under = np.clip(d - np.vstack([d[sh:], np.repeat(d[-1:], sh, 0)]), 0, 1)  # 雲の下側の縁
    rs = lambda a: np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w, h), Image.BICUBIC))
    d, under, n = rs(d), rs(under), rs(n)
    dens = np.clip(d, 0, 1) * smooth(0.0, 0.18, y) * 0.92
    ccol = (np.array(look["cloud_top"], np.float32) / 255 * (1 - y[..., None])
            + np.array(look["cloud_low"], np.float32) / 255 * y[..., None])
    inner = np.clip((n - c) * 2.5, 0, 1)[..., None]
    lit = np.clip(under * 3.0, 0, 1)[..., None]
    cl = look.get("cloud_lit", 0.35)  # 正：下側の縁が夕日で明るい／負：下側が灰色の積雲
    cloud = ccol * (1.0 - look.get("cloud_core", 0.18) * inner) * (1 + min(0.0, cl) * lit) \
        + max(0.0, cl) * lit * (np.array(look["cloud_low"], np.float32) / 255)
    cloud = lin(np.clip(cloud, 0, 1))
    return sky * (1 - dens[..., None]) + cloud * dens[..., None]


def point_light(h, w, x, y, rad, power, color, squash=1.0):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d2 = ((xx - x * w) / (rad * w)) ** 2 + ((yy - y * h) / (rad * w * squash)) ** 2
    return np.exp(-d2)[..., None] * power * color


def grade(img, cfg, look, seed=7, stage=(), frame=True):
    rgb = clean(np.asarray(img, np.float32) / 255, cfg)
    h, w = rgb.shape[:2]
    if frame:  # CGの仕上げ：写真の細かなざらつき・汚れをならす（縁と素材の凹凸は残す）
        r, k = max(1, int(w / 1200)), cfg.get("smooth", 0.65)
        g = np.stack([guided(rgb[..., c], r, 0.0012) for c in range(3)], -1)
        rgb = np.clip(rgb * (1 - k) + g * k, 0, 1)
    if cfg.get("deshadow"):
        k = max(3, int(w / 220) | 1)
        rgb = np.clip(deshadow(rgb, poly_mask((h, w), cfg["deshadow"], w * 0.002), k), 0, 1)
    L0 = lin(rgb)
    lum = (L0 @ np.array([0.2126, 0.7152, 0.0722], np.float32))
    illum = blur(lum, w * 0.02) + 0.02

    # 1) 日なた・日かげの差を弱めてから、テイストの露出と色に寄せる
    flat = L0 / illum[..., None] ** look["flatten"] * float(np.mean(illum)) ** look["flatten"]
    if cfg.get("road") and cfg.get("road_flatten", True):
        flat = road_flatten(flat, poly_mask((h, w), [cfg["road"]], w * 0.006), w)
    for poly in cfg.get("even", []):
        flat = ground_even(flat, poly_mask((h, w), [poly], w * 0.004), w, look.get("even_pct", 50))
    if cfg.get("road"):  # 路面の白線・日なたの照り返しが光りすぎないよう抑える
        rmask = poly_mask((h, w), [cfg["road"]], w * 0.004)
        fl = flat @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        t = float(np.median(fl[rmask > 0.5])) * 2.4 if (rmask > 0.5).any() else 1.0
        over = np.clip(fl - t, 0, None)
        k = (t + over * 0.5) / np.maximum(fl, 1e-6)
        k = np.where(fl > t, k, 1.0)
        flat = flat * (1 + (k[..., None] - 1) * rmask[..., None])
    base = flat * look["exposure"] * np.array(look["tint"], np.float32)
    bl = base @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    base = bl[..., None] + (base - bl[..., None]) * look["sat"] + np.array(look["ambient"], np.float32)
    albedo = np.clip(flat * 1.4, 0, 1)

    # 2) 空を差し替える（色で判定した部分だけ）
    sa = sky_alpha(rgb, cfg.get("sky_max", 0.65))[..., None]
    sky = make_sky(h, w, look, cfg.get("horizon", 0.6), seed)
    out = base * (1 - sa) + sky * sa

    # 3) 照明：窓の発光、ガレージ内、照明器具
    emit = np.zeros_like(out)
    if cfg.get("windows"):
        wm = poly_mask((h, w), cfg["windows"], w * 0.0008)[..., None]
        ref = lum[wm[..., 0] > 0.5]
        lo, hi = (np.percentile(ref, 5), np.percentile(ref, 98)) if ref.size else (0, 1)
        tex = 0.65 + 0.6 * np.clip((lum - lo) / (hi - lo + 1e-6), 0, 1)[..., None]
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        win = WARM * look["win"] * tex * (0.8 + 0.35 * smooth(0.15, 0.5, yy)) * look["glow"]
        k = min(1.0, look["glow"] * 1.2)
        out = out * (1 - wm * k) + win * wm * k
        spill = blur(win * wm, w * 0.006)  # 見込み・リブの側面に光が回る
        out += albedo * spill * 1.6 * (1 - wm)
        emit += win * wm
    if cfg.get("garage"):
        gm = poly_mask((h, w), [cfg["garage"]], w * 0.003)[..., None]
        ys, ye = min(p[1] for p in cfg["garage"]), max(p[1] for p in cfg["garage"])
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        field = 0.45 + 0.55 * (1 - smooth(ys, ye, yy))
        sm = blur(L0, max(1.0, w / 1600))  # 持ち上げるとノイズが出るので少しならす
        ref = sm[gm[..., 0] > 0.9].mean(1)
        white = np.percentile(ref, 92) if ref.size else 1.0
        lifted = np.clip(sm / (white + 1e-5), 0, 1.6)  # 白い壁がおよそ 1
        ll = lifted @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        lifted = 0.22 + 0.78 * (0.75 * ll[..., None] + 0.25 * lifted) ** 0.6  # 色は照明の色に寄せ、暗い奥を開く
        light = look["garage_fill"] * field
        xs = [q[0] for q in cfg["garage"]]
        for x, y, rad, power, *rest in cfg.get("lamps", []):
            if min(xs) < x < max(xs) and ys < y < ye:  # 天井の照明による壁・床の光だまり
                light = light + point_light(h, w, x, y, rad, power * look["lamp"], 1.0, rest[0])[..., :1]
        inside = lifted * 0.8 * light * SPOT
        k = min(1.0, look["garage_gain"] / 5)
        out = out * (1 - gm * k) + inside * gm * k
        emit += inside * gm * 0.35
    # 演出：ガレージの中を、写真から解いた寸法のCG（壁・床・天井の照明）で描き直し、車を置く
    st = cfg.get("stage", {})
    cg_garage = "car" in stage and bool(st.get("cars"))
    if cg_garage:
        import staging
        cam, _ = staging.solve_camera(w, h, st["camera"])
        env = staging.measure_env(out, sa[..., 0], cfg, look)
        clip_poly = st.get("clip", cfg["garage"])
        y0, y1, x0, x1, img, em = staging.render_garage((h, w), cam, st, env, look, clip_poly)
        clip = poly_mask((h, w), [clip_poly], w * 0.0008)[y0:y1, x0:x1, None]
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - clip) + img * clip
        emit[y0:y1, x0:x1] = emit[y0:y1, x0:x1] * (1 - clip) + em * clip
    for poly, gain in cfg.get("washes", []):  # 照明に照らされた玄関まわりなど
        m = poly_mask((h, w), [poly], w * 0.006)[..., None]
        wl = (base @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        lit = (0.6 * wl + 0.4 * base) * SPOT * gain * look["lamp"] + base * (1 - look["lamp"])
        out = out * (1 - m) + lit * m
    gx = [q[0] for q in cfg.get("garage", [[0, 0]])]
    gy = [q[1] for q in cfg.get("garage", [[0, 0]])]
    for x, y, rad, power, *rest in cfg.get("lamps", []):
        if cg_garage and min(gx) < x < max(gx) and min(gy) < y < max(gy):
            continue  # CGのガレージは照明の光だまりを自分で計算している
        squash = rest[0] if rest else 1.0
        pl = point_light(h, w, x, y, rad, power * look["lamp"], SPOT, squash)
        out += albedo * pl
        emit += pl * 0.15
    for x, y, rad, power in cfg.get("sources", []):  # 器具そのものの小さな光
        src = point_light(h, w, x, y, rad, power * look["lamp"], WARM + 0.25)
        out += src
        emit += src

    # 演出：既存の木の葉（stage の設定。--with で選ぶ）
    if "foliage" in stage:
        import staging
        for tree in st.get("trees", []):
            y0, y1, x0, x1, alpha, col, shadow = staging.render_foliage(rgb, out, sa[..., 0], tree, look)
            reg = out[y0:y1, x0:x1]
            if shadow.any():  # 葉の影は壁にだけ落とす
                wall = 1 - sa[y0:y1, x0:x1, 0]
                if tree.get("shadow_clip"):
                    wall = wall * poly_mask((h, w), [tree["shadow_clip"]], w * 0.002)[y0:y1, x0:x1]
                reg = reg * (1 - tree.get("shadow_k", 0.45) * shadow * wall)[..., None]
            a = alpha[..., None]
            out[y0:y1, x0:x1] = reg * (1 - a) + col * a
            emit[y0:y1, x0:x1] *= 1 - a

    # 4) 濡れた路面に、灯りがぼんやり映り込む
    if look["wet"] and cfg.get("road"):
        rm = poly_mask((h, w), [cfg["road"]], w * 0.004)[..., None]
        axis = cfg.get("road_axis", 0.7)
        ys = np.clip((2 * axis * h - np.arange(h)).astype(int), 0, h - 1)
        refl = blur(np.ascontiguousarray(emit[ys]), w * 0.007)
        refl = vblur(refl, h * 0.02) * 0.7
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        top = min(p[1] for p in cfg["road"])
        fres = 1 - 0.75 * smooth(top, 1.0, yy)  # 遠いほど強く映る
        sheen = lin(np.array(look["sky"][-2][1], np.float32) / 255) * 0.10 * fres
        out = out * (1 - rm * 0.65) + blur(out, max(1.0, w / 800)) * rm * 0.65  # 舗装の粒をなめらかに
        out = out * (1 - rm * 0.6 * look["wet"]) + (refl * 0.55 * fres + sheen) * rm * look["wet"]  # 濡れた路面は暗く、映り込みは明るく

    # 5) 縦線を垂直にして 16:9 に切り出す（パースの構図。frame の設定）
    if frame:
        (w, h), xs, ys = reframe_map(w, h, cfg)
        out = sample(out, xs, ys)

    # 6) 仕上げ：光のにじみ、ティール＆オレンジ、コントラスト、トーンカーブ、周辺減光
    bright = np.clip(out - 0.6, 0, None)
    out += (blur(bright, w * 0.004) * 0.9 + blur(bright, w * 0.018) * 0.6) * look["bloom"]
    if look.get("teal_orange"):
        l2 = (out @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        k = look["teal_orange"]
        out = out * (1 + k * (smooth(0.0, 0.25, l2) - 0.5) * np.array([0.35, 0.05, -0.35], np.float32))
    out = out * (1 + out / 2.25) / (1 + out)  # 明るいところをなめらかに丸める
    if look.get("contrast"):
        m = 0.18
        out = m * (np.clip(out, 1e-6, None) / m) ** look["contrast"]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2) / 0.5
    out *= (1 - look["vignette"] * r2 ** 1.3)[..., None]
    v = srgb(out)
    if look.get("levels"):  # 黒を締め、白を伸ばす（パースらしいメリハリ）
        lo, hi, sc = look["levels"]
        v = np.clip((v - lo) / (hi - lo), 0, 1)
        v = v + sc * v * (1 - v) * (2 * v - 1)
    res = Image.fromarray((np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8))
    return res.filter(ImageFilter.UnsharpMask(radius=max(1, w / 1600), percent=70, threshold=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photos", required=True, help="現地写真のフォルダ")
    ap.add_argument("--property", help="物件（省略時は登録が1件ならそれ）")
    ap.add_argument("--image", default="all", help="写真（例: 1727。all で登録済みの全写真）")
    ap.add_argument("--light", default="twilight", help="twilight / daylight / cinematic / all")
    ap.add_argument("--width", type=int, default=2400, help="書き出す横幅（px）")
    ap.add_argument("--with", dest="options", default="", help="演出（foliage,car）。注記にその旨が入る")
    ap.add_argument("--caption", help="右下の注記（既定は写真加工の注記と演出の注記。空文字で無し）")
    ap.add_argument("--keep-frame", action="store_true", help="縦線の補正と 16:9 の切り出しをせず、写真の構図のまま")
    ap.add_argument("--ref", action="store_true", help="比較用に、元写真を同じ構図に切り出しただけの画像（_frame.jpg）も書き出す")
    ap.add_argument("--out", default=str(HERE / "out" / "graded"))
    a = ap.parse_args()

    d = json.loads((HERE / "presets.json").read_text(encoding="utf-8"))
    options = [o for o in a.options.split(",") if o]
    for o in options:
        if o not in ("foliage", "car"):
            raise SystemExit(f"--with に使えるのは foliage と car です: {o}")
    caption = notice(d, "photo", options) if a.caption is None else a.caption
    prop = a.property or (next(iter(d["properties"])) if len(d["properties"]) == 1 else None)
    if not prop:
        raise SystemExit(f"--property を指定してください: {list(d['properties'])}")
    photos = d["properties"][prop]["photos"]
    ids = [i for i in d["properties"][prop].get("sheet_order", photos) if "grade" in photos[i]] \
        if a.image == "all" else [a.image]
    lights = list(LOOKS) if a.light == "all" else [a.light]
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for pid in ids:
        ph = photos.get(pid)
        if not ph or "grade" not in ph:
            raise SystemExit(f"写真 {pid} には加工用の位置情報（grade）が登録されていません")
        src = ImageOps.exif_transpose(Image.open(pathlib.Path(a.photos) / ph["file"])).convert("RGB")
        if src.width > a.width:
            src = src.resize((a.width, round(src.height * a.width / src.width)), Image.LANCZOS)
        if a.ref and not a.keep_frame:  # compare に渡す元写真（同じ縦線の補正と切り出し）
            (fw, fh), xs, ys = reframe_map(src.width, src.height, ph["grade"])
            ref = sample(np.asarray(src, np.float32) / 255, xs, ys)
            Image.fromarray((np.clip(ref, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / f"{prop}_{pid}_frame.jpg", quality=92)
        for lk in lights:
            res = grade(src, ph["grade"], LOOKS[lk], stage=options, frame=not a.keep_frame)
            if caption:
                res = add_caption(res, caption)
            dst = out / ("_".join([prop, pid, lk] + options) + ".jpg")
            res.save(dst, quality=92, optimize=True)  # EXIF（位置情報など）は書き出さない
            print(f"{dst}  ({res.width}x{res.height})")


if __name__ == "__main__":
    main()
