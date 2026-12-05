"""地図データの読み込みと道路距離（徒歩距離）の計算.

データ: 国土地理院 最適化ベクトルタイル（optimal_bvmap-v1, z16）と OpenStreetMap。
距離は国土地理院の道路中心線（RdCL）上の最短経路。
起点は区画のうち目的地に最も近い点（表示規約 施行規則）。
"""
import glob
import heapq
import json
import math
import re
from functools import lru_cache
from pathlib import Path

import mapbox_vector_tile as mvt

from common import lot_polygon, to_m, walk_min, work_path


def tile2lonlat(z, x, y):
    n = 2 ** z
    lon = x / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lon, lat


def load_gsi(tiledir, prod="optimal_bvmap-v1", z=16):
    feats = []
    for f in sorted(glob.glob(f"{tiledir}/{prod}_{z}_*.pbf")):
        zz, tx, ty = map(int, re.search(r"_(\d+)_(\d+)_(\d+)\.pbf$", f).groups())
        d = mvt.decode(Path(f).read_bytes())
        for layer, v in d.items():
            ext = v.get("extent", 4096)

            def conv(c, tx=tx, ty=ty, ext=ext, zz=zz):
                lon, lat = tile2lonlat(zz, tx + c[0] / ext, ty + (1 - c[1] / ext))
                return to_m(lon, lat)

            def walk(g):
                if isinstance(g[0], (int, float)):
                    return conv(g)
                return [walk(c) for c in g]

            for ft in v["features"]:
                g = ft["geometry"]
                feats.append(dict(layer=layer, type=g["type"], coords=walk(g["coordinates"]), props=ft["properties"]))
    return feats


def lines_of(f):
    t, c = f["type"], f["coords"]
    if t in ("LineString",):
        return [c]
    if t in ("MultiLineString", "Polygon"):
        return c
    if t == "MultiPolygon":
        return [r for p in c for r in p]
    return []


def load_osm(path):
    """Overpass の JSON（out center geom）→ [{id, tags, x, y, geom}]。"""
    out = []
    p = Path(path)
    if not p.exists():
        return out
    for e in json.loads(p.read_text(encoding="utf-8"))["elements"]:
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        geom = e.get("geometry") or []
        if not geom and e.get("members"):  # マルチポリゴン（公園など）：最大の外周を使う
            outers = [m.get("geometry") or [] for m in e["members"] if m.get("role") in ("outer", "")]
            geom = max(outers, key=len, default=[])
        if lat is None and e.get("bounds"):
            b = e["bounds"]
            lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
        if lat is None and geom:
            lat = sum(q["lat"] for q in geom) / len(geom)
            lon = sum(q["lon"] for q in geom) / len(geom)
        if lat is None:
            continue
        x, y = to_m(lon, lat)
        out.append(dict(id=f'{e["type"]}/{e["id"]}', tags=e.get("tags", {}), x=x, y=y,
                        geom=[to_m(q["lon"], q["lat"]) for q in geom]))
    return out


class Graph:
    """道路中心線のグラフ。区画を起点にした多始点ダイクストラで、各地点までの道路距離を一度に求める。"""

    CELL = 40.0

    def __init__(self, polylines, snap=1.0):
        self.nodes, self.adj, self.snap, self.segs = {}, {}, snap, []
        for pl in polylines:
            prev = None
            for p in pl:
                k = self.key(p)
                if prev is not None and prev != k:
                    self.add(prev, k)
                prev = k
        # タイル境界の継ぎ目：1.5m 以内のノード同士をつなぐ
        grid = {}
        for k, (x, y) in self.nodes.items():
            grid.setdefault((int(x // 3), int(y // 3)), []).append(k)
        for k, (x, y) in list(self.nodes.items()):
            gx, gy = int(x // 3), int(y // 3)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for k2 in grid.get((gx + dx, gy + dy), []):
                        if k2 != k and math.dist(self.nodes[k], self.nodes[k2]) < 1.5:
                            self.add(k, k2)
        # 線分の格子索引
        self.sgrid = {}
        for i, (a, b) in enumerate(self.segs):
            (ax, ay), (bx, by) = self.nodes[a], self.nodes[b]
            for gx in range(int(min(ax, bx) // self.CELL), int(max(ax, bx) // self.CELL) + 1):
                for gy in range(int(min(ay, by) // self.CELL), int(max(ay, by) // self.CELL) + 1):
                    self.sgrid.setdefault((gx, gy), []).append(i)

    def key(self, p):
        k = (round(p[0] / self.snap), round(p[1] / self.snap))
        self.nodes.setdefault(k, (p[0], p[1]))
        return k

    def add(self, a, b):
        d = math.dist(self.nodes[a], self.nodes[b])
        self.adj.setdefault(a, []).append((b, d))
        self.adj.setdefault(b, []).append((a, d))
        self.segs.append((a, b))

    def nearest_on_edge(self, p):
        gx, gy = int(p[0] // self.CELL), int(p[1] // self.CELL)
        best = None
        for r in range(0, 30):
            cand = set()
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) == r:
                        cand.update(self.sgrid.get((gx + dx, gy + dy), ()))
            for i in cand:
                a, b = self.segs[i]
                ax, ay = self.nodes[a]
                bx, by = self.nodes[b]
                vx, vy = bx - ax, by - ay
                L2 = vx * vx + vy * vy
                t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * vx + (p[1] - ay) * vy) / L2))
                q = (ax + t * vx, ay + t * vy)
                d = math.dist(p, q)
                if best is None or d < best[0]:
                    best = (d, a, b, q)
            if best is not None and best[0] < r * self.CELL:
                break
        return best

    def tree(self, starts, limit=4000):
        """starts（起点候補）からの最短距離木。dist[node], prev[node]。"""
        dist, prev, pq = {}, {}, []
        for c in starts:
            d0, a, b, q = self.nearest_on_edge(c)
            for n in (a, b):
                d = d0 + math.dist(q, self.nodes[n])
                if d < dist.get(n, 1e18):
                    dist[n], prev[n] = d, ("start", c, q)
                    heapq.heappush(pq, (d, n))
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e18) or d > limit:
                continue
            for v, w in self.adj.get(u, []):
                if d + w < dist.get(v, 1e18):
                    dist[v], prev[v] = d + w, u
                    heapq.heappush(pq, (d + w, v))
        return dist, prev

    def to(self, tree, p):
        """距離木から地点 p までの道路距離(m)と経路点列（起点→p）。"""
        dist, prev = tree
        d1, a, b, q = self.nearest_on_edge(p)
        best = None
        for n in (a, b):
            if n in dist:
                d = dist[n] + math.dist(q, self.nodes[n])
                if best is None or d < best[0]:
                    best = (d, n)
        if best is None:
            return math.inf, [p]
        path, u = [q], best[1]
        while True:
            path.append(self.nodes[u])
            pu = prev[u]
            if isinstance(pu, tuple) and pu and pu[0] == "start":
                path += [pu[2], pu[1]]
                break
            u = pu
        return best[0] + d1, path[::-1] + [p]


@lru_cache(None)
def gsi():
    return load_gsi(work_path("data", "gsi"))


@lru_cache(None)
def osm():
    return load_osm(work_path("data", "osm.json"))


@lru_cache(None)
def graph():
    return Graph([l for f in gsi() if f["layer"] == "RdCL" for l in lines_of(f)])


@lru_cache(None)
def lot_tree():
    lp = lot_polygon()
    # 角に加えて辺の中点も起点候補（長い辺の途中が最寄りになる場合のため）
    starts = list(lp) + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(lp, lp[1:] + lp[:1])]
    return graph().tree(starts)


def route_from_lot(target):
    """区画のうち目的地に最も近い点から、道路距離で計算（表示規約 施行規則）。(m, 経路)"""
    return graph().to(lot_tree(), target)


def access_to(x, y):
    m, path = route_from_lot((x, y))
    return dict(m=m, min=walk_min(m), path=path)
