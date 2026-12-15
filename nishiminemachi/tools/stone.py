"""表紙の地を計算で描く。
- slab：暗い粘板岩の一枚板に、右側を縦に走る大きな割れ目（いま表紙に使っている。参考資料の表紙の雰囲気）
- slate：濃いグレーの粘板岩の一枚板（割れ肌の段と白い筋。前の案）
- ledgestone：割肌の石を横に積んだ壁（前の案）

写真は使わず、毎回同じ模様を計算でつくる（numpy と Pillow だけ）。
石積み（ledgestone）：
1) 段ごとに長さ・高さのちがう石を割り付け、縁を少し不ぞろいにする
2) 石と石のあいだに目地（溝）をつくる
3) 石の面を、横長の小さな面（ボロノイ）に分けて傾きを変え、割れ肌の筋を出す
4) 高さから陰影をつける（光は上から）。細かな砂目も足す

粘板岩（slate）：
1) 一方向に流れる層をうねらせ、数段の割れ肌の段をつくる
2) 粗い肌となめらかな肌、細かな砂目
3) 段の縁と、段のあいだに平行な、白っぽく途切れる細い筋。小さな明るい粒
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


def slate(w=1754, h=1240, seed=11, mean_target=50.0, fine_std=17.0, angle=20, steps_k=4.0, step_amp=3.5, wob=.22,
          light=(-.45, -.65, .6), k=.6, vein=1.0, tint=(.965, 1.0, .995)):
    """粘板岩の一枚板（PIL.Image, RGB）。mean_target は平均の明るさ、fine_std は細かな濃淡の強さ"""
    rng = np.random.default_rng(seed)
    D = int(np.hypot(w, h)) + 8

    def norm(a):
        return (a - a.mean()) / (a.std() + 1e-6)

    def grid(W, H, cx, cy):
        gw, gh = W // cx + 3, H // cy + 3
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8))
        g = g.resize((gw * cx, gh * cy), Image.BICUBIC).filter(ImageFilter.GaussianBlur(min(cx, cy) / 2.5))
        return np.asarray(g, np.float32)[:H, :W]

    def noise(c):
        return norm(grid(w, h, c, c))

    def aniso(cx, cy):
        """向きのある（へき開に沿って長い）むら"""
        a = grid(D, D, cx, cy)
        im = Image.fromarray(a, mode="F").rotate(angle, resample=Image.BICUBIC)
        a = np.asarray(im, np.float32)
        y0, x0 = (D - h) // 2, (D - w) // 2
        return norm(a[y0:y0 + h, x0:x0 + w])

    def blurf(a, s):
        m, M = a.min(), a.max()
        im = Image.fromarray(((a - m) / (M - m + 1e-6) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s))
        return np.asarray(im, np.float32) / 255 * (M - m) + m

    # 1) 割れ肌の段（へき開面）：一方向に流れる層を、うねらせながら段々にする。縁は細かくぎざぎざに
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    th = np.radians(angle)
    pv = (xx * np.sin(th) + yy * np.cos(th)) / h          # 層に直交する向きの座標
    n = pv + wob * norm(aniso(760, 190) + .45 * aniso(330, 85)) + .028 * aniso(70, 22) + .007 * noise(9)
    t = n * steps_k
    fr = t - np.floor(t)
    riser = np.clip((fr - .88) / .12, 0, 1)
    steps = blurf(np.floor(t) + riser * riser * (3 - 2 * riser), 1.2)
    # 2) 粗い肌と、なめらかな肌（場所によって粒の強さを変える）
    rough = np.clip(.75 + .35 * noise(260) + .2 * noise(90), .35, 1.3)
    grain = rough * (.55 * noise(2) + .45 * norm(rng.standard_normal((h, w)).astype(np.float32)) * .6 + .35 * noise(5))
    H = step_amp * steps + 2.2 * norm(aniso(300, 120) + .6 * noise(120)) + 1.0 * grain
    # 3) 陰影
    gx = np.zeros_like(H); gy = np.zeros_like(H)
    gx[:, 1:-1] = (H[:, 2:] - H[:, :-2]) / 2
    gy[1:-1, :] = (H[2:, :] - H[:-2, :]) / 2
    nx, ny = -gx * k, -gy * k
    L = np.array(light, np.float32); L /= np.linalg.norm(L)
    shade = (nx * L[0] + ny * L[1] + L[2]) / np.sqrt(nx ** 2 + ny ** 2 + 1)
    v = .55 + .9 * (shade - L[2])
    # 4) 色むら（大きく、ごく弱く）
    v *= 1 + .06 * norm(noise(380) + .5 * noise(150))
    # 5) 白っぽい鉱物の筋：段の縁と、段のあいだに平行な細い筋。途切れながら、細かくきらめく
    sparkle = np.clip(noise(3) * .7 + .55, 0, 1.4)
    edge = np.exp(-((fr - .97) / .02) ** 2) + np.exp(-((fr - .03) / .015) ** 2)
    v += vein * .45 * edge * np.clip(noise(50) + .5, 0, 1) * sparkle
    hair = np.exp(-((fr - .45) / .01) ** 2) * np.clip(noise(70) * .9, 0, 1)
    hair += .8 * np.exp(-((fr - .7) / .008) ** 2) * np.clip(noise(55) * .9 - .1, 0, 1)
    v += vein * .4 * hair * sparkle
    # 6) 小さな明るい粒（雲母）
    sp = rng.random((h, w))
    v += .5 * (sp > .9985) * rng.random((h, w))
    v = np.clip(v, 0, None)
    # 明るさと細かな濃淡の強さをそろえる
    lo = blurf(v, 12)
    v = lo + (v - lo) * (fine_std / (np.std(v - lo) * 255 / (v.mean() * 255 / mean_target) + 1e-6))
    v = v / v.mean() * mean_target
    rgb = v[..., None] * np.array(tint, np.float32)
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


def slab(w=1754, h=1240, seed=8, mean_target=40.0, fine_std=7.5, crack=True):
    """暗い粘板岩の一枚板（PIL.Image, RGB）。細かな砂目・かすかな細い筋・右側の大きな割れ目と下の小さな欠け"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    def norm(a):
        return (a - a.mean()) / (a.std() + 1e-6)

    def grid(W, H, cx, cy):
        gw, gh = W // cx + 3, H // cy + 3
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8))
        g = g.resize((gw * cx, gh * cy), Image.BICUBIC).filter(ImageFilter.GaussianBlur(min(cx, cy) / 2.5))
        return np.asarray(g, np.float32)[:H, :W]

    def noise(c, cy=None):
        return norm(grid(w, h, c, cy or c))

    def blur(a, s):
        m, M = float(a.min()), float(a.max())
        im = Image.fromarray(((a - m) / (M - m + 1e-6) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s))
        return np.asarray(im, np.float32) / 255 * (M - m) + m

    # 1) 細かな砂目（ごま塩のような粒）と、ごく弱い大きなむら
    white = rng.standard_normal((h, w)).astype(np.float32)
    g1 = norm(blur(white, .6))
    g2 = noise(3)
    fine = .5 * g1 + .55 * g2 + .3 * noise(8) + .15 * noise(20)
    fine *= np.clip(1 + .25 * noise(180), .6, 1.4)          # 粒の強さも場所でゆらぐ
    big = norm(noise(420) + .6 * noise(200) + .3 * noise(90))
    v = 1 + .075 * big + (fine_std / mean_target) * norm(fine)
    # 2) かすかな細い筋：斜めに長く流れ、途切れる
    th = np.radians(32)
    pv = (xx * np.sin(th) + yy * np.cos(th)) / h
    for lvl, a, width, seedc in ((.0, .16, .003, 60), (.21, .12, .0024, 80), (.47, .15, .0028, 50),
                                 (.66, .1, .0022, 70), (.93, .13, .0026, 65), (.34, .08, .002, 40)):
        m = pv + .05 * noise(500) + .012 * noise(90) + .003 * noise(12)
        line = np.exp(-((m - lvl) / width) ** 2)
        v += a * line * np.clip(noise(seedc) * .9 + .2, 0, 1)
    # 3) 大きな割れ目：右側を上から下へ、ぎざぎざに（右が一段高い層）
    if crack:
        ys = np.arange(h, dtype=np.float32)
        base = np.interp(ys, [0, .18 * h, .45 * h, .62 * h, h], [.815 * w, .78 * w, .715 * w, .725 * w, .745 * w])
        walk = np.cumsum(rng.normal(0, 1.6, h)).astype(np.float32)
        walk -= np.linspace(walk[0], walk[-1], h)                       # 両端は元の線に戻す
        jit = np.interp(ys, np.linspace(0, h, 34), rng.normal(0, 12, 34))
        cx = base + walk + jit
        d = xx - cx[:, None]                                            # 割れ目からの横の距離（右が正）
        gapw = 2.6 + 2.4 * np.clip(noise(60)[:, :1].repeat(w, 1) * .5 + .5, 0, 1)
        gap = np.exp(-(d / gapw) ** 2)
        v -= .7 * gap                                                   # 割れ目の暗い溝
        v -= .22 * np.exp(-(np.clip(-d, 0, None) / 22) ** 2) * (d < 0)  # 左側に落ちる影
        v += .16 * np.exp(-(np.clip(d - 3, 0, None) / 6) ** 2) * (d > 2) # 右の層の縁が光る
        v += .07 * (d > 0) * np.exp(-np.clip(d, 0, None) / 260) * (1 + .5 * noise(30))          # 右の層は少し明るい
        # 下の小さな欠け
        ys2 = ys[int(.8 * h):]
        b2 = np.interp(ys2, [.8 * h, .9 * h, h], [.585 * w, .56 * w, .575 * w])
        b2 = b2 + np.cumsum(rng.normal(0, 1.0, len(ys2))) * .6
        d2 = xx[int(.8 * h):] - b2[:, None]
        fade = np.clip((ys2 - .8 * h) / (.05 * h), 0, 1)[:, None]
        v[int(.8 * h):] -= .35 * np.exp(-(d2 / 1.5) ** 2) * fade
        v[int(.8 * h):] += .06 * np.exp(-(np.clip(d2 - 2, 0, None) / 4) ** 2) * (d2 > 1) * fade
    # 4) 周辺をわずかに落とす
    dd = ((xx / w - .5) / .7) ** 2 + ((yy / h - .5) / .75) ** 2
    v *= 1 - .1 * np.clip(dd, 0, 1)
    rgb = np.clip(v * mean_target, 0, 255)[..., None].repeat(3, 2)
    return Image.fromarray(rgb.astype(np.uint8))
