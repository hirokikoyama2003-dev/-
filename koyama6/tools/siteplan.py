"""配置概略図（建物軸を上下にとった北上がり表示。真北は NORTH_TILT だけ東に振れる）。

敷地形状は「配置図・敷地求積図」(S=1/100) の辺長・三斜寸法から復元した概略。
座標単位は実寸 mm。u: 東(右)+, v: 南(下)+。
"""
import math

from plans import C, NORTH_TILT, XMAX, YMAX, compass, outline_poly

# 敷地（a: 東側道路沿いに南へ, b: 西へ の m 座標）。三斜（10.879/6.148/4.982 ほか）から算出
LOT_AB = [(0, 0), (10.08, 0), (10.069, 4.12), (4.608, 4.07), (4.601, 4.81), (-0.33, 4.75)]
SET_E, SET_N = 0.364, 0.405  # 東側道路境界〜建物、北側道路境界〜建物（配置図）


def ab(a, b):
    return ((4.81 - b) * 1000, (a + 0.33) * 1000)


def bxy(X, Y):
    """建物図面座標(X:南向き, Y:東向き) → 配置図 u,v。"""
    return (Y + (4.81 - SET_E - YMAX / 1000) * 1000, X + (SET_N + 0.33) * 1000)


def _p(pts, close=True):
    return "M" + "L".join(f"{u:.0f},{v:.0f}" for u, v in pts) + ("Z" if close else "")


def _t(u, v, s, size, color=None, weight=700, anchor="middle", rot=0, halo=False):
    tr = f' transform="rotate({rot} {u:.0f} {v:.0f})"' if rot else ""
    h = f' paint-order="stroke" stroke="#ffffff" stroke-width="{size * .3:.0f}" stroke-linejoin="round"' if halo else ""
    return (f'<text x="{u:.0f}" y="{v:.0f}" font-size="{size:.0f}" font-weight="{weight}" fill="{color or C["ink"]}" '
            f'text-anchor="{anchor}" dominant-baseline="central"{h}{tr}>{s}</text>')


def dim(p, q, label, size, off=420, color=None):
    """辺 p→q の外側 off(mm) に寸法線と数値。"""
    import math
    color = color or C["sub"]
    (u0, v0), (u1, v1) = p, q
    L = math.hypot(u1 - u0, v1 - v0)
    nx, ny = (v1 - v0) / L, -(u1 - u0) / L  # 進行方向の左手
    a0 = (u0 + nx * off, v0 + ny * off)
    a1 = (u1 + nx * off, v1 + ny * off)
    ang = math.degrees(math.atan2(v1 - v0, u1 - u0))
    if ang > 90 or ang < -90:
        ang -= 180 if ang > 0 else -180
    mu, mv = (a0[0] + a1[0]) / 2 + nx * size * .75, (a0[1] + a1[1]) / 2 + ny * size * .75
    tick = 110
    out = (f'<path d="M{a0[0]:.0f},{a0[1]:.0f}L{a1[0]:.0f},{a1[1]:.0f}" stroke="{color}" stroke-width="14"/>'
           f'<path d="M{u0 + nx * (off - tick):.0f},{v0 + ny * (off - tick):.0f}L{u0 + nx * (off + tick):.0f},{v0 + ny * (off + tick):.0f}'
           f'M{u1 + nx * (off - tick):.0f},{v1 + ny * (off - tick):.0f}L{u1 + nx * (off + tick):.0f},{v1 + ny * (off + tick):.0f}" stroke="{color}" stroke-width="14"/>')
    out += _t(mu, mv, label, size, color, 600, rot=ang)
    return out


def site_svg(width_mm=78, pt=8.0, orient="north"):
    """orient="north": 北が上。orient="road": 東側道路が下・北が右（間取り図の横向き表示と同じ向き）。"""
    road = orient == "road"

    def P(u, v):
        return (-v, u) if road else (u, v)

    def PP(pts):
        return [P(u, v) for u, v in pts]

    lot = [ab(a, b) for a, b in LOT_AB]
    bu0, bv0, bu1, bv1 = -1500, -4300, 8300, 11300         # 北上がり表示での範囲
    corners = PP([(bu0, bv0), (bu1, bv1)])
    u0, u1 = sorted(c[0] for c in corners)
    v0, v1 = sorted(c[1] for c in corners)
    if road:
        v1 -= 1800  # 東側道路は手前を少しだけ
        v0 -= 1100  # 方位記号の置き場
    s = (u1 - u0) / width_mm
    fs = pt * .3528 * s
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{u0} {v0} {u1 - u0} {v1 - v0}" width="{width_mm}mm" '
           f'height="{width_mm * (v1 - v0) / (u1 - u0):.2f}mm">']
    ne, se, nw = lot[0], lot[1], lot[5]
    # 道路（北上がり座標で作って回す）
    east_road = [(ne[0], bv0), (bu1 + 50, bv0), (bu1 + 50, bv1), (ne[0], bv1)]
    north_road = [(bu0 - 50, bv0), (bu1 + 50, bv0), (bu1 + 50, ne[1]), ne, nw, (bu0 - 50, nw[1] - 30)]
    out.append(f'<path d="{_p(PP(east_road))}" fill="#ecebe7"/>')
    out.append(f'<path d="{_p(PP(north_road))}" fill="#ecebe7"/>')
    out.append(f'<path d="{_p(PP([(ne[0], bv0 + 2300), ne, (se[0], bv1)]), False)}" fill="none" stroke="{C["line"]}" stroke-width="18" stroke-dasharray="160 80"/>')
    out.append(f'<path d="{_p(PP([(bu0, nw[1] - 30), nw, ne]), False)}" fill="none" stroke="{C["line"]}" stroke-width="18" stroke-dasharray="160 80"/>')
    out.append(f'<path d="{_p(PP(lot))}" fill="#fbf8f2" stroke="{C["ink"]}" stroke-width="40" stroke-linejoin="round"/>')
    bld = PP([bxy(x, y) for x, y in outline_poly()])
    out.append(f'<path d="{_p(bld)}" fill="#efe7d8" stroke="{C["wall"]}" stroke-width="55"/>')
    gar = PP([bxy(0, 0), bxy(0, YMAX), bxy(2275, YMAX), bxy(2275, 0)])
    out.append(f'<path d="{_p(gar)}" fill="#e2e2de" stroke="{C["wall"]}" stroke-width="30"/>')
    out.append(_t(*P(*bxy(1137, YMAX / 2)), "車庫", fs, C["ink"], 700))
    bu, bv = P(*bxy(6200, YMAX / 2 + 250))
    out.append(_t(bu, bv - fs * .7, "建物", fs, C["ink"], 700))
    out.append(_t(bu, bv + fs * .7, "木造3階建", fs * .9, C["sub"], 600))
    # 車の出入り（東側道路から）と玄関
    a0, a1 = P(*bxy(1137, YMAX + 1900)), P(*bxy(1137, YMAX + 250))
    ang = math.degrees(math.atan2(a1[1] - a0[1], a1[0] - a0[0]))
    out.append(f'<path d="M{a0[0]:.0f},{a0[1]:.0f}L{a1[0]:.0f},{a1[1]:.0f}" stroke="{C["accent"]}" stroke-width="60"/>'
               f'<path d="M0,0l-300,-170l0,340z" fill="{C["accent"]}" transform="translate({a1[0]:.0f} {a1[1]:.0f}) rotate({ang:.1f})"/>')
    pu, pv = P(*bxy(5005, YMAX + 200))
    out.append(f'<path d="M0,0l-260,-150l0,300z" fill="{C["accent"]}" transform="translate({pu:.0f} {pv:.0f}) rotate({ang:.1f})"/>')
    if road:
        out.append(_t(pu, pv - 520, "玄関", fs * .9, C["accent"], 700))
    else:
        out.append(_t(pu - 560, pv, "玄関", fs * .9, C["accent"], 700, "end"))
    # 寸法（辺の外側へ）
    L = PP(lot)
    sgn = -1
    out.append(dim(L[1], L[0], "10.08m", fs * .9, off=sgn * 700))
    out.append(dim(L[0], L[5], "4.76m", fs * .9, off=sgn * 650))
    out.append(dim(L[2], L[1], "4.12m", fs * .9, off=sgn * 480))
    out.append(dim(L[3], L[2], "5.46m", fs * .9, off=sgn * 480))
    out.append(dim(L[5], L[4], "4.93m", fs * .9, off=sgn * 480))
    # 道路名
    if road:
        out.append(_t((u0 + u1) / 2 - 1500, v1 - 700, "東側道路（公道）", fs, C["sub"], 700))
        nx, ny = P(2300, -2300)
        out.append(_t(nx, ny, "北側道路（公道）", fs, C["sub"], 700, rot=90))
        out.append(_t(nx - fs * 1.9, ny, "幅員 6.462m", fs * .9, C["sub"], 600, rot=90))
        out.append(compass(u0 + 1000, v0 + 900, 560, NORTH_TILT + 90))
    else:
        out.append(_t((ne[0] + u1) / 2 + 150, (v0 + v1) / 2 + 1200, "東側道路（公道）", fs, C["sub"], 700, rot=90))
        out.append(_t(2300, -2300, "北側道路（公道）", fs, C["sub"], 700))
        out.append(_t(2300, -2300 + fs * 1.5, "幅員 6.462m", fs * .9, C["sub"], 600))
        out.append(compass(u1 - 2000, v1 - 1300, 560, NORTH_TILT))
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    Path(sys.argv[1] if len(sys.argv) > 1 else "site.svg").write_text(site_svg(), encoding="utf-8")
