#!/usr/bin/env bash
# 自社ポータルの物件ページ（portal-landix.jp/house/fukasawa6-1218）から
# 周辺施設の写真と周辺地図を shiryo/src-img/ に取得する（著作物のためリポジトリには含めない）。
# 室内写真・間取り図・ロゴは flyer/scripts/fetch_assets.sh で取得する。
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/src-img"
mkdir -p "$DIR"
cd "$DIR"
B="https%3A%2F%2Fwhite-base-production-assets.s3.ap-northeast-1.amazonaws.com%2F"
while read -r name id ext; do
  curl -fsSL -A "Mozilla/5.0" -o "$name.$ext" "https://portal-landix.jp/_next/image?url=${B}${id}&w=1920&q=75"
  echo "ok $name.$ext"
done <<'EOF'
main-1 atrvnx5po1fvb2pcvjtzy7jns7b8 png
st-sakurashinmachi zzvv1hd5kzn5fyp02u9mgkphn5uy jpg
st-komazawadaigaku oda9yzwidt684dbud3m9muihbr1r jpg
summit 70jrqcq32miy8a0lv749zv1ikzjd jpg
park-portal 4ruse3ptydmbd7nfa7f2reo3pas4 jpg
sch-fukasawa-e ag4aqefwm5h7y9uphwa88cirv6c9 jpg
sch-fukasawa-j onpauvdh1qofg6k870wjfbknjkb7 jpg
EOF
