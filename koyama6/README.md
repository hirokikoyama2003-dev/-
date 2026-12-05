# 品川区小山六丁目 新築一戸建て　物件紹介資料

購入を検討しているお客様向けの紹介資料（A4縦・5ページ、PDF）です。

- 出力：[`out/koyama6-introduction.pdf`](out/koyama6-introduction.pdf)

| ページ | 内容 |
| --- | --- |
| 1 | 表紙：物件の要点、価格（ASK）、広域図、東急目黒線のつながり |
| 2 | 周辺図（西小山駅までの徒歩ルート）、周辺施設18件の徒歩分数 |
| 3 | 間取り図 1F・2F |
| 4 | 間取り図 3F・ロフト |
| 5 | 配置概略図、物件概要、フロア構成、お問い合わせ（会社情報の空欄） |

## 作り直し方

```sh
# フォント（初回のみ）：@fontsource-variable の Noto Sans JP / Noto Serif JP を .fonts/ に展開
mkdir -p .fonts && cd .fonts
npm pack @fontsource-variable/noto-sans-jp@5.3.1 @fontsource-variable/noto-serif-jp@5.3.1
tar xzf fontsource-variable-noto-sans-jp-5.3.1.tgz && mv package noto-sans-jp
tar xzf fontsource-variable-noto-serif-jp-5.3.1.tgz && mv package noto-serif-jp
cd ..

pip install mapbox-vector-tile          # 地図タイルの読み込み
python3 tools/build.py                   # → out/koyama6-introduction.pdf（Chromium + Playwright を使用）
```

| ファイル | 役割 |
| --- | --- |
| `tools/plans.py` | 平面詳細図から起こした間取り図（SVG）。北が上、真北は7.4°東に振れる |
| `tools/geo.py` | 座標変換、敷地位置、道路網の最短経路（徒歩距離） |
| `tools/maps.py` | 広域図・周辺図（SVG）、駅・周辺施設までの徒歩分数 |
| `tools/siteplan.py` | 配置図・敷地求積図をもとにした配置概略図 |
| `tools/build.py` | 5ページの HTML を組んで PDF に出力 |
| `data/gsi/` | 国土地理院 最適化ベクトルタイル（z16） |
| `data/osm_*.json` | OpenStreetMap の施設・店舗データ |

## 表記の根拠と注意

- 徒歩分数は「不動産の表示に関する公正競争規約」施行規則にならい、道路距離80m＝1分（端数切上げ）。起点は敷地のうち目的地に最も近い点、距離は国土地理院の道路中心線データ上の計測値です。配布前に現地で確認してください。
- 店舗は Web 検索で実在を確認したもののみ掲載しています（2026年12月時点）。
- 価格は ASK、建築確認番号・引渡し時期は記載していません。広告として使う場合、これらは表示規約上の必要表示事項です。
- お問い合わせ欄（商号・免許番号・取引態様など）は空欄です。

出典：地図は国土地理院ベクトルタイルを加工して作成。施設位置 © OpenStreetMap contributors（ODbL）。
