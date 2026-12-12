"""Overture Maps（OpenStreetMap 由来のオープンデータ）から、範囲内の地物だけを取り出す。

  python3 tools/overture.py           # 地図に使うデータを .cache/overture/ に保存する

公開 S3 の GeoParquet を HTTP の範囲指定で読み、各ファイルの行グループの bbox 統計で
範囲外を読み飛ばす（全体はダウンロードしない）。物件の住所は使わない（範囲は町より広い矩形）。
ライセンス：交通・基盤（道路・鉄道・水域・土地利用）は ODbL（© OpenStreetMap contributors）。
"""
import io
import json
import pickle
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
import requests

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "overture"
BUCKET = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com"
RELEASE = "2026-11-18.0"

# 地図の範囲（経度・緯度）。WIDE は大田区北西部〜五反田・蒲田・羽田、LOCAL は嶺町まわり
WIDE = (139.600, 35.460, 139.810, 35.675)
LOCAL = (139.658, 35.566, 139.703, 35.598)

S = requests.Session()


class RangeFile(io.RawIOBase):
    """HTTP の Range で読むファイル。pyarrow に渡す"""

    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def tell(self):
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        for _ in range(4):
            try:
                r = S.get(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"}, timeout=120)
                r.raise_for_status()
                break
            except requests.RequestException:
                continue
        else:
            raise IOError("range read failed")
        data = r.content
        b[:len(data)] = data
        self.pos += len(data)
        return len(data)


def list_files(theme, typ):
    prefix = f"release/{RELEASE}/theme={theme}/type={typ}/"
    t = S.get(f"{BUCKET}/?list-type=2&prefix={prefix}", timeout=60).text
    return [(k, int(s)) for k, s in re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", t)]


def _rowgroups(pf, bbox):
    """行グループの bbox 統計が範囲と重なるものだけ"""
    md = pf.metadata
    names = [md.schema.column(i).path for i in range(md.num_columns)]
    idx = {n: names.index(n) for n in ("bbox.xmin", "bbox.xmax", "bbox.ymin", "bbox.ymax")}
    x0, y0, x1, y1 = bbox
    keep = []
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        st = {k: rg.column(i).statistics for k, i in idx.items()}
        if any(s is None or not s.has_min_max for s in st.values()):
            keep.append(g)
            continue
        if st["bbox.xmin"].min > x1 or st["bbox.xmax"].max < x0 or st["bbox.ymin"].min > y1 or st["bbox.ymax"].max < y0:
            continue
        keep.append(g)
    return keep


def fetch(theme, typ, bbox, columns, where=None):
    """範囲内の行を dict のリストで返す（geometry は WKB bytes）"""
    files = list_files(theme, typ)

    def one(item):
        key, size = item
        f = RangeFile(f"{BUCKET}/{key}", size)
        pf = pq.ParquetFile(io.BufferedReader(f, buffer_size=1 << 16))
        groups = _rowgroups(pf, bbox)
        if not groups:
            return []
        tab = pf.read_row_groups(groups, columns=columns + ["bbox"])
        rows = []
        x0, y0, x1, y1 = bbox
        for r in tab.to_pylist():
            b = r["bbox"]
            if b["xmin"] > x1 or b["xmax"] < x0 or b["ymin"] > y1 or b["ymax"] < y0:
                continue
            if where and not where(r):
                continue
            rows.append(r)
        return rows

    out = []
    with ThreadPoolExecutor(8) as ex:
        for i, rows in enumerate(ex.map(one, files)):
            out += rows
    print(f"{theme}/{typ}: {len(out)} 件（{len(files)} ファイルを確認）", file=sys.stderr)
    return out


def cached(name, fn):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{name}.pkl"
    if p.exists():
        return pickle.loads(p.read_bytes())
    v = fn()
    p.write_bytes(pickle.dumps(v))
    return v


MAJOR = {"motorway", "trunk", "primary", "secondary"}


def load():
    """地図に使うデータ一式"""
    seg_cols = ["id", "geometry", "subtype", "class", "names", "subclass"]
    return {
        # 広域：主要道路・鉄道・水域
        "wide_roads": cached("wide_roads", lambda: fetch(
            "transportation", "segment", WIDE, seg_cols,
            lambda r: r["subtype"] == "rail" or r["class"] in MAJOR)),
        "wide_water": cached("wide_water", lambda: fetch(
            "base", "water", WIDE, ["id", "geometry", "subtype", "class", "names"])),
        # 町まわり：すべての道・鉄道、建物、土地利用、水域
        "local_roads": cached("local_roads", lambda: fetch("transportation", "segment", LOCAL, seg_cols)),
        "local_buildings": cached("local_buildings", lambda: fetch(
            "buildings", "building", LOCAL, ["id", "geometry", "subtype", "class", "names"])),
        "local_landuse": cached("local_landuse", lambda: fetch(
            "base", "land_use", LOCAL, ["id", "geometry", "subtype", "class", "names"])),
        "local_water": cached("local_water", lambda: fetch(
            "base", "water", LOCAL, ["id", "geometry", "subtype", "class", "names"])),
        "places": cached("places", lambda: fetch(
            "places", "place", WIDE, ["id", "geometry", "names", "categories", "basic_category"],
            lambda r: (r.get("names") or {}).get("primary") is not None)),
        "divisions": cached("divisions", lambda: fetch(
            "divisions", "division_area", WIDE, ["id", "geometry", "subtype", "class", "names", "country"])),
    }


if __name__ == "__main__":
    d = load()
    for k, v in d.items():
        print(k, len(v))
