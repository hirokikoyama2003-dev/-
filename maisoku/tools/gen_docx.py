"""売地マイソク（A4横）の Word 版テンプレートを生成する。

参考の「深沢6丁目.docx」と同じく、ページ上に自由配置した図形・テキストボックス・図で組む。
位置はすべて「ページ基準」の固定値なので、文字を入力しても他の要素はずれない。
使い方: python3 gen_docx.py 区画図.jpg 出力.docx
"""
import sys, zipfile, datetime
from xml.sax.saxutils import escape
from PIL import Image

PLOT, OUT = sys.argv[1], sys.argv[2]
EMU = 914400
TW = 1440  # twips / inch


def e(v):
    return int(round(v * EMU))


def tw(v):
    return int(round(v * TW))


# ---- 参考マイソクの配色・書体 ----
MIN, GOTH, CAP, EN = "游明朝 Demibold", "游ゴシック Medium", "HGP明朝E", "Times New Roman"
GOLD, GOLD_LT, RED = "C09200", "FEE599", "C00000"
INK, MUTED, RULE = "262626", "595959", "7F7F7F"
FRAME, BAND_BG, LABEL_BG, GRID = "D9D9D9", "EDEDED", "F2F2F2", "A6A6A6"
S = "　"  # 全角スペース（記入欄）


def blank(n):
    return S * n


# ---- 寸法（インチ、A4横 297×210mm） ----
W, H = 11.693, 8.268
TOP_H, MAIN_W, GAP = 3.70, 5.72, 0.03
GX = MAIN_W + GAP
GW, GH = (W - GX - GAP) / 2, (TOP_H - GAP) / 2
BAND_H = W * 143 / 2500  # 既存の帯画像 2500×143px と同じ比率
BAND_Y = H - BAND_H
Y0 = 3.82

# ================= XML helpers =================
_id = [0]


def nid():
    _id[0] += 1
    return _id[0]


def rpr(font=GOTH, pt=8, color=INK, bold=False):
    return (f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}" w:cs="{font}"/>'
            + ('<w:b/><w:bCs/>' if bold else '')
            + f'<w:color w:val="{color}"/><w:sz w:val="{int(round(pt * 2))}"/><w:szCs w:val="{int(round(pt * 2))}"/></w:rPr>')


def run(text, **kw):
    return f'<w:r>{rpr(**kw)}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def para(runs, jc="left", before=0, after=0, mark=None):
    """runs: list of (text, rpr-kwargs). mark: rpr-kwargs for the paragraph mark (typing format).
    行間は「固定値」= 最大文字サイズ×1.25。游フォントは Word の「1行」だと行が約1.7倍に広がり、
    高さ固定の表やテキストボックスで文字が欠けるため。"""
    mark = mark or (runs[0][1] if runs else {})
    body = "".join(run(t, **k) for t, k in runs)
    top = max([k.get("pt", 8) for _, k in runs] + [mark.get("pt", 8)])
    line = int(round(top * 1.25 * 20))
    return (f'<w:p><w:pPr><w:snapToGrid w:val="0"/><w:spacing w:before="{int(before * 20)}" w:after="{int(after * 20)}" '
            f'w:line="{line}" w:lineRule="exact"/><w:jc w:val="{jc}"/>{rpr(**mark)}</w:pPr>{body}</w:p>')


def cell(content, width, fill=None, borders=None):
    shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ''
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{borders or ""}{shd}<w:vAlign w:val="center"/></w:tcPr>'
            f'{content}</w:tc>')


def table(rows, widths, row_h, borders, cell_mar=57):
    grid = "".join(f'<w:gridCol w:w="{c}"/>' for c in widths)
    trs = "".join(f'<w:tr><w:trPr><w:trHeight w:val="{row_h}" w:hRule="exact"/></w:trPr>{r}</w:tr>' for r in rows)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/>{borders}<w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="{cell_mar}" w:type="dxa"/>'
            f'<w:bottom w:w="0" w:type="dxa"/><w:right w:w="{cell_mar}" w:type="dxa"/></w:tblCellMar>'
            f'<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/>'
            f'</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{trs}</w:tbl>')


def borders(top="nil", left="nil", bottom="nil", right="nil", insideH="nil", insideV="nil", color=GRID):
    def b(tag, v):
        return f'<w:{tag} w:val="nil"/>' if v == "nil" else f'<w:{tag} w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
    return ('<w:tblBorders>' + b("top", top) + b("left", left) + b("bottom", bottom) + b("right", right)
            + b("insideH", insideH) + b("insideV", insideV) + '</w:tblBorders>')


def anchor(x, y, w, h, name, graphic, descr="", z=None):
    i = nid()
    z = z if z is not None else 1000 + i
    d = f' descr="{escape(descr, {chr(34): "&quot;"})}"' if descr else ''
    return (f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{z}" behindDoc="0" '
            f'locked="1" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{e(x)}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{e(y)}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{e(w)}" cy="{e(h)}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
            f'<wp:docPr id="{i}" name="{escape(name)}"{d}/><wp:cNvGraphicFramePr/>{graphic}</wp:anchor>'), i


def solid(c, alpha=None):
    a = f'<a:alpha val="{alpha}"/>' if alpha is not None else ''
    return f'<a:solidFill><a:srgbClr val="{c}">{a}</a:srgbClr></a:solidFill>'


GOLD_GRAD = ('<a:gradFill rotWithShape="1"><a:gsLst>'
    '<a:gs pos="0"><a:srgbClr val="C09200"/></a:gs><a:gs pos="9000"><a:srgbClr val="C09200"/></a:gs>'
    '<a:gs pos="53000"><a:srgbClr val="FEE599"/></a:gs><a:gs pos="93000"><a:srgbClr val="C09200"/></a:gs>'
    '<a:gs pos="100000"><a:srgbClr val="C09200"/></a:gs></a:gsLst><a:lin ang="0" scaled="0"/></a:gradFill>')
FADE_GRAD = ('<a:gradFill rotWithShape="1"><a:gsLst>'
    '<a:gs pos="0"><a:srgbClr val="6F6F6F"><a:alpha val="0"/></a:srgbClr></a:gs>'
    '<a:gs pos="15000"><a:srgbClr val="595959"><a:alpha val="10196"/></a:srgbClr></a:gs>'
    '<a:gs pos="30000"><a:srgbClr val="262626"><a:alpha val="54901"/></a:srgbClr></a:gs>'
    '<a:gs pos="48000"><a:srgbClr val="000000"><a:alpha val="70196"/></a:srgbClr></a:gs>'
    '<a:gs pos="80000"><a:srgbClr val="000000"/></a:gs><a:gs pos="100000"><a:srgbClr val="000000"/></a:gs>'
    '</a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>')


def shadow(color, alpha):
    return (f'<a:effectLst><a:outerShdw blurRad="50800" dist="38100" dir="2700000" algn="tl" rotWithShape="0">'
            f'<a:srgbClr val="{color}"><a:alpha val="{alpha}"/></a:srgbClr></a:outerShdw></a:effectLst>')


TXBOX_ATTR = ' txBox="1"'


def shape(x, y, w, h, name, fill, content=None, inset=0.0, anchor_v="t", effects="", descr=""):
    """図形（content があればテキストボックス）。"""
    txbx = f'<wps:txbx><w:txbxContent>{content}</w:txbxContent></wps:txbx>' if content is not None else ''
    ins = e(inset)
    g = ('<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
         '<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><wps:wsp>'
         f'<wps:cNvSpPr{TXBOX_ATTR if content is not None and not fill else ""}/>'
         f'<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{e(w)}" cy="{e(h)}"/></a:xfrm>'
         f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill or "<a:noFill/>"}<a:ln><a:noFill/></a:ln>{effects}</wps:spPr>'
         f'{txbx}<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="{ins}" tIns="{ins}" rIns="{ins}" bIns="{ins}" '
         f'anchor="{anchor_v}" anchorCtr="0" upright="1"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic>')
    a, _ = anchor(x, y, w, h, name, g, descr)
    return f'<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>{a}</w:drawing></mc:Choice></mc:AlternateContent></w:r>'


def picture(x, y, w, h, name, rid, descr):
    i_holder = _id[0] + 1
    g = ('<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
         '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
         '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
         f'<pic:nvPicPr><pic:cNvPr id="{i_holder}" name="{escape(name)}"/><pic:cNvPicPr><a:picLocks noChangeAspect="1"/></pic:cNvPicPr></pic:nvPicPr>'
         f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
         f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{e(w)}" cy="{e(h)}"/></a:xfrm>'
         '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>')
    a, _ = anchor(x, y, w, h, name, g, descr)
    return f'<w:r><w:drawing>{a}</w:drawing></w:r>'


# ================= ページの中身 =================
R = []  # すべて最初の段落にアンカー（固定）

# --- 上段：写真枠（図形。［図形の塗りつぶし］→［図］で写真を入れる） ---
PHOTOS = [
    ("写真枠_メイン", 0, 0, MAIN_W, TOP_H),
    ("写真枠_右上1", GX, 0, GW, GH),
    ("写真枠_右上2", GX + GW + GAP, 0, GW, GH),
    ("写真枠_右下1", GX, GH + GAP, GW, GH),
    ("写真枠_右下2", GX + GW + GAP, GH + GAP, GW, GH),
]
for n, x, y, w, h in PHOTOS:
    R.append(shape(x, y, w, h, n, solid(FRAME), descr="写真枠：図形の塗りつぶし→図 で写真を挿入"))

# キャプション
CAPS = [("イメージパース", PHOTOS[0]), ("現地写真", PHOTOS[1]), ("現地写真", PHOTOS[2]),
        (blank(4) + "駅", PHOTOS[3]), (blank(4) + "駅", PHOTOS[4])]
for k, (t, (n, x, y, w, h)) in enumerate(CAPS):
    cw, ch = 1.02, 0.21
    cy = 0.68 if k == 0 else y + 0.07
    R.append(shape(x + w - cw - 0.07, cy, cw, ch, "キャプション_" + n.split("_")[1], solid("FFFFFF", 80000),
                   para([(t, dict(font=CAP, pt=7.5))], jc="center"), anchor_v="ctr"))

# キャッチコピー
R.append(shape(0.11, 0.09, MAIN_W - 0.22, 0.55, "キャッチコピー", None,
               para([("～" + blank(14) + "～", dict(font=MIN, pt=19.5, color=GOLD))], jc="center"), anchor_v="ctr"))

# 物件名・価格（透明→黒グラデーション帯＋金ライン）
R.append(shape(0, 2.40, MAIN_W, TOP_H - 2.40, "タイトル帯", FADE_GRAD))
R.append(shape(0.15, 2.62, MAIN_W - 0.30, 0.56, "物件名", None,
               para([(blank(8) + "売地", dict(font=MIN, pt=26, color=GOLD_LT))]), anchor_v="ctr"))
R.append(shape(0.15, 3.15, MAIN_W - 0.30, 0.48, "販売価格", None,
               para([("販売価格：", dict(font=MIN, pt=15, color="FFFFFF")),
                     (blank(6), dict(font=MIN, pt=21.5, color=GOLD_LT)),
                     ("万円", dict(font=MIN, pt=15, color="FFFFFF"))],
                    mark=dict(font=MIN, pt=21.5, color=GOLD_LT)), anchor_v="ctr"))
R.append(shape(0, TOP_H - 0.05, MAIN_W, 0.05, "金ライン", GOLD_GRAD, effects=shadow("000000", 40000)))

# --- 列A：ACCESS ---
AX, AW = 0.20, 2.78
acc = [para([("ACCESS", dict(font=EN, pt=13))], after=2)]
for _ in range(3):
    acc.append(para([(blank(8) + "線", dict(font=GOTH, pt=7))], before=9))
    acc.append(para([("「" + blank(4) + "」", dict(font=MIN, pt=16, color=RED)),
                     ("駅徒歩", dict(font=MIN, pt=11)),
                     (blank(2), dict(font=MIN, pt=16, color=RED)),
                     ("分", dict(font=MIN, pt=11))]))
R.append(shape(AX, Y0, AW, 1.98, "ACCESS", None, "".join(acc)))

# --- 列A：Life information（施設名｜距離 の表） ---
L1 = tw(1.50)
L2 = tw(AW) - L1
life_rows = []
for _ in range(6):
    life_rows.append(
        cell(para([("◆" + blank(8), dict(font=GOTH, pt=7.5))]), L1)
        + cell(para([("約" + blank(3) + "ｍ（徒歩" + blank(2) + "分）", dict(font=GOTH, pt=7))], jc="right"), L2))
life = (para([("Life information", dict(font=EN, pt=12, bold=True))], after=3)
        + table(life_rows, [L1, L2], tw(0.185), borders(bottom="single", insideH="single", color=RULE), cell_mar=0)
        + para([("※徒歩分数は道路距離80ｍ＝1分で換算（1分未満切上げ）", dict(font=GOTH, pt=6, color=MUTED))], before=2))
R.append(shape(AX, 5.84, AW, 1.64, "Life information", None, life))

# --- 列B：物件概要（表示規約 別表3「売地」の必要表示事項＋特定事項） ---
BX, BW = 3.13, 3.07
ITEMS = [
    ("所在地", ""), ("土地面積", blank(5) + "㎡（約" + blank(4) + "坪）"), ("私道負担", ""), ("地目", ""),
    ("権利", ""), ("用途地域", ""), ("建ぺい率", blank(3) + "％"), ("容積率", blank(3) + "％"),
    ("その他法令制限", ""), ("接道状況", ""), ("セットバック", ""), ("建築条件", ""), ("現況", ""),
    ("設備", ""), ("引渡時期", ""), ("取引態様", ""), ("取引条件有効期限", ""), ("備考", ""),
]
K1 = tw(1.00)
K2 = tw(BW) - K1
cellfmt = dict(font=GOTH, pt=7.5)
gai_rows = [cell(para([(k, cellfmt)], jc="center"), K1, fill=LABEL_BG)
            + cell(para([(v, cellfmt)] if v else [], mark=cellfmt), K2) for k, v in ITEMS]
gai = (para([("【物件概要】", dict(font=MIN, pt=12))], after=3)
       + table(gai_rows, [K1, K2], tw(0.170), borders("single", "single", "single", "single", "single", "single"))
       + para([("※図面と現況が異なる場合は現況を優先とさせていただきます。", dict(font=GOTH, pt=6, color=MUTED))], before=2))
R.append(shape(BX, Y0, BW, 3.66, "物件概要", None, gai))

# --- 列C：区画図 ---
CX, CW, CH = 6.33, 2.84, 3.62
iw, ih = Image.open(PLOT).size
PW = CH * iw / ih
R.append(picture(CX + (CW - PW) / 2, Y0 + 0.02, PW, CH, "区画図", "rIdPlot",
                 "区画図（土地面積137.41㎡、間口7.07m、西側約4.0m公道）"))

# --- 列D：セールスポイント枠（金色）×4 ---
DX, DW, DH = 9.32, 2.17, 0.72
for i in range(4):
    R.append(shape(DX, 3.86 + i * 0.92, DW, DH, f"ポイント枠{i + 1}", GOLD_GRAD,
                   para([], jc="center", mark=dict(font=MIN, pt=15, color="000000")),
                   inset=0.05, anchor_v="ctr", effects=shadow("002060", 74901)))

# --- 帯（会社情報）枠 ---
R.append(shape(0, BAND_Y, W, BAND_H, "帯枠_会社情報", solid(BAND_BG),
               descr="帯：図形の塗りつぶし→図 で帯画像（2500×143px）を挿入"))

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
    f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{GOTH}" w:eastAsia="{GOTH}" w:hAnsi="{GOTH}" w:cs="{GOTH}"/>'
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

DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
    '<Relationship Id="rIdPlot" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/kukakuzu.jpeg"/>'
    '</Relationships>')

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
    z.writestr("word/document.xml", DOC)
    z.writestr("word/_rels/document.xml.rels", DOC_RELS)
    z.writestr("word/styles.xml", STYLES)
    z.writestr("word/settings.xml", SETTINGS)
    z.writestr("docProps/core.xml", CORE)
    z.writestr("docProps/app.xml", APP)
    with open(PLOT, "rb") as f:
        z.writestr("word/media/kukakuzu.jpeg", f.read())
print("wrote", OUT)
