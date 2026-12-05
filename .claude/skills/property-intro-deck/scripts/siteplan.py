"""配置概略図（敷地・道路・建物）を JSON から SVG にする.

座標は間取り図と同じ図面座標（mm, x=右, y=上）。表示の向きも plan.rotate に従うので、
間取り図と配置図が同じ向きで並ぶ。土地のみの物件では plan.rotate だけ書けばよい。
書き方は references/plan-json.md の「配置図」。

  python siteplan.py <work>      # out/site.svg（確認用）
"""
import json
import math

from common import config, work_path
from plans import C, View, col, compass, plan_cfg

ROAD_FILL = "#ecebe7"


def site_cfg():
    s = config().get("site_plan")
    if s is None:
        raise SystemExit("property.json に site_plan（配置図 JSON のファイル名）がありません")
    if isinstance(s, str):
        return json.loads(work_path(s).read_text(encoding="utf-8"))
    if "file" in s:
        return json.loads(work_path(s["file"]).read_text(encoding="utf-8"))
    return s


def _d(pts, close=True):
    return "M" + "L".join(f"{u:.0f},{v:.0f}" for u, v in pts) + ("Z" if close else "")


def _ang(v, direction):
    """図面上の向き（"x" か "y"）の文字を、表示で読める角度（-90〜90）にする。"""
    d = (1, 0) if direction == "x" else (0, 1)
    u, w = v.T(*d)
    a = math.degrees(math.atan2(w, u))
    while a > 90:
        a -= 180
    while a <= -90:
        a += 180
    return round(a)


def _t(u, v, s, size, color=None, weight=700, anchor="middle", rot=0):
    tr = f' transform="rotate({rot} {u:.0f} {v:.0f})"' if rot else ""
    return (f'<text x="{u:.0f}" y="{v:.0f}" font-size="{size:.0f}" font-weight="{weight}" fill="{col(color, C["ink"])}" '
            f'text-anchor="{anchor}" dominant-baseline="central"{tr}>{s}</text>')


def dim(p, q, label, size, off=420, color=None):
    """辺 p→q（表示座標）の外側 off に寸法線と数値。off の符号で側が変わる。"""
    color = color or C["sub"]
    (u0, v0), (u1, v1) = p, q
    L = math.hypot(u1 - u0, v1 - v0)
    nx, ny = (v1 - v0) / L, -(u1 - u0) / L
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
    return out + _t(mu, mv, label, size, color, 600, rot=ang)


def site_svg(width_mm=200, pt=8.6):
    sp = site_cfg()
    v = View(plan_cfg().get("rotate", 0))
    T = v.T

    def PP(pts):
        return [T(*p) for p in pts]

    lot = next((e["pts"] for e in sp["items"] if e["t"] == "lot"), None)
    if sp.get("view"):
        x0, y0, x1, y1 = sp["view"]
    else:
        xs = [p[0] for e in sp["items"] if "pts" in e and e["t"] in ("lot", "building") for p in e["pts"]]
        ys = [p[1] for e in sp["items"] if "pts" in e and e["t"] in ("lot", "building") for p in e["pts"]]
        m = max(max(xs) - min(xs), max(ys) - min(ys)) * .35
        x0, y0, x1, y1 = min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m
    c = PP([(x0, y0), (x1, y1)])
    u0, u1 = sorted(p[0] for p in c)
    v0, v1 = sorted(p[1] for p in c)
    s = (u1 - u0) / width_mm
    fs = pt * .3528 * s
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{u0:.0f} {v0:.0f} {u1 - u0:.0f} {v1 - v0:.0f}" width="{width_mm}mm" '
           f'height="{width_mm * (v1 - v0) / (u1 - u0):.2f}mm" font-family="\'Noto Sans JP\',sans-serif">',
           f'<clipPath id="siteclip"><rect x="{u0:.0f}" y="{v0:.0f}" width="{u1 - u0:.0f}" height="{v1 - v0:.0f}"/></clipPath><g clip-path="url(#siteclip)">']
    late = []
    for e in sp["items"]:
        t = e["t"]
        if t == "road":
            out.append(f'<path d="{_d(PP(e["pts"]))}" fill="{col(e.get("fill"), ROAD_FILL)}"/>')
        elif t == "boundary":
            out.append(f'<path d="{_d(PP(e["pts"]), False)}" fill="none" stroke="{C["line"]}" stroke-width="18" stroke-dasharray="160 80"/>')
        elif t == "lot":
            out.append(f'<path d="{_d(PP(e["pts"]))}" fill="{col(e.get("fill"), "#fbf8f2")}" stroke="{C["ink"]}" stroke-width="40" stroke-linejoin="round"/>')
        elif t == "building":
            out.append(f'<path d="{_d(PP(e["pts"]))}" fill="{col(e.get("fill"), C["sto"])}" stroke="{C["wall"]}" stroke-width="55"/>')
        elif t == "area":
            dash = f' stroke-dasharray="{e["dash"]}"' if e.get("dash") else ""
            out.append(f'<path d="{_d(PP(e["pts"]))}" fill="{col(e.get("fill"), "#e2e2de")}" stroke="{col(e.get("stroke"), C["wall"])}" '
                       f'stroke-width="{e.get("sw", 30)}"{dash}' + (f' fill-opacity="{e["opacity"]}"' if "opacity" in e else "") + "/>")
        elif t == "line":
            dash = f' stroke-dasharray="{e["dash"]}"' if e.get("dash") else ""
            out.append(f'<path d="{_d(PP(e["pts"]), False)}" fill="none" stroke="{col(e.get("color"), C["line"])}" stroke-width="{e.get("w", 18)}"{dash}/>')
        elif t == "arrow":
            a0, a1 = T(*e["pts"][-2]), T(*e["pts"][-1])
            ang = math.degrees(math.atan2(a1[1] - a0[1], a1[0] - a0[0]))
            color = col(e.get("color"), C["accent"])
            h = e.get("head", 300)
            if e.get("w", 60):
                out.append(f'<path d="{_d(PP(e["pts"]), False)}" fill="none" stroke="{color}" stroke-width="{e.get("w", 60)}"/>')
            out.append(f'<path d="M0,0l{-h},{-h * .567:.0f}l0,{h * 1.133:.0f}z" fill="{color}" transform="translate({a1[0]:.0f} {a1[1]:.0f}) rotate({ang:.1f})"/>')
            if e.get("label"):
                lu, lv = T(*e["label_at"]) if e.get("label_at") else a0
                late.append(_t(lu, lv, e["label"], fs * .9, color, 700))
        elif t == "dim":
            late.append(dim(T(*e["a"]), T(*e["b"]), e["s"], fs * .9, off=e.get("off", 500)))
        elif t == "label":
            u, w = T(*e["at"])
            rot = _ang(v, e.get("dir", "x"))
            size = fs * e.get("size", 1.0)
            dn = (-math.sin(math.radians(rot)), math.cos(math.radians(rot)))   # 読む向きでの「下」
            sub = e.get("sub")
            k = size * .7 if sub and e.get("stack", "center") == "center" else 0
            late.append(_t(u - dn[0] * k, w - dn[1] * k, e["s"], size, e.get("color", "ink"), 700, e.get("anchor", "middle"), rot))
            if sub:
                g = size * e.get("gap", 1.4 if k else 1.6)
                late.append(_t(u - dn[0] * k + dn[0] * g, w - dn[1] * k + dn[1] * g, sub, size * .9,
                               e.get("sub_color", "sub"), 600, e.get("anchor", "middle"), rot))
        else:
            raise SystemExit(f"配置図の要素 t={t!r} は使えません（references/plan-json.md）")
    out.append("</g>")
    out += late
    cp = sp.get("compass", {})
    corner = cp.get("corner", "top-left")
    r = cp.get("r", fs * 2.3)
    ix, iy = cp.get("inset", (r * 1.8, r * 1.6))
    cu = u0 + ix if "left" in corner else u1 - ix
    cv = v0 + iy if "top" in corner else v1 - iy
    tilt = (plan_cfg().get("north_deg", 0) + v.r) % 360
    out.append(compass(round(cu), round(cv), round(r), tilt))
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    o = work_path("out")
    o.mkdir(exist_ok=True)
    (o / "site.svg").write_text(site_svg(), encoding="utf-8")
    print(o / "site.svg")
