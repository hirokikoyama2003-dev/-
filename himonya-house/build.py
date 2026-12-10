#!/usr/bin/env python3
"""Himonya House 物件紹介資料（16:9 スライド）を HTML で組み立て、PDF と確認用 PNG を書き出す。

使い方:
    FONT_DIR=/path/to/fonts python3 build.py

FONT_DIR には Noto Sans JP / Noto Serif JP / Jost の TTF を置く
(NotoSansJP-300.ttf などのファイル名。Google Fonts から取得)。
出力: dist/himonya-house.html, dist/Himonya_House_物件紹介資料.pdf, dist/preview/*.png
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
DIST = os.path.join(HERE, "dist")
FONT_DIR = os.environ.get("FONT_DIR", "/tmp/claude-0/s/556794429897/scratchpad/fonts")

# ---------------------------------------------------------------- 共通の数値
# 出典: 確認済証・建築計画概要書・設計住宅性能評価書・平面図(2026/07/29-30)
WALK_NOTE = "※徒歩分数は地図上の概算です（80m＝1分換算）。"
TIME_NOTE = "※所要時間は日中平常時の目安で、時間帯により異なります。乗換・待ち時間は含みません。"
TOTAL = 15

# 担当者の連絡先はリポジトリに入れない（公開リポジトリのため）。
# contact.local.json（.gitignore 済み）に {"tel": "...", "email": "..."} を置くと最終ページに入り、
# PDF は dist/private/ に出力される。無い場合は空欄のまま dist/ に出力する。
CONTACT_FILE = os.path.join(HERE, "contact.local.json")
CONTACT = json.load(open(CONTACT_FILE, encoding="utf-8")) if os.path.exists(CONTACT_FILE) else {}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- ロゴマーク
def mark(stroke="#b5a273", width=1.4, size=100, cls="mark"):
    """碑文谷公園の池の波紋と、邸宅の切妻を重ねたマーク（本資料用のオリジナル）。"""
    return f"""<svg class="{cls}" viewBox="0 0 100 100" width="{size}" height="{size}" fill="none"
 stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">
 <circle cx="50" cy="50" r="46"/>
 <circle cx="50" cy="50" r="40.5" stroke-width="{width*0.6}" opacity=".7"/>
 <path d="M24 58 L50 31 L76 58"/>
 <path d="M33 49 L33 58 M67 49 L67 58"/>
 <path d="M29 66 Q50 73 71 66"/>
 <path d="M36 74 Q50 79.5 64 74"/>
 <path d="M43 81.5 Q50 84 57 81.5"/>
</svg>"""


# ---------------------------------------------------------------- 図面 SVG
def _path_bbox(el):
    d = re.search(r' d="([^"]+)"', el)
    if not d:
        return None
    nums = [float(x) for x in re.findall(r"-?\d+\.?\d*", d.group(1))]
    tm = re.search(r'transform="matrix\(([^)]+)\)"', el)
    a, b, c, dd, e, f = (1, 0, 0, 1, 0, 0) if not tm else [float(x) for x in tm.group(1).split(",")]
    pts = [(a * nums[i] + c * nums[i + 1] + e, b * nums[i] + dd * nums[i + 1] + f) for i in range(0, len(nums) - 1, 2)]
    if not pts:
        return None
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _drop_paths(body, zones):
    """zones（図面座標の矩形）に完全に収まる線（注記記号などの残り）を取り除く。"""
    def keep(m):
        bb = _path_bbox(m.group(0))
        if bb and any(bb[0] >= z[0] and bb[1] >= z[1] and bb[2] <= z[2] and bb[3] <= z[3] for z in zones):
            return ""
        return m.group(0)
    return re.sub(r"<path [^>]*?/>", keep, body)


def load_svg(name, prefix, viewbox=None, overlay="", labels="", extra_cls="", drop=(), clip=()):
    s = open(os.path.join(ASSETS, name), encoding="utf-8").read()
    s = re.sub(r"<\?xml[^>]*>", "", s)
    # インライン SVG を複数置くので id を接頭辞付きにする
    s = re.sub(r'id="([^"]+)"', lambda m: f'id="{prefix}-{m.group(1)}"', s)
    s = re.sub(r'url\(#([^)]+)\)', lambda m: f'url(#{prefix}-{m.group(1)})', s)
    s = re.sub(r'href="#([^"]+)"', lambda m: f'href="#{prefix}-{m.group(1)}"', s)
    m = re.search(r"<svg[^>]*>", s)
    head = m.group(0)
    body = s[m.end():s.rfind("</svg>")]
    if drop:
        body = _drop_paths(body, drop)
    if clip:
        rects = "".join(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}"/>' for x0, y0, x1, y1 in clip)
        body = f'<clipPath id="{prefix}-keep">{rects}</clipPath><g clip-path="url(#{prefix}-keep)">{body}</g>'
    for cls, pid in PATTERN_ZONES.items():
        overlay = overlay.replace(f'class="zone {cls}"', f'class="zone {cls}" style="fill:url(#{prefix}-{pid})"')
    vb = viewbox or re.search(r'viewBox="([^"]+)"', head).group(1)
    return (f'<svg class="drawing {extra_cls}" xmlns="http://www.w3.org/2000/svg" '
            f'xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="{vb}" preserveAspectRatio="xMidYMid meet">'
            f'<g class="overlay">{overlay}</g>{body}<g class="labels">{labels}</g></svg>')


LABEL_SCALE = 1.3  # 図面上の文字を読みやすい大きさに


def room(name, cx, y, area="", sub="", size=6.0, cls="room"):
    size = round(size * LABEL_SCALE, 2)
    out = f'<text class="{cls}" x="{cx:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="middle">{esc(name)}</text>'
    if area:
        out += f'<text class="area" x="{cx:.1f}" y="{y + size * 1.05:.1f}" font-size="{size * 0.72:.2f}" text-anchor="middle">{esc(area)}</text>'
    if sub:
        dy = size * (2.0 if area else 1.05)
        out += f'<text class="area" x="{cx:.1f}" y="{y + dy:.1f}" font-size="{size * 0.66:.2f}" text-anchor="middle">{esc(sub)}</text>'
    return out


def plan_context(x0, y0, x1, y1):
    """道路と方位（図面は右が北）。"""
    return (f'<text class="road" x="{(x0 + x1) / 2:.1f}" y="{y1 + 15:.1f}" font-size="5.6" text-anchor="middle">東側道路（私道・幅員4.0m）</text>'
            f'<line class="roadline" x1="{x0 - 8:.1f}" y1="{y1 + 8:.1f}" x2="{x1 + 4:.1f}" y2="{y1 + 8:.1f}"/>'
            f'<text class="road" font-size="5.6" text-anchor="middle" transform="translate({x0 - 13:.1f},{(y0 + y1) / 2:.1f}) rotate(-90)">南側道路（私道・幅員4.0m）</text>'
            f'<line class="roadline" x1="{x0 - 8:.1f}" y1="{y0 - 4:.1f}" x2="{x0 - 8:.1f}" y2="{y1 + 8:.1f}"/>')


# ---------------------------------------------------------------- 間取り図の色分け
# 部屋の範囲（図面座標）。設計図書の壁の内法から読み取った概略。
ZONE_LABELS = {
    "z-ldk": "LDK", "z-room": "洋室", "z-wet": "水まわり", "z-store": "収納",
    "z-garage": "ガレージ", "z-circ": "玄関・ホール・階段", "z-out": "バルコニー",
}


def _poly(cls, pts):
    return f'<polygon class="zone {cls}" points="{" ".join(f"{x},{y}" for x, y in pts)}"/>'


def _rect(cls, x0, y0, x1, y1):
    return f'<rect class="zone {cls}" x="{x0}" y="{y0}" width="{round(x1 - x0, 1)}" height="{round(y1 - y0, 1)}"/>'


PATTERN_ZONES = {"z-out": "hatch", "z-ldk": "ldk", "z-room": "room"}


def hatch(prefix):
    """床材の線（LDK・洋室）とバルコニーの斜線。参考の販売図面の配色に合わせる。"""
    def floor(name, base, line):
        return (f'<pattern id="{prefix}-{name}" width="12" height="4" patternUnits="userSpaceOnUse">'
                f'<rect width="12" height="4" fill="{base}"/>'
                f'<line x1="0" y1="0.2" x2="12" y2="0.2" stroke="{line}" stroke-width="0.4"/></pattern>')
    return ('<defs>'
            + floor("ldk", "#F8D7D1", "#E9C1BA") + floor("room", "#F2E5C1", "#DED0A6")
            + f'<pattern id="{prefix}-hatch" width="3.2" height="3.2" patternUnits="userSpaceOnUse" '
              f'patternTransform="rotate(45)"><rect width="3.2" height="3.2" fill="#F4F4F3"/>'
              f'<line x1="0" y1="0" x2="0" y2="3.2" stroke="#DCDCDA" stroke-width="0.6"/></pattern>'
            + '</defs>')


def car(cx, cy, w=44, l=118):
    """ガレージの車（上から見た線画）。前方が道路側（下）。"""
    x0, y0 = cx - w / 2, cy - l / 2
    return (f'<g class="car">'
            f'<rect x="{x0}" y="{y0}" width="{w}" height="{l}" rx="10"/>'
            f'<path d="M{x0 + 5},{y0 + l * .62} Q{cx},{y0 + l * .58} {x0 + w - 5},{y0 + l * .62} '
            f'L{x0 + w - 3},{y0 + l * .76} Q{cx},{y0 + l * .79} {x0 + 3},{y0 + l * .76} Z"/>'
            f'<path d="M{x0 + 6},{y0 + l * .2} Q{cx},{y0 + l * .17} {x0 + w - 6},{y0 + l * .2} '
            f'L{x0 + w - 5},{y0 + l * .3} Q{cx},{y0 + l * .32} {x0 + 5},{y0 + l * .3} Z"/>'
            f'<rect x="{x0 + 6}" y="{y0 + l * .32}" width="{w - 12}" height="{l * .28}" rx="3"/>'
            f'<rect x="{x0 - 4}" y="{y0 + l * .6}" width="4" height="6" rx="1.5"/>'
            f'<rect x="{x0 + w}" y="{y0 + l * .6}" width="4" height="6" rx="1.5"/>'
            f'</g>')


def zones_1f():
    return "".join([
        _poly("z-room", [(299.6, 236.4), (370, 236.4), (370, 335.6), (318.4, 335.6), (318.4, 352.4), (299.6, 352.4)]),  # 洋室2
        _rect("z-room", 322.4, 359, 396, 451),          # 洋室3
        _rect("z-room", 657.6, 236.4, 795.6, 432.4),    # 洋室1
        _rect("z-store", 322.4, 339, 344.4, 355),       # 収納（洋室2）
        _rect("z-store", 348.4, 340, 370, 356),         # 収納（洋室3）
        _rect("z-store", 683.6, 275, 703, 311.6),       # 収納（洋室1）
        _rect("z-store", 657.6, 435, 679.6, 451.6),     # 収納
        _rect("z-store", 683.6, 435, 731, 451.6),       # 収納（洋室1）
        _poly("z-garage", [(401, 276.6), (487, 276.6), (487, 301.6), (576, 301.6), (576, 449), (401, 449)]),
        _rect("z-wet", 490, 276, 538, 297),             # WC
        car(443, 372),
        _poly("z-circ", [(374, 236.4), (654, 236.4), (654, 271), (396, 271), (396, 338.4), (374, 338.4)]),  # コリドー
        _rect("z-circ", 542, 275, 654, 297),            # 階段
        _rect("z-circ", 580.6, 297, 654, 387.4),        # ホール
        _poly("z-circ", [(580.6, 392), (653, 392), (653, 451.6), (607.6, 451.6), (607.6, 429), (580.6, 429)]),  # ポーチ・玄関
    ])


def zones_2f():
    return "".join([
        _poly("z-ldk", [(297, 236.4), (485, 236.4), (485, 271), (628, 271), (628, 457), (485, 457), (485, 380), (297, 380)]),
        _rect("z-circ", 485, 236.4, 679.4, 271),        # ホール
        _rect("z-circ", 516, 271, 606, 300),            # 階段
        _rect("z-circ", 632, 356, 679.4, 380.6),        # 洗面への通路
        _poly("z-room", [(683.4, 236.4), (763.4, 236.4), (763.4, 249), (780, 249), (780, 236.4), (795.6, 236.4), (795.6, 329), (683.4, 329)]),  # 洋室4
        _rect("z-wet", 632, 275, 679.4, 303.4),         # WC
        _rect("z-wet", 683.4, 333, 731, 397.6),         # 洗面脱衣
        _rect("z-wet", 735, 333, 795.6, 381),           # ランドリー
        _rect("z-wet", 684.4, 400.4, 730.4, 457.6),     # 浴室
        _rect("z-room", 632, 307.4, 679.4, 352),        # 納戸（サービスルーム扱いの色）
        _rect("z-store", 632, 381, 679.4, 394),         # 収納
        _rect("z-store", 632, 397.6, 679.4, 458),       # パントリー
        _rect("z-store", 606, 440, 628, 458),           # 収納（DK）
        _rect("z-wet", 513.4, 382.6, 605, 412.4),       # キッチン
        _rect("z-out", 323.4, 385.4, 485.4, 457),       # バルコニー
        _rect("z-out", 738, 386, 800, 432),             # サービスバルコニー
    ])


def legend(items):
    """items: クラス名、または (クラス名, 表示名)。"""
    lis = "".join(f'<li><i class="lg {c}"></i>{t}</li>' for c, t in
                  ((i, ZONE_LABELS[i]) if isinstance(i, str) else i for i in items))
    return f'<ul class="legend">{lis}</ul>'


PLAN_VB = "268 218 548 272"  # 3フロア共通（同じ縮尺・位置で並ぶように）
BX0, BY0, BX1, BY1 = 292.0, 231.6, 800.4, 463.0  # 建物外形（図面座標）


def plan_1f():
    labels = "".join([
        room("洋室1", 719.9, 349.7, "約21.3帖"),
        room("洋室2", 333.6, 274.0, "約6.3帖"),
        room("洋室3", 361.6, 392.9, "約6.0帖"),
        room("ガレージ", 534.0, 425.0, "約22.8帖", cls="room key"),
        room("ホール", 622.0, 336.0, "約6.7帖"),
        room("コリドー", 545.0, 257.8, "約9.5帖", size=5.2),
        room("ポーチ", 620.0, 418.0, "", size=4.6),
        room("WC", 500.0, 286.5, "", size=4.4),
        room("玄関", 620.0, 446.0, "", size=4.6),
    ]) + plan_context(BX0, BY0, BX1, BY1)
    return load_svg("plan-1f.svg", "p1", PLAN_VB, overlay=hatch("p1") + zones_1f(), labels=labels)


def plan_2f():
    labels = "".join([
        room("リビング", 397.0, 268.0, "約21.6帖", cls="room key"),
        room("DK", 560.5, 352.0, "約20.0帖", cls="room key"),
        room("ホール", 561.6, 253.0, "約5.6帖", size=4.8),
        room("洋室4", 731.0, 286.0, "約7.0帖", "勾配天井"),
        room("WC", 643.7, 288.5, "", size=4.4),
        room("納戸", 656.8, 330.9, "約1.8帖", size=4.6),
        room("洗面脱衣", 710.4, 368.5, "約2.5帖", size=4.4),
        room("ランドリー", 760.3, 373.4, "", size=4.4),
        room("浴室", 708.0, 416.0, "1.25坪", size=4.4),
        room("パントリー", 655.4, 431.0, "約2.5帖", size=4.4),
        room("バルコニー", 403.6, 421.7, "約9.8帖"),
        room("サービス", 767.0, 398.0, "バルコニー", size=3.8),
        '<text class="note" x="318" y="302" font-size="4.8" text-anchor="middle">上部トップライト</text>',
        '<text class="note" x="560" y="321" font-size="4.8" text-anchor="middle">上部吹抜け</text>',
    ]) + plan_context(BX0, BY0, BX1, BY1)
    return load_svg("plan-2f.svg", "p2", PLAN_VB, overlay=hatch("p2") + zones_2f(), labels=labels)


def plan_3f():
    overlay = (
        hatch("p3") +
        '<rect class="zone z-out" x="298.8" y="237.6" width="183.6" height="153"/>'
        '<rect class="zone z-circ" x="486" y="258.6" width="145" height="42"/>'
        '<rect class="parapet" x="298.8" y="237.6" width="183.6" height="153"/>'
        '<rect class="skylight" x="300.6" y="250" width="27" height="38"/>'
        '<rect class="skylight" x="300.6" y="295" width="27" height="40"/>'
        '<rect class="skylight" x="300.6" y="341.6" width="27" height="39.3"/>'
        '<rect class="void" x="486" y="302" width="146" height="108"/>'
        f'<rect class="ghost" x="{BX0}" y="{BY0}" width="{BX1 - BX0}" height="{BY1 - BY0}"/>'
    )
    labels = "".join([
        room("ルーフバルコニー", 405.0, 318.0, "", size=6.2, cls="room key"),
        room("階段室", 539.0, 287.0, "4.24㎡", size=5.2),
        room("吹抜け", 559.0, 350.0, "DK上部", size=5.0),
        '<text class="note" x="314" y="398" font-size="4.8" text-anchor="middle">トップライト</text>',
        '<text class="note" x="559" y="398" font-size="4.8" text-anchor="middle">キャットウォーク</text>',
        room("勾配天井", 727.0, 312.0, "2階 洋室4ほかの上部", size=5.0),
    ]) + plan_context(BX0, BY0, BX1, BY1)
    # 階段室・吹抜けの躯体と、勾配天井部分の外壁だけを残す（2階屋根などの線は省略）
    keep = [(482, 254, 637, 412.6), (675, 240, 785, 386.5)]
    return load_svg("plan-3f.svg", "p3", PLAN_VB, overlay=overlay, labels=labels, clip=keep)


def elev_east():
    drop = [(950, 130, 980, 172), (1030, 148, 1120, 196), (705, 280, 720, 305), (1105, 214, 1116, 236)]
    return load_svg("elev-east.svg", "ee", "601 98 526 270", extra_cls="elev", drop=drop)


def elev_south():
    drop = [(160, 98, 198, 130), (178, 155, 188, 195), (390, 150, 400, 186), (148, 344, 158, 364)]
    return load_svg("elev-south.svg", "es", "151 98 254 270", extra_cls="elev", drop=drop)


# ---------------------------------------------------------------- 略図（周辺）
def area_map(cls="map", detail=True, vb="150 100 960 1080"):
    """位置関係の略図。座標は 1/25000 相当の地図から読み取った概略（縮尺は正確ではない）。"""
    rail = "M905,0 L872,95 L835,190 L800,280 L760,360 L705,448 L645,540 L585,630 L520,735 L455,830 L395,915 L336,996 L255,1100 L170,1280"
    meguro = "M1280,330 L1120,425 L905,560 L770,642 L625,760 L528,826 L420,880 L250,962 L100,1062 L0,1140"
    kan7 = "M20,150 L180,282 L330,410 L392,490 L432,575 L470,690 L520,828 L588,962 L650,1090 L730,1185 L800,1280"
    koma = "M0,560 L180,492 L345,430 L590,312 L800,160 L1010,0"
    park = "M508,402 L652,398 L662,470 L664,575 L512,580 L506,470 Z"
    pond = "M597,492 C612,480 638,486 640,505 C643,525 640,548 628,556 C614,566 600,555 598,538 C596,522 586,505 597,492 Z"
    site = (582, 588)
    out = [f'<svg class="{cls}" viewBox="{vb}" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">',
           '<rect x="0" y="0" width="1280" height="1280" class="m-bg"/>']
    # 細街路の雰囲気（格子）
    for i in range(-20, 40):
        x = i * 38
        out.append(f'<line class="m-street" x1="{x}" y1="0" x2="{x + 420}" y2="1280"/>')
        out.append(f'<line class="m-street" x1="0" y1="{x}" x2="1280" y2="{x - 560}"/>')
    out += [
        f'<path class="m-park" d="{park}"/>', f'<path class="m-pond" d="{pond}"/>',
        f'<path class="m-road" d="{meguro}"/>', f'<path class="m-road" d="{kan7}"/>', f'<path class="m-road" d="{koma}"/>',
        f'<path class="m-rail-b" d="{rail}"/>', f'<path class="m-rail" d="{rail}"/>',
    ]
    # 駅
    for (x, y, name, dx, anchor) in [(760, 360, "学芸大学", 26, "start"), (336, 996, "都立大学", -26, "end")]:
        out.append(f'<rect class="m-sta" x="{x - 15}" y="{y - 7}" width="30" height="14" rx="3" transform="rotate(-57 {x} {y})"/>')
        out.append(f'<text class="m-sta-t" x="{x + dx}" y="{y + 8}" text-anchor="{anchor}">{name}</text>')
    out += [
        '<text class="m-lbl" x="905" y="530" transform="rotate(-31 905 530)">目黒通り</text>',
        '<text class="m-lbl" x="400" y="492" transform="rotate(65 400 492)">環七通り</text>',
        '<text class="m-lbl" x="196" y="520" transform="rotate(-21 196 520)">駒沢通り</text>',
        '<text class="m-lbl m-rail-t" x="852" y="276" transform="rotate(-66 852 276)">東急東横線</text>',
        '<text class="m-park-t" x="585" y="440" text-anchor="middle">碑文谷公園</text>',
        '<text class="m-dir" x="842" y="132" text-anchor="end">至 渋谷</text>',
        '<text class="m-dir" x="250" y="1150">至 横浜</text>',
    ]
    if detail:
        out.append(f'<circle class="m-ring" cx="{site[0]}" cy="{site[1]}" r="150"/>')
    out += [
        f'<circle class="m-site-dot" cx="{site[0]}" cy="{site[1]}" r="9"/>',
        f'<line class="m-site-line" x1="{site[0]}" y1="{site[1]}" x2="{site[0] - 165}" y2="{site[1] + 150}"/>',
        f'<g transform="translate({site[0] - 265},{site[1] + 150})"><rect class="m-site-box" width="150" height="104"/>'
        '<text class="m-site-t" x="75" y="46" text-anchor="middle">Himonya</text>'
        '<text class="m-site-t" x="75" y="76" text-anchor="middle">House</text></g>',
        '</svg>']
    return "".join(out)


def park_illust():
    """碑文谷公園と弁天池のイメージ図（略図）。"""
    return """<svg class="illust" viewBox="0 0 700 760" xmlns="http://www.w3.org/2000/svg">
 <rect width="700" height="760" fill="#e9eee4"/>
 <g fill="#cfdcc4">
  <circle cx="90" cy="90" r="60"/><circle cx="160" cy="60" r="44"/><circle cx="620" cy="120" r="70"/>
  <circle cx="560" cy="60" r="46"/><circle cx="70" cy="560" r="58"/><circle cx="640" cy="560" r="64"/>
  <circle cx="610" cy="660" r="48"/><circle cx="110" cy="660" r="52"/><circle cx="60" cy="320" r="46"/>
 </g>
 <path d="M300,150 C380,110 470,150 480,240 C492,330 500,430 470,520 C440,600 360,630 300,590 C250,555 260,470 240,410 C215,330 220,200 300,150 Z"
  fill="#bcd0d6" stroke="#9fb6bd" stroke-width="2"/>
 <path d="M300,170 C370,135 450,170 460,245" fill="none" stroke="#e8f0f2" stroke-width="2" opacity=".8"/>
 <ellipse cx="365" cy="230" rx="52" ry="36" fill="#d9e2cf" stroke="#a9b89b" stroke-width="2"/>
 <path d="M352,226 h26 M356,220 h18 M358,220 v18 M372,220 v18" stroke="#8b3a2e" stroke-width="3" fill="none"/>
 <path d="M365,266 L372,330" stroke="#b9a98a" stroke-width="5"/>
 <g fill="none" stroke="#9fb6bd" stroke-width="1.6" opacity=".9">
  <path d="M300,420 q20,-8 40,0"/><path d="M380,470 q22,-8 44,0"/><path d="M320,520 q18,-7 36,0"/>
 </g>
 <path d="M395,400 l30,0 l-6,10 l-18,0 z" fill="#f4efe4" stroke="#8a7b5c" stroke-width="1.5"/>
 <g font-family="Noto Sans JP" fill="#4a4640">
  <text x="365" y="194" font-size="17" text-anchor="middle">厳島神社</text>
  <text x="372" y="372" font-size="20" text-anchor="middle" fill="#557782">弁天池</text>
  <text x="410" y="440" font-size="14" text-anchor="middle" fill="#6b6a5a">ボート</text>
  <text x="560" y="300" font-size="16" text-anchor="middle">こども動物広場</text>
  <text x="560" y="322" font-size="13" text-anchor="middle" fill="#7a7466">ポニー乗馬・ふれあい</text>
  <text x="140" y="250" font-size="16" text-anchor="middle">野球場・</text>
  <text x="140" y="272" font-size="16" text-anchor="middle">テニスコート</text>
 </g>
 <g transform="translate(350,700)">
  <path d="M0,-34 C-14,-34 -22,-24 -22,-13 C-22,2 0,22 0,22 C0,22 22,2 22,-13 C22,-24 14,-34 0,-34 Z" fill="#5e5238"/>
  <circle cx="0" cy="-13" r="7" fill="#efe9dc"/>
  <text x="34" y="-6" font-size="17" font-family="Noto Sans JP" fill="#3a3631">Himonya House（公園の南側）</text>
 </g>
 <text x="22" y="748" font-size="12" font-family="Noto Sans JP" fill="#8a857a">※イメージ図（略図）です。</text>
</svg>"""


def rail_diagram():
    """東急東横線の路線図（模式図）。"""
    st = [("横浜", 60), ("自由が丘", 250), ("都立大学", 360), ("学芸大学", 470), ("祐天寺", 560), ("中目黒", 650), ("代官山", 740), ("渋谷", 830)]
    y = 250
    out = ['<svg class="rail" viewBox="0 0 900 470" xmlns="http://www.w3.org/2000/svg">',
           f'<line x1="40" y1="{y}" x2="880" y2="{y}" stroke="#9c8a5e" stroke-width="10" stroke-linecap="round"/>',
           f'<line x1="120" y1="{y}" x2="190" y2="{y}" stroke="#efe9dc" stroke-width="4" stroke-dasharray="6 8"/>']
    for name, x in st:
        big = name in ("学芸大学",)
        r = 17 if big else 11
        fill = "#3a3631" if big else "#efe9dc"
        out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="#3a3631" stroke-width="3"/>')
        out.append(f'<text x="{x}" y="{y + (52 if big else 44)}" font-size="{24 if big else 19}" text-anchor="middle" '
                   f'font-weight="{500 if big else 400}" fill="#3a3631" font-family="Noto Sans JP">{name}</text>')
    # 乗り入れ・乗換
    out += [
        f'<path d="M830,{y} L830,120" stroke="#b9ab89" stroke-width="5" stroke-dasharray="2 9" stroke-linecap="round"/>',
        '<text x="830" y="100" font-size="17" text-anchor="middle" fill="#6b6455" font-family="Noto Sans JP">副都心線 直通</text>',
        '<text x="830" y="78" font-size="15" text-anchor="middle" fill="#8a8273" font-family="Noto Sans JP">新宿三丁目・池袋方面</text>',
        f'<path d="M650,{y} L650,150" stroke="#b9ab89" stroke-width="5" stroke-dasharray="2 9" stroke-linecap="round"/>',
        '<text x="650" y="130" font-size="17" text-anchor="middle" fill="#6b6455" font-family="Noto Sans JP">日比谷線</text>',
        f'<path d="M250,{y} L250,150" stroke="#b9ab89" stroke-width="5" stroke-dasharray="2 9" stroke-linecap="round"/>',
        '<text x="250" y="130" font-size="17" text-anchor="middle" fill="#6b6455" font-family="Noto Sans JP">大井町線</text>',
        '<text x="60" y="130" font-size="17" text-anchor="middle" fill="#6b6455" font-family="Noto Sans JP">みなとみらい線</text>',
        f'<path d="M60,{y} L60,150" stroke="#b9ab89" stroke-width="5" stroke-dasharray="2 9" stroke-linecap="round"/>',
    ]
    # 所要時間の吹き出し
    for x, t in [(830, "約8分"), (250, "約4分"), (60, "約26分")]:
        out.append(f'<rect x="{x - 52}" y="{y + 80}" width="104" height="40" rx="20" fill="#5e5238"/>')
        out.append(f'<text x="{x}" y="{y + 107}" font-size="20" text-anchor="middle" fill="#f3efe6" font-family="Noto Sans JP" font-weight="500">{t}</text>')
    out.append('</svg>')
    return "".join(out)


# ---------------------------------------------------------------- スライド部品
def brand():
    return '<div class="brand"><span>Himonya</span><span>House</span></div>'


def corner(dark=False):
    return f'<div class="corner">{mark("#6f6656" if dark else "#d9d1bf", 1.1, 230, "cornermark")}</div>'


def footer(n, dark=False, dark_right=False):
    return (f'<div class="footer{" on-dark" if dark else ""}"><span>{n} | © 2026 株式会社ランディックス　本資料の無断転載・複製を禁じます。</span></div>'
            f'<div class="co{" on-dark" if dark_right else ""}">株式会社ランディックス</div>')


_STONE = None


def stone_uri():
    """表紙・最終頁の石目（スレート調）テクスチャ。初回に assets/stone.jpg を生成して埋め込む。"""
    global _STONE
    if _STONE:
        return _STONE
    path = os.path.join(ASSETS, "stone.jpg")
    if not os.path.exists(path):
        import numpy as np
        from PIL import Image, ImageFilter
        rng = np.random.default_rng(11)
        w, h = 1600, 900
        acc = np.zeros((h, w), np.float32)
        # 横に流れる層状の濃淡（スレートの目）＋細かな粒
        for cell, amp in [(520, 1.0), (260, .62), (130, .42), (64, .28), (30, .2), (14, .14), (6, .1)]:
            gw, gh = w // cell + 3, max(3, int(h / (cell * .55)) + 3)
            g = Image.fromarray(rng.random((gh, gw)).astype(np.float32), "F")
            acc += amp * np.asarray(g.resize((w, h), Image.BICUBIC), np.float32)
        acc = (acc - acc.mean()) / acc.std()
        grain = rng.normal(0, 1, (h, w)).astype(np.float32)
        lum = 34 + 6.5 * acc + 3.2 * grain
        base = np.stack([lum * 1.0, lum * .975, lum * .945], -1)
        img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(.35))
        img.save(path, quality=84, optimize=True)
    import base64
    _STONE = "data:image/jpeg;base64," + base64.b64encode(open(path, "rb").read()).decode()
    return _STONE


def stone():
    return f'<div class="stone"><img src="{stone_uri()}" width="1600" height="900" alt=""></div>'


def slide(inner, cls=""):
    return f'<section class="slide {cls}">{inner}</section>'


def table(rows, cls="spec"):
    trs = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f'<table class="{cls}">{trs}</table>'


# ---------------------------------------------------------------- 各スライド
def s01_cover():
    return slide(f"""
{stone()}
<div class="cover-frame">
  {mark("#c7b88f", 1.2, 118)}
  <div class="cover-name"><span>Himonya</span><span>House</span></div>
  <div class="cover-addr">5-chome Himonya, Meguro-ku, Tokyo</div>
  <div class="cover-addr-jp">東京都目黒区碑文谷5丁目</div>
</div>
<div class="cover-tag">New Residence ― Completion scheduled for December 2026</div>
<div class="cover-co">株式会社ランディックス</div>
""", "dark cover")


def s02_summary():
    return slide(f"""
<div class="half-dark">
  {corner(dark=True)}
  <h1 class="on-dark big">エグゼクティブ<br>サマリー</h1>
  <div class="cols2 on-dark">
    <p>江戸時代には将軍家の鷹狩りの場でもあったという弁天池を擁する、碑文谷公園。その南側、低層の住まいが静かに連なる碑文谷五丁目に、木造3階建ての新築邸宅「Himonya House」が誕生します。</p>
    <p>最寄りは東急東横線の急行停車駅「学芸大学」駅（徒歩9分※）。渋谷へ約8分、自由が丘へ約4分と、都心と人気の街の双方に近い立地です。</p>
    <p>敷地は南と東の二方向が道路に接する角地。延床面積は約79坪（263.25㎡）。2階には床暖房を備えた約41.6帖のLDKと約9.8帖のバルコニーを、屋上にはルーフバルコニーを設けました。</p>
    <p>1階には約21.3帖の洋室を含む3つの洋室と、約22.8帖のビルトインガレージ。設計住宅性能評価書を取得し、断熱等性能等級6・耐震等級2の性能を備えます。2026年12月完成予定です。</p>
  </div>
  <div class="note-s on-dark">{WALK_NOTE}{TIME_NOTE}</div>
</div>
<div class="half-light">
  {brand()}
  <div class="elev-card">
    {elev_east()}
    <div class="cap">東側立面図（道路側）※設計図書より作成</div>
  </div>
  <div class="kpis">
    <div><b>263.25<small>㎡</small></b><span>延床面積（約79.63坪）</span></div>
    <div><b>41.6<small>帖</small></b><span>LDK（床暖房付き）</span></div>
    <div><b>等級6</b><span>断熱等性能等級</span></div>
    <div><b>22.8<small>帖</small></b><span>ビルトインガレージ</span></div>
  </div>
</div>
{footer(2, dark=True)}
""", "split")


def s03_overview():
    rows = [
        ("アクセス", "東急東横線「学芸大学」駅　徒歩9分※<br>東急東横線「都立大学」駅　徒歩14分※"),
        ("土地面積（㎡）", "175.74（約53.16坪）"),
        ("延床面積（㎡）", "263.25（約79.63坪）　うちガレージ37.68"),
        ("構造", "木造3階建て"),
        ("間取り", "4LDK＋納戸＋パントリー＋ビルトインガレージ"),
        ("完成予定", "2026年12月"),
        ("建蔽率／容積率", "60%（角地等の緩和により80%）／150%"),
        ("用途地域", "第一種低層住居専用地域"),
        ("法令上の制限", "準防火地域／第一種高度地区／最高高さ10m／<br>最低敷地面積70㎡／日影規制"),
    ]
    return slide(f"""
<div class="half-light pad">
  {corner()}
  <div class="kicker">Property Details</div>
  <h1>物件概要</h1>
  <div class="addr">東京都目黒区 碑文谷五丁目</div>
  {table(rows, "spec wide")}
  <div class="note-s">{WALK_NOTE}詳細は「物件概要（詳細）」をご覧ください。</div>
</div>
<div class="half-map">
  {area_map()}
  <div class="map-note">※略図のため、縮尺・道路形状は正確ではありません。</div>
</div>
{footer(3)}
""", "split")


def s04_himonya():
    return slide(f"""
<div class="panel-beige">
  {corner()}
  <div class="kicker">Location Highlights</div>
  <h1>碑文谷</h1>
  <p>「碑文谷（ひもんや）」の地名は、梵字を刻んだ室町時代の石「碑文石」に由来するといわれます。古くは鎌倉街道が通り、早くから開けた土地でした。</p>
  <p>Himonya Houseが建つ碑文谷五丁目は、第一種低層住居専用地域。建物の高さは10mまで、敷地は70㎡以上に保つといったルールにより、ゆとりある低層の街並みが守られています。</p>
  <p>北に碑文谷公園、駅前には商店街、南の目黒通り沿いには大型の商業施設。静けさと日々の利便性が、ほどよい距離感で共存しています。</p>
  <div class="src">出典：目黒区「目黒の地名 碑文谷」ほか</div>
</div>
<div class="panel-white">
  {brand()}
  <div class="kanji-block">
    <div class="kanji">碑文谷</div>
    <div class="kanji-r">HIMONYA<br><span>Meguro, Tokyo</span></div>
  </div>
  <div class="tiles3">
    <div><span class="t-k">用途地域</span><b>第一種低層<br>住居専用地域</b></div>
    <div><span class="t-k">建物の高さ</span><b>最高10m</b><span class="t-s">第一種高度地区</span></div>
    <div><span class="t-k">敷地の広さ</span><b>70㎡以上</b><span class="t-s">最低敷地面積の制限</span></div>
  </div>
</div>
{footer(4)}
""", "split46")


def s05_park():
    return slide(f"""
<div class="half-light pad">
  {corner()}
  <div class="kicker">Location Highlights</div>
  <h1>緑と水辺の住環境</h1>
  <p>敷地の北側には、面積約4.3haの区立碑文谷公園が広がります。園内の弁天池にはボートが浮かび、池の島には厳島神社が祀られています。弁天池は、江戸時代には将軍家の鷹狩りに使われたと伝えられています。</p>
  <p>園内の「こども動物広場」では、ポニーの乗馬やウサギなどの小動物とのふれあいが楽しめます。野球場やテニスコートもあり、散歩から休日の運動まで、日常の延長で使える公園です。</p>
  <ul class="facts">
    <li><b>弁天池のボート</b><span>土・日曜・祝日など（3〜11月）</span></li>
    <li><b>こども動物広場</b><span>ポニー乗馬・小動物とのふれあい</span></li>
    <li><b>スポーツ施設</b><span>野球場・テニスコート・体育館</span></li>
  </ul>
  <div class="src">出典：目黒区「碑文谷公園」、東急「学芸大学エリア」記事。利用条件は変更となる場合があります。</div>
</div>
<div class="half-ill">
  {brand()}
  {park_illust()}
</div>
{footer(5)}
""", "split")


def s06_access():
    return slide(f"""
<div class="acc-left">
  {corner()}
  <div class="kicker">Access</div>
  <h1>アクセス</h1>
  <div class="walk">
    <div><span class="ic">{walker()}</span><b>学芸大学駅</b>徒歩9分※<small>東急東横線（急行停車駅）</small></div>
    <div><span class="ic">{walker()}</span><b>都立大学駅</b>徒歩14分※<small>東急東横線</small></div>
  </div>
  <div class="mini-map">{area_map("map small", detail=False, vb="120 280 960 630")}</div>
  <p class="small-p">学芸大学駅の東西には商店街が広がり、飲食店や生鮮店が軒を連ねます。急行で渋谷へ、各駅停車で中目黒・自由が丘へ。都心への通勤と、週末の街歩きのどちらにも便利です。</p>
</div>
<div class="acc-right">
  {brand()}
  <div class="bar"><span>{train()}</span>学芸大学駅から主要駅への所要時間</div>
  {rail_diagram()}
  <ul class="times">
    <li><b>渋谷</b>約8分（急行）<span>副都心線直通で新宿三丁目・池袋方面へ</span></li>
    <li><b>中目黒</b>2駅<span>東京メトロ日比谷線で六本木・銀座方面へ</span></li>
    <li><b>自由が丘</b>約4分<span>東急大井町線に乗換</span></li>
    <li><b>横浜</b>約26分（急行）<span>みなとみらい線直通</span></li>
  </ul>
  <div class="note-s">{WALK_NOTE}<br>{TIME_NOTE}</div>
</div>
{footer(6)}
""", "acc")


def walker():
    return ('<svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="#3a3631" stroke-width="1.6" '
            'stroke-linecap="round" stroke-linejoin="round"><circle cx="13" cy="4" r="2"/><path d="M11 21l2-6-3-3 1-5 4 3 3 1"/>'
            '<path d="M10 12l-3 2-1 4"/><path d="M13 15l3 6"/></svg>')


def train():
    return ('<svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="#3a3631" stroke-width="1.6" '
            'stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3" width="14" height="14" rx="3"/>'
            '<path d="M5 10h14M9 21l-2 0 2-4M15 21l2 0-2-4"/><circle cx="9" cy="13.5" r="1"/><circle cx="15" cy="13.5" r="1"/></svg>')


def s07_highlights():
    items = [
        ("駅徒歩9分※の第一種低層住居専用地域", "東急東横線の急行停車駅「学芸大学」駅から徒歩9分。碑文谷公園の南側、低層住宅が並ぶ閑静な住宅地"),
        ("南・東の二方向道路に接する角地", "敷地面積175.74㎡（約53坪）。二方向に開かれた角地の計画"),
        ("約41.6帖のLDKとバルコニー", "リビング約21.6帖＋DK約20.0帖。床暖房、上部トップライト、DK上部の吹抜け、約9.8帖のバルコニー"),
        ("屋上のルーフバルコニー", "3階の階段室から出られる屋外スペース。都市の空に開かれた、もうひとつのリビング"),
        ("約22.8帖のビルトインガレージ", "雨の日も濡れずに出入りできる屋内ガレージ。シャッター付き"),
        ("家事を支える水まわり動線", "洗面脱衣室・ランドリールーム・サービスバルコニー・パントリーを2階に集約"),
        ("設計住宅性能評価書を取得", "断熱等性能等級6、一次エネルギー消費量等級5、耐震等級2（倒壊等防止・損傷防止）"),
    ]
    lis = "".join(f'<li><b>{a}</b><span>{b}</span></li>' for a, b in items)
    return slide(f"""
<div class="panel-taupe">
  {corner()}
  <h1 class="on-taupe">物件ハイライト</h1>
  <ul class="checks">{lis}</ul>
</div>
<div class="panel-white hl-right">
  {brand()}
  <div class="figs">
    <div class="fig"><span class="fk">LAND</span><b>175.74<small>㎡</small></b><span class="fs">約53.16坪・角地</span></div>
    <div class="fig"><span class="fk">FLOOR</span><b>263.25<small>㎡</small></b><span class="fs">約79.63坪・木造3階建て</span></div>
    <div class="fig"><span class="fk">LAYOUT</span><b>4LDK</b><span class="fs">＋納戸・パントリー・ガレージ</span></div>
    <div class="fig"><span class="fk">COMPLETION</span><b>2026.12</b><span class="fs">完成予定</span></div>
  </div>
</div>
{footer(7)}
""", "split")


def layout_slide(n, floor, title, svg, side_items, lead, keys=()):
    lis = "".join(f"<li>{x}</li>" for x in side_items)
    return slide(f"""
{corner()}
{brand()}
<div class="kicker k-abs">Layout</div>
<h1 class="h-abs">{title}</h1>
<div class="floor">{floor}</div>
<div class="plan-wrap">{svg}</div>
<div class="plan-side">
  <p>{lead}</p>
  <ul>{lis}</ul>
  <div class="north"><svg viewBox="0 0 60 30" width="60" height="30"><path d="M4 15 H48 M38 6 L52 15 L38 24" fill="none" stroke="#3a3631" stroke-width="2"/></svg><span>N</span></div>
  {legend(keys) if keys else ""}
</div>
<div class="plan-note">※設計図書（2026年7月）をもとに作成した参考図です。家具・建具の表現は省略しています。帖数は1帖＝1.65㎡換算。</div>
{footer(n)}
""", "layout")


def s08_1f():
    return layout_slide(8, "1F", "間取り", plan_1f(), [
        "洋室1　約21.3帖", "洋室2　約6.3帖", "洋室3　約6.0帖", "ビルトインガレージ　約22.8帖",
        "ホール約6.7帖・コリドー約9.5帖", "WC・収納・玄関収納"],
        "道路側にガレージと玄関。奥に、約21.3帖のゆとりある洋室1を配置しました。",
        ["z-room", "z-wet", "z-store"])


def s09_2f():
    return layout_slide(9, "2F", "間取り", plan_2f(), [
        "リビング　約21.6帖", "ダイニングキッチン　約20.0帖", "バルコニー　約9.8帖",
        "洋室4　約7.0帖（勾配天井）", "洗面脱衣・ランドリー・浴室（1.25坪）", "パントリー約2.5帖・納戸約1.8帖・WC"],
        "フロアの約半分を占めるLDK。床暖房を備え、リビング上部にはトップライトを設けています。",
        ["z-ldk", ("z-room", "洋室・納戸"), ("z-wet", "水まわり・キッチン"), ("z-store", "パントリー・収納"), "z-out"])


def s10_3f():
    return layout_slide(10, "3F / Roof", "間取り", plan_3f(), [
        "階段室　4.24㎡", "ルーフバルコニー", "DK上部の吹抜け・キャットウォーク", "トップライト（リビング上部）"],
        "階段室から屋上のルーフバルコニーへ。DKの上部は吹抜けとし、縦に開かれた空間をつくります。",
        [("z-out", "ルーフバルコニー"), ("lg-void", "吹抜け"), ("lg-sky", "トップライト")])


def s11_elev():
    return slide(f"""
{corner()}
{brand()}
<div class="kicker k-abs">Exterior</div>
<h1 class="h-abs">外観</h1>
<div class="elevs">
  <figure class="e-south">{elev_south()}<figcaption>南側立面図</figcaption></figure>
  <figure class="e-east">{elev_east()}<figcaption>東側立面図（道路側）</figcaption></figure>
</div>
<div class="elev-text">
  <div><b>屋根</b>ガルバリウム鋼板 縦ハゼ葺き（一部フラットルーフ）</div>
  <div><b>外壁</b>窯業系サイディング（通気工法）</div>
  <div><b>最高高さ</b>8.82m（木造3階建て）</div>
  <div><b>窓</b>YKK AP「APW330」「エピソードII NEO」防火仕様</div>
</div>
<div class="plan-note">※設計図書（立面図 2026年6月）より作成した線画です。色・素材感は実物と異なります。仕様は変更となる場合があります。</div>
{footer(11)}
""", "layout")


def s12_perf():
    def gauge(label, sub, val, mx, desc):
        cells = "".join(f'<i class="{"on" if i < val else ""}"></i>' for i in range(mx))
        return (f'<div class="gauge"><div class="g-head"><b>{label}</b><span>{sub}</span></div>'
                f'<div class="g-val"><em>等級{val}</em><small>／最高等級{mx}</small></div>'
                f'<div class="g-bar">{cells}</div><p>{desc}</p></div>')
    return slide(f"""
<div class="half-light pad">
  {corner()}
  <div class="kicker">Performance</div>
  <h1>住宅性能評価</h1>
  <p>国の「日本住宅性能表示基準」に基づき、第三者機関による設計住宅性能評価書を取得しています（2026年7月28日交付・ハウスプラス住宅保証株式会社）。</p>
  <div class="perf-sub">
    <div><b>UA値 0.46</b><span>外皮平均熱貫流率（W/㎡K）<br>6地域・等級6の基準値0.46以下</span></div>
    <div><b>143.8 GJ</b><span>設計一次エネルギー消費量／年<br>（基準一次エネルギー消費量 170.9 GJ）</span></div>
  </div>
  <div class="perf-ground"><b>地盤・基礎</b>スクリューウエイト貫入試験による地盤調査のうえ、WINPILE工法による地盤補強を実施。基礎は鉄筋コンクリート造のべた基礎です。</div>
</div>
<div class="half-beige gauges">
  {brand()}
  {gauge("断熱等性能等級", "外壁・窓等の断熱性能", 6, 7, "熱損失等の著しい削減のための対策が講じられている")}
  {gauge("一次エネルギー消費量等級", "設備を含む省エネ性能", 5, 6, "一次エネルギー消費量のより大きな削減のための対策が講じられている")}
  {gauge("耐震等級（倒壊等防止）", "構造躯体の倒壊等のしにくさ", 2, 3, "数百年に一度程度の地震力の1.25倍の力に対して倒壊・崩壊等しない程度")}
  {gauge("耐震等級（損傷防止）", "構造躯体の損傷のしにくさ", 2, 3, "数十年に一度程度の地震力の1.25倍の力に対して損傷を生じない程度")}
</div>
{footer(12)}
""", "split")


def s13_spec():
    specs = [
        ("床暖房", "LDK（約41.6帖）にガス温水式床暖房。足元からやわらかく暖めます"),
        ("給湯", "潜熱回収型ガス給湯器「エコジョーズ」24号（床暖房兼用）・無線LAN対応リモコン"),
        ("浴室", "1.25坪のユニットバス。お湯が冷めにくい高断熱浴槽（LIXIL サーモバスS）"),
        ("水まわり", "節湯水栓／洗面脱衣室とランドリールームを分けた間取り"),
        ("窓", "YKK AP 樹脂窓「APW330」・アルミ樹脂複合窓「エピソードII NEO」（防火仕様）"),
        ("断熱", "高性能グラスウール<br>天井 厚250mm（熱抵抗値7.1）<br>壁 厚105mm（熱抵抗値3.3）"),
        ("構造", "木造軸組工法・45分準耐火構造／べた基礎"),
        ("ガレージ", "約22.8帖のビルトインガレージ。ワイドタイプの防火シャッター（文化シヤッター）"),
    ]
    cells = "".join(f'<div class="sp"><b>{a}</b><span>{b}</span></div>' for a, b in specs)
    return slide(f"""
{corner()}
{brand()}
<div class="kicker k-abs">Specifications</div>
<h1 class="h-abs">主な設備・仕様</h1>
<div class="spec-grid">{cells}</div>
<div class="plan-note">※設計図書・各メーカー資料（2026年5〜7月）に基づきます。仕様・メーカーは同等品に変更となる場合があります。</div>
{footer(13)}
""", "layout")


def s14_detail():
    left = [
        ("所在地（地番）", "東京都目黒区碑文谷五丁目40番5の一部<br><small>住居表示未定</small>"),
        ("交通", "東急東横線「学芸大学」駅 徒歩9分※<br>東急東横線「都立大学」駅 徒歩14分※"),
        ("土地面積", "175.74㎡（約53.16坪）<small>建築確認上の敷地面積</small>"),
        ("延床面積", "263.25㎡（約79.63坪）<br><small>1階132.80㎡／2階119.90㎡／3階10.55㎡（うちガレージ37.68㎡）</small>"),
        ("建築面積", "136.92㎡"),
        ("構造・規模", "木造3階建て（45分準耐火構造）"),
        ("間取り", "4LDK＋納戸＋パントリー＋ビルトインガレージ"),
        ("完成予定", "2026年12月（工事完了予定日：2026年12月30日）"),
        ("引渡し", "相談"),
        ("価格", "お問い合わせください"),
    ]
    right = [
        ("用途地域", "第一種低層住居専用地域"),
        ("建蔽率／容積率", "60%（角地・準防火地域内の準耐火建築物による緩和で80%）／150%"),
        ("その他の制限", "準防火地域、第一種高度地区、最高高さ10m、日影規制（4h/2.5h・1.5m）、最低敷地面積70㎡、宅地造成等工事規制区域"),
        ("接道", "南側・東側：私道（建築基準法第42条第2項道路）幅員4.0m<br><small>セットバック済み</small>"),
        ("設備", "都市ガス・上水道・公共下水"),
        ("建築確認番号", "第GAI建築確認00-2600269号（2026年7月29日）"),
        ("住宅性能評価", "設計住宅性能評価書 取得（2026年7月28日）"),
        ("設計／施工", "INTO一級建築士事務所／株式会社TATE-YA"),
        ("取引態様", "販売提携（仲介）"),
    ]
    return slide(f"""
{corner()}
{brand()}
<div class="kicker k-abs">Property Details</div>
<h1 class="h-abs">物件概要（詳細）</h1>
<div class="detail">
  {table(left, "spec dense")}
  {table(right, "spec dense")}
</div>
<div class="plan-note">{WALK_NOTE}面積・数値は建築確認申請図書等（2026年7月）に基づきます。図面と現況が異なる場合は現況を優先します。</div>
{footer(14)}
""", "layout")


def s15_contact():
    return slide(f"""
{stone()}
<div class="contact">
  <h1 class="on-dark">Himonya Houseについての<br>お問い合わせ</h1>
  <div class="person">
    <div class="p-co">株式会社ランディックス</div>
    <div class="p-name">古山<span class="p-kana">こやま</span></div>
    <div class="p-line"><span>TEL</span><i>{esc(CONTACT.get("tel", ""))}</i></div>
    <div class="p-line"><span>E-mail</span><i>{esc(CONTACT.get("email", ""))}</i></div>
  </div>
</div>
<div class="corner-r">{mark("#5c5548", 1.0, 420, "bigmark")}</div>
<div class="disclaimer">本資料は物件の概要をご紹介するためのものであり、契約条件を示すものではありません。掲載の図面・面積・仕様は設計図書（2026年5〜7月時点）に基づくもので、今後変更となる場合があります。徒歩分数は80m＝1分で算出した概算、所要時間は日中平常時の目安です。周辺施設の情報は2026年12月時点のもので、変更となる場合があります。© 2026 株式会社ランディックス　本資料の無断転載・複製を禁じます。</div>
""", "dark contact-s")


SLIDES = [s01_cover, s02_summary, s03_overview, s04_himonya, s05_park, s06_access, s07_highlights,
          s08_1f, s09_2f, s10_3f, s11_elev, s12_perf, s13_spec, s14_detail, s15_contact]


def css():
    f = FONT_DIR
    return open(os.path.join(HERE, "deck.css"), encoding="utf-8").read().replace("{{FONT_DIR}}", f)


def build_html():
    body = "\n".join(fn() for fn in SLIDES)
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><title>Himonya House 物件紹介資料</title>
<style>{css()}</style></head><body>
{body}
</body></html>"""


def main():
    os.makedirs(os.path.join(DIST, "preview"), exist_ok=True)
    out = os.path.join(DIST, "private") if CONTACT else DIST
    os.makedirs(out, exist_ok=True)
    html = build_html()
    path = os.path.join(out, "himonya-house.html")
    open(path, "w", encoding="utf-8").write(html)
    pdf = os.path.join(out, "Himonya_House_物件紹介資料.pdf")
    subprocess.run(["node", os.path.join(HERE, "render.js"), path, pdf, os.path.join(DIST, "preview")], check=True)
    print("wrote", pdf)


if __name__ == "__main__":
    sys.exit(main())
