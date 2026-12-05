"""デッキ用の地図（グレー基調・物件名ボックス・徒歩ルート）を SVG で作る.

地図：国土地理院ベクトルタイル（最適化ベクトルタイル）を加工。施設・公園：© OpenStreetMap contributors。
座標は m（x=東, y=北）。SVG 上は y を反転して描く。ラベルは重ならない位置を自動で選ぶ。

  python maps.py locate <work>   # 区画を決めるための確認図（10mグリッド付き）→ out/locate.svg
"""
import itertools
import math
import sys

from common import config, lot_center, lot_polygon, m10, work_path
from geo import gsi, lines_of
from places import CATS, facilities, gsi_stations, parks, point_of, resolve, station, stations

COL = dict(ground="#efefec", bld="#e3e3df", bld_line="#d5d5d0", road="#ffffff", road_case="#d3d3ce",
           major="#ffffff", major_case="#bcbcb6", water="#d3dce1", park="#d6e0cc", park_line="#c3d0b6",
           ink="#2b2b2b", sub="#6e6e6e", rail="#9c8456", rail2="#a9a9a4", town="#a3a39d", parkname="#55704a")
BRAND = "#4a3f2e"      # 物件名ボックス
CREAM = "#e9dfc6"
ROUTE = "#8c7550"      # 徒歩ルート
ROAD_W = {"3m未満": 2.6, "3m-5.5m未満": 4.3, "5.5m-13m未満": 7.5, "13m-19.5m未満": 13, "19.5m以上": 19}

_ids = itertools.count(1)


def name_lines():
    n = config().get("name_en", ["Property", ""])
    return [x for x in n if x] if isinstance(n, list) else [n]


def warn(msg):
    print(f"注意: {msg}", file=sys.stderr)


def tw(s, size):
    """文字列のおおよその幅。"""
    return size * sum(1.0 if ord(ch) > 255 else .58 for ch in s)


class Canvas:
    def __init__(self, x0, x1, y0, y1, wmm):
        self.uid = next(_ids)
        self.x0, self.x1, self.y0, self.y1 = x0, x1, y0, y1
        self.wmm = wmm
        self.s = (x1 - x0) / wmm          # m / mm
        self.hmm = (y1 - y0) / self.s
        self.boxes = []                   # ラベル配置用の占有範囲（m）

    def pt(self, pt):
        return pt * 0.3528 * self.s       # pt → m

    def header(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{self.x0:.1f} {-self.y1:.1f} {self.x1 - self.x0:.1f} {self.y1 - self.y0:.1f}" '
                f'width="{self.wmm:.2f}mm" height="{self.hmm:.2f}mm" font-family="\'Noto Sans JP\',sans-serif">'
                f'<defs><clipPath id="clip{self.uid}"><rect x="{self.x0}" y="{-self.y1}" width="{self.x1 - self.x0}" height="{self.y1 - self.y0}"/></clipPath></defs>'
                f'<g clip-path="url(#clip{self.uid})">')

    def inside(self, x, y, m=0):
        return self.x0 - m <= x <= self.x1 + m and self.y0 - m <= y <= self.y1 + m

    # --- ラベル配置
    def occupy(self, box):
        self.boxes.append(box)

    def cost(self, box):
        x0, y0, x1, y1 = box
        c = 0.0
        for a in self.boxes:
            ox = max(0, min(x1, a[2]) - max(x0, a[0]))
            oy = max(0, min(y1, a[3]) - max(y0, a[1]))
            c += ox * oy
        m = self.pt(4)
        out = max(0, self.x0 + m - x0) + max(0, x1 - (self.x1 - m)) + max(0, self.y0 + m - y0) + max(0, y1 - (self.y1 - m))
        return c + out * (x1 - x0 + y1 - y0) * 4

    def place(self, cands):
        """cands: [(score_bias, box, payload)] → 最も重なりの少ない候補。"""
        best = min(cands, key=lambda c: self.cost(c[1]) + c[0])
        self.occupy(best[1])
        return best


def extent(cx, cy, wmm, hmm, mpm):
    return (cx - wmm * mpm / 2, cx + wmm * mpm / 2, cy - hmm * mpm / 2, cy + hmm * mpm / 2)


def fit(points, wmm, hmm, margin=(.72, .74), min_mpm=2.6):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    mpm = max((max(xs) - min(xs)) / (wmm * margin[0]), (max(ys) - min(ys)) / (hmm * margin[1]), min_mpm)
    return (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, mpm


def d_of(lines, close=False):
    return "".join("M" + "L".join(f"{p[0]:.1f},{-p[1]:.1f}" for p in ln) + ("Z" if close else "") for ln in lines if len(ln) >= 2)


def text(c, x, y, s, pt, color=None, weight=700, anchor="middle", halo=True, extra=""):
    size = c.pt(pt)
    h = f'paint-order="stroke" stroke="#ffffff" stroke-width="{size * .28:.1f}" stroke-linejoin="round" ' if halo else ""
    return (f'<text x="{x:.1f}" y="{-y:.1f}" font-size="{size:.2f}" font-weight="{weight}" fill="{color or COL["ink"]}" '
            f'text-anchor="{anchor}" dominant-baseline="central" {h}{extra}>{s}</text>')


# ------------------------------------------------------------------ layers

def roads_svg(c, min_class=0, scale_w=1.0, case_extra=4):
    order = list(ROAD_W)
    groups = {k: [] for k in order}
    for f in gsi():
        if f["layer"] != "RdCL":
            continue
        k = f["props"].get("vt_rnkwidth")
        if k not in groups or order.index(k) < min_class:
            continue
        for ln in lines_of(f):
            if any(c.inside(p[0], p[1], 60) for p in ln):
                groups[k].append(ln)
    out = []
    for fill in (False, True):
        for k in order:
            if not groups[k]:
                continue
            w = ROAD_W[k] * scale_w
            major = order.index(k) >= 2
            col = (COL["major"] if major else COL["road"]) if fill else (COL["major_case"] if major else COL["road_case"])
            sw = w if fill else w + case_extra * c.s / 6
            out.append(f'<path d="{d_of(groups[k])}" fill="none" stroke="{col}" stroke-width="{sw:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(out)


def buildings_svg(c):
    rings = [r for f in gsi() if f["layer"] == "BldA" for r in lines_of(f) if any(c.inside(p[0], p[1], 20) for p in r)]
    return f'<path d="{d_of(rings, True)}" fill="{COL["bld"]}" stroke="{COL["bld_line"]}" stroke-width="{c.s * .06:.2f}"/>' if rings else ""


def water_svg(c):
    rings = [r for f in gsi() if f["layer"] == "WA" for r in lines_of(f)]
    return f'<path d="{d_of(rings, True)}" fill="{COL["water"]}"/>' if rings else ""


def parks_svg(c):
    return "".join(f'<path d="{d_of([p["geom"]], True)}" fill="{COL["park"]}" stroke="{COL["park_line"]}" stroke-width="{c.s * .1:.1f}"/>'
                   for p in parks() if any(c.inside(x, y, 50) for x, y in p["geom"]))


def home_lines():
    """主に使う路線名（stations[].line）。地図上でこの路線を金色、他を灰色にする。"""
    return {s.get("line") for s in config().get("stations", []) if s.get("line")}


def rails_svg(c, width_mm=1.0):
    """鉄道。駅注記と路線注記から路線を推定するのは難しいため、主要駅を結ぶ線に近いものを金色にする。"""
    st = stations()
    chain = [(s["x"], s["y"]) for s in st]
    out = []
    w = width_mm * c.s
    for f in gsi():
        if f["layer"] != "RailCL":
            continue
        for ln in lines_of(f):
            if not any(c.inside(p[0], p[1], 100) for p in ln):
                continue
            mid = ln[len(ln) // 2]
            near = len(chain) >= 2 and min(_seg_dist(mid, a, b) for a, b in zip(chain, chain[1:])) < 120
            col = COL["rail"] if near else COL["rail2"]
            if f["props"].get("vt_railstate") in ("地下", "トンネル"):
                out.append(f'<path d="{d_of([ln])}" fill="none" stroke="#ffffff" stroke-width="{w * 1.5:.1f}"/>'
                           f'<path d="{d_of([ln])}" fill="none" stroke="{col}" stroke-width="{w:.1f}" stroke-dasharray="{w * 1.6:.1f} {w * 1.1:.1f}" opacity=".9"/>')
            else:
                out.append(f'<path d="{d_of([ln])}" fill="none" stroke="#ffffff" stroke-width="{w * 1.8:.1f}"/>'
                           f'<path d="{d_of([ln])}" fill="none" stroke="{col}" stroke-width="{w:.1f}"/>')
    return "".join(out)


def _seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy or 1e-9
    t = max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.dist(p, (a[0] + t * vx, a[1] + t * vy))


def base(c, buildings=True, min_class=0, scale_w=1.25, case_extra=6, rail_w=1.0):
    out = [c.header(), f'<rect x="{c.x0}" y="{-c.y1}" width="{c.x1 - c.x0}" height="{c.y1 - c.y0}" fill="{COL["ground"]}"/>',
           parks_svg(c), water_svg(c)]
    if buildings:
        out.append(buildings_svg(c))
    out.append(roads_svg(c, min_class, scale_w, case_extra))
    out.append(rails_svg(c, rail_w))
    return out


def town_names(c, pt=7.2):
    out = []
    for f in gsi():
        if f["layer"] == "Anno" and f["props"].get("vt_code") == 800 and f["type"] == "Point":
            x, y = f["coords"]
            if c.inside(x, y, -c.pt(20)):
                s = f["props"]["vt_text"]
                w = tw(s, c.pt(pt)) + c.pt(1.5) * len(s)
                box = (x - w / 2, y - c.pt(pt) * .6, x + w / 2, y + c.pt(pt) * .6)
                if c.cost(box) > 0:
                    continue
                c.occupy(box)
                out.append(text(c, x, y, s, pt, COL["town"], 700, extra=f'letter-spacing="{c.pt(1.5):.1f}"'))
    return "".join(out)


def park_names(c, pt=7.4, min_area=6000):
    out, seen = [], set()
    for p in parks():
        nm = p["tags"].get("name")
        g = p["geom"]
        if not nm or nm in seen or len(g) < 3:
            continue
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(g, g[1:] + g[:1]))) / 2
        cx, cy = sum(q[0] for q in g) / len(g), sum(q[1] for q in g) / len(g)
        if area >= min_area * (c.s / 5) ** 2 and c.inside(cx, cy, -c.pt(16)):
            w = tw(nm, c.pt(pt))
            box = (cx - w / 2, cy - c.pt(pt) * .6, cx + w / 2, cy + c.pt(pt) * .6)
            if c.cost(box) > 0:
                continue
            seen.add(nm)
            c.occupy(box)
            out.append(text(c, cx, cy, nm, pt, COL["parkname"], 800))
    return "".join(out)


# ------------------------------------------------------------------ marks

def lot_svg(c):
    return f'<path d="{d_of([lot_polygon()], True)}" fill="{BRAND}" stroke="#ffffff" stroke-width="{c.pt(.4):.1f}"/>'


def box_marker(c, x, y, pt=7.0, avoid=()):
    """物件名ボックス（三角の先が地点）。avoid の地点（駅など）がボックスの下に隠れるときは、ボックスを地点の下側に置く。"""
    size = c.pt(pt)
    names = name_lines()
    w = max(size * 5.0, max(tw(n, size) for n in names) + size * 1.2)
    tri = size * .9
    hh = max(w, size * (1.4 * len(names) + 1.2)) if len(names) > 1 else size * 2.6
    pad = size * 1.2

    def box(sign):
        b = y + sign * tri
        return (x - w / 2, min(b, b + sign * hh), x + w / 2, max(b, b + sign * hh))

    def hits(bx):
        return sum(1 for (ax, ay) in avoid if bx[0] - pad <= ax <= bx[2] + pad and bx[1] - pad <= ay <= bx[3] + pad)

    sign = 1
    if hits(box(1)) and hits(box(-1)) < hits(box(1)):
        sign = -1
    bx = box(sign)
    c.occupy(bx)
    bot = y + sign * tri
    out = (f'<g><path d="M{x - tri * .8:.1f},{-bot:.1f}L{x:.1f},{-y:.1f}L{x + tri * .8:.1f},{-bot:.1f}Z" fill="{BRAND}"/>'
           f'<rect x="{bx[0]:.1f}" y="{-bx[3]:.1f}" width="{w:.1f}" height="{hh:.1f}" fill="{BRAND}"/>')
    cy = (bx[1] + bx[3]) / 2
    n = len(names)
    for i, ln in enumerate(names):
        yy = cy + size * 1.24 * ((n - 1) / 2 - i)
        out += (f'<text x="{x:.1f}" y="{-yy:.1f}" font-size="{size:.2f}" fill="{CREAM}" font-family="\'Jost\',sans-serif" '
                f'font-weight="400" text-anchor="middle" dominant-baseline="central">{ln}</text>')
    return out + "</g>"


def station_tag(c, x, y, name, pt=7.2, main=False):
    """駅の丸＋名札。名札の位置は自動。"""
    size = c.pt(pt)
    label = name + "駅"
    wbox, hbox = tw(label, size) + size * 1.2, size * 1.75
    cands = []
    for dx, dy, bias in ((0, 1, 0), (-1, .5, 1), (1, .5, 1), (0, -1, 2), (-1, -.5, 3), (1, -.5, 3), (-1.2, 0, 4), (1.2, 0, 4)):
        bx = x + dx * (wbox / 2 + size * .9)
        by = y + dy * (hbox / 2 + size * 1.1)
        cands.append((bias * size * size, (bx - wbox / 2, by - hbox / 2, bx + wbox / 2, by + hbox / 2), (bx, by)))
    _, _, (bx, by) = c.place(cands)
    fill, tcol, stroke = (BRAND, CREAM, BRAND) if main else ("#ffffff", COL["ink"], "#8d8d88")
    return (f'<line x1="{x:.1f}" y1="{-y:.1f}" x2="{bx:.1f}" y2="{-by:.1f}" stroke="#8d8d88" stroke-width="{size * .1:.1f}"/>'
            f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{size * .4:.1f}" fill="#ffffff" stroke="{COL["ink"]}" stroke-width="{size * .2:.1f}"/>'
            f'<rect x="{bx - wbox / 2:.1f}" y="{-by - hbox / 2:.1f}" width="{wbox:.1f}" height="{hbox:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{size * .1:.1f}"/>'
            + text(c, bx, by, label, pt, tcol, 700, halo=False))


def fac_marker(c, f, pt=7.6):
    r = c.pt(pt) * .78
    c.occupy((f["x"] - r, f["y"] - r, f["x"] + r, f["y"] + r))
    return (f'<g><circle cx="{f["x"]:.1f}" cy="{-f["y"]:.1f}" r="{r:.1f}" fill="{CATS[f["cat"]][0]}" stroke="#ffffff" stroke-width="{r * .22:.1f}"/>'
            + text(c, f["x"], f["y"], str(f["no"]), pt, "#ffffff", 800, halo=False) + "</g>")


def route_svg(c, path, w_pt=2.2, color=ROUTE, arrow=False):
    d = d_of([path])
    out = (f'<path d="{d}" fill="none" stroke="#ffffff" stroke-width="{c.pt(w_pt * 2.2):.1f}" stroke-linecap="round" stroke-linejoin="round" opacity=".9"/>'
           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{c.pt(w_pt):.1f}" stroke-linecap="round" stroke-linejoin="round" '
           f'stroke-dasharray="{c.pt(w_pt * 1.6):.1f} {c.pt(w_pt * 1.4):.1f}"/>')
    if arrow and len(path) > 1:
        (xa, ya), (xb, yb) = path[-2], path[-1]
        ang = math.degrees(math.atan2(-(yb - ya), xb - xa))
        s = c.pt(w_pt * 2.6)
        out += (f'<path d="M0,0L{-s:.1f},{-s * .6:.1f}L{-s:.1f},{s * .6:.1f}Z" fill="{color}" '
                f'transform="translate({xb:.1f} {-yb:.1f}) rotate({ang:.1f})"/>')
    return out


def chip(c, near, main, sub, pt=7.8):
    """白地の注記（例：西小山駅まで 徒歩5分／道路距離 約360m）。near の近くの空いた場所に置き、引出線を引く。"""
    size = c.pt(pt)
    w = max(tw(main, size), tw(sub, size * .82)) + size * 1.6
    h = size * 2.9
    x, y = near
    cands = []
    for ang in range(0, 360, 30):
        for dist in (2.2, 3.2, 4.4):
            bx = x + math.cos(math.radians(ang)) * (w / 2 + size * dist)
            by = y + math.sin(math.radians(ang)) * (h / 2 + size * dist)
            cands.append((dist * size * size * 2, (bx - w / 2, by - h / 2, bx + w / 2, by + h / 2), (bx, by)))
    _, _, (bx, by) = c.place(cands)
    return (f'<path d="M{bx:.1f},{-by:.1f}L{x:.1f},{-y:.1f}" stroke="{BRAND}" stroke-width="{c.pt(.6):.1f}"/>'
            f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{c.pt(1.5):.1f}" fill="{BRAND}"/>'
            f'<g><rect x="{bx - w / 2:.1f}" y="{-by - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#ffffff" stroke="{BRAND}" stroke-width="{size * .08:.1f}"/>'
            + text(c, bx, by + size * .55, main, pt, BRAND, 800, halo=False)
            + text(c, bx, by - size * .75, sub, max(7.0, pt * .82), COL["sub"], 600, halo=False) + "</g>")


def nice_len(m):
    """縮尺バーの長さ：m 以下で最大のきりのよい値。"""
    return max([v for v in (20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000) if v <= m] or [20])


def scale_bar(c, right=False):
    meters = nice_len((c.x1 - c.x0) * .22)
    lab = f"{meters // 1000}km" if meters >= 1000 else f"{meters}m"
    x = (c.x1 - c.pt(12) - meters) if right else c.x0 + c.pt(12)
    y = c.y0 + c.pt(10)
    h = c.pt(1.6)
    return (f'<g><rect x="{x - c.pt(3):.1f}" y="{-y - c.pt(8):.1f}" width="{meters + c.pt(6):.1f}" height="{c.pt(11.5):.1f}" fill="#ffffff" opacity=".85"/>'
            f'<rect x="{x:.1f}" y="{-y - h:.1f}" width="{meters:.1f}" height="{h:.1f}" fill="{COL["ink"]}"/>'
            + text(c, x, y + c.pt(4), "0", 7.2, COL["ink"], 600, "middle", False)
            + text(c, x + meters, y + c.pt(4), lab, 7.2, COL["ink"], 600, "middle", False) + "</g>")


def north(c, left=False):
    r = c.pt(7.5)
    x = c.x0 + c.pt(12) if left else c.x1 - c.pt(12)
    y = c.y1 - c.pt(20)
    return (f'<g><path d="M{x:.1f},{-y - r:.1f}L{x + r * .42:.1f},{-y + r * .62:.1f}L{x:.1f},{-y + r * .28:.1f}L{x - r * .42:.1f},{-y + r * .62:.1f}Z" fill="{COL["ink"]}"/>'
            + text(c, x, y + r * 1.7, "N", 7.5, COL["ink"], 700) + "</g>")


def frame_reserve(c, left_north=False, right_bar=False):
    """方位記号・縮尺の場所をラベル配置から外す。"""
    nx = c.x0 + c.pt(12) if left_north else c.x1 - c.pt(12)
    c.occupy((nx - c.pt(8), c.y1 - c.pt(34), nx + c.pt(8), c.y1))
    m = nice_len((c.x1 - c.x0) * .22)
    bx = (c.x1 - c.pt(12) - m) if right_bar else c.x0 + c.pt(12)
    c.occupy((bx - c.pt(4), c.y0, bx + m + c.pt(10), c.y0 + c.pt(20)))


def finish(c, out, left_north=False, right_bar=False):
    out.append("</g>")
    out.append(scale_bar(c, right=right_bar))
    out.append(north(c, left=left_north))
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ maps

def nearby_station_points(c, exclude=()):
    return [(n, p) for n, p in gsi_stations().items() if n not in exclude and c.inside(p[0], p[1], -c.pt(8))]


def area_map(wmm, hmm, spec):
    """エリア紹介ページの地図。spec（property.json の area_pages[].map）:
      fit: ["lot", "station:西小山", "fac:サミット", {...}]  … 収める地点（既定 lot と route）
      route: "station:西小山" など                          … 区画からの徒歩ルートと注記
      facilities: "shop" / ["サミット", ...] / "all"          … 番号マーカー
      stations: ["西小山"] / "nearby"                        … 駅の名札（既定 stations の先頭）
      labels: [{"text": "林試の森公園", "lat": .., "lon": ..}]
      mpm: 縮尺を固定したいとき（m/mm）
    """
    spec = spec or {}
    route = resolve(spec["route"]) if spec.get("route") else None
    fac_sel = spec.get("facilities")
    facs = []
    for f in facilities():
        if fac_sel == "all" or (isinstance(fac_sel, str) and f["cat"] == fac_sel) or \
                (isinstance(fac_sel, list) and any(k == f["name"] or k in f["name"] for k in fac_sel)):
            facs.append(f)
    lx, ly = lot_center()
    pts = [(lx, ly), (lx, ly - 70), (lx, ly + 110)]       # 物件名ボックスと下側の余白
    for sp in spec.get("fit", []):
        r = resolve(sp)
        pts.append((r["x"], r["y"]))
    if route:
        pts += route["path"] or [(route["x"], route["y"])]
    pts += [(f["x"], f["y"]) for f in facs]
    cx, cy, mpm = fit(pts, wmm, hmm, margin=(.72, .74), min_mpm=3.0)
    mpm = spec.get("mpm", mpm)
    c = Canvas(*extent(cx, cy, wmm, hmm, mpm), wmm)
    detail = mpm < 7
    out = base(c, buildings=detail, min_class=0 if detail else 1, scale_w=1.25 if detail else 1.0, case_extra=6 if detail else 4)
    frame_reserve(c)
    names = spec.get("stations")
    if names is None:
        names = [stations()[0]["name"]] if stations() else []
    main = stations()[0]["name"] if stations() else None
    if names == "nearby":
        tags = nearby_station_points(c)
    else:
        tags = [(n, (station(n)["x"], station(n)["y"])) for n in names]
    tags = [(n, p) for n, p in tags if c.inside(p[0], p[1], -c.pt(4))]
    lx, ly = lot_center()
    out.append(lot_svg(c))
    marker = box_marker(c, lx, ly + c.pt(.6), 7.2, avoid=[p for _, p in tags] + [(f["x"], f["y"]) for f in facs])
    out.append(town_names(c))
    out.append(park_names(c))
    if route and route["path"]:
        out.append(route_svg(c, route["path"], arrow=not spec.get("route", "").startswith("station:")))
    c.off_map = []
    for f in facs:
        if c.inside(f["x"], f["y"], -c.pt(4)):
            out.append(fac_marker(c, f))
        else:
            c.off_map.append(f["name"])
    for n, (x, y) in tags:
        out.append(station_tag(c, x, y, n, 7.4, main=(n == main)))
    for lb in spec.get("labels", []):
        r = resolve(dict(lb, name=lb["text"]))
        if c.inside(r["x"], r["y"]):
            out.append(text(c, r["x"], r["y"], lb["text"], lb.get("pt", 8.2), COL["parkname"] if lb.get("park") else COL["ink"], 800))
        else:
            warn(f"地図の範囲外のため「{lb['text']}」を描いていません（fit に入れるか mpm を大きく）")
    if route and route.get("path"):
        mid = route["path"][len(route["path"]) // 2]
        nm = spec.get("route_label") or (route["name"] + ("駅" if spec["route"].startswith("station:") else ""))
        out.append(chip(c, mid, f'{nm}まで 徒歩{route["min"]}分', f'道路距離 約{m10(route["m"]):,}m'))
    out.append(marker)
    return finish(c, out), c


def access_map(wmm, hmm, names=None, spec=None):
    """駅までの徒歩ルート（最大3駅）。spec（property.json の access.map）: fit（収める地点）, mpm（縮尺 m/mm）"""
    spec = spec or {}
    st = [s for s in stations() if names is None or s["name"] in names][:3]
    pts = [p for s in st for p in s["path"]] + [lot_center()]
    pts += [(r["x"], r["y"]) for r in (resolve(sp) for sp in spec.get("fit", []))]
    cx, cy, mpm = fit(pts, wmm, hmm, margin=(.70, .74))
    mpm = spec.get("mpm", mpm)
    c = Canvas(*extent(cx, cy + hmm * mpm * .02, wmm, hmm, mpm), wmm)
    out = base(c, buildings=False, min_class=0, scale_w=1.0, case_extra=4)
    frame_reserve(c, left_north=True, right_bar=True)
    lx, ly = lot_center()
    out.append(lot_svg(c))
    marker = box_marker(c, lx, ly + c.pt(.6), 7.2, avoid=[(s["x"], s["y"]) for s in st])
    out.append(town_names(c, 7.2))
    for s in st:
        out.append(route_svg(c, s["path"], 2.0, arrow=True))
    for s in st:
        x, y = s["x"], s["y"]
        out.append(station_icon(c, x, y, 7.5))
        c.occupy((x - c.pt(8), y - c.pt(8), x + c.pt(8), y + c.pt(8)))
        main, sub = f'{s["name"]}駅', f'徒歩{s["min"]}分（約{m10(s["m"]):,}m）'
        w = max(tw(main, c.pt(9)), tw(sub, c.pt(7.6))) + c.pt(4)
        h = c.pt(22)
        cands = []
        for dx, dy, bias in ((-1, 0, 0), (1, 0, 0), (0, 1, 1), (0, -1, 1), (-1, 1, 2), (1, 1, 2), (-1, -1, 2), (1, -1, 2)):
            bx = x + dx * (w / 2 + c.pt(10))
            by = y + dy * (h / 2 + c.pt(9))
            cands.append((bias * c.pt(10) ** 2, (bx - w / 2, by - h / 2, bx + w / 2, by + h / 2), (bx, by)))
        _, _, (bx, by) = c.place(cands)
        out.append(text(c, bx, by + c.pt(4.5), main, 9, BRAND, 800))
        out.append(text(c, bx, by - c.pt(4.5), sub, 7.6, COL["ink"], 700))
    out.append(marker)
    return finish(c, out, left_north=True, right_bar=True), c


def station_icon(c, x, y, r_pt=7):
    k = c.pt(r_pt) / 10
    return (f'<g transform="translate({x:.1f} {-y:.1f}) scale({k:.3f})"><circle r="10" fill="{BRAND}"/>'
            f'<rect x="-4.6" y="-5.6" width="9.2" height="9" rx="2" fill="none" stroke="{CREAM}" stroke-width="1.1"/>'
            f'<path d="M-4.6,-.8H4.6" stroke="{CREAM}" stroke-width="1"/>'
            f'<circle cx="-2.3" cy="1.5" r=".8" fill="{CREAM}"/><circle cx="2.3" cy="1.5" r=".8" fill="{CREAM}"/>'
            f'<path d="M-3,3.4L-4.6,5.8M3,3.4L4.6,5.8" stroke="{CREAM}" stroke-width="1"/></g>')


def facilities_map(wmm, hmm, max_m=None):
    """周辺施設の番号マップ。遠い施設は地図外（一覧のみ）にする。戻り値の c.inside で判定。"""
    facs = facilities()
    lx, ly = lot_center()
    near = [f for f in facs if math.dist((f["x"], f["y"]), (lx, ly)) <= (max_m or 650)] or facs
    st = stations()[:1]
    pts = [(f["x"], f["y"]) for f in near] + [(lx, ly)] + [(s["x"], s["y"]) for s in st]
    cx, cy, mpm = fit(pts, wmm, hmm, margin=(.86, .86))
    c = Canvas(*extent(cx, cy, wmm, hmm, mpm), wmm)
    out = base(c, buildings=mpm < 7, min_class=0, scale_w=1.25 if mpm < 7 else 1.0, case_extra=6)
    frame_reserve(c)
    out.append(lot_svg(c))
    marker = box_marker(c, lx, ly + c.pt(.6), 7.2, avoid=[(s["x"], s["y"]) for s in st] + [(f["x"], f["y"]) for f in near])
    out.append(town_names(c))
    if st:
        out.append(route_svg(c, st[0]["path"]))
    for f in facs:
        if c.inside(f["x"], f["y"], -c.pt(4)):
            out.append(fac_marker(c, f))
    for s in st:
        out.append(station_tag(c, s["x"], s["y"], s["name"], 7.4, main=True))
    out.append(marker)
    return finish(c, out), c


def zoom_map(wmm, hmm, mpm=13.0, spec=None):
    """広域図＋円形の拡大図（物件概要ページ用）。円の中に区画と最寄駅、外に広域の駅。
    spec（property.json の outline_map）: mpm（広域図の縮尺 m/mm）, labels（[{"text","lat","lon","park"}]）, hide_stations"""
    spec = spec or {}
    mpm = spec.get("mpm", mpm)
    st = stations()
    main = st[0] if st else None
    lx, ly = lot_center()
    # 区画を右上寄り（紙面の 58%, 40%）、円を左下に置く
    cx, cy = lx - wmm * mpm * .08, ly - hmm * mpm * .04
    c = Canvas(*extent(cx, cy, wmm, hmm, mpm), wmm)
    out = base(c, buildings=False, min_class=1, scale_w=1.0, case_extra=4, rail_w=.9)
    R = min(wmm, hmm) * .25                        # 円の半径 mm
    ccx, ccy = wmm * .32, hmm * .70                # 円の中心（紙面 mm）
    px, py = (lx - c.x0) / c.s, (c.y1 - ly) / c.s  # 物件（紙面 mm）
    # 円・物件ボックス・枠の場所はラベルを置かない
    c.occupy((c.x0 + (ccx - R) * c.s, c.y1 - (ccy + R) * c.s, c.x0 + (ccx + R) * c.s, c.y1 - (ccy - R) * c.s))
    c.occupy((lx - 8 * c.s, ly, lx + 8 * c.s, ly + 18 * c.s))
    frame_reserve(c)
    box = (lx - 8 * c.s, ly, lx + 8 * c.s, ly + 18 * c.s)

    def covered(x, y, m=0):
        inc = math.hypot((x - c.x0) / c.s - ccx, (c.y1 - y) / c.s - ccy) < R + m / c.s
        inb = box[0] - m <= x <= box[2] + m and box[1] - m <= y <= box[3] + m
        return inc or inb

    for lb in spec.get("labels", []):
        r = resolve(dict(lb, name=lb["text"]))
        if not c.inside(r["x"], r["y"], -c.pt(15)):
            warn(f"広域図の範囲外のため「{lb['text']}」を描いていません（outline_map.mpm を大きく）")
            continue
        if covered(r["x"], r["y"]):
            warn(f"広域図の「{lb['text']}」は拡大図の円か物件ボックスに隠れるため描いていません（位置をずらす）")
            continue
        w = tw(lb["text"], c.pt(lb.get("pt", 7.5)))
        c.occupy((r["x"] - w / 2, r["y"] - c.pt(5), r["x"] + w / 2, r["y"] + c.pt(5)))
        out.append(text(c, r["x"], r["y"], lb["text"], lb.get("pt", 7.5), COL["parkname"] if lb.get("park") else COL["town"], 700,
                        extra="" if lb.get("park") else f'letter-spacing="{c.pt(3):.1f}"'))
    for n, (x, y) in nearby_station_points(c, exclude=tuple(spec.get("hide_stations", ()))):
        if covered(x, y, c.pt(6)):
            continue                                   # 円・物件ボックスの下の駅は描かない（円の中に最寄駅がある）
        out.append(station_tag(c, x, y, n, 7.0, main=bool(main and n == main["name"])))
    out.append(park_names(c, 7.4, min_area=40000))
    out.append("</g>")
    base_svg = "\n".join(out) + "</svg>"
    base_svg = base_svg.replace(f'width="{wmm:.2f}mm" height="{c.hmm:.2f}mm"', f'x="0" y="0" width="{wmm:.2f}" height="{c.hmm:.2f}"', 1)
    # 拡大図：区画と最寄駅が円に収まる縮尺
    pts = [(lx, ly)] + ([(main["x"], main["y"])] + main["path"] if main else [])
    zx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
    zy = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2
    span = max(math.dist((zx, zy), p) for p in pts)
    zm = max(2.6, span / (R * .70))
    zc = Canvas(*extent(zx, zy, 2 * R, 2 * R, zm), 2 * R)
    inner = base(zc, buildings=zm < 8, min_class=0, scale_w=1.25, case_extra=6)
    inner.append(town_names(zc, 7))
    inner.append(lot_svg(zc))
    if main:
        inner.append(route_svg(zc, main["path"], 2.0))
        inner.append(station_tag(zc, main["x"], main["y"], main["name"], 7.2, main=True))
    inner.append(pin(zc, lx, ly))
    inner.append("</g></svg>")
    inner_svg = "\n".join(inner).replace(f'width="{2 * R:.2f}mm" height="{2 * R:.2f}mm"',
                                         f'x="{ccx - R:.2f}" y="{ccy - R:.2f}" width="{2 * R:.2f}" height="{2 * R:.2f}"', 1)
    dist = math.hypot(px - ccx, py - ccy)
    ang = math.atan2(py - ccy, px - ccx)
    da = math.acos(min(.999, R / max(dist, R + .1)))
    t1 = (ccx + R * math.cos(ang + da), ccy + R * math.sin(ang + da))
    t2 = (ccx + R * math.cos(ang - da), ccy + R * math.sin(ang - da))
    g = f"zg{c.uid}"
    names = name_lines()
    bw, tri = 14, 2.6
    cap = f"拡大図：{main['name']}駅〜現地" if main else "拡大図：現地周辺"
    comp = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wmm:.2f} {hmm:.2f}" width="{wmm:.2f}mm" height="{hmm:.2f}mm" font-family="\'Noto Sans JP\',sans-serif">',
            f'<defs><clipPath id="{g}c"><circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R:.2f}"/></clipPath>'
            f'<linearGradient id="{g}w" gradientUnits="userSpaceOnUse" x1="{px:.2f}" y1="{py:.2f}" x2="{ccx:.2f}" y2="{ccy:.2f}">'
            f'<stop offset="0" stop-color="#1e1e1e" stop-opacity=".55"/><stop offset="1" stop-color="#1e1e1e" stop-opacity=".05"/></linearGradient>'
            f'<filter id="{g}s" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy=".6" stdDeviation="1.2" flood-opacity=".35"/></filter></defs>',
            base_svg,
            f'<path d="M{px:.2f},{py:.2f}L{t1[0]:.2f},{t1[1]:.2f}L{t2[0]:.2f},{t2[1]:.2f}Z" fill="url(#{g}w)"/>',
            f'<circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R + .3:.2f}" fill="#ffffff" filter="url(#{g}s)"/>',
            f'<g clip-path="url(#{g}c)">{inner_svg}</g>',
            f'<circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R:.2f}" fill="none" stroke="#ffffff" stroke-width="1.2"/>',
            f'<path d="M{px - 2.2:.2f},{py - tri:.2f}L{px:.2f},{py:.2f}L{px + 2.2:.2f},{py - tri:.2f}Z" fill="{BRAND}"/>'
            f'<rect x="{px - bw / 2:.2f}" y="{py - tri - bw:.2f}" width="{bw}" height="{bw}" fill="{BRAND}"/>']
    for i, ln in enumerate(names):
        yy = py - tri - bw / 2 + (i - (len(names) - 1) / 2) * 3.9
        comp.append(f'<text x="{px:.2f}" y="{yy:.2f}" font-size="3.1" fill="{CREAM}" font-family="\'Jost\',sans-serif" text-anchor="middle" dominant-baseline="central">{ln}</text>')
    cw, ch = tw(cap, 2.6) + 5, 5.2
    comp.append(f'<rect x="{ccx - cw / 2:.2f}" y="{ccy + R - ch / 2:.2f}" width="{cw:.2f}" height="{ch}" rx="{ch / 2}" fill="#fff" stroke="#cfc9ba" stroke-width=".2"/>'
                f'<text x="{ccx:.2f}" y="{ccy + R:.2f}" font-size="2.6" font-weight="700" fill="{COL["sub"]}" text-anchor="middle" dominant-baseline="central">{cap}</text>')
    comp.append("</svg>")
    return "\n".join(comp)


def pin(c, x, y, pt=7):
    r = c.pt(pt) * 1.25
    h = r * 2.6
    d = (f"M{x:.1f},{-y:.1f} C{x - r * .35:.1f},{-y - h * .45:.1f} {x - r:.1f},{-y - h * .55:.1f} {x - r:.1f},{-y - h + r:.1f} "
         f"A{r:.1f},{r:.1f} 0 1 1 {x + r:.1f},{-y - h + r:.1f} C{x + r:.1f},{-y - h * .55:.1f} {x + r * .35:.1f},{-y - h * .45:.1f} {x:.1f},{-y:.1f}Z")
    return (f'<path d="{d}" fill="#b5473a" stroke="#ffffff" stroke-width="{r * .16:.1f}"/>'
            f'<circle cx="{x:.1f}" cy="{-y - h + r:.1f}" r="{r * .42:.1f}" fill="#ffffff"/>')


def locate_map(half=60, wmm=240, center=(0.0, 0.0), step=10):
    """確認図：center（m）まわりの建物・道路・線路に step m のグリッドと座標（x=東・y=北、原点は site.origin）。
    区画の四隅を決めるとき（原点まわり）と、OSM がないときに駅の出入口の位置を読むとき（--at 駅名）に使う。"""
    ox, oy = center
    c = Canvas(ox - half, ox + half, oy - half, oy + half, wmm)
    fs = c.s * 1.6
    out = [c.header(), f'<rect x="{c.x0}" y="{-c.y1}" width="{2 * half}" height="{2 * half}" fill="#fafaf8"/>']
    rings = [r for f in gsi() if f["layer"] == "BldA" for r in lines_of(f) if any(c.inside(p[0], p[1], 5) for p in r)]
    out.append(f'<path d="{d_of(rings, True)}" fill="#e6e1d8" stroke="#9a9488" stroke-width="{c.s * .15:.2f}"/>')
    for f in gsi():
        if f["layer"] in ("RdEdg", "RdCL", "RailCL"):
            col, w = {"RdEdg": ("#b0b0aa", .25), "RdCL": ("#d08a2e", .12), "RailCL": ("#3d6fb6", .35)}[f["layer"]]
            out.append(f'<path d="{d_of(lines_of(f))}" fill="none" stroke="{col}" stroke-width="{c.s * w:.2f}"/>')
    g0 = math.floor((ox - half) / step) * step
    h0 = math.floor((oy - half) / step) * step
    for v in range(int(g0), int(ox + half) + 1, step):
        out.append(f'<path d="M{v},{-c.y0}V{-c.y1}" stroke="#4a90d9" stroke-width="{c.s * .08:.2f}" opacity=".6"/>'
                   f'<text x="{v + c.s * .4:.1f}" y="{-c.y0 - c.s * .6:.1f}" font-size="{fs:.1f}" fill="#4a90d9">{v}</text>')
    for v in range(int(h0), int(oy + half) + 1, step):
        out.append(f'<path d="M{c.x0},{-v}H{c.x1}" stroke="#4a90d9" stroke-width="{c.s * .08:.2f}" opacity=".6"/>'
                   f'<text x="{c.x0 + c.s * .4:.1f}" y="{-v - c.s * .4:.1f}" font-size="{fs:.1f}" fill="#4a90d9">{v}</text>')
    if config()["site"].get("lot_m") or config()["site"].get("lot_latlon"):
        out.append(f'<path d="{d_of([lot_polygon()], True)}" fill="#b5473a" fill-opacity=".35" stroke="#b5473a" stroke-width="{c.s * .2:.2f}"/>')
    for n, (x, y) in gsi_stations().items():
        if c.inside(x, y):
            out.append(f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{c.s * 1.2:.1f}" fill="#3d6fb6"/>'
                       f'<text x="{x + c.s * 2:.1f}" y="{-y:.1f}" font-size="{fs * 1.3:.1f}" fill="#3d6fb6">{n}（ホーム中心）</text>')
    for s in config().get("stations", []):
        for e in s.get("entrances", []):
            try:
                x, y = point_of(e)
            except SystemExit:
                continue
            if c.inside(x, y):
                out.append(f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{c.s * 1.2:.1f}" fill="#2e9e5b"/>'
                           f'<text x="{x + c.s * 2:.1f}" y="{-y:.1f}" font-size="{fs * 1.3:.1f}" fill="#2e9e5b">{s["name"]} 出入口</text>')
    out.append(f'<circle cx="0" cy="0" r="{c.s * .8:.1f}" fill="#b5473a"/>')
    out.append("</g></svg>")
    return "\n".join(out)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="確認図（10m グリッド）")
    ap.add_argument("cmd", choices=["locate"])
    ap.add_argument("work")
    ap.add_argument("--at", help="中心：駅名（国土地理院のホーム中心）か「緯度,経度」。省略で site.origin")
    ap.add_argument("--half", type=float, help="中心から端までの m（既定：原点 60・駅 180）")
    a = ap.parse_args()
    sys.argv = [sys.argv[0], a.work]
    o = work_path("out")
    o.mkdir(exist_ok=True)
    if a.at:
        if "," in a.at:
            la, lo = (float(v) for v in a.at.split(","))
            ctr = point_of([la, lo])
        else:
            ctr = gsi_stations().get(a.at.replace("駅", ""))
            if ctr is None:
                raise SystemExit(f"駅「{a.at}」が国土地理院の注記にありません。「緯度,経度」で指定してください")
        f = o / f"locate-{a.at.replace(',', '_')}.svg"
        f.write_text(locate_map(a.half or 180, 240, ctr, 10 if (a.half or 180) <= 200 else 20), encoding="utf-8")
    else:
        f = o / "locate.svg"
        f.write_text(locate_map(a.half or 60), encoding="utf-8")
    print(f, "（x=東・y=北の m。原点は site.origin。読んだ座標は {\"x\": …, \"y\": …} で entrances や lot_m に書ける）")
