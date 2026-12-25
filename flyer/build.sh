#!/bin/sh
# flyer.html（完成内覧会版）と、そこから作る flyer_january.html（1月内覧会版）を印刷用PDFにする。
#   *_A4_bleed.pdf … 印刷所入稿用（塗り足し3mm込み 216×303mm、TrimBox設定済み）
#   *_A4.pdf       … 仕上がりA4（確認・社内プリンタ用）
set -e
cd "$(dirname "$0")"
python3 make_january.py
for name in flyer flyer_january flyer_january_1page; do
node -e "
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + process.cwd() + '/$name.html', { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  await p.pdf({ path: '${name}_A4_bleed.pdf', printBackground: true, preferCSSPageSize: true });
  await b.close();
})();"
NAME=$name python3 - <<'PY'
import os
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
name = os.environ["NAME"]
b = 3 * 72 / 25.4
for out, crop in ((f"{name}_A4_bleed.pdf", False), (f"{name}_A4.pdf", True)):
    r = PdfReader(f"{name}_A4_bleed.pdf"); w = PdfWriter()
    for pg in r.pages:
        W, H = float(pg.mediabox.width), float(pg.mediabox.height)
        trim = RectangleObject([b, b, W - b, H - b])
        if crop:
            pg.mediabox = pg.cropbox = trim
        else:
            pg.bleedbox = RectangleObject([0, 0, W, H])
        pg.trimbox = trim
        w.add_page(pg)
    w.write(out)
PY
pdftoppm -r 150 -png ${name}_A4.pdf preview-$name
done
rm -f preview-1.png preview-2.png
echo done
