"""所在地マップ（広域・周辺）の SVG を作る.

出典: 国土地理院ベクトルタイル（最適化ベクトルタイル）を加工して作成。施設: © OpenStreetMap contributors。
座標は「小山六丁目19番」の街区代表点を原点とする m（x=東, y=北）。
"""
import itertools
import math
from functools import lru_cache
from pathlib import Path

from geo import Graph, LOT_NE, lines_of, load_gsi, load_osm, lot_polygon, to_m, walk_min

DATA = Path(__file__).resolve().parent.parent / "data"

COL = {
    "ground": "#f2efe9",
    "block": "#f7f5f0",
    "bld": "#e6e1d8",
    "bld_line": "#dcd6cb",
    "road": "#ffffff",
    "road_case": "#d9d3c8",
    "major": "#fffdf7",
    "major_case": "#c9bfae",
    "water": "#cfe2ec",
    "park": "#dcead2",
    "park_line": "#c3d9b5",
    "ink": "#26303a",
    "sub": "#6b7480",
    "accent": "#b5473a",     # 現地・ルート
    "gold": "#a5824c",
    "meguro": "#009cd2",
    "oimachi": "#f18c43",
    "ikegami": "#ee86a7",
}

LINES = {
    "目黒線": dict(color=COL["meguro"], stations=["不動前", "武蔵小山", "西小山", "洗足", "大岡山"]),
    "大井町線": dict(color=COL["oimachi"], stations=["大岡山", "北千束", "旗の台", "荏原町", "中延"]),
    "池上線": dict(color=COL["ikegami"], stations=["洗足池", "長原", "旗の台", "荏原中延", "戸越銀座"]),
}

ROAD_W = {"3m未満": 2.6, "3m-5.5m未満": 4.3, "5.5m-13m未満": 7.5, "13m-19.5m未満": 13, "19.5m以上": 19}


@lru_cache(None)
def data():
    F = load_gsi(DATA / "gsi")
    pois = load_osm(DATA / "osm_poi.json") + load_osm(DATA / "osm_shops.json")
    roads = [l for f in F if f["layer"] == "RdCL" for l in lines_of(f)]
    return F, pois, Graph(roads)


def station_points():
    """駅名 → 駅部分（ホーム）中心（m）。GSIの駅注記に最も近い『駅部分』線を採用。"""
    F, _, _ = data()
    names = {f["props"]["vt_text"].replace("駅", ""): f["coords"] for f in F
             if f["layer"] == "Anno" and f["props"].get("vt_code") == 422 and f["type"] == "Point"}
    plats = []
    for f in F:
        if f["layer"] == "RailCL" and f["props"].get("vt_sngldbl") == "駅部分":
            for l in lines_of(f):
                plats.append(((sum(p[0] for p in l) / len(l)), sum(p[1] for p in l) / len(l)))
    out = {}
    for n, (x, y) in names.items():
        best = min(plats, key=lambda p: math.dist(p, (x, y)), default=None)
        out[n] = best if best and math.dist(best, (x, y)) < 260 else (x, y)
    return out


def _seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy or 1e-9
    t = max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.dist(p, (a[0] + t * vx, a[1] + t * vy))


def rail_lines():
    """[(路線名, 状態, 座標列)]。各線分を最寄りの路線（駅を結んだ折れ線）に割り当てる。"""
    F, _, _ = data()
    st = station_points()
    chains = {k: [st[s] for s in v["stations"] if s in st] for k, v in LINES.items()}
    out = []
    for f in F:
        if f["layer"] != "RailCL":
            continue
        for l in lines_of(f):
            mid = l[len(l) // 2]
            best = min(chains, key=lambda k: min(_seg_dist(mid, a, b) for a, b in zip(chains[k], chains[k][1:])))
            out.append((best, f["props"].get("vt_railstate"), l))
    return out


# ------------------------------------------------------------------ facilities

FACILITIES = [
    # (表示名, OSM id, 区分)
    ("江戸見坂公園", "way/648615280", "park"),
    ("ひまわり幼稚園", "node/1420764344", "edu"),
    ("清水台保育園", "node/1420788800", "edu"),
    ("品川区立荏原第六中学校", "way/266285995", "edu"),
    ("品川区立小山小学校", "way/266285994", "edu"),
    ("品川区立第二延山小学校", "way/159049006", "edu"),
    ("西小山緑道", "way/648615391", "park"),
    ("西小山公園", "way/1038826191", "park"),
    ("荏原警察署 江戸見坂交番", "node/1420796602", "public"),
    ("品川小山五郵便局", "node/1420771352", "public"),
    ("目黒信用金庫 西小山支店", "node/8202733847", "public"),
    ("荏原区民センター", "way/630976249", "public"),
    ("昭和医科大学病院", "node/1420781411", "medical"),
    # 買物：店名・所在は Web 検索で実在を確認（2026年12月）
    ("サミットストア 西小山店", "way/200916809", "shop"),
    ("東急ストア フードステーション西小山店", "node/9566477121", "shop"),
    ("業務スーパー 西小山店", "node/4688890022", "shop"),
    ("まいばすけっと 西小山駅北店", "node/9566576415", "shop"),
    ("ローソンストア100 品川小山店", "node/2108786147", "shop"),
]

STATION_ENTRANCES = {
    "西小山": ["node/8079211843", "node/7964667427"],
    "洗足": ["node/8050868550"],
    "武蔵小山": ["node/8050852827", "node/8208944043"],
}


def route_from_lot(target):
    """区画のうち目的地に最も近い点から道路距離で計算（表示規約 施行規則9条(7)）。"""
    _, _, g = data()
    best = None
    for c in lot_polygon():
        d, path = g.route(c, target)
        if best is None or d < best[0]:
            best = (d, path)
    return best


@lru_cache(None)
def stations_access():
    _, pois, _ = data()
    byid = {p["id"]: p for p in pois}
    out = {}
    for name, ids in STATION_ENTRANCES.items():
        best = None
        for i in ids:
            p = byid[i]
            d, path = route_from_lot((p["x"], p["y"]))
            if best is None or d < best[0]:
                best = (d, path, (p["x"], p["y"]))
        out[name] = dict(m=best[0], min=walk_min(best[0]), path=best[1], entrance=best[2])
    return out


@lru_cache(None)
def facilities():
    _, pois, _ = data()
    byid = {p["id"]: p for p in pois}
    out = []
    for name, oid, cat in FACILITIES:
        p = byid[oid]
        d, path = route_from_lot((p["x"], p["y"]))
        out.append(dict(name=name, cat=cat, x=p["x"], y=p["y"], m=d, min=walk_min(d), path=path))
    out.sort(key=lambda f: f["m"])
    for i, f in enumerate(out, 1):
        f["no"] = i
    return out


# ------------------------------------------------------------------ svg helpers

_ids = itertools.count(1)


class Canvas:
    def __init__(self, x0, x1, y0, y1, wmm):
        self.uid = next(_ids)  # 同じ HTML に複数の地図を置くため、clipPath の id を一意にする
        self.x0, self.x1, self.y0, self.y1 = x0, x1, y0, y1
        self.wmm = wmm
        self.s = (x1 - x0) / wmm          # m / mm
        self.hmm = (y1 - y0) / self.s

    def pt(self, pt):
        return pt * 0.3528 * self.s       # pt → m

    def header(self, extra=""):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{self.x0:.1f} {-self.y1:.1f} {self.x1 - self.x0:.1f} {self.y1 - self.y0:.1f}" '
                f'width="{self.wmm:.2f}mm" height="{self.hmm:.2f}mm" font-family="\'Noto Sans JP\',sans-serif" {extra}>'
                f'<defs><clipPath id="clip{self.uid}"><rect x="{self.x0}" y="{-self.y1}" width="{self.x1 - self.x0}" height="{self.y1 - self.y0}"/></clipPath></defs>'
                f'<g clip-path="url(#clip{self.uid})">')

    def inside(self, x, y, m=0):
        return self.x0 - m <= x <= self.x1 + m and self.y0 - m <= y <= self.y1 + m


def d_of(lines, close=False):
    parts = []
    for l in lines:
        if len(l) < 2:
            continue
        parts.append("M" + "L".join(f"{p[0]:.1f},{-p[1]:.1f}" for p in l) + ("Z" if close else ""))
    return "".join(parts)


def text(c, x, y, s, pt, color=None, weight=700, anchor="middle", halo=True, extra=""):
    size = c.pt(pt)
    h = (f'paint-order="stroke" stroke="#ffffff" stroke-width="{size * .28:.1f}" stroke-linejoin="round" ' if halo else "")
    return (f'<text x="{x:.1f}" y="{-y:.1f}" font-size="{size:.1f}" font-weight="{weight}" fill="{color or COL["ink"]}" '
            f'text-anchor="{anchor}" dominant-baseline="central" {h}{extra}>{s}</text>')


def pin(c, x, y, label="現地", pt=8.5, side="top"):
    """しずく型ピン＋ラベル（ピン先が地点）。"""
    r = c.pt(pt) * 1.25
    h = r * 2.6
    d = (f"M{x:.1f},{-y:.1f} C{x - r * .35:.1f},{-y - h * .45:.1f} {x - r:.1f},{-y - h * .55:.1f} {x - r:.1f},{-y - h + r:.1f} "
         f"A{r:.1f},{r:.1f} 0 1 1 {x + r:.1f},{-y - h + r:.1f} C{x + r:.1f},{-y - h * .55:.1f} {x + r * .35:.1f},{-y - h * .45:.1f} {x:.1f},{-y:.1f}Z")
    out = f'<path d="{d}" fill="{COL["accent"]}" stroke="#ffffff" stroke-width="{r * .16:.1f}"/>'
    out += f'<circle cx="{x:.1f}" cy="{-y - h + r:.1f}" r="{r * .42:.1f}" fill="#ffffff"/>'
    if label and side == "top":
        out += text(c, x, y + h + c.pt(pt) * .9, label, pt, COL["accent"], 800)
    elif label:
        sz = c.pt(pt)
        w, hh = sz * (len(label) + 1.0), sz * 1.6
        bx = x + r * 1.5
        by = y + h - r
        out += (f'<rect x="{bx:.1f}" y="{-by - hh / 2:.1f}" width="{w:.1f}" height="{hh:.1f}" rx="{sz * .25:.1f}" fill="{COL["accent"]}"/>'
                + text(c, bx + w / 2, by, label, pt, "#ffffff", 800, halo=False))
    return out


def roads_svg(c, min_class=0, scale_w=1.0, case_extra=1.6, major_from=2):
    F, _, _ = data()
    order = list(ROAD_W)
    groups = {k: [] for k in order}
    for f in F:
        if f["layer"] != "RdCL":
            continue
        k = f["props"].get("vt_rnkwidth")
        if k not in groups or order.index(k) < min_class:
            continue
        for l in lines_of(f):
            if any(c.inside(p[0], p[1], 60) for p in l):
                groups[k].append(l)
    out = []
    for k in order:  # casing
        if groups[k]:
            w = ROAD_W[k] * scale_w
            col = COL["major_case"] if order.index(k) >= major_from else COL["road_case"]
            out.append(f'<path d="{d_of(groups[k])}" fill="none" stroke="{col}" stroke-width="{w + case_extra * c.s / 6:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    for k in order:
        if groups[k]:
            w = ROAD_W[k] * scale_w
            col = COL["major"] if order.index(k) >= major_from else COL["road"]
            out.append(f'<path d="{d_of(groups[k])}" fill="none" stroke="{col}" stroke-width="{w:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(out)


def buildings_svg(c):
    F, _, _ = data()
    rings = []
    for f in F:
        if f["layer"] == "BldA":
            for r in lines_of(f):
                if any(c.inside(p[0], p[1], 20) for p in r):
                    rings.append(r)
    return f'<path d="{d_of(rings, True)}" fill="{COL["bld"]}" stroke="{COL["bld_line"]}" stroke-width="{c.s * .06:.2f}"/>'


def water_svg(c):
    F, _, _ = data()
    rings = [r for f in F if f["layer"] == "WA" for r in lines_of(f)]
    return f'<path d="{d_of(rings, True)}" fill="{COL["water"]}"/>' if rings else ""


def parks_svg(c, parks):
    out = []
    for p in parks:
        if p.get("geom"):
            out.append(f'<path d="{d_of([p["geom"]], True)}" fill="{COL["park"]}" stroke="{COL["park_line"]}" stroke-width="{c.s * .1:.1f}"/>')
    return "".join(out)


def rails_svg(c, width_mm=.9, under_dash=True):
    out = []
    w = width_mm * c.s
    for name, state, l in rail_lines():
        if not any(c.inside(p[0], p[1], 100) for p in l):
            continue
        col = LINES[name]["color"]
        if state in ("地下", "トンネル") and under_dash:
            out.append(f'<path d="{d_of([l])}" fill="none" stroke="#ffffff" stroke-width="{w * 1.5:.1f}" stroke-linecap="butt"/>')
            out.append(f'<path d="{d_of([l])}" fill="none" stroke="{col}" stroke-width="{w:.1f}" stroke-dasharray="{w * 1.6:.1f} {w * 1.1:.1f}" stroke-linecap="butt" opacity=".9"/>')
        else:
            out.append(f'<path d="{d_of([l])}" fill="none" stroke="#ffffff" stroke-width="{w * 1.8:.1f}"/>')
            out.append(f'<path d="{d_of([l])}" fill="none" stroke="{col}" stroke-width="{w:.1f}"/>')
    return "".join(out)


def station_badge(c, x, y, name, color, pt=7.5, dx=0, dy=0, main=False):
    size = c.pt(pt)
    wbox = size * (len(name) + 1.4) * (1.02 if not main else 1.05)
    hbox = size * 1.7
    bx, by = x + dx, y + dy
    out = ""
    if dx or dy:
        out += f'<line x1="{x:.1f}" y1="{-y:.1f}" x2="{bx:.1f}" y2="{-by:.1f}" stroke="{color}" stroke-width="{size * .12:.1f}"/>'
    out += f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{size * .42:.1f}" fill="#ffffff" stroke="{color}" stroke-width="{size * .22:.1f}"/>'
    fill = color if main else "#ffffff"
    tcol = "#ffffff" if main else COL["ink"]
    out += (f'<rect x="{bx - wbox / 2:.1f}" y="{-by - hbox / 2:.1f}" width="{wbox:.1f}" height="{hbox:.1f}" rx="{hbox / 2:.1f}" '
            f'fill="{fill}" stroke="{color}" stroke-width="{size * .14:.1f}"/>')
    out += text(c, bx, by, name + "駅", pt, tcol, 800, halo=False)
    return out


# ------------------------------------------------------------------ maps

def wide_map(wmm=180, extent=(-1250, 1230, -1150, 1280)):
    c = Canvas(*extent, wmm)
    F, pois, _ = data()
    st = station_points()
    out = [c.header()]
    out.append(f'<rect x="{c.x0}" y="{-c.y1}" width="{c.x1 - c.x0}" height="{c.y1 - c.y0}" fill="{COL["ground"]}"/>')
    parks = [p for p in pois if p["tags"].get("leisure") == "park"]
    out.append(water_svg(c))
    out.append(roads_svg(c, min_class=1, scale_w=1.0, case_extra=4))
    out.append(rails_svg(c, width_mm=.95))
    # 距離円
    lx, ly = LOT_NE
    for r, lab in ((500, "500m"), (1000, "1km")):
        out.append(f'<circle cx="{lx:.1f}" cy="{-ly:.1f}" r="{r}" fill="none" stroke="{COL["accent"]}" stroke-width="{c.s * .25:.1f}" stroke-dasharray="{c.s * 1.4:.1f} {c.s * 1.0:.1f}" opacity=".55"/>')
        out.append(text(c, lx + r * .707 + c.pt(6), ly + r * .707 + c.pt(6), lab, 7, COL["accent"], 700))
    # landmarks
    marks = [("洗足池公園", -760, -1140), ("林試の森公園", 330, 1290), ("昭和医科大学病院", 431, -555)]
    for n, x, y in marks:
        if c.inside(x, y):
            out.append(text(c, x, y, n, 7, "#5d7a4e" if "公園" in n else COL["sub"], 700))
    out.append(text(c, -500, 1150, "目黒区", 8, "#a39c90", 700, extra='letter-spacing="40"'))
    out.append(text(c, 900, 120, "品川区", 8, "#a39c90", 700, extra='letter-spacing="40"'))
    out.append(text(c, -900, -880, "大田区", 8, "#a39c90", 700, extra='letter-spacing="40"'))
    # line names
    out.append(text(c, 920, 1110, "東急目黒線", 7, COL["meguro"], 800, extra=f'transform="rotate(-40 920 -1110)"'))
    out.append(text(c, -120, -760, "東急大井町線", 7, COL["oimachi"], 800, extra=f'transform="rotate(4 -120 760)"'))
    out.append(text(c, 900, -600, "東急池上線", 7, COL["ikegami"], 800, extra=f'transform="rotate(-48 900 600)"'))
    # stations
    offsets = {
        "西小山": (-330, 70, True), "武蔵小山": (-310, 60, False), "洗足": (-260, 40, False), "大岡山": (250, 85, False),
        "北千束": (0, -120, False), "旗の台": (-60, 120, False), "荏原町": (60, 110, False), "長原": (-170, -90, False),
        "洗足池": (210, -60, False), "荏原中延": (-50, 120, False), "中延": (0, -120, False), "不動前": (-230, 0, False),
        "戸越銀座": (-60, 120, False),
    }
    for n, (x, y) in st.items():
        if not c.inside(x, y, -20):
            continue
        line = next((k for k, v in LINES.items() if n in v["stations"]), "目黒線")
        dx, dy, main = offsets.get(n, (0, 110, False))
        out.append(station_badge(c, x, y, n, LINES[line]["color"], 7.6 if main else 7.0, dx, dy, main))
    out.append(pin(c, (lot_polygon()[0][0] + lot_polygon()[2][0]) / 2, (lot_polygon()[0][1] + lot_polygon()[2][1]) / 2, "現地", 8.5))
    out.append("</g>")
    # frame + scale bar + north
    out.append(scale_bar(c, 500, "500m"))
    out.append(north(c))
    out.append("</svg>")
    return "\n".join(out), c


def scale_bar(c, meters, label):
    x = c.x0 + c.pt(10)
    y = c.y0 + c.pt(9)
    h = c.pt(2.2)
    return (f'<g><rect x="{x - c.pt(3):.1f}" y="{-y - c.pt(8):.1f}" width="{meters + c.pt(6):.1f}" height="{c.pt(11.5):.1f}" fill="#ffffff" opacity=".85" rx="{c.pt(2):.1f}"/>'
            f'<rect x="{x:.1f}" y="{-y - h:.1f}" width="{meters / 2:.1f}" height="{h:.1f}" fill="{COL["ink"]}"/>'
            f'<rect x="{x + meters / 2:.1f}" y="{-y - h:.1f}" width="{meters / 2:.1f}" height="{h:.1f}" fill="#ffffff" stroke="{COL["ink"]}" stroke-width="{h * .15:.1f}"/>'
            + text(c, x, y + c.pt(4.2), "0", 7, COL["ink"], 600, "middle", False)
            + text(c, x + meters, y + c.pt(4.2), label, 7, COL["ink"], 600, "middle", False) + "</g>")


def north(c):
    r = c.pt(9)
    x = c.x1 - c.pt(14)
    y = c.y1 - c.pt(24)
    return (f'<g><circle cx="{x:.1f}" cy="{-y:.1f}" r="{r * 1.15:.1f}" fill="#ffffff" opacity=".9"/>'
            f'<path d="M{x:.1f},{-y - r:.1f}L{x + r * .45:.1f},{-y + r * .6:.1f}L{x:.1f},{-y + r * .25:.1f}L{x - r * .45:.1f},{-y + r * .6:.1f}Z" fill="{COL["ink"]}"/>'
            + text(c, x, y + r * 1.75, "N", 7, COL["ink"], 800, halo=False) + "</g>")


CAT = {
    "park": ("#5f8f4e", "公園"),
    "edu": ("#d08a2e", "教育"),
    "public": ("#5a7184", "公共"),
    "medical": ("#c0504d", "医療"),
    "shop": ("#8a5aa8", "買物"),
}


def detail_map(wmm=180, extent=(-320, 490, -385, 400), parks_geom=None):
    c = Canvas(*extent, wmm)
    F, pois, g = data()
    out = [c.header()]
    out.append(f'<rect x="{c.x0}" y="{-c.y1}" width="{c.x1 - c.x0}" height="{c.y1 - c.y0}" fill="{COL["ground"]}"/>')
    if parks_geom:
        out.append(parks_svg(c, parks_geom))
    out.append(buildings_svg(c))
    out.append(roads_svg(c, min_class=0, scale_w=1.25, case_extra=6))
    out.append(rails_svg(c, width_mm=1.1))
    # 町名
    for f in F:
        if f["layer"] == "Anno" and f["props"].get("vt_code") == 800 and f["type"] == "Point":
            x, y = f["coords"]
            if c.inside(x, y, -30):
                out.append(text(c, x, y, f["props"]["vt_text"], 7.5, "#b0a898", 700, extra=f'letter-spacing="{c.pt(1.5):.1f}"'))
    # 駅
    acc = stations_access()
    st = station_points()
    # 徒歩ルート（西小山駅）
    nk = acc["西小山"]
    out.append(f'<path d="{d_of([nk["path"]])}" fill="none" stroke="#ffffff" stroke-width="{c.pt(5.2):.1f}" stroke-linecap="round" stroke-linejoin="round" opacity=".9"/>')
    out.append(f'<path d="{d_of([nk["path"]])}" fill="none" stroke="{COL["accent"]}" stroke-width="{c.pt(2.6):.1f}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{c.pt(.1):.2f} {c.pt(5):.1f}"/>')
    ex, ey = nk["entrance"]
    out.append(f'<circle cx="{ex:.1f}" cy="{-ey:.1f}" r="{c.pt(3):.1f}" fill="{COL["meguro"]}" stroke="#ffffff" stroke-width="{c.pt(1):.1f}"/>')
    sx, sy = st["西小山"]
    out.append(station_badge(c, sx, sy, "西小山", COL["meguro"], 9, -150, 35, True))
    # 徒歩ラベル（ルート中ほど）
    mid = min(nk["path"], key=lambda q: abs(q[1] - 165))
    bx, by = 185, 150
    out.append(f'<path d="M{bx - 70:.1f},{-by:.1f}L{mid[0]:.1f},{-mid[1]:.1f}" stroke="{COL["accent"]}" stroke-width="{c.pt(.7):.1f}"/>'
               f'<circle cx="{mid[0]:.1f}" cy="{-mid[1]:.1f}" r="{c.pt(1.6):.1f}" fill="{COL["accent"]}"/>')
    out.append(callout(c, bx, by, f'西小山駅まで 徒歩{nk["min"]}分', f'約{round(nk["m"], -1):.0f}m', 7.8))
    # 施設
    for f in facilities():
        if not c.inside(f["x"], f["y"], -12):
            continue
        out.append(fac_marker(c, f["x"], f["y"], f["no"], CAT[f["cat"]][0]))
    # 現地
    lp = lot_polygon()
    out.append(f'<path d="{d_of([lp], True)}" fill="{COL["accent"]}" stroke="#ffffff" stroke-width="{c.pt(.6):.1f}"/>')
    cx = sum(p[0] for p in lp) / 4
    cy = sum(p[1] for p in lp) / 4
    out.append(pin(c, cx, cy + 4, "現地", 9, side="right"))
    out.append("</g>")
    out.append(scale_bar(c, 100, "100m"))
    out.append(north(c))
    out.append("</svg>")
    return "\n".join(out), c


def callout(c, x, y, main, sub, pt):
    size = c.pt(pt)
    w = size * (len(main) * 1.0 + 1.6)
    h = size * 2.9
    return (f'<g><rect x="{x - w / 2:.1f}" y="{-y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{size * .5:.1f}" fill="{COL["accent"]}"/>'
            + text(c, x, y + size * .55, main, pt, "#ffffff", 800, halo=False)
            + text(c, x, y - size * .72, sub, max(7.2, pt * .78), "#ffffff", 600, halo=False) + "</g>")


def fac_marker(c, x, y, no, color, pt=7.6):
    r = c.pt(pt) * .78
    return (f'<g><circle cx="{x:.1f}" cy="{-y:.1f}" r="{r:.1f}" fill="{color}" stroke="#ffffff" stroke-width="{r * .22:.1f}"/>'
            + text(c, x, y, str(no), pt, "#ffffff", 800, halo=False) + "</g>")


if __name__ == "__main__":
    import sys
    outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    s, _ = wide_map()
    (outdir / "map-wide.svg").write_text(s, encoding="utf-8")
    s, _ = detail_map()
    (outdir / "map-detail.svg").write_text(s, encoding="utf-8")
    for k, v in stations_access().items():
        print(k, round(v["m"]), "m", v["min"], "分")
    for f in facilities():
        print(f["no"], f["name"], round(f["m"]), "m", f["min"], "分")
