// 瀬田1丁目 売地 販売図面（A4横・1枚）を Word で書き出す。
// 構成はランディックスの既存図面（瀬田1丁目・代田2丁目）に合わせる：
//   写真3枚 → 紺の物件名・価格帯 → キャッチ → POINT/Life info・区画図・Floor plan・周辺写真 → 物件概要 → 社名帯
// 使い方: node build_docx.js   （先に build_images.py が走る）
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell,
  WidthType, BorderStyle, ShadingType, AlignmentType, VerticalAlign, HeightRule,
  PageOrientation, TabStopType, TableLayoutType, HorizontalPositionRelativeFrom,
  VerticalPositionRelativeFrom, TextWrappingType,
} = require("docx");

const HERE = __dirname;
const A = (f) => path.join(HERE, "assets", f);

// ---------- 寸法（DXA: 1440 = 1inch, 1px = 15DXA） ----------
const PAGE_W = 16838, PAGE_H = 11906, MARGIN = 300;
const W = PAGE_W - MARGIN * 2;           // 16238
const SEP = 20;                           // 表と表の間の極小段落
const GAP = 25;                           // 写真まわりの余白（片側）
const H = { photos: 3850, band: 1100, catch: 520, main: 3750, outline: 1040, footer: 900 };
const COL = {
  photos: [7300, 4600, 4338],
  band: [5900, 4300, 6038],
  main: [5700, 3200, 3800, 3538],
};
const IMG = {
  site: [COL.photos[0] - GAP * 2, H.photos - GAP * 2],
  road: [COL.photos[1] - GAP * 2, H.photos - GAP * 2],
  top3: [COL.photos[2] - GAP * 2, H.photos - GAP * 2],
  side: [COL.main[3] - GAP * 2, H.main / 2 - GAP * 2],
  floor: [3560, 2600],
};

// 画像素材を同じ寸法で作る
const capSizes = JSON.parse(
  execFileSync("python3", ["-I", path.join(HERE, "build_images.py"), JSON.stringify(IMG)]).toString()
);

// ---------- 色・書体 ----------
const NAVY = "162B48", GOLD = "D9BC7A", RED = "C8102E", INK = "222222", GRAY = "F1F1F1";
const MIN = { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "游明朝" };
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
  });
  run._pt = o.pt || 9;
  return run;
};

// 文字だけの段落は行高を「固定値」にする。Word の游明朝・游ゴシックは「1行」指定だと
// 行間がかなり広がり、高さ固定の表で文字が切れるため（画像を含む段落は自動のまま）。
const p = (children, o = {}) => {
  const kids = Array.isArray(children) ? children : [children];
  const textOnly = kids.every((k) => k._pt);
  const maxPt = textOnly ? Math.max(...kids.map((k) => k._pt)) : 0;
  const ratio = (o.line || 240) / 240;
  const line = o.lineRule === "exact" ? o.line : textOnly ? Math.round(maxPt * 20 * 1.22 * ratio) : o.line || 240;
  const lineRule = o.lineRule === "exact" || textOnly ? "exact" : "auto";
  return new Paragraph({
    children: kids,
    alignment: o.align || AlignmentType.LEFT,
    spacing: { before: o.before || 0, after: o.after || 0, line, lineRule },
    tabStops: o.tabs,
    indent: o.indent,
  });
};

const NONE = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const NO_BORDERS = { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE };
const CELL_NO_BORDERS = { top: NONE, bottom: NONE, left: NONE, right: NONE };

const cell = (children, width, o = {}) =>
  new TableCell({
    children,
    width: { size: width, type: WidthType.DXA },
    verticalAlign: o.valign || VerticalAlign.TOP,
    shading: o.fill ? { type: ShadingType.CLEAR, color: "auto", fill: o.fill } : undefined,
    margins: o.margins || { top: GAP, bottom: GAP, left: GAP, right: GAP },
    borders: o.borders || CELL_NO_BORDERS,
    columnSpan: o.span,
  });

const table = (widths, rows, o = {}) =>
  new Table({
    width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA },
    columnWidths: widths,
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

// 表どうしを Word が結合しないよう、高さ1pt相当の段落を挟む
const sep = () => p([t("", { pt: 1 })], { line: SEP, lineRule: "exact" });

const img = (file, [wDxa, hDxa], type) =>
  new ImageRun({
    type: type || (file.endsWith(".png") ? "png" : "jpg"),
    data: fs.readFileSync(A(file)),
    transformation: { width: Math.round(wDxa / 15), height: Math.round(hDxa / 15) },
  });

const EMU = (dxa) => Math.round(dxa * 635);
const floating = (file, xDxa, yDxa, wPx, hPx, z) =>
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

const heading = (label) =>
  p([t("❀ ", { pt: 11, color: "A8243A" }), t(label, { pt: 12.5, color: INK })], { after: 40 });

// ---------- 1. 写真（現地写真・前面道路は差し替え枠） ----------
const photoRow = table(COL.photos, [
  {
    height: H.photos,
    cells: [
      cell([p(img("site_photo.jpg", IMG.site))], COL.photos[0]),
      cell([p(img("road_photo.jpg", IMG.road))], COL.photos[1]),
      cell([p(img("p_takashimaya.jpg", IMG.top3))], COL.photos[2]),
    ],
  },
]);

// 重ねもの（未公開ラベル・キャプション）は写真を差し替えても残るよう、ページ基準の浮動画像にする
const top0 = MARGIN + SEP + GAP;
const siteX = MARGIN + GAP, roadX = MARGIN + COL.photos[0] + GAP;
const capW = (k) => capSizes[k][0], capHt = (k) => capSizes[k][1];
const overlays = p(
  [
    floating("label_unpublished.png", siteX + 110, top0 + 110, 30, 30 * 3 + 6, 5),
    floating("cap_site.png", siteX + IMG.site[0] - capW("site") * 15 - 90, top0 + IMG.site[1] - capHt("site") * 15 - 90, capW("site"), capHt("site"), 6),
    floating("cap_road.png", roadX + IMG.road[0] - capW("road") * 15 - 90, top0 + IMG.road[1] - capHt("road") * 15 - 90, capW("road"), capHt("road"), 7),
    t("", { pt: 1 }),
  ],
  { line: SEP, lineRule: "exact" }
);

// ---------- 2. 物件名・価格・交通（紺帯） ----------
const GOLD_LINE = { style: BorderStyle.SINGLE, size: 10, color: GOLD };
const accessLine = (line, station, min) =>
  p(
    [
      t(line, { pt: 7.5, color: "FFFFFF" }),
      t(`「${station}」`, { pt: 13.5, color: "FFFFFF", bold: true }),
      t("駅 徒歩", { pt: 8, color: "FFFFFF" }),
      t(` ${min}`, { pt: 15, color: "FFFFFF", bold: true }),
      t("分", { pt: 9, color: "FFFFFF" }),
    ],
    { align: AlignmentType.RIGHT, line: 260 }
  );

const accessCell = table([1000, COL.band[2] - 1000 - 120], [
  {
    cells: [
      cell([p(img("access_badge.png", [720, 720]), { align: AlignmentType.CENTER })], 1000, { valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }),
      cell(
        [accessLine("東急田園都市線・大井町線", "二子玉川", 10), accessLine("東急大井町線", "上野毛", 9)],
        COL.band[2] - 1000 - 120,
        { valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }
      ),
    ],
  },
]);

const bandRow = table(
  COL.band,
  [
    {
      height: H.band,
      cells: [
        cell(
          [
            p([t("世田谷区瀬田1丁目", { pt: 22, bold: true, color: "FFFFFF", spacing: 10 }), t("　売地", { pt: 22, bold: true, color: "FFFFFF" })], { line: 240 }),
            p([t("Setagaya SETA 1 / LAND", { pt: 8.5, italic: true, color: "D5DBE6", spacing: 30 })], { before: 20 }),
          ],
          COL.band[0],
          { fill: NAVY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 300, right: 0 } }
        ),
        cell(
          [
            p(
              [
                t(" 販売価格 ", { pt: 10, color: "FFFFFF", border: { style: BorderStyle.SINGLE, size: 6, color: "FFFFFF", space: 1 } }),
                t(" ", { pt: 10 }),
                t("6", { pt: 34, bold: true, color: GOLD }),
                t("億", { pt: 20, bold: true, color: GOLD }),
                t("5,000", { pt: 34, bold: true, color: GOLD }),
                t("万円", { pt: 15, bold: true, color: GOLD }),
              ],
              { align: AlignmentType.CENTER, line: 240 }
            ),
          ],
          COL.band[1],
          { fill: NAVY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }
        ),
        cell([accessCell, p([t("", { pt: 1 })], { line: SEP, lineRule: "exact" })], COL.band[2], {
          fill: NAVY,
          valign: VerticalAlign.CENTER,
          margins: { top: 0, bottom: 0, left: 0, right: 220 },
        }),
      ],
    },
  ],
  { borders: { top: GOLD_LINE, bottom: GOLD_LINE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE } }
);

// ---------- 3. キャッチコピー ----------
const catchRow = table([W], [
  {
    height: H.catch,
    cells: [
      cell(
        [
          p(
            [
              t("国分寺崖線の緑に抱かれ、二子玉川を日常に。", { pt: 17, bold: true, color: NAVY, spacing: 10 }),
              t("492.56", { pt: 20, bold: true, color: RED }),
              t("㎡", { pt: 14, bold: true, color: RED }),
              t("の悠然たる邸宅地。", { pt: 17, bold: true, color: NAVY, spacing: 10 }),
            ],
            { align: AlignmentType.CENTER }
          ),
        ],
        W,
        { valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }
      ),
    ],
  },
]);

// ---------- 4. メイン（POINT・Life info／区画図／Floor plan／周辺写真） ----------
const LEFT_IN = COL.main[0] - 160;
const points = [
  ["01", "二子玉川・上野毛　2駅2路線が利用可能"],
  ["02", "約148.9坪・間口約15.8mのゆとりある敷地"],
  ["03", "北東側 約5.8m公道に面した開放的な立地"],
];
const WHITE_GAP = { style: BorderStyle.SINGLE, size: 18, color: "FFFFFF" };
const pointTable = table(
  [780, LEFT_IN - 780],
  points.map(([n, text]) => ({
    height: 400,
    cells: [
      cell(
        [p([t("POINT", { pt: 4.5, color: "FFFFFF", font: SANS })], { align: AlignmentType.CENTER, line: 160 }), p([t(n, { pt: 10, color: "FFFFFF", bold: true })], { align: AlignmentType.CENTER, line: 200 })],
        780,
        { fill: NAVY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 }, borders: { top: NONE, bottom: NONE, left: NONE, right: { style: BorderStyle.SINGLE, size: 8, color: "FFFFFF" } } }
      ),
      cell([p([t(text, { pt: 11, bold: true, color: "FFFFFF" })])], LEFT_IN - 780, {
        fill: NAVY,
        valign: VerticalAlign.CENTER,
        margins: { top: 0, bottom: 0, left: 140, right: 0 },
      }),
    ],
  })),
  { borders: { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: WHITE_GAP, insideVertical: NONE } }
);

// 道路距離は OpenStreetMap の道路網で最短経路を計算（80m=1分、端数切上げ）
const life = [
  ["セント・メリーズ・インターナショナル・スクール", "約120m（徒歩2分）"],
  ["世田谷上野毛郵便局", "約330m（徒歩5分）"],
  ["区立瀬田中学校", "約650m（徒歩9分）"],
  ["区立瀬田小学校", "約690m（徒歩9分）"],
  ["二子玉川ライズ", "約840m（徒歩11分）"],
  ["玉川高島屋S・C", "約870m（徒歩11分）"],
  ["区立二子玉川公園", "約970m（徒歩13分）"],
];
const lifeParas = life.map(([name, d]) =>
  p([t("◆", { pt: 7, color: NAVY }), t(name, { pt: 8.2 }), t("\t" + d, { pt: 8.2 })], {
    tabs: [{ type: TabStopType.RIGHT, position: LEFT_IN - 40, leader: "dot" }],
    line: 285,
  })
);

const leftCol = [
  pointTable,
  p([t("", { pt: 2 })], { line: 80, lineRule: "exact" }),
  heading("Life information"),
  ...lifeParas,
  p([t("※徒歩分数は道路距離80m＝1分で換算（1分未満切上げ）", { pt: 6.5, font: GOTH, color: "555555" })], { before: 20 }),
];

const LAND_W = 2950, LAND_H = Math.round(LAND_W * 682 / 615);
const mainRow = table(COL.main, [
  {
    height: H.main,
    cells: [
      cell(leftCol, COL.main[0], { margins: { top: 60, bottom: 0, left: 80, right: 80 } }),
      cell(
        [heading("Land plan"), p(img("../src/landplan.png", [LAND_W, LAND_H], "png"), { align: AlignmentType.CENTER })],
        COL.main[1],
        { margins: { top: 60, bottom: 0, left: 80, right: 40 } }
      ),
      cell(
        [
          heading("Floor plan"),
          p(img("floorplan_wip.png", IMG.floor), { align: AlignmentType.CENTER, before: 40 }),
          p([t("※本プランは参考プラン（一例）であり、お好きなハウスメーカー・工務店で建築いただけます。", { pt: 6.5, font: GOTH, color: "444444" })], { before: 60, line: 220 }),
        ],
        COL.main[2],
        { margins: { top: 60, bottom: 0, left: 100, right: 60 } }
      ),
      cell(
        [p(img("p_rise.jpg", IMG.side), { line: 240 }), p(img("p_shakeshack.jpg", IMG.side), { before: GAP * 2 })],
        COL.main[3],
        { margins: { top: GAP, bottom: 0, left: GAP, right: GAP } }
      ),
    ],
  },
]);

// ---------- 5. 物件概要 ----------
const g = (s) => t(s, { pt: 7, font: GOTH });
const gb = (s) => t(s, { pt: 7, font: GOTH, bold: true });
const outline = [
  [gb("【物件概要】"), g("■所在／世田谷区瀬田1丁目　■交通／東急田園都市線・大井町線「二子玉川」駅 徒歩10分、東急大井町線「上野毛」駅 徒歩9分　■地目／宅地　■権利／所有権　■土地面積／492.56㎡（約148.99坪・公簿）　■私道負担／無")],
  [g("■用途地域／第一種低層住居専用地域　■建ぺい率／50％（40％）　■容積率／100％　■高度地区／第一種高度地区　■絶対高さ制限／10m　■防火指定／準防火地域　■敷地面積の最低限度／80㎡　■日影規制／4時間・2.5時間（測定面1.5m）")],
  [g("■その他法令上の制限／第二種風致地区（建ぺい率40％・外壁後退 道路2m・隣地1.5m）、緑化地域、宅地造成等工事規制区域、国分寺崖線保全整備地区、景観計画区域（風景づくり重点区域）、埋蔵文化財包蔵地（鎌ヶ谷遺跡、瀬田遺跡・瀬田城跡）")],
  [g("■接道状況／北東側 約5.8m公道（間口約15.82m）　■現況／古家あり（共同住宅・車庫　延床面積586.74㎡）　■引渡し／現況渡し・時期相談　■建築条件／無　■取引態様／媒介　■取引条件の有効期限／令和9年3月20日迄")],
  [t("※図面と現況が異なる場合は現況を優先とさせていただきます。", { pt: 6.5, font: GOTH, color: "444444" })],
];
const outlineRow = table([W], [
  {
    height: H.outline,
    cells: [
      cell(outline.map((runs) => p(runs, { line: 228 })), W, {
        margins: { top: 50, bottom: 0, left: 120, right: 80 },
        borders: { top: { style: BorderStyle.SINGLE, size: 6, color: "B8A06A" }, bottom: NONE, left: NONE, right: NONE },
      }),
    ],
  },
]);

// ---------- 6. 社名帯 ----------
const FOOT = [2600, 6100, 3300, W - 2900 - 5500 - 3500];
const assoc = "■東京都知事免許(5)第81306号　■(公社)全日本不動産協会会員　■(公財)東日本不動産流通機構会員　■(一社)不動産流通経営協会(FRK)　■(公社)首都圏不動産公正取引協議会加盟";
const BOX = { style: BorderStyle.SINGLE, size: 6, color: "333333", space: 1 };
const footerRow = table(FOOT, [
  {
    height: 220,
    cells: [cell([p([t(assoc, { pt: 5.5, font: GOTH, color: "333333" })], { indent: { left: 2500 } })], W, { fill: GRAY, span: 4, margins: { top: 30, bottom: 0, left: 100, right: 0 } })],
  },
  {
    height: H.footer - 220,
    cells: [
      cell([p([t("Landix", { pt: 30, bold: true, color: RED, font: SANS })], { align: AlignmentType.CENTER })], FOOT[0], { fill: GRAY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }),
      cell(
        [
          p([t("株式会社 ", { pt: 9, font: GOTH, bold: true }), t("ランディックス", { pt: 14, font: GOTH, bold: true }), t("  ", { pt: 9 }), t(" 桜新町本店 ", { pt: 11, color: "FFFFFF", bg: RED, font: GOTH }), t(" 定休日・火曜／水曜 ", { pt: 9.5, color: "FFFFFF", bg: "333333", font: GOTH })], { line: 260 }),
          p([t("〒154-0014　東京都世田谷区新町3-22-2", { pt: 8, font: GOTH })], { indent: { left: 1500 }, before: 20 }),
        ],
        FOOT[1],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }
      ),
      cell(
        [
          p([t(" ランディックス　桜新町　｜ 検索 ", { pt: 9, font: GOTH, bold: true, border: BOX, bg: "FFFFFF" })], { align: AlignmentType.CENTER, line: 260 }),
          p([t("https://landix.jp/", { pt: 10, font: SANS, spacing: 30 })], { align: AlignmentType.CENTER, before: 30 }),
        ],
        FOOT[2],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 0 } }
      ),
      cell(
        [p([t(" tel ", { pt: 10, color: RED, font: SANS, border: { style: BorderStyle.SINGLE, size: 8, color: RED, space: 1 } }), t("  03-3427-7711", { pt: 25, color: RED, font: SANS })], { align: AlignmentType.CENTER })],
        FOOT[3],
        { fill: GRAY, valign: VerticalAlign.CENTER, margins: { top: 0, bottom: 0, left: 0, right: 120 } }
      ),
    ],
  },
]);

// ---------- 組版 ----------
const doc = new Document({
  creator: "株式会社ランディックス",
  title: "世田谷区瀬田1丁目 売地 販売図面",
  styles: {
    default: {
      document: { run: { font: MIN, size: 18 }, paragraph: { spacing: { before: 0, after: 0, line: 240 } } },
    },
  },
  sections: [
    {
      properties: {
        page: {
          size: { width: 11906, height: 16838, orientation: PageOrientation.LANDSCAPE },
          margin: { top: MARGIN, bottom: 0, left: MARGIN, right: MARGIN, header: 0, footer: 0 },
        },
      },
      children: [overlays, photoRow, sep(), bandRow, sep(), catchRow, sep(), mainRow, sep(), outlineRow, sep(), footerRow, p([t("", { pt: 1 })], { line: SEP, lineRule: "exact" })],
    },
  ],
});

const out = path.join(HERE, "瀬田1丁目_売地_販売図面.docx");
Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(out, buf);
  console.log("wrote", out);
});
