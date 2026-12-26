#!/bin/sh
# 入稿用CMYKデータを作り直す（先に node fukasawa6/build.js と node shinmachi3/build.js でRGB版下を更新しておく）
cd "$(dirname "$0")/.." && python3 cmyk.py nyuko/chirashi_omote_ura_A4_CMYK_nuritashi3mm.pdf \
  fukasawa6/fukasawa6_omote_A4_nuritashi3mm.pdf=nyuko/omote_fukasawa6_A4_CMYK_nuritashi3mm.pdf \
  shinmachi3/out/shinmachi3_ura_A4_nuritashi3mm.pdf=nyuko/ura_shinmachi3_A4_CMYK_nuritashi3mm.pdf
