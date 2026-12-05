---
name: property-intro-deck
description: 不動産の物件紹介資料（新築一戸建て・土地）を、所在地マップと清書した間取り図を中心に16:9スライドのPDFで作る。販売図面・マイソク・図面PDF・住所から、駅や周辺施設までの道路距離（表示規約の80m＝1分）を計算した地図、エリア紹介、路線図、間取り図、配置図、物件概要を組む。「物件の紹介資料を作って」「物件資料」「販売資料」「物件概要書」「マイソクをもとに資料化」「間取りと地図の資料」「土地の紹介資料」「property brochure / teaser for a Japanese house or land」などの依頼では、形式の指定がなくてもこのスキルを使う。A4縦のチラシ1枚ものやメール文面だけの依頼には使わない。
---

# 物件紹介資料（16:9デッキ）

販売図面などの資料から、購入検討者に渡す 15 ページ前後の紹介資料を作る。
主役は **所在地マップ** と **間取り図**。地図は国土地理院のベクトルタイルと OpenStreetMap から描き、徒歩分数は道路距離で計算する。間取りは元図面の寸法を読んで描き直す。
すべて作業フォルダの `property.json` から組むので、直しは JSON を変えて再出力するだけ。

完成形の例：`examples/koyama6/`（品川区の新築一戸建て。property.json・間取り4フロア・配置図）。最初にこれを読むと全体がつかめる。

## 進め方

### 0. 準備（初回だけ）

```bash
bash <skill>/scripts/setup.sh     # Python ライブラリと静的フォント（~/.cache/property-intro-deck/fonts）
```

Node の playwright（Chromium）、poppler（pdftoppm・pdffonts）を使う。

### 1. 確かめる

資料の性格を決める項目は推測しないで AskUserQuestion で聞く（references/research.md の4）。とくに：渡す相手、価格の出し方、会社情報、建築確認番号・引渡し時期を載せるか、英字の物件名を付けるか。
形式は 16:9 を基本にする。A4縦を求められたら、このスキルのページ型ではなく A4 用に組み直す（16:9 を縮小して2枚並べると文字が 7pt を割り、表示規約に合わない）。

### 2. 元資料を読む

作業フォルダを作り（例：`<repo>/<物件>/deck/`）、元資料を `src/` に置く。

- 文字：`pdftotext -layout`。所在地・地番・面積・間取り・構造・用途地域・建ぺい率／容積率・接道・法令上の制限・完成時期を拾う。
- 図面：`pdftoppm -r 200 -png` で画像にして見る。平面図（各階）・配置図・求積図のページを特定する。
- 元資料の住宅地図（居住者名入り）や他社ロゴは使わない。

### 3. 位置と地図データ

```bash
cd <skill>/scripts
python fetch.py geocode "所在地（丁目・番まで）"     # → property.json の site.origin
python fetch.py <work>                                  # data/ に地図データ
python maps.py locate <work>                            # out/locate.svg（10m グリッド）→ PNG にして見る
python access.py <work>                                 # 駅・施設の道路距離 → candidates.json
```

`locate.svg` で区画の位置を決めて `site.lot_m` に書き、もう一度 locate で確かめる。
駅は出入口までの距離が規約の決まり。`access.py` が出入口を見つけられない駅は、出入口の位置を調べて `stations[].entrances` に入れる。
施設は候補から 12〜18 件選び、**名前と現存を Web で確かめてから**載せる（references/research.md）。

### 4. property.json を書く

`examples/koyama6/property.json` をコピーして書き換える。項目は references/config.md。

- 徒歩分数・距離は本文に手で書かず、`{st:西小山.min}` `{fac:サミット.m}` などで計算値を入れる。
- 文章は references/design.md の「文章」に従う：事実と数字で、短く。特定用語（最高・格安・厳選・至近など）は使わない（references/kiyaku.md）。
- エリア紹介は「駅と街」「買い物」「公園・子育て」を基本に、その物件で強いテーマを選ぶ。各ページに公的な出典のある数字を2–3個。
- 路線図（`rail`）は、駅の並び順を鉄道会社の路線図で照合してから書く。所要時間は載せない。

### 5. 間取り図・配置図を描き直す（新築一戸建て）

references/plan-json.md の手順で、通り芯と寸法から `plans/<階>.json` と `site.json` を書く。
各階を書いたら `python plans.py <work>` → PNG にして元図面と並べ、壁・窓・ドア・帖数を照合する。ずれは座標で直す。
土地の場合は `site.json`（敷地・道路・寸法）だけ。

### 6. 組んで、点検する

```bash
python deck.py <work>            # out/<slug>-deck.pdf（--html で HTML だけ）
python check.py <work>/out/<slug>-deck.pdf
```

`check.py` は 7pt 未満の文字、特定用語、置き換え漏れ（`{st:…}` など）、容量、フォントを報告し、`-sheet.png`（全ページ一覧）と `-pages/`（1ページずつ）を作る。
**全ページを画像で見る**。とくに：地図のラベルの重なり、ルートが不自然でないか、地図の端で切れている施設、間取りの文字のかぶり、表のはみ出し。
地図のラベルは自動配置。重なりが残ったら、そのページの `map` に `fit`・`mpm` を足すか、施設の選び方を変える。

### 7. 渡す

PDF を渡し、短く伝える：ページ構成、計算した徒歩分数（駅ごと）、Web で確かめた事項とその時点、依頼者に確かめてほしい点（価格・必要表示事項・会社情報・仮称の物件名）。
地図の出典（国土地理院・OSM）は脚注に入っている。

## スクリプト

| ファイル | 役割 |
|---|---|
| `fetch.py` | 住所→緯度経度、地図データの取得（国土地理院 z16 タイル・OSM） |
| `access.py` | 区画からの道路距離で駅・施設の候補を一覧 |
| `geo.py` / `places.py` / `common.py` | 道路網の最短経路、駅・施設・地点の解決、座標系 |
| `maps.py` | 地図（広域＋拡大円、エリア、アクセス、周辺施設、locate） |
| `plans.py` / `siteplan.py` | 間取り図・配置図（JSON→SVG） |
| `diagrams.py` | 路線の模式図、フロア構成図 |
| `deck.py` | 全ページを HTML に組み、`print.js`（Chromium）で PDF |
| `check.py` | PDF の点検と確認用画像 |

## 参照

- references/kiyaku.md — 表示規約：徒歩分数・畳数・文字の大きさ・特定用語・必要表示事項・出典表示
- references/config.md — property.json の全項目
- references/plan-json.md — 間取り図・配置図のトレース方法と JSON の要素
- references/design.md — ページの型、色と文字、地図と間取りの約束、文章の書き方
- references/research.md — 地図データ・施設・エリアの事実の調べ方、依頼者への確認項目
