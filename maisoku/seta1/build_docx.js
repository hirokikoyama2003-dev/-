// 瀬田1丁目 売地 販売図面（A4横・1枚）を Word で書き出す。
// 体裁はランディックスの「瀬田1丁目 売地」図面をベースにする：
//   左上に大きなメイン写真（外観パース）／右上に物件名・交通・価格の帯と写真3枚
//   中段左に金色のアピール枠と Life information／中段右にキャッチ・Land・Floor plan・Map・周辺写真
//   下段に物件概要と社名帯
// 帯・金色の枠・キャッチは参考図面のグラデーションや光彩を再現するため画像にしている（build_images.py）。
// 本文の明朝体はしっぽり明朝 B1 Bold を Word に埋め込むので、どの端末でも同じ見え方になる。
// 使い方: node build_docx.js   （書体 build_fonts.py・画像 build_images.py・地図 build_map.py も合わせて作る）
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell,
  WidthType, BorderStyle, ShadingType, AlignmentType, VerticalAlign, HeightRule,
  PageOrientation, TabStopType, TableLayoutType, HorizontalPositionRelativeFrom,
  VerticalPositionRelativeFrom, TextWrappingType, CharacterSet,
} = require("docx");

const HERE = __dirname;
const A = (f) => path.join(HERE, "assets", f);
const S = (f) => path.join(HERE, "src", f);
const py = (script, ...args) => execFileSync("python3", ["-I", path.join(HERE, script), ...args.map(String)]).toString();

// ---------- 寸法（DXA: 1440 = 1inch, 1px = 15DXA） ----------
const PAGE_W = 16838;
// 写真・帯・金色の枠は用紙の端まで伸ばす（印刷で端に白い枠が残らないように）。
// 文字は、フチなし印刷で端が数mm切れても欠けないよう、端から SAFE 以上内側に置く。
const SAFE_X = 300, SAFE_TOP = 240;
const W = PAGE_W;                   // 上段・中段の表は用紙幅いっぱい
const INNER = PAGE_W - SAFE_X * 2;  // 物件概要・社名帯は左右に余白を取る（16238）
const SEP = 20;                   // 表と表の間の極小段落
const GAP = 25;                   // 写真まわりの余白（片側）

// 上段の比率は参考図面に合わせる（帯：写真 ≒ 2：3）
const TOP = { h: 5000 + SAFE_TOP, title: 2000 + SAFE_TOP, cols: [6600 + SAFE_X, 4600, 2500, 2538 + SAFE_X] };
TOP.photos = TOP.h - TOP.title;
TOP.right = TOP.cols[1] + TOP.cols[2] + TOP.cols[3];
// 区画図を大きく見せるため Land を広げ、作成中の Floor plan を詰める
const MID = { catch: 560, body: 3900, cols: [4800 + SAFE_X, 3150, 1850, 4200, 2238 + SAFE_X] };
MID.right = MID.cols[1] + MID.cols[2] + MID.cols[3] + MID.cols[4];
const H = { outline: 1140, footer: 900 };
const GOLD_W = MID.cols[0] - 40;   // 金色の枠：左は用紙の端まで
const LIFE_IND = SAFE_X + 40;       // Life information の文字の左端
const LIFE_TAB = MID.cols[0] - 50;  // 距離の右端
const GOLD_BOX = { h: 700, gap: 60 };

const IMG = {
  band: [TOP.right, TOP.title, SAFE_TOP, SAFE_X],  // 上と右は端まで。文字は内側の範囲に置く
  gold: [GOLD_W, GOLD_BOX.h, GOLD_BOX.gap],
  catch: [MID.right - SAFE_X, MID.catch],
  hero: [TOP.cols[0] - GAP, TOP.h - GAP],            // 上と左は端まで
  naikan: [TOP.cols[1] - GAP * 2, TOP.photos - GAP * 2],
  site: [TOP.cols[2] - GAP * 2, TOP.photos - GAP * 2],
  road: [TOP.cols[3] - GAP, TOP.photos - GAP * 2],   // 右は端まで
  side: [MID.cols[4] - GAP, MID.body / 2 - GAP * 2],  // 右は端まで
  safe: [SAFE_X, SAFE_TOP],
  land: [MID.cols[1] - 140, 3400],
  floor: [MID.cols[2] - 120, 2550],
  map: [MID.cols[3] - 80, 3500],
};

// 書体・画像素材・地図を同じ寸法で作る
py("build_fonts.py", __filename);
const caps = JSON.parse(py("build_images.py", JSON.stringify(IMG)));
py("build_map.py", IMG.map[0], IMG.map[1]);

// ---------- 色・書体 ----------
const RED = "C8102E", INK = "1A1A1A", GRAY = "F1F1F1";
const MINCHO_NAME = "Shippori Mincho B1 Bold";
const MIN = { ascii: MINCHO_NAME, hAnsi: MINCHO_NAME, eastAsia: MINCHO_NAME };
const TIMES = { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: MINCHO_NAME };
const GOTH = { ascii: "游ゴシック", hAnsi: "游ゴシック", eastAsia: "游ゴシック" };
const SANS = { ascii: "Arial", hAnsi: "Arial", eastAsia: "游ゴシック" };

const t = (text, o = {}) => {
  const run = new TextRun({
    text,
    font: o.font || MIN,
    size: Math.round((o.pt || 9) * 2),
    bold: o.bold,
    italics: o.italic,
    color: o.color || INK,
    characterSpacing: o.spacing,
    shading: o.bg ? { type: ShadingType.CLEAR, color: "auto", fill: o.bg } : undefined,
    border: o.border,
    position: o.raise,  // 文字の上下位置（半ポイント単位で上げる）
  });
  run._pt = o.pt || 9;
  return run;
};

// 文字だけの段落は行高を「固定値」にする（高さ固定の表で文字が切れないように）。画像を含む段落は自動。
const p = (children, o = {}) => {
  const kids = Array.isArray(children) ? children : [children];
  const textOnly = kids.every((k) => k._pt);
  const maxPt = textOnly ? Math.max(...kids.map((k) => k._pt)) : 0;
  const line = o.exact || (textOnly ? Math.round(maxPt * 20 * (o.mul || 1.22)) : 240);
  return new Paragraph({
    children: kids,
    alignment: o.align || AlignmentType.LEFT,
    spacing: { before: o.before || 0, after: o.after || 0, line, lineRule: o.exact || textOnly ? "exact" : "auto" },
    tabStops: o.tabs,
    indent: o.indent,
  });
};

const NONE = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const NO_BORDERS = { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE };
const CELL_NO_BORDERS = { top: NONE, bottom: NONE, left: NONE, right: NONE };
const M0 = { top: 0, bottom: 0, left: 0, right: 0 };
const MG = { top: GAP, bottom: GAP, left: GAP, right: GAP };
const RULE = { style: BorderStyle.SINGLE, size: 4, color: "BBBBBB" };

const cell = (children, width, o = {}) =>
  new TableCell({
    children,
    width: { size: width, type: WidthType.DXA },
    verticalAlign: o.valign || VerticalAlign.TOP,
    shading: o.fill ? { type: ShadingType.CLEAR, color: "auto", fill: o.fill } : undefined,
    margins: o.margins || MG,
    borders: o.borders || CELL_NO_BORDERS,
    columnSpan: o.span,
    rowSpan: o.rowSpan,
  });

const table = (widths, rows, o = {}) =>
  new Table({
    width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA },
    columnWidths: widths,
    indent: o.indent ? { size: o.indent, type: WidthType.DXA } : undefined,
    borders: o.borders || NO_BORDERS,
    layout: TableLayoutType.FIXED,
    rows: rows.map(
      (r) =>
        new TableRow({
          children: r.cells,
          height: r.height ? { value: r.height, rule: HeightRule.EXACT } : undefined,
          cantSplit: true,
        })
    ),
  });

const tiny = () => p([t("", { pt: 1 })], { exact: SEP });

const img = (file, [wDxa, hDxa]) =>
  new ImageRun({
    type: file.endsWith(".png") ? "png" : "jpg",
    data: fs.readFileSync(file),
    transformation: { width: Math.round(wDxa / 15), height: Math.round(hDxa / 15) },
  });

const EMU = (dxa) => Math.round(dxa * 635);
const floating = (file, xDxa, yDxa, [wPx, hPx], z) =>
  new ImageRun({
    type: "png",
    data: fs.readFileSync(A(file)),
    transformation: { width: Math.round(wPx), height: Math.round(hPx) },
    floating: {
      horizontalPosition: { relative: HorizontalPositionRelativeFrom.PAGE, offset: EMU(xDxa) },
      verticalPosition: { relative: VerticalPositionRelativeFrom.PAGE, offset: EMU(yDxa) },
      wrap: { type: TextWrappingType.NONE },
      allowOverlap: true,
      behindDocument: false,
      lockAnchor: true,
      zIndex: z,
    },
  });

// 見出し（金枠・紺のひし形の印＋Times New Roman。文字を少し上げて印の中心にそろえる）
const heading = (label) =>
  new Paragraph({
    children: [img(A("icon_mark.png"), [270, 270]), t("  " + label, { pt: 13, font: TIMES, raise: 4 })],  // raise は半ポイント単位（4＝2pt 上げる）
    spacing: { before: 0, after: 0, line: 340, lineRule: "exact" },  // 印が欠けない高さで固定（従来の行＋段落後と同じ合計）
  });

// ---------- 浮動の重ねもの（未公開ラベル・差し込み枠のキャプション） ----------
// 写真を差し替えても残るよう、ページ基準の浮動画像にしている
const siteX = TOP.cols[0] + TOP.cols[1] + GAP;
const roadX = siteX + TOP.cols[2];
const photoY = TOP.title + GAP;
const capX = (x, [wImg], key, inset = 0) => x + wImg - caps[key][0] * 15 - 75 - inset;
const capY = photoY + IMG.site[1] - caps.site[1] * 15 - 75;
const overlays = p(
  [
    floating("label_unpublished.png", SAFE_X + GAP + 80, SAFE_TOP + GAP + 80, caps.label, 5),
    floating("cap_site.png", capX(siteX, IMG.site, "site"), capY, caps.site, 6),
    floating("cap_road.png", capX(roadX, IMG.road, "road", SAFE_X), capY, caps.road, 7),
    t("", { pt: 1 }),
  ],
  { exact: SEP }
);

// ---------- 上段：メイン写真＋帯＋写真3枚 ----------
const topTable = table(TOP.cols, [
  {
    height: TOP.title,
    cells: [
      cell([p(img(A("p_gaikan.jpg"), IMG.hero))], TOP.cols[0], { rowSpan: 2, margins: { ...M0, right: GAP, bottom: GAP } }),
      cell([p(img(A("band.png"), IMG.band))], TOP.right, { span: 3, margins: M0 }),
    ],
  },
  {
    height: TOP.photos,
    cells: [
      cell([p(img(A("p_naikan.jpg"), IMG.naikan))], TOP.cols[1]),
      cell([p(img(A("site_photo.jpg"), IMG.site))], TOP.cols[2]),
      cell([p(img(A("road_photo.jpg"), IMG.road))], TOP.cols[3], { margins: { ...MG, right: 0 } }),
    ],
  },
]);

// ---------- 中段左：金色の枠＋ Life information ----------
// 道路距離（m）はご担当者の確認値。徒歩分数は 80m＝1分・1分未満切上げで計算する
const walk = (m) => `約${m}m 徒歩${Math.ceil(m / 80)}分`;
const life = [
  ["セント・メリーズ・インターナショナル・スクール", 100],
  ["五島美術館", 400],
  ["区立上野毛自然公園", 640],
  ["区立瀬田中学校", 650],
  ["区立瀬田小学校", 670],
  ["二子玉川ライズ", 800],
  ["区立二子玉川公園", 800],
  ["玉川高島屋S・C", 910],
].map(([name, m]) => [name, walk(m)]);
const goldH = GOLD_BOX.h * 3 + GOLD_BOX.gap * 2;
const leftCol = [
  p(img(A("gold_boxes.png"), [GOLD_W, goldH])),
  p([t("", { pt: 2 })], { exact: 50 }),
  p([t("－Life information－", { pt: 12, bold: true, font: TIMES })], { after: 30, indent: { left: LIFE_IND } }),
  // 長い施設名は参考図面と同じく一段小さい文字にする
  ...life.map(([name, d]) =>
    p([t("・", { pt: 5.5 }), t(name, { pt: name.length > 16 ? 6.2 : 7.4 }), t("\t" + d, { pt: 7.4 })], { tabs: [{ type: TabStopType.RIGHT, position: LIFE_TAB }], exact: 200, indent: { left: LIFE_IND } })
  ),
  p([t("※徒歩分数は道路距離80m＝1分で換算（1分未満切上げ）", { pt: 6, color: "555555" })], { before: 30, indent: { left: LIFE_IND } }),
];

// ---------- 中段右：キャッチ・Land・Floor plan・Map・周辺写真 ----------
const ruled = { ...CELL_NO_BORDERS, left: RULE };
const midTable = table(MID.cols, [
  {
    height: MID.catch,
    cells: [
      cell(leftCol, MID.cols[0], { rowSpan: 2, margins: { top: 60, bottom: 0, left: 0, right: 40 } }),
      cell([p(img(A("catch.png"), IMG.catch))], MID.right, { span: 4, margins: { ...M0, right: SAFE_X } }),
    ],
  },
  {
    height: MID.body,
    cells: [
      cell([heading("Land"), p(img(A("p_landplan.png"), IMG.land), { align: AlignmentType.CENTER, before: 60 })], MID.cols[1], {
        margins: { top: 40, bottom: 0, left: 80, right: 40 },
        borders: ruled,
      }),
      cell(
        [
          heading("Floor plan"),
          p(img(A("floorplan_wip.png"), IMG.floor), { align: AlignmentType.CENTER, before: 40 }),
          p([t("※参考プランは掲載物件における建築プランの一例であり、本プランの建築が義務付けられるものではありません。", { pt: 6, color: "444444" })], { before: 50, mul: 1.35 }),
        ],
        MID.cols[2],
        { margins: { top: 40, bottom: 0, left: 80, right: 40 }, borders: ruled }
      ),
      cell([heading("Map"), p(img(A("map.png"), IMG.map), { align: AlignmentType.CENTER })], MID.cols[3], {
        margins: { top: 40, bottom: 0, left: 40, right: 40 },
        borders: ruled,
      }),
      cell([p(img(A("p_takashimaya.jpg"), IMG.side)), p(img(A("p_rise.jpg"), IMG.side), { before: GAP * 2 })], MID.cols[4], { margins: { ...MG, right: 0, bottom: 0 } }),
    ],
  },
]);

// ---------- 下段：物件概要 ----------
const g = (s) => t(s, { pt: 7 });
const note = (s) => t(s, { pt: 6.3, color: "444444" });
const outline = [
  [g("［物件概要］■所在／世田谷区瀬田1丁目　■交通／東急田園都市線・大井町線「二子玉川」駅 徒歩11分、東急大井町線「上野毛」駅 徒歩8分　■地目／宅地　■権利／所有権　■土地面積／492.56m²（約148.9坪・公簿）　■私道負担／無")],
  [g("■用途地域／第一種低層住居専用地域　■建ぺい率／50％（40％）　■容積率／100％　■高度地区／第一種高度地区　■絶対高さ制限／10m　■防火指定／準防火地域　■敷地面積の最低限度／80m²　■日影規制／4時間・2.5時間（測定面1.5m）")],
  [g("■その他法令上の制限／第二種風致地区（建ぺい率40％・外壁後退 道路2m・隣地1.5m）、緑化地域、宅地造成等工事規制区域、国分寺崖線保全整備地区、景観計画区域（風景づくり重点区域）、埋蔵文化財包蔵地（鎌ヶ谷遺跡、瀬田遺跡・瀬田城跡）")],
  [g("■接道状況／北東側 約5.8m公道（間口約15.82m）　■現況／古家あり　■引渡し／現況渡し・時期相談　■建築条件／無　■取引態様／媒介　■取引条件の有効期限／令和9年3月20日迄")],
  [note("※外観・内観パースは参考プランの完成予想図（イメージ）であり、実際とは異なります。　※地図は周辺の概略で、敷地の位置を示すものではありません。　※図面と現況が異なる場合は現況を優先とさせていただきます。")],
];
const outlineTable = table([INNER], [
  {
    height: H.outline,
    cells: [
      cell(outline.map((runs) => p(runs, { mul: 1.5 })), INNER, {
        margins: { top: 50, bottom: 0, left: 120, right: 80 },
        borders: { ...CELL_NO_BORDERS, top: { style: BorderStyle.SINGLE, size: 6, color: "B8A06A" } },
      }),
    ],
  },
], { indent: SAFE_X });

// ---------- 社名帯（既存図面と同じ） ----------
const FOOT = [2600, 6100, 3300, INNER - 2600 - 6100 - 3300];
const assoc = "■東京都知事免許(5)第81306号　■(公社)全日本不動産協会会員　■(公財)東日本不動産流通機構会員　■(一社)不動産流通経営協会(FRK)　■(公社)首都圏不動産公正取引協議会加盟";
const BOX = { style: BorderStyle.SINGLE, size: 6, color: "333333", space: 1 };
const footerTable = table(FOOT, [
  {
    height: 220,
    cells: [cell([p([t(assoc, { pt: 5.5, font: GOTH, color: "333333" })], { indent: { left: 2500 } })], INNER, { fill: GRAY, span: 4, margins: { top: 30, bottom: 0, left: 100, right: 0 } })],
  },
  {
    height: H.footer - 220,
    cells: [
      cell([p([t("Landix", { pt: 30, bold: true, color: RED, font: SANS })], { align: AlignmentType.CENTER })], FOOT[0], { fill: GRAY, valign: VerticalAlign.CENTER, margins: M0 }),
      cell(
        [
          p([t("株式会社 ", { pt: 9, font: GOTH, bold: true }), t("ランディックス", { pt: 14, font: GOTH, bold: true }), t("  ", { pt: 9, font: GOTH }), t(" 桜新町本店 ", { pt: 11, color: "FFFFFF", bg: RED, font: GOTH }), t(" 定休日・火曜／水曜 ", { pt: 9.5, color: "FFFFFF", bg: "333333", font: GOTH })]),
          p([t("〒154-0014　東京都世田谷区新町3-22-2", { pt: 8, font: GOTH })], { indent: { left: 1500 }, before: 20 }),
        ],
        FOOT[1],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: M0 }
      ),
      cell(
        [
          p([t(" ランディックス　桜新町　｜ 検索 ", { pt: 9, font: GOTH, bold: true, border: BOX, bg: "FFFFFF" })], { align: AlignmentType.CENTER }),
          p([t("https://landix.jp/", { pt: 10, font: SANS, spacing: 30 })], { align: AlignmentType.CENTER, before: 30 }),
        ],
        FOOT[2],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: M0 }
      ),
      cell(
        [p([t(" tel ", { pt: 10, color: RED, font: SANS, border: { style: BorderStyle.SINGLE, size: 8, color: RED, space: 1 } }), t("  03-3427-7711", { pt: 25, color: RED, font: SANS })], { align: AlignmentType.CENTER })],
        FOOT[3],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: { ...M0, right: 120 } }
      ),
    ],
  },
], { indent: SAFE_X });

// ---------- 組版 ----------
const doc = new Document({
  creator: "株式会社ランディックス",
  title: "世田谷区瀬田1丁目 売地 販売図面",
  fonts: [{ name: MINCHO_NAME, data: fs.readFileSync(A("fonts/ShipporiMinchoB1-Bold-embed.ttf")), characterSet: CharacterSet.JIS }],
  styles: { default: { document: { run: { font: MIN, size: 18 }, paragraph: { spacing: { before: 0, after: 0, line: 240 } } } } },
  sections: [
    {
      properties: {
        page: {
          size: { width: 11906, height: 16838, orientation: PageOrientation.LANDSCAPE },
          margin: { top: 0, bottom: 0, left: 0, right: 0, header: 0, footer: 0 },  // 写真を用紙の端まで
        },
      },
      // 浮動の重ねものは上段の直後の段落に付ける（用紙の最上部に余白を作らないため）
      children: [topTable, overlays, midTable, tiny(), outlineTable, tiny(), footerTable, tiny()],
    },
  ],
});

const out = path.join(HERE, "瀬田1丁目_売地_販売図面.docx");
Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(out, buf);
  console.log(py("finalize_docx.py", out).trim(), buf.length);
});
