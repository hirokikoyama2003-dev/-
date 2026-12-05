"""区画から駅・周辺施設の候補までの道路距離を一覧にする（property.json に載せる施設を選ぶため）.

  python access.py <work> [--max 1200]

出力: <work>/candidates.json と標準出力の一覧（近い順）。
候補は OSM（data/osm.json）と国土地理院の注記（学校・郵便局・警察・病院・公園など）。
店舗名・営業状況は OSM が古いことがあるので、載せる前に Web で実在を確認すること。
"""
import json
import math
import sys

from common import lot_center, m10, walk_min, work_path
from geo import gsi, osm, route_from_lot
from places import gsi_stations

OSM_CAT = [
    ("shop", lambda t: t.get("shop") in ("supermarket", "convenience", "department_store", "mall", "chemist", "drugstore", "bakery")),
    ("edu", lambda t: t.get("amenity") in ("school", "kindergarten", "childcare")),
    ("medical", lambda t: t.get("amenity") in ("hospital", "clinic", "pharmacy")),
    ("public", lambda t: t.get("amenity") in ("post_office", "library", "townhall", "police", "community_centre", "bank")),
    ("park", lambda t: t.get("leisure") in ("park", "playground", "sports_centre")),
]
GSI_CAT = {885: "edu", 631: "edu", 887: "public", 883: "public", 884: "public", 880: "public", 673: "public",
           886: "medical", 870: "park", 890: "public"}


def main():
    limit = float(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 1200
    lx, ly = lot_center()
    rows, seen = [], set()
    for p in osm():
        t = p["tags"]
        name = t.get("name")
        if not name:
            continue
        cat = next((c for c, f in OSM_CAT if f(t)), None)
        if cat is None or math.dist((p["x"], p["y"]), (lx, ly)) > limit:
            continue
        rows.append(dict(src="osm", id=p["id"], name=name, cat=cat, x=p["x"], y=p["y"],
                         kind=t.get("shop") or t.get("amenity") or t.get("leisure")))
        seen.add(name)
    for f in gsi():
        if f["layer"] == "Anno" and f["type"] == "Point" and f["props"].get("vt_code") in GSI_CAT:
            x, y = f["coords"]
            name = f["props"].get("vt_text", "")
            if name and name not in seen and math.dist((x, y), (lx, ly)) <= limit:
                rows.append(dict(src="gsi", id=None, name=name, cat=GSI_CAT[f["props"]["vt_code"]], x=x, y=y, kind="注記"))
                seen.add(name)
    for r in rows:
        r["m"], _ = route_from_lot((r["x"], r["y"]))
        r["min"] = walk_min(r["m"])
    rows = [r for r in rows if r["m"] <= limit * 1.3]
    rows.sort(key=lambda r: r["m"])

    # 駅：出入口（OSM）があれば最も近い出入口、なければホーム中心
    st = []
    ents = [p for p in osm() if p["tags"].get("railway") in ("subway_entrance", "train_station_entrance")]
    for name, (x, y) in gsi_stations().items():
        near = [e for e in ents if math.dist((e["x"], e["y"]), (x, y)) < 350]
        best = None
        for e in near or [dict(id=None, x=x, y=y)]:
            m, _ = route_from_lot((e["x"], e["y"]))
            if best is None or m < best[0]:
                best = (m, e["id"])
        if best[0] <= 2400:
            st.append(dict(name=name, m=best[0], min=walk_min(best[0]), entrance=best[1], approx=not near))
    st.sort(key=lambda s: s["m"])

    out = dict(stations=st, facilities=[{k: v for k, v in r.items() if k not in ("x", "y")} | {
        "latlon": None} for r in rows])
    from common import to_ll
    for r, o in zip(rows, out["facilities"]):
        lon, lat = to_ll(r["x"], r["y"])
        o["latlon"] = [round(lat, 6), round(lon, 6)]
    work_path("candidates.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print("== 駅（近い順）==")
    for s in st:
        via = f"出入口 {s['entrance']}" if s["entrance"] else "ホーム中心（出入口未取得・要確認）"
        print(f"{s['name']}\t徒歩{s['min']}分\t約{m10(s['m'])}m\t{via}")
    print("\n== 周辺施設の候補（近い順）==  区分 / 名前 / 徒歩 / 距離 / 出典")
    for r in rows:
        ref = r["id"] or "国土地理院注記"
        print(f"{r['cat']}\t{r['name']}\t徒歩{r['min']}分\t約{m10(r['m'])}m\t{ref}\t({r['kind']})")
    print(f"\n→ {work_path('candidates.json')}")


if __name__ == "__main__":
    main()
