# 例：Koyama 6 House（品川区小山六丁目・新築一戸建て）

- `property.json` — 全ページの設定（15ページ）
- `plans/*.json` — 1F・2F・3F・ロフトの間取り（平面詳細図 S=1/50 の通り芯からトレース）
- `site.json` — 配置概略図（配置図・敷地求積図から）
- `data/osm.json` — 施設・駅出入口・公園の OpenStreetMap データ（© OpenStreetMap contributors, ODbL）。Overpass が使えないときのために同梱

再出力：作業フォルダにコピーして `python3 scripts/fetch.py <work>`（国土地理院タイルだけ取得）→ `python3 scripts/deck.py <work>`。
物件名「Koyama 6 House」は資料上の仮称。
