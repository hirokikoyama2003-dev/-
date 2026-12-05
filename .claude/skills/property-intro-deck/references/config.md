# property.json の書き方

作業フォルダに `property.json` を置き、すべてのページをここから組む。
ひな形は `examples/koyama6/property.json`（新築一戸建て・15ページ）。コピーして書き換えるのが早い。

```
<work>/
  property.json      ← このファイル
  plans/1F.json …    ← 間取り図（plan-json.md）
  site.json          ← 配置図（plan-json.md）
  data/              ← fetch.py が作る（地図データ）
  out/               ← deck.py・check.py の出力
```

## 文中の計算値

本文・チップ・ハイライト・表の値には、次の置き換えが使える。徒歩分数を手で書かないこと（規約どおりに計算した値と食い違うのを防ぐ）。

| 書き方 | 置き換わる値 |
|---|---|
| `{st:西小山.min}` / `{st:西小山.m}` | `stations` の駅までの徒歩分数 / 道路距離（10m単位・カンマ付き） |
| `{fac:サミット.min}` / `{fac:サミット.m}` | `facilities` の施設（名前の一部でよい） |
| `{pt:林試の森公園.min}` / `.m` / `.name` | `points` の地点（候補が複数なら最寄りのもの。`.name` はその候補名） |

`spec` と `site_page.items` の値に `"auto:access"` と書くと、交通欄（駅3つまで）が入る。
値には `<br>` と `<b>` が使える。

## 項目

### 物件の基本

| キー | 例 | 説明 |
|---|---|---|
| `type` | `"house"` / `"land"` | 新築一戸建て / 土地。土地は間取りページを作らず、ハイライトの右側を配置図にする |
| `name_en` | `["Koyama 6", "House"]` | 表紙・ロゴの英字名（2行）。町名＋丁目＋種別でつくると覚えやすい |
| `name_note` | `true` | 免責に「物件名は本資料上の仮称」と入れる（既定 true） |
| `slug` | `"koyama6-house"` | 出力ファイル名 |
| `address` | `"東京都品川区小山六丁目464番20（地番）"` | 物件概要ページの所在地。地番か住居表示かを明記 |
| `address_short` / `address_en` | `"品川区小山六丁目"` / `"6-chome Koyama, Shinagawa"` | 表紙 |
| `cover_tags` | `["未公開物件", "新築一戸建て", "物件紹介資料"]` | 表紙下の帯 |
| `issued` | `"2026-12-05"` | 情報作成日（免責に入る） |
| `source_docs` | `"建築確認申請書・計画図面"` | 免責「掲載内容は○○にもとづく」 |
| `price` | `{"value": "8,480万円", "note": "税込"}` | サマリーの価格欄。未定なら依頼者に確認（kiyaku.md） |
| `disclaimer` | 文字列 | 免責を丸ごと差し替えるとき |
| `cover_image` | `"src/exterior.jpg"` | 外観パース・写真。表紙の背景に暗く沈めて敷く（なければテクスチャ）。完成予想図なら脚注か免責に「完成予想図」と書く |

### 位置（地図と徒歩距離のもと）

```json
"site": {
  "origin": {"lat": 35.613232, "lon": 139.698776},
  "lot_m": [[38.6, 33.7], [39.9, 23.7], [35.18, 23.09], [33.88, 33.09]]
}
```

- `origin`：住所の代表点（`fetch.py geocode` の結果）。地図の座標原点になる。
- `lot_m`：区画の四隅（origin からの m、x=東・y=北）。`maps.py locate` の確認図で建物の形を見て決める。`lot_latlon`（[[緯度, 経度], …]）でもよい。

```json
"stations": [{"name": "西小山", "line": "東急目黒線", "entrances": ["node/8079211843", "node/7964667427"]}, …],
"facilities": [{"name": "サミットストア 西小山店", "cat": "shop", "osm": "way/200916809"},
               {"name": "○○保育園", "cat": "edu", "lat": 35.61, "lon": 139.69}, …],
"points": {"林試の森公園": {"candidates": [{"name": "林試の森公園 西門", "lat": 35.624144, "lon": 139.7000668}, …]}}
```

- `stations`：近い順に。先頭が「最寄駅」として地図の主役になる。`entrances` は `access.py` の出力（出入口の OSM id）か `[緯度, 経度]`。
- `facilities`：`cat` は park / edu / public / medical / shop。番号は距離順に自動で振られる。地図に入りきらない遠い施設は一覧に「地図外」と付く。
- `points`：本文や地図で使う名前付きの地点。大きな公園の門のように候補が複数あるときは `candidates` に並べると最寄りが選ばれる。

### ページの中身

| キー | 内容 |
|---|---|
| `summary` | `{"title": "エグゼクティブ\nサマリー", "body": [段落, …]}` 左の濃色パネル。5段落前後 |
| `key_facts` | `[[見出し, 値, 補足], …]` 6個（2列×3段）。値の数字は `<b>` で大きくなる |
| `spec` | `[[項目, 値], …]` 物件概要の表（12行程度まで） |
| `outline_map` | 物件概要の広域図：`{"labels": [{"text": "目黒区", "lat": …, "lon": …, "pt": 8.5}, {"text": "洗足池公園", …, "park": true}], "mpm": 13, "hide_stations": []}`。拡大図の円・物件ボックスに隠れる駅は自動で外れる（最寄駅は円の中）。範囲外・円の下で描けなかった labels は「注意:」で知らせる |
| `area_pages` | エリア紹介ページ（何枚でも）。下記 |
| `access` | `{"stations": [駅名…], "bar": "東急目黒線の路線図", "notes": [箇条…], "note": 脚注, "map": {"fit": […], "mpm": 9}}`。`map` はアクセス地図の範囲（area_pages の map と同じ書き方）。物件ボックスは駅を隠さない側（上か下）に自動で置く |
| `rail` | 路線の模式図：`{"lines": [{"name", "stations": [… "…" は省略 …], "home", "transfers": {駅: "乗換路線"}, "left", "right"}]}`。1件が1段。手描きの SVG を使うなら `{"svg_file": "rail.svg"}` |
| `amenities` | 周辺施設ページ：`{"note": 脚注, "max_m": 650}`（地図に入れる範囲） |
| `highlights` | 物件ハイライトの箇条（7個まで） |
| `stack` | フロア構成図（house）：`{"range": [-120, 9100], "flip": true, "left": "← 南", "right": "北 →", "floors": [{"name": "3F", "h": 19, "segs": [[x0, x1, "主寝室 6.8帖", "room"], …]}]}`。x は間取り図の図面座標、色は plan-json.md の色名 |
| `plan` | 間取り：`{"rotate": 180, "north_deg": 277.4, "extent": [0, 0, 9100, 3855], "roads": {"top": "東側道路"}, "floors": [{"name": "1F", "file": "plans/1F.json", "title": "1F", "sub": "車庫・水まわり", "points": [箇条…]}], "note": 脚注}` |
| `site_plan` | `"site.json"`（配置図） |
| `site_page` | `{"items": [[項目, 値], …], "cap": 図の説明, "title": "敷地"}` |
| `contact` | `{"fields": ["商号", "所在地", "TEL", "宅地建物取引業 免許番号", "所属団体", "取引態様", "担当"], "values": {"商号": "…"}}`。values が空なら記入欄だけ |

### area_pages の1件

```json
{"title": "西小山", "kicker": "Location Highlights",
 "body": ["段落…{st:西小山.m}m、徒歩{st:西小山.min}分…", "…"],
 "map": {"route": "station:西小山", "facilities": ["東急ストア", "サミット"], "stations": ["西小山"]},
 "chips": [["徒歩{st:西小山.min}分", "西小山駅まで"], ["3駅", "目黒駅まで乗換なし"]],
 "table": ["サミット", "業務スーパー"],
 "note": "脚注（地図・施設の出典を含める）"}
```

`map` のキー：
- `route`：区画からの徒歩ルートと注記を描く地点（`station:名前` / `fac:名前` / `pt:名前`）。`route_label` で注記の名前を変えられる。
- `facilities`：番号マーカー。`"shop"` などの区分名、施設名の一部のリスト、`"all"`。
- `stations`：名札を付ける駅のリスト、または `"nearby"`（地図内の駅すべて）。
- `fit`：地図に必ず入れたい地点のリスト。`mpm`：縮尺を固定（m/mm）。`labels`：任意の文字。

`chips`（地図の下の数字3つ）と `table`（左パネルの施設表）はどちらか片方で十分。
- `table` の施設がそのページの地図に入っていなければ「（地図外）」が付く。
- `map.facilities` で番号マーカーを出すなら、同じページの `table` に入れる（説明のない番号になるので、`deck.py` が注意を出す）。

脚注 `note` を省くと地図の出典が入る（OSM は data/osm.json を使ったときだけ）。`note` を書くときは出典も書く。

## よく使う構成

- 新築一戸建て：エリア紹介は「駅と街」「買い物」「公園・子育て」の3枚が基本。間取りは各階1枚。
- 土地：エリア紹介は同じ。`site_page.items` に用途地域・建ぺい率／容積率・接道・法令上の制限・建築条件の有無・現況（更地／古家あり）を入れる。`highlights` は面積・形状・接道・方位など土地の事実で。
