"""間取り図（販売図面スタイル）— 品川区小山6丁目 新築戸建.

元図面（平面詳細図 S=1/50）の通り芯から壁・建具をトレースした寸法データ。
座標は図面座標（mm）:  X = 図面の右方向（X1=0 → X11=9100）、Y = 図面の上方向（Y1=0 → Y6=3855）。
図面では 左=北・上=東（道路）・右=南・下=西。表示では北を上にするため
    u（右）= Y,  v（下）= X
に置き換える（真北は図面から約7°ずれているので方位記号で示す）。
"""
import math

NORTH_TILT = 7.4  # 表示上の真北（上から時計回りの角度）

W_EXT, W_INT = 150, 95  # 壁厚（mm, 実寸）

C = {
    "ink": "#26303a",
    "sub": "#6b7480",
    "wall": "#2f3740",
    "line": "#8b939c",
    "thin": "#b9c0c7",
    "room": "#fbf8f2",
    "ldk": "#f7efe1",
    "wet": "#e6eff4",
    "sto": "#efe7d8",
    "hall": "#f3f1ec",
    "garage": "#e7e7e4",
    "out": "#eceeea",
    "loft": "#f4ecdc",
    "void": "#ffffff",
    "roof": "#eef0f2",
    "heat": "#c9824f",
    "win": "#7fa3bd",
    "accent": "#a5824c",
}

# ---------------------------------------------------------------- primitives


# 表示の向き。"north": 北が上（u=Y, v=X）。"road": 東側道路が下・北が右（u=XMAX-X, v=Y）
ORIENT = "north"


def T(x, y):
    """図面座標 → 表示座標。"""
    if ORIENT == "road":
        return XMAX - x, y
    return y, x


def north_tilt():
    """表示上の真北の向き（上から時計回りの角度）。"""
    return NORTH_TILT + (90 if ORIENT == "road" else 0)


def rect(x0, x1, y0, y1, fill, extra=""):
    u0, v0 = T(x0, y0)
    u1, v1 = T(x1, y1)
    u, v = min(u0, u1), min(v0, v1)
    return f'<rect x="{u:.1f}" y="{v:.1f}" width="{abs(u1 - u0):.1f}" height="{abs(v1 - v0):.1f}" fill="{fill}" {extra}/>'


def poly(pts, fill, extra=""):
    p = " ".join(f"{T(x, y)[0]:.1f},{T(x, y)[1]:.1f}" for x, y in pts)
    return f'<polygon points="{p}" fill="{fill}" {extra}/>'


def line(x0, y0, x1, y1, color, w, extra=""):
    u0, v0 = T(x0, y0)
    u1, v1 = T(x1, y1)
    return (f'<line x1="{u0:.1f}" y1="{v0:.1f}" x2="{u1:.1f}" y2="{v1:.1f}" stroke="{color}" '
            f'stroke-width="{w}" {extra}/>')


def pl(pts, color, w, extra=""):
    p = " ".join(f"{T(x, y)[0]:.1f},{T(x, y)[1]:.1f}" for x, y in pts)
    return f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{w}" {extra}/>'


def wall(x0, y0, x1, y1, t=W_INT):
    return line(x0, y0, x1, y1, C["wall"], t, 'stroke-linecap="square"')


def window(x0, y0, x1, y1, t=W_EXT):
    """壁中の窓: 白抜き＋ガラス線2本。"""
    out = line(x0, y0, x1, y1, "#ffffff", t + 2)
    if x0 == x1:  # 縦の壁（図面座標で Y 方向）
        for d in (-t * .22, t * .22):
            out += line(x0 + d, y0, x1 + d, y1, C["win"], 22)
    else:
        for d in (-t * .22, t * .22):
            out += line(x0, y0 + d, x1, y1 + d, C["win"], 22)
    out += line(x0, y0, x1, y1, "none", 0)
    # 端の見切り
    if x0 == x1:
        out += line(x0 - t / 2, y0, x0 + t / 2, y0, C["wall"], 20) + line(x0 - t / 2, y1, x0 + t / 2, y1, C["wall"], 20)
    else:
        out += line(x0, y0 - t / 2, x0, y0 + t / 2, C["wall"], 20) + line(x1, y0 - t / 2, x1, y0 + t / 2, C["wall"], 20)
    return out


def gap(x0, y0, x1, y1, t, fill):
    return line(x0, y0, x1, y1, fill, t + 2)


def door(hx, hy, cx, cy, ox, oy, t=W_INT, fill="#ffffff"):
    """開き戸。hinge(hx,hy)、閉じた時の先端(cx,cy)、開いた時の先端(ox,oy)。"""
    r = math.hypot(cx - hx, cy - hy)
    out = gap(hx, hy, cx, cy, t, fill)
    out += line(hx, hy, ox, oy, C["wall"], 22)
    hu, hv = T(hx, hy)
    cu, cv = T(cx, cy)
    ou, ov = T(ox, oy)
    # 掃引方向
    a0 = math.atan2(cv - hv, cu - hu)
    a1 = math.atan2(ov - hv, ou - hu)
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    sweep = 1 if da > 0 else 0
    out += (f'<path d="M{cu:.1f},{cv:.1f} A{r:.1f},{r:.1f} 0 0 {sweep} {ou:.1f},{ov:.1f}" fill="none" '
            f'stroke="{C["line"]}" stroke-width="14" stroke-dasharray="40 30"/>')
    return out


def folding(x0, y0, x1, y1, t=W_INT, fill="#ffffff", depth=180, side=1):
    """折れ戸（クロゼット）: 開口＋ジグザグ。side=+1/-1 で突出方向。"""
    out = gap(x0, y0, x1, y1, t, fill)
    n = 4
    pts = []
    for i in range(n + 1):
        f = i / n
        x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
        off = depth * side if i % 2 else 0
        if x0 == x1:
            pts.append((x + off, y))
        else:
            pts.append((x, y + off))
    out += pl(pts, C["line"], 16)
    return out


def opening(x0, y0, x1, y1, t, fill):
    return gap(x0, y0, x1, y1, t, fill)


def hatch(x0, x1, y0, y1, color, step=260, w=10, cls=""):
    """斜線ハッチ（表示座標で 45°）。"""
    u0, v0 = T(x0, y0)
    u1, v1 = T(x1, y1)
    ua, ub = min(u0, u1), max(u0, u1)
    va, vb = min(v0, v1), max(v0, v1)
    cid = f"c{abs(hash((x0, x1, y0, y1, cls, ORIENT))) % 10**8}"
    out = f'<clipPath id="{cid}"><rect x="{ua}" y="{va}" width="{ub - ua}" height="{vb - va}"/></clipPath><g clip-path="url(#{cid})">'
    d = ""
    s = ua - (vb - va)
    while s < ub:
        d += f"M{s:.0f},{vb:.0f}L{s + (vb - va):.0f},{va:.0f}"
        s += step
    out += f'<path d="{d}" stroke="{color}" stroke-width="{w}" fill="none"/></g>'
    return out


def ellipse(x, y, ax, ay, extra):
    """図面座標 (x, y) を中心に、X方向の半径 ax・Y方向の半径 ay の楕円。"""
    u, v = T(x, y)
    rx, ry = (ax, ay) if ORIENT == "road" else (ay, ax)
    return f'<ellipse cx="{u:.0f}" cy="{v:.0f}" rx="{rx}" ry="{ry}" {extra}/>'


def text(x, y, s, size, color=None, weight=600, anchor="middle", extra=""):
    u, v = T(x, y)
    color = color or C["ink"]
    return (f'<text x="{u:.1f}" y="{v:.1f}" font-size="{size:.1f}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}" dominant-baseline="central" {extra}>{s}</text>')


class Label:
    """部屋名ラベル。size は表示時のpt換算で後から決めるため、倍率 fs を掛ける。"""

    def __init__(self, x, y, name, sub=None, kind="room"):
        self.x, self.y, self.name, self.sub, self.kind = x, y, name, sub, kind

    def svg(self, fs):
        big = {"room": 1.0, "small": .86, "tiny": .8}[self.kind]
        lines = self.name.split("\n")
        size = fs * big
        lh = size * 1.15
        sub_size = fs * .8
        total = lh * len(lines) + (sub_size * 1.15 if self.sub else 0)
        u, v = T(self.x, self.y)
        top = v - total / 2
        out = ""
        halo = 'paint-order="stroke" stroke="#ffffff" stroke-opacity=".85" stroke-width="{:.0f}" stroke-linejoin="round"'
        for i, ln in enumerate(lines):
            out += (f'<text x="{u:.1f}" y="{top + lh * (i + .5):.1f}" font-size="{size:.1f}" font-weight="700" '
                    f'fill="{C["ink"]}" text-anchor="middle" dominant-baseline="central" '
                    f'{halo.format(size * .22)}>{ln}</text>')
        if self.sub:
            out += (f'<text x="{u:.1f}" y="{top + lh * len(lines) + sub_size * .62:.1f}" font-size="{sub_size:.1f}" '
                    f'font-weight="600" fill="{C["accent"]}" text-anchor="middle" dominant-baseline="central" '
                    f'{halo.format(sub_size * .22)}>{self.sub}</text>')
        return out


# ---------------------------------------------------------------- shared parts

XMAX, YMAX, YSTEP, XSTEP = 9100, 3855, 717.5, 3640


def outline_poly():
    return [(0, 0), (XSTEP, 0), (XSTEP, YSTEP), (XMAX, YSTEP), (XMAX, YMAX), (0, YMAX)]


def stair_treads(x0, x1, y0, y1, n, axis="x"):
    out = ""
    for i in range(1, n):
        if axis == "x":
            x = x0 + (x1 - x0) * i / n
            out += line(x, y0, x, y1, C["line"], 12)
        else:
            y = y0 + (y1 - y0) * i / n
            out += line(x0, y, x1, y, C["line"], 12)
    return out


def arrow(pts, color=None, w=18, head=150):
    color = color or C["ink"]
    out = pl(pts, color, w, 'stroke-linejoin="round"')
    (xa, ya), (xb, yb) = pts[-2], pts[-1]
    ua, va = T(xa, ya)
    ub, vb = T(xb, yb)
    ang = math.atan2(vb - va, ub - ua)
    p1 = (ub - head * math.cos(ang - .45), vb - head * math.sin(ang - .45))
    p2 = (ub - head * math.cos(ang + .45), vb - head * math.sin(ang + .45))
    out += f'<path d="M{ub:.1f},{vb:.1f}L{p1[0]:.1f},{p1[1]:.1f}L{p2[0]:.1f},{p2[1]:.1f}z" fill="{color}"/>'
    return out


def heat_area(x0, x1, y0, y1):
    """床暖房範囲: 薄いオレンジの破線枠。"""
    u0, v0 = T(x0, y0)
    u1, v1 = T(x1, y1)
    return (f'<rect x="{min(u0, u1):.0f}" y="{min(v0, v1):.0f}" width="{abs(u1 - u0):.0f}" height="{abs(v1 - v0):.0f}" '
            f'fill="{C["heat"]}" fill-opacity=".08" stroke="{C["heat"]}" stroke-width="14" stroke-dasharray="70 45" rx="40"/>')


def car_icon(x, y, length=3300, width=1450):
    """車の輪郭（参考表示）。length は図面 Y 方向。"""
    u, v = T(x, y)
    return (f'<rect x="{u - length / 2:.0f}" y="{v - width / 2:.0f}" width="{length}" height="{width}" rx="260" '
            f'fill="none" stroke="{C["thin"]}" stroke-width="16" stroke-dasharray="50 40"/>')


# ---------------------------------------------------------------- floors


def floor_1f():
    s, labels = [], []
    # --- fills
    s.append(rect(0, 2275, 0, YMAX, C["garage"]))
    s.append(hatch(0, 2275, 0, YMAX, "#d3d3cf", step=300, w=12, cls="g1"))
    s.append(rect(2275, 3640, 1820, YMAX, C["wet"]))          # 洗面所
    s.append(rect(2275, 3640, 0, 1820, C["wet"]))             # 浴室
    s.append(rect(3640, 6825, 1627.5, 2537.5, C["hall"]))     # ホール
    s.append(rect(3640, 4550, 2537.5, 3400, C["hall"]))       # 洗濯機置場
    s.append(rect(3640, 4550, 3400, YMAX, C["sto"]))          # PS
    s.append(rect(4550, 5460, 2537.5, YMAX, C["out"]))        # ポーチ
    s.append(rect(5460, 6825, 2537.5, YMAX, C["hall"]))       # 玄関
    s.append(rect(5460, 6545, 2650, YMAX, "#e9e5de"))         # 玄関土間
    s.append(rect(6545, 6825, 2700, 3800, C["sto"]))          # 下足入れ
    s.append(rect(3640, 5005, YSTEP, 1627.5, C["wet"]))       # トイレ
    s.append(rect(5005, 6370, YSTEP, 1627.5, C["hall"]))      # 階段
    s.append(rect(6370, 7280, YSTEP, 1627.5, C["sto"]))       # CL
    s.append(poly([(6825, 1627.5), (7280, 1627.5), (7280, YSTEP), (XMAX, YSTEP), (XMAX, YMAX), (6825, YMAX)], C["room"]))

    # --- fixtures
    # 洗面台 W900 + W300
    s.append(rect(2730, 3590, 3330, 3800, "#ffffff", f'stroke="{C["line"]}" stroke-width="14"'))
    s.append(ellipse(3160, 3560, 230, 150, f'fill="none" stroke="{C["line"]}" stroke-width="14"'))
    s.append(rect(2330, 2700, 3480, 3800, "#ffffff", f'stroke="{C["line"]}" stroke-width="14"'))
    # 浴槽
    s.append(rect(2380, 3560, 80, 900, "#ffffff", f'stroke="{C["line"]}" stroke-width="14" rx="160"'))
    s.append(rect(2470, 3470, 160, 820, "none", f'stroke="{C["thin"]}" stroke-width="12" rx="140"'))
    # 洗濯機パン
    s.append(rect(3730, 4460, 2650, 3330, "#ffffff", f'stroke="{C["line"]}" stroke-width="14" rx="60"'))
    s.append(text(4095, 2990, "洗濯機", 150, C["sub"], 600))
    # トイレ便器（Y 方向奥）
    s.append(rect(4790, 4960, 900, 1445, "#ffffff", f'stroke="{C["line"]}" stroke-width="14"'))
    s.append(ellipse(4540, 1172, 290, 215, f'fill="#ffffff" stroke="{C["line"]}" stroke-width="14"'))
    # 階段（1F→2F 上り）: 右列を下（-Y）へ → 下段を左へ
    s.append(stair_treads(5915, 6370, YSTEP, 1627.5, 4, "y"))
    s.append(stair_treads(5005, 5915, YSTEP, 1172.5, 3, "x"))
    s.append(line(5915, YSTEP, 5915, 1627.5, C["thin"], 10))
    s.append(line(5005, 1172.5, 5915, 1172.5, C["thin"], 10))
    s.append(arrow([(6142, 1520), (6142, 945), (5150, 945)]))
    s.append(text(6142, 1830, "UP", 150, C["ink"], 700))
    # 車の出入り方向（東側道路から）
    s.append(arrow([(1137, 4350), (1137, 3920)], C["accent"], 30, 190))

    # --- walls (exterior)
    E = W_EXT
    s.append(wall(2275, YMAX, 4550, YMAX, E))
    s.append(wall(5460, YMAX, XMAX, YMAX, E))
    s.append(wall(XMAX, YSTEP, XMAX, YMAX, E))
    s.append(wall(XSTEP, YSTEP, XMAX, YSTEP, E))
    s.append(wall(XSTEP, 0, XSTEP, YSTEP, E))
    s.append(wall(2275, 0, XSTEP, 0, E))
    s.append(wall(2275, 0, 2275, YMAX, E))
    # 車庫の北側フレーム（構造壁）
    s.append(wall(0, 0, 0, 1440, E))
    s.append(wall(0, 2780, 0, YMAX, E))
    # 2F 外形（車庫上部）を破線で
    s.append(pl([(0, YMAX), (2275, YMAX)], C["line"], 14, 'stroke-dasharray="80 60"'))
    s.append(pl([(0, 0), (2275, 0)], C["line"], 14, 'stroke-dasharray="80 60"'))
    # --- walls (interior)
    I = W_INT
    s.append(wall(2275, 1820, XSTEP, 1820, I))
    s.append(wall(XSTEP, YSTEP, XSTEP, YMAX, I))
    s.append(wall(XSTEP, 1627.5, 5460, 1627.5, I))
    s.append(wall(6370, 1627.5, 7280, 1627.5, I))
    s.append(wall(5005, YSTEP, 5005, 1627.5, I))
    s.append(wall(6370, YSTEP, 6370, 1627.5, I))
    s.append(wall(7280, YSTEP, 7280, 1627.5, I))
    s.append(wall(6825, 1627.5, 6825, YMAX, I))
    s.append(wall(4550, 2537.5, 5460, 2537.5, I))
    s.append(wall(4550, 2537.5, 4550, YMAX, I))
    s.append(wall(5460, 2537.5, 5460, YMAX, I))
    s.append(wall(XSTEP, 3400, 4550, 3400, I))
    # 上がり框
    s.append(line(5460, 2650, 6545, 2650, C["wall"], 30))

    # --- openings
    s.append(door(XSTEP, 1880, XSTEP, 2700, 2830, 1880, I))                 # 洗面所
    s.append(folding(2700, 1820, 3400, 1820, I, side=1))                     # 浴室（折れ戸）
    s.append(door(XSTEP, 1627.5, 4360, 1627.5, XSTEP + 80, 2340, I))        # トイレ
    s.append(door(6825, 1680, 6825, 2480, 7620, 1700, I))                    # 洋室A
    s.append(folding(7280, 800, 7280, 1560, I, side=1))                      # CL
    s.append(door(5460, 2700, 5460, 3624, 4560, 2720, E, C["out"]))         # 玄関ドア（外開き）
    # windows
    s.append(window(7367, YMAX, 8557, YMAX))     # AW1
    s.append(window(XMAX, 1690, XMAX, 2880))     # AW2（高窓）
    s.append(window(5300, YSTEP, 5940, YSTEP))   # AW3 階段
    s.append(window(4150, YSTEP, 4555, YSTEP))   # AW4 トイレ
    s.append(window(2750, 0, 3155, 0))           # AW5 浴室
    s.append(window(2275, 2000, 2275, 2640))     # AW6 洗面所

    # --- labels
    labels += [
        Label(1137, 1930, "車庫", "8.65㎡"),
        Label(2958, 2600, "洗面所"),
        Label(2958, 1420, "浴室"),
        Label(4020, 1172, "トイレ", kind="tiny"),
        Label(5250, 2080, "ホール", kind="small"),
        Label(6000, 3220, "玄関", kind="small"),
        Label(5005, 3200, "ポーチ", kind="tiny"),
        Label(4095, 3627, "PS", kind="tiny"),
        Label(6825, 1172, "CL", kind="tiny"),
        Label(7962, 2300, "洋室A", "4.1帖"),
    ]
    return s, labels, ""


def floor_2f():
    s, labels = [], []
    # balcony
    s.append(rect(-120, 910, 0, YMAX, C["out"]))
    s.append(hatch(-120, 910, 0, YMAX, "#dcdeda", step=220, w=10, cls="b2"))
    # LDK
    s.append(poly([(910, 0), (XSTEP, 0), (XSTEP, YSTEP), (XMAX, YSTEP), (XMAX, YMAX), (910, YMAX)], C["ldk"]))
    # stair block
    s.append(rect(XSTEP, 6370, YSTEP, 1627.5, C["hall"]))
    s.append(rect(XSTEP, 4550, 1627.5, 2082.5, C["hall"]))
    # PS
    s.append(rect(XSTEP, 3970, 3000, YMAX, C["sto"]))
    # floor heating
    s.append(heat_area(1377, 3150, 510, 3237))
    s.append(heat_area(6857, 8630, 832, 2650))
    # kitchen
    s.append(rect(3970, 6370, 3170, 3800, "#ffffff", f'stroke="{C["line"]}" stroke-width="16"'))
    s.append(rect(5300, 6100, 3290, 3700, "none", f'stroke="{C["line"]}" stroke-width="14" rx="60"'))
    for cx, cy in ((4280, 3400), (4580, 3400), (4430, 3640)):
        s.append(ellipse(cx, cy, 95, 95, f'fill="none" stroke="{C["line"]}" stroke-width="14"'))
    s.append(pl([(3970, 3480), (6370, 3480)], C["thin"], 12, 'stroke-dasharray="60 50"'))  # 吊戸（参考）
    # fridge
    s.append(rect(6430, 7120, 3120, 3780, "none", f'stroke="{C["line"]}" stroke-width="14" stroke-dasharray="50 40"'))
    s.append(text(6775, 3450, "冷蔵庫", 150, C["sub"], 600))
    # stairs (2F): 1F からの到着は左上、3F へは右から上る
    s.append(stair_treads(5460, 6370, YSTEP, 1627.5, 4, "y"))
    s.append(stair_treads(XSTEP, 5460, YSTEP, 1172.5, 4, "x"))
    s.append(stair_treads(XSTEP, 4550, 1172.5, 2082.5, 4, "y"))
    s.append(line(4550, 1172.5, 4550, 1627.5, C["thin"], 10))
    s.append(line(4550, 1172.5, 5460, 1172.5, C["thin"], 10))
    s.append(line(5460, 1172.5, 5460, 1627.5, C["thin"], 10))
    s.append(arrow([(5915, 1520), (5915, 945), (4900, 945)]))
    s.append(text(5915, 1830, "UP", 150, C["ink"], 700))
    s.append(arrow([(4095, 1960), (4095, 1300)]))
    s.append(text(4095, 2280, "DN", 150, C["ink"], 700))
    # 参考家具（ダイニング・ソファ）— 線のみ
    F = f'stroke="{C["thin"]}" stroke-width="16"'
    s.append(rect(2450, 3250, 1550, 2750, "#ffffff", F + ' rx="30"'))        # ダイニングテーブル
    for (vx0, vx1) in ((2080, 2400), (3300, 3600)):
        for (uy0, uy1) in ((1700, 2100), (2200, 2600)):
            s.append(rect(vx0, vx1, uy0, uy1, "#ffffff", F + ' rx="70"'))
    s.append(rect(7150, 8950, 1000, 1800, "#ffffff", F + ' rx="110"'))       # ソファ
    s.append(rect(7700, 8400, 2150, 2650, "#ffffff", F + ' rx="50"'))        # ローテーブル
    s.append(rect(7500, 8700, 3560, 3790, "#ffffff", F))                    # TVボード

    # walls
    E, I = W_EXT, W_INT
    s.append(wall(910, YMAX, XMAX, YMAX, E))
    s.append(wall(XMAX, YSTEP, XMAX, YMAX, E))
    s.append(wall(XSTEP, YSTEP, XMAX, YSTEP, E))
    s.append(wall(XSTEP, 0, XSTEP, YSTEP, E))
    s.append(wall(910, 0, XSTEP, 0, E))
    s.append(wall(910, 0, 910, YMAX, E))
    # balcony rail
    s.append(pl([(910, 0), (-120, 0), (-120, YMAX), (910, YMAX)], C["line"], 40))
    # interior
    s.append(wall(XSTEP, YSTEP, XSTEP, 2082.5, I))
    s.append(wall(4550, 1627.5, 5460, 1627.5, I))
    s.append(wall(4550, 1627.5, 4550, 2082.5, I))
    s.append(wall(6370, YSTEP, 6370, 1627.5, I))
    s.append(wall(XSTEP, 3000, 3970, 3000, I))
    s.append(wall(3970, 3000, 3970, YMAX, I))

    # windows / doors
    s.append(window(910, 1100, 910, 2750))      # AW13 バルコニー掃出し
    s.append(window(1820, YMAX, 3010, YMAX))    # AW7
    s.append(window(5250, YMAX, 5655, YMAX))    # AW8（キッチン小窓）
    s.append(window(XMAX, 1690, XMAX, 2880))    # AW9（高窓）
    s.append(window(1500, 0, 2690, 0))          # AW12（高窓）
    s.append(window(5460, YSTEP, 6100, YSTEP))  # AW11 階段
    s.append(window(7367, YSTEP, 8557, YSTEP))  # AW10

    labels += [
        Label(1500, 2150, "LDK", "14.9帖", kind="room"),
        Label(5170, 2700, "キッチン", kind="small"),
        Label(395, 1928, "バルコニー", kind="tiny"),
        Label(3805, 3420, "PS", kind="tiny"),
    ]
    return s, labels, ""


def floor_3f():
    s, labels = [], []
    s.append(rect(0, XSTEP, YSTEP, YMAX, C["room"]))                         # 主寝室
    s.append(rect(0, XSTEP, 0, YSTEP, C["sto"]))                             # CL x2
    s.append(rect(XSTEP, 4550, 2992.5, YMAX, C["sto"]))                      # 収納
    s.append(rect(4550, 5915, 2992.5, YMAX, C["wet"]))                       # トイレ
    s.append(rect(XSTEP, 5915, 1627.5, 2992.5, C["hall"]))                   # 廊下
    s.append(rect(XSTEP, 5460, YSTEP, 1627.5, C["hall"]))                    # 階段
    s.append(rect(5460, 6370, YSTEP, 1627.5, C["sto"]))                      # 上部CL
    s.append(poly([(5915, 1627.5), (6370, 1627.5), (6370, YSTEP), (XMAX, YSTEP), (XMAX, YMAX), (5915, YMAX)], C["room"]))

    # stairs (arrive top-left)
    s.append(stair_treads(XSTEP, 5460, YSTEP, 1172.5, 4, "x"))
    s.append(stair_treads(XSTEP, 4550, 1172.5, 2082.5, 4, "y"))
    s.append(line(4550, 1172.5, 5460, 1172.5, C["thin"], 10))
    s.append(arrow([(4095, 1960), (4095, 1300)]))
    s.append(text(4095, 2280, "DN", 150, C["ink"], 700))
    # 吹抜（階段上部）手摺
    s.append(pl([(4550, 1627.5), (5460, 1627.5)], C["line"], 30, 'stroke-dasharray="20 30"'))
    # toilet
    s.append(rect(4560, 4920, 3630, 3790, "#ffffff", f'stroke="{C["line"]}" stroke-width="14"'))
    s.append(ellipse(4740, 3360, 215, 290, f'fill="#ffffff" stroke="{C["line"]}" stroke-width="14"'))
    # 可動はしご（ロフト①へ）
    s.append(rect(3320, 3560, 1500, 2050, "none", f'stroke="{C["accent"]}" stroke-width="18"'))
    for yy in (1640, 1775, 1910):
        s.append(line(3320, yy, 3560, yy, C["accent"], 14))
    s.append(text(2900, 1780, "はしご", 150, C["accent"], 700))
    # 勾配天井表示
    s.append(text(1820, 2950, "（勾配天井）", 150, C["sub"], 600))
    s.append(text(7600, 2950, "（勾配天井）", 150, C["sub"], 600))

    E, I = W_EXT, W_INT
    s.append(wall(0, YMAX, XMAX, YMAX, E))
    s.append(wall(XMAX, YSTEP, XMAX, YMAX, E))
    s.append(wall(XSTEP, YSTEP, XMAX, YSTEP, E))
    s.append(wall(XSTEP, 0, XSTEP, YSTEP, E))
    s.append(wall(0, 0, XSTEP, 0, E))
    s.append(wall(0, 0, 0, YMAX, E))
    s.append(wall(0, YSTEP, XSTEP, YSTEP, I))
    s.append(wall(1820, 0, 1820, YSTEP, I))
    s.append(wall(XSTEP, YSTEP, XSTEP, YMAX, I))
    s.append(wall(XSTEP, 2992.5, 5915, 2992.5, I))
    s.append(wall(4550, 2992.5, 4550, YMAX, I))
    s.append(wall(5915, 1627.5, 5915, YMAX, I))
    s.append(wall(5460, YSTEP, 5460, 1627.5, I))
    s.append(wall(5460, 1627.5, 6370, 1627.5, I))
    s.append(wall(6370, YSTEP, 6370, 1627.5, I))

    s.append(folding(150, YSTEP, 1700, YSTEP, I, side=1))       # CL
    s.append(folding(1940, YSTEP, 3490, YSTEP, I, side=1))      # CL
    s.append(door(XSTEP, 2100, XSTEP, 2840, 2900, 2100, I))      # 主寝室
    s.append(opening(3740, 2992.5, 4450, 2992.5, I, C["sto"]))   # 収納（扉）
    s.append(line(3740, 2992.5, 4450, 2992.5, C["line"], 20))
    s.append(door(5915, 2992.5, 5280, 2992.5, 5900, 2370, I))    # トイレ
    s.append(door(5915, 1680, 5915, 2480, 6710, 1700, I))        # 洋室B
    s.append(folding(6370, 800, 6370, 1560, I, side=1))          # 上部CL
    # windows
    s.append(window(0, 1100, 0, 2750))           # AW20 非常用進入口代替
    s.append(window(900, YMAX, 2550, YMAX))      # AW14
    s.append(window(4900, YMAX, 5305, YMAX))     # AW15 トイレ
    s.append(window(6420, YMAX, 6720, YMAX))     # AW16
    s.append(window(7367, YMAX, 8557, YMAX))     # AW17
    s.append(window(7280, YSTEP, 8920, YSTEP))   # AW18（高窓）
    s.append(window(2330, 0, 2970, 0))           # AW19

    labels += [
        Label(1820, 2250, "主寝室", "6.8帖"),
        Label(910, 360, "CL", kind="tiny"),
        Label(2730, 360, "CL", kind="tiny"),
        Label(4095, 3424, "収納", kind="tiny"),
        Label(5420, 3300, "トイレ", kind="tiny"),
        Label(4780, 2380, "廊下", kind="tiny"),
        Label(5915, 1172, "CL", kind="tiny"),
        Label(7600, 2300, "洋室B", "5.7帖"),
    ]
    return s, labels, ""


def floor_loft():
    s, labels = [], []
    s.append(rect(0, XMAX, YSTEP, YMAX, C["roof"]))
    s.append(rect(0, XSTEP, 0, YSTEP, C["roof"]))
    s.append(hatch(XSTEP, 5915, YSTEP, YMAX, "#dfe3e7", step=240, w=10, cls="r1"))
    # loft 1 + void
    s.append(rect(0, XSTEP, 0, 1400, C["loft"]))
    s.append(rect(0, XSTEP, 1400, YMAX, C["void"]))
    s.append(pl([(0, 1400), (XSTEP, YMAX)], C["thin"], 12, 'stroke-dasharray="60 50"'))
    s.append(pl([(XSTEP, 1400), (0, YMAX)], C["thin"], 12, 'stroke-dasharray="60 50"'))
    # loft 2 + void
    s.append(rect(5915, XMAX, YSTEP, 1855, C["loft"]))
    s.append(rect(5915, XMAX, 1855, YMAX, C["void"]))
    s.append(pl([(5915, 1855), (XMAX, YMAX)], C["thin"], 12, 'stroke-dasharray="60 50"'))
    s.append(pl([(XMAX, 1855), (5915, YMAX)], C["thin"], 12, 'stroke-dasharray="60 50"'))
    # handrails at loft edge
    s.append(line(0, 1400, XSTEP, 1400, C["accent"], 40))
    s.append(line(5915, 1855, XMAX, 1855, C["accent"], 40))
    # ladder position (below)
    s.append(rect(3320, 3560, 1150, 1400, "none", f'stroke="{C["accent"]}" stroke-width="16" stroke-dasharray="40 30"'))

    E = W_EXT
    s.append(pl([(0, 0), (XSTEP, 0), (XSTEP, YSTEP), (XMAX, YSTEP), (XMAX, YMAX), (0, YMAX), (0, 0)], C["wall"], E))
    s.append(wall(XSTEP, YSTEP, XSTEP, YMAX, W_INT))
    s.append(wall(5915, YSTEP, 5915, YMAX, W_INT))

    labels += [
        Label(1820, 700, "ロフト", "3帖", kind="small"),
        Label(1820, 2650, "吹抜\n（主寝室上部）", kind="tiny"),
        Label(7507, 1286, "ロフト", "2.1帖", kind="small"),
        Label(7507, 2900, "吹抜\n（洋室B上部）", kind="tiny"),
        Label(4777, 2300, "屋根", kind="tiny"),
    ]
    return s, labels, ""


FLOORS = {"1F": floor_1f, "2F": floor_2f, "3F": floor_3f, "LOFT": floor_loft}


def compass(cx, cy, r, tilt=None, color=None):
    color = color or C["ink"]
    tilt = north_tilt() if tilt is None else tilt
    a = math.radians(tilt)
    tip = (cx + r * math.sin(a), cy - r * math.cos(a))
    tail = (cx - r * .55 * math.sin(a), cy + r * .55 * math.cos(a))
    left = (cx - r * .38 * math.cos(a), cy - r * .38 * math.sin(a))
    right = (cx + r * .38 * math.cos(a), cy + r * .38 * math.sin(a))
    lab = (cx + r * 1.42 * math.sin(a), cy - r * 1.42 * math.cos(a))
    return (f'<g><circle cx="{cx}" cy="{cy}" r="{r * 1.02:.1f}" fill="none" stroke="{color}" stroke-width="{r * .05:.1f}" opacity=".35"/>'
            f'<path d="M{tip[0]:.1f},{tip[1]:.1f}L{left[0]:.1f},{left[1]:.1f}L{tail[0]:.1f},{tail[1]:.1f}z" fill="{color}"/>'
            f'<path d="M{tip[0]:.1f},{tip[1]:.1f}L{right[0]:.1f},{right[1]:.1f}L{tail[0]:.1f},{tail[1]:.1f}z" fill="#ffffff" stroke="{color}" stroke-width="{r * .05:.1f}"/>'
            f'<text x="{lab[0]:.1f}" y="{lab[1]:.1f}" font-size="{r * .78:.1f}" font-weight="700" fill="{color}" text-anchor="middle" dominant-baseline="central">N</text></g>')


def floor_svg(name, scale=1 / 90, label_pt=7.2, road=True, pad=(700, 900, 700, 650), width_mm=None):
    """1フロアのSVGを返す。scale=縮尺、label_pt=部屋名の文字サイズ(pt)。
    pad=(上, 右, 下, 左) の余白（実寸mm）。向きは ORIENT に従う。"""
    body, labels, _ = FLOORS[name]()
    fs = label_pt * 0.3528 / scale  # pt → 実寸mm
    top, right, bottom, left = pad
    (ua, va), (ub, vb) = T(0, 0), T(XMAX, YMAX)
    umin, umax, vmin, vmax = min(ua, ub), max(ua, ub), min(va, vb), max(va, vb)
    u0, v0 = umin - left, vmin - top
    w = umax - umin + left + right
    h = vmax - vmin + top + bottom
    wmm = w * scale if width_mm is None else width_mm
    hmm = h * scale if width_mm is None else width_mm * h / w
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{u0} {v0} {w} {h}" width="{wmm:.2f}mm" height="{hmm:.2f}mm" '
           f'font-family="\'Noto Sans JP\',sans-serif">']
    out += body
    out += [lb.svg(fs) for lb in labels]
    if road:
        rs = fs * .84
        st = f'font-size="{rs:.0f}" font-weight="700" fill="{C["sub"]}" text-anchor="middle" dominant-baseline="central" letter-spacing="{rs * .3:.0f}"'
        if ORIENT == "road":
            ex, ey = (umin + umax) / 2, vmax + bottom * .55
            nx, ny = umax + right * .55, (vmin + vmax) / 2
            out.append(f'<text x="{ex:.0f}" y="{ey:.0f}" {st}>東側道路</text>')
            out.append(f'<text x="{nx:.0f}" y="{ny:.0f}" {st} transform="rotate(90 {nx:.0f} {ny:.0f})">北側道路</text>')
        else:
            ex, ey = umax + right * .55, vmax * .52
            out.append(f'<text x="{ex:.0f}" y="{ey:.0f}" {st} transform="rotate(90 {ex:.0f} {ey:.0f})">東側道路</text>')
            out.append(f'<text x="{(umin + umax) / 2:.0f}" y="{-top * .55:.0f}" {st}>北側道路</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    for n in FLOORS:
        (outdir / f"plan-{n}.svg").write_text(floor_svg(n), encoding="utf-8")
    print("ok")
