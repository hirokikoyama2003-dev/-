#!/usr/bin/env python3
"""写真加工の演出（AI・API不使用）：既存の木に葉を付ける／ガレージに車を置く。

grade.py の --with foliage,car から呼ぶ。設定は presets.json の photos.<写真>.grade.stage。
  camera  写真のカメラ。35mm換算の焦点距離と、ガレージの角（世界座標と画面の比率）、消失点から位置と向きを解く
          世界座標：ガレージの開口の左下が原点、開口に沿って右が x、上が y、奥が z（単位 m）
  garage  ガレージの内法 [幅, 天井高, 奥行]、開口の高さ、天井の照明の位置
  car     車の中心の x・z と向き（yaw 度。0 で鼻先が通り側）、塗装の色（線形）
  tree    葉を付ける木：樹冠の輪郭（画面の比率）、日の向き、壁に落ちる影のずれ
車はメッシュを持たない。丸めた箱や円柱を組み合わせた距離関数をレイマーチングで描き、
ガレージの壁・天井の照明・開口の外の明るさを、加工中の画像から測って映り込みと陰影に使う。
"""
import numpy as np
from PIL import Image, ImageDraw

WTS = np.array([0.2126, 0.7152, 0.0722], np.float32)


def _blur(a, sigma):
    from grade import blur
    return blur(a, sigma)


def _mask(shape, polys, feather):
    from grade import poly_mask
    return poly_mask(shape, polys, feather)


# ---------- カメラ ----------

def rot(yaw, pitch):
    """世界（x 右・y 上・z 奥）→ カメラ（x 右・y 下・z 前）の回転。pitch は下向きが正。"""
    cy, sy, cp, sp = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
    fwd = np.array([sy * cp, -sp, cy * cp])
    right = np.array([cy, 0.0, -sy])
    return np.stack([right, np.cross(right, fwd), fwd])


class Camera:
    def __init__(self, w, h, f35, yaw, pitch, pos):
        self.w, self.h = w, h
        self.f = np.hypot(w, h) * f35 / 43.27  # 35mm換算は対角で決まる
        self.cx, self.cy = w / 2, h / 2
        self.R = rot(yaw, pitch)
        self.C = np.asarray(pos, float)

    def project(self, P):
        pc = (np.asarray(P, float) - self.C) @ self.R.T
        return np.stack([self.cx + self.f * pc[..., 0] / pc[..., 2], self.cy + self.f * pc[..., 1] / pc[..., 2]], -1)

    def rays(self, xs, ys):
        d = np.stack([(xs - self.cx) / self.f, (ys - self.cy) / self.f, np.ones_like(xs)], -1) @ self.R
        return d / np.linalg.norm(d, axis=-1, keepdims=True)


def solve_camera(w, h, spec):
    """spec: f35、points（[世界座標, 画面の比率]）、vps（[世界の方向, 消失点の画面の比率]）、guess。
    レーベンバーグ・マーカート法で yaw・pitch・位置を求める。戻り値はカメラと残差（px）。"""
    pts = [(np.array(P, float), np.array([u * w, v * h])) for P, (u, v) in spec["points"]]
    vps = [(np.array(d, float), np.array([u * w, v * h])) for d, (u, v) in spec.get("vps", [])]

    def resid(x):
        cam = Camera(w, h, spec["f35"], x[0], x[1], x[2:5])
        r = [cam.project(P) - uv for P, uv in pts]
        for d, uv in vps:
            dc = cam.R @ d
            r.append((np.array([cam.cx + cam.f * dc[0] / dc[2], cam.cy + cam.f * dc[1] / dc[2]]) - uv) * 0.3)
        return np.concatenate(r)

    x = np.array(spec.get("guess", [0.0, 0.0, 0.0, 1.6, -8.0]), float)
    lam = 1e-2
    for _ in range(300):
        r = resid(x)
        J = np.stack([(resid(x + e) - r) / 1e-6 for e in np.eye(5) * 1e-6], 1)
        A = J.T @ J
        step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -J.T @ r)
        if (resid(x + step) ** 2).sum() < (r ** 2).sum():
            x, lam = x + step, lam * 0.5
        else:
            lam *= 4
        if np.abs(step).max() < 1e-8:
            break
    return Camera(w, h, spec["f35"], x[0], x[1], x[2:5]), float(np.sqrt((resid(x) ** 2).mean()))


# ---------- 車の形（距離関数）。局所座標：x 横・y 上・z 前、原点は接地面の中心 ----------

CAR = dict(L=4.72, W=1.93, H=1.66, wb=2.86, track=1.67, wr=0.37, rim=0.26)
K_WS = 1.75  # フロントガラスの傾き（奥行き / 高さ）


def _rbox(p, b, r):
    q = np.abs(p) - (np.asarray(b) - r)
    return np.linalg.norm(np.maximum(q, 0), axis=-1) + np.minimum(q.max(-1), 0) - r


def _rect2(a, b, r):
    """2次元の角丸長方形（a, b は中心からの距離 − 半幅）。"""
    q = np.stack([a + r, b + r], -1)
    return np.linalg.norm(np.maximum(q, 0), axis=-1) + np.minimum(q.max(-1), 0) - r


def _smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def _cab_hw(y):
    """キャビンの半幅（上ほど内側へ入る）。"""
    return 0.84 - 0.24 * np.clip((y - 0.98) / 0.68, 0, 1) ** 1.1


def car_parts(p):
    L, W, H = CAR["L"], CAR["W"], CAR["H"]
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    ax = np.abs(x)
    # 下半分：平面形の角を丸めた箱。前面は上ほど少し後ろへ、ボンネットは前へ少し下がる
    body = _rbox(p - np.array([0, 0.655, -0.02]), (W / 2, 0.335, L / 2 - 0.02), 0.13)
    body = np.maximum(body, _rect2(ax - W / 2, np.abs(z + 0.02) - (L / 2 - 0.02), 0.40))
    nose = (z - (L / 2 - 0.20 * np.clip((y - 0.55) / 0.45, 0, 1) ** 1.4 - 0.04 * np.clip((0.45 - y) / 0.15, 0, 1)
                 - 0.13 * (ax / 0.96) ** 2)) * 0.93
    tail = -z - (L / 2 - 0.05 * np.clip((y - 0.70) / 0.30, 0, 1) - 0.06 * (ax / 0.96) ** 2)
    hood = (y - (1.03 - 0.11 * np.clip((z - 0.75) / 1.50, 0, 1) ** 1.6 - 0.045 * (ax / 0.9) ** 2)) * 0.95
    # 側面は肩の線（y 0.86）がいちばん張り出し、上下へ絞る：映り込みに明暗の境ができる
    hw_b = W / 2 - np.where(y < 0.86, 0.085 * ((0.86 - y) / 0.5) ** 2, 0.12 * ((y - 0.86) / 0.16) ** 2)
    flank = (ax - hw_b) * 0.9
    body = np.maximum.reduce([body, nose, tail, hood, flank])
    # 窓まわり：上ほど内側へ、前後のガラスは傾き、屋根は後ろへ少し下がる
    cab = _rbox(p - np.array([0, 1.32, -0.66]), (0.90, 0.38, 1.66), 0.10)
    side = (ax - _cab_hw(y)) * 0.97
    wind = ((z - 0.92) + (y - 0.98) * K_WS) / np.sqrt(1 + K_WS ** 2)
    back = ((-z - 2.27) + (y - 0.98) * 0.55) / np.sqrt(1 + 0.55 ** 2)
    roof = (y - (H - 0.07 * np.clip((-z - 0.3) / 1.9, 0, 1) ** 1.3)) + 0.04 * np.clip(ax / 0.7, 0, 1) ** 2
    cab = np.maximum.reduce([cab, side, wind, back, roof])
    shell = _smin(body, cab, 0.06)
    # タイヤハウス
    for zc in (CAR["wb"] / 2, -CAR["wb"] / 2):
        arch = np.hypot(z - zc, y - CAR["wr"]) - (CAR["wr"] + 0.075)
        shell = np.maximum(shell, -np.maximum(arch, 0.50 - ax))
    # ドアミラー
    mir = _rbox(np.stack([ax - (W / 2 + 0.05), y - 1.07, z - 0.70], -1), (0.10, 0.06, 0.075), 0.045)
    shell = np.minimum(shell, mir)
    under = _rbox(p - np.array([0, 0.30, -0.02]), (W / 2 - 0.12, 0.10, L / 2 - 0.35), 0.05)
    shell = np.minimum(shell, under)
    # 車輪（タイヤとホイール）
    wheels = np.full(x.shape, 1e3)
    for zc in (CAR["wb"] / 2, -CAR["wb"] / 2):
        r2 = np.hypot(z - zc, y - CAR["wr"])
        wheels = np.minimum(wheels, _rect2(r2 - CAR["wr"], np.abs(ax - CAR["track"] / 2) - 0.125, 0.05))
    return shell, wheels


def car_sdf(p):
    s, wh = car_parts(p)
    return np.minimum(s, wh)


def car_normal(p, e=0.003):
    n = np.stack([car_sdf(p + d) - car_sdf(p - d) for d in np.eye(3) * e], -1)
    return n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9)


def car_materials(p, n, is_wheel):
    """0 塗装 / 1 ガラス / 2 黒い樹脂・柱 / 3 グリル / 4 ヘッドライト / 5 テールランプ / 6 メッキ / 7 タイヤ / 8 ホイール / 9 LED"""
    L = CAR["L"]
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ax = np.abs(x)
    m = np.zeros(len(p), int)
    body = ~is_wheel
    hw = _cab_hw(y)
    band = body & (y > 1.005) & (y < CAR["H"] - 0.06)

    def dlo(mg):  # 窓の範囲（mg だけ内側へ縮める）
        a_line = 0.92 - (y - 0.98) * K_WS
        sd = band & (n[:, 0] ** 2 > 0.35) & (z < a_line - 0.12 - mg) & (z > -2.08 + (y - 1.0) * 0.55 + mg) \
            & (y > 1.02 + mg) & (y < CAR["H"] - 0.12 - mg)
        sd &= np.abs(z + 0.45) > 0.05 + mg  # Bピラー
        fr = band & (n[:, 2] > 0.35) & (ax < hw - 0.11 - mg) & (y < CAR["H"] - 0.10 - mg)
        re = band & (n[:, 2] < -0.40) & (ax < hw - 0.13 - mg) & (y > 1.06 + mg) & (y < CAR["H"] - 0.14 - mg)
        return sd | fr | re
    m[dlo(-0.03)] = 2  # ガラスのまわりの黒い縁
    m[dlo(0.0)] = 1
    m[body & (y < 0.47)] = 2
    arch = np.zeros(len(p), bool)
    for zc in (CAR["wb"] / 2, -CAR["wb"] / 2):
        arch |= np.hypot(z - zc, y - CAR["wr"]) < CAR["wr"] + 0.14
    m[body & arch & (ax > 0.80) & (y < 0.95)] = 2
    front = body & (z > L / 2 - 0.35) & (n[:, 2] > 0.30)
    m[front & (ax < 0.48 + (0.79 - y) * 0.30) & (y > 0.515) & (y < 0.795)] = 6  # グリルの枠
    m[front & (ax < 0.46 + (0.78 - y) * 0.30) & (y > 0.53) & (y < 0.78)] = 3
    m[front & (ax < 0.72) & (y > 0.36) & (y < 0.46)] = 3
    m[front & (ax > 0.50) & (ax < 0.88) & (y > 0.815 + (ax - 0.5) * 0.08) & (y < 0.885 + (ax - 0.5) * 0.06)] = 4
    m[front & (ax > 0.52) & (ax < 0.86) & (y > 0.868 + (ax - 0.5) * 0.06) & (y < 0.882 + (ax - 0.5) * 0.06)] = 9  # 細いLEDの線
    m[front & (ax < 0.50) & (y > 0.30) & (y < 0.355)] = 6     # 下のアンダーガード
    m[front & (ax > 0.60) & (ax < 0.80) & (y > 0.40) & (y < 0.455)] = 4
    rear = body & (z < -L / 2 + 0.30) & (n[:, 2] < -0.30)
    m[rear & (ax > 0.42) & (y > 0.88) & (y < 0.99)] = 5
    m[rear & (ax <= 0.42) & (np.abs(y - 0.95) < 0.02)] = 5
    m[body & (np.abs(y - 1.0) < 0.012) & (n[:, 0] ** 2 > 0.4)] = 6
    seam = body & (m == 0) & (y > 0.48) & (y < 0.99) & (n[:, 0] ** 2 > 0.5) & (
        (np.abs(z - 0.80) < 0.005) | (np.abs(z + 0.45) < 0.005) | (np.abs(z + 1.55) < 0.005))
    m[seam] = 2
    zc = np.where(z > 0, CAR["wb"] / 2, -CAR["wb"] / 2)
    rr = np.hypot(z - zc, y - CAR["wr"])
    m[is_wheel] = 7
    m[is_wheel & (rr < CAR["rim"]) & (ax > CAR["track"] / 2)] = 8
    return m, rr, np.arctan2(y - CAR["wr"], z - zc)


# ---------- ガレージの光（加工中の画像から測る） ----------

class GarageLight:
    """ガレージの中の明るさ。映り込みは箱の中を辿って、壁・天井・床・開口の外を返す。"""

    def __init__(self, g, env, lamp):
        self.night = lamp >= 0.5
        self.Wd, self.Hc, self.D = g["size"]
        self.Ho = g["opening_h"]
        self.lights = np.array(g["lights"], float)
        self.env = env
        self.lamp = lamp
        self.Ilight = float(env["wall"] @ WTS) * g.get("light_power", 6.0) * lamp * np.array([1.0, 0.74, 0.48], np.float32)

    def radiance(self, P, d):
        """点 P から方向 d に見えるもの（線形 RGB）。"""
        e = self.env
        big = 1e9
        with np.errstate(divide="ignore", invalid="ignore"):
            tx = np.where(d[:, 0] > 0, (self.Wd - P[:, 0]) / d[:, 0], -P[:, 0] / d[:, 0])
            ty = np.where(d[:, 1] > 0, (self.Hc - P[:, 1]) / d[:, 1], -P[:, 1] / d[:, 1])
            tz = np.where(d[:, 2] > 0, (self.D - P[:, 2]) / d[:, 2], -P[:, 2] / d[:, 2])
        tx, ty, tz = (np.where(np.isfinite(t) & (t > 0), t, big) for t in (tx, ty, tz))
        t = np.minimum.reduce([tx, ty, tz])
        hit = P + d * t[:, None]
        out = np.empty((len(P), 3), np.float32)
        out[:] = e["wall"]
        is_x = t == tx
        is_y = (t == ty) & ~is_x
        is_z = (t == tz) & ~is_x & ~is_y
        out[is_y & (d[:, 1] > 0)] = e["ceil"]
        out[is_y & (d[:, 1] <= 0)] = e["floor"]
        front = is_z & (d[:, 2] < 0)
        lintel = front & (hit[:, 1] > self.Ho)
        outside = front & ~lintel
        out[lintel] = e["wall"] * 0.6
        el = d[:, 1] / (np.hypot(d[:, 0], d[:, 2]) + 1e-6)
        sky = e["sky_lo"] + (e["sky_hi"] - e["sky_lo"]) * np.clip((el - 0.3) / 0.5, 0, 1)[:, None]
        sky = sky * 0.5 + (sky @ WTS)[:, None] * 0.5  # 映り込みの空は色を控えめに
        street = e["street"] * ((0.35 if self.night else 0.6) + 0.4 * np.clip(-el * 3, 0, 1))[:, None]
        if self.night:  # 夜の路面：濡れて暗く、ガレージの灯りがこぼれる
            street = street * 0.45 + e["wall"] * 0.5
        houses = e["street"] * (0.18 if self.night else 0.6) + e["sky_lo"] * 0.05  # 通りの向かいの家並み
        k1 = np.clip((el + 0.02) / 0.06, 0, 1)[:, None]
        k2 = np.clip((el - 1.1) / 0.3, 0, 1)[:, None]
        o = street * (1 - k1) + houses * k1
        out[outside] = (o * (1 - k2) + sky * k2)[outside]
        out[is_x] = e["wall"] * 0.95
        wallhit = is_x | (is_z & (d[:, 2] > 0))
        if self.lamp > 0 and wallhit.any():  # 下向きの照明が壁に描く光の山
            hw = hit[wallhit]
            near = np.zeros(len(hw))
            for Lp in self.lights:
                dxz = np.hypot(hw[:, 0] - Lp[0], hw[:, 2] - Lp[2]) + 1e-3
                drop = np.clip(Lp[1] - hw[:, 1], 0.05, None)
                near += np.exp(-(dxz / (0.25 + 0.45 * drop)) ** 2) * np.clip(1.6 - drop * 0.5, 0, 1) / (0.4 + dxz) * 0.5
            out[wallhit] *= (0.45 + 1.2 * np.clip(near, 0, 2) * self.lamp)[:, None]
        return out

    def glints(self, P, r, n, shin):
        """天井の照明の映り込み（ハイライト）。"""
        s = np.zeros((len(P), 3), np.float32)
        if self.lamp <= 0:
            return s
        for Lp in self.lights:
            l = Lp - P
            d2 = (l ** 2).sum(-1)
            l = l / np.sqrt(d2)[:, None]
            rl = np.clip((r * l).sum(-1), 0, 1)
            vis = (n * l).sum(-1) > 0
            s += (rl ** shin * (shin + 2) / 8 / d2 * vis)[:, None] * self.Ilight
        return s

    def direct(self, P, n):
        s = np.zeros((len(P), 3), np.float32)
        if self.lamp <= 0:
            return s
        for Lp in self.lights:
            l = Lp - P
            d2 = (l ** 2).sum(-1)
            dist = np.sqrt(d2)
            ndl = np.clip((n * l).sum(-1) / dist, 0, 1)
            cone = np.clip((-l[:, 1] / dist - 0.2) / 0.5, 0, 1)  # 下向きのスポット
            s += (ndl * cone / d2)[:, None] * self.Ilight
        return s

    def ambient(self, n):
        """向きごとの周りの明るさ（アンビエントキューブ）。"""
        e = self.env
        nx, ny, nz = n[:, 0:1], n[:, 1:2], n[:, 2:3]
        out_c = 0.35 * (e["sky_lo"] + e["sky_hi"]) / 2 * (0.4 if self.night else 1.0) + 0.65 * e["street"] * (0.4 if self.night else 0.8)
        return (nx ** 2 * e["wall"] + np.where(ny > 0, ny ** 2 * e["ceil"], ny ** 2 * e["floor"])
                + np.where(nz < 0, nz ** 2 * out_c, nz ** 2 * e["wall"]))


def measure_env(out, sky_alpha, cfg, look):
    """加工中の画像（線形）から、ガレージの壁・床、開口の外（路面・空）の明るさを測る。"""
    h, w = out.shape[:2]

    def med(mask):
        px = out[mask]
        if not len(px):
            return np.zeros(3, np.float32)
        lum = px @ WTS
        lo, hi = np.percentile(lum, [35, 75])
        return px[(lum >= lo) & (lum <= hi)].mean(0).astype(np.float32)

    g = np.array(cfg["garage"])
    gm = _mask((h, w), [cfg["garage"]], 0) > 0.5
    yy = np.arange(h)[:, None] / h
    ya, yb = g[:, 1].min(), g[:, 1].max()
    wall = med(gm & (yy < ya + (yb - ya) * 0.55))
    floor = med(gm & (yy > ya + (yb - ya) * 0.80))
    street = med(_mask((h, w), [cfg["road"]], 0) > 0.5) if cfg.get("road") else wall * 0.5
    sky = sky_alpha > 0.9
    rows = np.nonzero(sky.any(1))[0]
    if len(rows):
        r0, r1 = rows[0] / h, rows[-1] / h
        sky_hi = med(sky & (yy < r0 + (r1 - r0) * 0.3))
        sky_lo = med(sky & (yy > r0 + (r1 - r0) * 0.7))
    else:
        sky_hi = sky_lo = street * 2
    ceil = wall * 0.35  # 照明は下向きなので天井は暗い
    return dict(wall=wall, floor=floor, street=street, sky_hi=sky_hi, sky_lo=sky_lo, ceil=ceil)


# ---------- 車を描く ----------

def _place(car):
    yaw = np.radians(car.get("yaw", 0.0))
    ca, sa = np.cos(yaw), np.sin(yaw)
    Rw = np.array([[-ca, 0, -sa], [0, 1, 0], [sa, 0, -ca]])   # 局所 → 世界（yaw 0 で鼻先が -z）
    return Rw, np.array([car["x"], 0.0, car["z"]])


def _march(o, d, t0=0.0, n_steps=160, eps=0.0012, tmax=80):
    t = np.full(len(d), t0, float)
    hit = np.zeros(len(d), bool)
    alive = np.ones(len(d), bool)
    for _ in range(n_steps):
        idx = np.nonzero(alive)[0]
        if not idx.size:
            break
        dist = car_sdf(o + d[idx] * t[idx, None])
        t[idx] += dist * 0.92
        hit[idx] |= dist < eps
        alive[idx] = (dist >= eps) & (t[idx] < tmax)
    return t, hit


def _soft_vis(p, l_dir, l_dist, k=8.0, steps=28):
    """点 p から光の方向へ進み、車にどれだけ遮られるか（0〜1、1 が遮られない）。"""
    res = np.ones(len(p))
    t = np.full(len(p), 0.03)
    for _ in range(steps):
        hh = car_sdf(p + l_dir * t[:, None])
        live = t < l_dist
        res = np.where(live, np.minimum(res, k * np.clip(hh, 0, None) / t), res)
        t = t + np.clip(hh, 0.02, 0.4)
        if not live.any():
            break
    return np.clip(res, 0, 1)


def render_car(shape, cam, stage, env, look, ss=3):
    """戻り値：(y0, y1, x0, x1, 被覆率, 色（線形）, 周りの面の陰の係数)。"""
    h, w = shape
    car, g = stage["car"], stage["garage"]
    Rw, T = _place(car)
    paint = np.array(car.get("color", [0.50, 0.45, 0.36]), np.float32)
    gl = GarageLight(g, env, look["lamp"])
    L, W, H = CAR["L"], CAR["W"], CAR["H"]
    corners = np.array([[sx * W / 2 * 1.08, yy, sz * L / 2 * 1.03] for sx in (-1, 1) for yy in (0, H) for sz in (-1, 1)])
    uv = cam.project(corners @ Rw.T + T)
    pad = 0.05 * w  # 床・壁の陰は車の周りにも広がる
    x0, y0 = np.floor(uv.min(0) - [pad, pad * 0.3]).astype(int)
    x1, y1 = np.ceil(uv.max(0) + [pad, pad * 0.4]).astype(int)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    bw, bh = x1 - x0, y1 - y0
    gx, gy = np.meshgrid(x0 + (np.arange(bw * ss) + 0.5) / ss, y0 + (np.arange(bh * ss) + 0.5) / ss)
    d_w = cam.rays(gx, gy).reshape(-1, 3)
    o_l = (cam.C - T) @ Rw
    d_l = d_w @ Rw
    t0 = max(0.0, np.linalg.norm(o_l) - np.hypot(L, W) / 2 - 0.6)
    t, hit = _march(o_l, d_l, t0=t0)
    col = np.zeros((len(d_w), 3), np.float32)
    if hit.any():
        p = o_l + d_l[hit] * t[hit, None]
        n = car_normal(p)
        v = -d_l[hit]
        shell, wheels = car_parts(p)
        mat, rr, ang = car_materials(p, n, wheels < shell)
        p_w = p @ Rw.T + T
        n_w = n @ Rw.T
        r_w = (2 * (n * v).sum(-1, keepdims=True) * n - v) @ Rw.T
        ndv = np.clip((n * v).sum(-1), 0, 1)[:, None]
        fres = 0.05 + 0.95 * (1 - ndv) ** 5
        ao = np.ones(len(p))
        for k, dd in enumerate((0.02, 0.06, 0.14, 0.28, 0.5)):
            ao -= np.clip(dd - car_sdf(p + n * dd), 0, None) / dd * 0.16 * (0.75 ** k)
        ao = np.clip(ao, 0.2, 1) * (0.55 + 0.45 * np.clip(p[:, 1] / 0.5, 0, 1))  # 車体の下ほど暗い
        ao = ao[:, None]
        env_r = gl.radiance(p_w + n_w * 0.01, r_w)
        amb = gl.ambient(n_w) * ao + gl.direct(p_w, n_w)
        spec_b = gl.glints(p_w, r_w, n_w, 40)
        spec_c = gl.glints(p_w, r_w, n_w, 900)
        c = np.zeros((len(p), 3), np.float32)
        m0 = mat == 0  # 塗装：メタリックの鈍い映り込み＋クリア層の鋭い映り込み
        flake = paint * (0.45 + 0.55 * ndv)
        c[m0] = (paint * 0.22 * amb[m0] + (env_r[m0] * 0.75 + spec_b[m0]) * flake[m0] * (0.4 + 0.6 * ao[m0])
                 + (env_r[m0] + spec_c[m0]) * fres[m0])
        m1 = mat == 1
        c[m1] = 0.004 * amb[m1] / (float(env["wall"] @ WTS) + 1e-4) * float(env["wall"] @ WTS) \
            + (env_r[m1] + spec_c[m1]) * (0.05 + 0.95 * fres[m1]) * 0.9
        m2 = mat == 2
        c[m2] = 0.022 * amb[m2] + (env_r[m2] * 0.5 + spec_b[m2] * 0.4) * (0.03 + 0.5 * fres[m2])
        m3 = mat == 3
        slat = (np.sin(p[m3, 1] * 150) > 0.35)[:, None]  # 横桟のグリル
        c[m3] = np.where(slat, 0.016, 0.003) * amb[m3] * 3 + (env_r[m3] + spec_c[m3]) * np.where(slat, 0.10 + 0.6 * fres[m3], 0.02)
        m4 = mat == 4
        c[m4] = 0.02 * amb[m4] + (env_r[m4] * 0.9 + spec_b[m4] * 0.6 + spec_c[m4]) * 0.75  # 透明なレンズの奥のメッキ
        m5 = mat == 5
        c[m5] = np.array([0.10, 0.004, 0.006]) * amb[m5] * 4 + (env_r[m5] + spec_c[m5]) * (0.04 + 0.6 * fres[m5])
        m6 = mat == 6
        c[m6] = (env_r[m6] + spec_b[m6]) * 0.75
        m7 = mat == 7
        c[m7] = 0.012 * amb[m7] + env_r[m7] * 0.03 * fres[m7]
        m8 = mat == 8  # ホイール：5本スポークの明るい合金
        spoke = (np.cos(5 * ang[m8]) > 0.25) | (rr[m8] < 0.07) | (rr[m8] > CAR["rim"] - 0.025)
        rimc = amb[m8] * 0.35 + (env_r[m8] * 0.6 + spec_b[m8] * 0.5) * 0.7
        c[m8] = np.where(spoke[:, None], rimc, rimc * 0.04)
        m9 = mat == 9
        c[m9] = np.array([0.95, 0.97, 1.0]) * car.get("drl", 1.5)
        col[hit] = c

    # 床・壁に落ちる車の陰（夜は天井の照明から、昼は開口から）
    Wd, Hc, D = g["size"]
    t_s = np.full(len(d_w), np.inf)
    for axis, val in ((1, 0.0), (0, 0.0), (2, D), (0, Wd)):
        with np.errstate(divide="ignore", invalid="ignore"):
            tt = (val - cam.C[axis]) / d_w[:, axis]
        q = cam.C + d_w * tt[:, None]
        ok = (tt > 0) & (q[:, 0] > -0.01) & (q[:, 0] < Wd + 0.01) & (q[:, 1] > -0.01) & (q[:, 1] < Hc) \
            & (q[:, 2] > -0.3) & (q[:, 2] < D + 0.01)
        t_s = np.where(ok & (tt < t_s), tt, t_s)
    surf = np.isfinite(t_s) & ~hit
    st = 2 * ss  # 陰は滑らかなので粗い格子で計算して広げる
    grid = np.zeros((bh * ss, bw * ss), bool)
    grid[::st, ::st] = True
    sub = grid.ravel() & np.isfinite(t_s)
    shade = np.ones(len(d_w), np.float32)
    if sub.any():
        q_w = cam.C + d_w[sub] * t_s[sub, None]
        q_l = (q_w - T) @ Rw
        ao = np.clip(car_sdf(q_l) / 0.45, 0, 1) ** 0.8
        foot = _rect2(np.abs(q_l[:, 0]) - CAR["W"] / 2 + 0.15, np.abs(q_l[:, 2]) - CAR["L"] / 2 + 0.25, 0.3)
        ao = ao * (0.25 + 0.75 * np.clip(foot / 0.35 + 0.6, 0, 1))  # 車の真下ほど暗い
        lam = look["lamp"]
        lights = [(np.array(Lp), lam) for Lp in g["lights"]] + \
            [(np.array([xx, 1.1, -1.5]), (1 - lam) * 0.8) for xx in (0.5, 2.0, 3.5, 5.0)]
        vis, wsum = np.zeros(len(q_w)), 0.0
        for Lp, wt in lights:
            if wt <= 0:
                continue
            l = (Lp - q_w) @ Rw
            dist = np.linalg.norm(l, axis=-1)
            vis += wt * _soft_vis(q_l, l / dist[:, None], dist)
            wsum += wt
        vis /= max(wsum, 1e-6)
        amb_frac = g.get("ambient_frac", 0.4)
        img = np.ones((bh * ss, bw * ss), np.float32)
        img.ravel()[np.nonzero(sub)[0]] = (amb_frac + (1 - amb_frac) * vis) * (0.12 + 0.88 * ao)
        small = np.ascontiguousarray(img[::st, ::st])
        up = np.asarray(Image.fromarray(small).resize((bw * ss, bh * ss), Image.BILINEAR))
        shade = np.where(surf, up.ravel(), 1.0).astype(np.float32)

    def down(a):
        return a.reshape(bh, ss, bw, ss, *a.shape[1:]).mean((1, 3))

    cov = down(hit.astype(np.float32))
    colc = down(col) / np.maximum(cov, 1e-6)[..., None]
    return y0, y1, x0, x1, cov, colc, down(shade)


# ---------- 既存の木に葉を付ける ----------

def twig_lines(lum, w, length=0.0045):
    """細い線（小枝）の強さと向き。斑点のような壁の質感は、向きによらないので差し引く。"""
    hp = lum - _blur(lum, w * 0.0015)
    L = max(5.0, w * length)
    angs = np.arange(12) * np.pi / 12
    stack = []
    for th in angs:
        acc = np.zeros_like(hp)
        for t in np.linspace(-L / 2, L / 2, 9):
            acc += np.roll(hp, (int(round(t * np.sin(th))), int(round(t * np.cos(th)))), (0, 1))
        stack.append(np.abs(acc / 9))
    stack = np.stack(stack)
    k = stack.argmax(0)
    return stack.max(0) - np.median(stack, 0), angs[k]


def _leaf_poly(cx, cy, ln, wd, ang, S):
    ts = np.linspace(-0.5, 0.5, 7)
    prof = np.sin(np.pi * (ts + 0.5)) ** 0.8 * wd / 2
    pts = [(u * ln, q) for u, q in zip(ts, prof)] + [(u * ln, -q) for u, q in zip(ts[::-1][1:-1], prof[::-1][1:-1])]
    ca, sa = np.cos(ang), np.sin(ang)
    return [((cx + ca * u - sa * v) * S, (cy + sa * u + ca * v) * S) for u, v in pts]


LEAF_GREENS = np.array([[96, 136, 48], [112, 150, 56], [132, 166, 66], [84, 118, 46], [150, 178, 78], [104, 140, 64]], np.float32)


def render_foliage(src, out, sky, tree, look, seed=5, ss=3):
    """src：元の写真（sRGB 0〜1）、out：加工中の画像（線形）、sky：空の割合。
    写真の小枝を拾い、その枝に沿って葉を付ける。葉の明るさは、後ろの壁の明るさから決める。
    戻り値：(y0, y1, x0, x1, 不透明度, 色（線形）, 壁に落ちる影)。"""
    h, w = out.shape[:2]
    rng = np.random.default_rng(seed)
    poly = np.array(tree["crown"], float) * [w, h]
    m = int(0.02 * w)
    x0, y0 = np.floor(poly.min(0)).astype(int) - m
    x1, y1 = np.ceil(poly.max(0)).astype(int) + m
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    bw, bh = x1 - x0, y1 - y0
    im = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(im).polygon([(x - x0, y - y0) for x, y in poly], fill=255)
    mk = _blur(np.asarray(im, np.float32) / 255, w * 0.004)
    # 後ろ（空でない所）の明るさ：葉の明るさの基準
    reg = out[y0:y1, x0:x1] @ WTS
    nsky = sky[y0:y1, x0:x1] < 0.5
    bg = float(np.median(reg[nsky])) if nsky.any() else float(np.median(reg))
    # 小枝
    lum = src[y0:y1, x0:x1] @ WTS
    line, ang = twig_lines(lum, w)
    twig = (line > tree.get("twig_thr", 0.03)) & (mk > 0.5)
    ys, xs = np.nonzero(twig)
    top, bot = poly[:, 1].min() - y0, poly[:, 1].max() - y0
    rel = np.clip((ys - top) / (bot - top + 1e-6), 0, 1)
    wgt = (0.15 + 0.85 * (1 - rel) ** 1.2) * mk[ys, xs]  # 上の方ほど葉が多い
    n_anchor = min(len(xs), int(tree.get("anchors", 900)))
    pick = rng.choice(len(xs), n_anchor, replace=False, p=wgt / wgt.sum())
    leaf = w * tree.get("leaf", 0.0036)
    S = ss
    idx_img = Image.new("I", (bw * S, bh * S), 0)
    dr = ImageDraw.Draw(idx_img)
    pal = [np.zeros(3, np.float32)]
    chroma = (LEAF_GREENS / 255) ** 2.2
    chroma = chroma / (chroma @ WTS)[:, None]
    Ld = np.array(tree.get("sun", [0.45, -0.65, 0.6]), float)
    Ld /= np.linalg.norm(Ld)
    lamp = look["lamp"]
    day = 1 - min(1.0, lamp)
    warm = np.array([1.0, 0.72, 0.42], np.float32)
    # 房の中心のまわりで葉の向き（法線）を決める：樹冠をいくつかの房に分ける
    n_cl = int(tree.get("clusters", 30))
    cl = np.stack([xs[pick], ys[pick]], -1)[rng.choice(n_anchor, n_cl, replace=False)].astype(float)
    cl_r = w * tree.get("cluster", 0.012)
    order = np.argsort(rng.random(n_anchor))
    for j in order:
        ax_, ay_ = xs[pick[j]], ys[pick[j]]
        th = ang[ay_, ax_]
        u = np.array([np.cos(th), np.sin(th)])
        nvec = np.array([-u[1], u[0]])
        k = np.argmin(((cl - [ax_, ay_]) ** 2).sum(1))
        dvec = (np.array([ax_, ay_]) - cl[k]) / cl_r
        rr = min(1.0, float(np.hypot(*dvec)))
        nz = np.sqrt(max(0.0, 1 - rr ** 2))
        n_leaves = rng.integers(2, 5)
        for q in range(n_leaves):
            side = 1 if q % 2 else -1
            along = rng.uniform(-0.8, 0.8) * leaf
            pos = np.array([ax_, ay_]) + u * along + nvec * side * leaf * rng.uniform(0.35, 0.6)
            if not (0 <= pos[0] < bw and 0 <= pos[1] < bh) or mk[int(pos[1]), int(pos[0])] < 0.15:
                continue
            la = th + side * rng.uniform(0.6, 1.2) + 0.25  # 枝から斜めに出て、少し垂れる
            nrm = np.array([dvec[0] * 0.8, dvec[1] * 0.8, nz + 0.3]) + rng.normal(0, 0.45, 3)
            nrm /= np.linalg.norm(nrm)
            base = chroma[rng.integers(len(chroma))] * rng.uniform(0.85, 1.15)
            occl = 0.35 + 0.65 * (0.3 + 0.7 * nz)  # 房の内側ほど暗い
            sunlit = max(0.0, float(nrm @ Ld))
            skyl = 0.55 + 0.45 * max(0.0, -nrm[1])
            v_day = bg * (0.10 * skyl + 0.95 * sunlit * occl) * occl
            if sunlit > 0.55 and rng.random() < 0.2:  # 日に透ける葉は黄緑に明るく
                v_day *= 1.35
                base = base * np.array([1.08, 1.05, 0.7])
            rise = np.clip((pos[1] - top) / (bot - top + 1e-6), 0, 1)
            up = tree.get("uplight", 0.0) * lamp * (0.2 + 0.8 * max(0.0, nrm[1] + 0.2)) * (0.2 + 0.8 * rise ** 1.3)
            v_ngt = bg * (0.32 * skyl * occl)
            c = base * (v_day * day + v_ngt * (1 - day)) + base * warm * bg * up * 1.2 * occl
            pal.append(c.astype(np.float32))
            ln = leaf * rng.uniform(0.7, 1.25)
            dr.polygon(_leaf_poly(pos[0], pos[1], ln, ln * rng.uniform(0.34, 0.46), la, S), fill=len(pal) - 1)
    ids = np.asarray(idx_img, np.int64)
    pal = np.array(pal, np.float32)
    cov = (ids > 0).astype(np.float32)
    alpha = cov.reshape(bh, S, bw, S).mean((1, 3))
    col = pal[ids].reshape(bh, S, bw, S, 3).sum((1, 3)) / np.maximum(cov.reshape(bh, S, bw, S).sum((1, 3)), 1)[..., None]
    shadow = np.zeros_like(alpha)
    if tree.get("shadow") and day > 0:
        dx, dy = int(tree["shadow"][0] * w), int(tree["shadow"][1] * h)
        sh = np.zeros_like(alpha)
        sy0, sy1 = max(0, dy), min(bh, bh + dy)
        sx0, sx1 = max(0, dx), min(bw, bw + dx)
        sh[sy0:sy1, sx0:sx1] = alpha[sy0 - dy:sy1 - dy, sx0 - dx:sx1 - dx]
        shadow = _blur(sh, w * 0.002) * day
    return y0, y1, x0, x1, alpha, col, shadow
