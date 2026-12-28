#!/bin/sh
# 新町3丁目チラシ（片面）: RGB版下 → 入稿用CMYK（塗り足し3mm付き）
set -e
cd "$(dirname "$0")"
node build.js && python3 ../common/nyuko.py shinmachi3
