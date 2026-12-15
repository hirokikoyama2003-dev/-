"""表紙の地：濃いグレーの石積み（割肌の石を横に積んだ壁）を描く。

写真は使わず、毎回同じ模様を計算でつくる（numpy と Pillow だけ）。
1) 段ごとに長さ・高さのちがう石を割り付け、縁を少し不ぞろいにする
2) 石と石のあいだに目地（溝）をつくる
3) 石の面を、横長の小さな面（ボロノイ）に分けて傾きを変え、割れ肌の筋を出す
4) 高さから陰影をつける（光は上から）。細かな砂目も足す
"""
import numpy as np
from PIL import Image, ImageFilter


def ledgestone(w=1754, h=1240, seed=3, gray=(80, 79, 76), mean_target=None, light=(-.25, -.85, .5), k=.5,
               facet=1.0, sandy=1.0, contrast=1.0):
    """石積みの画像（PIL.Image, RGB）。w×h は画素数（A4横 150dpi で 1754×1240）"""
    rng = np.random.default_rng(seed)

    def norm(a):
        return (a - a.mean()) / (a.std() + 1e-6)

    def noise(cx, cy=None):
        cy = cy or cx
        gw, gh = w // cx + 3, h // cy + 3
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8))
        g = g.resize((gw * cx, gh * cy), Image.BICUBIC).filter(ImageFilter.GaussianBlur(min(cx, cy) / 2.5))
        return norm(np.asarray(g, np.float32)[:h, :w])

    def blur(a, s):
        im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s))
        return np.asarray(im, np.float32) / 255

    yy, xx = np.mgrid[0:h, 0:w]
    # 1) 石の割り付け
    rects = []
    y = -int(rng.uniform(0, 80))
    while y < h:
        bh = int(rng.choice([rng.uniform(70, 120), rng.uniform(120, 200), rng.uniform(200, 280)], p=[.35, .45, .2]))
        x = -int(rng.uniform(0, 400))
        while x < w:
            L = int(rng.uniform(300, 1000))
            k_ = rng.choice([1, 1, 2, 2, 3]) if bh > 110 else 1
            cuts = np.sort(rng.uniform(.25, .75, k_ - 1))
            ys = [y] + [int(y + c * bh) for c in cuts] + [y + bh]
            for a, b in zip(ys[:-1], ys[1:]):
                xs = [x, x + L]
                if rng.random() < .3:
                    xs = [x, int(x + rng.uniform(.3, .7) * L), x + L]
                for c, d in zip(xs[:-1], xs[1:]):
                    rects.append((c, d, a, b))
            x += L
        y += bh
    lab = np.zeros((h, w), np.int32)
    for i, (x0, x1, y0, y1) in enumerate(rects):
        x0, x1, y0, y1 = max(x0, 0), min(x1, w), max(y0, 0), min(y1, h)
        if x1 > x0 and y1 > y0:
            lab[y0:y1, x0:x1] = i
    n = len(rects)
    dx = np.rint(3.2 * noise(44) + .9 * noise(15)).astype(int)
    dy = np.rint(2.6 * noise(40) + .8 * noise(13)).astype(int)
    lab = lab[np.clip(yy + dy, 0, h - 1), np.clip(xx + dx, 0, w - 1)]
    # 2) 目地
    edge = np.zeros((h, w), np.float32)
    edge[:, 1:] += lab[:, 1:] != lab[:, :-1]
    edge[1:, :] += lab[1:, :] != lab[:-1, :]
    joint = (edge > 0).astype(np.float32)
    joint = np.maximum.reduce([joint, np.roll(joint, 1, 0), np.roll(joint, 1, 1)])   # 2〜3px
    near = np.clip(blur(joint, 3) * 2.4, 0, 1)
    far = np.clip(blur(joint, 9) * 3.0, 0, 1)
    # 3) 割れ肌の面：横長のボロノイ（格子ごとに1点、近い9マスだけ調べる）。面ごとに傾きを変える
    cw, ch = 170.0, 95.0
    wx = xx + 7 * noise(34) + 2.2 * noise(11)
    wy = yy + 5 * noise(30) + 1.6 * noise(10)
    gw_, gh_ = int(w / cw) + 4, int(h / ch) + 4
    jx, jy = rng.uniform(.1, .9, (gh_, gw_)), rng.uniform(.1, .9, (gh_, gw_))
    fgx, fgy = rng.normal(0, .18, (gh_, gw_)), rng.normal(0, .25, (gh_, gw_))
    ci, cj = np.floor(wy / ch).astype(int), np.floor(wx / cw).astype(int)
    best = np.full((h, w), 1e9, np.float32); fac = np.zeros((h, w), np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            i = np.clip(ci + oy + 1, 0, gh_ - 1); j = np.clip(cj + ox + 1, 0, gw_ - 1)
            pxx, pyy = (j - 1 + jx[i, j]) * cw, (i - 1 + jy[i, j]) * ch
            d = ((wx - pxx) / cw) ** 2 + ((wy - pyy) / ch) ** 2
            m = d < best
            best[m] = d[m]
            fac[m] = (fgx[i, j] * (wx - pxx) + fgy[i, j] * (wy - pyy))[m]
    fac = np.clip(fac, -30, 30)
    # 4) 高さ
    prot = rng.uniform(0, 1, n).astype(np.float32)
    sx = rng.normal(0, 1, n).astype(np.float32); sy = rng.normal(0, 1, n).astype(np.float32)
    tone = rng.normal(0, .09, n).astype(np.float32)
    f1 = norm(noise(240, 70) + .5 * noise(100, 30) + .25 * noise(40, 14))
    H = (5 * prot[lab] + .08 * sx[lab] * xx + .08 * sy[lab] * yy
         + facet * .35 * fac + 1.2 * f1
         + sandy * (.35 * noise(3) + .25 * noise(2)))
    H -= 6 * far + 7 * near
    H -= 10 * joint
    # 5) 陰影
    gx = np.zeros_like(H); gy = np.zeros_like(H)
    gx[:, 1:-1] = (H[:, 2:] - H[:, :-2]) / 2
    gy[1:-1, :] = (H[2:, :] - H[:-2, :]) / 2
    nx, ny = -gx * k, -gy * k
    nl = np.sqrt(nx ** 2 + ny ** 2 + 1)
    L = np.array(light, np.float32); L /= np.linalg.norm(L)
    shade = (nx * L[0] + ny * L[1] + L[2]) / nl
    ao = 1 - .5 * far - .25 * near
    v = (.35 + .8 * shade) * ao * (1 + tone[lab])
    v = np.where(joint > .5, v * .22, v)
    v += .025 * rng.standard_normal((h, w)).astype(np.float32)
    rgb = np.array(gray, np.float32) * np.clip(v, 0, 2)[..., None]
    if contrast != 1.0:                     # 陰影の強さ（1より小さいと、石の凹凸が控えめになる）
        rgb = rgb.mean() + contrast * (rgb - rgb.mean())
    if mean_target:
        rgb *= mean_target / rgb.mean()
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
