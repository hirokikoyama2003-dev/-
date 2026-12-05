"""間取り図（販売図面スタイル）を JSON から SVG にする.

座標は図面座標（mm, 実寸）：x = 図面の右、y = 図面の上。元図面の通り芯から読み取る。
表示の向きは property.json の plan.rotate（時計回り 0/90/180/270）。真北は plan.north_deg
（図面の上から時計回りの角度）。書き方は references/plan-json.md。

  python plans.py <work>            # out/plan-<階>.svg を書き出す（確認用）
"""
import json
import math
import sys
from itertools import count

from common import config, work_path

C = {
    "ink": "#26303a", "sub": "#6b7480", "wall": "#2f3740", "line": "#8b939c", "thin": "#b9c0c7",
    "room": "#fbf8f2", "ldk": "#f7efe1", "wet": "#e6eff4", "sto": "#efe7d8", "hall": "#f3f1ec",
    "garage": "#e7e7e4", "out": "#eceeea", "loft": "#f4ecdc", "void": "#ffffff", "roof": "#eef0f2",
    "doma": "#e9e5de", "heat": "#c9824f", "win": "#7fa3bd", "accent": "#a5824c", "white": "#ffffff",
}
LEGEND = (("ldk", "LDK"), ("room", "居室"), ("wet", "水まわり"), ("sto", "収納"), ("loft", "ロフト"))
WALL = {"ext": 150, "int": 95}
_ids = count(1)


def col(v, default=None):
    if v is None:
        return default
    return C.get(v, v)


class View:
    """図面座標 → 表示座標（SVG, 下向き v）。rotate は時計回り。"""

    def __init__(self, rotate=0):
        self.r = int(rotate) % 360
        if self.r not in (0, 90, 180, 270):
            raise SystemExit("plan.rotate は 0 / 90 / 180 / 270 のいずれか")

    def T(self, x, y):
        return {0: (x, -y), 90: (y, x), 180: (-x, y), 270: (-y, -x)}[self.r]

    def side(self, drawing_side):
        """図面の辺（top/bottom/left/right）が表示でどの辺になるか。"""
        d = {"top": (0, 1), "bottom": (0, -1), "right": (1, 0), "left": (-1, 0)}[drawing_side]
        u, v = self.T(*d)
        return "bottom" if v > 0 else "top" if v < 0 else "right" if u > 0 else "left"

    def swap(self):
        return self.r in (90, 270)


def wall_w(w):
    return WALL.get(w, w) if isinstance(w, str) else (w if w is not None else WALL["int"])


def _attrs(e, fill_default="none"):
    a = f'fill="{col(e.get("fill"), fill_default)}"'
    if e.get("stroke"):
        a += f' stroke="{col(e["stroke"])}" stroke-width="{e.get("sw", 14)}"'
    if e.get("dash"):
        a += f' stroke-dasharray="{e["dash"]}"'
    if e.get("rx"):
        a += f' rx="{e["rx"]}"'
    if e.get("opacity") is not None:
        a += f' opacity="{e["opacity"]}"'
    return a


class Painter:
    def __init__(self, view):
        self.V = view

    # --- primitives (図面座標)
    def rect(self, r, attrs):
        x0, x1, y0, y1 = r
        u0, v0 = self.V.T(x0, y0)
        u1, v1 = self.V.T(x1, y1)
        return f'<rect x="{min(u0, u1):.1f}" y="{min(v0, v1):.1f}" width="{abs(u1 - u0):.1f}" height="{abs(v1 - v0):.1f}" {attrs}/>'

    def pts(self, pts):
        return " ".join("{:.1f},{:.1f}".format(*self.V.T(x, y)) for x, y in pts)

    def line(self, a, b, color, w, extra=""):
        u0, v0 = self.V.T(*a)
        u1, v1 = self.V.T(*b)
        return f'<line x1="{u0:.1f}" y1="{v0:.1f}" x2="{u1:.1f}" y2="{v1:.1f}" stroke="{color}" stroke-width="{w}" {extra}/>'

    def polyline(self, pts, color, w, extra=""):
        return f'<polyline points="{self.pts(pts)}" fill="none" stroke="{color}" stroke-width="{w}" {extra}/>'

    def text(self, at, s, size, color=None, weight=600, anchor="middle", extra=""):
        u, v = self.V.T(*at)
        return (f'<text x="{u:.1f}" y="{v:.1f}" font-size="{size:.1f}" font-weight="{weight}" fill="{color or C["ink"]}" '
                f'text-anchor="{anchor}" dominant-baseline="central" {extra}>{s}</text>')

    # --- elements
    def el_rect(self, e):
        return self.rect(e["r"], _attrs(e, "none"))

    def el_poly(self, e):
        return f'<polygon points="{self.pts(e["pts"])}" {_attrs(e, "none")}/>'

    def el_hatch(self, e):
        x0, x1, y0, y1 = e["r"]
        u0, v0 = self.V.T(x0, y0)
        u1, v1 = self.V.T(x1, y1)
        ua, ub, va, vb = min(u0, u1), max(u0, u1), min(v0, v1), max(v0, v1)
        cid = f"h{next(_ids)}"
        step = e.get("step", 260)
        d, s = "", ua - (vb - va)
        while s < ub:
            d += f"M{s:.0f},{vb:.0f}L{s + (vb - va):.0f},{va:.0f}"
            s += step
        return (f'<clipPath id="{cid}"><rect x="{ua}" y="{va}" width="{ub - ua}" height="{vb - va}"/></clipPath>'
                f'<g clip-path="url(#{cid})"><path d="{d}" stroke="{col(e.get("color"), "#d3d3cf")}" stroke-width="{e.get("w", 10)}" fill="none"/></g>')

    def el_wall(self, e):
        return self.line(e["a"], e["b"], C["wall"], wall_w(e.get("w", "int")), 'stroke-linecap="square"')

    def _normal(self, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if abs(dx) < 1e-6:
            return 1.0, 0.0
        if abs(dy) < 1e-6:
            return 0.0, 1.0
        L = math.hypot(dx, dy)
        n = (-dy / L, dx / L)
        return n if n[0] + n[1] >= 0 else (-n[0], -n[1])

    def el_window(self, e):
        a, b = e["a"], e["b"]
        t = wall_w(e.get("w", "ext"))
        nx, ny = self._normal(a, b)
        out = self.line(a, b, "#ffffff", t + 2)
        for d in (-t * .22, t * .22):
            out += self.line((a[0] + nx * d, a[1] + ny * d), (b[0] + nx * d, b[1] + ny * d), C["win"], 22)
        for p in (a, b):
            out += self.line((p[0] - nx * t / 2, p[1] - ny * t / 2), (p[0] + nx * t / 2, p[1] + ny * t / 2), C["wall"], 20)
        return out

    def _gap(self, a, b, t, bg):
        return self.line(a, b, col(bg, "#ffffff"), t + 2)

    def el_door(self, e):
        h, c, o = e["hinge"], e["closed"], e["open"]
        t = wall_w(e.get("w", "int"))
        r = math.hypot(c[0] - h[0], c[1] - h[1])
        out = self._gap(h, c, t, e.get("bg"))
        out += self.line(h, o, C["wall"], 22)
        hu, hv = self.V.T(*h)
        cu, cv = self.V.T(*c)
        ou, ov = self.V.T(*o)
        a0 = math.atan2(cv - hv, cu - hu)
        a1 = math.atan2(ov - hv, ou - hu)
        sweep = 1 if (a1 - a0 + math.pi) % (2 * math.pi) - math.pi > 0 else 0
        return out + (f'<path d="M{cu:.1f},{cv:.1f} A{r:.1f},{r:.1f} 0 0 {sweep} {ou:.1f},{ov:.1f}" fill="none" '
                      f'stroke="{C["line"]}" stroke-width="14" stroke-dasharray="40 30"/>')

    def el_folding(self, e):
        a, b = e["a"], e["b"]
        t = wall_w(e.get("w", "int"))
        nx, ny = self._normal(a, b)
        depth, side = e.get("depth", 180), e.get("side", 1)
        out = self._gap(a, b, t, e.get("bg"))
        pts = []
        for i in range(5):
            f = i / 4
            off = depth * side if i % 2 else 0
            pts.append((a[0] + (b[0] - a[0]) * f + nx * off, a[1] + (b[1] - a[1]) * f + ny * off))
        return out + self.polyline(pts, C["line"], 16)

    def el_sliding(self, e):
        """引戸：開口＋2枚の戸（壁の中で少しずらす）。"""
        a, b = e["a"], e["b"]
        t = wall_w(e.get("w", "int"))
        nx, ny = self._normal(a, b)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        out = self._gap(a, b, t, e.get("bg"))
        out += self.line((a[0] + nx * t * .2, a[1] + ny * t * .2), (mid[0] + nx * t * .2 + (b[0] - a[0]) * .06, mid[1] + ny * t * .2 + (b[1] - a[1]) * .06), C["wall"], 22)
        out += self.line((mid[0] - nx * t * .2 - (b[0] - a[0]) * .06, mid[1] - ny * t * .2 - (b[1] - a[1]) * .06), (b[0] - nx * t * .2, b[1] - ny * t * .2), C["wall"], 22)
        return out

    def el_opening(self, e):
        return self._gap(e["a"], e["b"], wall_w(e.get("w", "int")), e.get("bg"))

    def el_line(self, e):
        extra = ""
        if e.get("dash"):
            extra += f'stroke-dasharray="{e["dash"]}" '
        if e.get("cap"):
            extra += f'stroke-linecap="{e["cap"]}" '
        return self.line(e["a"], e["b"], col(e.get("color"), C["line"]), e.get("w", 14), extra.strip())

    def el_polyline(self, e):
        extra = ""
        if e.get("dash"):
            extra += f'stroke-dasharray="{e["dash"]}" '
        if e.get("join"):
            extra += f'stroke-linejoin="{e["join"]}" '
        return self.polyline(e["pts"], col(e.get("color"), C["line"]), e.get("w", 14), extra.strip())

    def el_ellipse(self, e):
        u, v = self.V.T(*e["c"])
        ax, ay = e["r"]
        rx, ry = (ay, ax) if self.V.swap() else (ax, ay)
        return f'<ellipse cx="{u:.0f}" cy="{v:.0f}" rx="{rx}" ry="{ry}" {_attrs(e, "none")}/>'

    def el_text(self, e):
        return self.text(e["at"], e["s"], e.get("size", 150), col(e.get("color"), C["sub"]), e.get("weight", 600))

    def el_stairs(self, e):
        x0, x1, y0, y1 = e["r"]
        n, out = e.get("n", 4), ""
        for i in range(1, n):
            if e.get("axis", "x") == "x":
                x = x0 + (x1 - x0) * i / n
                out += self.line((x, y0), (x, y1), C["line"], 12)
            else:
                y = y0 + (y1 - y0) * i / n
                out += self.line((x0, y), (x1, y), C["line"], 12)
        return out

    def el_arrow(self, e):
        color, w, head = col(e.get("color"), C["ink"]), e.get("w", 18), e.get("head", 150)
        pts = e["pts"]
        out = self.polyline(pts, color, w, 'stroke-linejoin="round"')
        ua, va = self.V.T(*pts[-2])
        ub, vb = self.V.T(*pts[-1])
        ang = math.atan2(vb - va, ub - ua)
        p1 = (ub - head * math.cos(ang - .45), vb - head * math.sin(ang - .45))
        p2 = (ub - head * math.cos(ang + .45), vb - head * math.sin(ang + .45))
        return out + f'<path d="M{ub:.1f},{vb:.1f}L{p1[0]:.1f},{p1[1]:.1f}L{p2[0]:.1f},{p2[1]:.1f}z" fill="{color}"/>'

    def el_heat(self, e):
        return self.rect(e["r"], f'fill="{C["heat"]}" fill-opacity=".08" stroke="{C["heat"]}" stroke-width="14" stroke-dasharray="70 45" rx="40"')

    def el_car(self, e):
        u, v = self.V.T(*e["at"])
        L, W = e.get("len", 4700), e.get("wid", 1700)
        along_y = e.get("dir", "y") == "y"
        if along_y != self.V.swap():
            L, W = W, L
        return (f'<rect x="{u - L / 2:.0f}" y="{v - W / 2:.0f}" width="{L}" height="{W}" rx="260" '
                f'fill="none" stroke="{C["thin"]}" stroke-width="16" stroke-dasharray="50 40"/>')

    def label(self, e, fs):
        big = {"room": 1.0, "small": .86, "tiny": .8}[e.get("size", "room")]
        lines = e["name"].split("\n")
        size = fs * big
        lh = size * 1.15
        sub_size = fs * .8
        sub = e.get("sub")
        total = lh * len(lines) + (sub_size * 1.15 if sub else 0)
        u, v = self.V.T(*e["at"])
        top = v - total / 2
        halo = 'paint-order="stroke" stroke="#ffffff" stroke-opacity=".85" stroke-width="{:.0f}" stroke-linejoin="round"'
        out = ""
        for i, ln in enumerate(lines):
            out += (f'<text x="{u:.1f}" y="{top + lh * (i + .5):.1f}" font-size="{size:.1f}" font-weight="700" '
                    f'fill="{C["ink"]}" text-anchor="middle" dominant-baseline="central" {halo.format(size * .22)}>{ln}</text>')
        if sub:
            out += (f'<text x="{u:.1f}" y="{top + lh * len(lines) + sub_size * .62:.1f}" font-size="{sub_size:.1f}" '
                    f'font-weight="600" fill="{C["accent"]}" text-anchor="middle" dominant-baseline="central" '
                    f'{halo.format(sub_size * .22)}>{sub}</text>')
        return out


ORDER = None  # 要素は書かれた順に描く（下から上）。ラベルは最後。


def compass(cx, cy, r, tilt, color=None):
    """方位記号。tilt = 表示上の真北（上から時計回りの角度）。"""
    color = color or C["ink"]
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


# ------------------------------------------------------------------ config

def plan_cfg():
    return config().get("plan", {})


def load_floor(f):
    """plan.floors[] の1件 → 図面 JSON（items）。"""
    if isinstance(f, dict) and "items" in f:
        return f
    path = work_path(f["file"] if isinstance(f, dict) else f)
    return json.loads(path.read_text(encoding="utf-8"))


def floors():
    return [(f, load_floor(f)) for f in plan_cfg().get("floors", [])]


def extent():
    """全フロア共通の範囲（図面座標）。plan.extent、なければ全フロアの壁の外接矩形。"""
    if plan_cfg().get("extent"):
        return plan_cfg()["extent"]
    xs, ys = [], []
    for _, fl in floors():
        for e in fl["items"]:
            if e.get("t") == "wall":
                xs += [e["a"][0], e["b"][0]]
                ys += [e["a"][1], e["b"][1]]
    if not xs:
        raise SystemExit("plan.extent を指定するか、各フロアに壁（t: wall）を入れてください")
    return [min(xs), min(ys), max(xs), max(ys)]


def view():
    return View(plan_cfg().get("rotate", 0))


def north_display(v=None):
    """表示上の真北（上から時計回りの角度）。"""
    v = v or view()
    return (plan_cfg().get("north_deg", 0) + v.r) % 360


def display_box(v, ext):
    x0, y0, x1, y1 = ext
    (ua, va), (ub, vb) = v.T(x0, y0), v.T(x1, y1)
    return min(ua, ub), max(ua, ub), min(va, vb), max(va, vb)


def floor_svg(fl, fit=None, scale=None, label_pt=9.5, pad=(500, 1100, 900, 500), roads=True):
    """1フロアの SVG。fit=(幅mm, 高さmm) に収まる縮尺（全フロア共通の範囲で決まる）。pad=(上,右,下,左) 実寸 mm。"""
    v = view()
    P = Painter(v)
    umin, umax, vmin, vmax = display_box(v, extent())
    top, right, bottom, left = pad
    u0, v0 = umin - left, vmin - top
    w, h = umax - umin + left + right, vmax - vmin + top + bottom
    if scale is None:
        scale = min(fit[0] / w, fit[1] / h) if fit else 1 / 90
    fs = label_pt * 0.3528 / scale
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{u0} {v0} {w} {h}" width="{w * scale:.2f}mm" height="{h * scale:.2f}mm" '
           f'font-family="\'Noto Sans JP\',sans-serif">']
    labels = []
    for e in fl["items"]:
        t = e.get("t")
        if t == "label":
            labels.append(e)
            continue
        fn = getattr(P, f"el_{t}", None)
        if fn is None:
            raise SystemExit(f"間取りの要素 t={t!r} は使えません（references/plan-json.md）")
        out.append(fn(e))
    out += [P.label(e, fs) for e in labels]
    if roads:
        rs = fs * .84
        st = f'font-size="{rs:.0f}" font-weight="700" fill="{C["sub"]}" text-anchor="middle" dominant-baseline="central" letter-spacing="{rs * .3:.0f}"'
        for side, name in plan_cfg().get("roads", {}).items():
            d = v.side(side)
            if d == "bottom":
                x, y, rot = (umin + umax) / 2, vmax + bottom * .55, 0
            elif d == "top":
                x, y, rot = (umin + umax) / 2, vmin - top * .55, 0
            elif d == "right":
                x, y, rot = umax + right * .55, (vmin + vmax) / 2, 90
            else:
                x, y, rot = umin - left * .55, (vmin + vmax) / 2, -90
            tr = f' transform="rotate({rot} {x:.0f} {y:.0f})"' if rot else ""
            out.append(f'<text x="{x:.0f}" y="{y:.0f}" {st}{tr}>{name}</text>')
    out.append("</svg>")
    return "\n".join(out)


def compass_svg(size_mm=(20, 17.5)):
    return (f'<svg class="comp" viewBox="-80 -70 160 140" width="{size_mm[0]}mm" height="{size_mm[1]}mm">'
            f'{compass(0, 0, 40, north_display())}</svg>')


def legend_keys():
    """図面で使っている色だけを凡例に出す。"""
    used = set()
    heat = win = False
    for _, fl in floors():
        for e in fl["items"]:
            if e.get("t") in ("rect", "poly") and e.get("fill") in C:
                used.add(e["fill"])
            heat |= e.get("t") == "heat"
            win |= e.get("t") == "window"
    return [(k, n) for k, n in LEGEND if k in used], heat, win


if __name__ == "__main__":
    o = work_path("out")
    o.mkdir(exist_ok=True)
    for f, fl in floors():
        name = f.get("name") if isinstance(f, dict) else fl.get("name", "floor")
        (o / f"plan-{name}.svg").write_text(floor_svg(fl, scale=1 / 50), encoding="utf-8")
        print(o / f"plan-{name}.svg")
    sys.exit(0)
