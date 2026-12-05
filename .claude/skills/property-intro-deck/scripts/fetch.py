"""地図データを作業フォルダの data/ に取得する.

  python fetch.py geocode "東京都品川区小山六丁目19"   # 住所 → 緯度経度（国土地理院 住所検索）
  python fetch.py <work> [--radius 1800]               # GSI ベクトルタイル + OSM 施設・駅・公園

取得元
- 国土地理院 最適化ベクトルタイル optimal_bvmap-v1（z16）：道路中心線・建物・鉄道・注記
- OpenStreetMap（Overpass API）：駅・駅出入口・学校・保育園・病院・スーパー・公園など
"""
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

GSI_TILE = "https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/16/{x}/{y}.pbf"
GSI_GEOCODE = "https://msearch.gsi.go.jp/address-search/AddressSearch?q="
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "property-intro-deck/1.0"}


def get(url, data=None, timeout=90):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def geocode(q):
    res = json.loads(get(GSI_GEOCODE + urllib.parse.quote(q)))
    for r in res[:5]:
        lon, lat = r["geometry"]["coordinates"]
        print(f'{r["properties"]["title"]}\tlat={lat:.6f}\tlon={lon:.6f}')
    if not res:
        print("見つかりませんでした。丁目・番（街区）までで検索してください。")


def lonlat2tile(lon, lat, z=16):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def tiles(lat, lon, radius):
    dlat = radius / 110940
    dlon = radius / (111320 * math.cos(math.radians(lat)))
    x0, y0 = lonlat2tile(lon - dlon, lat + dlat)
    x1, y1 = lonlat2tile(lon + dlon, lat - dlat)
    return [(x, y) for x in range(int(x0), int(x1) + 1) for y in range(int(y0), int(y1) + 1)]


QUERY = """[out:json][timeout:120];
(
  nwr["railway"~"^(station|halt|subway_entrance|train_station_entrance)$"](around:{rs},{lat},{lon});
  nwr["public_transport"="station"](around:{rs},{lat},{lon});
  nwr["shop"~"^(supermarket|convenience|department_store|mall|chemist|drugstore|bakery)$"](around:{r},{lat},{lon});
  nwr["amenity"~"^(school|kindergarten|childcare|hospital|clinic|post_office|library|townhall|police|community_centre|bank|pharmacy)$"](around:{r},{lat},{lon});
  nwr["leisure"~"^(park|playground|sports_centre)$"](around:{rp},{lat},{lon});
);
out geom;"""


def overpass(lat, lon, radius):
    q = QUERY.format(lat=lat, lon=lon, r=int(radius * .7), rs=int(radius * 1.1), rp=int(radius * 1.4))
    last = None
    for attempt in range(3):
        for url in OVERPASS:  # ミラーを順に試す。エラーページ（HTML）は失敗として扱う
            try:
                body = get(url, urllib.parse.urlencode({"data": q}).encode(), timeout=180)
                if "elements" in json.loads(body):
                    return body
                last = "elements がない応答"
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(2)
        time.sleep(5 * (attempt + 1))
    print(f"注意: Overpass（OpenStreetMap）から取得できませんでした: {last}\n"
          "  国土地理院の注記（学校・郵便局・病院など）だけで続けられます。店舗などは住所を geocode して"
          " facilities に lat/lon で書いてください。あとで fetch.py <work> --refresh で再取得できます。", file=sys.stderr)
    return b'{"elements": []}'



def main():
    if len(sys.argv) > 2 and sys.argv[1] == "geocode":
        geocode(sys.argv[2])
        return
    work = Path(sys.argv[1]).resolve()
    radius = float(sys.argv[sys.argv.index("--radius") + 1]) if "--radius" in sys.argv else 1800
    cfg = json.loads((work / "property.json").read_text(encoding="utf-8"))
    lat, lon = float(cfg["site"]["origin"]["lat"]), float(cfg["site"]["origin"]["lon"])
    gdir = work / "data" / "gsi"
    gdir.mkdir(parents=True, exist_ok=True)
    tl = tiles(lat, lon, radius)
    got = 0
    for x, y in tl:
        f = gdir / f"optimal_bvmap-v1_16_{x}_{y}.pbf"
        if f.exists() and f.stat().st_size:
            continue
        for attempt in range(4):
            try:
                f.write_bytes(get(GSI_TILE.format(x=x, y=y)))
                got += 1
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 3:
                    print(f"タイル {x},{y} を取得できません: {e}", file=sys.stderr)
                time.sleep(2 ** attempt)
    print(f"GSI タイル {len(tl)} 枚（新規 {got}）→ {gdir}")
    osm = work / "data" / "osm.json"
    if not osm.exists() or osm.stat().st_size < 100 or "--refresh" in sys.argv:
        osm.write_bytes(overpass(lat, lon, radius))
    n = len(json.loads(osm.read_text(encoding="utf-8"))["elements"])
    print(f"OSM 要素 {n} 件 → {osm}")


if __name__ == "__main__":
    main()
