"""紹介資料（A4縦・5ページ）を HTML に組み、Chromium で PDF に出力する.

    python3 tools/build.py            # out/koyama6-introduction.pdf
    python3 tools/build.py --html     # HTML だけ書き出す

フォントは koyama6/.fonts/（@fontsource-variable/noto-sans-jp と noto-serif-jp の package）を参照。
"""
import html
import subprocess
import sys
from datetime import date
from pathlib import Path

import maps
import plans
import siteplan

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
FONTS = ROOT / ".fonts"
NAME = "品川区小山六丁目 新築一戸建て"
ISSUED = date(2026, 12, 5)
PAGES = 5

# ------------------------------------------------------------------ data

acc = maps.stations_access()
fac = maps.facilities()


def walk(name):
    a = acc[name]
    return a["min"], int(round(a["m"], -1))


NK_MIN, NK_M = walk("西小山")
SZ_MIN, SZ_M = walk("洗足")
MK_MIN, MK_M = walk("武蔵小山")

FACTS = [
    ("交通", f'東急目黒線「西小山」駅<br><b>徒歩{NK_MIN}分</b>'),
    ("間取り", "<b>3LDK</b><br>＋ロフト×2＋車庫"),
    ("土地面積", "<b>45.30㎡</b><br>（13.70坪）"),
    ("建物面積", "<b>87.93㎡</b><br>（うち車庫 8.65㎡）"),
    ("構造", "<b>木造3階建て</b><br>準耐火建築物"),
    ("完成予定", "<b>2027年1月</b><br>（予定）"),
]

OUTLINE = [
    ("物件種別", "新築一戸建て（1棟）"),
    ("価格", "ASK（お問い合わせください）"),
    ("所在地", "東京都品川区小山六丁目464番20（地番）"),
    ("交通", f"東急目黒線「西小山」駅 徒歩{NK_MIN}分（約{NK_M}m）<br>"
             f"東急目黒線「洗足」駅 徒歩{SZ_MIN}分（約{SZ_M}m）<br>"
             f"東急目黒線「武蔵小山」駅 徒歩{MK_MIN}分（約{MK_M}m）"),
    ("土地面積", "45.30㎡（13.70坪）"),
    ("建物面積", "延床面積 87.93㎡（26.59坪）<br>うち車庫 8.65㎡を含む"),
    ("建築面積", "30.97㎡"),
    ("間取り", "3LDK＋ロフト2か所＋ビルトイン車庫"),
    ("構造・規模", "木造3階建て（準耐火建築物）"),
    ("接道", "北側 公道 幅員6.462m・接面4.76m<br>東側 公道 接面10.08m（角地）"),
    ("用途地域", "第一種住居地域"),
    ("建蔽率・容積率", "建蔽率60%（角地・準防火地域内準耐火建築物の緩和適用で80%）<br>容積率200%"),
    ("防火指定", "準防火地域・新たな防火規制区域"),
    ("その他の制限", "第2種高度地区、日影規制（4h/2.5h/4m）<br>宅地造成等工事規制区域"),
    ("主な設備", "LDK床暖房、3口コンロ、トイレ2か所（1F・3F）、住宅用火災警報器"),
    ("現況", "建築中（2027年1月 完成予定）"),
]

BAND = ["商号", "所在地", "TEL / FAX", "免許番号", "所属団体", "取引態様", "担当"]

FLOOR_INFO = {
    "1F": ("車庫・水まわり・洋室A", [
        "ビルトイン車庫 8.65㎡。東側道路から出入り",
        "浴室・洗面所・洗濯機置場を1Fに配置",
        "洋室A 4.1帖（クローゼット付）、トイレ",
    ]),
    "2F": ("LDKのフロア", [
        "LDK 14.9帖。床暖房（2か所）付き",
        "北・東・南・西の四方に窓、北側にバルコニー",
        "壁付けキッチン（3口コンロ）、冷蔵庫置場",
    ]),
    "3F": ("2つの個室", [
        "主寝室 6.8帖（勾配天井・クローゼット2か所）",
        "洋室B 5.7帖（勾配天井・クローゼット）",
        "トイレ・収納（3F）",
    ]),
    "LOFT": ("2か所のロフト", [
        "主寝室の上部にロフト 約3帖（はしごで昇降）",
        "洋室Bの上部にロフト 約2.1帖",
        "ロフトは居室ではありません（収納等として）",
    ]),
}

# ------------------------------------------------------------------ parts


def esc(s):
    return html.escape(s, quote=False)


def header(en, jp):
    return (f'<header class="ph"><div class="ph-l"><span class="en">{en}</span><h2>{jp}</h2></div>'
            f'<div class="ph-r"><span class="tag">未公開物件</span>{NAME}</div></header>')


def footer(n, note=""):
    return (f'<footer class="pf"><div class="pf-note">{note}</div>'
            f'<div class="pf-r">{NAME}　<b>{n}</b> / {PAGES}</div></footer>')


def access_svg(wmm=186, hmm=26):
    """路線のつながり（所要時間は載せない）。"""
    W, H = wmm, hmm
    y = 13
    blue = maps.COL["meguro"]
    ink, sub, red = maps.COL["ink"], maps.COL["sub"], maps.COL["accent"]
    st = [  # (名前, x[mm], 注記)
        ("日吉", 32, ""), ("大岡山", 66, "東急大井町線"), ("洗足", 84, ""), ("西小山", 102, ""),
        ("武蔵小山", 120, ""), ("不動前", 136, ""), ("目黒", 152, "JR山手線"),
    ]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}mm" height="{H}mm">']
    pt = .3528

    def t(x, yy, s, size, col=ink, w=700, anc="middle"):
        return (f'<text x="{x:.2f}" y="{yy:.2f}" font-size="{size * pt:.2f}" font-weight="{w}" fill="{col}" '
                f'text-anchor="{anc}" dominant-baseline="central">{s}</text>')
    o.append(f'<path d="M9 {y}H32" stroke="{blue}" stroke-width="1.3" stroke-dasharray="1.6 1"/>')
    o.append(f'<path d="M32 {y}H41M57 {y}H177" stroke="{blue}" stroke-width="1.3"/>')
    o.append(f'<path d="M41 {y}H57" stroke="{blue}" stroke-width="1.3" stroke-dasharray=".5 1.1" stroke-linecap="round"/>')
    o.append(t(49, y - 3.6, "6駅", 7, sub, 600))
    o.append(f'<path d="M6 {y}l3.4 -2.2v4.4z" fill="{blue}"/>')
    o.append(f'<path d="M180 {y}l-3.4 -2.2v4.4z" fill="{blue}"/>')
    o.append(t(6, y - 4.4, "新横浜方面", 7, ink, 700, "start"))
    o.append(t(6, y + 4.8, "東急新横浜線へ直通（一部列車）", 7, sub, 600, "start"))
    o.append(t(181, y + 4.8, "東京メトロ南北線・", 7, sub, 600, "end"))
    o.append(t(181, y + 8.4, "都営三田線へ直通運転", 7, sub, 600, "end"))
    for n, x, note in st:
        if n == "西小山":
            o.append(f'<circle cx="{x}" cy="{y}" r="2.6" fill="{red}" stroke="#fff" stroke-width=".7"/>')
            o.append(t(x, y - 5.6, "西小山", 9, red, 800))
        else:
            o.append(f'<circle cx="{x}" cy="{y}" r="1.45" fill="#fff" stroke="{blue}" stroke-width=".8"/>')
            o.append(t(x, y - 4.4, n, 7.4, ink, 700))
        if note:
            o.append(t(x, y - 8.4, note, 7, sub, 600))
    o.append(f'<path d="M104 {y + 3.4}V{y + 5}H150V{y + 3.4}" fill="none" stroke="{red}" stroke-width=".35"/>')
    o.append(t(127, y + 7.8, "目黒駅まで 3駅・乗換なし", 7.4, red, 800))
    o.append(t(3, 3.0, "東急目黒線のつながり", 7.4, ink, 800, "start"))
    o.append("</svg>")
    return "".join(o)


def facility_list():
    items = []
    for f in fac:
        col = maps.CAT[f["cat"]][0]
        far = "" if f.get("on_map", True) else '<span class="off">（範囲外）</span>'
        items.append(f'<li><span class="no" style="background:{col}">{f["no"]}</span>'
                     f'<span class="nm">{esc(f["name"])}{far}</span>'
                     f'<span class="ds">徒歩{f["min"]}分<small>（約{int(round(f["m"], -1))}m）</small></span></li>')
    legend = "".join(f'<span><i style="background:{c}"></i>{n}</span>' for k, (c, n) in maps.CAT.items())
    return f'<div class="fac-legend">{legend}</div><ol class="fac">{"".join(items)}</ol>'


def plan_block(n):
    sub, pts = FLOOR_INFO[n]
    svg = plans.floor_svg(n, scale=1 / 57, label_pt=8.8, pad=(650, 750, 600, 450))
    comp = (f'<svg class="comp" viewBox="-60 -80 120 150" width="10mm" height="12.5mm">'
            f'{plans.compass(0, 0, 42)}</svg>')
    lis = "".join(f"<li>{esc(p)}</li>" for p in pts)
    label = "LOFT" if n == "LOFT" else n
    return (f'<div class="floor"><div class="fl-h"><span class="fl-n">{label}</span><span class="fl-s">{sub}</span></div>'
            f'<div class="fl-plan">{svg}{comp}</div><ul class="pts">{lis}</ul></div>')


# ------------------------------------------------------------------ pages


def page_cover():
    wide, _ = maps.wide_map(wmm=186, extent=(-1300, 1240, -1060, 990))
    facts = "".join(f'<div class="fact"><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in FACTS)
    return f'''
<section class="page cover">
  <div class="cv-top"><span class="tag solid">未公開物件</span><span class="kicker">NEW DETACHED HOUSE ／ SHINAGAWA-KU KOYAMA 6-CHOME</span></div>
  <div class="cv-head">
    <div class="cv-title">
      <div class="cv-type">新築一戸建て</div>
      <h1>品川区小山六丁目</h1>
      <p class="catch">東急目黒線「西小山」駅まで徒歩{NK_MIN}分。<br>北と東の二方向が道路に面した、角地の3階建て。</p>
    </div>
    <div class="price"><div class="k">価格</div><div class="v">ASK</div><div class="n">価格はお問い合わせください</div></div>
  </div>
  <div class="facts">{facts}</div>
  <figure class="map wide">
    <div class="fig-h"><span class="en">AREA MAP</span><b>広域図</b><span class="leg">
      <span><i class="dot acc"></i>現地</span><span><i class="ln" style="background:{maps.COL["meguro"]}"></i>東急目黒線</span>
      <span><i class="ln" style="background:{maps.COL["oimachi"]}"></i>東急大井町線</span><span><i class="ln" style="background:{maps.COL["ikegami"]}"></i>東急池上線</span>
      <span><i class="ln dash"></i>地下区間</span><span><i class="ring"></i>現地から500m・1km</span></span></div>
    {wide}
  </figure>
  <div class="access">{access_svg()}</div>
  {footer(1, "地図：国土地理院ベクトルタイルを加工して作成。円は直線距離の目安です。")}
</section>'''


def page_location():
    det, c = maps.detail_map(wmm=186)
    for f in fac:
        f["on_map"] = c.inside(f["x"], f["y"], -12)
    return f'''
<section class="page">
  {header("LOCATION", "周辺環境")}
  <figure class="map detail">
    <div class="fig-h"><span class="en">NEIGHBORHOOD</span><b>周辺図</b><span class="leg">
      <span><i class="dot acc"></i>現地</span><span><i class="route"></i>西小山駅までの徒歩ルート</span>
      <span><i class="ln dash"></i>東急目黒線（地下）</span></span></div>
    {det}
  </figure>
  <div class="fac-wrap"><div class="fac-h"><b>周辺施設</b><span>現地からの道路距離（徒歩分数は80m＝1分換算・端数切上げ）</span></div>{facility_list()}</div>
  {footer(2, "地図：国土地理院ベクトルタイルを加工して作成。施設位置：© OpenStreetMap contributors。施設情報は2026年12月時点のもので、変更となる場合があります。<br>小・中学校の通学区域は品川区教育委員会にご確認ください。")}
</section>'''


PLAN_NOTE = ("図面は計画図をもとに作成した参考図で、実際とは異なる場合があります（現況優先）。家具・家電は参考表示です（付帯しません）。"
             "帖数は1帖＝1.62㎡以上で換算。CL＝クローゼット、PS＝パイプスペース。北の方位記号は真北を示します。")


def page_plans(a, b, n):
    legend = (f'<div class="pl-legend"><span><i class="sw" style="background:{plans.C["ldk"]}"></i>LDK</span>'
              f'<span><i class="sw" style="background:{plans.C["room"]}"></i>居室</span>'
              f'<span><i class="sw" style="background:{plans.C["wet"]}"></i>水まわり</span>'
              f'<span><i class="sw" style="background:{plans.C["sto"]}"></i>収納</span>'
              f'<span><i class="sw" style="background:{plans.C["loft"]}"></i>ロフト</span>'
              f'<span><i class="sw heat"></i>床暖房</span>'
              f'<span><i class="sw win"></i>窓</span></div>')
    return f'''
<section class="page">
  {header("FLOOR PLAN", "間取り図　" + ("1F・2F" if a == "1F" else "3F・ロフト"))}
  <div class="floors">{plan_block(a)}{plan_block(b)}</div>
  {legend}
  {footer(n, PLAN_NOTE)}
</section>'''


STACK = [  # (階, 高さmm, [(X0, X1, 名称, 色キー)])
    ("LOFT", 8, [(0, 3640, "ロフト 約3帖", "loft"), (3640, 5915, "", "roof"), (5915, 9100, "ロフト 約2.1帖", "loft")]),
    ("3F", 11, [(0, 3640, "主寝室 6.8帖", "room"), (3640, 5915, "階段・廊下・トイレ・収納", "hall"), (5915, 9100, "洋室B 5.7帖", "room")]),
    ("2F", 11, [(-120, 910, "バルコニー", "out"), (910, 9100, "LDK 14.9帖（キッチン・階段）", "ldk")]),
    ("1F", 11, [(0, 2275, "車庫", "garage"), (2275, 3640, "浴室・洗面", "wet"),
                (3640, 6825, "トイレ・ホール・玄関", "hall"), (6825, 9100, "洋室A 4.1帖", "room")]),
]


def stack_svg(wmm=186):
    """フロア構成の概念図（左＝北、右＝南）。"""
    x0, x1 = 16, wmm - 2
    sx = (x1 - x0) / 9220
    ytop = 7
    hsum = sum(h for _, h, _ in STACK)
    H = ytop + hsum + 7
    pt = .3528
    C = plans.C

    def t(x, y, s, size, col=C["ink"], w=700, anc="middle"):
        return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size * pt:.2f}" font-weight="{w}" fill="{col}" '
                f'text-anchor="{anc}" dominant-baseline="central">{s}</text>')
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wmm} {H}" width="{wmm}mm" height="{H}mm">']
    y = ytop
    for fl, h, segs in STACK:
        o.append(t(x0 - 3, y + h / 2, fl, 8.5, C["ink"], 800, "end"))
        for a, b, label, key in segs:
            xa, xb = x0 + (a + 120) * sx, x0 + (b + 120) * sx
            o.append(f'<rect x="{xa:.2f}" y="{y:.2f}" width="{xb - xa:.2f}" height="{h}" fill="{C[key]}" stroke="#ffffff" stroke-width=".6"/>')
            if label:
                o.append(t((xa + xb) / 2, y + h / 2, label, 7.6 if fl != "LOFT" else 7.2, C["ink"], 700))
        y += h
    o.append(f'<path d="M{x0} {ytop + hsum}H{x1}" stroke="{C["ink"]}" stroke-width=".5"/>')
    o.append(t(x0, ytop + hsum + 3.4, "← 北側道路", 7, C["sub"], 700, "start"))
    o.append(t(x1, ytop + hsum + 3.4, "南 →", 7, C["sub"], 700, "end"))
    o.append("</svg>")
    return "".join(o)


def page_outline():
    rows = "".join(f'<tr><th>{k}</th><td>{v}</td></tr>' for k, v in OUTLINE)
    band = "".join(f'<div class="b-cell"><span>{k}</span></div>' for k in BAND)
    return f'''
<section class="page">
  {header("OUTLINE", "物件概要")}
  <div class="outline">
    <figure class="site"><div class="fig-h"><span class="en">SITE</span><b>配置概略図</b></div>{siteplan.site_svg(width_mm=74)}
      <figcaption>敷地面積 45.30㎡（13.70坪）。配置図・敷地求積図をもとにした概略図です（縮尺任意）。</figcaption></figure>
    <table class="spec">{rows}</table>
  </div>
  <figure class="stack"><div class="fig-h"><span class="en">FLOORS</span><b>フロア構成</b><span class="leg">各階の配置を北から南へ並べた概念図です（縮尺任意）</span></div>{stack_svg()}</figure>
  <div class="band"><div class="band-h">お問い合わせ</div><div class="band-g">{band}</div></div>
  {footer(5, f"情報作成日：{ISSUED.year}年{ISSUED.month}月{ISSUED.day}日。掲載内容は建築確認申請書・計画図面にもとづき、変更となる場合があります。徒歩分数は地図データ上の道路距離から算出しています。")}
</section>'''


CSS = r"""
@page { size: A4; margin: 0 }
* { box-sizing: border-box }
html, body { margin: 0; padding: 0 }
body { font-family: 'Noto Sans JP Variable', sans-serif; color: #26303a; font-size: 8pt; line-height: 1.55;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; font-feature-settings: "palt" 1 }
svg { font-family: 'Noto Sans JP Variable', sans-serif; display: block }
.page { width: 210mm; height: 297mm; padding: 11mm 12mm 8mm; position: relative; overflow: hidden;
        page-break-after: always; display: flex; flex-direction: column }
.page:last-child { page-break-after: auto }
.serif, h1, h2, .cv-type, .catch, .fl-n, .price .v { font-family: 'Noto Serif JP Variable', serif }
.tag { display: inline-block; font-size: 7pt; font-weight: 700; letter-spacing: .12em; color: #b5473a;
       border: .3mm solid #b5473a; padding: .2mm 2mm; margin-right: 2.5mm; line-height: 1.5 }
.tag.solid { background: #b5473a; color: #fff }
.en { font-size: 7pt; letter-spacing: .28em; color: #a5824c; font-weight: 700 }

/* header / footer */
.ph { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: .35mm solid #26303a;
      padding-bottom: 2mm; margin-bottom: 4mm }
.ph-l { display: flex; align-items: baseline; gap: 4mm }
.ph h2 { margin: 0; font-size: 17pt; font-weight: 700; letter-spacing: .06em }
.ph-r { font-size: 7.5pt; color: #6b7480; font-weight: 600 }
.pf { margin-top: auto; display: flex; justify-content: space-between; align-items: flex-end; gap: 6mm;
      border-top: .2mm solid #d9d3c8; padding-top: 1.6mm; font-size: 7pt; color: #6b7480; line-height: 1.45 }
.pf-r { white-space: nowrap; font-weight: 600 }
.pf-r b { color: #26303a }

/* cover */
.cv-top { display: flex; align-items: center; margin-bottom: 5mm }
.kicker { font-size: 7pt; letter-spacing: .25em; color: #a5824c; font-weight: 700 }
.cv-head { display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 5mm }
.cv-type { font-size: 13pt; letter-spacing: .3em; color: #6b7480; font-weight: 600 }
h1 { margin: 0 0 2.5mm; font-size: 33pt; line-height: 1.2; letter-spacing: .08em; font-weight: 700 }
.catch { margin: 0; font-size: 11.5pt; line-height: 1.7; font-weight: 600 }
.price { width: 48mm; border: .4mm solid #26303a; text-align: center; padding: 2.5mm 2mm 2mm }
.price .k { font-size: 8pt; font-weight: 700; letter-spacing: .4em }
.price .v { font-size: 30pt; font-weight: 700; line-height: 1.1; letter-spacing: .06em; color: #b5473a }
.price .n { font-size: 7pt; color: #6b7480 }
.facts { display: grid; grid-template-columns: 1.45fr repeat(5, 1fr); border-top: .35mm solid #26303a; border-bottom: .35mm solid #26303a;
         margin-bottom: 4mm }
.fact { padding: 2mm 2.4mm 2.2mm; border-left: .2mm solid #d9d3c8 }
.fact:first-child { border-left: 0 }
.fact .k { font-size: 7pt; color: #a5824c; font-weight: 700; letter-spacing: .15em; margin-bottom: .6mm }
.fact .v { font-size: 7.6pt; line-height: 1.45; color: #4a535d }
.fact .v b { font-size: 9.6pt; color: #26303a }

/* figures */
figure { margin: 0 }
.fig-h { display: flex; align-items: baseline; gap: 2.5mm; margin-bottom: 1.6mm }
.fig-h b { font-size: 10pt }
.leg { margin-left: auto; display: flex; gap: 3.2mm; font-size: 7pt; color: #4a535d; align-items: center; flex-wrap: wrap; justify-content: flex-end }
.leg span { display: inline-flex; align-items: center; gap: 1mm; white-space: nowrap }
.leg i { display: inline-block }
.leg .dot { width: 2.6mm; height: 2.6mm; border-radius: 50% }
.leg .acc { background: #b5473a }
.leg .ln { width: 6mm; height: .9mm }
.leg .ln.dash { background: repeating-linear-gradient(90deg, #009cd2 0 1.4mm, transparent 1.4mm 2.4mm) }
.leg .ring { width: 3.2mm; height: 3.2mm; border-radius: 50%; border: .25mm dashed #b5473a }
.leg .route { width: 6mm; height: .9mm; background: repeating-linear-gradient(90deg, #b5473a 0 .7mm, transparent .7mm 1.6mm) }
.map svg { border: .2mm solid #d9d3c8 }
.access { margin-top: 3mm; border: .2mm solid #d9d3c8; background: #fbf8f2; padding: 1.2mm 0 0 }

/* facilities */
.fac-wrap { margin-top: 3mm }
.fac-h { display: flex; align-items: baseline; gap: 3mm; margin-bottom: 1.2mm }
.fac-h b { font-size: 10pt }
.fac-h span { font-size: 7pt; color: #6b7480 }
.fac-legend { display: flex; gap: 4mm; font-size: 7pt; color: #4a535d; margin-bottom: 1.2mm }
.fac-legend span { display: inline-flex; align-items: center; gap: 1mm }
.fac-legend i { width: 2.6mm; height: 2.6mm; border-radius: 50%; display: inline-block }
ol.fac { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: column;
         grid-template-rows: repeat(9, auto); column-gap: 7mm }
ol.fac li { display: flex; align-items: center; gap: 1.8mm; padding: .55mm 0; border-bottom: .15mm solid #e6e1d8; font-size: 7.6pt }
ol.fac .no { flex: none; width: 4mm; height: 4mm; border-radius: 50%; color: #fff; font-size: 6.6pt; font-weight: 800;
             display: inline-flex; align-items: center; justify-content: center; line-height: 1 }
ol.fac .nm { flex: 1; font-weight: 600 }
ol.fac .off { color: #6b7480; font-weight: 400; font-size: 7pt }
ol.fac .ds { white-space: nowrap; font-weight: 700 }
ol.fac .ds small { font-size: 7pt; font-weight: 400; color: #6b7480 }

/* floors */
.floors { display: grid; grid-template-columns: 1fr 1fr; column-gap: 6mm }
.floor { display: flex; flex-direction: column }
.fl-h { display: flex; align-items: baseline; gap: 3mm; border-bottom: .2mm solid #d9d3c8; padding-bottom: 1mm; margin-bottom: 2mm }
.fl-n { font-size: 22pt; font-weight: 700; line-height: 1; letter-spacing: .04em }
.fl-s { font-size: 9pt; font-weight: 700; color: #4a535d }
.fl-plan { position: relative; display: flex; justify-content: center }
.fl-plan .comp { position: absolute; left: 0; bottom: 2mm }
ul.pts { margin: 2.5mm 0 0; padding: 0; list-style: none }
ul.pts li { position: relative; padding: .6mm 0 .6mm 4mm; font-size: 8.2pt; border-bottom: .15mm solid #e6e1d8 }
ul.pts li::before { content: ""; position: absolute; left: .6mm; top: 2.1mm; width: 1.6mm; height: 1.6mm; background: #a5824c; transform: rotate(45deg) }
.pl-legend { display: flex; gap: 4mm; font-size: 7pt; color: #4a535d; margin-top: 3mm }
.pl-legend span { display: inline-flex; align-items: center; gap: 1.2mm }
.pl-legend .sw { width: 4mm; height: 2.8mm; border: .2mm solid #8b939c; display: inline-block }
.pl-legend .sw.heat { border: .3mm dashed #c9824f; background: rgba(201, 130, 79, .08) }
.pl-legend .sw.win { border: 0; height: .9mm; background: #7fa3bd }

/* outline */
.outline { display: grid; grid-template-columns: 76mm 1fr; column-gap: 6mm; align-items: start }
.site figcaption { font-size: 7pt; color: #6b7480; margin-top: 1.5mm }
table.spec { width: 100%; border-collapse: collapse; font-size: 7.8pt }
table.spec th, table.spec td { border-bottom: .2mm solid #d9d3c8; padding: 1.25mm 1.6mm; text-align: left; vertical-align: top; line-height: 1.5 }
table.spec tr:first-child th, table.spec tr:first-child td { border-top: .35mm solid #26303a }
table.spec th { width: 23mm; background: #f6f2ea; font-weight: 700; color: #4a535d; white-space: nowrap }
.stack { margin-top: 5mm }
.band { margin-top: auto; margin-bottom: 4mm; border: .4mm solid #26303a }
.band-h { background: #26303a; color: #fff; font-size: 8pt; font-weight: 700; letter-spacing: .3em; padding: 1mm 3mm }
.band-g { display: grid; grid-template-columns: 2fr 3fr 2fr; grid-auto-rows: 9mm }
.b-cell { border-right: .2mm solid #d9d3c8; border-bottom: .2mm solid #d9d3c8; padding: 1mm 2mm }
.b-cell span { font-size: 7pt; color: #6b7480; font-weight: 700 }
.b-cell:nth-child(3n) { border-right: 0 }
"""


def document():
    pages = [page_cover(), page_location(), page_plans("1F", "2F", 3), page_plans("3F", "LOFT", 4), page_outline()]
    links = "".join(f'<link rel="stylesheet" href="{(FONTS / f / "index.css").as_uri()}">' for f in ("noto-sans-jp", "noto-serif-jp"))
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>{NAME}｜物件紹介資料</title>{links}'
            f'<style>{CSS}</style></head><body>{"".join(pages)}</body></html>')


def main():
    OUT.mkdir(exist_ok=True)
    src = OUT / "koyama6-introduction.html"
    src.write_text(document(), encoding="utf-8")
    if "--html" in sys.argv:
        print(src)
        return
    pdf = OUT / "koyama6-introduction.pdf"
    subprocess.run(["node", str(Path(__file__).with_name("print.js")), str(src), str(pdf)], check=True)
    print(pdf)


if __name__ == "__main__":
    main()
