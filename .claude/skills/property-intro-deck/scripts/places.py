"""駅・周辺施設・公園の位置と、区画からの道路距離.

property.json の書き方
  "stations": [{"name": "西小山", "line": "東急目黒線", "entrances": ["node/8079211843"]}, ...]
      entrances … 駅出入口（OSM id か [緯度, 経度]）。表示規約では終点は駅の出入口。
                  なければ駅ホーム（国土地理院の駅部分）中心で代用し、警告を出す。
  "facilities": [{"name": "サミットストア 西小山店", "cat": "shop", "osm": "way/200916809"},
                 {"name": "○○公園", "cat": "park", "lat": 35.61, "lon": 139.69}, ...]
      cat … park / edu / public / medical / shop
"""
import math
import sys
from functools import lru_cache

from common import config, lot_center, to_m, walk_min
from geo import gsi, lines_of, osm, route_from_lot

CATS = {  # 区分 → (色, 凡例)
    "park": ("#6f8f60", "公園"),
    "edu": ("#b48b4f", "教育"),
    "public": ("#6d7b88", "公共"),
    "medical": ("#a8605a", "医療"),
    "shop": ("#7f6a96", "買物"),
}


@lru_cache(None)
def osm_by_id():
    return {p["id"]: p for p in osm()}


def point_of(ref):
    """'node/123' / [lat, lon] / {"lat":..,"lon":..} / {"osm": ..} → (x, y) m。"""
    if isinstance(ref, dict):
        if "osm" in ref:
            return point_of(ref["osm"])
        if "lat" in ref:
            return to_m(float(ref["lon"]), float(ref["lat"]))
        if "x" in ref:
            return float(ref["x"]), float(ref["y"])
    if isinstance(ref, (list, tuple)) and len(ref) == 2:
        return to_m(float(ref[1]), float(ref[0]))
    if isinstance(ref, str):
        p = osm_by_id().get(ref)
        if p is None:
            raise SystemExit(f"OSM の {ref} が data/osm.json にありません（fetch.py を再実行するか、緯度経度で指定）")
        return p["x"], p["y"]
    raise SystemExit(f"位置の指定を読めません: {ref!r}")


@lru_cache(None)
def gsi_stations():
    """駅名 → 駅部分（ホーム）中心。国土地理院の駅注記に最も近い『駅部分』線を採用。"""
    F = gsi()
    names = {}
    for f in F:
        if f["layer"] == "Anno" and f["props"].get("vt_code") == 422 and f["type"] == "Point":
            names.setdefault(f["props"]["vt_text"].replace("駅", ""), f["coords"])
    plats = []
    for f in F:
        if f["layer"] == "RailCL" and f["props"].get("vt_sngldbl") == "駅部分":
            for ln in lines_of(f):
                plats.append((sum(p[0] for p in ln) / len(ln), sum(p[1] for p in ln) / len(ln)))
    out = {}
    for n, (x, y) in names.items():
        best = min(plats, key=lambda p: math.dist(p, (x, y)), default=None)
        out[n] = best if best and math.dist(best, (x, y)) < 260 else (x, y)
    return out


def _osm_entrances_near(name, xy, r=350):
    out = []
    for p in osm():
        t = p["tags"]
        if t.get("railway") in ("subway_entrance", "train_station_entrance") or (t.get("entrance") and t.get("railway")):
            if math.dist((p["x"], p["y"]), xy) < r:
                out.append(p)
    return out


@lru_cache(None)
def stations():
    """property.json の stations を順に、道路距離つきで返す。"""
    out = []
    gst = gsi_stations()
    for s in config().get("stations", []):
        name = s["name"]
        xy = point_of(s["point"]) if s.get("point") else gst.get(name)
        if xy is None:
            raise SystemExit(f"駅「{name}」の位置が地図データにありません。stations[].point に [緯度, 経度] を書いてください")
        ents = [point_of(e) for e in s.get("entrances", [])]
        approx = False
        if not ents:
            ents = [(p["x"], p["y"]) for p in _osm_entrances_near(name, xy)]
        if not ents:
            ents, approx = [xy], True
            print(f"注意: {name}駅の出入口が見つからないため、ホーム中心までの距離です。出入口の位置を entrances に入れてください",
                  file=sys.stderr)
        best = None
        for e in ents:
            m, path = route_from_lot(e)
            if best is None or m < best[0]:
                best = (m, path, e)
        out.append(dict(name=name, line=s.get("line", ""), x=xy[0], y=xy[1], m=best[0], min=walk_min(best[0]),
                        path=best[1], entrance=best[2], approx=approx))
    return out


def station(name):
    return next(s for s in stations() if s["name"] == name)


@lru_cache(None)
def facilities():
    out = []
    for f in config().get("facilities", []):
        x, y = point_of(f)
        m, path = route_from_lot((x, y))
        out.append(dict(name=f["name"], cat=f.get("cat", "public"), note=f.get("note", ""), x=x, y=y, m=m,
                        min=walk_min(m), path=path))
    out.sort(key=lambda f: f["m"])
    for i, f in enumerate(out, 1):
        f["no"] = i
    return out


def facility(name):
    f = next((f for f in facilities() if f["name"] == name), None) or next((f for f in facilities() if name in f["name"]), None)
    if f is None:
        raise SystemExit(f"facilities に「{name}」がありません")
    return f


@lru_cache(None)
def parks():
    """公園の区域（OSM）。"""
    return [p for p in osm() if p["tags"].get("leisure") == "park" and len(p["geom"]) > 2]


@lru_cache(None)
def point(name):
    """property.json の points[name]。candidates があれば区画から道路距離で最も近いものを採る（大きな公園の門など）。"""
    p = config().get("points", {}).get(name)
    if p is None:
        raise SystemExit(f"points に「{name}」がありません")
    best = None
    for c in p.get("candidates", [p]):
        x, y = point_of(c)
        m, path = route_from_lot((x, y))
        if best is None or m < best["m"]:
            best = dict(name=c.get("name", name), x=x, y=y, m=m, min=walk_min(m), path=path)
    return best


def resolve(spec):
    """地図・本文で使う地点指定 → dict(name, x, y, m, min, path)。
    "lot" / "station:西小山" / "fac:サミット" / "pt:林試の森公園" / {"name":..,"lat":..,"lon":..} / {"name":..,"osm":..}"""
    if spec == "lot":
        x, y = lot_center()
        return dict(name="現地", x=x, y=y, m=0, min=0, path=[])
    if isinstance(spec, str) and spec.startswith("station:"):
        s = station(spec[8:])
        return dict(s, x=s["x"], y=s["y"])
    if isinstance(spec, str) and spec.startswith("fac:"):
        return facility(spec[4:])
    if isinstance(spec, str) and spec.startswith("pt:"):
        return point(spec[3:])
    if isinstance(spec, dict):
        x, y = point_of(spec)
        m, path = route_from_lot((x, y))
        return dict(name=spec.get("name", ""), x=x, y=y, m=m, min=walk_min(m), path=path)
    raise SystemExit(f"地点の指定を読めません: {spec!r}")
