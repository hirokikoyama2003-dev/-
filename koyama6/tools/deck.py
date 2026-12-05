"""紹介資料（16:9 横・スライド形式）を HTML に組み、Chromium で PDF に出力する.

    python3 tools/deck.py          # out/koyama6-house-deck.pdf
    python3 tools/deck.py --html   # HTML だけ

物件名（英字）は NAME で差し替えられる。フォントは koyama6/.fonts/noto-sans-jp-static・jost-static（fontsource の静的ウェイト）。
"""
import html
import math
import subprocess
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

import deckmaps as dm
import maps
import plans
import siteplan

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
FONTS = ROOT / ".fonts"
NAME = dm.NAME                       # ("Koyama 6", "House")
FULLNAME = " ".join(NAME)
ISSUED = date(2026, 12, 5)
W, H = 338.67, 190.5                 # 13.333in × 7.5in

dm.use_mono()
acc = maps.stations_access()
fac = maps.facilities()
NK, SZ, MK = acc["西小山"], acc["洗足"], acc["武蔵小山"]
RIN = dm.rinshi_gate()


def m10(m):
    return f"{int(round(m, -1)):,}"


def fac_by_name(part):
    return next(f for f in fac if part in f["name"])


# ------------------------------------------------------------------ common parts

MARK = ('<svg class="mark" viewBox="0 0 60 60"><g fill="none" stroke="currentColor" stroke-width="1.1">'
        '<rect x="7" y="23" width="30" height="30"/><rect x="15" y="15" width="30" height="30"/><rect x="23" y="7" width="30" height="30"/>'
        '</g></svg>')


def logo():
    return f'<div class="logo">{NAME[0]}<br>{NAME[1]}</div>'


def foot(n, note="", dark=False):
    return (f'<div class="foot{" dark" if dark else ""}"><span class="pg">{n}</span>｜ {FULLNAME} 物件紹介資料'
            + (f'<span class="note">{note}</span>' if note else "") + "</div>")


def head(kicker, title, cls=""):
    return f'<div class="kick">{kicker}</div><h2 class="{cls}">{title}</h2>'


def esc(s):
    return html.escape(s, quote=False)


def p_(*paras):
    return "".join(f"<p>{x}</p>" for x in paras)


# ------------------------------------------------------------------ diagrams

def rail_diagram(w=158, h=112):
    """東急目黒線と直通先・山手線の位置関係（模式図。所要時間は載せない）。"""
    gold, gold2, gray, ink, sub, brand = "#9c8456", "#c4b085", "#b4ae9f", "#2e2e2e", "#6b6457", dm.BRAND
    pt = .3528
    o = [f'<svg viewBox="0 0 {w} {h}" width="{w}mm" height="{h}mm">']

    def t(x, y, s, size=7.4, col=ink, wt=700, anc="middle", rot=0):
        tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ""
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size * pt:.2f}" font-weight="{wt}" fill="{col}" '
                f'text-anchor="{anc}" dominant-baseline="central"{tr}>{s}</text>')
    cx, cy, r = 108, 50, 36

    def on(b):
        return cx + r * math.sin(math.radians(b)), cy - r * math.cos(math.radians(b))
    # 山手線
    o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{gray}" stroke-width="1.6"/>')
    o.append(t(cx + (r + 3) * math.sin(math.radians(128)), cy - (r + 3) * math.cos(math.radians(128)), "JR山手線", 7, sub, 600, "start"))
    hubs = {"池袋": 335, "新宿": 287, "渋谷": 252, "目黒": 222, "品川": 163, "東京": 92}
    P = {k: on(b) for k, b in hubs.items()}
    # 目黒線（目黒より西）
    my = P["目黒"][1]
    st = [("日吉", 12), ("大岡山", 31), ("洗足", 42), ("西小山", 53), ("武蔵小山", 64), ("不動前", 74)]
    o.append(f'<path d="M4 {my:.1f}H12" stroke="{gold}" stroke-width="1.8" stroke-dasharray="1.6 1"/>')
    o.append(f'<path d="M12 {my:.1f}H18M25 {my:.1f}H{P["目黒"][0]:.1f}" stroke="{gold}" stroke-width="1.8"/>')
    o.append(f'<path d="M18 {my:.1f}H25" stroke="{gold}" stroke-width="1.8" stroke-dasharray=".4 1" stroke-linecap="round"/>')
    o.append(f'<path d="M3 {my:.1f}l2.6 -1.8v3.6z" fill="{gold}"/>')
    # 大井町線
    o.append(f'<path d="M31 {my - 9:.1f}V{my + 9:.1f}" stroke="{gray}" stroke-width="1.2"/>')
    o.append(t(31, my + 12, "大井町線", 7, sub, 600))
    # 南北線・三田線（目黒から直通）
    sh = (98, 66)
    nb = [sh, (106, 50), (99, 37), (106, 24), (104, 4)]
    mt = [sh, (118, 71), (128, 56), (134, 42), (131, 4)]
    o.append(f'<path d="M{P["目黒"][0]:.1f} {my:.1f}L{sh[0]} {sh[1]}" stroke="{gold2}" stroke-width="1.5"/>')
    o.append(f'<path d="M{" L".join(f"{x} {y}" for x, y in nb)}" fill="none" stroke="{gold2}" stroke-width="1.3"/>')
    o.append(f'<path d="M{" L".join(f"{x} {y}" for x, y in mt)}" fill="none" stroke="{gold2}" stroke-width="1.3" stroke-dasharray="2.2 1"/>')
    o.append(f'<path d="M104 4l-1.8 2.8h3.6z" fill="{gold2}"/><path d="M131 4l-1.8 2.8h3.6z" fill="{gold2}"/>')
    for (x, y), n, dx, anc in (((106, 50), "溜池山王", 2.6, "start"), ((99, 37), "四ツ谷", -2.6, "end"), ((106, 24), "飯田橋", 2.6, "start"),
                               ((118, 71), "三田", 2.4, "start"), ((128, 56), "日比谷", 2.6, "start"), ((134, 42), "大手町", 2.6, "start"),
                               (sh, "白金高輪", -2.4, "end")):
        o.append(f'<circle cx="{x}" cy="{y}" r="1.25" fill="#fff" stroke="{gold}" stroke-width=".6"/>')
        o.append(t(x + dx, y, n, 7, ink, 600, anc))
    o.append(t(104, 1.4 + 6.5, "", 7))
    # 山手線の主要駅
    for k, (x, y) in P.items():
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.3" fill="{gold}"/>')
        dx = {"池袋": -3.4, "新宿": -3.6, "渋谷": -3.6, "目黒": 0, "品川": 3.4, "東京": 3.6}[k]
        dy = {"目黒": 5}.get(k, 0)
        anc = "end" if dx < 0 else ("start" if dx > 0 else "middle")
        o.append(t(x + dx, y + dy, k, 7.8, ink, 700, anc))
    # 目黒線の駅
    for n, x in st:
        if n == "西小山":
            o.append(f'<circle cx="{x}" cy="{my:.1f}" r="3" fill="{brand}" stroke="#fff" stroke-width=".6"/>')
            o.append(t(x, my - 6, n, 9, brand, 800))
        else:
            o.append(f'<circle cx="{x}" cy="{my:.1f}" r="1.4" fill="#fff" stroke="{gold}" stroke-width=".7"/>')
            o.append(t(x, my - 4.6, n, 7, ink, 600))
    o.append(t(4, my + 5, "新横浜方面", 7, sub, 600, "start"))
    o.append(t(53, my + 6.5, "東急目黒線", 7.4, gold, 800))
    o.append(t(107, 99.5, "南北線（実線）・三田線（破線）へ直通", 7, sub, 600))
    o.append("</svg>")
    return "".join(o)


STACK = [  # (階, 高さ, [(X0, X1, 名称, 色キー)])
    ("LOFT", 13, [(0, 3640, "ロフト 約3帖", "loft"), (3640, 5915, "", "roof"), (5915, 9100, "ロフト 約2.1帖", "loft")]),
    ("3F", 19, [(0, 3640, "主寝室 6.8帖", "room"), (3640, 5915, "階段・廊下\nトイレ・収納", "hall"), (5915, 9100, "洋室B 5.7帖", "room")]),
    ("2F", 19, [(-120, 910, "バルコニー", "out"), (910, 9100, "LDK 約14.9帖", "ldk")]),
    ("1F", 19, [(0, 2275, "車庫", "garage"), (2275, 3640, "浴室\n洗面", "wet"), (3640, 6825, "トイレ・ホール・玄関", "hall"), (6825, 9100, "洋室A 4.1帖", "room")]),
]


def stack_svg(w=150):
    """フロア構成の概念図（右＝北、左＝南。間取り図の横向きと同じ）。"""
    x0, x1 = 16, w - 2
    sx = (x1 - x0) / 9220
    top = 4
    hsum = sum(h for _, h, _ in STACK)
    hh = top + hsum + 9
    pt = .3528
    C = plans.C

    def t(x, y, s, size, col="#2e2e2e", wt=700, anc="middle"):
        lines = s.split("\n")
        out = ""
        for i, ln in enumerate(lines):
            yy = y + (i - (len(lines) - 1) / 2) * size * pt * 1.25
            out += (f'<text x="{x:.2f}" y="{yy:.2f}" font-size="{size * pt:.2f}" font-weight="{wt}" fill="{col}" '
                    f'text-anchor="{anc}" dominant-baseline="central">{ln}</text>')
        return out
    o = [f'<svg viewBox="0 0 {w} {hh}" width="{w}mm" height="{hh}mm">']
    y = top
    for fl, h, segs in STACK:
        o.append(t(x0 - 3, y + h / 2, fl, 9, "#2e2e2e", 400, "end"))
        for a, b, lab, key in segs:
            xa = x1 - (b + 120) * sx
            xb = x1 - (a + 120) * sx
            o.append(f'<rect x="{xa:.2f}" y="{y:.2f}" width="{xb - xa:.2f}" height="{h}" fill="{plans.C[key]}" stroke="#ffffff" stroke-width=".8"/>')
            if lab:
                o.append(t((xa + xb) / 2, y + h / 2, lab, 8, "#2e2e2e", 700))
        y += h
    o.append(f'<path d="M{x0} {top + hsum}H{x1}" stroke="#2e2e2e" stroke-width=".5"/>')
    o.append(t(x0, top + hsum + 4, "← 南", 7.4, "#6b6457", 700, "start"))
    o.append(t(x1, top + hsum + 4, "北（北側道路）→", 7.4, "#6b6457", 700, "end"))
    o.append("</svg>")
    return "".join(o)


@lru_cache(None)
def _texture_uri():
    """濃色ページのスレート調テクスチャ（JPEG）。SVGフィルタだとPDFが重くなるため画像で持つ。"""
    import base64
    import io

    import numpy as np
    from PIL import Image
    w, h = 2000, 1125
    rng = np.random.default_rng(7)
    acc, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(5):                                   # 横長のムラ（オクターブ合成）
        small = rng.random((3 * 2 ** o + 1, 4 * 2 ** o + 1))
        img = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w, h), Image.BICUBIC)
        acc += np.asarray(img, float) / 255 * amp
        tot += amp
        amp *= .55
    acc /= tot
    slate = np.clip((acc - .42) * 2.4, 0, 1)
    grain = rng.normal(0, 1, (h, w))
    rgb = np.array([0x1b, 0x1b, 0x1a], float)[None, None, :] + slate[..., None] * 9 + grain[..., None] * 1.8
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def cover_texture():
    return f'<img class="tex" src="{_texture_uri()}" alt="">'


# ------------------------------------------------------------------ slides

def s_cover():
    return f'''
<section class="slide dark cover">{cover_texture()}
  <div class="cv-frame">{MARK}<div class="cv-name">{NAME[0]}<br>{NAME[1]}</div>
    <div class="cv-addr-en">6-chome Koyama, Shinagawa</div><div class="cv-addr">品川区小山六丁目</div></div>
  <div class="cv-foot">未公開物件　｜　新築一戸建て　｜　物件紹介資料</div>
</section>'''


def s_summary(n):
    facts = [
        ("西小山駅まで", f'徒歩<b>{NK["min"]}</b>分', f'東急目黒線・約{m10(NK["m"])}m'),
        ("間取り", "<b>3LDK</b>", "＋ロフト2か所・ビルトイン車庫"),
        ("延床面積", "<b>87.93</b>㎡", "車庫 8.65㎡を含む（26.59坪）"),
        ("土地面積", "<b>45.30</b>㎡", "13.70坪"),
        ("立地", "<b>角地</b>", "北・東の二方向が公道"),
        ("完成予定", "<b>2027</b>年<b>1</b>月", "木造3階建て・準耐火建築物"),
    ]
    cells = "".join(f'<div class="kf"><div class="k">{k}</div><div class="v">{v}</div><div class="s">{s}</div></div>' for k, v, s in facts)
    return f'''
<section class="slide">
  <div class="half dark-panel">{MARK}
    <h2 class="light">エグゼクティブ<br>サマリー</h2>
    <div class="cols2 on-dark">{p_(
        f"東急目黒線「西小山」駅から徒歩{NK['min']}分。品川区小山六丁目の、北と東の二方向が公道に面した角地に建つ、木造3階建ての新築一戸建てです。",
        "2階は約14.9帖のLDK。四方に窓を設け、床暖房を2か所に備えています。北側にはバルコニーがあります。",
        "3階は勾配天井の主寝室（6.8帖）と洋室B（5.7帖）。それぞれの上部にロフト（約3帖・約2.1帖）を設けました。1階にはビルトイン車庫と浴室・洗面所、洋室A（4.1帖）があります。",
        "西小山駅の周辺には商店街やスーパーマーケットが集まります。東急目黒線は目黒駅まで乗換なしで、東京メトロ南北線・都営三田線、東急新横浜線方面へも直通運転を行っています。",
        "2027年1月完成予定。")}</div>
  </div>
  <div class="half right-white">{logo()}
    <div class="kick">Key Facts</div>
    <div class="kf-grid">{cells}</div>
    <div class="price-row"><span class="k">価格</span><span class="v">ASK</span><span class="s">価格はお問い合わせください</span></div>
  </div>
  {foot(n, dark=True)}
</section>'''


SPEC = [
    ("価格", "ASK（お問い合わせください）"),
    ("交通", f"東急目黒線「西小山」駅 徒歩{NK['min']}分（約{m10(NK['m'])}m）<br>"
             f"東急目黒線「洗足」駅 徒歩{SZ['min']}分（約{m10(SZ['m'])}m）<br>東急目黒線「武蔵小山」駅 徒歩{MK['min']}分（約{m10(MK['m'])}m）"),
    ("土地面積", "45.30㎡（13.70坪）"),
    ("延床面積", "87.93㎡（26.59坪）※車庫 8.65㎡を含む"),
    ("建築面積", "30.97㎡"),
    ("間取り", "3LDK＋ロフト2か所＋ビルトイン車庫"),
    ("構造", "木造3階建て（準耐火建築物）"),
    ("完成予定", "2027年1月"),
    ("建蔽率／容積率", "60%（角地等の緩和適用で80%）／200%"),
    ("用途地域", "第一種住居地域"),
    ("接道", "北側 公道 幅員6.462m・接面4.76m／東側 公道 接面10.08m"),
    ("法令上の制限", "準防火地域／新たな防火規制区域／第2種高度地区／日影規制（4h・2.5h・4m）／宅地造成等工事規制区域"),
]


def s_outline(n):
    rows = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in SPEC)
    return f'''
<section class="slide">
  <div class="left-col">{MARK}{head("Property Details", "物件概要")}
    <div class="addr">東京都品川区小山六丁目464番20（地番）</div>
    <table class="spec">{rows}</table>
  </div>
  <div class="bleed-right">{dm.zoom_map(W / 2, H)}</div>
  {foot(n, "地図：国土地理院ベクトルタイルを加工して作成")}
</section>'''


def location_slide(n, kicker, title, body, mapsvg, chips="", note="", extra_left=""):
    return f'''
<section class="slide">
  <div class="half beige-panel">{MARK}{head(kicker, title)}<div class="body">{body}</div>{extra_left}</div>
  <div class="half right-white">{logo()}<div class="map-card">{mapsvg}</div>{chips}</div>
  {foot(n, note)}
</section>'''


def chips(items):
    return '<div class="chips">' + "".join(f'<div class="chip"><div class="v">{v}</div><div class="k">{k}</div></div>' for v, k in items) + "</div>"


def s_nishikoyama(n):
    tk = fac_by_name("東急ストア")
    sm = fac_by_name("サミット")
    gy = fac_by_name("業務スーパー")
    lx, ly = dm.lot_center()

    def call(c):
        path = NK["path"]
        mid = min(path, key=lambda q: abs(q[1] - 165))
        bx, by = mid[0] + 150, mid[1] + 10
        return (f'<path d="M{bx - 50:.1f},{-by:.1f}L{mid[0]:.1f},{-mid[1]:.1f}" stroke="{dm.BRAND}" stroke-width="{c.pt(.6):.1f}"/>'
                + dm.chip(c, bx, by, f'西小山駅まで 徒歩{NK["min"]}分', f'道路距離 約{m10(NK["m"])}m', 8))
    svg, _ = dm.area_map(150, 128, lx + 10, ly + 125, 3.6, stations=("西小山",), station_offsets={"西小山": (-30, 18)},
                         fac_nos={tk["no"], sm["no"], gy["no"]}, callout=call, bar=(100, "100m"))
    body = p_(
        "東急目黒線の西小山駅は、品川区小山六丁目にある駅です。すぐ西側は目黒区原町。2006年に目黒線が地下化され、あわせて駅舎の建て替えと駅前広場の整備が行われました。",
        "駅の周辺、立会道路沿いには商店街が続き、飲食店や日用品の店が並びます。",
        f"本物件から西小山駅までは道路距離で約{m10(NK['m'])}m、徒歩{NK['min']}分。駅前の東急ストア フードステーション西小山店（徒歩{tk['min']}分）、"
        f"サミットストア 西小山店（徒歩{sm['min']}分）、業務スーパー 西小山店（徒歩{gy['min']}分）が、日々の買い物の拠点になります。")
    ch = chips([(f"徒歩{NK['min']}分", "西小山駅まで"), ("3駅", "目黒駅まで乗換なし"), ("2006年", "目黒線の地下化")])
    return location_slide(n, "Location Highlights", "西小山", body, svg, ch,
                          "地図：国土地理院ベクトルタイルを加工して作成。施設位置：© OpenStreetMap contributors")


SHOPS = ["ローソンストア100", "サミット", "業務スーパー", "東急ストア", "まいばすけっと"]


def s_shopping(n):
    shops = sorted((fac_by_name(k) for k in SHOPS), key=lambda f: f["m"])
    lx, ly = dm.lot_center()
    svg, _ = dm.area_map(150, 128, lx - 40, ly + 150, 4.2, route_station=None, stations=("西小山",),
                         station_offsets={"西小山": (-36, 4)}, fac_cats={"shop"}, bar=(100, "100m"))
    rows = "".join(f'<tr><td><span class="no" style="background:{maps.CAT["shop"][0]}">{f["no"]}</span></td><td>{esc(f["name"])}</td>'
                   f'<td class="r">徒歩{f["min"]}分</td><td class="r sub">約{m10(f["m"])}m</td></tr>' for f in shops)
    body = p_(
        f"徒歩{max(f['min'] for f in shops)}分圏に、スーパーマーケットとコンビニエンスストアが5店あります。",
        "サミットストア 西小山店は2026年3月に建て替えて開店。1階に惣菜やベーカリー、2階に生鮮食品や加工食品をそろえています。",
        f"ひと駅となりの武蔵小山駅（徒歩{MK['min']}分）には、全長約800mのアーケード商店街「武蔵小山商店街パルム」があります。")
    tbl = f'<table class="mini">{rows}</table>'
    return location_slide(n, "Location Highlights", "毎日の買い物", body, svg, "",
                          "店舗は2026年12月時点で実在を確認したもの。施設位置：© OpenStreetMap contributors。地図：国土地理院ベクトルタイルを加工して作成", tbl)


def s_parks(n):
    e = fac_by_name("江戸見坂公園")
    r = fac_by_name("西小山緑道")
    k = fac_by_name("西小山公園")
    lx, ly = dm.lot_center()

    def rin(c):
        return (dm.route_svg(c, RIN["path"], 2.0, arrow=True)
                + dm.label(c, 450, 1360, "林試の森公園", 8.4, "#4f6b42", 800)
                + dm.chip(c, RIN["x"] - 330, RIN["y"] - 120, f'{RIN["name"]}まで 徒歩{RIN["min"]}分', f'道路距離 約{m10(RIN["m"])}m', 7.6))
    svg, _ = dm.area_map(150, 128, lx + 120, ly + 690, 11.6, route_station=None, fac_cats={"park"}, stations=("西小山", "武蔵小山"),
                         station_offsets={"西小山": (-150, 40), "武蔵小山": (170, -30)}, extra=rin, bar=(200, "200m"), buildings=False)
    body = p_(
        f"すぐ近くに江戸見坂公園（徒歩{e['min']}分）と西小山緑道（徒歩{r['min']}分）。少し足をのばせば西小山公園（徒歩{k['min']}分）があります。",
        f"北へ向かうと、都立林試の森公園。旧林業試験場の跡地に1989年に開園した公園で、開園面積は約12.1ha、品川区と目黒区にまたがっています。"
        f"本物件から{RIN['name']}までは道路距離で約{m10(RIN['m'])}m、徒歩{RIN['min']}分です。")
    ch = chips([(f"徒歩{e['min']}分", "江戸見坂公園"), (f"徒歩{k['min']}分", "西小山公園"), (f"徒歩{RIN['min']}分", f"林試の森公園（{RIN['name']}）")])
    return location_slide(n, "Location Highlights", "緑と公園", body, svg, ch,
                          "林試の森公園の開園年・面積は東京都の資料による。公園位置：© OpenStreetMap contributors。地図：国土地理院ベクトルタイルを加工して作成")


def s_access(n):
    svg, _ = dm.access_map(114, 106)
    rows = "".join(f'<div class="walk"><span class="st">{k}駅</span><span class="mn">徒歩<b>{a["min"]}</b>分</span><span class="m">道路距離 約{m10(a["m"])}m</span></div>'
                   for k, a in (("西小山", NK), ("洗足", SZ), ("武蔵小山", MK)))
    return f'''
<section class="slide">
  <div class="left-col narrow">{MARK}{head("Access", "アクセス")}
    <div class="walks">{rows}</div>
    <div class="map-card small">{svg}</div>
  </div>
  <div class="taupe-right">{logo()}
    <div class="bar">東急目黒線の路線図</div>
    <div class="rail">{rail_diagram()}</div>
    <ul class="rail-notes">
      <li>西小山駅から目黒駅まで3駅、乗換なし。目黒駅でJR山手線に乗り換えられます。</li>
      <li>目黒線の列車は、目黒駅から東京メトロ南北線・都営三田線へ直通運転（行先は列車により異なります）。</li>
      <li>日吉駅から東急新横浜線へ直通運転（新横浜方面・一部列車）。大岡山駅で東急大井町線に乗り換えられます。</li>
    </ul>
  </div>
  {foot(n, "徒歩分数は道路距離80m＝1分換算（端数切上げ）。路線図は位置関係を示す模式図です。")}
</section>'''


def s_amenities(n):
    lx, ly = dm.lot_center()
    svg, c = dm.area_map(150, 150, lx + 80, ly + 5, 5.5, route_station="西小山", stations=("西小山",),
                         station_offsets={"西小山": (-60, 30)}, bar=(100, "100m"))
    items = []
    for f in fac:
        on = c.inside(f["x"], f["y"], -c.pt(4))
        items.append(f'<li><span class="no" style="background:{maps.CAT[f["cat"]][0]}">{f["no"]}</span><span class="nm">{esc(f["name"])}'
                     + ("" if on else '<small>（地図外）</small>') + f'</span><span class="mn">徒歩{f["min"]}分</span><span class="m">約{m10(f["m"])}m</span></li>')
    legend = "".join(f'<span><i style="background:{c_}"></i>{nm}</span>' for c_, nm in maps.CAT.values())
    return f'''
<section class="slide">
  <div class="left-col wide-left">{MARK}{head("Living", "周辺施設")}
    <div class="legend">{legend}</div>
    <ol class="fac">{"".join(items)}</ol>
  </div>
  <div class="map-right">{logo()}<div class="map-card">{svg}</div></div>
  {foot(n, "道路距離（80m＝1分換算）。施設情報は2026年12月時点。小・中学校の通学区域は品川区教育委員会にご確認ください。施設位置：© OpenStreetMap contributors")}
</section>'''


HIGHLIGHTS = [
    f"東急目黒線「西小山」駅 徒歩{NK['min']}分（約{m10(NK['m'])}m）",
    "北・東の二方向が公道に面した角地",
    "2階LDK 約14.9帖：四方に窓、床暖房2か所、北側にバルコニー",
    "3階の個室2室は勾配天井。上部にロフト2か所（約3帖・約2.1帖）",
    "1階にビルトイン車庫（8.65㎡）",
    "トイレは1階と3階の2か所",
    "準耐火建築物の木造3階建て",
]


def s_highlights(n):
    lis = "".join(f"<li>{esc(h)}</li>" for h in HIGHLIGHTS)
    return f'''
<section class="slide">
  <div class="half taupe-panel">{MARK}<h2 class="light">物件ハイライト</h2><ul class="checks">{lis}</ul></div>
  <div class="half right-white vcenter">{logo()}
    <div class="kick">Floors</div><div class="h3">フロア構成</div>
    <div class="stack">{stack_svg(150)}</div>
    <div class="cap">各階の配置を南から北へ並べた概念図です（縮尺任意）。間取り図と同じ向きです。</div>
  </div>
  {foot(n, dark=True).replace('class="foot dark"', 'class="foot dark on-taupe"')}
</section>'''


LAYOUT = {
    "1F": ("車庫・水まわり・洋室A", [
        "ビルトイン車庫 8.65㎡。東側道路から出入り",
        "浴室・洗面所・洗濯機置場を1階に配置",
        "洋室A 4.1帖（クローゼット付）",
        "玄関・ホール・トイレ",
    ]),
    "2F": ("LDKのフロア", [
        "LDK 約14.9帖。床暖房を2か所に設置",
        "北・東・南・西の四方に窓",
        "北側にバルコニー",
        "壁付けキッチン（3口コンロ）・冷蔵庫置場",
    ]),
    "3F": ("2つの個室", [
        "主寝室 6.8帖（勾配天井・クローゼット2か所）",
        "洋室B 5.7帖（勾配天井・クローゼット）",
        "トイレ・収納",
        "主寝室からはしごでロフトへ",
    ]),
    "LOFT": ("2か所のロフト", [
        "主寝室の上部にロフト 約3帖",
        "洋室Bの上部にロフト 約2.1帖",
        "ロフトは居室ではありません（収納等として利用）",
    ]),
}

PLAN_NOTE = ("計画図をもとに作成した参考図で、実際とは異なる場合があります（現況優先）。家具・家電は参考表示（付帯しません）。"
             "帖数は1帖＝1.62㎡以上で換算。CL＝クローゼット、PS＝パイプスペース。")


def s_layout(n, fl):
    sub, pts = LAYOUT[fl]
    plans.ORIENT = "road"
    svg = plans.floor_svg(fl, scale=1 / 42, label_pt=9.5, pad=(500, 1100, 900, 500))
    comp = f'<svg class="comp" viewBox="-80 -70 160 140" width="20mm" height="17.5mm">{plans.compass(0, 0, 40)}</svg>'
    plans.ORIENT = "north"
    lis = "".join(f"<li>{esc(p)}</li>" for p in pts)
    legend = "".join(f'<span><i style="background:{plans.C[k]}"></i>{nm}</span>' for k, nm in
                     (("ldk", "LDK"), ("room", "居室"), ("wet", "水まわり"), ("sto", "収納"), ("loft", "ロフト")))
    legend += '<span><i class="heat"></i>床暖房</span><span><i class="win"></i>窓</span>'
    return f'''
<section class="slide">
  <div class="lay-left">{MARK}<div class="kick">Layout</div><h2>{"ロフト" if fl == "LOFT" else fl}</h2><div class="lay-sub">{sub}</div>
    <ul class="pts">{lis}</ul><div class="legend col">{legend}</div></div>
  <div class="lay-plan">{logo()}{svg}{comp}</div>
  {foot(n, PLAN_NOTE)}
</section>'''


def s_site(n):
    items = [("土地面積", "45.30㎡（13.70坪）"), ("接道", "北側 公道 幅員6.462m・接面4.76m<br>東側 公道 接面10.08m"),
             ("用途地域", "第一種住居地域"), ("建蔽率／容積率", "60%（角地等の緩和適用で80%）／200%"),
             ("防火指定", "準防火地域・新たな防火規制区域"), ("高さの制限", "第2種高度地区・日影規制（4h/2.5h/4m）")]
    rows = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in items)
    return f'''
<section class="slide">
  <div class="left-col narrow">{MARK}{head("Site", "敷地")}
    <table class="spec compact">{rows}</table>
  </div>
  <div class="site-right">{logo()}{siteplan.site_svg(width_mm=200, pt=8.6, orient="road")}
    <div class="cap">配置図・敷地求積図をもとにした概略図です（縮尺任意）。間取り図と同じ向き（東側道路が下）です。</div></div>
  {foot(n)}
</section>'''


CONTACT = ["商号", "所在地", "TEL", "宅地建物取引業 免許番号", "所属団体", "取引態様", "担当"]


def s_contact(n):
    fields = "".join(f'<div class="cf"><span>{k}</span></div>' for k in CONTACT)
    return f'''
<section class="slide dark">{cover_texture()}
  <div class="end-wrap">
    <h2 class="light big">{FULLNAME} について、<br>詳しくご案内いたします。</h2>
    <div class="contact">{fields}</div>
  </div>
  <div class="disclaimer">情報作成日：{ISSUED.year}年{ISSUED.month}月{ISSUED.day}日。掲載内容は建築確認申請書・計画図面にもとづくもので、変更となる場合があります。
  徒歩分数は地図データ上の道路距離（80m＝1分換算・端数切上げ）から算出しており、現地の実測とは異なる場合があります。
  地図は国土地理院ベクトルタイルを加工して作成。施設・公園の位置は © OpenStreetMap contributors（ODbL）。物件名「{FULLNAME}」は本資料上の仮称です。</div>
  {foot(n, dark=True)}
</section>'''


# ------------------------------------------------------------------ css

CSS = r"""
@page { size: 338.67mm 190.5mm; margin: 0 }
* { box-sizing: border-box }
html, body { margin: 0; padding: 0 }
body { font-family: 'Noto Sans JP', sans-serif; color: #3a3a3a; font-size: 8.6pt; line-height: 1.75;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; font-feature-settings: "palt" 1 }
svg { display: block; font-family: 'Noto Sans JP', sans-serif }
.slide { width: 338.67mm; height: 190.5mm; position: relative; overflow: hidden; page-break-after: always; background: #fff }
.slide:last-child { page-break-after: auto }
.mark { position: absolute; left: -12mm; top: -16mm; width: 40mm; height: 40mm; color: #cfc5ad; opacity: .7 }
.logo { position: absolute; right: 9mm; top: 6mm; font-family: 'Jost', sans-serif; font-weight: 400; font-size: 10pt;
        line-height: 1.05; color: #b1a27c; text-align: center; letter-spacing: .02em }
.kick { font-size: 7.5pt; color: #2e2e2e; letter-spacing: .02em; margin-bottom: 1mm }
h2 { margin: 0 0 6mm; font-size: 25pt; font-weight: 300; letter-spacing: .04em; line-height: 1.3; color: #3a3a3a }
h2.light { color: #ece4cf }
.h3 { font-size: 15pt; font-weight: 300; margin-bottom: 4mm }
p { margin: 0 0 3.2mm }
.foot { position: absolute; left: 9mm; bottom: 5mm; font-size: 7pt; color: #8a8a85; display: flex; gap: 2mm; align-items: baseline; right: 9mm }
.foot .note { margin-left: auto; text-align: right; max-width: 210mm; line-height: 1.4 }
.foot.dark { color: #9b9480; background: none }
.foot.on-taupe { color: #e3dccb }
.cap { font-size: 7.2pt; color: #7a7466; margin-top: 2mm }

/* cover / dark */
.dark { background: #1b1b1a; color: #e6dcc3 }
.tex { position: absolute; inset: 0; width: 100%; height: 100% }
.cv-frame { position: absolute; left: 50%; top: 47%; transform: translate(-50%, -50%); width: 84mm; height: 84mm;
            border: .3mm solid #a8986c; border-radius: 4mm; display: flex; flex-direction: column; align-items: center; justify-content: center }
.cv-frame .mark { position: static; width: 15mm; height: 15mm; color: #c7b583; opacity: 1; margin-bottom: 4mm }
.cv-name { font-family: 'Jost', sans-serif; font-weight: 300; font-size: 33pt; line-height: 1.02; color: #d9cba4; text-align: center }
.cv-addr-en { font-family: 'Jost', sans-serif; font-size: 9pt; color: #d9cba4; margin-top: 6mm; letter-spacing: .04em }
.cv-addr { font-size: 7.5pt; color: #cbbd97; letter-spacing: .2em }
.cv-foot { position: absolute; bottom: 14mm; width: 100%; text-align: center; font-size: 8pt; letter-spacing: .25em; color: #a8986c }

/* halves */
.half { position: absolute; top: 0; bottom: 0; width: 50%; padding: 21mm 12mm 14mm 16mm }
.half:first-child { left: 0 }
.half + .half { right: 0 }
.dark-panel { background: #222221; color: #cdc5b1 }
.dark-panel .mark { color: #6d6650; opacity: .9 }
.taupe-panel .mark { color: #a69c86; opacity: .9 }
.beige-panel { background: #eceae2 }
.taupe-panel { background: #7f7563; color: #fff }
.right-white { background: #fff; padding: 22mm 14mm 14mm 12mm }
.vcenter { display: flex; flex-direction: column; justify-content: center }
.cols2 { column-count: 2; column-gap: 8mm; font-size: 8.4pt; line-height: 1.85 }
.on-dark { color: #c9c1ad }

/* key facts */
.kf-grid { display: grid; grid-template-columns: 1fr 1fr; border-top: .25mm solid #c9bd9c; margin-top: 3mm }
.kf { padding: 3.2mm 2mm 3.4mm 0; border-bottom: .25mm solid #e3ddcd }
.kf:nth-child(odd) { padding-right: 6mm; border-right: .25mm solid #e3ddcd }
.kf:nth-child(even) { padding-left: 6mm }
.kf .k { font-size: 7.5pt; color: #9c8456; letter-spacing: .12em; font-weight: 700 }
.kf .v { font-size: 11pt; color: #3a3a3a; line-height: 1.25; margin: .6mm 0 .4mm }
.kf .v b { font-family: 'Jost', sans-serif; font-weight: 300; font-size: 25pt; margin: 0 .6mm; color: #2e2e2e }
.kf .s { font-size: 7.5pt; color: #7a7466 }
.price-row { margin-top: 5mm; display: flex; align-items: baseline; gap: 5mm; background: #f3f0e8; padding: 3mm 6mm }
.price-row .k { font-size: 8pt; letter-spacing: .3em; font-weight: 700; color: #6b6457 }
.price-row .v { font-family: 'Jost', sans-serif; font-size: 26pt; font-weight: 300; color: #4a3f2e; letter-spacing: .06em }
.price-row .s { font-size: 7.6pt; color: #7a7466 }

/* outline */
.left-col { position: absolute; left: 0; top: 0; bottom: 0; width: 50%; padding: 21mm 12mm 14mm 16mm }
.left-col.narrow { width: 42% }
.left-col.wide-left { width: 50% }
.addr { font-size: 10.5pt; padding-bottom: 2mm; border-bottom: .3mm solid #9c8456; margin-bottom: 3mm }
table.spec { border-collapse: collapse; width: 100%; font-size: 8pt; line-height: 1.5 }
table.spec th { text-align: left; font-weight: 500; color: #3a3a3a; width: 32mm; padding: 1.15mm 3mm 1.15mm 0; vertical-align: top; white-space: nowrap }
table.spec td { padding: 1.15mm 0; color: #4a4a4a }
table.spec.compact th, table.spec.compact td { padding: 2mm 3mm 2mm 0; border-bottom: .2mm solid #e6e1d4 }
.bleed-right { position: absolute; right: 0; top: 0; width: 50%; height: 100% }

/* location */
.body { font-size: 8.8pt; line-height: 1.9; color: #45423b }
.map-card { position: relative }
.map-card svg { border: .2mm solid #dcdad2 }
.chips { display: flex; gap: 4mm; margin-top: 5mm }
.chip { flex: 1; border-top: .3mm solid #9c8456; padding-top: 1.5mm }
.chip .v { font-size: 14pt; font-weight: 300; color: #2e2e2e; line-height: 1.3 }
.chip .k { font-size: 7.4pt; color: #7a7466 }
table.mini { border-collapse: collapse; width: 100%; font-size: 8.2pt; margin-top: 2mm }
table.mini td { padding: 1.3mm 2mm 1.3mm 0; border-bottom: .2mm solid #d8d4c8 }
table.mini td.r { text-align: right; white-space: nowrap }
table.mini .sub { color: #7a7466; font-size: 7.4pt }
.no { display: inline-flex; width: 4.4mm; height: 4.4mm; border-radius: 50%; color: #fff; font-size: 7pt; font-weight: 800;
      align-items: center; justify-content: center; line-height: 1 }

/* access */
.walks { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; margin: -2mm 0 4mm }
.walk { display: flex; flex-direction: column; border-top: .3mm solid #9c8456; padding-top: 1.2mm; line-height: 1.3 }
.walk .st { font-weight: 700; font-size: 8.4pt }
.walk .mn { font-size: 9pt }
.walk .mn b { font-family: 'Jost', sans-serif; font-weight: 300; font-size: 19pt; margin: 0 .8mm }
.walk .m { color: #7a7466; font-size: 7.2pt }
.taupe-right { position: absolute; right: 0; top: 0; bottom: 0; width: 58%; background: #dcd7cb; padding: 22mm 12mm 14mm 12mm }
.taupe-right .bar { background: #ecE9e1; text-align: center; font-size: 11pt; font-weight: 500; padding: 2.4mm; margin: 0 -12mm 3mm }
.rail { display: flex; justify-content: center }
ul.rail-notes { margin: 2mm 0 0; padding-left: 4mm; font-size: 7.8pt; line-height: 1.6; color: #45423b }

/* amenities */
.legend { display: flex; gap: 4mm; font-size: 7.4pt; color: #5a5a55; margin-bottom: 2mm; flex-wrap: wrap }
.legend span { display: inline-flex; align-items: center; gap: 1.2mm }
.legend i { display: inline-block; width: 2.8mm; height: 2.8mm; border-radius: 50% }
.legend.col { flex-direction: column; gap: 1.2mm; margin-top: 6mm }
.legend.col i { border-radius: 0; width: 5mm; height: 3mm; border: .2mm solid #9a958a }
.legend.col i.heat { border: .35mm dashed #c9824f; background: rgba(201,130,79,.08) }
.legend.col i.win { border: 0; height: 1mm; background: #7fa3bd }
ol.fac { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: column;
         grid-template-rows: repeat(9, auto); column-gap: 6mm }
ol.fac li { display: flex; align-items: center; gap: 1.6mm; border-bottom: .2mm solid #e6e1d4; padding: .9mm 0; font-size: 7.6pt; line-height: 1.35 }
ol.fac .nm { flex: 1 }
ol.fac .nm small { color: #8a8a85; font-size: 7pt }
ol.fac .mn { font-weight: 700; white-space: nowrap }
ol.fac .m { color: #7a7466; white-space: nowrap; font-size: 7pt; width: 11mm; text-align: right }
.map-right { position: absolute; right: 0; top: 0; bottom: 0; width: 50%; padding: 22mm 14mm 14mm 6mm; display: flex; justify-content: center }

/* highlights */
ul.checks { list-style: none; margin: 4mm 0 0; padding: 0; font-size: 10.4pt; line-height: 1.6 }
ul.checks li { position: relative; padding: 0 0 4.4mm 6.5mm; border-bottom: .2mm solid rgba(255,255,255,.18); margin-bottom: 3.4mm }
ul.checks li::before { content: "✓"; position: absolute; left: 0; top: 0; color: #e3d3a8 }
.stack { margin-top: 3mm }

/* layout */
.lay-left { position: absolute; left: 0; top: 0; bottom: 0; width: 72mm; padding: 21mm 0 14mm 16mm }
.lay-left h2 { font-size: 30pt; margin-bottom: 1mm }
.lay-sub { font-size: 10pt; color: #6b6457; margin-bottom: 6mm }
ul.pts { list-style: none; margin: 0; padding: 0; font-size: 8.6pt; line-height: 1.55 }
ul.pts li { padding: 0 0 2.4mm 4mm; position: relative }
ul.pts li::before { content: ""; position: absolute; left: 0; top: 1.9mm; width: 1.4mm; height: 1.4mm; background: #9c8456; transform: rotate(45deg) }
.lay-plan { position: absolute; left: 72mm; right: 0; top: 0; bottom: 0; display: flex; align-items: center; justify-content: center; padding: 14mm 8mm 10mm 0 }
.lay-plan .comp { position: absolute; left: 2mm; top: 22mm }

/* site */
.site-right { position: absolute; right: 0; top: 0; bottom: 0; width: 60%; padding: 18mm 10mm 14mm 0; display: flex; flex-direction: column; align-items: center; justify-content: center }

/* contact */
.end-wrap { position: absolute; left: 22mm; top: 24mm; right: 22mm }
h2.big { font-size: 22pt; margin-bottom: 10mm }
.contact { display: grid; grid-template-columns: repeat(4, 1fr); column-gap: 8mm; row-gap: 5mm }
.cf { border-bottom: .25mm solid #6d6650; height: 12mm; display: flex; align-items: flex-start }
.cf span { font-size: 7.6pt; color: #b5a77f; letter-spacing: .08em }
.disclaimer { position: absolute; left: 22mm; right: 22mm; bottom: 13mm; font-size: 7pt; line-height: 1.6; color: #8c8573 }
"""


def document():
    slides = [s_cover(), s_summary(2), s_outline(3), s_nishikoyama(4), s_shopping(5), s_parks(6), s_access(7),
              s_amenities(8), s_highlights(9), s_layout(10, "1F"), s_layout(11, "2F"), s_layout(12, "3F"),
              s_layout(13, "LOFT"), s_site(14), s_contact(15)]
    # 静的ウェイトのフォントを使う（可変フォントだとPDFにType 3で埋め込まれ、重く印刷にも不向きなため）
    css = [FONTS / "noto-sans-jp-static" / f"{w}.css" for w in range(300, 900, 100)]
    css += [FONTS / "jost-static" / f"{w}.css" for w in (300, 400, 500)]
    links = "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in css)
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>{FULLNAME}｜物件紹介資料</title>{links}'
            f'<style>{CSS}</style></head><body>{"".join(slides)}</body></html>')


def main():
    OUT.mkdir(exist_ok=True)
    src = OUT / "koyama6-house-deck.html"
    src.write_text(document(), encoding="utf-8")
    if "--html" in sys.argv:
        print(src)
        return
    pdf = OUT / "koyama6-house-deck.pdf"
    subprocess.run(["node", str(Path(__file__).with_name("print.js")), str(src), str(pdf)], check=True)
    print(pdf)


if __name__ == "__main__":
    main()
