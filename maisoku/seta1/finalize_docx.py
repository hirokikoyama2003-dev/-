"""docx の仕上げ：
・settings.xml に <w:embedTrueTypeFonts/> を入れる（Word が埋め込みフォントを使う設定）
・埋め込みフォントの fontKey を大文字の GUID にする（規格どおり）
・ZIP のフォルダ項目を除く（クラウド経由で開くと Word が拒否することがあるため）
"""
import re, sys, zipfile, shutil
from pathlib import Path

src = Path(sys.argv[1])
tmp = src.with_suffix(".tmp.docx")
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        if item.filename.endswith("/"):
            continue
        data = zin.read(item.filename)
        if item.filename == "word/settings.xml" and b"embedTrueTypeFonts" not in data:
            data = data.replace(b"<w:displayBackgroundShape/>", b"<w:displayBackgroundShape/><w:embedTrueTypeFonts/>", 1)
            assert b"embedTrueTypeFonts" in data
        if item.filename == "word/fontTable.xml":
            # fontKey の GUID は大文字が規格（難読化に使うバイト列は大文字・小文字で変わらない）
            data = re.sub(rb'w:fontKey="\{[0-9a-fA-F-]+\}"', lambda m: m.group(0).upper().replace(b"W:FONTKEY", b"w:fontKey"), data)
        zout.writestr(item, data)
shutil.move(tmp, src)
print("finalized", src)
