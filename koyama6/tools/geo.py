"""地図データの読み込みと徒歩距離（道路距離）の計算.

データ: 国土地理院ベクトルタイル（optimal_bvmap-v1, z16）、OpenStreetMap（施設）。
距離は道路中心線ネットワーク上の最短経路。徒歩分数は表示規約どおり 80m=1分・端数切上げ。
"""
import glob
import heapq
import json
import math
import re
from pathlib import Path

import mapbox_vector_tile as mvt

LAT0, LON0 = 35.613232, 139.698776          # 小山六丁目19番（国土地理院 街区代表点）
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110940
TILT = math.radians(7.4)                    # 建物・敷地の傾き（真北に対し反時計回り）

# 区画（地番464-20）: 北側道路と東側道路の角。北東角を基準に 東側道路沿い10.08m・北側道路沿い4.76m。
LOT_NE = (38.6, 33.7)                       # 基準点からの m（東, 北）


def to_m(lon, lat):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def to_ll(x, y):
    return (LON0 + x / KX, LAT0 + y / KY)


def lot_polygon():
    s = (math.sin(TILT), -math.cos(TILT))   # 東側道路に沿って南へ
    w = (-math.cos(TILT), -math.sin(TILT))  # 北側道路に沿って西へ
    ne = LOT_NE
    se = (ne[0] + 10.08 * s[0], ne[1] + 10.08 * s[1])
    nw = (ne[0] + 4.76 * w[0], ne[1] + 4.76 * w[1])
    # 南西側は隣地境界（段差あり）を簡略化
    sw = (se[0] + 5.46 * w[0] * .95, se[1] + 5.46 * w[1] * .95)
    sw = (nw[0] + 10.08 * s[0], nw[1] + 10.08 * s[1])
    return [ne, se, sw, nw]


def tile2lonlat(z, x, y):
    n = 2 ** z
    lon = x / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lon, lat


def load_gsi(tiledir, prod="optimal_bvmap-v1", z=16):
    feats = []
    for f in sorted(glob.glob(f"{tiledir}/{prod}_{z}_*.pbf")):
        mt = re.search(r"_(\d+)_(\d+)_(\d+)\.pbf$", f)
        zz, tx, ty = map(int, mt.groups())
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
    if t == "LineString":
        return [c]
    if t == "MultiLineString":
        return c
    if t == "Polygon":
        return c
    if t == "MultiPolygon":
        return [r for p in c for r in p]
    return []


class Graph:
    def __init__(self, polylines, snap=1.0):
        self.nodes, self.adj, self.snap = {}, {}, snap
        self.segs = []
        for pl in polylines:
            prev = None
            for p in pl:
                k = self.key(p)
                if prev is not None and prev != k:
                    self.add(prev, k)
                prev = k
        # 近接ノード同士（タイル境界の継ぎ目）をつなぐ
        keys = list(self.nodes)
        grid = {}
        for k in keys:
            grid.setdefault((int(self.nodes[k][0] // 3), int(self.nodes[k][1] // 3)), []).append(k)
        for k in keys:
            x, y = self.nodes[k]
            gx, gy = int(x // 3), int(y // 3)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for k2 in grid.get((gx + dx, gy + dy), []):
                        if k2 != k and math.dist(self.nodes[k], self.nodes[k2]) < 1.5:
                            self.add(k, k2)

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
        best = None
        for a, b in self.segs:
            ax, ay = self.nodes[a]
            bx, by = self.nodes[b]
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy
            t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * vx + (p[1] - ay) * vy) / L2))
            q = (ax + t * vx, ay + t * vy)
            d = math.dist(p, q)
            if best is None or d < best[0]:
                best = (d, a, b, q, t)
        return best

    def route(self, p0, p1):
        """p0→p1 の最短道路距離と経路点列（m）。端点は最寄りの道路に垂線で接続。"""
        d0, a0, b0, q0, _ = self.nearest_on_edge(p0)
        d1, a1, b1, q1, _ = self.nearest_on_edge(p1)
        S, E = (-10**9, -1), (-10**9, -2)  # 仮の始点・終点（ノードのキーと比較できるタプル）
        extra = {S: [(a0, math.dist(q0, self.nodes[a0])), (b0, math.dist(q0, self.nodes[b0]))]}
        endmap = {a1: math.dist(q1, self.nodes[a1]), b1: math.dist(q1, self.nodes[b1])}
        dist, prev = {S: 0}, {}
        pq = [(0, S)]
        best_end = None
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e18):
                continue
            if u == E:
                break
            nbrs = extra[S] if u == S else self.adj.get(u, [])
            for v, w in nbrs:
                nd = d + w
                if nd < dist.get(v, 1e18):
                    dist[v], prev[v] = nd, u
                    heapq.heappush(pq, (nd, v))
            if u in endmap:
                nd = d + endmap[u]
                if nd < dist.get(E, 1e18):
                    dist[E], prev[E] = nd, u
                    heapq.heappush(pq, (nd, E))
        # 同一辺上
        path, u = [], E
        while u in prev:
            u = prev[u]
            if u not in (S, E):
                path.append(self.nodes[u])
        path = [q0] + path[::-1] + [q1]
        total = dist[E] + d0 + d1
        return total, [p0] + path + [p1]


def walk_min(meters):
    return math.ceil(meters / 80)


def load_osm(path):
    out = []
    for e in json.loads(Path(path).read_text())["elements"]:
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        if lat is None:
            if "geometry" in e:
                g = e["geometry"]
                lat = sum(p["lat"] for p in g) / len(g)
                lon = sum(p["lon"] for p in g) / len(g)
            else:
                continue
        x, y = to_m(lon, lat)
        out.append(dict(id=f'{e["type"]}/{e["id"]}', tags=e.get("tags", {}), x=x, y=y, geom=[to_m(p["lon"], p["lat"]) for p in e.get("geometry", [])]))
    return out
