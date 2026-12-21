// 瀬田1丁目 売地 販売図面（A4横・1枚）を Word で書き出す。
// 体裁はランディックスの「瀬田1丁目 売地」図面をベースにする：
//   左上に大きなメイン写真（外観パース）／右上に物件名・価格帯と写真3枚
//   中段左に金色のアピール枠と Life information／中段右にキャッチ・Land・Floor plan・Map・周辺写真
//   下段に物件概要と社名帯
// 使い方: node build_docx.js   （画像素材 build_images.py・地図 build_map.py も合わせて作る）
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
const S = (f) => path.join(HERE, "src", f);

// ---------- 寸法（DXA: 1440 = 1inch, 1px = 15DXA） ----------
const PAGE_W = 16838, MARGIN = 300;
const W = PAGE_W - MARGIN * 2;   // 16238
const SEP = 20;                   // 表と表の間の極小段落
const GAP = 25;                   // 写真まわりの余白（片側）

const TOP = { h: 5000, title: 1500, cols: [6600, 4600, 2500, 2538] };
TOP.photos = TOP.h - TOP.title;
const MID = { catch: 480, body: 3800, cols: [4800, 2400, 2500, 4300, 2238] };
const H = { outline: 1160, footer: 900 };

const IMG = {
  hero: [TOP.cols[0] - GAP * 2, TOP.h - GAP * 2],
  naikan: [TOP.cols[1] - GAP * 2, TOP.photos - GAP * 2],
  site: [TOP.cols[2] - GAP * 2, TOP.photos - GAP * 2],
  road: [TOP.cols[3] - GAP * 2, TOP.photos - GAP * 2],
  side: [MID.cols[4] - GAP * 2, MID.body / 2 - GAP * 2],
  floor: [2360, 2600],
  map: [4220, 3420],
};

// 画像素材と地図を同じ寸法で作る
const caps = JSON.parse(execFileSync("python3", ["-I", path.join(HERE, "build_images.py"), JSON.stringify(IMG)]).toString());
execFileSync("python3", ["-I", path.join(HERE, "build_map.py"), String(IMG.map[0]), String(IMG.map[1])]);

// ---------- 色・書体 ----------
const NAVY = "1E2B46", GOLD = "D9BC7A", GOLD_BOX = "C3A05A", RED = "C8102E", INK = "1A1A1A", GRAY = "F1F1F1", BROWN = "C27B4C";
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

// 見出し（瀬田1丁目の図面と同じ「■ Land」の体裁）
const heading = (label) => p([t("■ ", { pt: 10, color: BROWN }), t(label, { pt: 12 })], { after: 30 });

// ---------- 浮動の重ねもの（未公開ラベル・差し込み枠のキャプション） ----------
// 写真を差し替えても残るよう、ページ基準の浮動画像にしている
const top0 = MARGIN + SEP;
const siteX = MARGIN + TOP.cols[0] + TOP.cols[1] + GAP;
const roadX = siteX + TOP.cols[2];
const photoY = top0 + TOP.title + GAP;
const capX = (x, [wImg], key) => x + wImg - caps[key][0] * 15 - 75;
const capY = photoY + IMG.site[1] - caps.site[1] * 15 - 75;
const overlays = p(
  [
    floating("label_unpublished.png", MARGIN + GAP + 60, top0 + GAP + 40, caps.label, 5),
    floating("cap_site.png", capX(siteX, IMG.site, "site"), capY, caps.site, 6),
    floating("cap_road.png", capX(roadX, IMG.road, "road"), capY, caps.road, 7),
    t("", { pt: 1 }),
  ],
  { exact: SEP }
);

// ---------- 上段：物件名・交通・価格（紺帯） ----------
const TB = [4900, TOP.cols[1] + TOP.cols[2] + TOP.cols[3] - 4900];
const wt = (s, o = {}) => t(s, { color: "FFFFFF", ...o });
const gold = (s, o = {}) => t(s, { color: GOLD, bold: true, ...o });
const labelBox = (s) => wt(` ${s} `, { pt: 8.5, border: { style: BorderStyle.SINGLE, size: 6, color: "FFFFFF", space: 1 } });
const station = (line, name, min) =>
  p([wt(line, { pt: 8 }), wt(`「${name}」`, { pt: 13, bold: true }), wt("駅 徒歩 ", { pt: 8 }), wt(String(min), { pt: 13, bold: true }), wt(" 分", { pt: 8.5 })], { mul: 1.12 });
const titleBand = table(TB, [
  {
    height: 580,
    cells: [
      cell([p([gold("-Seta 1cho-me LAND-", { pt: 12, italic: true, bold: false })], { align: AlignmentType.RIGHT })], TB[0], { valign: VerticalAlign.CENTER, margins: { ...M0, right: 160 } }),
      cell([p([gold("瀬田1丁目　売地", { pt: 24 })])], TB[1], { valign: VerticalAlign.CENTER, margins: { ...M0, left: 60 } }),
    ],
  },
  {
    height: 300,
    cells: [
      cell([p([labelBox("Access")])], TB[0], { valign: VerticalAlign.CENTER, margins: { ...M0, left: 240 } }),
      cell(
        [p([labelBox("販売価格")], { after: 10 }), p([gold("65,000", { pt: 36 }), gold("万円", { pt: 19 })], { mul: 0.98, align: AlignmentType.CENTER })],
        TB[1],
        { rowSpan: 2, margins: { ...M0, left: 60, top: 30 } }
      ),
    ],
  },
  {
    height: 620,
    cells: [
      cell([station("田園都市線・大井町線", "二子玉川", 10), station("大井町線", "上野毛", 9)], TB[0], { valign: VerticalAlign.CENTER, margins: { ...M0, left: 240 } }),
    ],
  },
]);

const topTable = table(TOP.cols, [
  {
    height: TOP.title,
    cells: [
      cell([p(img(A("p_gaikan.jpg"), IMG.hero))], TOP.cols[0], { rowSpan: 2 }),
      cell([titleBand, tiny()], TOP.cols[1] + TOP.cols[2] + TOP.cols[3], { span: 3, fill: NAVY, margins: M0, valign: VerticalAlign.CENTER }),
    ],
  },
  {
    height: TOP.photos,
    cells: [
      cell([p(img(A("p_naikan.jpg"), IMG.naikan))], TOP.cols[1]),
      cell([p(img(A("site_photo.jpg"), IMG.site))], TOP.cols[2]),
      cell([p(img(A("road_photo.jpg"), IMG.road))], TOP.cols[3]),
    ],
  },
]);

// ---------- 中段左：アピール枠（金）＋ Life information ----------
const LEFT_IN = MID.cols[0] - 80;
const appeals = [
  ["北東側 約5.8m公道", "間口約15.8m、開放感ある接道"],
  ["492.56㎡（約148.9坪）の敷地", "静穏とゆとりを備えた、品格ある邸宅地"],
  ["お好きなハウスメーカーで", "唯一無二の邸宅設計を"],
];
// 枠と枠の間は白い行で区切る（罫線の白抜きは LibreOffice 等で消えるため）
const appealTable = table(
  [LEFT_IN],
  appeals.flatMap(([a, b], i) => [
    ...(i ? [{ height: 70, cells: [cell([tiny()], LEFT_IN, { margins: M0 })] }] : []),
    {
      height: 600,
      cells: [
        cell(
          [p([t(a, { pt: 12, bold: true, color: "FFFFFF" })], { align: AlignmentType.CENTER, mul: 1.15 }), p([t(b, { pt: 11.5, bold: true, color: NAVY })], { align: AlignmentType.CENTER, mul: 1.15 })],
          LEFT_IN,
          { fill: GOLD_BOX, valign: VerticalAlign.CENTER, margins: M0 }
        ),
      ],
    },
  ])
);

// 道路距離は OpenStreetMap の道路網で最短経路を計算（80m=1分、端数切上げ）
const life = [
  ["セント・メリーズ・インターナショナル・スクール", "約120m 徒歩2分"],
  ["世田谷上野毛郵便局", "約330m 徒歩5分"],
  ["区立瀬田中学校", "約650m 徒歩9分"],
  ["区立瀬田小学校", "約690m 徒歩9分"],
  ["二子玉川ライズ", "約840m 徒歩11分"],
  ["玉川高島屋S・C", "約870m 徒歩11分"],
  ["区立二子玉川公園", "約970m 徒歩13分"],
];
const leftCol = [
  appealTable,
  p([t("", { pt: 2 })], { exact: 90 }),
  p([t("－Life information－", { pt: 11.5, bold: true })], { after: 30 }),
  ...life.map(([name, d]) =>
    p([t("・", { pt: 5.5 }), t(name, { pt: 7.3 }), t("\t" + d, { pt: 7.3 })], { tabs: [{ type: TabStopType.RIGHT, position: LEFT_IN - 10 }], exact: 230 })
  ),
  p([t("※徒歩分数は道路距離80m＝1分で換算（1分未満切上げ）", { pt: 6.2, font: GOTH, color: "555555" })], { before: 30 }),
];

// ---------- 中段右：キャッチ・Land・Floor plan・Map・周辺写真 ----------
const LAND_W = 2250, LAND_H = Math.round(LAND_W * 682 / 615);
const RIGHT_W = MID.cols[1] + MID.cols[2] + MID.cols[3] + MID.cols[4];
const ruled = { ...CELL_NO_BORDERS, left: RULE };
const midTable = table(MID.cols, [
  {
    height: MID.catch,
    cells: [
      cell(leftCol, MID.cols[0], { rowSpan: 2, margins: { top: 60, bottom: 0, left: 40, right: 40 } }),
      cell(
        [p([t("国分寺崖線の緑に抱かれ、二子玉川を日常に。492.56㎡の悠然たる邸宅地。", { pt: 15.5, bold: true, spacing: 6 })], { align: AlignmentType.CENTER })],
        RIGHT_W,
        { span: 4, valign: VerticalAlign.CENTER, margins: M0 }
      ),
    ],
  },
  {
    height: MID.body,
    cells: [
      cell([heading("Land"), p(img(S("landplan.png"), [LAND_W, LAND_H]), { align: AlignmentType.CENTER, before: 60 })], MID.cols[1], {
        margins: { top: 40, bottom: 0, left: 80, right: 40 },
        borders: ruled,
      }),
      cell(
        [
          heading("Floor plan"),
          p(img(A("floorplan_wip.png"), IMG.floor), { align: AlignmentType.CENTER, before: 40 }),
          p([t("※参考プランは掲載物件における建築プランの一例であり、本プランの建築が義務付けられるものではありません。", { pt: 6, font: GOTH, color: "444444" })], { before: 50, mul: 1.35 }),
        ],
        MID.cols[2],
        { margins: { top: 40, bottom: 0, left: 80, right: 40 }, borders: ruled }
      ),
      cell([heading("Map"), p(img(A("map.png"), IMG.map), { align: AlignmentType.CENTER })], MID.cols[3], {
        margins: { top: 40, bottom: 0, left: 40, right: 40 },
        borders: ruled,
      }),
      cell([p(img(A("p_takashimaya.jpg"), IMG.side)), p(img(A("p_rise.jpg"), IMG.side), { before: GAP * 2 })], MID.cols[4], { margins: { ...MG, bottom: 0 } }),
    ],
  },
]);

// ---------- 下段：物件概要 ----------
const g = (s) => t(s, { pt: 7, font: GOTH });
const gb = (s) => t(s, { pt: 7, font: GOTH, bold: true });
const note = (s) => t(s, { pt: 6.3, font: GOTH, color: "444444" });
const outline = [
  [gb("［物件概要］"), g("■所在／世田谷区瀬田1丁目　■交通／東急田園都市線・大井町線「二子玉川」駅 徒歩10分、東急大井町線「上野毛」駅 徒歩9分　■地目／宅地　■権利／所有権　■土地面積／492.56㎡（約148.99坪・公簿）　■私道負担／無")],
  [g("■用途地域／第一種低層住居専用地域　■建ぺい率／50％（40％）　■容積率／100％　■高度地区／第一種高度地区　■絶対高さ制限／10m　■防火指定／準防火地域　■敷地面積の最低限度／80㎡　■日影規制／4時間・2.5時間（測定面1.5m）")],
  [g("■その他法令上の制限／第二種風致地区（建ぺい率40％・外壁後退 道路2m・隣地1.5m）、緑化地域、宅地造成等工事規制区域、国分寺崖線保全整備地区、景観計画区域（風景づくり重点区域）、埋蔵文化財包蔵地（鎌ヶ谷遺跡、瀬田遺跡・瀬田城跡）")],
  [g("■接道状況／北東側 約5.8m公道（間口約15.82m）　■現況／古家あり（共同住宅・車庫　延床面積586.74㎡）　■引渡し／現況渡し・時期相談　■建築条件／無　■取引態様／媒介　■取引条件の有効期限／令和9年3月20日迄")],
  [note("※外観・内観パースは参考プランの完成予想図（イメージ）であり、実際とは異なります。　※図面と現況が異なる場合は現況を優先とさせていただきます。")],
];
const outlineTable = table([W], [
  {
    height: H.outline,
    cells: [
      cell(outline.map((runs) => p(runs, { mul: 1.55 })), W, {
        margins: { top: 50, bottom: 0, left: 120, right: 80 },
        borders: { ...CELL_NO_BORDERS, top: { style: BorderStyle.SINGLE, size: 6, color: "B8A06A" } },
      }),
    ],
  },
]);

// ---------- 社名帯 ----------
const FOOT = [2600, 6100, 3300, W - 2600 - 6100 - 3300];
const assoc = "■東京都知事免許(5)第81306号　■(公社)全日本不動産協会会員　■(公財)東日本不動産流通機構会員　■(一社)不動産流通経営協会(FRK)　■(公社)首都圏不動産公正取引協議会加盟";
const BOX = { style: BorderStyle.SINGLE, size: 6, color: "333333", space: 1 };
const footerTable = table(FOOT, [
  {
    height: 220,
    cells: [cell([p([t(assoc, { pt: 5.5, font: GOTH, color: "333333" })], { indent: { left: 2500 } })], W, { fill: GRAY, span: 4, margins: { top: 30, bottom: 0, left: 100, right: 0 } })],
  },
  {
    height: H.footer - 220,
    cells: [
      cell([p([t("Landix", { pt: 30, bold: true, color: RED, font: SANS })], { align: AlignmentType.CENTER })], FOOT[0], { fill: GRAY, valign: VerticalAlign.CENTER, margins: M0 }),
      cell(
        [
          p([t("株式会社 ", { pt: 9, font: GOTH, bold: true }), t("ランディックス", { pt: 14, font: GOTH, bold: true }), t("  ", { pt: 9 }), t(" 桜新町本店 ", { pt: 11, color: "FFFFFF", bg: RED, font: GOTH }), t(" 定休日・火曜／水曜 ", { pt: 9.5, color: "FFFFFF", bg: "333333", font: GOTH })]),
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
]);

// ---------- 組版 ----------
const doc = new Document({
  creator: "株式会社ランディックス",
  title: "世田谷区瀬田1丁目 売地 販売図面",
  styles: { default: { document: { run: { font: MIN, size: 18 }, paragraph: { spacing: { before: 0, after: 0, line: 240 } } } } },
  sections: [
    {
      properties: {
        page: {
          size: { width: 11906, height: 16838, orientation: PageOrientation.LANDSCAPE },
          margin: { top: MARGIN, bottom: 0, left: MARGIN, right: MARGIN, header: 0, footer: 0 },
        },
      },
      children: [overlays, topTable, tiny(), midTable, tiny(), outlineTable, tiny(), footerTable, tiny()],
    },
  ],
});

const out = path.join(HERE, "瀬田1丁目_売地_販売図面.docx");
Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(out, buf);
  console.log("wrote", out);
});
