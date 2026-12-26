#!/usr/bin/env bash
# 物件ページ（portal-landix.jp）から写真・間取り図・地図・ロゴを flyer/src-img/ に取得する。
# 写真等の著作物はリポジトリに含めないため、ビルド前にこのスクリプトで取得する。
set -euo pipefail
cd "$(dirname "$0")/../src-img" 2>/dev/null || { mkdir -p "$(dirname "$0")/../src-img"; cd "$(dirname "$0")/../src-img"; }
BASE="https://portal-landix.jp/viewing/fukasawa6-1218"
for f in exterior kv-poster ldk-main ldk-terrace ldk-tile kitchen terrace bedroom garage-render park floorplan map-osm; do
  curl -fsSL -A "Mozilla/5.0" -o "$f.jpg" "$BASE/$f.jpg"
  echo "ok $f.jpg"
done
curl -fsSL -A "Mozilla/5.0" -o logo-white.png "https://portal-landix.jp/viewing/logo-white.png"
echo "ok logo-white.png"
