"""紹介資料（詳細版）の地図と路線図を SVG で描く。

  python3 tools/overture.py   # 初回だけ：地図データを .cache/overture/ に取得
  python3 tools/maps.py       # assets/maps/*.svg を書き出す

地図データ：Overture Maps Foundation（道路・鉄道・水域・土地利用・建物は OpenStreetMap 由来、ODbL）。
物件の位置（番地）は描かない。示すのは「西嶺町」の町域だけ。
"""
import math
import pickle
import sys
import warnings
from pathlib import Path

from shapely import wkb
from shapely.geometry import (LineString, MultiLineString, MultiPolygon, Point, Polygon,
                              GeometryCollection, box)
from shapely.ops import linemerge, transform, unary_union

warnings.filterwarnings("ignore", category=DeprecationWarning)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "overture"
OUT = ROOT / "assets" / "maps"

ATTR = "地図データ：© OpenStreetMap contributors（ODbL）／Overture Maps Foundation"

C = {  # 黒が主役、ランディックスのオレンジは町域の線などの差し色だけ
    "bg": "#f1f1ef", "park": "#d7e8cd", "park2": "#c8e1bb", "school": "#e9e6e1", "water": "#cfe3ec",
    "waterline": "#9cc3d6", "bld": "#e0dfdc", "road": "#ffffff", "case": "#d3d3d3",
    "major": "#ffffff", "major_case": "#b9b9b9", "mw": "#e6e6e6", "mw_case": "#9a9a9a",
    "rail": "#3c3c3c", "text": "#555555", "text2": "#808080", "accent": "#e73c17", "deep": "#141414",
    "gold": "#8a8a8a",
}
FONT = "'ZenKaku',sans-serif"

# 主な駅（経度, 緯度）。Overture の places から位置を確かめたもの
ST = {
    "御嶽山": (139.68244, 35.58539), "久が原": (139.68558, 35.57983), "沼部": (139.6731, 35.5824),
    "鵜の木": (139.6803, 35.5754), "雪が谷大塚": (139.68227, 35.59182), "多摩川": (139.66885, 35.58946),
    "田園調布": (139.66742, 35.59716), "千鳥町": (139.6914, 35.57304), "池上": (139.70279, 35.57195),
    "蒲田": (139.71458, 35.56183), "五反田": (139.72418, 35.62519), "旗の台": (139.70277, 35.60484),
    "石川台": (139.68538, 35.59706), "洗足池": (139.69131, 35.59981), "長原": (139.69801, 35.60224),
    "自由が丘": (139.66893, 35.60746), "大岡山": (139.68472, 35.60713), "二子玉川": (139.62678, 35.61158),
    "武蔵小杉": (139.6597, 35.5762), "大井町": (139.7346, 35.6073), "目黒": (139.7155, 35.6342),
    "渋谷": (139.7016, 35.6580), "川崎": (139.6970, 35.5313),
    "京急蒲田": (139.72412, 35.56122), "下丸子": (139.68576, 35.57113), "品川": (139.7386, 35.6284),
}
NISHIMINE = (139.6800, 35.5815)  # 町域の中ほど（地図の中心合わせ用。物件の位置ではない）


def load(name):
    return pickle.loads((CACHE / f"{name}.pkl").read_bytes())


def nm(r):
    return ((r.get("names") or {}).get("primary") or "").strip()


class Proj:
    """経緯度 → mm（正距円筒。数 km の範囲なので十分）"""

    def __init__(self, bbox, width_mm):
        x0, y0, x1, y1 = bbox
        self.bbox = bbox
        lat0 = (y0 + y1) / 2
        self.kx = math.cos(math.radians(lat0)) * 111320
        self.ky = 110950
        self.s = width_mm / ((x1 - x0) * self.kx)
        self.w = width_mm
        self.h = (y1 - y0) * self.ky * self.s
        self.x0, self.y1 = x0, y1

    def pt(self, lon, lat):
        return ((lon - self.x0) * self.kx * self.s, (self.y1 - lat) * self.ky * self.s)

    def geom(self, g):
        return transform(lambda x, y, z=None: ((x - self.x0) * self.kx * self.s, (self.y1 - y) * self.ky * self.s), g)

    def mm(self, meters):
        return meters * self.s


def _f(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


def d_of(g):
    """shapely → SVG path d"""
    out = []
    if g.is_empty:
        return ""
    if isinstance(g, (Polygon,)):
        for ring in [g.exterior, *g.interiors]:
            cs = list(ring.coords)
            out.append("M" + " ".join(f"{_f(x)} {_f(y)}" for x, y in cs[:-1]) + "Z")
    elif isinstance(g, LineString):
        cs = list(g.coords)
        out.append("M" + " ".join(f"{_f(x)} {_f(y)}" for x, y in cs))
    elif isinstance(g, (MultiPolygon, MultiLineString, GeometryCollection)):
        for p in g.geoms:
            out.append(d_of(p))
    return "".join(out)


def prep(rows, P, clip, simplify=0.06, area_min=0.0):
    """行（WKB）を投影・切り抜き・簡略化して d を返す"""
    out = []
    for r in rows:
        g = wkb.loads(r["geometry"])
        if not g.intersects(clip):
            continue
        g = g.intersection(clip)
        if g.is_empty:
            continue
        g = P.geom(g).simplify(simplify, preserve_topology=False)
        if area_min and g.geom_type in ("Polygon", "MultiPolygon") and g.area < area_min:
            continue
        d = d_of(g)
        if d:
            out.append((r, d))
    return out


def _text_w(s, size, ls):
    """文字列の幅の目安（mm）。全角1em・半角0.58em"""
    n = sum(1.0 if ord(ch) > 0x2E80 else .58 for ch in s)
    return n * size + max(len(s) - 1, 0) * ls * size


def text(x, y, s, size=2.3, fill=None, weight=400, anchor="middle", halo=0.7, rotate=None, ls=0.04, extra=""):
    """地図の文字。白フチ（stroke）は PDF で重くなるため、淡い下地の帯を敷く"""
    tr = f' transform="rotate({_f(rotate)} {_f(x)} {_f(y)})"' if rotate else ""
    w = _text_w(s, size, ls)
    x0 = {"start": x, "middle": x - w / 2, "end": x - w}[anchor]
    pad = size * .22
    bgr = ""
    if halo:
        bgr = (f'<rect x="{_f(x0 - pad)}" y="{_f(y - size * .92)}" width="{_f(w + pad * 2)}" height="{_f(size * 1.24)}" '
               f'rx="{_f(size * .2)}" fill="{C["bg"]}" fill-opacity=".82"/>')
    return (f'<g{tr}>{bgr}<text x="{_f(x)}" y="{_f(y)}" font-size="{_f(size)}" font-weight="{weight}" fill="{fill or C["text"]}" '
            f'text-anchor="{anchor}" letter-spacing="{ls}em"{extra}>{s}</text></g>')


def town_polys():
    rows = load("divisions")
    out = {}
    for r in rows:
        if r["subtype"] in ("neighborhood", "microhood") and r.get("class") == "land":
            out.setdefault((r["subtype"], nm(r)), wkb.loads(r["geometry"]))
    return out


def label_point(g, clip):
    g = g.intersection(clip)
    if g.is_empty:
        return None
    if g.geom_type == "MultiPolygon":
        g = max(g.geoms, key=lambda p: p.area)
    return g.representative_point()


# ---------------------------------------------------------------- 街の地図
ROAD_W = {  # 幅 mm（1:20,000 前後で見やすい太さ）
    "trunk": 1.9, "primary": 1.7, "secondary": 1.4, "tertiary": 1.15, "residential": 0.72, "unclassified": 0.72,
    "living_street": 0.72, "service": 0.42, "pedestrian": 0.42,
}


def local_layers(bbox, width_mm, opts=None):
    """街の地図の中身（<g>…）と Proj を返す。opts: buildings, labels, mode('town'|'green'|'school')"""
    opts = opts or {}
    mode = opts.get("mode", "town")
    P = Proj(bbox, width_mm)
    clip = box(*bbox)
    scale_k = opts.get("k", 1.0)  # 線幅・文字の倍率（はめ込み用）
    g = [f'<rect width="{_f(P.w)}" height="{_f(P.h)}" fill="{C["bg"]}"/>']

    # 土地利用
    lu = load("local_landuse")
    parks, schools = [], []
    for r, d in prep(lu, P, clip):
        sub, cl = r["subtype"], r["class"]
        if sub in ("park", "recreation", "golf", "managed", "horticulture", "cemetery") or cl in ("grass", "garden"):
            parks.append((r, d))
        elif sub == "education" and cl in ("school", "kindergarten"):
            schools.append((r, d))
    pk = C["park2"] if mode == "green" else C["park"]
    g.append(f'<path d="{"".join(d for _, d in parks)}" fill="{pk}"/>')
    sc_fill = "#f4bba6" if mode == "school" else C["school"]
    g.append(f'<path d="{"".join(d for _, d in schools)}" fill="{sc_fill}"/>')

    # 水域
    wa = load("local_water")
    polys, lines = [], []
    for r, d in prep([r for r in wa if r["subtype"] not in ("ocean", "physical") and r["class"] != "swimming_pool"], P, clip):
        gg = wkb.loads(r["geometry"])
        (polys if gg.geom_type in ("Polygon", "MultiPolygon") else lines).append((r, d))
    g.append(f'<path d="{"".join(d for _, d in polys)}" fill="{C["water"]}"/>')
    yosui = [d for r, d in lines if "六郷用水" in nm(r)]
    other = [d for r, d in lines if "六郷用水" not in nm(r)]
    g.append(f'<path d="{"".join(other)}" fill="none" stroke="{C["waterline"]}" stroke-width="{_f(.45*scale_k)}" stroke-linecap="round"/>')
    if yosui:
        w = .75 if mode == "green" else .5
        g.append(f'<path d="{"".join(yosui)}" fill="none" stroke="#7fb0bf" stroke-width="{_f(w*scale_k)}" stroke-linecap="round" stroke-linejoin="round"/>')

    # 建物
    if opts.get("buildings", True):
        b = prep(load("local_buildings"), P, clip, simplify=0.1, area_min=0.05)
        g.append(f'<path d="{"".join(d for _, d in b)}" fill="{C["bld"]}"/>')

    # 道路（ケーシング → 塗り）
    roads = [r for r in load("local_roads") if r["subtype"] == "road" and r["class"] in ROAD_W]
    rp = prep(roads, P, clip, simplify=0.05)
    order = ["service", "pedestrian", "living_street", "unclassified", "residential", "tertiary", "secondary", "primary", "trunk"]
    for layer in ("case", "fill"):
        for cl in order:
            ds = "".join(d for r, d in rp if r["class"] == cl)
            if not ds:
                continue
            w = ROAD_W[cl] * scale_k
            major = cl in ("primary", "trunk", "secondary")
            if layer == "case":
                g.append(f'<path d="{ds}" fill="none" stroke="{C["major_case"] if major else C["case"]}" '
                         f'stroke-width="{_f(w + .32*scale_k)}" stroke-linecap="round" stroke-linejoin="round"/>')
            else:
                g.append(f'<path d="{ds}" fill="none" stroke="{C["major"] if major else C["road"]}" '
                         f'stroke-width="{_f(w)}" stroke-linecap="round" stroke-linejoin="round"/>')
    # 桜坂
    if mode == "green":
        sak = [d for r, d in rp if nm(r) == "桜坂"]
        g.append(f'<path d="{"".join(sak)}" fill="none" stroke="#e3a3b4" stroke-width="{_f(1.3*scale_k)}" stroke-linecap="round" opacity=".9"/>')

    # 鉄道
    rails = [r for r in load("local_roads") if r["subtype"] == "rail" and r["class"] != "unknown"]
    rr = prep(rails, P, clip, simplify=0.05)
    ds = "".join(d for _, d in rr)
    g.append(f'<path d="{ds}" fill="none" stroke="#8c8c8c" stroke-width="{_f(.8*scale_k)}"/>')
    g.append(f'<path d="{ds}" fill="none" stroke="#fff" stroke-width="{_f(.38*scale_k)}" stroke-dasharray="{_f(1.3*scale_k)} {_f(1.3*scale_k)}"/>')

    # 西嶺町の町域
    towns = town_polys()
    nish = towns[("neighborhood", "西嶺町")].intersection(clip)
    nd = d_of(P.geom(nish))
    g.append(f'<path d="{nd}" fill="{C["deep"]}" fill-opacity="{.07 if mode != "green" else .05}" stroke="{C["accent"]}" '
             f'stroke-width="{_f(.55*scale_k)}" stroke-dasharray="{_f(1.4*scale_k)} {_f(.8*scale_k)}" stroke-linejoin="round"/>')

    labels = []
    if opts.get("labels", True):
        k = scale_k
        # 周りの町名
        names = [("neighborhood", "田園調布本町"), ("neighborhood", "東嶺町"), ("neighborhood", "北嶺町"),
                 ("neighborhood", "田園調布南"), ("neighborhood", "雪谷大塚町"), ("microhood", "久が原"),
                 ("microhood", "南久が原"), ("microhood", "鵜の木"), ("microhood", "南雪谷"),
                 ("microhood", "田園調布"), ("microhood", "東雪谷")]
        for key in names:
            if key not in towns:
                continue
            p = label_point(towns[key], clip)
            if p is None:
                continue
            x, y = P.pt(p.x, p.y)
            if 6 < x < P.w - 6 and 4 < y < P.h - 4:
                labels.append(text(x, y, key[1], size=2.2 * k, fill=C["text2"], weight=500, ls=.18))
        # 学校
        for r, d in schools:
            n = nm(r)
            for full, short in (("東調布第一小学校", "東調布第一小学校"), ("東調布中学校", "東調布中学校")):
                if full in n and "仮設" not in n:
                    c = P.geom(wkb.loads(r["geometry"]).intersection(clip)).centroid
                    dy = -2.6 if "中学校" in short else 3.9
                    weight = 700 if mode == "school" else 500
                    labels.append(text(c.x, c.y + dy * k, short, size=2.3 * k, fill="#5a5a5a", weight=weight))
        # 公園など（緑の地図）
        if mode == "green":
            for r, d in parks:
                n = nm(r)
                if n in ("大田区立 田園調布せせらぎ公園", "東調布公園", "西嶺高砂公園", "宝来公園"):
                    c = P.geom(wkb.loads(r["geometry"]).intersection(clip)).representative_point()
                    labels.append(text(c.x, c.y, n.replace("大田区立 ", ""), size=2.1 * k, fill="#3f6b48", weight=500))
        # 駅
        for s in opts.get("stations", ["御嶽山", "久が原", "沼部", "鵜の木", "雪が谷大塚", "多摩川", "田園調布"]):
            lon, lat = ST[s]
            x, y = P.pt(lon, lat)
            if not (0 < x < P.w and 0 < y < P.h):
                continue
            em = s in opts.get("em_stations", ["御嶽山", "久が原"])
            r_ = (1.25 if em else 1.0) * k
            labels.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r_)}" fill="#fff" stroke="{C["deep"] if em else C["rail"]}" stroke-width="{_f(.55*k)}"/>')
            dx, anchor = (2.0 * k, "start")
            if s in opts.get("left", ("沼部", "多摩川", "田園調布")):
                dx, anchor = (-2.0 * k, "end")
            labels.append(text(x + dx, y + .9 * k, f"{s}駅", size=(2.6 if em else 2.25) * k,
                               fill=C["deep"] if em else C["text"], weight=700 if em else 500, anchor=anchor))
        # 目印
        for m in opts.get("marks", []):
            lab, lon, lat, col = m[:4]
            side = m[4] if len(m) > 4 else "start"
            dy = m[5] if len(m) > 5 else 0
            x, y = P.pt(lon, lat)
            labels.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(.7*k)}" fill="{col}"/>')
            labels.append(text(x + (1.5 if side == "start" else -1.5) * k, y + (.85 + dy) * k, lab, size=2.15 * k,
                               fill=col, weight=500, anchor=side))
        # 水の名前
        if mode == "green":
            for lab, lon, lat, rot in (("六郷用水", 139.6736, 35.5788, -32), ("多摩川", 139.6698, 35.5765, -40)):
                x, y = P.pt(lon, lat)
                labels.append(text(x, y, lab, size=2.3 * k, fill="#4f8597", weight=700, rotate=rot, ls=.3))
        # 西嶺町の札
        rp_ = nish.representative_point()
        x, y = P.pt(*opts.get("tag_at", (rp_.x, rp_.y)))
        tw = 15.5 * k
        labels.append(f'<g transform="translate({_f(x)} {_f(y)})"><rect x="{_f(-tw/2)}" y="{_f(-3.4*k)}" width="{_f(tw)}" height="{_f(6.2*k)}" rx="{_f(.6*k)}" fill="{C["deep"]}"/>'
                      f'<text x="0" y="{_f(1.15*k)}" font-size="{_f(3.1*k)}" font-weight="700" fill="#fff" text-anchor="middle" letter-spacing=".2em">西嶺町</text></g>')
    return "".join(g) + "".join(labels), P


def scalebar(P, x, y, meters, k=1.0):
    L = P.mm(meters)
    lab = f"{meters}m" if meters < 1000 else f"{meters//1000}km"
    return (f'<g font-family="{FONT}"><path d="M{_f(x)} {_f(y-1.2)}V{_f(y)}H{_f(x+L)}V{_f(y-1.2)}" fill="none" stroke="{C["text"]}" stroke-width=".3"/>'
            f'<text x="{_f(x+L+1.2)}" y="{_f(y)}" font-size="{_f(2*k)}" fill="{C["text"]}">{lab}</text>'
            f'<g transform="translate({_f(x+L+12)} {_f(y-2.6)})"><path d="M0 -2.6L1.2 1.2L0 .4L-1.2 1.2Z" fill="{C["text"]}"/>'
            f'<text x="0" y="4.2" font-size="1.9" text-anchor="middle" fill="{C["text"]}">北</text></g></g>')


def svg_wrap(P, body, cls="map", label="地図"):
    return (f'<svg class="{cls}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_f(P.w)} {_f(P.h)}" '
            f'width="{_f(P.w)}mm" height="{_f(P.h)}mm" font-family="{FONT}" role="img" aria-label="{label}">{body}</svg>')


def local_map(bbox, width_mm, mode="town", **kw):
    body, P = local_layers(bbox, width_mm, dict(mode=mode, **kw))
    body += scalebar(P, 4, P.h - 4, 200 if P.w / P.s < 2600 else 500)
    return svg_wrap(P, body, label=kw.get("aria", "西嶺町周辺の地図"))


# ---------------------------------------------------------------- 広域の地図
WIDE_W = {"motorway": 1.25, "trunk": .95, "primary": .7, "secondary": .42}


def wide_layers(bbox, width_mm, roads_em=False):
    P = Proj(bbox, width_mm)
    clip = box(*bbox)
    g = [f'<rect width="{_f(P.w)}" height="{_f(P.h)}" fill="{C["bg"]}"/>']
    wa = [r for r in load("wide_water") if r["class"] in ("river", "water", "bay", "ocean", "sea", "canal", "reservoir", "basin", "pond")
          and r["subtype"] != "human_made"]
    wp = []
    for r, d in prep(wa, P, clip, simplify=.08):
        if wkb.loads(r["geometry"]).geom_type in ("Polygon", "MultiPolygon"):
            wp.append(d)
    g.append(f'<path d="{"".join(wp)}" fill="{C["water"]}"/>')
    tama = [d for r, d in prep([r for r in wa if nm(r) == "多摩川"], P, clip, simplify=.08)]
    g.append(f'<path d="{"".join(tama)}" fill="none" stroke="{C["water"]}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
    # 区・市の境
    loc = [r for r in load("divisions") if r["subtype"] in ("locality", "county")]
    for r, d in prep(loc, P, clip, simplify=.1):
        g.append(f'<path d="{d}" fill="none" stroke="#bdbdbd" stroke-width=".3" stroke-dasharray="1.2 .9"/>')
    roads = [r for r in load("wide_roads") if r["subtype"] == "road" and r["class"] in WIDE_W]
    rp = prep(roads, P, clip, simplify=.06)
    for layer in ("case", "fill"):
        for cl in ("secondary", "primary", "trunk", "motorway"):
            ds = "".join(d for r, d in rp if r["class"] == cl)
            w = WIDE_W[cl] * (1.15 if roads_em and cl != "secondary" else 1)
            if layer == "case":
                col = C["mw_case"] if cl == "motorway" else C["major_case"]
                g.append(f'<path d="{ds}" fill="none" stroke="{col}" stroke-width="{_f(w+.3)}" stroke-linecap="round" stroke-linejoin="round"/>')
            else:
                col = C["mw"] if cl == "motorway" else "#fff"
                g.append(f'<path d="{ds}" fill="none" stroke="{col}" stroke-width="{_f(w)}" stroke-linecap="round" stroke-linejoin="round"/>')
    rails = [r for r in load("wide_roads") if r["subtype"] == "rail" and r["class"] in ("standard_gauge", "subway", "light_rail", "monorail")]
    rr = prep(rails, P, clip, simplify=.06)
    g.append(f'<path d="{"".join(d for r, d in rr if r["class"] != "subway")}" fill="none" stroke="#9c9c9c" stroke-width=".42"/>')
    return g, P, rp


def road_label(P, rp, name, size=2.1, at=.5, fill=None, offset=0.0):
    segs = [wkb.loads(r["geometry"]) for r, d in rp if nm(r) == name]
    if not segs:
        return ""
    merged = linemerge(unary_union([P.geom(s.intersection(box(*P.bbox))) for s in segs]))
    lines = [merged] if merged.geom_type == "LineString" else list(getattr(merged, "geoms", []))
    lines = [l for l in lines if l.geom_type == "LineString"]
    if not lines:
        return ""
    L = max(lines, key=lambda l: l.length)
    p = L.interpolate(at, normalized=True)
    q = L.interpolate(min(at + .02, 1), normalized=True)
    ang = math.degrees(math.atan2(q.y - p.y, q.x - p.x))
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    nx, ny = -math.sin(math.radians(ang)) * offset, math.cos(math.radians(ang)) * offset
    return text(p.x + nx, p.y + ny + size * .35, name, size=size, fill=fill or "#6e6e6e", weight=500, rotate=ang, halo=.8)


WARDS = [("大田区", 139.712, 35.596), ("世田谷区", 139.640, 35.632), ("目黒区", 139.690, 35.630),
         ("品川区", 139.722, 35.612), ("川崎市", 139.655, 35.552), ("渋谷区", 139.690, 35.668)]


def bbox_for(width_mm, height_mm, m_per_mm, frac, center=None):
    """center（既定は西嶺町）が枠の frac（左上からの割合）に来る範囲"""
    lon, lat = center or NISHIMINE
    kx = math.cos(math.radians(lat)) * 111320
    dlon, dlat = width_mm * m_per_mm / kx, height_mm * m_per_mm / 110950
    x0 = lon - frac[0] * dlon
    y1 = lat + frac[1] * dlat
    return (x0, y1 - dlat, x0 + dlon, y1)


def wide_map(width_mm=148.5, height_mm=210, mag=True):
    bbox = bbox_for(width_mm, height_mm, 100, (.30, .33))
    g, P, rp = wide_layers(bbox, width_mm)
    lab = []
    for n, lon, lat in WARDS:
        x, y = P.pt(lon, lat)
        lab.append(text(x, y, n, size=3.0, fill="#a3a3a3", weight=500, ls=.3))
    for s in ("五反田", "蒲田", "田園調布", "二子玉川", "自由が丘", "武蔵小杉", "旗の台", "御嶽山", "目黒", "品川", "大井町"):
        x, y = P.pt(*ST[s])
        em = s == "御嶽山"
        lab.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(1 if em else .8)}" fill="#fff" stroke="{C["deep"] if em else C["rail"]}" stroke-width=".45"/>')
        right = s not in ("田園調布", "二子玉川", "武蔵小杉", "自由が丘")
        lab.append(text(x + (1.7 if right else -1.7), y + .8, s, size=2.4 if not em else 2.5,
                        fill=C["deep"] if em else C["text"], weight=700 if em else 500, anchor="start" if right else "end"))
    hx, hy = P.pt(139.7846, 35.5491)
    lab.append(text(hx, hy, "羽田空港", size=2.5, fill=C["text"], weight=700))
    for n, at, off in (("環八通り", .55, 0), ("中原街道", .45, 0), ("第三京浜道路", .5, 0), ("第二京浜", .35, 0)):
        lab.append(road_label(P, rp, n, at=at, offset=off))
    x, y = P.pt(139.6505, 35.5905)
    lab.append(text(x, y, "多摩川", size=2.6, fill="#4f8597", weight=700, rotate=-30, ls=.3))
    # 西嶺町の位置
    cx, cy = P.pt(*NISHIMINE)
    body = "".join(g) + "".join(lab)
    if mag:
        R, r0 = 31.0, 3.2
        R = 40.0
        mx, my = P.w * .60, P.h * .69
        # はめ込み：西嶺町を中心に約 1.9km 四方
        half_lon, half_lat = .0105, .0086
        ib = (NISHIMINE[0] - half_lon, NISHIMINE[1] - half_lat, NISHIMINE[0] + half_lon, NISHIMINE[1] + half_lat)
        inner, IP = local_layers(ib, 2 * R, dict(mode="town", k=.9, stations=["御嶽山", "久が原", "鵜の木", "沼部"], left=("沼部",),
                                                 tag_at=(NISHIMINE[0] - .0002, NISHIMINE[1] - .0004)))
        # 接線
        d = math.hypot(mx - cx, my - cy)
        a = math.atan2(my - cy, mx - cx)
        t = math.asin((R - r0) / d)
        p1 = (cx + r0 * math.cos(a + math.pi / 2 + t), cy + r0 * math.sin(a + math.pi / 2 + t))
        p2 = (mx + R * math.cos(a + math.pi / 2 + t), my + R * math.sin(a + math.pi / 2 + t))
        p3 = (mx + R * math.cos(a - math.pi / 2 - t), my + R * math.sin(a - math.pi / 2 - t))
        p4 = (cx + r0 * math.cos(a - math.pi / 2 - t), cy + r0 * math.sin(a - math.pi / 2 - t))
        body += (f'<defs><linearGradient id="cone" x1="{_f(cx)}" y1="{_f(cy)}" x2="{_f(mx)}" y2="{_f(my)}" gradientUnits="userSpaceOnUse">'
                 f'<stop offset="0" stop-color="{C["deep"]}" stop-opacity=".16"/><stop offset="1" stop-color="{C["deep"]}" stop-opacity=".03"/></linearGradient>'
                 f'<clipPath id="magc"><circle cx="{_f(mx)}" cy="{_f(my)}" r="{_f(R)}"/></clipPath></defs>'
                 f'<path d="M{_f(p1[0])} {_f(p1[1])}L{_f(p2[0])} {_f(p2[1])}A{_f(R)} {_f(R)} 0 0 0 {_f(p3[0])} {_f(p3[1])}L{_f(p4[0])} {_f(p4[1])}Z" fill="url(#cone)"/>'
                 f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r0)}" fill="{C["deep"]}" fill-opacity=".12" stroke="{C["deep"]}" stroke-width=".5"/>'
                 f'<g clip-path="url(#magc)"><svg x="{_f(mx-R)}" y="{_f(my-R)}" width="{_f(2*R)}" height="{_f(2*R)}" '
                 f'viewBox="0 {_f((IP.h-2*R)/2)} {_f(IP.w)} {_f(2*R)}" preserveAspectRatio="xMidYMid slice">{inner}</svg></g>'
                 f'<circle cx="{_f(mx)}" cy="{_f(my)}" r="{_f(R)}" fill="none" stroke="#fff" stroke-width="1.6"/>'
                 f'<circle cx="{_f(mx)}" cy="{_f(my)}" r="{_f(R+.8)}" fill="none" stroke="{C["deep"]}" stroke-width=".35"/>')
    body += scalebar(P, 4, P.h - 4, 2000)
    return svg_wrap(P, body, label="西嶺町の位置（広域図）")


def roads_map(width_mm=172, height_mm=210):
    """車の地図：主要道路を強調し、西嶺町から直線距離 2km・5km・8km の円"""
    bbox = bbox_for(width_mm, height_mm, 110, (.45, .45))
    g, P, rp = wide_layers(bbox, width_mm, roads_em=True)
    lab = []
    cx, cy = P.pt(*NISHIMINE)
    for km, ang in ((2, -62), (5, -62), (8, 112)):
        r = P.mm(km * 1000)
        lab.append(f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}" fill="none" stroke="{C["text"]}" stroke-width=".35" stroke-dasharray="1.4 1"/>')
        lab.append(text(cx + r * math.cos(math.radians(ang)), cy + r * math.sin(math.radians(ang)), f"直線{km}km",
                        size=2.2, fill=C["deep"], weight=700))
    for n, lon, lat in WARDS:
        x, y = P.pt(lon, lat)
        lab.append(text(x, y, n, size=2.9, fill="#a3a3a3", weight=500, ls=.3))
    for n, at in (("環八通り", .5), ("中原街道", .38), ("第三京浜道路", .45), ("第二京浜", .3), ("東名高速道路", .5),
                  ("首都高速2号目黒線", .5), ("首都高速湾岸線", .5), ("第一京浜", .45), ("多摩堤通り", .55)):
        lab.append(road_label(P, rp, n, size=2.2, at=at))
    hx, hy = P.pt(139.7846, 35.5491)
    lab.append(text(hx, hy, "羽田空港", size=2.6, fill=C["text"], weight=700))
    for s in ("五反田", "蒲田", "二子玉川", "武蔵小杉", "品川", "渋谷", "川崎"):
        x, y = P.pt(*ST[s])
        lab.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r=".8" fill="#fff" stroke="{C["rail"]}" stroke-width=".45"/>')
        lab.append(text(x + 1.6, y + .8, s, size=2.3, anchor="start", weight=500))
    lab.append(f'<g transform="translate({_f(cx)} {_f(cy)})"><circle r="1.6" fill="{C["deep"]}"/>'
               f'<rect x="-8" y="-8.6" width="16" height="5.4" rx=".6" fill="{C["deep"]}"/>'
               f'<text y="-4.7" font-size="2.9" font-weight="700" fill="#fff" text-anchor="middle" letter-spacing=".2em">西嶺町</text></g>')
    x, y = P.pt(139.6290, 35.6005)
    lab.append(text(x, y, "多摩川", size=2.5, fill="#4f8597", weight=700, rotate=-28, ls=.3))
    body = "".join(g) + "".join(lab) + scalebar(P, 4, P.h - 4, 2000)
    return svg_wrap(P, body, label="西嶺町周辺の主な道路")


# ---------------------------------------------------------------- 路線図（池上線＋多摩川線）
IKEGAMI = ["五反田", "大崎広小路", "戸越銀座", "荏原中延", "旗の台", "長原", "洗足池", "石川台", "雪が谷大塚",
           "御嶽山", "久が原", "千鳥町", "池上", "蓮沼", "蒲田"]
# 東急多摩川線は多摩川〜蒲田の7駅。沼部を御嶽山と同じ段に置くと、多摩川が雪が谷大塚の段、蒲田が池上線の蒲田と同じ段にそろう
TAMAGAWA = ["多摩川", "沼部", "鵜の木", "下丸子", "武蔵新田", "矢口渡", "蒲田"]
TRANSFER = {"五反田": "JR山手線・都営浅草線", "旗の台": "東急大井町線", "多摩川": "東急東横線・目黒線", "蒲田": "JR京浜東北線"}


def route_svg(width=84.0, height=162.0):
    """池上線（メイン）と東急多摩川線（サブ）を縦に並べ、本物件を御嶽山と沼部のあいだに置く（単位 mm）"""
    n = len(IKEGAMI)
    top = 6.0
    step = 138.0 / (n - 1)
    x, x2 = 25.0, 63.0
    i0 = IKEGAMI.index("御嶽山")
    t0 = i0 - 1                      # 多摩川の段
    Y = lambda i: top + step * i
    yk = Y(n - 1)                    # 蒲田の段
    gray = "#a8a8a8"
    out = []
    # 線：上り（五反田・多摩川へ）は黒、蒲田へは灰
    out.append(f'<line x1="{x}" y1="{_f(Y(0))}" x2="{x}" y2="{_f(Y(i0))}" stroke="{C["deep"]}" stroke-width="2.4" stroke-linecap="round"/>')
    out.append(f'<line x1="{x}" y1="{_f(Y(i0))}" x2="{x}" y2="{_f(yk)}" stroke="{gray}" stroke-width="2.4" stroke-linecap="round"/>')
    out.append(f'<line x1="{x2}" y1="{_f(Y(t0))}" x2="{x2}" y2="{_f(Y(i0))}" stroke="{C["deep"]}" stroke-width="1.8" stroke-linecap="round"/>')
    out.append(f'<line x1="{x2}" y1="{_f(Y(i0))}" x2="{x2}" y2="{_f(yk)}" stroke="{gray}" stroke-width="1.8" stroke-linecap="round"/>')

    def station(cx, y, s, side, em=False, sub=False):
        tr = s in TRANSFER or s == "久が原"
        r = 3.1 if em else (2.6 if sub else (2.2 if tr else 1.5))
        bold = em or sub or tr
        stroke = C["deep"] if bold else "#a0a0a0"
        sw = .9 if sub else (.7 if tr else .5)
        out.append(f'<circle cx="{cx}" cy="{_f(y)}" r="{r}" fill="{C["accent"] if em else "#fff"}" stroke="{stroke}" stroke-width="{sw}"/>')
        size = 4.0 if em else (3.6 if sub else (3.2 if tr else 2.8))
        weight = 900 if em else (800 if sub else (700 if tr else 400))
        tx, anchor = (cx - 5.4, "end") if side == "l" else (cx + 4.4, "start")
        out.append(f'<text x="{_f(tx)}" y="{_f(y+size*.36)}" font-size="{size}" font-weight="{weight}" '
                   f'fill="{C["deep"] if bold else C["text"]}" text-anchor="{anchor}">{s}</text>')

    for i, s in enumerate(IKEGAMI[:-1]):
        station(x, Y(i), s, "l", em=s == "御嶽山")
        if s in TRANSFER:
            out.append(f'<text x="{x+5}" y="{_f(Y(i)+.9)}" font-size="2.35" fill="{C["text"]}">乗換 {TRANSFER[s]}</text>')
    for j, s in enumerate(TAMAGAWA[:-1]):
        station(x2, Y(t0 + j), s, "r", sub=s == "沼部")
    # 多摩川の乗換は、線の始まる上に
    out.append(f'<text x="{_f(x2+5)}" y="{_f(Y(t0)-4.6)}" font-size="2.35" fill="{C["text"]}" text-anchor="middle">乗換 {TRANSFER["多摩川"]}</text>')
    # 蒲田：2つの線が出会う駅
    out.append(f'<rect x="{_f(x-2.4)}" y="{_f(yk-2.4)}" width="{_f(x2-x+4.8)}" height="4.8" rx="2.4" fill="#fff" stroke="{C["deep"]}" stroke-width=".7"/>')
    out.append(f'<text x="{_f(x-5.4)}" y="{_f(yk+3.2*.36)}" font-size="3.2" font-weight="700" fill="{C["deep"]}" text-anchor="end">蒲田</text>')
    out.append(f'<text x="{_f((x+x2)/2)}" y="{_f(yk+.85)}" font-size="2.35" fill="{C["text"]}" text-anchor="middle">乗換 {TRANSFER["蒲田"]}</text>')

    # 本物件：御嶽山と沼部のあいだ
    y9, xm = Y(i0), (x + x2) / 2
    out.append(f'<line x1="{_f(x+3.6)}" y1="{_f(y9)}" x2="{_f(xm-2.4)}" y2="{_f(y9)}" stroke="{C["deep"]}" stroke-width=".35" stroke-dasharray=".9 .7"/>')
    out.append(f'<line x1="{_f(xm+2.4)}" y1="{_f(y9)}" x2="{_f(x2-3.1)}" y2="{_f(y9)}" stroke="{C["deep"]}" stroke-width=".35" stroke-dasharray=".9 .7"/>')
    out.append(f'<path d="M{_f(xm)} {_f(y9-2.1)}L{_f(xm+1.9)} {_f(y9-.5)}V{_f(y9+1.7)}H{_f(xm-1.9)}V{_f(y9-.5)}Z" fill="{C["deep"]}"/>')
    out.append(f'<text x="{_f(xm)}" y="{_f(y9-3.3)}" font-size="2.6" font-weight="800" fill="{C["deep"]}" text-anchor="middle">本物件</text>')
    out.append(f'<text x="{_f((x+3.6+xm-2.4)/2)}" y="{_f(y9+3.7)}" font-size="2.4" font-weight="700" fill="{C["deep"]}" text-anchor="middle">徒歩10分</text>')
    out.append(f'<text x="{_f((xm+2.4+x2-3.1)/2)}" y="{_f(y9+3.7)}" font-size="2.4" font-weight="700" fill="{C["deep"]}" text-anchor="middle">徒歩8分</text>')

    # 駅数：御嶽山から
    ax = x + 7.5
    out.append(f'<path d="M{ax} {_f(Y(i0)-6)}V{_f(Y(0)+4.5)}" stroke="{C["deep"]}" stroke-width=".4" fill="none" marker-end="url(#ar)"/>')
    out.append(f'<text x="{ax+2.6}" y="{_f(Y(i0/2+.3))}" font-size="3.1" font-weight="700" fill="{C["deep"]}">五反田まで</text>')
    out.append(f'<text x="{ax+2.6}" y="{_f(Y(i0/2+.3)+4.4)}" font-size="3.1" font-weight="700" fill="{C["deep"]}">9駅・乗換なし</text>')
    out.append(f'<path d="M{ax} {_f(Y(i0)+6)}V{_f(yk-4.5)}" stroke="{C["deep"]}" stroke-width=".4" fill="none" marker-end="url(#ar2)"/>')
    out.append(f'<text x="{ax+2.6}" y="{_f(Y(i0+2.3))}" font-size="3.1" font-weight="700" fill="{C["deep"]}">蒲田まで</text>')
    out.append(f'<text x="{ax+2.6}" y="{_f(Y(i0+2.3)+4.4)}" font-size="3.1" font-weight="700" fill="{C["deep"]}">5駅・乗換なし</text>')

    # 凡例
    ly = yk + 11.5
    for k, (lx, name, w) in enumerate(((x - 9, "東急池上線", 2.4), (x + 20, "東急多摩川線", 1.8))):
        out.append(f'<line x1="{_f(lx)}" y1="{_f(ly-.8)}" x2="{_f(lx+7)}" y2="{_f(ly-.8)}" stroke="{C["deep"]}" stroke-width="{w*.6:.2f}" stroke-linecap="round"/>')
        out.append(f'<text x="{_f(lx+9)}" y="{_f(ly)}" font-size="2.4" fill="{C["text"]}">{name}</text>')
    defs = (f'<defs><marker id="ar" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" markerHeight="4" orient="auto">'
            f'<path d="M0 0L6 3L0 6Z" fill="{C["deep"]}"/></marker>'
            f'<marker id="ar2" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" markerHeight="4" orient="auto">'
            f'<path d="M0 0L6 3L0 6Z" fill="{C["deep"]}"/></marker></defs>')
    return (f'<svg class="route" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_f(width)} {_f(height)}" width="{_f(width)}mm" height="{_f(height)}mm" '
            f'font-family="{FONT}" role="img" aria-label="東急池上線と東急多摩川線の路線図">{defs}{"".join(out)}</svg>')


# ---------------------------------------------------------------- 書き出し
def build():
    OUT.mkdir(parents=True, exist_ok=True)
    n0, n1 = NISHIMINE
    maps = {
        "wide": wide_map(148.5, 210),
        # 街：130×112mm、1mm＝16m
        "town": local_map(bbox_for(130, 112, 16, (.5, .5)), 130, mode="town",
                          marks=[("御嶽神社", 139.68091, 35.58616, "#5a5a5a", "end", -.6),
                                 ("イオンスタイル御嶽山駅前", 139.68189, 35.58569, "#5a5a5a", "end", 1.2)],
                          tag_at=(n0 - .0004, n1 - .0006)),
        # 学校：89×150mm、1mm＝10m
        "school": local_map(bbox_for(89, 150, 10, (.5, .5), center=(139.6795, 35.5826)), 89, mode="school",
                            stations=["御嶽山"], tag_at=(n0 + .0006, n1 - .0012)),
        # 緑：140×82mm、1mm＝19m。多摩川寄り
        "green": local_map(bbox_for(140, 82, 19, (.5, .5), center=(139.6755, 35.5810)), 140, mode="green",
                           stations=["御嶽山", "久が原", "沼部", "鵜の木", "多摩川"], em_stations=["御嶽山"],
                           marks=[("御嶽神社", 139.68091, 35.58616, "#5a5a5a", "end")],
                           tag_at=(n0 + .0002, n1 - .0006)),
        "roads": roads_map(107, 210),
        "route": route_svg(),
    }
    for k, v in maps.items():
        (OUT / f"{k}.svg").write_text(v, encoding="utf-8")
        print(f"assets/maps/{k}.svg {len(v)//1024} KB")


if __name__ == "__main__":
    build()
