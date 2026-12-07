"""pptxgenjs出力の後処理:
 1) GOLD_* / FADE_* 図形に参考マイソクと同じグラデーション＋影を適用
 2) 写真・帯のプレースホルダーを「図」プレースホルダー(type=pic)にし、名前を付与
 3) 和文フォントの charset を Shift-JIS(128) に、テーマの和文フォントを設定
"""
import re, sys, zipfile, shutil

src, dst = sys.argv[1], sys.argv[2]
PH_NAMES = ["写真_メイン", "写真_右上1", "写真_右上2", "写真_右下1", "写真_右下2", "帯_会社情報"]

GOLD_GRAD = ('<a:gradFill><a:gsLst>'
    '<a:gs pos="0"><a:srgbClr val="C09200"/></a:gs><a:gs pos="9000"><a:srgbClr val="C09200"/></a:gs>'
    '<a:gs pos="53000"><a:srgbClr val="FEE599"/></a:gs><a:gs pos="93000"><a:srgbClr val="C09200"/></a:gs>'
    '<a:gs pos="100000"><a:srgbClr val="C09200"/></a:gs></a:gsLst><a:lin ang="0" scaled="0"/></a:gradFill>')
GOLD_SHADOW = ('<a:effectLst><a:outerShdw blurRad="50800" dist="38100" dir="2700000" algn="tl" rotWithShape="0">'
    '<a:srgbClr val="002060"><a:alpha val="74901"/></a:srgbClr></a:outerShdw></a:effectLst>')
LINE_SHADOW = ('<a:effectLst><a:outerShdw blurRad="50800" dist="38100" dir="2700000" algn="tl" rotWithShape="0">'
    '<a:srgbClr val="000000"><a:alpha val="40000"/></a:srgbClr></a:outerShdw></a:effectLst>')
FADE_GRAD = ('<a:gradFill><a:gsLst>'
    '<a:gs pos="0"><a:srgbClr val="6F6F6F"><a:alpha val="0"/></a:srgbClr></a:gs>'
    '<a:gs pos="15000"><a:srgbClr val="595959"><a:alpha val="10196"/></a:srgbClr></a:gs>'
    '<a:gs pos="30000"><a:srgbClr val="262626"><a:alpha val="54901"/></a:srgbClr></a:gs>'
    '<a:gs pos="48000"><a:srgbClr val="000000"><a:alpha val="70196"/></a:srgbClr></a:gs>'
    '<a:gs pos="80000"><a:srgbClr val="000000"/></a:gs><a:gs pos="100000"><a:srgbClr val="000000"/></a:gs>'
    '</a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>')

def restyle(sp):
    name = re.search(r'<p:cNvPr id="\d+" name="([^"]*)"', sp).group(1)
    if name.startswith("GOLD_") or name.startswith("FADE_"):
        grad = FADE_GRAD if name.startswith("FADE_") else GOLD_GRAD
        sp, n = re.subn(r'(<p:spPr>.*?)<a:solidFill><a:srgbClr val="[0-9A-F]{6}"/></a:solidFill>', r'\1' + grad, sp, count=1, flags=re.S)
        assert n == 1, name
        if name.startswith("GOLD_"):
            fx = GOLD_SHADOW if "ポイント" in name else LINE_SHADOW
            sp = sp.replace('</p:spPr>', fx + '</p:spPr>', 1) if '<a:ln' not in sp.split('</p:spPr>')[0] \
                else re.sub(r'(<p:spPr>.*?)(</p:spPr>)', lambda m: m.group(1) + fx + m.group(2), sp, count=1, flags=re.S)
    return sp

def fix_ph(xml, is_slide):
    def rep(m):
        sp = m.group(0)
        mi = re.search(r'<p:ph\s+idx="(\d+)"', sp)
        if not mi:
            return sp
        k = int(mi.group(1)) - 100
        if not (0 <= k < len(PH_NAMES)):
            return sp
        sp = re.sub(r'<p:ph\s+idx="(\d+)"\s*(hasCustomPrompt="1")?\s*/>',
                    lambda q: f'<p:ph type="pic" sz="quarter" idx="{q.group(1)}"' + (' hasCustomPrompt="1"' if not is_slide else '') + '/>', sp)
        sp = re.sub(r'(<p:cNvPr id="\d+" name=")[^"]*(")', lambda q: q.group(1) + ("図プレースホルダー_" + PH_NAMES[k]) + q.group(2), sp, count=1)
        sp = sp.replace('<p:cNvSpPr/>', '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>', 1)
        return sp
    return re.sub(r'<p:sp>.*?</p:sp>', rep, xml, flags=re.S)

def fix_charset(xml):
    xml = re.sub(r'(<a:ea typeface="[^"]*" pitchFamily="\d+") charset="-?\d+"', r'\1 charset="-128"', xml)
    xml = re.sub(r'(<a:cs typeface="[^"]*" pitchFamily="\d+") charset="-?\d+"', r'\1 charset="-128"', xml)
    return xml

zin = zipfile.ZipFile(src)
zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    fn = item.filename
    if fn == "ppt/slides/slide1.xml" or fn.startswith("ppt/slideLayouts/slideLayout") and fn.endswith(".xml"):
        x = data.decode("utf8")
        if fn == "ppt/slides/slide1.xml":
            x = re.sub(r'<p:sp>.*?</p:sp>', lambda m: restyle(m.group(0)), x, flags=re.S)
        x = fix_ph(x, is_slide=(fn == "ppt/slides/slide1.xml"))
        x = fix_charset(x)
        x = x.replace("<a:ln></a:ln>", "<a:ln><a:noFill/></a:ln>")
        data = x.encode("utf8")
    elif fn.startswith("ppt/theme/") and fn.endswith(".xml"):
        x = data.decode("utf8")
        x = re.sub(r'(<a:majorFont><a:latin typeface="[^"]*"/>)<a:ea typeface=""/>', r'\1<a:ea typeface="游明朝 Demibold"/>', x)
        x = re.sub(r'(<a:minorFont><a:latin typeface="[^"]*"/>)<a:ea typeface=""/>', r'\1<a:ea typeface="游ゴシック Medium"/>', x)
        x = x.replace('<a:font script="Jpan" typeface="游ゴシック Light"/>', '<a:font script="Jpan" typeface="游明朝 Demibold"/>')
        x = x.replace('<a:font script="Jpan" typeface="游ゴシック"/>', '<a:font script="Jpan" typeface="游ゴシック Medium"/>')
        data = x.encode("utf8")
    zout.writestr(item, data)
zout.close()
print("post-processed ->", dst)
