"""売地マイソク（A4横・Word）— 新町3／深沢6をベースに、代田の街のイメージで構成。

広告の定石に合わせた構成（v4）:
  ・視線はZ型（左上→右上→左下→右下）。左上にメイン写真＋メインキャッチ、右下の終点は帯の電話番号。
  ・高級・富裕層路線：写真は3枚（メイン＋縦長2枚）に絞って大きく。塗りの箱やグラデーションは使わず、
    深い緑1色・細い金線・白地の余白で品よく。見出しは字間を空けた英字。全写真にキャプション。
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
# ---- 配色（高級路線）：代田のみどりを深い緑1色に絞り、細い金と白地の余白で品よく ----
GREEN_DK = "1F3A2D"
IVORY, GOLD, GOLD_LT = "F6F2E7", "B99A5B", "E3CF9B"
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
    if text == "\n":
        return f'<w:r>{rpr(**kw)}<w:br/></w:r>'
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


def grad_alpha(stops, ang):
    """透明度つきグラデーション（stops: (位置, 色, 不透明度 0〜100000)）"""
    gs = "".join(f'<a:gs pos="{p}"><a:srgbClr val="{c}"><a:alpha val="{a}"/></a:srgbClr></a:gs>' for p, c, a in stops)
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{gs}</a:gsLst><a:lin ang="{ang}" scaled="0"/></a:gradFill>'


def heading(x, y, text, name, w):
    """見出し：小さな梅マーク＋字間を空けた英字（大文字）＋右へ伸びる細い金線"""
    R.append(picture(x, y + 0.05, 0.16, 0.16, f"梅マーク_{name}", UME, "梅の花のマーク（羽根木公園の梅にちなむ）"))
    tw_ = 0.10 + len(text) * 0.14
    R.append(shape(x + 0.22, y, tw_, 0.26, f"見出し_{name}", None,
                   para([(text, dict(font=EN, pt=10.5, color=GREEN_DK, spacing=50))]), anchor_v="ctr"))
    R.append(shape(x + 0.27 + tw_, y + 0.13, max(0.1, w - 0.27 - tw_), 0.008, f"見出し_金線_{name}", solid(GOLD)))


def caption(x, y, w, h, name, text):
    """写真キャプション（濃い緑の半透明ラベル）。初期値はその枠に入れる写真の種類。実際の内容に書き換える"""
    cw, ch = (1.55 if w > 4 else min(1.30, w - 0.16)), 0.19
    R.append(shape(x + w - cw - 0.08, y + h - ch - 0.08, cw, ch, "キャプション_" + name, solid(GREEN_DK, 62000),
                   para([(text, dict(pt=6.5, color=IVORY))], jc="center"), anchor_v="ctr"))


def opt_runs(path, style):
    """値があればそのラン、無ければ空（段落記号の書式だけ）"""
    t, h = get(path, "")
    out = []
    for k, part in enumerate(t.split("\n") if t else []):   # 値の中の改行（\n）は行送り
        out += ([("\n", dict(style, hl=h))] if k else []) + [(part, dict(style, hl=h))]
    return out


# ================= 上段：メイン写真（大）＋サブ写真2枚（縦長） =================
# 高級物件の定石：写真は少なく大きく。枠ごとに入れるものを決め（キャプションの初期値）、同じ画像は使わない。
TOP_H, G = 2.80, 0.03
HERO_W = 7.00
SUB_W = (W - HERO_W - 2 * G) / 2
ROLES = ["現地写真", "前面道路", "街並み"]
PHOTOS = [("写真枠1_メイン", 0, 0, HERO_W, TOP_H, ROLES[0]),
          ("写真枠2", HERO_W + G, 0, SUB_W, TOP_H, ROLES[1]),
          ("写真枠3", HERO_W + 2 * G + SUB_W, 0, SUB_W, TOP_H, ROLES[2])]


def photo_descr(role):
    return (f"写真枠（{role}）：図形の塗りつぶし→図 で写真を挿入（トリミング→塗りつぶし で位置調整）。"
            "ほかの枠と同じ写真は使わない。間取り図は Floor plan 欄だけ")


for n, x, y, w, h, role in PHOTOS:
    R.append(shape(x, y, w, h, n, solid(FRAME), descr=photo_descr(role)))
# メイン写真の下側だけをやわらかく暗くして、その上にコピーを白で載せる（箱は置かない）
R.append(shape(0, TOP_H - 1.15, HERO_W, 1.15, "メイン写真_陰影",
               grad_alpha([(0, GREEN_DK, 0), (100000, GREEN_DK, 72000)], 5400000)))
for n, x, y, w, h, role in PHOTOS:
    caption(x, y, w, h, n, role)
R.append(shape(0.38, TOP_H - 0.80, 4.9, 0.20, "メインキャッチ_英字", None,
               para(opt_runs(["英字コピー"], dict(font=EN, pt=8.5, color=GOLD_LT, spacing=80)),
                    mark=dict(font=EN, pt=8.5, color=GOLD_LT)), anchor_v="ctr"))
R.append(shape(0.36, TOP_H - 0.60, 4.9, 0.46, "メインキャッチ", None,
               para(opt_runs(["メインキャッチ"], dict(pt=20, color=IVORY, spacing=20)), mark=dict(pt=20, color=IVORY)),
               anchor_v="ctr"))

# ================= タイトル帯（深い緑の無地＋細い金線） =================
TY, TH = TOP_H + G, 0.74
R.append(shape(0, TY, W, TH, "タイトル帯", solid(GREEN_DK)))
R.append(shape(0.20, TY + 0.06, W - 0.40, 0.008, "タイトル帯_金線上", solid(GOLD)))
R.append(shape(0.20, TY + TH - 0.068, W - 0.40, 0.008, "タイトル帯_金線下", solid(GOLD)))
t, h = get(["物件名"], "")
R.append(shape(0.30, TY + 0.09, 4.45, 0.40, "物件名", None,
               para([(t if t else blank(7), dict(pt=22, color=IVORY, hl=h, spacing=30)),
                     (("　" if t else "") + "売地", dict(pt=22, color=IVORY, spacing=30))]), anchor_v="ctr"))
R.append(shape(0.32, TY + 0.48, 4.45, 0.17, "物件名_英字", None,
               para([(get(["英字"], blank(9) + "LAND")[0], dict(font=EN, pt=7.5, color=GOLD_LT, spacing=60))]),
               anchor_v="ctr"))
R.append(shape(4.86, TY + 0.17, 0.008, TH - 0.34, "タイトル帯_区切り1", solid(GOLD)))
R.append(shape(5.05, TY + 0.11, 3.0, 0.16, "販売価格_ラベル", None,
               para([("PRICE", dict(font=EN, pt=7, color=GOLD_LT, spacing=60)), ("　販売価格", dict(pt=7, color=IVORY))]),
               anchor_v="ctr"))
R.append(shape(5.05, TY + 0.25, 2.05, 0.40, "販売価格", None,
               para([(get(["販売価格"], blank(5))[0], dict(font=EN, pt=24, color=GOLD_LT, hl=get(["販売価格"], "")[1])),
                     ("万円", dict(pt=11, color=IVORY))], mark=dict(font=EN, pt=24, color=GOLD_LT)), anchor_v="ctr"))
R.append(shape(7.10, TY + 0.40, 1.10, 0.18, "坪単価", None,
               para([("坪単価 約", dict(pt=7, color=IVORY)),
                     (get(["坪単価"], blank(3))[0], dict(pt=7, color=IVORY, hl=get(["坪単価"], "")[1])),
                     ("万円", dict(pt=7, color=IVORY))]), anchor_v="ctr"))
R.append(shape(8.26, TY + 0.17, 0.008, TH - 0.34, "タイトル帯_区切り2", solid(GOLD)))
R.append(shape(8.42, TY + 0.11, 1.2, 0.16, "ACCESS_ラベル", None,
               para([("ACCESS", dict(font=EN, pt=7, color=GOLD_LT, spacing=60))]), anchor_v="ctr"))
acc = []
for i in range(2):
    ln_, _ = get(["駅", i, 0], blank(4) + "線")
    st_, _ = get(["駅", i, 1], blank(4))
    mi_, mh_ = get(["駅", i, 2], blank(2))
    acc.append(para([(ln_, dict(pt=7.5, color=IVORY)),
                     ("「" + st_ + "」", dict(pt=11, color=IVORY)),
                     ("駅徒歩", dict(pt=7.5, color=IVORY)),
                     (mi_, dict(font=EN, pt=11, color=GOLD_LT, hl=mh_)),
                     ("分", dict(pt=7.5, color=IVORY))], line=int(11 * 1.3 * 20), before=(1 if i else 0)))
R.append(shape(8.42, TY + 0.26, 3.10, 0.42, "ACCESS_駅", None, "".join(acc), anchor_v="ctr"))

# ================= 下段（白地に4列。箱や塗りは使わず、余白と細い金線で区切る） =================
Y0 = TY + TH + 0.16
AX, AW = 0.20, 2.55
BX, BW = 2.97, 2.00
CX, CW = 5.19, 3.34
DX, DW = 8.75, W - 0.20 - 8.75

# --- 列A：CONCEPT（短い紹介文）＋ POINT 01〜03 ---
heading(AX, Y0, "CONCEPT", "Concept", AW)
ct, chl = get(["コンセプト"], "")   # 改行（\n）で段落を分ける：1文1段落にすると行末に1〜2字だけ残りにくい
R.append(shape(AX, Y0 + 0.36, AW, 0.86, "コンセプト", None,
               "".join(para([(line_, dict(pt=8.5, hl=chl))] if line_ else [], mark=dict(pt=8.5), line=300)
                       for line_ in (ct.split("\n") if ct else [""])), anchor_v="t"))
for i in range(3):
    y = Y0 + 1.33 + i * 0.58
    R.append(shape(AX, y, 0.44, 0.44, f"POINT{i + 1}", None,
                   para([(f"{i + 1:02d}", dict(font=EN, pt=18, color=GOLD))], jc="center"), anchor_v="ctr"))
    R.append(shape(AX + 0.48, y + 0.07, 0.008, 0.30, f"POINT{i + 1}_区切り", solid(GOLD)))
    # 1行（約14字）が理想。2行でも収まるよう行間は固定13pt
    R.append(shape(AX + 0.58, y, AW - 0.58, 0.44, f"キャッチ{i + 1}", None,
                   para(opt_runs(["キャッチ", i], dict(pt=10, color=GREEN_DK)), mark=dict(pt=10, color=GREEN_DK), line=260),
                   anchor_v="ctr"))

# --- 列B：LAND PLAN（区画図） ---
heading(BX, Y0, "LAND PLAN", "LandPlan", BW)
pw, ph = Image.open(os.path.join(ASSETS, "区画図.jpg")).size
R.append(picture(BX, Y0 + 0.36, BW, BW * ph / pw, "区画図", os.path.join(ASSETS, "区画図.jpg"),
                 "区画図（土地面積137.41m²、間口7.07m、西側約4.0m公道）"))

# --- 列C：FLOOR PLAN（参考プラン：作成中のため空き枠） ---
heading(CX, Y0, "FLOOR PLAN", "FloorPlan", CW)
R.append(shape(CX, Y0 + 0.34, CW, 0.32, "プラン_間取り", None,
               para([(blank(1), dict(font=EN, pt=20, color=GREEN_DK)), ("LDK＋", dict(pt=11)), (blank(8), dict(pt=11))],
                    mark=dict(pt=11)), anchor_v="ctr"))
R.append(shape(CX, Y0 + 0.66, CW, 0.24, "プラン_延床面積", None,
               para([("延床面積　", dict(pt=9)), (blank(4), dict(font=EN, pt=12, color=GREEN_DK)),
                     ("㎡（約", dict(pt=9)), (blank(3), dict(font=EN, pt=12, color=GREEN_DK)), ("坪）", dict(pt=9))]),
               anchor_v="ctr"))
R.append(shape(CX, Y0 + 0.96, CW, 1.85, "間取り図枠", None, ln="C9C9C9", ln_pt=0.5,
               descr="間取り図（参考プラン）を挿入する枠。間取り図はこの枠だけに載せる（写真枠には入れない）"))
note = [para([("※本プランは参考プラン（一例）であり、採用するか否かは購入者の自由です。", dict(pt=6.5, color=MUTED))]),
        para([("　建物の建築代金：" + blank(4) + "万円（税込）　その他必要な費用：" + blank(8), dict(pt=6.5, color=MUTED))])]
R.append(shape(CX, Y0 + 2.84, CW, 0.28, "参考プラン_注記", None, "".join(note)))

# --- 列D：LOCATION（学区＋周辺環境。点線リーダーで右端に距離） ---
heading(DX, Y0, "LOCATION", "Location", DW)
TAB = f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{tw(DW) - 10}"/></w:tabs>'
ROW = int(0.25 * 72 * 20)


def sublabel(y, text, name):
    R.append(shape(DX, y, DW, 0.18, name, None, para([(text, dict(pt=7.5, color=GOLD, spacing=40))]), anchor_v="ctr"))


sublabel(Y0 + 0.36, "学区", "学区_ラベル")
school = []
for k, kind in enumerate(["小学校", "中学校"]):
    nm, nh = get(["学区", k, 0], blank(4) + kind)
    mi, mh = get(["学区", k, 1], blank(1))
    school.append(para([("◇", dict(pt=7.5, color=GOLD)), (nm, dict(pt=7.5, hl=nh)), ("\t", dict(pt=7.5, color=MUTED)),
                        ("徒歩", dict(pt=7.5)), (mi, dict(pt=7.5, hl=mh)), ("分", dict(pt=7.5))],
                       mark=dict(pt=7.5), line=ROW, tabs=TAB))
R.append(shape(DX, Y0 + 0.56, DW, 0.52, "学区", None, "".join(school)))
sublabel(Y0 + 1.14, "周辺環境", "周辺環境_ラベル")
life = []
for i in range(6):
    nm, nh = get(["Life", i, 0], blank(8))
    ds, dh = get(["Life", i, 1], "約" + blank(3) + "ｍ（徒歩" + blank(2) + "分）")
    life.append(para([("◇", dict(pt=7.5, color=GOLD)), (nm, dict(pt=7.5, hl=nh)), ("\t", dict(pt=7.5, color=MUTED)),
                      (ds, dict(pt=7.5, hl=dh))], mark=dict(pt=7.5), line=ROW, tabs=TAB))
life.append(para([("※徒歩分数は道路距離80ｍ＝1分で換算（1分未満切上げ）", dict(pt=6, color=MUTED))], before=3))
R.append(shape(DX, Y0 + 1.34, DW, 1.75, "LifeInformation_一覧", None, "".join(life)))

# ================= 物件概要（新町3式：帯の上に横並び） =================
R.append(shape(0.20, 6.93, W - 0.40, 0.008, "物件概要_罫線", solid(GOLD)))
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
    gai += [("■", dict(pt=7.5, color=GOLD)), (f"{k}／", dict(pt=7.5)), (t, dict(pt=7.5, hl=h)), ("　", dict(pt=7.5))]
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
