"""作業フォルダ（property.json のある場所）と座標系の共通部分.

座標は property.json の site.origin（緯度・経度）を原点とする m（x=東, y=北）。
"""
import json
import math
import os
import sys
from functools import lru_cache
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
FONTS = Path(os.environ.get("PID_FONTS", Path.home() / ".cache" / "property-intro-deck" / "fonts"))


def workdir():
    """コマンドライン第1引数（なければカレント）を作業フォルダとして返す。"""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    return Path(args[0] if args else ".").resolve()


@lru_cache(None)
def config(work=None):
    work = Path(work or workdir())
    cfg = json.loads((work / "property.json").read_text(encoding="utf-8"))
    cfg["_work"] = str(work)
    return cfg


def work_path(*parts):
    return Path(config()["_work"]).joinpath(*parts)


def origin():
    o = config()["site"]["origin"]
    return float(o["lat"]), float(o["lon"])


def _k():
    lat0, _ = origin()
    return 111320 * math.cos(math.radians(lat0)), 110940


def to_m(lon, lat):
    lat0, lon0 = origin()
    kx, ky = _k()
    return ((lon - lon0) * kx, (lat - lat0) * ky)


def to_ll(x, y):
    lat0, lon0 = origin()
    kx, ky = _k()
    return (lon0 + x / kx, lat0 + y / ky)


@lru_cache(None)
def lot_polygon():
    """地図上の区画（m）。site.lot_m があればそれ、lot_latlon なら変換、なければ原点の10m四方。"""
    s = config()["site"]
    if s.get("lot_m"):
        return [tuple(p) for p in s["lot_m"]]
    if s.get("lot_latlon"):
        return [to_m(lon, lat) for lat, lon in s["lot_latlon"]]
    print("注意: site.lot_m がないため、原点の10m四方を仮の区画にしています", file=sys.stderr)
    return [(-5, 5), (5, 5), (5, -5), (-5, -5)]


def lot_center():
    lp = lot_polygon()
    return sum(p[0] for p in lp) / len(lp), sum(p[1] for p in lp) / len(lp)


def walk_min(meters):
    """不動産の表示に関する公正競争規約 施行規則：道路距離80m＝1分、1分未満の端数は切上げ。"""
    return math.ceil(meters / 80)


def m10(m):
    """約○m 表記用（10m単位に丸め）。"""
    return int(round(m, -1))
