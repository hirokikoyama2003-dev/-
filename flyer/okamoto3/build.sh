#!/bin/sh
# 岡本3丁目チラシ（片面）: 図面 → RGB版下 → 入稿用CMYK（塗り足し3mm付き）
set -e
cd "$(dirname "$0")"
python3 plans.py && node build.js
cd .. && python3 -c "import cmyk; from PIL import Image; cmyk.SWAP[Image.open('okamoto3/img/kukaku.png').size] = 'okamoto3/img/kukaku.tif'; cmyk.single(('okamoto3/out/okamoto3_A4_nuritashi3mm.pdf', 'nyuko/okamoto3_A4_CMYK_nuritashi3mm.pdf'))"
