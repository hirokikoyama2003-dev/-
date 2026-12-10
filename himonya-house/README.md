# Himonya House 物件紹介資料

(仮)目黒区碑文谷5丁目A棟 新築工事の、購入検討者向け紹介資料（16:9・15ページ）。

- 完成版: `dist/Himonya_House_物件紹介資料.pdf`
- 生成: `FONT_DIR=/path/to/fonts python3 build.py`
  - 必要なもの: Python 3（numpy, Pillow）、Node.js と Playwright（Chromium）
  - `FONT_DIR` には Noto Sans JP（300/400/500/700）、Noto Serif JP（300/400）、Jost（300/400/500）の TTF を
    `NotoSansJP-300.ttf` のようなファイル名で置く（Google Fonts から取得）
  - 出力: `dist/` に PDF、HTML、確認用 PNG
  - 担当者の TEL / E-mail は `contact.local.json`（`{"tel": "...", "email": "..."}`、コミットしない）に置く。
    このファイルがあると連絡先入りの PDF を `dist/private/` に出力する（リポジトリが公開のため連絡先は入れない）
- 図面: `assets/*.svg` は設計図書（平面図・立面図 PDF）から `clean_plan2.py` / `clean_elev.py` で線だけを抜き出したもの
- 地図: 位置関係の略図（自作）。縮尺・道路形状は正確ではない

## 掲載内容の方針（2026年12月 確認済み）

- 徒歩分数（学芸大学 9分・都立大学 14分）は地図上の概算として「※」付きで掲載（80m＝1分換算）
- 所要時間（渋谷 約8分・自由が丘 約4分・横浜 約26分）は日中平常時の目安として掲載
- 引渡し：相談／取引態様：販売提携（仲介）／接道：セットバック済み
- 私道負担の項目は掲載しない
- 価格は掲載せず「お問い合わせください」（個別に渡す資料として使う）
