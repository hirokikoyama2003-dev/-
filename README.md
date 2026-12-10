# 世田谷1丁目住宅 Web内覧

QRコードから開く、物件のWeb内覧ページです。`site/` がそのまま公開されます（静的サイト・ビルド不要）。

公開中のページ: https://setagaya1-tour.vercel.app/
（Vercel プロジェクト `setagaya1-tour`。このリポジトリに push すると自動で再公開されます。QRコードは `qr/` にあります）

## 構成

| パス | 内容 |
| --- | --- |
| `site/index.html` | 公開ページ（`tools/build.py` で生成。Vercel などにそのまま置ける版） |
| `artifact/index.html` | 同じページの claude.ai 公開用（外枠のhtml/headを除いた版。同じく自動生成） |
| `site/img/` | 写真（WebP。`-l` 拡大表示用 / `-m` 見どころ用 / `-t` サムネイル） |
| `site/media/` | 浴室の動画（720p H.264）とポスター画像 |
| `site/docs/` | 設備資料PDF（圧縮済み） |
| `tools/plans.py` | 間取り図（SVG）。壁は元図面からトレース、建具・設備・部屋名は手描き |
| `tools/data.py` | 写真タイトル・並び順・ピン位置・資料・見どころの文言 |
| `tools/template.html` | ページのHTML/CSS/JS |
| `qr/` | 印刷用QRコード（SVG / PNG） |

## 更新のしかた

1. 文言や写真の並び順を変える → `tools/data.py`
2. 図面の部屋名・位置を変える → `tools/plans.py`
3. 見た目を変える → `tools/template.html`
4. `python3 tools/build.py` で `site/index.html` を再生成してコミット

写真を差し替えるときは、元写真（`0.JPG`〜`47.JPG`）のあるフォルダを指定して
`python3 tools/images.py <フォルダ>` を実行します（EXIF情報は削除されます）。

## 方針（プロの物件ページの作法に合わせた点）

- スマホ前提・軽量：写真は合計約6MB（元143MB）、外部CSS/JSなし
- 間取り図はベクター化して拡大しても鮮明。スマホでは北が上になるよう回転表示
- 撮影位置を間取り上のピンで表示し、写真ビューアからも「間取りで位置を見る」で戻れる
- 写真は玄関から歩く順番（動線順）に並べ、部屋名を明記
- 冒頭に物件の顔（外観）と要点、見どころ6点
- 大容量PDFにはサイズと「Wi-Fi推奨」を表示

## 街並みCGのプロンプト基盤 `render/`

画像を日本の分譲住宅の「街並み完成予想CG」テイストに仕上げるためのプロンプト基盤です。
APIやネットワークは使いません。画像の生成は各自のツール（Geminiアプリなど）で行います。

- **仕様:** 必須の要素とNG要素は `CLAUDE.md` に、プロンプトの本文は `render/presets.json` にあります。
- **Claudeへの頼み方:** 「1727を夕景で」「ガレージを青空で」「写真なしで夕景の3棟並び」のような短い指示、または `/cg` で頼めます（手順は `.claude/skills/cg/SKILL.md`）。既定は、現地写真をベースにテイストだけを変える作業です。

```
python3 render/cg_prompt.py prompt "1727を夕景で"              # 既定：現地写真のテイストだけ変える
python3 render/cg_prompt.py prompt "写真なしで夕景の3棟並び"     # 写真なしの架空の街並み
python3 render/cg_prompt.py sheet --photos 写真のフォルダ        # 全写真×全テイストの一覧ページ（コピーボタン付き）
python3 render/cg_prompt.py list                              # 光・構図・建築テイスト・演出・物件・写真の一覧
python3 render/cg_prompt.py compare 元写真.jpg 生成画像.png      # 建物の輪郭がずれていないかを確認
python3 render/cg_prompt.py finish 生成画像.png --width 2400     # 注記を入れ、EXIFを削除（写真なしの場合は --scene）
python3 render/grade.py --photos 写真のフォルダ --light all      # AIを使わず、写真の色調だけを加工して JPG を作る
python3 render/grade.py --photos 写真のフォルダ --light all --with foliage,car   # 既存の木に葉を付け、ガレージに車を置く
```

- **光:** 夕景・青空・シネマ
- **構図:** 2棟並び・3棟並び・角地・街並み（コモン）・街路（私道）
- **建築テイスト:** ダークモダン・石張り・切妻ツートン
- **写真加工の演出:** 植栽に葉を付ける（`foliage`）・車を置く（`car`）・電線を消す（`no-wires`）。使うと注記にその旨が加わります。
- **AIを使わない加工（`grade.py`）:** 空・光の色・窓とガレージの点灯・路面の映り込み・影をならす処理だけを行い、建物や周辺の形は変えません。窓や照明の位置は `presets.json` の `photos.<写真>.grade` に登録します（登録済み：1726・1727）。`--with foliage,car` で、既存の木の小枝に沿って葉を付け、ガレージに無ブランドの車を置きます（`staging.py`。写真から解いたカメラで車を3D描画し、ガレージの照明で陰影と映り込みを付けます）。木のない所に植栽を足すことはできません。
- **出力先:** `render/out/`（git の管理外）
- **見本画像:** `ref1〜4.jpg`（他社の制作物）は git の管理外です。生成ツールには入力しません。
- **現地写真:** このリポジトリは公開なので、現地写真と写真入りの一覧ページはコミットしません。
