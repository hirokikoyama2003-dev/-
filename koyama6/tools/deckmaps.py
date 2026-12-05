"""16:9 デッキ用の地図（グレー基調＋物件名ボックス）.

maps.py の部品を使い、配色だけを差し替える。use_mono() を呼んでから使う。
"""
import json
import math
from functools import lru_cache

import maps
from geo import LOT_NE, load_osm, lot_polygon, to_m, walk_min
from maps import (CAT, COL, DATA, LINES, Canvas, d_of, data, facilities, rails_svg, roads_svg,
                  route_from_lot, station_points, stations_access, text)

NAME = ("Koyama 6", "House")
BRAND = "#4a3f2e"      # 物件名ボックス
CREAM = "#e9dfc6"
ROUTE = "#8c7550"      # 徒歩ルート

MONO = dict(ground="#efefec", block="#f4f4f2", bld="#e3e3df", bld_line="#d5d5d0", road="#ffffff", road_case="#d3d3ce",
            major="#ffffff", major_case="#bcbcb6", water="#d3dce1", park="#d6e0cc", park_line="#c3d0b6",
            ink="#2b2b2b", sub="#6e6e6e", accent=ROUTE, gold="#9c8456", meguro="#9c8456", oimachi="#a9a9a4", ikegami="#a9a9a4")
MONO_CAT = {"park": "#6f8f60", "edu": "#b48b4f", "public": "#6d7b88", "medical": "#a8605a", "shop": "#7f6a96"}


def use_mono():
    COL.update(MONO)
    LINES["目黒線"]["color"] = COL["meguro"]
    LINES["大井町線"]["color"] = COL["oimachi"]
    LINES["池上線"]["color"] = COL["ikegami"]
    for k, v in MONO_CAT.items():
        CAT[k] = (v, CAT[k][1])


def extent(cx, cy, wmm, hmm, mpm):
    return (cx - wmm * mpm / 2, cx + wmm * mpm / 2, cy - hmm * mpm / 2, cy + hmm * mpm / 2)


def lot_center():
    lp = lot_polygon()
    return sum(p[0] for p in lp) / 4, sum(p[1] for p in lp) / 4


@lru_cache(None)
def parks():
    out = [p for p in load_osm(DATA / "osm_parks.json") if len(p["geom"]) > 2]
    d = json.loads((DATA / "osm_rinshi.json").read_text())
    for e in d["elements"]:
        if e["type"] == "way" and "林試の森" in e.get("tags", {}).get("name", ""):
            out.append(dict(id=f"way/{e['id']}", tags=e["tags"], geom=[to_m(p["lon"], p["lat"]) for p in e["geometry"]]))
    return out


@lru_cache(None)
def rinshi_gate():
    """林試の森公園：敷地から道路距離で最も近い門。"""
    d = json.loads((DATA / "osm_rinshi.json").read_text())
    best = None
    for e in d["elements"]:
        if e["type"] == "node" and e.get("tags", {}).get("name"):
            p = to_m(e["lon"], e["lat"])
            if p[1] < 1100:
                continue
            m, path = route_from_lot(p)
            if best is None or m < best["m"]:
                best = dict(name=e["tags"]["name"], m=m, min=walk_min(m), path=path, x=p[0], y=p[1])
    return best


# ------------------------------------------------------------------ parts

def base(c, buildings=True, min_class=0, scale_w=1.25, case_extra=6, rail_w=1.0, park_list=None):
    out = [c.header(),
           f'<rect x="{c.x0}" y="{-c.y1}" width="{c.x1 - c.x0}" height="{c.y1 - c.y0}" fill="{COL["ground"]}"/>',
           maps.parks_svg(c, park_list if park_list is not None else parks()),
           maps.water_svg(c)]
    if buildings:
        out.append(maps.buildings_svg(c))
    out.append(roads_svg(c, min_class=min_class, scale_w=scale_w, case_extra=case_extra))
    out.append(rails_svg(c, width_mm=rail_w))
    return out


def box_marker(c, x, y, pt=7.2, name=NAME):
    """物件名ボックス（下の三角の先が地点）。"""
    size = c.pt(pt)
    w = size * 5.0
    tri = size * .9
    bx0, by_bottom = x - w / 2, y + tri
    out = (f'<g><path d="M{x - tri * .8:.1f},{-by_bottom:.1f}L{x:.1f},{-y:.1f}L{x + tri * .8:.1f},{-by_bottom:.1f}Z" fill="{BRAND}"/>'
           f'<rect x="{bx0:.1f}" y="{-(by_bottom + w):.1f}" width="{w:.1f}" height="{w:.1f}" fill="{BRAND}"/>')
    cy = by_bottom + w / 2
    for i, ln in enumerate(name):
        out += (f'<text x="{x:.1f}" y="{-(cy + size * (.62 - i * 1.24)):.1f}" font-size="{size:.1f}" fill="{CREAM}" '
                f'font-family="\'Jost\',sans-serif" font-weight="400" text-anchor="middle" dominant-baseline="central">{ln}</text>')
    return out + "</g>"


def station_tag(c, x, y, name, dx=0, dy=0, pt=7.2, main=False):
    size = c.pt(pt)
    label = name + "駅"
    wbox = size * (len(label) + 1.2)
    hbox = size * 1.75
    bx, by = x + dx, y + dy
    fill, tcol, stroke = (BRAND, CREAM, BRAND) if main else ("#ffffff", COL["ink"], "#8d8d88")
    out = ""
    if dx or dy:
        out += f'<line x1="{x:.1f}" y1="{-y:.1f}" x2="{bx:.1f}" y2="{-by:.1f}" stroke="#8d8d88" stroke-width="{size * .1:.1f}"/>'
    out += f'<circle cx="{x:.1f}" cy="{-y:.1f}" r="{size * .4:.1f}" fill="#ffffff" stroke="{COL["ink"]}" stroke-width="{size * .2:.1f}"/>'
    out += (f'<rect x="{bx - wbox / 2:.1f}" y="{-by - hbox / 2:.1f}" width="{wbox:.1f}" height="{hbox:.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{size * .1:.1f}"/>')
    out += text(c, bx, by, label, pt, tcol, 700, halo=False)
    return out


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


def label(c, x, y, s, pt=7.2, color=None, weight=700, anchor="middle"):
    return text(c, x, y, s, pt, color or COL["sub"], weight, anchor)


def chip(c, x, y, main, sub, pt=7.6, anchor="middle"):
    """白地の注記（例：西小山駅 徒歩5分 / 約360m）。"""
    size = c.pt(pt)
    w = size * (max(len(main), len(sub) * .8) + 1.6)
    h = size * 2.9
    x0 = x - w / 2 if anchor == "middle" else x
    return (f'<g><rect x="{x0:.1f}" y="{-y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#ffffff" stroke="{BRAND}" stroke-width="{size * .08:.1f}"/>'
            + text(c, x0 + w / 2, y + size * .55, main, pt, BRAND, 800, halo=False)
            + text(c, x0 + w / 2, y - size * .75, sub, max(7.0, pt * .82), COL["sub"], 600, halo=False) + "</g>")


def scale_bar(c, meters, lab, right=False):
    x = (c.x1 - c.pt(12) - meters) if right else c.x0 + c.pt(12)
    y = c.y0 + c.pt(10)
    h = c.pt(1.6)
    return (f'<g><rect x="{x - c.pt(3):.1f}" y="{-y - c.pt(8):.1f}" width="{meters + c.pt(6):.1f}" height="{c.pt(11.5):.1f}" fill="#ffffff" opacity=".85"/>'
            f'<rect x="{x:.1f}" y="{-y - h:.1f}" width="{meters:.1f}" height="{h:.1f}" fill="{COL["ink"]}"/>'
            + text(c, x, y + c.pt(4), "0", 7, COL["ink"], 600, "middle", False)
            + text(c, x + meters, y + c.pt(4), lab, 7, COL["ink"], 600, "middle", False) + "</g>")


def north(c, inset=12, left=False):
    r = c.pt(7.5)
    x = c.x0 + c.pt(inset) if left else c.x1 - c.pt(inset)
    y = c.y1 - c.pt(inset + 8)
    return (f'<g><path d="M{x:.1f},{-y - r:.1f}L{x + r * .42:.1f},{-y + r * .62:.1f}L{x:.1f},{-y + r * .28:.1f}L{x - r * .42:.1f},{-y + r * .62:.1f}Z" fill="{COL["ink"]}"/>'
            + text(c, x, y + r * 1.7, "N", 7.5, COL["ink"], 700) + "</g>")


def town_names(c, pt=7.5):
    F, _, _ = data()
    out = []
    for f in F:
        if f["layer"] == "Anno" and f["props"].get("vt_code") == 800 and f["type"] == "Point":
            x, y = f["coords"]
            if c.inside(x, y, -c.pt(20)):
                out.append(text(c, x, y, f["props"]["vt_text"], pt, "#a3a39d", 700, extra=f'letter-spacing="{c.pt(1.5):.1f}"'))
    return "".join(out)


# ------------------------------------------------------------------ maps

def area_map(wmm, hmm, cx, cy, mpm, *, route_station="西小山", fac_cats=None, fac_nos=None, stations=("西小山",),
             station_offsets=None, extra=None, bar=(100, "100m"), towns=True, callout=None, buildings=True):
    c = Canvas(*extent(cx, cy, wmm, hmm, mpm), wmm)
    out = base(c, buildings=buildings, min_class=0 if mpm < 7 else 1, scale_w=1.25 if mpm < 7 else 1.0,
               case_extra=6 if mpm < 7 else 4)
    if towns:
        out.append(town_names(c))
    acc = stations_access()
    st = station_points()
    if route_station:
        out.append(route_svg(c, acc[route_station]["path"]))
    if extra:
        out.append(extra(c))
    for f in facilities():
        if fac_cats is not None and f["cat"] not in fac_cats:
            continue
        if fac_nos is not None and f["no"] not in fac_nos:
            continue
        if c.inside(f["x"], f["y"], -c.pt(4)):
            out.append(maps.fac_marker(c, f["x"], f["y"], f["no"], CAT[f["cat"]][0], pt=7.6))
    offs = station_offsets or {}
    for n in stations:
        x, y = st[n]
        if c.inside(x, y, -c.pt(4)):
            dx, dy = offs.get(n, (0, c.pt(14)))
            out.append(station_tag(c, x, y, n, dx, dy, 7.4, main=(n == "西小山")))
    if callout:
        out.append(callout(c))
    lx, ly = lot_center()
    out.append(f'<path d="{d_of([lot_polygon()], True)}" fill="{BRAND}" stroke="#ffffff" stroke-width="{c.pt(.5):.1f}"/>')
    out.append(box_marker(c, lx, ly + 2, 7.0))
    out.append("</g>")
    if bar:
        out.append(scale_bar(c, *bar))
    out.append(north(c))
    out.append("</svg>")
    return "\n".join(out), c


def zoom_map(wmm, hmm):
    """広域図＋円形の拡大図（参考：物件概要ページ）。"""
    mpm = 13.0
    lx, ly = lot_center()
    # 物件を右上寄りに置き、円を左下に
    cx, cy = lx - wmm * mpm * .08, ly - hmm * mpm * .04
    c = Canvas(*extent(cx, cy, wmm, hmm, mpm), wmm)
    out = base(c, buildings=False, min_class=1, scale_w=1.0, case_extra=4, rail_w=.9)
    st = station_points()
    offs = {"西小山": (-c.pt(34), c.pt(4)), "武蔵小山": (-c.pt(26), c.pt(6)), "洗足": (-c.pt(20), c.pt(8)),
            "大岡山": (c.pt(18), c.pt(10)), "旗の台": (-c.pt(4), c.pt(14)), "北千束": (0, -c.pt(14)), "荏原町": (0, c.pt(14)),
            "荏原中延": (-c.pt(4), c.pt(14)), "戸越銀座": (-c.pt(4), c.pt(14)), "長原": (c.pt(18), c.pt(4)),
            "洗足池": (c.pt(22), 0), "中延": (0, -c.pt(14)), "不動前": (-c.pt(20), 0)}
    for n, (x, y) in st.items():
        if c.inside(x, y, -c.pt(10)):
            dx, dy = offs.get(n, (0, c.pt(14)))
            out.append(station_tag(c, x, y, n, dx, dy, 7.0, main=(n == "西小山")))
    for n, x, y in (("林試の森公園", 420, 1350), ("洗足池公園", -930, -1190), ("目黒区", -700, 1050), ("品川区", 950, 150), ("大田区", -950, -800)):
        if c.inside(x, y, -c.pt(15)):
            col = "#5f7a50" if "公園" in n else "#a3a39d"
            out.append(text(c, x, y, n, 7.5 if "公園" in n else 8.5, col, 700, extra='' if "公園" in n else f'letter-spacing="{c.pt(3):.1f}"'))
    out.append("</g>")
    # 円（拡大図）
    R = min(wmm, hmm) * .25                       # 半径 mm
    ccx, ccy = wmm * .32, hmm * .70               # 円の中心（紙面 mm）
    px, py = (lx - c.x0) / c.s, (c.y1 - ly) / c.s  # 物件（紙面 mm）
    dist = math.hypot(px - ccx, py - ccy)
    base_ang = math.atan2(py - ccy, px - ccx)
    da = math.acos(min(.999, R / dist))
    t1 = (ccx + R * math.cos(base_ang + da), ccy + R * math.sin(base_ang + da))
    t2 = (ccx + R * math.cos(base_ang - da), ccy + R * math.sin(base_ang - da))
    zm = 4.6                                      # 拡大図の m/mm
    zx, zy = (lx - 5, ly + 105)
    zc = Canvas(*extent(zx, zy, 2 * R, 2 * R, zm), 2 * R)
    inner = base(zc, buildings=True, min_class=0, scale_w=1.25, case_extra=6, rail_w=1.0)
    inner.append(town_names(zc, 7))
    acc = stations_access()
    inner.append(route_svg(zc, acc["西小山"]["path"], 2.0))
    sx, sy = st["西小山"]
    inner.append(station_tag(zc, sx, sy, "西小山", -zc.pt(24), zc.pt(6), 7.2, main=True))
    inner.append(f'<path d="{d_of([lot_polygon()], True)}" fill="{BRAND}"/>')
    inner.append(maps.pin(zc, lx, ly, "", 7) .replace(COL["accent"], "#b5473a"))
    inner.append("</g></svg>")
    inner_svg = "\n".join(inner)
    inner_svg = inner_svg.replace(f'width="{2 * R:.2f}mm" height="{2 * R:.2f}mm"', f'x="{ccx - R:.2f}" y="{ccy - R:.2f}" width="{2 * R:.2f}" height="{2 * R:.2f}"', 1)
    base_svg = "\n".join(out) + "</svg>"
    base_svg = base_svg.replace(f'width="{wmm:.2f}mm" height="{c.hmm:.2f}mm"', f'x="0" y="0" width="{wmm:.2f}" height="{c.hmm:.2f}"', 1)
    gid = f"zg{c.uid}"
    comp = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wmm:.2f} {hmm:.2f}" width="{wmm:.2f}mm" height="{hmm:.2f}mm" font-family="\'Noto Sans JP\',sans-serif">',
            f'<defs><clipPath id="{gid}c"><circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R:.2f}"/></clipPath>'
            f'<linearGradient id="{gid}w" gradientUnits="userSpaceOnUse" x1="{px:.2f}" y1="{py:.2f}" x2="{ccx:.2f}" y2="{ccy:.2f}">'
            f'<stop offset="0" stop-color="#1e1e1e" stop-opacity=".55"/><stop offset="1" stop-color="#1e1e1e" stop-opacity=".05"/></linearGradient>'
            f'<filter id="{gid}s" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy=".6" stdDeviation="1.2" flood-opacity=".35"/></filter></defs>',
            base_svg,
            f'<path d="M{px:.2f},{py:.2f}L{t1[0]:.2f},{t1[1]:.2f}L{t2[0]:.2f},{t2[1]:.2f}Z" fill="url(#{gid}w)"/>',
            f'<circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R + .3:.2f}" fill="#ffffff" filter="url(#{gid}s)"/>',
            f'<g clip-path="url(#{gid}c)">{inner_svg}</g>',
            f'<circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{R:.2f}" fill="none" stroke="#ffffff" stroke-width="1.2"/>']
    # 物件名ボックス（紙面 mm で描く）
    bw, tri = 14, 2.6
    comp.append(f'<path d="M{px - 2.2:.2f},{py - tri:.2f}L{px:.2f},{py:.2f}L{px + 2.2:.2f},{py - tri:.2f}Z" fill="{BRAND}"/>'
                f'<rect x="{px - bw / 2:.2f}" y="{py - tri - bw:.2f}" width="{bw}" height="{bw}" fill="{BRAND}"/>'
                f'<text x="{px:.2f}" y="{py - tri - bw / 2 - 1.9:.2f}" font-size="3.1" fill="{CREAM}" font-family="\'Jost\',sans-serif" text-anchor="middle" dominant-baseline="central">{NAME[0]}</text>'
                f'<text x="{px:.2f}" y="{py - tri - bw / 2 + 2.0:.2f}" font-size="3.1" fill="{CREAM}" font-family="\'Jost\',sans-serif" text-anchor="middle" dominant-baseline="central">{NAME[1]}</text>')
    cw, ch = 31, 5.2                              # 円の下端に重ねるキャプション札
    comp.append(f'<rect x="{ccx - cw / 2:.2f}" y="{ccy + R - ch / 2:.2f}" width="{cw}" height="{ch}" rx="{ch / 2}" fill="#fff" stroke="#cfc9ba" stroke-width=".2"/>'
                f'<text x="{ccx:.2f}" y="{ccy + R:.2f}" font-size="2.6" font-weight="700" fill="{COL["sub"]}" text-anchor="middle" dominant-baseline="central">拡大図：西小山駅〜現地</text>')
    comp.append("</svg>")
    return "\n".join(comp)


def station_icon(c, x, y, r_pt=7):
    """駅アイコン（丸に電車）。"""
    r = c.pt(r_pt)
    k = r / 10
    return (f'<g transform="translate({x:.1f} {-y:.1f}) scale({k:.3f})">'
            f'<circle r="10" fill="{BRAND}"/>'
            f'<rect x="-4.6" y="-5.6" width="9.2" height="9" rx="2" fill="none" stroke="{CREAM}" stroke-width="1.1"/>'
            f'<path d="M-4.6,-.8H4.6" stroke="{CREAM}" stroke-width="1"/>'
            f'<circle cx="-2.3" cy="1.5" r=".8" fill="{CREAM}"/><circle cx="2.3" cy="1.5" r=".8" fill="{CREAM}"/>'
            f'<path d="M-3,3.4L-4.6,5.8M3,3.4L4.6,5.8" stroke="{CREAM}" stroke-width="1"/></g>')


def access_map(wmm, hmm):
    """3駅までの徒歩ルート。"""
    lx, ly = lot_center()
    acc = stations_access()
    # 3ルートと現地が収まるように縮尺と中心を決める（ラベル分の余白を確保）
    xs = [x for a in acc.values() for x, _ in a["path"]] + [lx]
    ys = [y for a in acc.values() for _, y in a["path"]] + [ly]
    mpm = max((max(xs) - min(xs)) / (wmm * .70), (max(ys) - min(ys)) / (hmm * .74))
    c = Canvas(*extent((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2 + hmm * mpm * .02, wmm, hmm, mpm), wmm)
    out = base(c, buildings=False, min_class=0, scale_w=1.0, case_extra=4, rail_w=1.0)
    out.append(town_names(c, 7.2))
    st = station_points()
    pos = {"西小山": (-c.pt(34), c.pt(8)), "洗足": (c.pt(36), c.pt(2)), "武蔵小山": (-c.pt(40), -c.pt(6))}
    for n in ("洗足", "武蔵小山", "西小山"):
        a = acc[n]
        out.append(route_svg(c, a["path"], 2.0, arrow=True))
    for n in ("西小山", "洗足", "武蔵小山"):
        a = acc[n]
        x, y = st[n]
        out.append(station_icon(c, x, y, 7.5))
        dx, dy = pos[n]
        main = f"{n}駅"
        sub = f"徒歩{a['min']}分（約{int(round(a['m'], -1))}m）"
        out.append(text(c, x + dx, y + dy + c.pt(4.5), main, 9, BRAND, 800))
        out.append(text(c, x + dx, y + dy - c.pt(4.5), sub, 7.6, COL["ink"], 700))
    out.append(f'<path d="{d_of([lot_polygon()], True)}" fill="{BRAND}"/>')
    out.append(box_marker(c, lx, ly + 2, 7.0))
    out.append("</g>")
    out.append(scale_bar(c, 200, "200m", right=True))
    out.append(north(c, left=True))
    out.append("</svg>")
    return "\n".join(out), c
