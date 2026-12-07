// 売地マイソク（A4横）テンプレート — 枠のみ・基本情報は空欄
const pptxgen = require("pptxgenjs");
const path = require("path");

const PLOT_IMG = process.argv[2];
const OUT = process.argv[3] || "maisoku.pptx";

const pres = new pptxgen();
pres.defineLayout({ name: "A4_LANDSCAPE", width: 10.833, height: 7.5 });
pres.layout = "A4_LANDSCAPE";
pres.title = "販売図面（売地）";
pres.theme = { headFontFace: "游明朝 Demibold", bodyFontFace: "游ゴシック Medium" };

// ---- 参考マイソクの配色・書体 ----
const MIN = "游明朝 Demibold";   // 見出し・キャッチ・価格
const GOTH = "游ゴシック Medium"; // 物件概要・本文
const CAP = "HGP明朝E";          // 写真キャプション
const EN = "Times New Roman";    // ACCESS / Life information
const GOLD = "C09200", GOLD_LT = "FEE599", RED = "C00000";
const INK = "262626", MUTED = "595959", RULE = "7F7F7F";
const FRAME = "D9D9D9", LABEL_BG = "F2F2F2", GRID = "A6A6A6";
const S = "　"; // 全角スペース（記入欄）
const blank = (n) => S.repeat(n);

const W = 10.833, H = 7.5;
const TOP_H = 3.42;
const BAND_H = +(W * 143 / 2500).toFixed(3); // 既存の帯画像(2500×143px)と同比率
const BAND_Y = +(H - BAND_H).toFixed(3);

// ---- 写真・帯の位置（レイアウトの図プレースホルダーと共通） ----
const GX = 5.33, GAP = 0.03;
const GW = (W - GX - GAP) / 2, GH = (TOP_H - GAP) / 2;
const PHOTOS = [
  { name: "写真_メイン", x: 0, y: 0, w: 5.30, h: TOP_H, prompt: "メイン写真（イメージパース／現地写真）" },
  { name: "写真_右上1", x: GX, y: 0, w: GW, h: GH, prompt: "現地写真" },
  { name: "写真_右上2", x: GX + GW + GAP, y: 0, w: GW, h: GH, prompt: "現地写真" },
  { name: "写真_右下1", x: GX, y: GH + GAP, w: GW, h: GH, prompt: "駅・周辺写真" },
  { name: "写真_右下2", x: GX + GW + GAP, y: GH + GAP, w: GW, h: GH, prompt: "駅・周辺写真" },
  { name: "帯_会社情報", x: 0, y: BAND_Y, w: W, h: BAND_H, prompt: "帯（会社情報）の画像を挿入" },
];

pres.defineSlideMaster({
  title: "MAISOKU_LAND",
  background: { color: "FFFFFF" },
  objects: PHOTOS.map((p) => ({
    placeholder: {
      options: { name: p.name, type: "pic", x: p.x, y: p.y, w: p.w, h: p.h,
        fontFace: GOTH, fontSize: 9, color: MUTED, align: "center", valign: "middle" },
      text: p.prompt,
    },
  })),
});

const slide = pres.addSlide({ masterName: "MAISOKU_LAND" });
const tb = (s, opts) => slide.addText(s, { isTextBox: true, margin: 0, valign: "middle", ...opts });

// ============ 上段：写真枠 ============
PHOTOS.forEach((p) => {
  slide.addShape(pres.shapes.RECTANGLE, {
    x: p.x, y: p.y, w: p.w, h: p.h,
    fill: { color: p.name.startsWith("帯") ? "EDEDED" : FRAME },
    objectName: "枠_" + p.name,
  });
});
// 図プレースホルダー（クリックで写真挿入→枠に合わせて自動トリミング）
PHOTOS.forEach((p) => slide.addText("", { placeholder: p.name }));

// 写真キャプション（参考：右上に小さく表記）
const caps = [
  { t: "イメージパース", p: PHOTOS[0] },
  { t: "現地写真", p: PHOTOS[1] },
  { t: "現地写真", p: PHOTOS[2] },
  { t: blank(4) + "駅", p: PHOTOS[3] },
  { t: blank(4) + "駅", p: PHOTOS[4] },
];
caps.forEach(({ t, p }, i) => {
  const cw = 0.95, ch = 0.19;
  const cy = i === 0 ? 0.62 : p.y + 0.06;
  tb(t, { x: p.x + p.w - cw - 0.06, y: cy, w: cw, h: ch, fontFace: CAP, fontSize: 7,
    color: INK, align: "center", fill: { color: "FFFFFF", transparency: 20 },
    objectName: "キャプション_" + p.name });
});

// キャッチコピー（メイン写真上部）
tb("～" + blank(14) + "～", { x: 0.10, y: 0.08, w: 5.10, h: 0.50, fontFace: MIN, fontSize: 18,
  color: GOLD, align: "center", objectName: "キャッチコピー" });

// 物件名・価格帯（透明→黒のグラデーション：後処理で適用）
slide.addShape(pres.shapes.RECTANGLE, { x: 0, y: 2.20, w: 5.30, h: TOP_H - 2.20,
  fill: { color: "000000" }, objectName: "FADE_タイトル帯" });
tb(blank(8) + "売地", { x: 0.14, y: 2.42, w: 5.02, h: 0.50, fontFace: MIN, fontSize: 24,
  color: GOLD_LT, objectName: "物件名" });
tb([
  { text: "販売価格：", options: { fontSize: 14, color: "FFFFFF" } },
  { text: blank(6), options: { fontSize: 20, color: GOLD_LT } },
  { text: "万円", options: { fontSize: 14, color: "FFFFFF" } },
], { x: 0.14, y: 2.90, w: 5.02, h: 0.44, fontFace: MIN, objectName: "販売価格" });
slide.addShape(pres.shapes.RECTANGLE, { x: 0, y: TOP_H - 0.045, w: 5.30, h: 0.045,
  fill: { color: GOLD }, objectName: "GOLD_ライン" });

// ============ 下段 ============
const Y0 = 3.50;
// --- 列A：ACCESS / Life information ---
const AX = 0.15, AW = 2.60;
tb("ACCESS", { x: AX, y: Y0, w: AW, h: 0.26, fontFace: EN, fontSize: 12, color: INK, objectName: "見出し_ACCESS" });
for (let i = 0; i < 3; i++) {
  const by = 3.80 + i * 0.52;
  tb(blank(8) + "線", { x: AX, y: by, w: AW, h: 0.16, fontFace: GOTH, fontSize: 6.5, color: INK,
    objectName: `交通${i + 1}_路線` });
  tb([
    { text: "「" + blank(4) + "」", options: { fontSize: 15, color: RED } },
    { text: "駅徒歩", options: { fontSize: 10, color: INK } },
    { text: blank(2), options: { fontSize: 15, color: RED } },
    { text: "分", options: { fontSize: 10, color: INK } },
  ], { x: AX - 0.06, y: by + 0.15, w: AW + 0.06, h: 0.34, fontFace: MIN, objectName: `交通${i + 1}_駅徒歩` });
}
tb("Life information", { x: AX, y: 5.38, w: AW, h: 0.24, fontFace: EN, fontSize: 11, bold: true,
  color: INK, objectName: "見出し_周辺環境" });
const LY = 5.64, LP = 0.17;
for (let i = 0; i < 6; i++) {
  const ry = LY + i * LP;
  tb("◆" + blank(8), { x: AX, y: ry, w: 1.45, h: LP, fontFace: GOTH, fontSize: 7, color: INK,
    objectName: `周辺${i + 1}_施設名` });
  tb("約" + blank(3) + "ｍ（徒歩" + blank(2) + "分）", { x: AX + 1.25, y: ry, w: AW - 1.25, h: LP,
    fontFace: GOTH, fontSize: 6.5, color: INK, align: "right", objectName: `周辺${i + 1}_距離` });
  slide.addShape(pres.shapes.LINE, { x: AX, y: ry + LP, w: AW, h: 0, line: { color: RULE, width: 0.5 },
    objectName: `周辺${i + 1}_罫線` });
}
tb("※徒歩分数は道路距離80ｍ＝1分で換算（1分未満切上げ）", { x: AX, y: 6.68, w: AW, h: 0.13,
  fontFace: GOTH, fontSize: 5.5, color: MUTED, objectName: "注記_徒歩" });

// --- 列B：物件概要（表示規約 別表3「売地」の必要表示事項＋特定事項） ---
const BX = 2.90, BW = 2.85;
tb("【物件概要】", { x: BX - 0.06, y: Y0, w: BW, h: 0.26, fontFace: MIN, fontSize: 11, color: INK,
  objectName: "見出し_物件概要" });
const ITEMS = [
  ["所在地", ""],
  ["土地面積", blank(5) + "㎡（約" + blank(4) + "坪）"],
  ["私道負担", ""],
  ["地目", ""],
  ["権利", ""],
  ["用途地域", ""],
  ["建ぺい率", blank(3) + "％"],
  ["容積率", blank(3) + "％"],
  ["その他法令制限", ""],
  ["接道状況", ""],
  ["セットバック", ""],
  ["建築条件", ""],
  ["現況", ""],
  ["設備", ""],
  ["引渡時期", ""],
  ["取引態様", ""],
  ["取引条件有効期限", ""],
  ["備考", ""],
];
const ROW_H = 0.158, LBL_W = 0.92;
const cellBase = { fontFace: GOTH, fontSize: 7, color: INK, valign: "middle", margin: [0, 0.05, 0, 0.05],
  border: { type: "solid", pt: 0.5, color: GRID } };
slide.addTable(
  ITEMS.map(([k, v]) => [
    { text: k, options: { ...cellBase, fill: { color: LABEL_BG }, align: "center" } },
    { text: v || S, options: { ...cellBase, align: "left" } },
  ]),
  { x: BX, y: 3.80, w: BW, colW: [LBL_W, BW - LBL_W], rowH: ROW_H, objectName: "物件概要表" }
);
tb("※図面と現況が異なる場合は現況を優先とさせていただきます。", { x: BX, y: 6.68, w: BW, h: 0.13,
  fontFace: GOTH, fontSize: 5.5, color: MUTED, objectName: "注記_現況優先" });

// --- 列C：区画図 ---
const CX = 5.87, CW = 2.65, CH = 3.30;
const imgW = +(CH * 602 / 822).toFixed(3);
slide.addImage({ path: PLOT_IMG, x: +(CX + (CW - imgW) / 2).toFixed(3), y: Y0, w: imgW, h: CH,
  altText: "区画図（土地面積137.41㎡、間口7.07m、西側約4.0m公道）", objectName: "区画図" });

// --- 列D：セールスポイント枠（金色）×4 ---
const DX = 8.65, DW = 2.03, DH = 0.66;
for (let i = 0; i < 4; i++) {
  slide.addText(S, { shape: pres.shapes.RECTANGLE, x: DX, y: 3.52 + i * 0.84, w: DW, h: DH,
    fill: { color: GOLD_LT }, fontFace: MIN, fontSize: 14,
    color: "000000", align: "center", valign: "middle", margin: 0.04, objectName: `GOLD_ポイント${i + 1}` });
}

pres.writeFile({ fileName: OUT }).then((f) => console.log("wrote", f));
