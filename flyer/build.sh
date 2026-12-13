#!/bin/sh
# flyer.html から印刷用PDFを作る。
#   flyer_A4_bleed.pdf … 印刷所入稿用（塗り足し3mm込み 216×303mm、TrimBox設定済み）
#   flyer_A4.pdf       … 仕上がりA4（確認・社内プリンタ用）
set -e
cd "$(dirname "$0")"
node -e "
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + process.cwd() + '/flyer.html', { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  await p.pdf({ path: 'flyer_A4_bleed.pdf', printBackground: true, preferCSSPageSize: true });
  await b.close();
})();"
python3 - <<'PY'
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
b = 3 * 72 / 25.4
for out, crop in (("flyer_A4_bleed.pdf", False), ("flyer_A4.pdf", True)):
    r = PdfReader("flyer_A4_bleed.pdf"); w = PdfWriter()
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
pdftoppm -r 150 -png flyer_A4.pdf preview
echo done
