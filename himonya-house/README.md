# Himonya House 物件紹介資料

(仮)目黒区碑文谷5丁目A棟 新築工事の、購入検討者向け紹介資料（16:9・15ページ）。

- 完成版: `dist/Himonya_House_物件紹介資料.pdf`
- 生成: `FONT_DIR=/path/to/fonts python3 build.py`
  - 必要なもの: Python 3（numpy, Pillow）、Node.js と Playwright（Chromium）
  - `FONT_DIR` には Noto Sans JP（300/400/500/700）、Noto Serif JP（300/400）、Jost（300/400/500）の TTF を
    `NotoSansJP-300.ttf` のようなファイル名で置く（Google Fonts から取得）
  - 出力: `dist/` に PDF、HTML、確認用 PNG
- 図面: `assets/*.svg` は設計図書（平面図・立面図 PDF）から `clean_plan2.py` / `clean_elev.py` で線だけを抜き出したもの
- 地図: 位置関係の略図（自作）。縮尺・道路形状は正確ではない

## 公開前に確認が必要な項目

- 徒歩分数（学芸大学 9分・都立大学 14分）は地図上の概算。実測して差し替える
- 所要時間（渋谷 約8分・自由が丘 約4分・横浜 約26分）は日中平常時の目安
- 「要確認」と表示した項目: 引渡し時期、私道負担、売主・取引態様
- 価格は未掲載（「お問い合わせください」）。広告として使う場合は表示規約の必要表示事項を満たすか確認する
- 担当者の TEL / E-mail 欄は空欄
