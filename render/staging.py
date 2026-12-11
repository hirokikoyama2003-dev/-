#!/usr/bin/env python3
"""写真加工の演出（AI・API不使用）：既存の木に葉を付ける／ガレージをCGで描き直して車を置く。

grade.py の --with foliage,car から呼ぶ。設定は presets.json の photos.<写真>.grade.stage。
  camera  写真のカメラ。35mm換算の焦点距離と、ガレージの角（世界座標と画面の比率）、消失点から位置と向きを解く
          世界座標：ガレージの開口の左下が原点、開口に沿って右が x、上が y、奥が z（単位 m）
  garage  ガレージの内法 [幅, 天井高, 奥行]、開口の高さ、照明（rails：開口に平行なレールの奥行き z・高さ y・
          端から端 x・スポットの位置 spots・向き aim。spot：灯具の円筒の半径 r・長さ len・吊り棒 stem・
          光の芯と縁の半角 beam・縁の外の光 spill）、打放しの壁・天井（concrete）、レンズのまぶしさ（glare）、壁・床の色
  cars    車の一覧：車種（CAR_MODELS の gt＝低いスポーツカー / suv＝高級SUV は無ブランド。権利を確認した物件だけ
          911＝ポルシェ911 / q8＝アウディQ8 の実在車種）、中心の x・z、向き（yaw 度。
          0 で鼻先が通り側）、塗装の色（線形）と金属感、ブレーキキャリパーの色
  trees   葉を付ける木：樹冠の輪郭（画面の比率）、日の向き、壁に落ちる影のずれ
ガレージの開口の内側は、解いた寸法の箱（壁・床・天井）として描き直す：天井のスポットの光だまり、
開口からの外光、入隅の陰、車の影、磨いた床への車の映り込み、照明のレールと灯具（黒い円筒と、光るレンズ）、
打放しコンクリートの型枠の継ぎ目・セパレーターの穴（Pコン）・むら。
車はメッシュを持たない。丸めた箱や円柱を組み合わせた距離関数をレイマーチングで描き、
箱の照明と開口の外の明るさ（加工中の画像から測る）を映り込みと陰影に使う。実在車種の意匠は、ユーザーが権利を確認した物件でだけ使う。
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

# 車種ごとの寸法と形（m）。gt・suv は無ブランドの汎用形。911・q8 は実在車種（ポルシェ911〈992〉・アウディQ8）の
# 形と顔つき（エンブレムを含む）を写す：ユーザーが意匠・商標の権利を確認した物件だけで使う。ナンバーの文字は付けない
CAR_MODELS = {
    # 高級SUV：高い腰、太いCピラー、後ろへ下がる屋根
    "suv": dict(L=4.72, W=1.94, H=1.62, wb=2.86, track=1.66, wr=0.39, rim=0.29, tire_w=0.26,
                bot=0.34, ground=0.20, hood_f=0.86, hood_c=1.05, cowl=0.80, belt=1.05, deck=1.04,
                fender=0.02, haunch=0.03, nose_lean=0.33, plan_r=0.42, shoulder=0.88, tuck_lo=0.10, tuck_hi=0.14,
                ws_z=0.88, k_ws=2.05, back_z=2.25, k_back=1.35, roof_drop=0.17, roof_z0=0.1,
                cab_belt=0.84, cab_roof=0.60, mirror=(1.10, 0.66), b_pillar=True, clad=0.47, frame=0.05,
                hl=(0.80, 0.86, 0.52, 0.90), grille=(0.48, 0.74, 0.42, 0.37), intake=(0.34, 0.44, 0.72), metal=0.25),
    # 低く幅広いスポーツカー：短い前、中ほどの小さなキャビン、盛り上がった後輪まわり
    "gt": dict(L=4.56, W=1.94, H=1.20, wb=2.65, track=1.64, wr=0.35, rim=0.265, tire_w=0.27,
               bot=0.15, ground=0.11, hood_f=0.48, hood_c=0.80, cowl=0.36, belt=0.80, deck=0.92,
               fender=0.035, haunch=0.08, nose_lean=0.40, plan_r=0.32, shoulder=0.64, tuck_lo=0.06, tuck_hi=0.07,
               ws_z=0.40, k_ws=2.3, back_z=1.95, k_back=2.4, roof_drop=0.04, roof_z0=0.5,
               cab_belt=0.72, cab_roof=0.44, mirror=(0.88, 0.16), b_pillar=False, clad=0.19, frame=0.03,
               hl=(0.40, 0.45, 0.56, 0.88), grille=(0.16, 0.31, 0.40, 0.48), intake=(0.15, 0.40, 0.86), metal=1.0),
    # ポルシェ911（992）：低いボンネットより高く盛り上がる前のフェンダーと、そこに載る楕円のヘッドライト（4点のDRL）、
    # 上のグリルの無い顔、下の3つの空気取り入れ口、なだらかに尾まで下がるファストバック、張り出した後ろの腰
    "911": dict(L=4.52, W=1.85, H=1.30, wb=2.45, track=1.58, wr=0.35, rim=0.27, tire_w=0.27,
                bot=0.13, ground=0.11, hood_f=0.54, hood_c=0.80, cowl=0.30, belt=0.84, deck=0.96,
                fender=0.095, haunch=0.09, nose_lean=0.26, plan_r=0.46, shoulder=0.62, tuck_lo=0.09, tuck_hi=0.08,
                ws_z=0.30, k_ws=2.25, back_z=2.08, k_back=3.2, roof_drop=0.0, roof_z0=-0.45,
                cab_belt=0.70, cab_roof=0.50, mirror=(0.90, 0.16), b_pillar=False, clad=0.17, frame=0.03,
                hl=(0, 0, 0, 0), grille=(0, 0, 0, 0), intake=(0, 0, 0), metal=1.0, style="911", scoop=False,
                hl_oval=(0.655, 0.585, 0.125, 0.105), tail_lean=0.24, tail_h=0.42, hood_seam=(0.50, 0.40), nose_round=0.34, blister=(0.03, 0.06), wheel="twin"),
    # アウディQ8：大きな八角形のシングルフレームグリル（縦の桟と枠、上に4つの輪）、細い鋭いヘッドライト、
    # 角の大きな空気取り入れ口、クーペのように下がる屋根、張り出したタイヤの上（quattro ブリスター）
    "q8": dict(L=4.99, W=1.995, H=1.705, wb=2.995, track=1.68, wr=0.39, rim=0.29, tire_w=0.285,
               bot=0.30, ground=0.20, hood_f=0.97, hood_c=1.08, cowl=0.90, belt=1.10, deck=1.05,
               fender=0.035, haunch=0.04, nose_lean=0.28, plan_r=0.44, shoulder=0.90, tuck_lo=0.10, tuck_hi=0.14,
               ws_z=0.92, k_ws=1.95, back_z=2.32, k_back=1.0, roof_drop=0.30, roof_z0=-0.2,
               cab_belt=0.84, cab_roof=0.56, mirror=(1.14, 0.74), b_pillar=True, clad=0.30, frame=0.045,
               hl=(0, 0, 0, 0), grille=(0, 0, 0, 0), intake=(0, 0, 0), metal=0.25, style="q8", arch_trim=False, scoop=False,
               grille_poly=[(0.0, 0.935), (0.37, 0.935), (0.47, 0.84), (0.47, 0.56), (0.37, 0.41), (0.0, 0.41)],
               hl_poly=[(0.50, 0.905), (0.94, 0.935), (0.95, 0.895), (0.54, 0.835)],
               intake_poly=[(0.60, 0.66), (0.90, 0.70), (0.93, 0.30), (0.64, 0.27), (0.56, 0.36)], hood_seam=(0.86, 0.965),
               nose_round=0.27, blister=(0.045, 0.045)),
}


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


def _smax(a, b, k):
    """なめらかな交わり：面と面の稜線を半径 k ほどで丸める。"""
    return -_smin(-a, -b, k)


def _smax_all(fields, k):
    out = fields[0]
    for f in fields[1:]:
        out = _smax(out, f, k)
    return out


def _ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _cab_hw(y, M):
    return M["cab_belt"] - (M["cab_belt"] - M["cab_roof"]) * np.clip((y - M["belt"]) / (M["H"] - M["belt"]), 0, 1) ** 1.1


def _top(z, ax, M):
    """車体の上面の高さ（ボンネット・ベルトライン・後ろのデッキ）。"""
    L = M["L"]
    front = M["hood_c"] - (M["hood_c"] - M["hood_f"]) * np.clip((z - M["cowl"]) / (L / 2 - M["cowl"]), 0, 1) ** 1.6
    rear = M["belt"] + (M["deck"] - M["belt"]) * np.clip((M["cowl"] - 0.4 - z) / (L / 2), 0, 1) ** 0.8
    top = np.where(z > M["cowl"], front, np.minimum(M["hood_c"], M["belt"]) + 0 * z)
    top = np.where(z < M["cowl"] - 0.4, rear, top)
    top = top - 0.045 * (ax / 0.9) ** 2 * (z > M["cowl"])
    fender = M["fender"] * _ss(0.36, 0.80, ax) * _ss(0.0, 1.0, (z - M["cowl"] + 0.5) / 0.5)
    haunch = M["haunch"] * _ss(0.55, 0.85, ax) * _ss(-0.3, -0.9, z) * _ss(-L / 2 + 0.05, -L / 2 + 0.6, z)
    top = top + fender + haunch
    # タイヤの上は、タイヤハウスより必ず高く（低い車では前後のフェンダーが盛り上がる）
    rr = M["wr"] + 0.07 + 0.10
    for zw in (M["wb"] / 2, -M["wb"] / 2):
        arch = M["wr"] + np.sqrt(np.clip(rr * rr - (z - zw) ** 2, 0, None))
        hump = np.where(arch > top, arch, top)
        k = _ss(W_IN(M) - 0.12, W_IN(M) + 0.05, ax)
        top = top + (hump - top) * k
    return top


def W_IN(M):
    """タイヤハウスの内側の端（車の中心からの横の距離）。"""
    return (M["track"] - M["tire_w"]) / 2 - 0.03


def car_parts(p, M):
    L, W, H = M["L"], M["W"], M["H"]
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    ax = np.abs(x)
    hb = max(M["hood_c"], M["deck"]) + M["fender"] + M["haunch"] + 0.05
    body = _rbox(p - np.array([0, (M["bot"] + hb) / 2, 0]), (W / 2, (hb - M["bot"]) / 2, L / 2), 0.16)
    body = _smax(body, _rect2(ax - W / 2, np.abs(z) - L / 2, M["plan_r"]), 0.04)
    top = _top(z, ax, M)
    nose_y0 = M["bot"] + 0.15
    tn = (y - nose_y0) / (M["hood_f"] - nose_y0 + 1e-3)
    tn = np.minimum(0.5 * (tn + np.sqrt(tn * tn + 0.03)), 1.0)  # 立ち上がりの折れ目をなめらかに（細い映り込みの帯を作らない）
    nose = (z - (L / 2 - M["nose_lean"] * tn ** 1.4
                 - 0.04 * _ss(0.0, 1.0, (nose_y0 + 0.05 - y) / 0.15) - M.get("nose_round", 0.22) * (ax / 0.96) ** 2.5)) * 0.92
    tl, th = M.get("tail_lean", 0.06), M.get("tail_h", 0.30)  # 尾の上の丸み（911は大きく丸めて下げる）
    tail = (-z - (L / 2 - tl * np.clip((y - M["deck"] + th) / th, 0, 1) ** 1.6 - 0.15 * (ax / 0.96) ** 2.5)) * 0.95
    S = M["shoulder"]
    hw_b = W / 2 - np.where(y < S, M["tuck_lo"] * ((S - y) / 0.5) ** 2, M["tuck_hi"] * ((y - S) / 0.16) ** 2)
    bf, br = M.get("blister", (0.0, 0.0))
    if bf or br:  # タイヤの上の張り出し：ドアのあたりを細くし、前後のタイヤの上だけ全幅にする（面に抑揚が出る）
        near_f = _ss(1.0, 0.35, np.abs(z - M["wb"] / 2) / (M["wr"] + 0.45))
        near_r = _ss(1.0, 0.35, np.abs(z + M["wb"] / 2) / (M["wr"] + 0.45))
        band = _ss(M["clad"] - 0.10, M["clad"] + 0.08, y) * _ss(M["belt"] + 0.04, M["belt"] - 0.14, y)
        hw_b = hw_b - np.maximum(max(bf, br) - bf * near_f - br * near_r, 0) * band
    # 面と面の稜線は丸める（硬い折れ目があると、ゲームのCGのように見える）
    body = _smax_all([body, (y - top) * 0.9, nose, tail, (ax - hw_b) * 0.9], M.get("blend", 0.07))
    # 窓まわり
    zc = (M["ws_z"] - M["back_z"]) / 2
    cab = _rbox(p - np.array([0, (M["belt"] + H) / 2 + 0.02, zc]),
                (M["cab_belt"] + 0.05, (H - M["belt"]) / 2 + 0.06, (M["ws_z"] + M["back_z"]) / 2 + 0.05), 0.08)
    side = (ax - _cab_hw(y, M)) * 0.97
    k = M["k_ws"]
    wind = ((z - M["ws_z"]) + (y - M["belt"]) * k) / np.sqrt(1 + k * k)
    kb = M["k_back"]
    back = ((-z - M["back_z"]) + (y - M["belt"]) * kb) / np.sqrt(1 + kb * kb)
    roof = (y - (H - M["roof_drop"] * np.clip((-z - M["roof_z0"]) / 1.6, 0, 1) ** 1.3)) + 0.04 * np.clip(ax / 0.7, 0, 1) ** 2
    if M.get("style") == "911":  # 屋根からテールまで切れ目なく下がる一つの弧（ファストバック）
        zp = M["roof_z0"]
        arc = H - (H - M["deck"] + 0.02) * np.clip((zp - z) / (M["back_z"] + zp), 0, 1) ** 1.7
        roof = np.maximum(roof, y - arc + 0.09 * np.clip(ax / 0.55, 0, 1) ** 2)  # 屋根の断面も丸く
        back = np.full_like(back, -1.0)
    cab = _smax_all([cab, side, wind, back, roof], 0.035)
    shell = _smin(body, cab, 0.07)
    for zw in (M["wb"] / 2, -M["wb"] / 2):  # タイヤハウス
        arch = np.hypot(z - zw, y - M["wr"]) - (M["wr"] + 0.07)
        shell = _smax(shell, -np.maximum(arch, W_IN(M) - ax), 0.02)  # 縁を少し丸める
    my, mz = M["mirror"]
    # ドアミラー：丸い鏡の箱と、ドアへ付く細い腕
    shell = np.minimum(shell, _rbox(np.stack([ax - (W / 2 + 0.05), y - my, z - mz], -1), (0.10, 0.06, 0.065), 0.055))
    shell = _smin(shell, _rbox(np.stack([ax - (W / 2 - 0.04), y - my + 0.03, z - mz - 0.02], -1), (0.06, 0.018, 0.03), 0.015), 0.02)
    shell = np.minimum(shell, _rbox(p - np.array([0, M["ground"] + 0.10, 0]), (W / 2 - 0.12, 0.10, L / 2 - 0.35), 0.05))
    wheels = np.full(x.shape, 1e3)
    for zw in (M["wb"] / 2, -M["wb"] / 2):
        r2 = np.hypot(z - zw, y - M["wr"])
        wheels = np.minimum(wheels, _rect2(r2 - M["wr"], np.abs(ax - M["track"] / 2) - M["tire_w"] / 2, 0.05))
    return shell, wheels


def interior(p, M):
    """ガラス越しに見える車内：前の2脚の座席（背もたれ・座面・ヘッドレスト）、ダッシュボード、右ハンドル。
    戻り値：距離と種類（0 革 / 1 黒い樹脂）。局所座標（x 横・y 上・z 前）。"""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    b, wz = M["belt"], M["ws_z"]
    sx = min(0.40, M["cab_belt"] * 0.52)
    hz = wz - M.get("seat_back", 1.30)
    q = np.stack([np.abs(x) - sx, y, z], -1)
    th = np.radians(18)  # 背もたれは後ろへ倒れる
    yb, zb = y - (b - 0.08), z - hz
    a, c = yb * np.cos(th) - zb * np.sin(th), yb * np.sin(th) + zb * np.cos(th)
    back = _rbox(np.stack([q[..., 0], a, c], -1), (0.24, 0.30, 0.075), 0.07)
    head = _rbox(np.stack([q[..., 0], a - 0.40, c + 0.01], -1), (0.13, 0.09, 0.06), 0.055)
    cush = _rbox(q - np.array([0, b - 0.40, hz + 0.27]), (0.24, 0.07, 0.25), 0.06)
    leather = np.minimum.reduce([back, head, cush])
    dash = _rbox(p - np.array([0, b - 0.04, wz - 0.30]), (M["cab_belt"] - 0.04, 0.12, 0.30), 0.08)
    nw = np.array([0, np.sin(np.radians(25)), -np.cos(np.radians(25))])
    v = p - np.array([sx, b + 0.02, wz - 0.70])
    h = v @ nw
    rad = np.linalg.norm(v - h[..., None] * nw, axis=-1)
    wheel = np.hypot(rad - 0.18, h) - 0.022
    black = np.minimum(dash, wheel)
    return np.minimum(leather, black), (black < leather).astype(int)


def _interior_color(car, gar, pl, dl, steps=48):
    """ガラスに当たった光線を車内へ進め、座席・ダッシュボードの色（線形）を返す。屋根の下なので暗め。"""
    M = car.M
    n = len(pl)
    t = np.full(n, 0.02)
    hit = np.zeros(n, bool)
    alive = np.ones(n, bool)
    for _ in range(steps):
        a = np.nonzero(alive)[0]
        if not a.size:
            break
        dist, _ = interior(pl[a] + dl[a] * t[a, None], M)
        t[a] += dist * 0.9
        hit[a] |= dist < 0.003
        alive[a] = (dist >= 0.003) & (t[a] < 2.6)
    col = np.tile((gar.Eamb * 0.03).astype(np.float32), (n, 1))
    if hit.any():
        q = pl[hit] + dl[hit] * t[hit, None]
        nq = np.stack([interior(q + dd, M)[0] - interior(q - dd, M)[0] for dd in np.eye(3) * 0.004], -1)
        nq = nq / (np.linalg.norm(nq, axis=-1, keepdims=True) + 1e-9)
        _, kind = interior(q, M)
        Pw, nw = q @ car.Rw.T + car.T, nq @ car.Rw.T
        E = gar.Eamb * 0.6 + gar.ambient(Pw, nw) * 0.10
        alb = np.where((kind == 0)[:, None], car.trim, np.array([0.018, 0.018, 0.02], np.float32))
        col[hit] = alb * E * (0.55 + 0.45 * np.clip(nq[:, 1], 0, 1))[:, None]
    return col


def _poly_in(u, v, pts):
    """凸多角形の内側への距離（正が内側）。pts は右半分（u＝|x| ≥ 0）の頂点。中心線上の辺は境界にしない。"""
    pts = np.asarray(pts, float)
    cx, cy = pts.mean(0)
    d = np.full(np.shape(u), np.inf)
    for (xa, ya), (xb, yb) in zip(pts, np.roll(pts, -1, 0)):
        ex, ey = xb - xa, yb - ya
        ln = np.hypot(ex, ey)
        if ln < 1e-9 or (abs(xa) < 1e-9 and abs(xb) < 1e-9):
            continue
        nx, ny = -ey / ln, ex / ln
        if nx * (cx - xa) + ny * (cy - ya) < 0:
            nx, ny = -nx, -ny
        d = np.minimum(d, nx * (u - xa) + ny * (v - ya))
    return d


def _front_911(m, p, n, body, M):
    """ポルシェ911の顔：楕円のヘッドライトと4点のDRL、下の3つの空気取り入れ口と細い灯火、ボンネットのクレスト。"""
    L = M["L"]
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ax = np.abs(x)
    near = body & (z > L / 2 - 0.80)
    hx, hy, rx, ry = M["hl_oval"]
    u, v = (ax - hx) / rx, (y - hy) / ry
    e = np.sqrt(u * u + v * v)
    lamp = near & (n[:, 2] > 0.05) & (e < 1.0)
    m[near & (n[:, 2] > 0.05) & (e >= 1.0) & (e < 1.035)] = 2  # ライトの縁（細い見切り）
    m[lamp] = 4
    ang = np.arctan2(v, u)
    m[lamp & (e > 0.56) & (e < 0.70) & (np.abs(np.sin(2 * ang)) > 0.82)] = 9  # 4点のDRL
    m[lamp & (e < 0.30)] = 6  # 中のレンズ
    fr = body & (z > L / 2 - 0.60) & (n[:, 2] > 0.25)
    m[fr & (ax < 0.33) & (y > M["bot"] + 0.05) & (y < M["bot"] + 0.17)] = 3  # 中央の取り入れ口
    top_i = M["bot"] + 0.27 - (ax - 0.44) * 0.10
    side = fr & (ax > 0.44) & (ax < 0.83) & (y > M["bot"] + 0.04) & (y < top_i)
    m[side] = 3
    m[side & (np.abs(y - (M["bot"] + 0.14)) < 0.012)] = 2  # 横の桟
    m[fr & (ax > 0.47) & (ax < 0.80) & (np.abs(y - top_i - 0.025) < 0.008)] = 9  # 取り入れ口の上の細い灯火
    # ボンネットの先のクレスト（盾形の小さな金色）
    zc = L / 2 - M["nose_lean"] - 0.07
    t = np.clip((z - (zc - 0.035)) / 0.075, 0, 1)  # 0：後ろ（上の辺）〜1：前（下の先）
    crest = body & (n[:, 1] > 0.5) & (np.abs(z - zc) < 0.040) & (ax < 0.033 * (1 - 0.55 * t ** 2))
    m[crest] = 11


def _front_q8(m, p, n, body, M):
    """アウディQ8の顔：八角形のシングルフレームグリル（枠・縦の桟・4つの輪）、細いヘッドライト、角の取り入れ口。"""
    L = M["L"]
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ax = np.abs(x)
    fr = body & (z > L / 2 - 0.70) & (n[:, 2] > 0.20)
    gd = _poly_in(ax, y, M["grille_poly"])
    g = fr & (gd > 0)
    m[g] = 3
    m[g & (gd > 0.03) & (np.abs(np.mod(x + 0.03, 0.062) - 0.031) < 0.0065)] = 12  # 縦の桟
    m[g & (gd < 0.024)] = 12  # 枠
    gtop = max(q[1] for q in M["grille_poly"])
    yc = gtop - 0.085
    rings = np.zeros(len(p), bool)
    for xc in (-0.093, -0.031, 0.031, 0.093):
        rings |= np.abs(np.hypot(x - xc, y - yc) - 0.044) < 0.0065
    m[g & rings] = 6
    hd = _poly_in(ax, y, M["hl_poly"])
    hl = body & (z > L / 2 - 0.80) & (n[:, 2] > 0.05) & (hd > 0)
    m[body & (z > L / 2 - 0.80) & (n[:, 2] > 0.05) & (hd <= 0) & (hd > -0.010)] = 2
    m[hl] = 4
    # DRL：下の縁に沿った細い光の線（区切りのある）
    m[hl & (hd < 0.014) & (np.mod(ax, 0.034) < 0.026) & (y < 0.90)] = 9
    idd = _poly_in(ax, y, M["intake_poly"])
    it = fr & (idd > 0)
    m[it] = 3
    m[it & (np.abs(y - 0.48 - (ax - 0.6) * 0.1) < 0.016)] = 12  # 横のブレード
    m[fr & (ax < 0.40) & (y > M["bot"] - 0.04) & (y < M["bot"] + 0.03)] = 12  # 下のアンダーガード（銀）


def car_materials(p, n, is_wheel, M):
    """0 塗装 / 1 ガラス / 2 黒い樹脂 / 3 グリル / 4 ヘッドライト / 5 テールランプ / 6 メッキ / 7 タイヤ / 8 ホイール / 9 LED /
    10 奥まった黒 / 11 金色のエンブレム / 12 つや消しの銀"""
    L, W = M["L"], M["W"]
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ax = np.abs(x)
    m = np.zeros(len(p), int)
    body = ~is_wheel
    hw = _cab_hw(y, M)
    band = body & (y > M["belt"] + 0.005) & (y < M["H"] - 0.05)

    def dlo(mg):
        a_line = M["ws_z"] - (y - M["belt"]) * M["k_ws"]
        r_line = -M["back_z"] + (y - M["belt"]) * M["k_back"]
        sd = band & (n[:, 0] ** 2 > 0.35) & (z < a_line - 0.12 - mg) & (z > r_line + 0.14 + mg) \
            & (y > M["belt"] + 0.02 + mg) & (y < M["H"] - 0.10 - mg)
        if M["b_pillar"]:
            sd &= np.abs(z + 0.45) > 0.05 + mg
        fr = band & (n[:, 2] > 0.30) & (ax < hw - 0.08 - mg) & (y < M["H"] - 0.09 - mg)
        re = band & (n[:, 2] < -0.30) & (ax < hw - 0.13 - mg) & (y > M["belt"] + 0.05 + mg) & (y < M["H"] - 0.12 - mg)
        return sd | fr | re
    m[dlo(-M["frame"])] = 2  # ガラスのまわりの黒い縁
    m[dlo(0.0)] = 1
    m[body & (y < M["clad"])] = 2
    style = M.get("style")
    if M.get("arch_trim", M["clad"] > 0.3):  # SUV：タイヤまわりの黒い縁
        arch = np.zeros(len(p), bool)
        for zw in (M["wb"] / 2, -M["wb"] / 2):
            arch |= np.hypot(z - zw, y - M["wr"]) < M["wr"] + 0.14
        m[body & arch & (ax > W / 2 - 0.15) & (y < M["belt"] - 0.05)] = 2
    if M.get("scoop", M["clad"] <= 0.3):  # スポーツカー：ドアの後ろの、えぐれた空気取り入れ口
        m[body & (n[:, 0] ** 2 > 0.4) & (z > -1.02 + (y - 0.3) * 0.9) & (z < -0.62 + (y - 0.3) * 0.25)
          & (y > 0.32) & (y < 0.60)] = 10
    if style == "911":
        _front_911(m, p, n, body, M)
    elif style == "q8":
        _front_q8(m, p, n, body, M)
    else:  # 汎用の顔：グリル・取り入れ口・ヘッドライト
        front = body & (z > L / 2 - 0.45) & (n[:, 2] > 0.25)
        g0, g1, gb, gt = M["grille"]
        gw = gb + (gt - gb) * np.clip((y - g0) / (g1 - g0), 0, 1)
        m[front & (ax < gw + 0.02) & (y > g0 - 0.015) & (y < g1 + 0.015) & (M["clad"] > 0.3)] = 6  # SUV のグリル枠
        m[front & (ax < gw) & (y > g0) & (y < g1)] = 3
        i0, i1, ix = M["intake"]
        if ix > 0:
            m[front & (ax > gw + 0.06) & (ax < ix) & (y > i0) & (y < i1)] = 3
        h0, h1, hx0, hx1 = M["hl"]
        slope = (ax - hx0) * 0.07
        m[front & (ax > hx0) & (ax < hx1) & (y > h0 + slope) & (y < h1 + slope * 0.8)] = 4
        m[front & (ax > hx0 + 0.02) & (ax < hx1 - 0.03) & (y > h1 + slope * 0.8 - 0.016) & (y < h1 + slope * 0.8 - 0.002)] = 9
    rear = body & (z < -L / 2 + 0.30) & (n[:, 2] < -0.30)
    if style:  # 端から端までつながる細いテールランプ
        m[rear & (ax < W / 2 - 0.08) & (np.abs(y - M["deck"] + 0.08) < 0.022)] = 5
    else:
        m[rear & (ax > 0.40) & (y > M["deck"] - 0.13) & (y < M["deck"] - 0.03)] = 5
        m[rear & (ax <= 0.40) & (np.abs(y - M["deck"] + 0.07) < 0.015)] = 5
    if M["clad"] > 0.3 and not style:
        m[body & (np.abs(y - M["belt"]) < 0.012) & (n[:, 0] ** 2 > 0.4)] = 6
    seam = body & (m == 0) & (y > M["clad"] + 0.02) & (y < M["belt"] - 0.01) & (n[:, 0] ** 2 > 0.5) & (
        (np.abs(z - (M["ws_z"] - 0.10)) < 0.005) | (np.abs(z + 0.45) < 0.005) | (np.abs(z + 1.55) < 0.005) * M["b_pillar"])
    m[seam] = 2
    if M.get("hood_seam"):  # ボンネットの見切り線：両脇の線と、前の端の線
        xs_, yf = M["hood_seam"]
        zc = M["cowl"] + 0.05
        u = np.clip((z - zc) / (L / 2 - zc), 0, 1)
        sd_line = body & (m == 0) & (z > zc) & (y > yf) & (n[:, 1] > 0.2) & (np.abs(ax - (xs_ - 0.07 * u ** 2)) < 0.0045)
        fr_line = body & (m == 0) & (z > L / 2 - 0.9) & (ax < xs_ - 0.07 * u ** 2) & (n[:, 2] > 0.2) & (np.abs(y - yf) < 0.0045)
        m[sd_line | fr_line] = 10
    zw = np.where(z > 0, M["wb"] / 2, -M["wb"] / 2)
    rr = np.hypot(z - zw, y - M["wr"])
    radial = (n[:, 1] * (y - M["wr"]) + n[:, 2] * (z - zw)) / (rr + 1e-6)
    m[body & (rr < M["wr"] + 0.09) & (radial < -0.3) & (ax < W / 2 - 0.01)] = 10  # タイヤハウスの奥（黒）
    m[is_wheel] = 7
    m[is_wheel & (rr < M["rim"]) & (ax > M["track"] / 2 - 0.02)] = 8
    return m, rr, np.arctan2(y - M["wr"], z - zw)


class Car:
    def __init__(self, cfg):
        self.M = dict(CAR_MODELS[cfg.get("model", "suv")])
        self.M.update(cfg.get("dims", {}))
        yaw = np.radians(cfg.get("yaw", 0.0))
        ca, sa = np.cos(yaw), np.sin(yaw)
        self.Rw = np.array([[-ca, 0, -sa], [0, 1, 0], [sa, 0, -ca]])   # 局所 → 世界（yaw 0 で鼻先が -z）
        self.T = np.array([cfg["x"], 0.0, cfg["z"]])
        self.paint = np.array(cfg.get("color", [0.5, 0.5, 0.5]), np.float32)
        self.metal = cfg.get("metal", self.M["metal"])
        self.drl = cfg.get("drl", 1.5)
        self.caliper = np.array(cfg.get("caliper", [0.0, 0.0, 0.0]), np.float32)
        self.trim = np.array(cfg.get("trim", self.M.get("trim", [0.30, 0.16, 0.08])), np.float32)  # 座席の革の色（線形）
        M = self.M
        self.half = np.array([M["W"] / 2 + 0.2, M["H"] + 0.05, M["L"] / 2 + 0.08])

    def local(self, P):
        return (P - self.T) @ self.Rw

    def sdf(self, P):
        s, wh = car_parts(self.local(P), self.M)
        return np.minimum(s, wh)

    def aabb_hit(self, o, d, tmax):
        """光線が車の外接箱を通るか（局所座標で判定）。"""
        ol, dl = self.local(o), d @ self.Rw
        lo = np.array([-self.half[0], -0.05, -self.half[2]])
        hi = self.half
        with np.errstate(divide="ignore", invalid="ignore"):
            t1, t2 = (lo - ol) / dl, (hi - ol) / dl
        tn = np.nanmax(np.minimum(t1, t2), -1)
        tf = np.nanmin(np.maximum(t1, t2), -1)
        return (tf >= np.maximum(tn, 0)) & (tn < tmax), np.maximum(tn, 0)


def scene_sdf(cars, P):
    d = np.full(len(P), 1e3)
    idx = np.zeros(len(P), int)
    for i, c in enumerate(cars):
        di = c.sdf(P)
        idx = np.where(di < d, i, idx)
        d = np.minimum(d, di)
    return d, idx


def _march(cars, o, d, tmax, eps=0.0012, n_steps=150):
    """車への光線（世界座標）。外接箱を通らない光線は進めない。戻り値：t、当たったか。"""
    n = len(d)
    t = np.full(n, np.inf)
    hit = np.zeros(n, bool)
    cand = np.zeros(n, bool)
    t0 = np.full(n, np.inf)
    for c in cars:
        hb, tn = c.aabb_hit(o, d, tmax)
        cand |= hb
        t0 = np.where(hb, np.minimum(t0, tn), t0)
    idx = np.nonzero(cand)[0]
    if not idx.size:
        return t, hit
    oo = o[idx] if o.ndim == 2 else np.broadcast_to(o, (len(idx), 3))
    dd, tt, tm = d[idx], t0[idx].copy(), tmax[idx] if np.ndim(tmax) else np.full(len(idx), tmax)
    alive = np.ones(len(idx), bool)
    hh = np.zeros(len(idx), bool)
    for _ in range(n_steps):
        a = np.nonzero(alive)[0]
        if not a.size:
            break
        dist, _ = scene_sdf(cars, oo[a] + dd[a] * tt[a, None])
        tt[a] += dist * 0.92
        hh[a] |= dist < eps
        alive[a] = (dist >= eps) & (tt[a] < tm[a])
    t[idx] = np.where(hh, tt, np.inf)
    hit[idx] = hh
    return t, hit


def _soft_vis(cars, p, l_dir, l_dist, k=8.0, steps=26):
    """点 p から光の方向へ進み、車にどれだけ遮られるか（0〜1）。"""
    res = np.ones(len(p))
    t = np.full(len(p), 0.03)
    for _ in range(steps):
        hh, _ = scene_sdf(cars, p + l_dir * t[:, None])
        live = t < l_dist
        res = np.where(live, np.minimum(res, k * np.clip(hh, 0, None) / t), res)
        t = t + np.clip(hh, 0.02, 0.4)
        if not live.any():
            break
    return np.clip(res, 0, 1)


# ---------- CGのガレージ（写真から解いた寸法の箱を描き直す） ----------

def _lin(srgb):
    return (np.array(srgb, np.float32) / 255) ** 2.2


def _hash2(i, j, seed):
    """格子点ごとに決まった 0〜1 の値。"""
    h = (i * 374761393 + j * 668265263 + seed * 2654435761) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def _vnoise(u, v, seed):
    i, j = np.floor(u), np.floor(v)
    fu, fv = u - i, v - j
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
    i, j = i.astype(np.int64), j.astype(np.int64)
    a, b, c, d = _hash2(i, j, seed), _hash2(i + 1, j, seed), _hash2(i, j + 1, seed), _hash2(i + 1, j + 1, seed)
    return (a + (b - a) * fu) * (1 - fv) + (c + (d - c) * fu) * fv


def _fbm(u, v, seed, octaves=4):
    s, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        s = s + amp * _vnoise(u * 2 ** o, v * 2 ** o, seed + 31 * o)
        tot += amp
        amp *= 0.5
    return s / tot


class Garage:
    """ガレージの箱（壁・床・天井）と天井のスポット、開口からの外光。明るさは線形。"""

    def __init__(self, g, env, look):
        self.Wd, self.Hc, self.D = g["size"]
        self.Ho = g["opening_h"]
        sp = g.get("spot", {})
        self.sp_r, self.sp_len, self.sp_stem = sp.get("r", 0.032), sp.get("len", 0.15), sp.get("stem", 0.06)
        self.beam = np.radians(sp.get("beam", [22, 78]))  # 光の芯の半角と、光の縁の半角
        self.spill = sp.get("spill", 0.0)  # 縁の外へこぼれる光
        self.rails = []
        if g.get("rails"):  # 開口に平行なレールと、そこに吊るしたスポット（向きはレールごと）
            Ls, Ds = [], []
            for r in g["rails"]:
                aim = np.array(r.get("aim", [0.0, -1.0, 0.0]), float)
                aim /= np.linalg.norm(aim)
                self.rails.append((r["x"][0], r["x"][1], r["y"], r["z"]))
                for x in r["spots"]:
                    Ls.append(np.array([x, r["y"] - self.sp_stem, r["z"]]) + aim * self.sp_len)
                    Ds.append(aim)
            self.lights, self.sdirs = np.array(Ls), np.array(Ds)
        else:  # 灯具の位置の一覧と共通の向き（レールは灯具の上に1本）
            self.lights = np.array(g["lights"], float)
            sd = np.array(g.get("spot_dir", [0.0, -1.0, -0.30]), float)
            self.sdirs = np.repeat((sd / np.linalg.norm(sd))[None], len(self.lights), 0)
            top = self.lights - self.sdirs * self.sp_len
            self.rails.append((top[:, 0].min() - 0.5, top[:, 0].max() + 0.5, top[:, 1].mean() + self.sp_stem, top[:, 2].mean()))
        self.texture = g.get("concrete", False)
        self.env = env
        self.night = look["lamp"] >= 0.5
        self.day = 1 - min(1.0, look["lamp"])
        lamp = 0.65 + 0.35 * look["lamp"]
        target = g.get("pool", 0.55 if self.night else 0.40)  # スポットの真下の床の明るさ
        self.alb = {"wall": _lin(g.get("wall_color", [206, 200, 190])), "floor": _lin(g.get("floor_color", [178, 174, 168])),
                    "ceil": _lin(g.get("ceil_color", [214, 210, 204]))}
        self.I = target * (self.lights[0, 1] ** 2) / float(self.alb["floor"] @ WTS) * lamp * np.array([1.0, 0.80, 0.58], np.float32)
        out = (env["street"] * 0.6 + env["sky_lo"] * 0.4)
        self.Lout = out * (0.25 if self.night else 0.45)  # 建物の下なので、昼でも外より暗い
        self.Eamb = self.I * 0.030 * len(self.lights) / 5 + self.Lout * 0.45
        ys, xs = np.meshgrid([0.4, 1.2, 2.0], np.linspace(0.5, self.Wd - 0.5, 5))
        self.osamp = np.stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)], -1)  # 開口の上の点（外光の代表）
        self.oarea = self.Wd * self.Ho / len(self.osamp)

    def cone(self, ldir, i):
        """i 番目のスポットの配光：芯から縁へなだらかに落ち、縁の外へ少しこぼれる。"""
        c = (-ldir) @ self.sdirs[i]
        core = _ss(np.cos(self.beam[1]), np.cos(self.beam[0]), c) ** 1.6
        return core + self.spill * _ss(0.0, np.cos(self.beam[1]), c) * (1 - core)

    def E_spots(self, P, n, vis=None):
        E = np.zeros((len(P), 3), np.float32)
        for i, Lp in enumerate(self.lights):
            l = Lp - P
            d2 = (l ** 2).sum(-1)
            ld = l / np.sqrt(d2)[:, None]
            e = np.clip((n * ld).sum(-1), 0, 1) * self.cone(ld, i) / np.maximum(d2, 0.8)
            if vis is not None:
                e = e * vis[i]
            E += e[:, None] * self.I
        return E

    def E_out(self, P, n, vis=None):
        """開口からの外光（開口を小さな面光源の集まりとみなす）。"""
        f = np.zeros(len(P))
        for j, S in enumerate(self.osamp):
            l = S - P
            d2 = np.maximum((l ** 2).sum(-1), 0.04)
            ld = l / np.sqrt(d2)[:, None]
            e = np.clip((n * ld).sum(-1), 0, 1) * np.clip(-ld[:, 2], 0, 1) / (np.pi * d2) * self.oarea
            if vis is not None:
                e = e * vis[j]
            f += e
        return f[:, None] * self.Lout * np.pi

    def corner_ao(self, P):
        """面と面の入隅を少し暗くする（2番目に近い面までの距離で決める）。"""
        ds = np.sort(np.stack([P[:, 0], self.Wd - P[:, 0], P[:, 1], self.Hc - P[:, 1], self.D - P[:, 2]], -1), -1)
        return (1 - 0.32 * np.exp(-np.clip(ds[:, 1], 0, None) / 0.28))[:, None]

    def trace(self, P, d):
        """箱の内側の面に当たる距離・位置・法線・種類（0 壁 / 1 床 / 2 天井 / 3 開口の外 / 4 開口の上の梁）。"""
        big = 1e9
        with np.errstate(divide="ignore", invalid="ignore"):
            tx = np.where(d[:, 0] > 0, (self.Wd - P[:, 0]) / d[:, 0], -P[:, 0] / d[:, 0])
            ty = np.where(d[:, 1] > 0, (self.Hc - P[:, 1]) / d[:, 1], -P[:, 1] / d[:, 1])
            tz = np.where(d[:, 2] > 0, (self.D - P[:, 2]) / d[:, 2], -P[:, 2] / d[:, 2])
        tx, ty, tz = (np.where(np.isfinite(t) & (t > 1e-5), t, big) for t in (tx, ty, tz))
        t = np.minimum.reduce([tx, ty, tz])
        hit = P + d * t[:, None]
        nrm = np.zeros_like(P)
        kind = np.zeros(len(P), int)
        is_x = t == tx
        is_y = (t == ty) & ~is_x
        is_z = (t == tz) & ~is_x & ~is_y
        nrm[is_x, 0] = -np.sign(d[is_x, 0])
        nrm[is_y, 1] = -np.sign(d[is_y, 1])
        nrm[is_z, 2] = -np.sign(d[is_z, 2])
        kind[is_y & (d[:, 1] < 0)] = 1
        kind[is_y & (d[:, 1] > 0)] = 2
        front = is_z & (d[:, 2] < 0)
        kind[front] = 3
        kind[front & (hit[:, 1] > self.Ho)] = 4
        return t, hit, nrm, kind

    def outside(self, d):
        e = self.env
        el = d[:, 1] / (np.hypot(d[:, 0], d[:, 2]) + 1e-6)
        sky = e["sky_lo"] + (e["sky_hi"] - e["sky_lo"]) * np.clip((el - 0.3) / 0.5, 0, 1)[:, None]
        sky = sky * 0.3 + (sky @ WTS)[:, None] * 0.7
        street = e["street"] * ((0.35 if self.night else 0.6) + 0.4 * np.clip(-el * 3, 0, 1))[:, None]
        if self.night:
            street = street * 0.4 + self.I * 0.02
        houses = e["street"] * (0.15 if self.night else 0.6) + e["sky_lo"] * 0.05
        k1 = np.clip((el + 0.02) / 0.06, 0, 1)[:, None]
        k2 = np.clip((el - 1.1) / 0.3, 0, 1)[:, None]
        o = street * (1 - k1) + houses * k1
        return o * (1 - k2) + sky * k2

    def concrete(self, hit, nrm, kind):
        """打放しコンクリートのむら（albedo に掛ける係数）：型枠（910×1820）の継ぎ目と板ごとの色の差、
        セパレーターの穴（Pコン。壁だけ）、細かなしみ、天井の白い析出のむら。床は細かなむらだけ。"""
        back = np.abs(nrm[:, 2]) > 0.5
        flat = (kind == 1) | (kind == 2)
        u = np.where(flat | back, hit[:, 0], hit[:, 2])
        v = np.where(flat, hit[:, 2], hit[:, 1])
        wall, ceil, floor = kind == 0, kind == 2, kind == 1
        conc = wall | ceil
        pu, pv = u / 0.91, v / 1.82
        joint = np.minimum(np.abs(pu - np.round(pu)) * 0.91, np.abs(pv - np.round(pv)) * 1.82)
        f = 1 - conc * 0.09 * np.exp(-(joint / 0.005) ** 2)
        f += conc * 0.06 * (_hash2(np.floor(pu).astype(np.int64), np.floor(pv).astype(np.int64), 3) - 0.5)
        f += (conc * 0.10 + floor * 0.05) * (_fbm(u * 2.5, v * 2.5, 11) - 0.5)
        cu, cv = u / 0.455 + 0.5, v / 0.6 + 0.5
        hole = np.hypot((cu - np.floor(cu) - 0.5) * 0.455, (cv - np.floor(cv) - 0.5) * 0.6)
        f -= wall * 0.22 * np.exp(-(hole / 0.012) ** 4)
        f += ceil * 0.12 * _ss(0.55, 0.78, _fbm(u * 0.9 + 7, v * 1.6, 29))
        return np.clip(f, 0.5, 1.4).astype(np.float32)

    def surface(self, hit, nrm, kind, vis_s=None, vis_o=None, ao=None):
        alb = np.where((kind == 1)[:, None], self.alb["floor"], np.where((kind == 2)[:, None], self.alb["ceil"], self.alb["wall"]))
        if self.texture:
            alb = alb * self.concrete(hit, nrm, kind)[:, None]
        E = self.E_spots(hit, nrm, vis_s) + self.E_out(hit, nrm, vis_o)
        amb = self.Eamb * self.corner_ao(hit)
        if ao is not None:
            amb = amb * ao[:, None]
        return alb * (E + amb)

    def fixture_hit(self, o, d, tmax):
        """照明のレール（開口に平行な黒い棒）・天井から吊る細い棒・吊り棒・灯具（黒い円筒）と、灯具の先のレンズに
        当たる光線。o は1点でも光線ごとでもよい。戻り値：(距離, 種類〔0 なし / 1 黒い器具 / 2 レンズ / 3 レンズの縁〕, 法線)。"""
        n = len(d)
        best = np.broadcast_to(np.asarray(tmax, float), (n,)).copy()
        kind = np.zeros(n, np.int8)
        nrm = np.zeros((n, 3))
        O = np.broadcast_to(np.asarray(o, float), d.shape)

        def cyl(c0, ax, r, length):
            w = O - c0
            da, wa = d @ ax, w @ ax
            dp, wp = d - da[:, None] * ax, w - wa[:, None] * ax
            A, B, C = (dp * dp).sum(-1), 2 * (dp * wp).sum(-1), (wp * wp).sum(-1) - r * r
            disc = B * B - 4 * A * C
            ok = (disc > 0) & (A > 1e-12)
            t = (-B - np.sqrt(np.where(ok, disc, 0))) / (2 * np.where(ok, A, 1))
            sa = wa + t * da
            hit = ok & (t > 1e-4) & (sa >= 0) & (sa <= length) & (t < best)
            if hit.any():
                best[hit] = t[hit]
                kind[hit] = 1
                nrm[hit] = (wp[hit] + t[hit, None] * dp[hit]) / r

        def lens(c0, aim, r):
            da = d @ aim
            t = ((c0 - O) @ aim) / np.where(np.abs(da) > 1e-9, da, 1e-9)
            rr = np.linalg.norm(O + d * t[:, None] - c0, axis=-1)
            hit = (da < 0) & (t > 1e-4) & (rr < r) & (t < best)
            if hit.any():
                best[hit] = t[hit]
                kind[hit] = np.where(rr[hit] < r * 0.72, 2, 3)
                nrm[hit] = aim

        up = np.array([0.0, 1.0, 0.0])
        for x0, x1, y, z in self.rails:
            cyl(np.array([x0, y, z]), np.array([1.0, 0.0, 0.0]), 0.017, x1 - x0)
            if y < self.Hc - 0.03:
                for xh in np.linspace(x0 + 0.15, x1 - 0.15, max(2, int((x1 - x0) / 1.6) + 1)):
                    cyl(np.array([xh, y, z]), up, 0.004, self.Hc - y)
        for Lp, aim in zip(self.lights, self.sdirs):
            top = Lp - aim * self.sp_len
            cyl(Lp, -aim, self.sp_r, self.sp_len)
            cyl(top, up, 0.011, self.sp_stem)
            lens(Lp, aim, self.sp_r * 0.97)
        return best, kind, nrm

    def shade_fixture(self, P, n, d):
        """黒い粉体塗装の器具：ほとんど光を返さず、斜めから見た縁にだけ周りがにぶく映る。"""
        r = d - 2 * (d * n).sum(-1, keepdims=True) * n
        ndv = np.clip(-(d * n).sum(-1), 0, 1)[:, None]
        fres = 0.04 + 0.96 * (1 - ndv) ** 5
        env = self.radiance(P + n * 0.003, r)
        return 0.035 * self.ambient(P, n) + env * (0.04 + 0.5 * fres)

    def radiance(self, P, d, cars=None):
        """映り込み用：点 P から方向 d に見えるもの。照明のレールと灯具も映す。
        cars を渡すと、車のまわりの床を車の陰で暗くする（車体の下の方に、暗い床がくっきり映る）。"""
        t, hit, nrm, kind = self.trace(P, d)
        out = self.surface(hit, nrm, kind)
        o = kind == 3
        out[o] = self.outside(d[o])
        out[kind == 4] = self.alb["wall"] * self.Eamb * 0.6
        if cars:
            fl = np.nonzero(kind == 1)[0]
            if fl.size:
                sd, _ = scene_sdf(cars, hit[fl] + np.array([0, 0.05, 0]))
                out[fl] *= (0.10 + 0.90 * np.clip(sd / 0.9, 0, 1) ** 0.7)[:, None]
        _, kf, _ = self.fixture_hit(P, d, t)
        out[kf == 1] = self.Eamb * 0.02
        out[kf == 2] = self.I * 3.0
        out[kf == 3] = self.I * 0.6
        return out

    def glints(self, P, r, n, shin):
        s = np.zeros((len(P), 3), np.float32)
        for Lp in self.lights:
            l = Lp - P
            d2 = (l ** 2).sum(-1)
            ld = l / np.sqrt(d2)[:, None]
            rl = np.clip((r * ld).sum(-1), 0, 1)
            s += (rl ** shin * (shin + 2) / 8 / np.maximum(d2, 0.8) * ((n * ld).sum(-1) > 0))[:, None] * self.I * 0.25
        return s

    def ambient(self, P, n):
        return self.E_spots(P, n) + self.E_out(P, n) + self.Eamb


def measure_env(out, sky_alpha, cfg, look):
    """加工中の画像（線形）から、開口の外（路面・空）の明るさを測る。"""
    h, w = out.shape[:2]

    def med(mask):
        px = out[mask]
        if not len(px):
            return np.zeros(3, np.float32)
        lum = px @ WTS
        lo, hi = np.percentile(lum, [35, 75])
        return px[(lum >= lo) & (lum <= hi)].mean(0).astype(np.float32)

    yy = np.arange(h)[:, None] / h
    street = med(_mask((h, w), [cfg["road"]], 0) > 0.5) if cfg.get("road") else np.full(3, 0.1, np.float32)
    sky = sky_alpha > 0.9
    rows = np.nonzero(sky.any(1))[0]
    if len(rows):
        r0, r1 = rows[0] / h, rows[-1] / h
        sky_hi = med(sky & (yy < r0 + (r1 - r0) * 0.3))
        sky_lo = med(sky & (yy > r0 + (r1 - r0) * 0.7))
    else:
        sky_hi = sky_lo = street * 2
    return dict(street=street, sky_hi=sky_hi, sky_lo=sky_lo)


# ---------- 車とガレージを描く ----------

def shade_cars(cars, gar, P, d):
    """車の表面の色（線形）。P：当たった点（世界）、d：光線の向き。"""
    _, ci = scene_sdf(cars, P)
    col = np.zeros((len(P), 3), np.float32)
    for k, car in enumerate(cars):
        sel = ci == k
        if not sel.any():
            continue
        M = car.M
        p = car.local(P[sel])
        e = 0.003
        n = np.stack([car.sdf(P[sel] + dd) - car.sdf(P[sel] - dd) for dd in np.eye(3) * e], -1)
        n = n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9)   # 世界の法線
        nl = n @ car.Rw
        v = -d[sel]
        shell, wheels = car_parts(p, M)
        mat, rr, ang = car_materials(p, nl, wheels < shell, M)
        r = 2 * (n * v).sum(-1, keepdims=True) * n - v
        ndv = np.clip((n * v).sum(-1), 0, 1)[:, None]
        fres = 0.05 + 0.95 * (1 - ndv) ** 5
        Pw = P[sel]
        ao = np.ones(len(p))
        for j, dd in enumerate((0.02, 0.06, 0.14, 0.28, 0.5)):
            sd, _ = scene_sdf(cars, Pw + n * dd)
            ao -= np.clip(dd - sd, 0, None) / dd * 0.16 * (0.75 ** j)
        ao = (np.clip(ao, 0.2, 1) * (0.55 + 0.45 * np.clip(Pw[:, 1] / 0.5, 0, 1)))[:, None]
        env_r = gar.radiance(Pw + n * 0.01, r, cars)
        amb = gar.ambient(Pw, n) * ao
        sb = gar.glints(Pw, r, n, 40)
        sc = gar.glints(Pw, r, n, 900)
        c = np.zeros((len(p), 3), np.float32)
        paint, mt = car.paint, car.metal
        m0 = mat == 0
        flake = paint * (0.45 + 0.55 * ndv[m0])
        c[m0] = (paint * (0.80 * (1 - mt) + 0.10 * mt) * amb[m0]
                 + (env_r[m0] * 0.40 + sb[m0] * 1.5) * flake * mt * (0.3 + 0.7 * ao[m0])
                 + (env_r[m0] + sc[m0]) * fres[m0] * (0.6 + 0.4 * ao[m0]))
        m1 = mat == 1
        sg = gar.glints(Pw, r, n, 4000)
        # ガラス：少し色の付いたガラス越しの車内（座席・ダッシュボード）と、映り込み
        inner = _interior_color(car, gar, p[m1], d[sel][m1] @ car.Rw) if m1.any() else np.zeros((0, 3), np.float32)
        fg = 0.05 + 0.95 * fres[m1]
        c[m1] = inner * 0.55 * (1 - fg) + (env_r[m1] + sg[m1] * 0.5) * fg * 0.9
        m2 = mat == 2
        c[m2] = 0.012 * amb[m2] + (env_r[m2] * 0.5 + sb[m2] * 0.4) * (0.03 + 0.5 * fres[m2])
        m3 = mat == 3  # グリル：細かい網目。映り込みは色を抜いて弱く
        q = p[m3]
        mesh = ((np.sin(q[:, 1] * 230 + q[:, 0] * 115) > 0.45) & (np.sin(q[:, 1] * 230 - q[:, 0] * 115) > 0.45))[:, None]
        eg = (env_r[m3] @ WTS)[:, None] * 0.7 + env_r[m3] * 0.3
        c[m3] = np.where(mesh, 0.008 * amb[m3] + (eg + sc[m3]) * (0.03 + 0.3 * fres[m3]), 0.0015 * amb[m3])
        m10 = mat == 10
        c[m10] = 0.0025 * amb[m10]
        m4 = mat == 4
        # ヘッドライト：透明なカバーの奥の、暗い灰色の器具と銀の反射板。カバーに照明と周りが映る
        c[m4] = 0.05 * amb[m4] + env_r[m4] * (0.22 + 0.6 * fres[m4]) + sb[m4] * 0.3 + sc[m4] * 0.8
        m5 = mat == 5
        c[m5] = np.array([0.10, 0.004, 0.006]) * amb[m5] * 0.3 + (env_r[m5] + sc[m5]) * (0.04 + 0.6 * fres[m5])
        m6 = mat == 6
        c[m6] = (env_r[m6] + sb[m6]) * 0.75
        m7 = mat == 7
        side7 = (np.abs(p[m7, 0]) > M["track"] / 2 - 0.02)[:, None]  # タイヤの側面：ゴムの鈍い艶
        c[m7] = np.where(side7, 0.016, 0.008) * amb[m7] + env_r[m7] * 0.05 * fres[m7] + sb[m7] * np.where(side7, 0.04, 0.01)
        m8 = mat == 8  # ホイール：細いスポークと、すき間の奥に見えるブレーキのディスクとキャリパー
        a8, r8 = ang[m8], rr[m8]
        u8 = r8 / M["rim"]
        cs = np.cos(5 * a8)
        if M.get("wheel") == "twin":  # 5組の2本スポーク（10本）：組の真ん中に細いすき間
            prof = np.where(cs > 0.965, 0.0, _ss(0.50, 0.62, cs))
        else:  # 5本のV字スポーク：外へ行くほど幅が広がる
            prof = _ss(0.78 - 0.42 * u8, 0.88 - 0.42 * u8, cs) * np.where(cs > 0.985 - 0.04 * u8, 0.0, 1.0)
        spoke = (prof > 0.5) | (r8 < 0.075) | (r8 > M["rim"] - 0.022)
        # 削り出しの銀：スポークの縁は面が傾くので暗く、中心へ向かって皿のようにくぼむ（奥ほど暗い）
        edge = np.where((r8 > 0.075) & (r8 < M["rim"] - 0.022), 0.35 + 0.65 * prof, 1.0) * (0.72 + 0.28 * u8)
        rimc = (amb[m8] * 0.035 + env_r[m8] * 0.42 + sb[m8] * 0.35 + sc[m8] * 0.8) * edge[:, None]
        rimc = np.where((r8 > M["rim"] - 0.03)[:, None] & (r8 < M["rim"] - 0.015)[:, None], rimc * 0.25, rimc)  # リムの段
        rimc = np.where((r8 < 0.035)[:, None], rimc * 0.35, rimc)  # センターキャップ
        ring = (r8 > 0.10) & (r8 < M["rim"] - 0.045)  # ディスク：つや消しの灰色に、同心の細い筋
        disc = np.where(ring[:, None], (amb[m8] * 0.045 + env_r[m8] * 0.06) * (0.85 + 0.15 * np.cos(r8 * 260))[:, None],
                        amb[m8] * 0.006)
        cal = ((r8 > 0.12) & (r8 < M["rim"] - 0.035) & (np.abs(a8 - 2.3) < 0.42))[:, None]
        disc = np.where(cal, car.caliper * (amb[m8] * 0.15 + 0.02) + env_r[m8] * 0.05, disc)
        c[m8] = np.where(spoke[:, None], rimc, disc)
        m9 = mat == 9
        c[m9] = np.array([0.95, 0.97, 1.0]) * car.drl
        m11 = mat == 11  # 金色のクレスト
        gold = np.array([0.62, 0.42, 0.12], np.float32)
        c[m11] = gold * (amb[m11] * 0.15 + env_r[m11] * 0.7 + sb[m11] * 0.6)
        m12 = mat == 12  # つや消しの銀（グリルの枠・桟、アンダーガード）
        c[m12] = 0.05 * amb[m12] + (env_r[m12] * 0.32 + sb[m12] * 0.25)
        col[sel] = c
    return col


def render_garage(shape, cam, stage, env, look, clip_poly, ss=2):
    """ガレージの開口の内側を、CGの箱と車で描き直す。戻り値：(y0, y1, x0, x1, 色（線形）, 発光)。"""
    h, w = shape
    g = stage["garage"]
    cars = [Car(c) for c in stage.get("cars", [])]
    gar = Garage(g, env, look)
    poly = np.array(clip_poly) * [w, h]
    x0, y0 = np.floor(poly.min(0)).astype(int) - 2
    x1, y1 = np.ceil(poly.max(0)).astype(int) + 2
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    bw, bh = x1 - x0, y1 - y0
    gx, gy = np.meshgrid(x0 + (np.arange(bw * ss) + 0.5) / ss, y0 + (np.arange(bh * ss) + 0.5) / ss)
    d = cam.rays(gx, gy).reshape(-1, 3)
    o = cam.C
    # 箱の内側へ：開口の面（z=0）から入る
    t_in = -o[2] / np.where(np.abs(d[:, 2]) > 1e-6, d[:, 2], 1e-6)
    P_in = o + d * t_in[:, None]
    tb, hit, nrm, kind = gar.trace(P_in + d * 1e-4, d)
    tb = tb + t_in
    tc, chit = _march(cars, o, d, tb)
    col = np.zeros((len(d), 3), np.float32)
    if chit.any():
        col[chit] = shade_cars(cars, gar, o + d[chit] * tc[chit, None], d[chit])
    box = ~chit
    # 箱の面：天井のスポットと開口の外光の、車による陰（粗い格子で計算して広げる）
    st = 2 * ss
    grid = np.zeros((bh * ss, bw * ss), bool)
    grid[::st, ::st] = True
    sub = np.nonzero(grid.ravel())[0]
    Hs = hit[sub]
    nl = len(gar.lights)
    vis = np.ones((nl + len(gar.osamp), len(sub)))
    if cars:
        for i, Lp in enumerate(gar.lights):
            l = Lp - Hs
            dist = np.linalg.norm(l, axis=-1)
            vis[i] = _soft_vis(cars, Hs + nrm[sub] * 0.01, l / dist[:, None], dist)
        if gar.day > 0.2:
            for j, S in enumerate(gar.osamp[::3]):
                l = S - Hs
                dist = np.linalg.norm(l, axis=-1)
                v = _soft_vis(cars, Hs + nrm[sub] * 0.01, l / dist[:, None], dist, steps=18)
                vis[nl + 3 * j:nl + 3 * j + 3] = v
        sd, _ = scene_sdf(cars, Hs)
        aoc = 0.12 + 0.88 * np.clip(sd / 0.75, 0, 1) ** 0.8
    else:
        aoc = np.ones(len(sub))

    def up(a):
        img = np.ascontiguousarray(a.reshape(-1)[: len(sub)].reshape(grid[::st, ::st].shape).astype(np.float32))
        return np.asarray(Image.fromarray(img).resize((bw * ss, bh * ss), Image.BILINEAR)).ravel()

    vis_full = np.stack([up(v) for v in vis])
    ao_full = up(aoc)
    bsel = np.nonzero(box)[0]
    col[bsel] = gar.surface(hit[bsel], nrm[bsel], kind[bsel], vis_full[:nl, bsel], vis_full[nl:, bsel], ao_full[bsel])
    col[box & (kind == 3)] = gar.outside(d[box & (kind == 3)])
    # 床の映り込み（磨いたコンクリート）：車と壁がぼんやり映る
    fl = np.nonzero(box & (kind == 1))[0]
    refl = np.zeros_like(col)
    if fl.size and cars:
        rd = d[fl] * np.array([1, -1, 1])
        Pf = hit[fl] + np.array([0, 1e-3, 0])
        tbf, hf, nf, kf = gar.trace(Pf, rd)
        trc, rhit = _march(cars, Pf, rd, tbf)
        rc = gar.surface(hf, nf, kf)
        if rhit.any():
            rc[rhit] = shade_cars(cars, gar, Pf[rhit] + rd[rhit] * trc[rhit, None], rd[rhit])
        _, kf2, _ = gar.fixture_hit(Pf, rd, np.where(rhit, trc, tbf))  # 床に映る灯具とレンズ
        rc[kf2 == 1] = gar.Eamb * 0.02
        rc[kf2 >= 2] = gar.I * 1.5
        cosi = np.clip(-d[fl, 1], 0, 1)
        fr = (0.04 + 0.96 * (1 - cosi) ** 5)[:, None]
        refl[fl] = rc * (fr * 0.9 + 0.06)
    # 照明の器具：レール・吊り棒・灯具（黒い円筒）と、灯具の先の光るレンズ
    depth = np.minimum(tb, tc)
    tf, kf, nf = gar.fixture_hit(o, d, depth)
    fx = kf == 1
    if fx.any():
        col[fx] = gar.shade_fixture(o + d[fx] * tf[fx, None], nf[fx], d[fx])
    col[kf == 2] = gar.I * 1.5
    col[kf == 3] = gar.I * 0.35
    refl[kf > 0] = 0
    col = col.reshape(bh * ss, bw * ss, 3)
    refl = refl.reshape(bh * ss, bw * ss, 3)
    glare = g.get("glare", 0.0)
    if glare:  # 灯具の先のレンズのまぶしさ（見えている灯具だけ。レンズがこちらを向くほど強い）
        yy, xx = np.mgrid[0:bh * ss, 0:bw * ss]
        sg = ss * 1.3 * w / 2400
        for Lp, aim in zip(gar.lights, gar.sdirs):
            u, v = cam.project(Lp)
            px, py = (u - x0) * ss, (v - y0) * ss
            if not (0 <= px < bw * ss and 0 <= py < bh * ss):
                continue
            dl = Lp - o
            tl = np.linalg.norm(dl)
            if tl > depth[int(py) * bw * ss + int(px)] + 0.05:
                continue
            face = max(0.0, -float(dl @ aim) / tl)
            amp = glare * (0.3 + 0.7 * face)
            col += (np.exp(-((xx - px) ** 2 + (yy - py) ** 2) / (2 * sg * sg)) * amp)[..., None] * gar.I
    refl = np.stack([_blur(refl[..., c], ss * w / 900) for c in range(3)], -1)
    col = col + refl

    def down(a):
        return a.reshape(bh, ss, bw, ss, *a.shape[2:]).mean((1, 3))

    img = down(col)
    return y0, y1, x0, x1, img, img * 0.35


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
