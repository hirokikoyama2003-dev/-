#!/usr/bin/env bash
# 初回のみ：Python ライブラリと静的フォント（Noto Sans JP・Jost、fontsource 版）を用意する。
#   bash setup.sh            # フォントは ~/.cache/property-intro-deck/fonts（PID_FONTS で変更可）
# 可変フォント（@fontsource-variable）は PDF で Type 3 になり重くなるので、静的ウェイト版を使う。
set -euo pipefail
FONTS="${PID_FONTS:-$HOME/.cache/property-intro-deck/fonts}"

for mod in mapbox_vector_tile:mapbox-vector-tile pdfplumber:pdfplumber numpy:numpy PIL:pillow; do
  python3 -c "import ${mod%%:*}" 2>/dev/null || pip install -q "${mod##*:}"
done
if ! node -e "require('playwright')" 2>/dev/null; then
  echo "注意: Node から playwright を読み込めません。npm i -g playwright && npx playwright install chromium を実行してください" >&2
fi
command -v pdftoppm >/dev/null || echo "注意: pdftoppm（poppler-utils）がありません。check.py の確認用画像に必要です" >&2

mkdir -p "$FONTS"
cd "$FONTS"
if [ ! -f noto-sans-jp-static/400.css ] || [ ! -f jost-static/400.css ]; then
  npm pack --silent @fontsource/noto-sans-jp@5.3.1 @fontsource/jost@5.3.0 >/dev/null
  mkdir -p noto-sans-jp-static jost-static
  tar xzf fontsource-noto-sans-jp-5.3.1.tgz -C noto-sans-jp-static --strip-components=1
  tar xzf fontsource-jost-5.3.0.tgz -C jost-static --strip-components=1
  rm -f fontsource-*.tgz
fi
echo "フォント: $FONTS"
