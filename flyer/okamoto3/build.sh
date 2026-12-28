#!/bin/sh
# 岡本3丁目チラシ（片面）: 図面 → RGB版下 → 入稿用CMYK（塗り足し3mm付き）
set -e
cd "$(dirname "$0")"
python3 plans.py && node build.js && python3 ../common/nyuko.py okamoto3
