"""物件紹介資料（16:9 横・スライド）を property.json から HTML に組み、Chromium で PDF にする.

  python deck.py <work>            # <work>/out/<slug>-deck.pdf
  python deck.py <work> --html     # HTML だけ（確認・修正用）

ページ構成（type: house）：表紙 / サマリー / 物件概要 / エリア紹介（area_pages の数）/ アクセス /
周辺施設 / ハイライト / 間取り（plan.floors の数）/ 敷地 / お問い合わせ
（type: land）：間取りページなし。ハイライトの右側に配置図、敷地ページに法令上の制限。
本文中の {st:西小山.min} / {st:西小山.m} / {fac:サミット.min} / {pt:林試の森公園.name} などは計算値に置き換わる。
"""
import html
import re
import subprocess
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

import diagrams
import maps
import plans
import siteplan
from common import FONTS, SCRIPTS, config, m10, work_path
from geo import osm
from places import CATS, facilities, facility, resolve, station, stations

W, H = 338.67, 190.5          # 13.333in × 7.5in（PowerPoint の 16:9 と同じ）
CFG = None


def cfg():
    global CFG
    if CFG is None:
        CFG = config()
    return CFG


def esc(s):
    return html.escape(str(s), quote=False)


def name():
    n = cfg().get("name_en", ["Property", ""])
    return [x for x in (n if isinstance(n, list) else [n]) if x]


def fullname():
    return " ".join(name())


# ------------------------------------------------------------------ 文中の計算値

_PH = re.compile(r"\{(st|fac|pt):([^.{}]+)\.(min|m|name)\}")


def fmt(s):
    """{st:西小山.min} → 5、{st:西小山.m} → 360（10m 単位・カンマ付き）など。"""
    def rep(mo):
        kind, key, attr = mo.groups()
        r = resolve(f"{'station' if kind == 'st' else kind}:{key}")
        if attr == "min":
            return str(r["min"])
        if attr == "m":
            return f"{m10(r['m']):,}"
        return r["name"]
    return _PH.sub(rep, str(s))


def para(items):
    return "".join(f"<p>{fmt(x)}</p>" for x in items)


# ------------------------------------------------------------------ 共通パーツ

MARK = ('<svg class="mark" viewBox="0 0 60 60"><g fill="none" stroke="currentColor" stroke-width="1.1">'
        '<rect x="7" y="23" width="30" height="30"/><rect x="15" y="15" width="30" height="30"/><rect x="23" y="7" width="30" height="30"/>'
        '</g></svg>')

MAP_NOTE = "地図：国土地理院ベクトルタイルを加工して作成"


@lru_cache(None)
def osm_used():
    """data/osm.json に要素があれば OSM（公園の面・駅出入口・施設位置）を使っている。"""
    return bool(osm())


def map_note(sep="。"):
    """地図ページの出典。OSM を使ったときだけ OSM を入れる。"""
    return MAP_NOTE + (f"{sep}施設位置：© OpenStreetMap contributors" if osm_used() else "")


def warn(msg):
    print(f"注意: {msg}", file=sys.stderr)


def logo():
    return f'<div class="logo">{"<br>".join(esc(x) for x in name())}</div>'


def foot(n, note="", dark=False, cls=""):
    c = "foot" + (" dark" if dark else "") + (f" {cls}" if cls else "")
    return (f'<div class="{c}"><span class="pg">{n}</span>｜ {esc(fullname())} 物件紹介資料'
            + (f'<span class="note">{fmt(note)}</span>' if note else "") + "</div>")


def head(kicker, title):
    return f'<div class="kick">{esc(kicker)}</div><h2>{esc(title)}</h2>'


def chips(items):
    if not items:
        return ""
    return '<div class="chips">' + "".join(f'<div class="chip"><div class="v">{fmt(v)}</div><div class="k">{fmt(k)}</div></div>'
                                           for v, k in items) + "</div>"


@lru_cache(None)
def _texture_uri():
    """濃色ページのスレート調テクスチャ（JPEG）。SVG フィルタだと PDF が重くなるため画像で持つ。"""
    import base64
    import io

    import numpy as np
    from PIL import Image
    w, h = 2000, 1125
    rng = np.random.default_rng(7)
    acc, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(5):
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


def texture():
    return f'<img class="tex" src="{_texture_uri()}" alt="">'


# ------------------------------------------------------------------ スライド

def cover_bg():
    """表紙・裏表紙の背景。cover_image（外観パース・写真）があれば暗く沈めて使う。"""
    img = cfg().get("cover_image")
    if img:
        import base64
        import mimetypes
        p = work_path(img)
        uri = f"data:{mimetypes.guess_type(p.name)[0] or 'image/jpeg'};base64," + base64.b64encode(p.read_bytes()).decode()
        return f'<img class="tex photo" src="{uri}" alt=""><div class="shade"></div>'
    return texture()


def s_cover(n):
    c = cfg()
    tags = "　｜　".join(esc(t) for t in c.get("cover_tags", ["物件紹介資料"]))
    return f'''
<section class="slide dark cover">{cover_bg()}
  <div class="cv-frame">{MARK}<div class="cv-name">{"<br>".join(esc(x) for x in name())}</div>
    <div class="cv-addr-en">{esc(c.get("address_en", ""))}</div><div class="cv-addr">{esc(c.get("address_short", ""))}</div></div>
  <div class="cv-foot">{tags}</div>
</section>'''


def s_summary(n):
    c = cfg()
    sm = c.get("summary", {})
    cells = "".join(f'<div class="kf"><div class="k">{fmt(k)}</div><div class="v">{fmt(v)}</div><div class="s">{fmt(s)}</div></div>'
                    for k, v, s in c.get("key_facts", []))
    pr = c.get("price", {"value": "ASK", "note": "価格はお問い合わせください"})
    title = esc(sm.get("title", "エグゼクティブ\nサマリー")).replace("\n", "<br>")
    return f'''
<section class="slide">
  <div class="half dark-panel">{MARK}
    <h2 class="light">{title}</h2>
    <div class="cols2 on-dark">{para(sm.get("body", []))}</div>
  </div>
  <div class="half right-white">{logo()}
    <div class="kick">Key Facts</div>
    <div class="kf-grid">{cells}</div>
    <div class="price-row"><span class="k">価格</span><span class="v">{esc(pr.get("value", ""))}</span><span class="s">{esc(pr.get("note", ""))}</span></div>
  </div>
  {foot(n, dark=True)}
</section>'''


def access_lines():
    out = []
    for s in stations()[:3]:
        line = f"{s['line']}「{s['name']}」駅" if s["line"] else f"「{s['name']}」駅"
        out.append(f"{line} 徒歩{s['min']}分（約{m10(s['m']):,}m）")
    return "<br>".join(out)


def spec_rows(rows):
    out = ""
    for k, v in rows:
        v = access_lines() if v == "auto:access" else fmt(v)
        out += f"<tr><th>{esc(k)}</th><td>{v}</td></tr>"
    return out


def s_outline(n):
    c = cfg()
    return f'''
<section class="slide">
  <div class="left-col">{MARK}{head("Property Details", "物件概要")}
    <div class="addr">{esc(c.get("address", ""))}</div>
    <table class="spec">{spec_rows(c.get("spec", []))}</table>
  </div>
  <div class="bleed-right">{maps.zoom_map(W / 2, H, spec=c.get("outline_map"))}</div>
  {foot(n, map_note())}
</section>'''


def fac_table(names, c=None):
    """施設の小さな表。c（その地図の Canvas）を渡すと、地図に入っていない施設に（地図外）を付ける。"""
    rows = ""
    fs = sorted((facility(k) for k in names), key=lambda f: f["m"])
    for f in fs:
        off = c is not None and not c.inside(f["x"], f["y"], -c.pt(4))
        rows += (f'<tr><td><span class="no" style="background:{CATS[f["cat"]][0]}">{f["no"]}</span></td><td>{esc(f["name"])}'
                 + ('<small>（地図外）</small>' if off else "")
                 + f'</td><td class="r">徒歩{f["min"]}分</td><td class="r sub">約{m10(f["m"]):,}m</td></tr>')
    return f'<table class="mini">{rows}</table>'


def s_area(n, page):
    svg, c = maps.area_map(150, 128, page.get("map", {}))
    extra = fac_table(page["table"], c) if page.get("table") else ""
    if page.get("map", {}).get("facilities") and not page.get("table"):
        warn(f"エリアページ「{page['title']}」の地図に番号マーカーがありますが、一覧（table）がありません。"
             "table に入れるか、map.facilities を外してください")
    note = page.get("note", map_note())
    return f'''
<section class="slide">
  <div class="half beige-panel">{MARK}{head(page.get("kicker", "Location Highlights"), page["title"])}<div class="body">{para(page.get("body", []))}</div>{extra}</div>
  <div class="half right-white">{logo()}<div class="map-card">{svg}</div>{chips(page.get("chips"))}</div>
  {foot(n, note)}
</section>'''


def s_access(n):
    a = cfg().get("access", {})
    names = a.get("stations")
    svg, _ = maps.access_map(114, 106, names, a.get("map"))
    st = [s for s in stations() if names is None or s["name"] in names][:3]
    for s in st:
        if s.get("approx"):
            warn(f"{s['name']}駅の徒歩分数はホーム中心までの暫定値です。出入口の位置を stations[].entrances に入れてください")
    rows = "".join(f'<div class="walk"><span class="st">{esc(s["name"])}駅</span><span class="mn">徒歩<b>{s["min"]}</b>分</span>'
                   f'<span class="m">道路距離 約{m10(s["m"]):,}m</span></div>' for s in st)
    notes = "".join(f"<li>{fmt(x)}</li>" for x in a.get("notes", []))
    rail = diagrams.rail_svg() if cfg().get("rail") else ""
    right = (f'<div class="bar">{esc(a.get("bar", "路線図"))}</div><div class="rail">{rail}</div>' if rail else "")
    return f'''
<section class="slide">
  <div class="left-col narrow">{MARK}{head("Access", "アクセス")}
    <div class="walks n{len(st)}">{rows}</div>
    <div class="map-card small">{svg}</div>
  </div>
  <div class="taupe-right">{logo()}{right}
    <ul class="rail-notes">{notes}</ul>
  </div>
  {foot(n, a.get("note", "徒歩分数は道路距離80m＝1分換算（端数切上げ）。路線図は位置関係を示す模式図です。" + map_note()))}
</section>'''


def s_amenities(n):
    am = cfg().get("amenities", {})
    svg, c = maps.facilities_map(150, 150, am.get("max_m"))
    fs = facilities()
    rows = max(9, (len(fs) + 1) // 2)
    items = []
    for f in fs:
        on = c.inside(f["x"], f["y"], -c.pt(4))
        items.append(f'<li><span class="no" style="background:{CATS[f["cat"]][0]}">{f["no"]}</span><span class="nm">{esc(f["name"])}'
                     + ("" if on else '<small>（地図外）</small>') + f'</span><span class="mn">徒歩{f["min"]}分</span><span class="m">約{m10(f["m"]):,}m</span></li>')
    used = {f["cat"] for f in fs}
    legend = "".join(f'<span><i style="background:{c_}"></i>{nm}</span>' for k, (c_, nm) in CATS.items() if k in used)
    note = am.get("note", f"道路距離（80m＝1分換算）。{map_note()}")
    return f'''
<section class="slide">
  <div class="left-col">{MARK}{head("Living", "周辺施設")}
    <div class="legend">{legend}</div>
    <ol class="fac" style="grid-template-rows: repeat({rows}, auto)">{"".join(items)}</ol>
  </div>
  <div class="map-right">{logo()}<div class="map-card">{svg}</div></div>
  {foot(n, note)}
</section>'''


def s_highlights(n):
    c = cfg()
    lis = "".join(f"<li>{fmt(h)}</li>" for h in c.get("highlights", []))
    if c.get("type", "house") == "land" or not c.get("stack"):
        right = (f'<div class="kick">Site</div><div class="h3">敷地</div>{siteplan.site_svg(150, 8)}'
                 f'<div class="cap">{esc(c.get("site_page", {}).get("cap", "概略図です（縮尺任意）。"))}</div>')
    else:
        right = (f'<div class="kick">Floors</div><div class="h3">フロア構成</div><div class="stack">{diagrams.stack_svg(150)}</div>'
                 f'<div class="cap">{esc(c["stack"].get("cap", "各階の配置を並べた概念図です（縮尺任意）。間取り図と同じ向きです。"))}</div>')
    return f'''
<section class="slide">
  <div class="half taupe-panel">{MARK}<h2 class="light">物件ハイライト</h2><ul class="checks">{lis}</ul></div>
  <div class="half right-white vcenter">{logo()}{right}</div>
  {foot(n, dark=True, cls="on-taupe")}
</section>'''


PLAN_NOTE = ("計画図をもとに作成した参考図で、実際とは異なる場合があります（現況優先）。家具・家電は参考表示（付帯しません）。"
             "帖数は1帖＝1.62㎡以上で換算。")


def s_layout(n, f, fl):
    pc = cfg().get("plan", {})
    svg = plans.floor_svg(fl, fit=(255, 160), label_pt=pc.get("label_pt", 9.5), pad=tuple(pc.get("pad", (500, 1100, 900, 500))))
    lis = "".join(f"<li>{fmt(p)}</li>" for p in f.get("points", []))
    keys, heat, win = plans.legend_keys()
    legend = "".join(f'<span><i style="background:{plans.C[k]}"></i>{nm}</span>' for k, nm in keys)
    legend += ('<span><i class="heat"></i>床暖房</span>' if heat else "") + ('<span><i class="win"></i>窓</span>' if win else "")
    title = f.get("title") or ("ロフト" if f["name"].upper() == "LOFT" else f["name"])
    return f'''
<section class="slide">
  <div class="lay-left">{MARK}<div class="kick">Layout</div><h2>{esc(title)}</h2><div class="lay-sub">{esc(f.get("sub", ""))}</div>
    <ul class="pts">{lis}</ul><div class="legend col">{legend}</div></div>
  <div class="lay-plan">{logo()}{svg}{plans.compass_svg()}</div>
  {foot(n, pc.get("note", PLAN_NOTE))}
</section>'''


def s_site(n):
    sp = cfg().get("site_page", {})
    rows = spec_rows(sp.get("items", []))
    land = cfg().get("type", "house") == "land"
    return f'''
<section class="slide">
  <div class="left-col narrow">{MARK}{head("Site", sp.get("title", "敷地"))}
    <table class="spec compact">{rows}</table>
  </div>
  <div class="site-right">{logo()}{siteplan.site_svg(width_mm=sp.get("width_mm", 205 if land else 200), pt=8.6)}
    <div class="cap">{esc(sp.get("cap", "配置図・敷地求積図をもとにした概略図です（縮尺任意）。"))}</div></div>
  {foot(n, sp.get("note", ""))}
</section>'''


def disclaimer():
    c = cfg()
    if c.get("disclaimer"):
        return fmt(c["disclaimer"])
    d = issued()
    parts = [f"情報作成日：{d.year}年{d.month}月{d.day}日。掲載内容は{c.get('source_docs', '販売図面・計画図面')}にもとづくもので、変更となる場合があります。",
             "徒歩分数は地図データ上の道路距離（80m＝1分換算・端数切上げ）から算出しており、現地の実測とは異なる場合があります。",
             "地図は国土地理院ベクトルタイルを加工して作成。"
             + ("施設・公園の位置は © OpenStreetMap contributors（ODbL）。" if osm_used() else "")]
    if c.get("name_note", True):
        parts.append(f"物件名「{fullname()}」は本資料上の仮称です。")
    return "".join(parts)


def issued():
    s = cfg().get("issued")
    return date.fromisoformat(s) if s else date.today()


def s_contact(n):
    ct = cfg().get("contact", {})
    vals = ct.get("values", {})
    fields = "".join(f'<div class="cf"><span>{esc(k)}</span><b>{esc(vals.get(k, ""))}</b></div>'
                     for k in ct.get("fields", ["商号", "所在地", "TEL", "宅地建物取引業 免許番号", "所属団体", "取引態様", "担当"]))
    return f'''
<section class="slide dark">{texture()}
  <div class="end-wrap">
    <h2 class="light big">{esc(fullname())} について、<br>詳しくご案内いたします。</h2>
    <div class="contact">{fields}</div>
  </div>
  <div class="disclaimer">{disclaimer()}</div>
  {foot(n, dark=True)}
</section>'''


def slides():
    c = cfg()
    out = [s_cover, s_summary, s_outline]
    out += [lambda n, p=p: s_area(n, p) for p in c.get("area_pages", [])]
    if c.get("stations"):
        out.append(s_access)
    if c.get("facilities"):
        out.append(s_amenities)
    if c.get("highlights"):
        out.append(s_highlights)
    if c.get("type", "house") == "house":
        out += [lambda n, f=f, fl=fl: s_layout(n, f, fl) for f, fl in plans.floors()]
    if c.get("site_plan"):
        out.append(s_site)
    out.append(s_contact)
    return [f(i) for i, f in enumerate(out, 1)]


# ------------------------------------------------------------------ 出力

def font_links():
    css = [FONTS / "noto-sans-jp-static" / f"{w}.css" for w in range(300, 900, 100)]
    css += [FONTS / "jost-static" / f"{w}.css" for w in (300, 400, 500)]
    missing = [c for c in css if not c.exists()]
    if missing:
        print(f"注意: フォントがありません（{FONTS}）。scripts/setup.sh を実行してください。代わりのフォントで組みます。", file=sys.stderr)
    return "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in css if c.exists())


def document():
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>{esc(fullname())}｜物件紹介資料</title>{font_links()}'
            f'<style>{CSS}</style></head><body>{"".join(slides())}</body></html>')


def main():
    out = work_path("out")
    out.mkdir(exist_ok=True)
    slug = cfg().get("slug") or re.sub(r"[^a-z0-9]+", "-", fullname().lower()).strip("-") or "property"
    src = out / f"{slug}-deck.html"
    src.write_text(document(), encoding="utf-8")
    if "--html" in sys.argv:
        print(src)
        return
    pdf = src.with_suffix(".pdf")
    subprocess.run(["node", str(SCRIPTS / "print.js"), str(src), str(pdf)], check=True)
    print(pdf)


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

.dark { background: #1b1b1a; color: #e6dcc3 }
.tex { position: absolute; inset: 0; width: 100%; height: 100% }
.tex.photo { object-fit: cover }
.shade { position: absolute; inset: 0; background: rgba(20,20,19,.62) }
.cv-frame { position: absolute; left: 50%; top: 47%; transform: translate(-50%, -50%); width: 84mm; height: 84mm;
            border: .3mm solid #a8986c; border-radius: 4mm; display: flex; flex-direction: column; align-items: center; justify-content: center }
.cv-frame .mark { position: static; width: 15mm; height: 15mm; color: #c7b583; opacity: 1; margin-bottom: 4mm }
.cv-name { font-family: 'Jost', sans-serif; font-weight: 300; font-size: 33pt; line-height: 1.02; color: #d9cba4; text-align: center }
.cv-addr-en { font-family: 'Jost', sans-serif; font-size: 9pt; color: #d9cba4; margin-top: 6mm; letter-spacing: .04em }
.cv-addr { font-size: 7.5pt; color: #cbbd97; letter-spacing: .2em }
.cv-foot { position: absolute; bottom: 14mm; width: 100%; text-align: center; font-size: 8pt; letter-spacing: .25em; color: #a8986c }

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
.price-row .v { font-family: 'Jost', 'Noto Sans JP', sans-serif; font-size: 26pt; font-weight: 300; color: #4a3f2e; letter-spacing: .06em }
.price-row .s { font-size: 7.6pt; color: #7a7466 }

.left-col { position: absolute; left: 0; top: 0; bottom: 0; width: 50%; padding: 21mm 12mm 14mm 16mm }
.left-col.narrow { width: 42% }
.addr { font-size: 10.5pt; padding-bottom: 2mm; border-bottom: .3mm solid #9c8456; margin-bottom: 3mm }
table.spec { border-collapse: collapse; width: 100%; font-size: 8pt; line-height: 1.5 }
table.spec th { text-align: left; font-weight: 500; color: #3a3a3a; width: 32mm; padding: 1.15mm 3mm 1.15mm 0; vertical-align: top; white-space: nowrap }
table.spec td { padding: 1.15mm 0; color: #4a4a4a }
table.spec.compact th, table.spec.compact td { padding: 2mm 3mm 2mm 0; border-bottom: .2mm solid #e6e1d4 }
.bleed-right { position: absolute; right: 0; top: 0; width: 50%; height: 100% }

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
      align-items: center; justify-content: center; line-height: 1; flex: none }

.walks { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; margin: -2mm 0 4mm }
.walks.n1 { grid-template-columns: 1fr } .walks.n2 { grid-template-columns: 1fr 1fr }
.walk { display: flex; flex-direction: column; border-top: .3mm solid #9c8456; padding-top: 1.2mm; line-height: 1.3 }
.walk .st { font-weight: 700; font-size: 8.4pt }
.walk .mn { font-size: 9pt }
.walk .mn b { font-family: 'Jost', sans-serif; font-weight: 300; font-size: 19pt; margin: 0 .8mm }
.walk .m { color: #7a7466; font-size: 7.2pt }
.taupe-right { position: absolute; right: 0; top: 0; bottom: 0; width: 58%; background: #dcd7cb; padding: 22mm 12mm 14mm 12mm }
.taupe-right .bar { background: #ece9e1; text-align: center; font-size: 11pt; font-weight: 500; padding: 2.4mm; margin: 0 -12mm 3mm }
.rail { display: flex; justify-content: center }
ul.rail-notes { margin: 2mm 0 0; padding-left: 4mm; font-size: 7.8pt; line-height: 1.6; color: #45423b }

.legend { display: flex; gap: 4mm; font-size: 7.4pt; color: #5a5a55; margin-bottom: 2mm; flex-wrap: wrap }
.legend span { display: inline-flex; align-items: center; gap: 1.2mm }
.legend i { display: inline-block; width: 2.8mm; height: 2.8mm; border-radius: 50% }
.legend.col { flex-direction: column; gap: 1.2mm; margin-top: 6mm }
.legend.col i { border-radius: 0; width: 5mm; height: 3mm; border: .2mm solid #9a958a }
.legend.col i.heat { border: .35mm dashed #c9824f; background: rgba(201,130,79,.08) }
.legend.col i.win { border: 0; height: 1mm; background: #7fa3bd }
ol.fac { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: column; column-gap: 6mm }
ol.fac li { display: flex; align-items: center; gap: 1.6mm; border-bottom: .2mm solid #e6e1d4; padding: .9mm 0; font-size: 7.6pt; line-height: 1.35 }
ol.fac .nm { flex: 1 }
ol.fac .nm small, table.mini small { color: #8a8a85; font-size: 7pt }
ol.fac .mn { font-weight: 700; white-space: nowrap }
ol.fac .m { color: #7a7466; white-space: nowrap; font-size: 7pt; width: 11mm; text-align: right }
.map-right { position: absolute; right: 0; top: 0; bottom: 0; width: 50%; padding: 22mm 14mm 14mm 6mm; display: flex; justify-content: center }

ul.checks { list-style: none; margin: 4mm 0 0; padding: 0; font-size: 10.4pt; line-height: 1.6 }
ul.checks li { position: relative; padding: 0 0 4.4mm 6.5mm; border-bottom: .2mm solid rgba(255,255,255,.18); margin-bottom: 3.4mm }
ul.checks li::before { content: "✓"; position: absolute; left: 0; top: 0; color: #e3d3a8 }
.stack { margin-top: 3mm }

.lay-left { position: absolute; left: 0; top: 0; bottom: 0; width: 72mm; padding: 21mm 0 14mm 16mm }
.lay-left h2 { font-size: 30pt; margin-bottom: 1mm }
.lay-sub { font-size: 10pt; color: #6b6457; margin-bottom: 6mm }
ul.pts { list-style: none; margin: 0; padding: 0; font-size: 8.6pt; line-height: 1.55 }
ul.pts li { padding: 0 0 2.4mm 4mm; position: relative }
ul.pts li::before { content: ""; position: absolute; left: 0; top: 1.9mm; width: 1.4mm; height: 1.4mm; background: #9c8456; transform: rotate(45deg) }
.lay-plan { position: absolute; left: 72mm; right: 0; top: 0; bottom: 0; display: flex; align-items: center; justify-content: center; padding: 14mm 8mm 10mm 0 }
.lay-plan .comp { position: absolute; left: 2mm; top: 22mm }

.site-right { position: absolute; right: 0; top: 0; bottom: 0; width: 60%; padding: 18mm 10mm 14mm 0; display: flex; flex-direction: column; align-items: center; justify-content: center }

.end-wrap { position: absolute; left: 22mm; top: 24mm; right: 22mm }
h2.big { font-size: 22pt; margin-bottom: 10mm }
.contact { display: grid; grid-template-columns: repeat(4, 1fr); column-gap: 8mm; row-gap: 5mm }
.cf { border-bottom: .25mm solid #6d6650; height: 12mm; display: flex; flex-direction: column; justify-content: space-between }
.cf span { font-size: 7.6pt; color: #b5a77f; letter-spacing: .08em }
.cf b { font-size: 9pt; font-weight: 500; color: #e6dcc3; padding-bottom: 1mm }
.disclaimer { position: absolute; left: 22mm; right: 22mm; bottom: 13mm; font-size: 7pt; line-height: 1.6; color: #8c8573 }
"""

if __name__ == "__main__":
    main()
