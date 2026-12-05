# 品川区小山六丁目 新築一戸建て　物件紹介資料

購入を検討しているお客様向けの紹介資料です。2種類あります。

- **16:9 スライド版（15ページ）**：[`out/koyama6-house-deck.pdf`](out/koyama6-house-deck.pdf)
- A4縦版（5ページ）：[`out/koyama6-introduction.pdf`](out/koyama6-introduction.pdf)
- 先行案内メールの文面：[`email/senko-annai.txt`](email/senko-annai.txt)（件名・プリヘッダー・本文。【　】は記入箇所）

物件名「Koyama 6 House」は資料上の仮称です（`tools/deckmaps.py` の `NAME` で差し替え）。

### 16:9 スライド版

| ページ | 内容 |
| --- | --- |
| 1 | 表紙（濃色） |
| 2 | エグゼクティブサマリー、Key Facts、価格（ASK） |
| 3 | 物件概要、広域図＋円形の拡大図（西小山駅〜現地） |
| 4–6 | エリア紹介：西小山／毎日の買い物（5店）／緑と公園（林試の森公園まで） |
| 7 | アクセス：3駅までの徒歩ルート、東急目黒線の路線図（模式図） |
| 8 | 周辺施設18件の徒歩分数と地図 |
| 9 | 物件ハイライト、フロア構成 |
| 10–13 | 間取り図 1F・2F・3F・ロフト（1フロア1ページ、東側道路が下） |
| 14 | 敷地（配置概略図） |
| 15 | お問い合わせ（会社情報の空欄）、注記 |

### A4縦版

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

スライド版は静的ウェイトのフォントを使います（可変フォントだと PDF に Type 3 フォントで埋め込まれ、重く、印刷にも不向きなため）。

```sh
cd .fonts
npm pack @fontsource/noto-sans-jp@5.3.1 @fontsource/jost@5.3.0
mkdir -p noto-sans-jp-static jost-static
tar xzf fontsource-noto-sans-jp-5.3.1.tgz -C noto-sans-jp-static --strip-components=1
tar xzf fontsource-jost-5.3.0.tgz -C jost-static --strip-components=1
cd ..

python3 tools/deck.py                    # → out/koyama6-house-deck.pdf（--html で HTML のみ）
```

| ファイル | 役割 |
| --- | --- |
| `tools/plans.py` | 平面詳細図から起こした間取り図（SVG）。北が上、真北は7.4°東に振れる |
| `tools/geo.py` | 座標変換、敷地位置、道路網の最短経路（徒歩距離） |
| `tools/maps.py` | 広域図・周辺図（SVG）、駅・周辺施設までの徒歩分数 |
| `tools/siteplan.py` | 配置図・敷地求積図をもとにした配置概略図 |
| `tools/build.py` | A4版：5ページの HTML を組んで PDF に出力 |
| `tools/deckmaps.py` | スライド版の地図（モノトーン）：拡大円つき広域図、エリア図、アクセス図 |
| `tools/deck.py` | スライド版：15ページの HTML を組んで PDF に出力。路線図・フロア構成図もここで描く |
| `data/gsi/` | 国土地理院 最適化ベクトルタイル（z16） |
| `data/osm_*.json` | OpenStreetMap の施設・店舗・公園データ（`osm_rinshi.json` は林試の森公園の区域と門） |

## 表記の根拠と注意

- 徒歩分数は「不動産の表示に関する公正競争規約」施行規則にならい、道路距離80m＝1分（端数切上げ）。起点は敷地のうち目的地に最も近い点、距離は国土地理院の道路中心線データ上の計測値です。配布前に現地で確認してください。
- 店舗は Web 検索で実在を確認したもののみ掲載しています（2026年12月時点）。
- 価格は ASK、建築確認番号・引渡し時期は記載していません。広告として使う場合、これらは表示規約上の必要表示事項です。
- お問い合わせ欄（商号・免許番号・取引態様など）は空欄です。
- 路線図は位置関係を示す模式図で、所要時間は載せていません（所要時間を載せる場合は朝の通勤時間帯の時間も併記が必要）。
- エリア紹介の事実関係（2006年の目黒線地下化、2023年の東急新横浜線開業、サミット西小山店の建替え再開業、林試の森公園の沿革・面積）は公的機関・事業者の発表で確認しています。

出典：地図は国土地理院ベクトルタイルを加工して作成。施設位置 © OpenStreetMap contributors（ODbL）。

## スキル化

この資料の作り方は、別の物件にも使えるよう Claude のスキルにしてあります：`.claude/skills/property-intro-deck/`
（`SKILL.md` が手順。`examples/koyama6/` がこの物件の設定・間取り JSON で、そのまま再出力できます）。

```bash
cd .claude/skills/property-intro-deck/scripts
bash setup.sh                                   # 初回のみ（フォントなど）
mkdir -p /tmp/k6 && cp -r ../examples/koyama6/* /tmp/k6/
python3 fetch.py /tmp/k6                         # 国土地理院タイルを取得（OSM は同梱の data/osm.json を使う）
python3 deck.py /tmp/k6 && python3 check.py /tmp/k6/out/koyama6-house-deck.pdf
```
