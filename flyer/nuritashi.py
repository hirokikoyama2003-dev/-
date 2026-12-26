"""塗り足し3mm付きPDFを書き出す（仕上がり位置をTrimBox、塗り足しをBleedBoxとして記録する）。

  python3 nuritashi.py omote <表面PDF> <出力>   元データに残っている塗り足しを表示範囲に戻す
  python3 nuritashi.py ura   <余白付きPDF> <出力> 余分に作った絵柄を仕上がり＋3mmで切りそろえる
"""
import sys
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, RectangleObject

MM = 72 / 25.4
kind, src, dst = sys.argv[1:4]
w = PdfWriter(clone_from=PdfReader(src))
page = w.pages[0]
if kind == "omote":
    trim = [float(v) for v in page.trimbox]
else:  # build.js が仕上がりの外に5mmずつ余白を付けて書き出す
    # Chromeはページ高さを切り上げ、その分だけ絵柄が下に寄る。下端を基準に取ると仕上がり位置が合う
    trim = [5 * MM, 5 * MM, 215 * MM, 302 * MM]
bleed = [trim[0] - 3 * MM, trim[1] - 3 * MM, trim[2] + 3 * MM, trim[3] + 3 * MM]
for k, v in {"/MediaBox": bleed, "/CropBox": bleed, "/BleedBox": bleed, "/TrimBox": trim, "/ArtBox": trim}.items():
    page[NameObject(k)] = RectangleObject(v)
w.write(dst)
print(dst, [round((b - a) / MM, 2) for a, b in ((bleed[0], bleed[2]), (bleed[1], bleed[3]))], "mm")
