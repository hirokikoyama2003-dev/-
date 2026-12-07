"""売地マイソク（A4横・Word）— 新町3／深沢6をベースに、代田の街のイメージで構成。

広告の定石に合わせた構成（v3）:
  ・視線はZ型（左上→右上→左下→右下）。左上にメイン写真＋メインキャッチ、右下の終点は帯の電話番号。
  ・写真は「メイン1枚を大きく＋サブ写真」。枚数を絞り、全写真にキャプション。
  ・写真枠ごとに入れるものを決め（キャプションに表示）、同じ画像を2回使わない。間取り図は Floor plan 欄だけ。
  ・文字はキャッチ／見出し／本文の3段階で大きさに差をつける。

参考の docx と同じく、図形・テキストボックス・図をページ上に配置する方式。
位置はすべて「ページ基準」の固定値で、アンカーも固定しているので、入力しても他の要素はずれない。
使い方: python3 gen_docx.py 素材フォルダ 出力.docx [物件データ.json]
  素材フォルダ: 区画図.jpg / 帯_桜新町本店.jpg / ume.png
  物件データ（省略可）: 入れた項目だけ埋める（無ければ空欄のテンプレート）。
    値の先頭に「?」を付けると「要確認」の印が付く：白地では黄色のマーカー、濃い緑の上では黄色の太い下線。
    （概算や未確認の値の目印。確認できたら Word でマーカー／下線を外す）
    例は tools/物件データ_記入例.json
"""
import os, sys, zipfile, datetime, json
from xml.sax.saxutils import escape
from PIL import Image

ASSETS, OUT = sys.argv[1], sys.argv[2]
DATA = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else {}


def val(v, default):
    """物件データの値 → (文字, マーカー有無)。値が無ければ空欄（default）"""
    if v is None or v == "":
        return default, False
    v = str(v)
    return (v[1:], True) if v.startswith("?") else (v, False)


def get(path, default):
    d = DATA
    for k in path:
        try:
            d = d[k]
        except (KeyError, IndexError, TypeError):
            return default, False
    return val(d, default)
EMU, TW = 914400, 1440


def e(v):
    return int(round(v * EMU))


def tw(v):
    return int(round(v * TW))


# ---- 書体（両方の見本と同じ HGP明朝E）----
JP, EN = "HGP明朝E", "Times New Roman"
# ---- 代田の配色：羽根木公園・北沢川緑道のみどり／梅／細い金 ----
GREEN_DK, GREEN, GREEN_MID, GREEN_LT = "1F3A2D", "2F5641", "4A7360", "EAF0EB"
IVORY, GOLD, GOLD_LT, PLUM = "F6F2E7", "B99A5B", "E3CF9B", "A8354F"
INK, MUTED, FRAME = "262626", "5F5F5F", "D9D9D9"
S = "　"  # 全角スペース（記入欄）


def blank(n):
    return S * n


W, H = 11.693, 8.268                     # A4横
band_w, band_h = Image.open(os.path.join(ASSETS, "帯_桜新町本店.jpg")).size
BAND_H = W * band_h / band_w
BAND_Y = H - BAND_H

# ================= XML helpers =================
_id = [0]


def nid():
    _id[0] += 1
    return _id[0]


LIGHT = (IVORY, GOLD_LT)   # 濃い緑の上の文字：要確認の印はマーカーだと読めないので黄色の太い下線にする


def rpr(font=JP, pt=8, color=INK, bold=False, italic=False, spacing=0, hl=False):
    return (f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{JP}" w:cs="{font}"/>'
            + ('<w:b/><w:bCs/>' if bold else '') + ('<w:i/><w:iCs/>' if italic else '')
            + f'<w:color w:val="{color}"/>' + (f'<w:spacing w:val="{spacing}"/>' if spacing else '')
            + (('<w:u w:val="thick" w:color="FFD700"/>' if color in LIGHT else '<w:highlight w:val="yellow"/>') if hl else '')
            + f'<w:sz w:val="{int(round(pt * 2))}"/><w:szCs w:val="{int(round(pt * 2))}"/></w:rPr>')


def run(text, **kw):
    if text == "\t":
        return f'<w:r>{rpr(**kw)}<w:tab/></w:r>'
    return f'<w:r>{rpr(**kw)}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def para(runs, jc="left", before=0, after=0, mark=None, line=None, tabs=""):
    """行間は「固定値」（最大文字サイズ×1.25）。HGP明朝E等を「1行」にすると行が広がり、枠からはみ出すため。"""
    mark = mark or (runs[0][1] if runs else {})
    top = max([k.get("pt", 8) for _, k in runs] + [mark.get("pt", 8)])
    line = line or int(round(top * 1.25 * 20))
    body = "".join(run(t, **k) for t, k in runs)
    return (f'<w:p><w:pPr>{tabs}<w:snapToGrid w:val="0"/><w:spacing w:before="{int(before * 20)}" '
            f'w:after="{int(after * 20)}" w:line="{line}" w:lineRule="exact"/><w:jc w:val="{jc}"/>'
            f'{rpr(**mark)}</w:pPr>{body}</w:p>')


def anchor(x, y, w, h, name, graphic, descr=""):
    i = nid()
    d = f' descr="{escape(descr, {chr(34): "&quot;"})}"' if descr else ''
    return (f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{1000 + i}" '
            f'behindDoc="0" locked="1" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{e(x)}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{e(y)}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{e(w)}" cy="{e(h)}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
            f'<wp:docPr id="{i}" name="{escape(name)}"{d}/><wp:cNvGraphicFramePr/>{graphic}</wp:anchor>'), i


def solid(c, alpha=None):
    a = f'<a:alpha val="{alpha}"/>' if alpha is not None else ''
    return f'<a:solidFill><a:srgbClr val="{c}">{a}</a:srgbClr></a:solidFill>'


def grad(stops, ang):
    gs = "".join(f'<a:gs pos="{p}"><a:srgbClr val="{c}"/></a:gs>' for p, c in stops)
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{gs}</a:gsLst><a:lin ang="{ang}" scaled="0"/></a:gradFill>'


def line_xml(color=None, pt=0.75):
    if not color:
        return '<a:ln><a:noFill/></a:ln>'
    return f'<a:ln w="{int(pt * 12700)}">{solid(color)}</a:ln>'


TXBOX_ATTR = ' txBox="1"'


def shape(x, y, w, h, name, fill=None, content=None, inset=0.0, anchor_v="t", ln=None, ln_pt=0.75,
          geom="rect", effects="", descr=""):
    """図形（content があればテキストボックス）。"""
    txbx = f'<wps:txbx><w:txbxContent>{content}</w:txbxContent></wps:txbx>' if content is not None else ''
    ins = e(inset)
    attr = TXBOX_ATTR if (content is not None and not fill and not ln) else ""
    g = ('<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
         '<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><wps:wsp>'
         f'<wps:cNvSpPr{attr}/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{e(w)}" cy="{e(h)}"/></a:xfrm>'
         f'<a:prstGeom prst="{geom}"><a:avLst/></a:prstGeom>{fill or "<a:noFill/>"}{line_xml(ln, ln_pt)}{effects}</wps:spPr>'
         f'{txbx}<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="{ins}" tIns="{ins}" rIns="{ins}" bIns="{ins}" '
         f'anchor="{anchor_v}" anchorCtr="0" upright="1"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic>')
    a, _ = anchor(x, y, w, h, name, g, descr)
    return f'<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>{a}</w:drawing></mc:Choice></mc:AlternateContent></w:r>'


IMAGES = []  # (rid, filename-in-zip, source path)


def picture(x, y, w, h, name, src, descr):
    rid = f"rIdImg{len(IMAGES) + 1}"
    ext = os.path.splitext(src)[1].lower().replace(".jpg", ".jpeg")
    IMAGES.append((rid, f"media/image{len(IMAGES) + 1}{ext}", src))
    pid = _id[0] + 1
    g = ('<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
         '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
         '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
         f'<pic:nvPicPr><pic:cNvPr id="{pid}" name="{escape(name)}"/><pic:cNvPicPr><a:picLocks noChangeAspect="1"/></pic:cNvPicPr></pic:nvPicPr>'
         f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
         f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{e(w)}" cy="{e(h)}"/></a:xfrm>'
         '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>')
    a, _ = anchor(x, y, w, h, name, g, descr)
    return f'<w:r><w:drawing>{a}</w:drawing></w:r>'


UME = os.path.join(ASSETS, "ume.png")
R = []


def heading(x, y, text, name, w=2.4):
    """梅マーク＋英字見出し（新町3の「■ Land plan」を代田仕様に）"""
    R.append(picture(x, y + 0.03, 0.22, 0.22, f"梅マーク_{name}", UME, "梅の花のマーク（羽根木公園の梅にちなむ）"))
    R.append(shape(x + 0.28, y, w, 0.28, f"見出し_{name}", None,
                   para([(text, dict(font=EN, pt=14, color=GREEN_DK))]), anchor_v="ctr"))


def caption(x, y, w, h, name, text):
    """写真キャプション（白ラベル）。初期値はその枠に入れる写真の種類。実際の内容に書き換える（例：羽根木公園（約480ｍ））"""
    cw, ch = (1.55 if w > 4 else min(1.35, w - 0.12)), 0.20   # メイン写真は撮影時期なども入る長さ
    R.append(shape(x + w - cw - 0.06, y + h - ch - 0.06, cw, ch, "キャプション_" + name, solid("FFFFFF", 82000),
                   para([(text, dict(pt=7))], jc="center"), anchor_v="ctr"))


# ================= 上段：メイン写真1枚（大）＋サブ写真4枚 =================
# 写真は「主役1枚を大きく、残りは補足」。全枠ほぼ同じ横長比（約2.2：1）で揃える。
# 枠ごとに入れるものを決めておき（キャプションの初期値）、同じ画像を2か所に使わない。
TOP_H, G = 2.62, 0.03
HERO_W = round(W / 2, 3)
ROLES = ["現地写真", "前面道路", "街並み", "外観パース（参考プラン）", "最寄り駅"]
PHOTOS = [("写真枠1_メイン", 0, 0, HERO_W, TOP_H, ROLES[0])]
gx = HERO_W + G
cw = (W - gx - G) / 2
ch = (TOP_H - G) / 2
for r in range(2):
    for c in range(2):
        k = 1 + r * 2 + c
        PHOTOS.append((f"写真枠{k + 1}", gx + c * (cw + G), r * (ch + G), cw, ch, ROLES[k]))


def photo_descr(role):
    return (f"写真枠（{role}）：図形の塗りつぶし→図 で写真を挿入（トリミング→塗りつぶし で位置調整）。"
            "ほかの枠と同じ写真は使わない。間取り図は Floor plan 欄だけ")


for n, x, y, w, h, role in PHOTOS:
    R.append(shape(x, y, w, h, n, solid(FRAME), descr=photo_descr(role)))
for n, x, y, w, h, role in PHOTOS:
    caption(x, y, w, h, n, role)
def opt_runs(path, style):
    """値があればそのラン、無ければ空（段落記号の書式だけ）"""
    t, h = get(path, "")
    return [(t, dict(style, hl=h))] if t else []


# メインキャッチ（写真の上に重ねる。住所ではなく「暮らしの魅力」を一文で）
MC_Y, MC_H, MC_W = TOP_H - 0.64, 0.52, 4.15
R.append(shape(0, MC_Y, MC_W, MC_H, "メインキャッチ_帯", solid(GREEN_DK, 80000)))
R.append(shape(0, MC_Y, MC_W, 0.012, "メインキャッチ_金線", solid(GOLD)))
R.append(shape(0.22, MC_Y, MC_W - 0.30, MC_H, "メインキャッチ", None,
               para(opt_runs(["メインキャッチ"], dict(pt=18, color=IVORY)), mark=dict(pt=18, color=IVORY)), anchor_v="ctr"))

# ================= タイトル帯（深い緑＋細い金の内枠） =================
TY, TH = 2.65, 0.82
R.append(shape(0, TY, W, TH, "タイトル帯", grad([(0, "2F5641"), (100000, "1A3226")], 5400000)))
R.append(shape(0.08, TY + 0.06, W - 0.16, TH - 0.12, "タイトル帯_金枠", None, ln=GOLD, ln_pt=0.75))
t, h = get(["物件名"], "")
R.append(shape(0.30, TY + 0.06, 4.30, 0.48, "物件名", None,
               para([(t if t else blank(7), dict(pt=24, color=IVORY, hl=h)),
                     (("　" if t else "") + "売地", dict(pt=24, color=IVORY))]), anchor_v="ctr"))
R.append(shape(0.32, TY + 0.52, 4.30, 0.22, "物件名_英字", None,
               para([(get(["英字"], "-" + blank(9) + "LAND-")[0], dict(font=EN, pt=10, color=GOLD_LT, italic=True, spacing=20))]),
               anchor_v="ctr"))
R.append(shape(4.72, TY + 0.28, 0.86, 0.27, "販売価格_ラベル", None,
               para([("販売価格", dict(pt=9.5, color=IVORY))], jc="center"), anchor_v="ctr", ln=IVORY, ln_pt=0.75))
R.append(shape(5.66, TY + 0.03, 2.70, 0.56, "販売価格", None,
               para([(get(["販売価格"], blank(5))[0], dict(font=EN, pt=30, color=GOLD_LT, hl=get(["販売価格"], "")[1])),
                     ("万円", dict(pt=14, color=IVORY))],
                    mark=dict(font=EN, pt=30, color=GOLD_LT)), anchor_v="ctr"))
R.append(shape(5.66, TY + 0.57, 2.70, 0.19, "坪単価", None,
               para([("（坪単価　約", dict(pt=7.5, color=IVORY)),
                     (get(["坪単価"], blank(4))[0], dict(pt=7.5, color=IVORY, hl=get(["坪単価"], "")[1])),
                     ("万円）", dict(pt=7.5, color=IVORY))]), anchor_v="ctr"))
R.append(shape(8.46, TY + 0.13, 0.56, 0.56, "ACCESS丸", solid(IVORY),
               para([("ACCESS", dict(font=EN, pt=7, color=GREEN_DK))], jc="center"), anchor_v="ctr", geom="ellipse"))
acc = []
for i in range(2):
    ln_, _ = get(["駅", i, 0], blank(4) + "線")
    st_, _ = get(["駅", i, 1], blank(4))
    mi_, mh_ = get(["駅", i, 2], blank(2))
    acc.append(para([(ln_, dict(pt=8, color=IVORY)),
                     ("「" + st_ + "」", dict(pt=13, color=IVORY)),
                     ("駅徒歩", dict(pt=8, color=IVORY)),
                     (mi_, dict(font=EN, pt=13, color=GOLD_LT, hl=mh_)),
                     ("分", dict(pt=8, color=IVORY))], line=int(13 * 1.3 * 20), before=(2 if i else 0)))
R.append(shape(9.10, TY + 0.10, 2.48, 0.62, "ACCESS_駅", None, "".join(acc), anchor_v="ctr"))

# ================= 下段 =================
Y0 = 3.55
# --- 列A：キャッチ×3（新町3）＋ Life information ---
AX, AW = 0.20, 2.85
for i in range(3):
    y = Y0 + 0.02 + i * 0.47
    R.append(shape(AX, y, AW, 0.40, f"キャッチ枠{i + 1}",
                   grad([(0, GREEN_DK), (50000, GREEN_MID), (100000, GREEN_DK)], 0)))
    R.append(shape(AX + 0.03, y + 0.04, 0.38, 0.32, f"POINT{i + 1}", None,
                   para([("POINT", dict(font=EN, pt=5.5, color=GOLD_LT, spacing=10))], jc="center")
                   + para([(f"{i + 1:02d}", dict(font=EN, pt=11, color=GOLD_LT))], jc="center"), anchor_v="ctr"))
    R.append(shape(AX + 0.44, y + 0.07, 0.01, 0.26, f"POINT{i + 1}_区切り", solid(GOLD_LT)))
    # 1行（約14字）が理想。2行になっても枠に収まるよう行間は固定13pt
    R.append(shape(AX + 0.50, y, AW - 0.53, 0.40, f"キャッチ{i + 1}", None,
                   para(opt_runs(["キャッチ", i], dict(pt=11.5, color=IVORY)), mark=dict(pt=11.5, color=IVORY), line=260),
                   anchor_v="ctr"))
heading(AX, 4.97, "Life information", "LifeInformation")
TAB = f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{tw(AW) - 10}"/></w:tabs>'
life = []
for i in range(6):
    nm, nh = get(["Life", i, 0], blank(8))
    ds, dh = get(["Life", i, 1], "約" + blank(3) + "ｍ（徒歩" + blank(2) + "分）")
    life.append(para([("◆", dict(pt=8, color=GREEN)), (nm, dict(pt=8, hl=nh)), ("\t", dict(pt=8, color=MUTED)),
                      (ds, dict(pt=8, hl=dh))],
                     mark=dict(pt=8), line=int(0.222 * 72 * 20), tabs=TAB))
life.append(para([("※徒歩分数は道路距離80ｍ＝1分で換算（1分未満切上げ）", dict(pt=6, color=MUTED))], before=2))
R.append(shape(AX, 5.28, AW, 1.62, "LifeInformation_一覧", None, "".join(life)))

# --- 列B：Land plan（区画図） ---
BX, BW = 3.25, 2.15
heading(BX, Y0, "Land plan", "LandPlan")
pw, ph = Image.open(os.path.join(ASSETS, "区画図.jpg")).size
PH_ = BW * ph / pw
R.append(picture(BX, 3.90, BW, PH_, "区画図", os.path.join(ASSETS, "区画図.jpg"),
                 "区画図（土地面積137.41㎡、間口7.07m、西側約4.0m公道）"))

# --- 列C：Floor plan（参考プラン：作成中のため空き枠） ---
CX, CW = 5.62, 3.93
heading(CX, Y0, "Floor plan", "FloorPlan")
R.append(shape(CX, 3.86, CW, 0.34, "プラン_間取り", None,
               para([(blank(1), dict(font=EN, pt=22, color=PLUM)), ("LDK＋", dict(pt=12)), (blank(8), dict(pt=12))],
                    mark=dict(pt=12)), anchor_v="ctr"))
R.append(shape(CX, 4.20, CW, 0.26, "プラン_延床面積", None,
               para([("延床面積　", dict(pt=10)), (blank(4), dict(font=EN, pt=14, color=PLUM)),
                     ("㎡（約", dict(pt=10)), (blank(3), dict(font=EN, pt=14, color=PLUM)), ("坪）", dict(pt=10))]),
               anchor_v="ctr"))
R.append(shape(CX, 4.50, CW, 2.04, "間取り図枠", None, ln="BFBFBF", ln_pt=0.5,
               descr="間取り図（参考プラン）を挿入する枠。間取り図はこの枠だけに載せる（上段・右列の写真枠には入れない）"))
note = [para([("※本プランは参考プラン（一例）であり、採用するか否かは購入者の自由です。", dict(pt=6.5, color=MUTED))]),
        para([("　建物の建築代金：" + blank(4) + "万円（税込）　その他必要な費用：" + blank(8), dict(pt=6.5, color=MUTED))])]
R.append(shape(CX, 6.58, CW, 0.28, "参考プラン_注記", None, "".join(note)))

# --- 列D：学区＋周辺写真×2（Life information に載せた施設。約3：2） ---
DX, DW = 9.68, W - 0.20 - 9.68
R.append(shape(DX, 3.57, 0.32, 0.62, "学区_ラベル", solid(GREEN),
               para([("学", dict(pt=8.5, color=IVORY))], jc="center") + para([("区", dict(pt=8.5, color=IVORY))], jc="center"),
               anchor_v="ctr"))
R.append(shape(DX + 0.32, 3.57, DW - 0.32, 0.62, "学区", solid(GREEN_LT),
               "".join(para([(get(["学区", k, 0], blank(3) + kind)[0] + "まで徒歩", dict(pt=7.5)),
                              (get(["学区", k, 1], blank(1))[0], dict(pt=7.5, hl=get(["学区", k, 1], "")[1])),
                              ("分", dict(pt=7.5))], before=3 if k else 0)
                       for k, kind in enumerate(["小学校", "中学校"])),
               inset=0.05, anchor_v="ctr"))
AY0, AY1, AG = 4.25, 6.86, 0.06
AH = (AY1 - AY0 - AG) / 2
for i in range(2):
    y = AY0 + i * (AH + AG)
    R.append(shape(DX, y, DW, AH, f"周辺写真枠{i + 1}", solid(FRAME), descr=photo_descr("周辺施設")))
    caption(DX, y, DW, AH, f"周辺写真枠{i + 1}", "周辺施設")

# ================= 物件概要（新町3式：帯の上に横並び） =================
R.append(shape(0.20, 6.93, W - 0.40, 0.012, "物件概要_罫線", solid(GOLD)))
ITEMS = [("所在", 6), ("地目", 2), ("権利", 3), ("土地面積", None), ("私道負担", 3), ("用途地域", 6),
         ("建ぺい率", "％"), ("容積率", "％"), ("防火指定", 3), ("高度地区", 4), ("その他制限", 3),
         ("接道状況", 7), ("セットバック", 2), ("建築条件", 2), ("現況", 2), ("設備", 6), ("引渡し", 3),
         ("取引態様", 2), ("取引条件の有効期限", 5)]
gai = [("【物件概要】", dict(pt=7.5, color=GREEN_DK))]
for k, v in ITEMS:
    if v is None:
        dflt = blank(4) + "㎡（約" + blank(3) + "坪）"
    elif v == "％":
        dflt = blank(2) + "％"
    else:
        dflt = blank(v)
    t, h = get(["物件概要", k], dflt)
    gai += [("■", dict(pt=7.5, color=GREEN)), (f"{k}／", dict(pt=7.5)), (t, dict(pt=7.5, hl=h)), ("　", dict(pt=7.5))]
R.append(shape(0.20, 6.96, W - 0.40, BAND_Y - 6.98, "物件概要", None,
               para(gai, line=200) + para([("※図面と現況が異なる場合は現況を優先とさせていただきます。", dict(pt=7))], line=180),
               anchor_v="t"))

# ================= 帯（桜新町本店） =================
R.append(picture(0, BAND_Y, W, BAND_H, "帯_桜新町本店", os.path.join(ASSETS, "帯_桜新町本店.jpg"),
                 "帯（株式会社ランディックス 桜新町本店）"))

# ================= パッケージ =================
NS = ('xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
      'xmlns:o="urn:schemas-microsoft-com:office:office" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
      'xmlns:v="urn:schemas-microsoft-com:vml" '
      'xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:w10="urn:schemas-microsoft-com:office:word" '
      'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
      'xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" '
      'xmlns:wpi="http://schemas.microsoft.com/office/word/2010/wordprocessingInk" '
      'xmlns:wne="http://schemas.microsoft.com/office/word/2006/wordml" '
      'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
      'mc:Ignorable="w14 wp14"')

DOC = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS}><w:body>'
       '<w:p><w:pPr><w:snapToGrid w:val="0"/><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>'
       '<w:rPr><w:sz w:val="2"/></w:rPr></w:pPr>' + "".join(R) + '</w:p>'
       '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
       '<w:pgMar w:top="567" w:right="567" w:bottom="567" w:left="567" w:header="0" w:footer="0" w:gutter="0"/>'
       '<w:cols w:space="425"/><w:docGrid w:linePitch="360"/></w:sectPr></w:body></w:document>')

STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{JP}" w:eastAsia="{JP}" w:hAnsi="{JP}" w:cs="{JP}"/>'
    '<w:kern w:val="2"/><w:sz w:val="16"/><w:szCs w:val="16"/><w:lang w:val="en-US" w:eastAsia="ja-JP" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="a"><w:name w:val="Normal"/><w:qFormat/><w:pPr><w:widowControl w:val="0"/><w:jc w:val="both"/></w:pPr></w:style>'
    '<w:style w:type="character" w:default="1" w:styleId="a0"><w:name w:val="Default Paragraph Font"/><w:uiPriority w:val="1"/><w:semiHidden/><w:unhideWhenUsed/></w:style>'
    '<w:style w:type="table" w:default="1" w:styleId="a1"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/>'
    '<w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/>'
    '<w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>'
    '</w:styles>')

SETTINGS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:zoom w:percent="100"/><w:defaultTabStop w:val="840"/><w:displayHorizontalDrawingGridEvery w:val="0"/>'
    '<w:displayVerticalDrawingGridEvery w:val="2"/><w:characterSpacingControl w:val="doNotCompress"/>'
    '<w:compat><w:spaceForUL/><w:balanceSingleByteDoubleByteWidth/><w:doNotLeaveBackslashAlone/><w:ulTrailSpace/>'
    '<w:doNotExpandShiftReturn/><w:adjustLineHeightInTable/><w:useFELayout/>'
    '<w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
    '<w:compatSetting w:name="overrideTableStyleFontSizeAndJustification" w:uri="http://schemas.microsoft.com/office/word" w:val="1"/>'
    '<w:compatSetting w:name="enableOpenTypeFeatures" w:uri="http://schemas.microsoft.com/office/word" w:val="1"/>'
    '<w:compatSetting w:name="doNotFlipMirrorIndents" w:uri="http://schemas.microsoft.com/office/word" w:val="1"/>'
    '</w:compat><w:themeFontLang w:val="en-US" w:eastAsia="ja-JP"/><w:decimalSymbol w:val="."/><w:listSeparator w:val=","/>'
    '</w:settings>')

CT = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
    '</Types>')

RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
    '</Relationships>')

# 同じ画像（梅マーク等）は1ファイルにまとめる
uniq, rel_rows, doc_xml = {}, [], DOC
for rid, target, src in IMAGES:
    if src not in uniq:
        uniq[src] = (rid, f"media/image{len(uniq) + 1}{os.path.splitext(target)[1]}")
        rel_rows.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="{uniq[src][1]}"/>')
    else:
        doc_xml = doc_xml.replace(f'r:embed="{rid}"', f'r:embed="{uniq[src][0]}"')

DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
    + "".join(rel_rows) + '</Relationships>')

now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
CORE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    '<dc:title>販売図面（売地）</dc:title>'
    f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
    f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')
APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Microsoft Office Word</Application></Properties>')

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", CT)
    z.writestr("_rels/.rels", RELS)
    z.writestr("word/document.xml", doc_xml)
    z.writestr("word/_rels/document.xml.rels", DOC_RELS)
    z.writestr("word/styles.xml", STYLES)
    z.writestr("word/settings.xml", SETTINGS)
    z.writestr("docProps/core.xml", CORE)
    z.writestr("docProps/app.xml", APP)
    for src, (rid, target) in uniq.items():
        with open(src, "rb") as f:
            z.writestr("word/" + target, f.read())
print("wrote", OUT)
