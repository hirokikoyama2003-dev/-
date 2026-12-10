// 目黒区東山一丁目 売地 ― 物件ご提案書（A4横）を生成する。
//   NODE_PATH=<pptxgenjs のある node_modules> node build.js
// 出力: 東山1丁目_物件提案書.pptx（このフォルダ）
"use strict";
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const lu = require("react-icons/lu");

const SKILL_DIR = process.env.PPTX_SKILL_DIR;
const { applyTheme } = require(path.join(SKILL_DIR, "scripts/apply_theme.js"));
// MODE=summary で「物件概要」1ページだけの物件概要書を出力する
const FULL = process.env.MODE !== "summary";
const OUT = path.join(__dirname, FULL ? "東山1丁目_物件提案書.pptx" : "東山1丁目_物件概要書.pptx");

// ───────────────────────── テーマ ─────────────────────────
const HEAD = "Yu Mincho"; // 見出し（游明朝）
const BODY = "Yu Gothic"; // 本文（游ゴシック）
const THEME = {
	name: "Higashiyama Evergreen",
	headFontFace: HEAD,
	bodyFontFace: BODY,
	colors: {
		dk1: "1E2522", // 本文
		lt1: "FFFFFF",
		dk2: "1F3A34", // 深緑（主色）
		lt2: "EEF2EF", // 淡いセージ（カード）
		accent1: "2E5A4E", // 中間の緑
		accent2: "B08D57", // 真鍮（アクセント）
		accent3: "8FA89B", // セージ
		accent4: "D6E0D9", // 薄いセージ（道路・罫線）
		accent5: "5F6964", // 補足文字
		accent6: "D9822B", // 要入力の目印
		hlink: "2E5A4E",
		folHlink: "5F6964",
	},
};
const X = THEME.colors; // hex 専用オプション用

const pres = new pptxgen();
pres.defineLayout({ name: "A4_LANDSCAPE", width: 11.69, height: 8.27 });
pres.layout = "A4_LANDSCAPE";
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };
pres.author = "株式会社ランディックス 古山 拓輝";
pres.company = "株式会社ランディックス";
pres.title = FULL ? "目黒区東山一丁目 売地 物件ご提案書" : "目黒区東山一丁目 売地 物件概要書";
pres.subject = "土地 物件提案書";
const C = pres.SchemeColor;

const W = 11.69;
const H = 8.27;
const L = 0.6; // 左右余白
const R = W - 0.6;
const CW = R - L; // 本文幅
const TOP = 1.62; // 本文の上端

// ───────────────────────── 共通ヘルパー ─────────────────────────
function T(slide, text, opts) {
	slide.addText(text, { isTextBox: true, lang: "ja-JP", ...opts });
}

const iconCache = {};
async function icon(name, hex, size = 256) {
	const key = name + hex;
	if (iconCache[key]) return iconCache[key];
	const Comp = lu[name];
	if (!Comp) throw new Error("icon not found: " + name);
	const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { size, color: "#" + hex, strokeWidth: 1.75 }));
	const png = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
	iconCache[key] = "image/png;base64," + png.toString("base64");
	return iconCache[key];
}

// 丸の中のアイコン（このデッキのモチーフ）
async function iconBadge(slide, name, x, y, d, { fill = C.text2, fg = "FFFFFF", objectName } = {}) {
	slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" }, objectName: (objectName || name) + " badge" });
	const pad = d * 0.24;
	slide.addImage({ data: await icon(name, fg), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad, altText: "", objectName: (objectName || name) + " icon" });
}

function content(sectionTitle, kicker, title) {
	const s = pres.addSlide({ masterName: "CONTENT", sectionTitle });
	s.addText(kicker, { placeholder: "kicker" });
	s.addText(title, { placeholder: "title" });
	return s;
}

// 要入力の枠（担当者が差し替える箇所）
function todoBox(slide, x, y, w, h, text, objectName) {
	slide.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: "FFFFFF" }, line: { color: C.accent6, width: 1.25, dashType: "dash" }, objectName: objectName + " frame" });
	T(slide, text, { x: x + 0.15, y, w: w - 0.3, h, fontSize: 10.5, color: C.accent6, valign: "middle", margin: 0, objectName });
}

// ───────────────────────── 敷地形状（マイソク図面を実測換算） ─────────────────────────
// 販売図面は縮尺どおり（約31.5px/m、各辺長と整合）。図面上の座標(px)をmに換算して使う。
const PX_PER_M = 31.5;
const lotPx = {
	A: [848, 278], // 北側道路 西端
	E: [1338, 218], // 北東 隅切り 北側
	F: [1347, 226], // 北東 隅切り 東側
	D: [1005, 757], // 南端
	C: [708, 566], // 西端
	B: [830, 313],
};
const P = Object.fromEntries(Object.entries(lotPx).map(([k, [x, y]]) => [k, { x: x / PX_PER_M, y: y / PX_PER_M }]));
const LOT = [P.A, P.E, P.F, P.D, P.C, P.B];
const add = (a, b) => ({ x: a.x + b.x, y: a.y + b.y });
const mul = (a, k) => ({ x: a.x * k, y: a.y * k });
const sub = (a, b) => ({ x: a.x - b.x, y: a.y - b.y });
const unit = (v) => { const n = Math.hypot(v.x, v.y); return { x: v.x / n, y: v.y / n }; };
const uN = unit(sub(P.E, P.A)); // 北側道路方向
const nN = { x: uN.y, y: -uN.x }; // 北向き法線
const uE = unit(sub(P.D, P.F)); // 東側道路方向（北→南）
const nE = { x: uE.y, y: -uE.x }; // 東向き法線
const NORTH_W = 15.07;
const EAST_W = 3.55;
const SETBACK = (4 - EAST_W) / 2; // 道路中心から2m（両側後退と仮定した概略）
const northRoad = [add(P.A, mul(uN, -5.5)), add(P.E, mul(uN, 5.5)), add(add(P.E, mul(uN, 5.5)), mul(nN, NORTH_W)), add(add(P.A, mul(uN, -5.5)), mul(nN, NORTH_W))];
const eStart = add(P.F, mul(uE, -2));
const eEnd = add(P.D, mul(uE, 3.2));
const eastRoad = [add(eStart, mul(nE, SETBACK)), add(eEnd, mul(nE, SETBACK)), add(eEnd, mul(nE, SETBACK + EAST_W)), add(eStart, mul(nE, SETBACK + EAST_W))];
const setbackStrip = [P.F, P.D, add(P.D, mul(nE, SETBACK)), add(P.F, mul(nE, SETBACK))];

// polys を (x,y,w,h) に収める変換を作る
function fitter(polys, box) {
	const pts = polys.flat();
	const minX = Math.min(...pts.map((p) => p.x)), maxX = Math.max(...pts.map((p) => p.x));
	const minY = Math.min(...pts.map((p) => p.y)), maxY = Math.max(...pts.map((p) => p.y));
	const k = Math.min(box.w / (maxX - minX), box.h / (maxY - minY));
	const ox = box.x + (box.w - (maxX - minX) * k) / 2;
	const oy = box.y + (box.h - (maxY - minY) * k) / 2;
	return { k, at: (p) => ({ x: ox + (p.x - minX) * k, y: oy + (p.y - minY) * k }) };
}

function drawPoly(slide, poly, tf, opts) {
	const pts = poly.map(tf.at);
	const minX = Math.min(...pts.map((p) => p.x)), minY = Math.min(...pts.map((p) => p.y));
	const maxX = Math.max(...pts.map((p) => p.x)), maxY = Math.max(...pts.map((p) => p.y));
	const points = pts.map((p) => ({ x: p.x - minX, y: p.y - minY }));
	points.push({ close: true });
	slide.addShape(pres.shapes.CUSTOM_GEOMETRY, { x: minX, y: minY, w: Math.max(maxX - minX, 0.01), h: Math.max(maxY - minY, 0.01), points, ...opts });
}

// 辺に沿った寸法ラベル（文字は常に正立）
function edgeLabel(slide, a, b, tf, text, offsetIn, opts = {}) {
	const pa = tf.at(a), pb = tf.at(b);
	let ang = (Math.atan2(pb.y - pa.y, pb.x - pa.x) * 180) / Math.PI;
	if (ang > 90) ang -= 180;
	if (ang <= -90) ang += 180;
	const mid = { x: (pa.x + pb.x) / 2, y: (pa.y + pb.y) / 2 };
	const d = unit(sub(pb, pa));
	const n = { x: d.y, y: -d.x };
	const c = add(mid, mul(n, offsetIn));
	const w = opts.w || 0.9, h = 0.26;
	T(slide, text, { x: c.x - w / 2, y: c.y - h / 2, w, h, rotate: ang, align: "center", valign: "middle", fontSize: opts.fontSize || 10, color: opts.color || C.text1, bold: !!opts.bold, margin: 0, objectName: "dim " + text });
}

function northArrow(slide, x, y, colorScheme, objectName = "north arrow") {
	slide.addShape(pres.shapes.LINE, { x: x + 0.15, y: y + 0.28, w: 0, h: 0.55, line: { color: colorScheme, width: 1.5, endArrowType: "triangle" }, flipV: true, objectName });
	T(slide, "N", { x, y: y - 0.02, w: 0.3, h: 0.28, fontSize: 12, bold: true, color: colorScheme, align: "center", margin: 0, fontFace: HEAD, objectName: objectName + " N" });
}

// ───────────────────────── レイアウト ─────────────────────────
pres.defineSlideMaster({
	title: "COVER",
	background: { color: C.text2 },
	objects: [],
});
pres.defineSlideMaster({
	title: "CONTENT",
	background: { color: C.background1 },
	margin: [0.6, 0.6, 0.75, 0.6],
	objects: [
		{ placeholder: { options: { name: "kicker", type: "body", x: L, y: 0.42, w: 8, h: 0.28, fontSize: 10, bold: true, color: C.accent2, charSpacing: 2, margin: 0, valign: "middle" }, text: "" } },
		{ placeholder: { options: { name: "title", type: "title", x: L, y: 0.72, w: CW, h: 0.62, fontSize: 24, fontFace: HEAD, color: C.text2, margin: 0, valign: "middle", align: "left" }, text: "" } },
		{ text: { text: FULL ? "目黒区東山一丁目 売地 ｜ 物件ご提案書" : "目黒区東山一丁目 売地 ｜ 物件概要書", options: { x: L, y: 7.8, w: 5, h: 0.25, fontSize: 9, color: C.accent5, margin: 0, valign: "middle", lang: "ja-JP" } } },
		{ text: { text: FULL ? "株式会社ランディックス" : "株式会社ランディックス 桜新町本店　担当 古山 拓輝　080-5489-4552", options: { x: 4.6, y: 7.8, w: FULL ? 5.9 : 6.49, h: 0.25, fontSize: 9, color: C.accent5, margin: 0, align: "right", valign: "middle", lang: "ja-JP" } } },
	],
	slideNumber: FULL ? { x: 10.6, y: 7.8, w: 0.49, h: 0.25, fontSize: 9, color: C.text2, align: "right", margin: 0 } : undefined,
});
pres.defineSlideMaster({
	title: "CLOSING",
	background: { color: C.text2 },
	objects: [],
});

// ───────────────────────── 数値 ─────────────────────────
const PRICE_MAN = 35000; // 万円
const AREA = 179.53; // ㎡（有効宅地面積）
const TSUBO = 54.3;
const TSUBO_PRICE = PRICE_MAN / TSUBO; // 644.57
const M2_PRICE = PRICE_MAN / AREA; // 194.95
const BLD_AREA = AREA * 0.6; // 107.72
const BLD_AREA_MAX = AREA * 0.8; // 143.62
const FLOOR = AREA * 1.5; // 269.30
const toTsubo = (m2) => m2 / 3.30578;
const f1 = (n) => n.toFixed(1);
const loan = (P, rate) => { const r = rate / 12, n = 420; return (P * r) / (1 - Math.pow(1 + r, -n)); };
const BROKER = (350000000 * 0.03 + 60000) * 1.1; // 11,616,000

async function build() {
	// ═════════ 1. 表紙 ═════════
	if (FULL) pres.addSection({ title: "表紙" });
	if (FULL) {
		const s = pres.addSlide({ masterName: "COVER", sectionTitle: "表紙" });
		T(s, "LAND FOR SALE ｜ 物件ご提案書", { x: 0.8, y: 1.05, w: 6, h: 0.3, fontSize: 11, bold: true, color: C.accent2, charSpacing: 3, margin: 0, objectName: "cover kicker" });
		T(s, "目黒区東山一丁目", { x: 0.8, y: 1.45, w: 6.2, h: 0.95, fontSize: 40, fontFace: HEAD, color: C.background1, margin: 0, valign: "middle", objectName: "cover title" });
		T(s, "建築条件なし 売地", { x: 0.8, y: 2.4, w: 6.2, h: 0.6, fontSize: 24, fontFace: HEAD, color: C.accent3, margin: 0, valign: "middle", objectName: "cover subtitle" });
		T(s, "中目黒・池尻大橋の2駅を使える、\n幅員15mの道路に面した54坪超の角地。", { x: 0.8, y: 3.5, w: 6.2, h: 0.95, fontSize: 16, fontFace: HEAD, color: C.background1, margin: 0, valign: "top", paraSpaceAfter: 2, objectName: "cover catch" });

		const kpis = [
			["価格", "3億5,000万円"],
			["土地面積", "179.53㎡（54.30坪）"],
			["用途地域", "第一種低層住居専用地域"],
		];
		const kx = [0.8, 3.05, 5.3], kw = 2.1;
		kpis.forEach(([lab, val], i) => {
			T(s, lab, { x: kx[i], y: 5.2, w: kw, h: 0.28, fontSize: 10, color: C.accent3, margin: 0, objectName: "cover kpi label " + i });
			T(s, val, { x: kx[i], y: 5.48, w: kw, h: 0.55, fontSize: i === 0 ? 20 : 13, fontFace: HEAD, color: C.background1, margin: 0, valign: "middle", objectName: "cover kpi value " + i });
			if (i > 0) s.addShape(pres.shapes.LINE, { x: kx[i] - 0.15, y: 5.25, w: 0, h: 0.75, line: { color: C.accent1, width: 1 }, objectName: "cover kpi divider " + i });
		});

		// 右側：敷地の輪郭（モチーフ）
		const tf = fitter([LOT], { x: 7.35, y: 1.3, w: 3.7, h: 4.6 });
		drawPoly(s, LOT, tf, { fill: { color: C.text2 }, line: { color: C.accent2, width: 1.75 }, objectName: "cover lot outline" });
		edgeLabel(s, P.A, P.E, tf, "15.63m", 0.22, { color: C.accent2, fontSize: 10 });
		edgeLabel(s, P.F, P.D, tf, "20.11m", 0.22, { color: C.accent2, fontSize: 10 });
		const c = tf.at({ x: (P.A.x + P.D.x + P.C.x + P.F.x) / 4, y: (P.A.y + P.D.y + P.C.y + P.F.y) / 4 });
		T(s, "54.30坪", { x: c.x - 0.9, y: c.y - 0.25, w: 1.8, h: 0.5, fontSize: 18, fontFace: HEAD, color: C.accent2, align: "center", valign: "middle", margin: 0, objectName: "cover lot area" });
		northArrow(s, 10.55, 1.0, C.accent2, "cover north");

		T(s, "株式会社ランディックス 桜新町本店 ｜ 担当 古山 拓輝", { x: 0.8, y: 7.2, w: 6.5, h: 0.3, fontSize: 11, color: C.accent3, margin: 0, objectName: "cover agent" });
		T(s, "2026年12月", { x: 8.6, y: 7.2, w: 2.3, h: 0.3, fontSize: 11, color: C.accent3, margin: 0, align: "right", objectName: "cover date" });
		s.addNotes("表紙。最初に「駅2つ・15m道路・54坪超・建築条件なし」の4点を一言で伝える。価格は3億5,000万円、坪単価は約645万円。");
	}

	// ═════════ 2. ハイライト ═════════
	if (FULL) pres.addSection({ title: "物件の魅力" });
	if (FULL) {
		const s = content("物件の魅力", "01  HIGHLIGHTS", "この土地の4つの価値");
		const stats = [
			["3億5,000万円", "販売価格"],
			["約" + f1(TSUBO_PRICE) + "万円", "坪単価（54.30坪）"],
			["179.53㎡", "有効宅地面積（54.30坪）"],
			["約" + f1(FLOOR) + "㎡", "延床の上限目安（容積率150%）"],
		];
		const sw = CW / 4;
		stats.forEach(([v, lab], i) => {
			const x = L + i * sw;
			T(s, v, { x, y: TOP, w: sw - 0.2, h: 0.55, fontSize: 22, fontFace: HEAD, color: C.text2, margin: 0, valign: "middle", objectName: "stat value " + i });
			T(s, lab, { x, y: TOP + 0.55, w: sw - 0.2, h: 0.3, fontSize: 10.5, color: C.accent5, margin: 0, objectName: "stat label " + i });
			if (i > 0) s.addShape(pres.shapes.LINE, { x: x - 0.15, y: TOP + 0.05, w: 0, h: 0.75, line: { color: C.accent4, width: 1 }, objectName: "stat divider " + i });
		});

		const cards = [
			["LuTrainFront", "2駅2路線、渋谷へは1駅", "池尻大橋駅 徒歩12分（東急田園都市線、渋谷まで1駅・約3分）、中目黒駅 徒歩14分（東急東横線・東京メトロ日比谷線）。都心にも横浜方面にも動きやすい立地です。"],
			["LuSignpost", "幅員15mの道路に面する角地", "北側は幅員15.07mの道路に15.63m、東側は幅員3.55mの道路に20.11m接する二方道路。前面が大きく開け、斜線制限の影響も受けにくい敷地です。"],
			["LuRuler", "50坪超のゆとりある敷地", "敷地面積の最低限度（70㎡）が定められた落ち着いた住宅地で、179.53㎡の広さ。庭・駐車スペース・二世帯住宅なども計画しやすい規模です。"],
			["LuHouse", "建築条件なし・現況更地", "お好きなハウスメーカー・工務店・建築家で建築できます。現況は更地で、建物の解体は不要。検討用のラフプランもご用意しています。"],
		];
		const cw = (CW - 0.3) / 2, ch = 2.15, cy0 = 2.75;
		for (let i = 0; i < 4; i++) {
			const [ic, head, body] = cards[i];
			const x = L + (i % 2) * (cw + 0.3), y = cy0 + Math.floor(i / 2) * (ch + 0.25);
			s.addShape(pres.shapes.RECTANGLE, { x, y, w: cw, h: ch, fill: { color: C.background2 }, line: { type: "none" }, objectName: "card " + i });
			await iconBadge(s, ic, x + 0.3, y + 0.3, 0.62);
			T(s, head, { x: x + 1.1, y: y + 0.3, w: cw - 1.35, h: 0.62, fontSize: 16, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "card head " + i });
			T(s, body, { x: x + 1.1, y: y + 1.0, w: cw - 1.35, h: ch - 1.2, fontSize: 12, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.25, objectName: "card body " + i });
		}
		s.addNotes("4つの強み。特に「15m道路の角地」は、日当たり・開放感だけでなく、斜線制限や日影規制の面でも建物の計画に有利な点を強調する。延床上限は容積率150%で約269㎡（約81坪）。");
	}

	// ═════════ 3. 物件概要 ═════════
	pres.addSection({ title: "物件の詳細" });
	{
		const s = content("物件の詳細", FULL ? "02  OUTLINE" : "OUTLINE", FULL ? "物件概要" : "物件概要　目黒区東山一丁目 売地");
		const lab = (t) => ({ text: t, options: { fill: { color: C.background2 }, bold: true, color: C.text2, fontSize: 10.5, valign: "middle" } });
		const val = (t, extra = {}) => ({ text: t, options: { color: C.text1, fontSize: 10.5, valign: "middle", ...extra } });
		const todo = (t) => val(t, { color: C.accent6, bold: true });
		const left = [
			[lab("価格"), val([{ text: "35,000万円", options: { bold: true, fontSize: 13, color: C.text2 } }, { text: "\n坪単価 約" + f1(TSUBO_PRICE) + "万円／㎡単価 約" + f1(M2_PRICE) + "万円", options: { fontSize: 10 } }])],
			[lab("所在地\n（住居表示）"), val("東京都目黒区東山一丁目34-12")],
			[lab("所在地（地番）"), val("目黒区東山一丁目1139-32\n目黒区東山二丁目1058-27")],
			[lab("交通"), val("東急田園都市線「池尻大橋」駅 徒歩12分\n東急東横線・東京メトロ日比谷線\n「中目黒」駅 徒歩14分")],
			[lab("土地面積"), val("179.53㎡（54.30坪）※有効宅地面積")],
			[lab("地目／権利"), val("宅地／所有権")],
			[lab("現況／引渡し"), val("更地／要相談")],
			[lab("建築条件"), val("なし")],
		];
		const right = [
			[lab("用途地域"), val("第一種低層住居専用地域")],
			[lab("建ぺい率／容積率"), val("60%／150%")],
			[lab("防火地域"), val("準防火地域")],
			[lab("高度地区"), val("第一種高度地区")],
			[lab("日影規制"), val("4h-2.5h（測定面1.5m）")],
			[lab("敷地面積の\n最低限度"), val("70㎡")],
			[lab("接道状況"), val("北側 幅員15.07mの道路に15.63m接道\n東側 幅員3.55mの道路に20.11m接道")],
			[lab("設備"), val("都市ガス・公営水道・公共下水")],
			[lab("取引態様"), todo("【要記入】")],
		];
		const tw = (CW - 0.3) / 2;
		const tOpts = { w: tw, colW: [1.45, tw - 1.45], border: { type: "solid", pt: 0.75, color: X.accent4 }, margin: [0.06, 0.1, 0.06, 0.1], fontSize: 10.5 };
		s.addTable(left, { x: L, y: TOP, ...tOpts, rowH: [0.74, 0.58, 0.66, 0.9, 0.5, 0.5, 0.5, 0.5], objectName: "outline table left" });
		s.addTable(right, { x: L + tw + 0.3, y: TOP, ...tOpts, rowH: [0.5, 0.5, 0.5, 0.5, 0.5, 0.58, 0.74, 0.5, 0.56], objectName: "outline table right" });
		T(s, "※徒歩分数は道路距離80mを1分として算出（端数切り上げ）。※セットバック部分の面積・登記面積は、測量図・登記事項証明書でご確認ください。※現況と本資料が異なる場合は現況を優先します。", { x: L, y: 6.95, w: CW, h: 0.5, fontSize: 9.5, color: C.accent5, margin: 0, valign: "top", objectName: "outline footnote" });
		s.addNotes("物件概要。地番は東山一丁目と二丁目の2筆にまたがる点に触れておく。取引態様は社内で確認のうえ記入すること。");
	}

	// ═════════ 4. 敷地図 ═════════
	if (FULL) {
		const s = content("物件の詳細", "03  SITE PLAN", "敷地形状と接道状況");
		s.addShape(pres.shapes.RECTANGLE, { x: L, y: TOP, w: 6.0, h: 5.75, fill: { color: "FFFFFF" }, line: { color: C.accent4, width: 0.75 }, objectName: "site panel" });
		const tf = fitter([northRoad, eastRoad, LOT], { x: L + 0.35, y: TOP + 0.3, w: 5.3, h: 4.85 });
		drawPoly(s, eastRoad, tf, { fill: { color: C.accent4 }, line: { type: "none" }, objectName: "east road" });
		drawPoly(s, northRoad, tf, { fill: { color: C.accent4 }, line: { type: "none" }, objectName: "north road" });
		drawPoly(s, setbackStrip, tf, { fill: { color: C.accent2 }, line: { color: C.accent2, width: 2.5 }, objectName: "setback strip" });
		drawPoly(s, LOT, tf, { fill: { color: C.background2 }, line: { color: C.text2, width: 1.75 }, objectName: "lot" });

		// 道路名（道路の向きに合わせて回転）
		const nMid = mul(add(add(P.A, P.E), mul(nN, NORTH_W)), 0.5);
		const nc = tf.at(nMid);
		const nAng = (Math.atan2(uN.y, uN.x) * 180) / Math.PI;
		T(s, "北側道路　幅員 15.07m", { x: nc.x - 1.6, y: nc.y - 0.2, w: 3.2, h: 0.4, rotate: nAng, align: "center", valign: "middle", fontSize: 13, bold: true, color: C.text2, margin: 0, objectName: "north road label" });
		const eMid = mul(add(add(P.F, P.D), mul(nE, 2 * (SETBACK + EAST_W / 2))), 0.5);
		const ec = tf.at(eMid);
		let eAng = (Math.atan2(uE.y, uE.x) * 180) / Math.PI;
		if (eAng > 90) eAng -= 180;
		T(s, "東側道路　幅員 3.55m", { x: ec.x - 1.2, y: ec.y - 0.15, w: 2.4, h: 0.3, rotate: eAng, align: "center", valign: "middle", fontSize: 9.5, bold: true, color: C.text2, margin: 0, objectName: "east road label" });

		// 寸法
		edgeLabel(s, P.A, P.E, tf, "15.63m", -0.18, { bold: true });
		edgeLabel(s, P.F, P.D, tf, "20.11m", -0.2, { bold: true });
		edgeLabel(s, P.D, P.C, tf, "11.29m", 0.2);
		edgeLabel(s, P.C, P.B, tf, "8.91m", 0.22);
		edgeLabel(s, P.B, P.A, tf, "1.21m", 0.22, { w: 0.55 });
		const c = tf.at({ x: (P.A.x + P.D.x + P.C.x + P.F.x) / 4 - 0.8, y: (P.A.y + P.D.y + P.C.y + P.F.y) / 4 - 0.4 });
		T(s, [{ text: "更地", options: { fontSize: 14, bold: true, breakLine: true } }, { text: "179.53㎡", options: { fontSize: 10.5, breakLine: true } }, { text: "（54.30坪）", options: { fontSize: 10.5 } }], { x: c.x - 0.6, y: c.y - 0.42, w: 1.2, h: 0.84, align: "center", valign: "middle", color: C.text2, fontFace: HEAD, margin: 0, objectName: "lot label" });
		northArrow(s, L + 5.4, TOP + 0.2, C.text2, "site north");

		// 凡例
		const ly = TOP + 5.3;
		[["lot", C.background2, "敷地（有効宅地）"], ["setback", C.accent2, "セットバック部分"], ["road", C.accent4, "道路"]].forEach(([k, col, t], i) => {
			const x = L + 0.35 + i * 1.85;
			s.addShape(pres.shapes.RECTANGLE, { x, y: ly + 0.06, w: 0.22, h: 0.16, fill: { color: col }, line: k === "lot" ? { color: C.text2, width: 0.75 } : { type: "none" }, objectName: "legend swatch " + k });
			T(s, t, { x: x + 0.3, y: ly, w: 1.5, h: 0.28, fontSize: 9.5, color: C.accent5, margin: 0, valign: "middle", objectName: "legend " + k });
		});

		// 右側：読み解き
		const rx = L + 6.35, rw = R - rx;
		const pts = [
			["北側：幅員15.07mの道路", "15.63mの間口で接道。道路の反対側まで距離があるため、北側の斜線制限（高度地区）や日影規制の面で有利で、開放感と明るさも得やすい接道です。"],
			["東側：幅員3.55mの道路", "20.11mで接道。幅員4m未満の道路のため、道路中心から2mまでのセットバックが必要です。表示面積179.53㎡は、セットバック部分を除いた有効宅地面積です。"],
			["角地・二方道路", "北東の角は隅切り（0.39m）。二方向に道路が開けるため、玄関・駐車スペース・窓の配置に自由度があります。角地による建ぺい率緩和の可否は目黒区に確認します。"],
		];
		let y = TOP;
		pts.forEach(([h, b], i) => {
			T(s, h, { x: rx, y, w: rw, h: 0.36, fontSize: 14, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "site point head " + i });
			T(s, b, { x: rx, y: y + 0.4, w: rw, h: 1.25, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.2, objectName: "site point body " + i });
			y += 1.8;
		});
		T(s, "※販売図面（縮尺どおり）を基に作成した概略図です。道路の範囲・セットバック幅は概略で、正確な形状は測量図でご確認ください。", { x: rx, y: 7.05, w: rw, h: 0.45, fontSize: 9, color: C.accent5, margin: 0, valign: "top", objectName: "site footnote" });
		s.addNotes("敷地図。販売図面を縮尺どおりに描き直したもの。北側15m道路の幅を実感してもらう。東側は2項道路と思われるため、セットバックの範囲は役所調査・測量図で確認してから説明する。");
	}

	// ═════════ 5. 立地・アクセス ═════════
	if (FULL) pres.addSection({ title: "立地と環境" });
	if (FULL) {
		const s = content("立地と環境", "04  ACCESS", "2駅2路線を使い分けられる立地");
		const px = L, py = TOP, pw = 6.0, ph = 5.75;
		s.addShape(pres.shapes.RECTANGLE, { x: px, y: py, w: pw, h: ph, fill: { color: C.background2 }, line: { type: "none" }, objectName: "map panel" });
		const at = (x, y) => ({ x: px + x, y: py + y });
		const shibuya = at(4.9, 0.75), ikejiri = at(1.55, 1.95), naka = at(4.65, 4.0), site = at(2.75, 3.2), park = at(0.75, 3.55);
		const line = (a, b, opts, name) => {
			const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
			s.addShape(pres.shapes.LINE, { x, y, w: Math.abs(b.x - a.x), h: Math.abs(b.y - a.y), flipH: (b.x < a.x) !== (b.y < a.y) ? true : false, line: opts, objectName: name });
		};
		// 鉄道
		line(ikejiri, shibuya, { color: C.text2, width: 3 }, "rail denentoshi");
		line(naka, shibuya, { color: C.text2, width: 3 }, "rail toyoko");
		line(at(0.35, 2.45), ikejiri, { color: C.text2, width: 3 }, "rail denentoshi west");
		line(naka, at(5.75, 5.35), { color: C.text2, width: 3 }, "rail hibiya");
		// 徒歩
		line(site, ikejiri, { color: C.accent2, width: 2, dashType: "dash" }, "walk ikejiri");
		line(site, naka, { color: C.accent2, width: 2, dashType: "dash" }, "walk naka");
		line(site, park, { color: C.accent3, width: 1.5, dashType: "sysDot" }, "walk park");

		const station = (p, name, sub, dx, dy, w = 1.6) => {
			s.addShape(pres.shapes.OVAL, { x: p.x - 0.14, y: p.y - 0.14, w: 0.28, h: 0.28, fill: { color: "FFFFFF" }, line: { color: C.text2, width: 2.5 }, objectName: "station " + name });
			T(s, [{ text: name, options: { bold: true, fontSize: 12, breakLine: true } }, { text: sub, options: { fontSize: 9 } }], { x: p.x + dx, y: p.y + dy, w, h: 0.5, color: C.text2, margin: 0, valign: "middle", objectName: "station label " + name });
		};
		station(shibuya, "渋谷", "各線乗換", -1.75, -0.25);
		station(ikejiri, "池尻大橋", "東急田園都市線", -0.2, -0.75);
		station(naka, "中目黒", "東急東横線・日比谷線", -1.95, 0.1, 1.7);
		// 物件
		s.addShape(pres.shapes.OVAL, { x: site.x - 0.22, y: site.y - 0.22, w: 0.44, h: 0.44, fill: { color: C.accent2 }, line: { color: "FFFFFF", width: 2 }, objectName: "site marker" });
		T(s, "本物件", { x: site.x - 0.6, y: site.y + 0.25, w: 1.2, h: 0.3, fontSize: 12, bold: true, color: C.text2, align: "center", margin: 0, objectName: "site marker label" });
		s.addShape(pres.shapes.OVAL, { x: park.x - 0.12, y: park.y - 0.12, w: 0.24, h: 0.24, fill: { color: C.accent3 }, line: { type: "none" }, objectName: "park marker" });
		T(s, [{ text: "区立世田谷公園", options: { bold: true, breakLine: true } }, { text: "徒歩13分" }], { x: park.x - 0.45, y: park.y + 0.18, w: 1.4, h: 0.45, fontSize: 9.5, color: C.text2, margin: 0, objectName: "park label" });

		// 区間ラベル
		const tag = (p, text, name, w = 1.25, color = C.text2, fill = "FFFFFF") => {
			s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: p.x - w / 2, y: p.y - 0.16, w, h: 0.32, rectRadius: 0.08, fill: { color: fill }, line: { type: "none" }, objectName: name + " tag" });
			T(s, text, { x: p.x - w / 2, y: p.y - 0.16, w, h: 0.32, fontSize: 10, bold: true, color, align: "center", valign: "middle", margin: 0, objectName: name });
		};
		tag(at(3.25, 1.18), "田園都市線 1駅・約3分", "seg denentoshi", 1.75);
		tag(at(5.15, 2.35), "東横線 2駅", "seg toyoko", 1.05);
		tag(at(2.0, 2.6), "徒歩12分", "seg walk ikejiri", 0.9, C.background1, C.accent2);
		tag(at(3.75, 3.85), "徒歩14分", "seg walk naka", 0.9, C.background1, C.accent2);
		T(s, "二子玉川方面", { x: px + 0.1, y: at(0, 2.6).y, w: 1.2, h: 0.25, fontSize: 9, color: C.accent5, margin: 0, objectName: "dir futako" });
		T(s, "恵比寿・六本木・銀座方面", { x: px + 3.6, y: at(0, 5.4).y, w: 2.3, h: 0.25, fontSize: 9, color: C.accent5, margin: 0, align: "right", objectName: "dir hibiya" });
		T(s, "※概念図です（縮尺・方位は正確ではありません）", { x: px + 0.15, y: py + 0.12, w: 3.5, h: 0.25, fontSize: 9, color: C.accent5, margin: 0, objectName: "map note" });

		// 右側：駅カード
		const rx = L + 6.35, rw = R - rx;
		const cards = [
			["池尻大橋駅", "徒歩12分", "東急田園都市線", "渋谷駅まで1駅・約3分。東京メトロ半蔵門線へ直通し、表参道・大手町方面へも乗り換えなしで向かえます。"],
			["中目黒駅", "徒歩14分", "東急東横線・東京メトロ日比谷線", "東横線で渋谷・横浜方面へ。日比谷線は中目黒が始発駅で、恵比寿・六本木・銀座方面へ乗り換えなしでアクセスできます。"],
		];
		let y = TOP;
		for (let i = 0; i < cards.length; i++) {
			const [st, walk, lines, body] = cards[i];
			s.addShape(pres.shapes.RECTANGLE, { x: rx, y, w: rw, h: 2.3, fill: { color: "FFFFFF" }, line: { color: C.accent4, width: 1 }, objectName: "station card " + i });
			await iconBadge(s, "LuTrainFront", rx + 0.25, y + 0.25, 0.55);
			T(s, st, { x: rx + 0.95, y: y + 0.22, w: 1.9, h: 0.35, fontSize: 16, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "station card name " + i });
			T(s, walk, { x: rx + rw - 1.45, y: y + 0.22, w: 1.25, h: 0.35, fontSize: 16, fontFace: HEAD, color: C.accent2, bold: true, margin: 0, align: "right", valign: "middle", objectName: "station card walk " + i });
			T(s, lines, { x: rx + 0.95, y: y + 0.58, w: rw - 1.15, h: 0.28, fontSize: 10.5, color: C.accent5, margin: 0, valign: "middle", objectName: "station card lines " + i });
			T(s, body, { x: rx + 0.25, y: y + 1.0, w: rw - 0.5, h: 1.4, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.2, objectName: "station card body " + i });
			y += 2.55;
		}
		T(s, "※所要時間は日中平常時の目安で、時間帯により異なります。", { x: rx, y: TOP + 5.05, w: rw, h: 0.3, fontSize: 9, color: C.accent5, margin: 0, objectName: "access footnote" });
		s.addNotes("アクセス。池尻大橋は渋谷まで1駅、中目黒は日比谷線の始発駅。通勤先に合わせて2駅を使い分けられる点を伝える。所要時間は案内時に乗換案内で確認しておく。");
	}

	// ═════════ 6. 周辺環境 ═════════
	if (FULL) {
		const s = content("立地と環境", "05  LIFE INFORMATION", "徒歩5分圏に、日常の拠点がそろう");
		const items = [
			["東山中学校（徒歩1分）", 90],
			["セブンイレブン（徒歩2分）", 220],
			["東山小学校（徒歩4分）", 380],
			["スーパーリコス（徒歩5分）", 410],
			["自衛隊中央病院（徒歩5分）", 430],
			["区立世田谷公園（徒歩13分）", 1050],
		];
		s.addChart(pres.charts.BAR, [{ name: "距離", labels: items.map((d) => d[0]), values: items.map((d) => d[1]) }], {
			x: L, y: TOP, w: 6.0, h: 5.45, barDir: "bar", catAxisOrientation: "maxMin",
			chartColors: [X.accent1], barGapWidthPct: 55,
			showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '#,##0"m"', dataLabelColor: X.dk1, dataLabelFontSize: 10, dataLabelFontFace: BODY,
			catAxisLabelColor: X.dk1, catAxisLabelFontSize: 10.5, catAxisLabelFontFace: BODY, catAxisLineShow: false,
			valAxisHidden: true, valAxisMaxVal: 1300, valGridLine: { style: "none" }, catGridLine: { style: "none" },
			showLegend: false, showTitle: true, title: "本物件からの距離", titleFontSize: 12, titleColor: X.dk2, titleFontFace: BODY,
			objectName: "distance chart",
		});
		const rx = L + 6.35, rw = R - rx;
		const rows = [
			["LuSchool", "教育", "東山中学校 徒歩1分（約90m）\n東山小学校 徒歩4分（約380m）"],
			["LuShoppingCart", "買い物", "セブンイレブン 徒歩2分（約220m）\nスーパーリコス 徒歩5分（約410m）"],
			["LuHospital", "医療", "自衛隊中央病院 徒歩5分（約430m）"],
			["LuTrees", "公園", "区立世田谷公園 徒歩13分（約1,050m）"],
		];
		let y = TOP + 0.05;
		for (let i = 0; i < rows.length; i++) {
			const [ic, h, b] = rows[i];
			await iconBadge(s, ic, rx, y, 0.55);
			T(s, h, { x: rx + 0.75, y: y - 0.02, w: rw - 0.75, h: 0.3, fontSize: 13, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "life head " + i });
			T(s, b, { x: rx + 0.75, y: y + 0.3, w: rw - 0.75, h: 0.75, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.15, objectName: "life body " + i });
			y += 1.22;
		}
		T(s, "※距離・徒歩分数は販売図面の記載によります。通学区域は目黒区教育委員会でご確認ください。", { x: rx, y: 6.75, w: rw, h: 0.55, fontSize: 9.5, color: C.accent5, margin: 0, valign: "top", objectName: "life footnote" });
		s.addNotes("生活環境。中学校が徒歩1分、小学校が徒歩4分。子育て世帯には通学区域の確認を約束しておく。");
	}

	// ═════════ 7. 法令上の制限 ═════════
	if (FULL) pres.addSection({ title: "建築計画" });
	if (FULL) {
		const s = content("建築計画", "06  REGULATIONS", "法令上の制限と、この土地での読み解き");
		const hd = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 11, valign: "middle" } });
		const k = (t) => ({ text: t, options: { bold: true, color: C.text2, fill: { color: C.background2 }, fontSize: 11, valign: "middle" } });
		const v = (t) => ({ text: t, options: { color: C.text1, fontSize: 11, valign: "middle" } });
		const pt = (t) => ({ text: t, options: { color: C.text1, fontSize: 11, valign: "middle" } });
		const rows = [
			[hd("項目"), hd("内容"), hd("この土地でのポイント")],
			[k("用途地域"), v("第一種低層住居専用地域"), pt("低層住宅中心の落ち着いた街並みが守られる地域です。建物の高さには絶対高さの制限（10mまたは12m、都市計画で指定）があります。")],
			[k("建ぺい率"), v("60%"), pt("建築面積の上限は約" + f1(BLD_AREA) + "㎡（約" + f1(toTsubo(BLD_AREA)) + "坪）。準防火地域内の耐火・準耐火建築物等で+10%、角地の指定に該当すればさらに+10%（最大80%＝約" + f1(BLD_AREA_MAX) + "㎡）。適用可否は要確認。")],
			[k("容積率"), v("150%"), pt("延床面積の上限は約" + f1(FLOOR) + "㎡（約" + f1(toTsubo(FLOOR)) + "坪）。前面道路の幅員が12m以上のため、道路幅員による容積率の低減はありません。")],
			[k("高度地区"), v("第一種高度地区"), pt("真北方向の隣地境界（道路の場合は反対側の境界）から「5m＋水平距離×0.6」の斜線。北側が幅員15.07mの道路のため、道路側の制限は緩やかです。")],
			[k("日影規制"), v("4h-2.5h\n測定面1.5m"), pt("軒の高さ7m超または地上3階以上の建物が対象。北側の道路幅員が10mを超えるため、道路側では規制の緩和が受けられます。")],
			[k("防火地域"), v("準防火地域"), pt("規模・階数に応じた防火性能が必要です（地上3階建ては準耐火建築物等）。建ぺい率の緩和とあわせて設計で検討します。")],
			[k("敷地面積の最低限度"), v("70㎡"), pt("将来分割する場合も各区画70㎡以上が必要です。179.53㎡のため、面積上は2区画への分割も可能です。")],
		];
		s.addTable(rows, { x: L, y: TOP, w: CW, colW: [1.75, 2.05, CW - 3.8], rowH: [0.4, 0.7, 0.8, 0.7, 0.7, 0.7, 0.7, 0.7], border: { type: "solid", pt: 0.75, color: X.accent4 }, margin: [0.06, 0.12, 0.06, 0.12], objectName: "regulation table" });
		T(s, "※本ページは概要の説明です。実際に建てられる規模は、設計者による法規チェックと目黒区への確認でご判断ください。", { x: L, y: 7.35, w: CW, h: 0.3, fontSize: 9.5, color: C.accent5, margin: 0, objectName: "regulation footnote" });
		s.addNotes("法令制限。数字の羅列ではなく「この土地では何が有利か」を説明する。建ぺい率の緩和（準耐火で+10%、角地指定で+10%）と、北側15m道路による斜線・日影の有利さが要点。絶対高さの数値と角地指定の可否は目黒区で確認してから断定すること。");
	}

	// ═════════ 8. 建築ボリューム ═════════
	if (FULL) {
		const s = content("建築計画", "07  VOLUME", "どのくらいの家が建てられるか");
		const stats = [
			["建築面積の上限", "約" + f1(BLD_AREA) + "㎡", "約" + f1(toTsubo(BLD_AREA)) + "坪（建ぺい率60%）", "緩和が使える場合 最大 約" + f1(BLD_AREA_MAX) + "㎡（80%）"],
			["延床面積の上限", "約" + f1(FLOOR) + "㎡", "約" + f1(toTsubo(FLOOR)) + "坪（容積率150%）", "前面道路による容積率の低減なし"],
			["地下室・車庫の緩和", "延床を拡大", "容積率に算入しない部分あり", "住宅の地下室は延床の1/3まで、車庫は1/5まで不算入"],
		];
		const sw = (CW - 0.6) / 3;
		stats.forEach(([lab, big, sub, note], i) => {
			const x = L + i * (sw + 0.3);
			s.addShape(pres.shapes.RECTANGLE, { x, y: TOP, w: sw, h: 1.95, fill: { color: i === 2 ? C.background1 : C.background2 }, line: i === 2 ? { color: C.accent4, width: 1 } : { type: "none" }, objectName: "volume card " + i });
			T(s, lab, { x: x + 0.25, y: TOP + 0.18, w: sw - 0.5, h: 0.3, fontSize: 11, bold: true, color: C.accent5, margin: 0, objectName: "volume label " + i });
			T(s, big, { x: x + 0.25, y: TOP + 0.5, w: sw - 0.5, h: 0.6, fontSize: 26, fontFace: HEAD, color: C.text2, margin: 0, valign: "middle", objectName: "volume value " + i });
			T(s, sub, { x: x + 0.25, y: TOP + 1.12, w: sw - 0.5, h: 0.3, fontSize: 11, color: C.text1, margin: 0, objectName: "volume sub " + i });
			T(s, note, { x: x + 0.25, y: TOP + 1.45, w: sw - 0.5, h: 0.4, fontSize: 9.5, color: C.accent5, margin: 0, valign: "top", objectName: "volume note " + i });
		});

		const y0 = TOP + 2.3;
		T(s, "プランニングのアイデア", { x: L, y: y0, w: 5.5, h: 0.36, fontSize: 15, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "ideas head" });
		const ideas = [
			["LuSun", "北側の15m道路に建物を寄せ、南側に庭を確保する配置で、日当たりとプライバシーを両立"],
			["LuCar", "二方道路を活かし、駐車スペースと玄関アプローチを分けた計画"],
			["LuLayers", "延床80坪クラスの規模を活かした二世帯住宅・ホームオフィス"],
			["LuHouse", "地下室の緩和を使ったシアタールーム・大型収納など"],
		];
		let y = y0 + 0.5;
		for (let i = 0; i < ideas.length; i++) {
			await iconBadge(s, ideas[i][0], L, y, 0.46, { fill: C.background2, fg: X.dk2 });
			T(s, ideas[i][1], { x: L + 0.62, y: y - 0.04, w: 4.95, h: 0.56, fontSize: 11.5, color: C.text1, margin: 0, valign: "middle", objectName: "idea " + i });
			y += 0.72;
		}
		const bx = L + 5.95, bw = R - bx;
		todoBox(s, bx, y0, bw, 3.05, "【差し込み】ラフプラン（別紙）の配置図・間取り図をここに貼り付けてください。\n図の下に「建物延床○○㎡・○LDK・駐車○台」などの要点を添えると伝わりやすくなります。", "rough plan placeholder");
		T(s, "※数値は有効宅地面積179.53㎡からの概算です。実際の規模は高さ制限・日影規制・設計条件で変わります。", { x: L, y: 7.15, w: CW, h: 0.3, fontSize: 9.5, color: C.accent5, margin: 0, objectName: "volume footnote" });
		s.addNotes("ボリューム。建ぺい率・容積率からの上限と、地下室・車庫の容積率不算入の考え方。ラフプランを右側に貼ってから使うこと。");
	}

	// ═════════ 9. 価格の考え方 ═════════
	if (FULL) pres.addSection({ title: "価格と資金計画" });
	if (FULL) {
		const s = content("価格と資金計画", "08  PRICE", "価格の考え方と周辺の地価水準");
		const st = [
			["販売価格", "3億5,000万円"],
			["坪単価", "約" + f1(TSUBO_PRICE) + "万円"],
			["㎡単価", "約" + f1(M2_PRICE) + "万円"],
		];
		st.forEach(([lab, val], i) => {
			const y = TOP + i * 1.05;
			T(s, lab, { x: L, y, w: 3.0, h: 0.3, fontSize: 11, color: C.accent5, margin: 0, objectName: "price label " + i });
			T(s, val, { x: L, y: y + 0.3, w: 3.0, h: 0.6, fontSize: i === 0 ? 26 : 22, fontFace: HEAD, color: C.text2, margin: 0, valign: "middle", objectName: "price value " + i });
		});
		const cats = ["本物件（販売価格）", "公示地価 東山・平均", "公示地価 東山3丁目\n（池尻大橋駅160m）", "公示地価 東山3丁目\n（池尻大橋駅280m）"];
		s.addChart(pres.charts.BAR, [{ name: "㎡単価", labels: cats, values: [Math.round(M2_PRICE * 10) / 10, 134.5, 135.0, 134.0] }], {
			x: L + 3.3, y: TOP - 0.05, w: CW - 3.3, h: 3.25, barDir: "bar", catAxisOrientation: "maxMin",
			chartColors: [X.accent2, X.accent3, X.accent3, X.accent3], barGapWidthPct: 50,
			showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"万円"', dataLabelColor: X.dk1, dataLabelFontSize: 10, dataLabelFontFace: BODY,
			catAxisLabelColor: X.dk1, catAxisLabelFontSize: 10, catAxisLabelFontFace: BODY, catAxisLineShow: false,
			valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 240, valGridLine: { style: "none" }, catGridLine: { style: "none" },
			showLegend: false, showTitle: true, title: "㎡あたり単価の比較", titleFontSize: 12, titleColor: X.dk2, titleFontFace: BODY,
			objectName: "price chart",
		});
		T(s, "2026年の地価公示（1月1日時点）では、東山の住宅地は前年比 約+15% と大きく上昇しました。公示地価は標準的な土地の価格水準を示すもので、実際の取引価格には、角地であること、幅員の広い道路に接すること、まとまった規模であることなど、個々の土地の条件が反映されます。", { x: L + 3.3, y: TOP + 3.3, w: CW - 3.3, h: 1.05, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.2, objectName: "price comment" });
		todoBox(s, L, TOP + 4.5, CW, 0.85, "【要入力】近隣の成約事例（レインズ）2〜3件を表で掲載してください：所在（丁目まで）／土地面積／坪単価／接道／成約時期。売出事例と分けて示すと説得力が増します。", "comps placeholder");
		T(s, "出典：国土交通省「地価公示」（令和8年1月1日時点）。東山の平均値は同地区の公示地点から集計した値です。", { x: L, y: 7.15, w: CW, h: 0.3, fontSize: 9.5, color: C.accent5, margin: 0, objectName: "price source" });
		s.addNotes("価格。公示地価との比較は隠さず示し、そのうえで角地・15m道路・規模という個別要因を説明する。必ずレインズの成約事例を入れてから使うこと（ここが価格の納得感を左右する）。");
	}

	// ═════════ 10. 総予算 ═════════
	if (FULL) {
		const s = content("価格と資金計画", "09  BUDGET", "総予算の目安（土地＋諸費用＋建物）");
		const FEES = 1700; // 万円（目安）
		const builds = [150, 200, 250].map((t) => t * 80);
		const totals = builds.map((b) => PRICE_MAN + FEES + b);
		const labels = builds.map((b, i) => "建築費 坪" + [150, 200, 250][i] + "万円\n総額 約" + (totals[i] / 10000).toFixed(2) + "億円");
		s.addChart(pres.charts.BAR, [
			{ name: "土地代金", labels, values: [PRICE_MAN, PRICE_MAN, PRICE_MAN] },
			{ name: "諸費用（目安）", labels, values: [FEES, FEES, FEES] },
			{ name: "建物（延床約80坪）", labels, values: builds },
		], {
			x: L, y: TOP, w: 5.9, h: 5.4, barDir: "col", barGrouping: "stacked", barGapWidthPct: 60,
			chartColors: [X.dk2, X.accent2, X.accent3],
			showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: '#,##0', dataLabelColor: "FFFFFF", dataLabelFontSize: 9.5, dataLabelFontFace: BODY,
			catAxisLabelColor: X.dk1, catAxisLabelFontSize: 10, catAxisLabelFontFace: BODY, catAxisLineShow: false,
			valAxisHidden: true, valAxisMinVal: 0, valGridLine: { style: "none" }, catGridLine: { style: "none" },
			showLegend: true, legendPos: "t", legendFontSize: 10, legendFontFace: BODY, legendColor: X.dk1,
			showTitle: true, title: "総予算のイメージ（単位：万円）", titleFontSize: 12, titleColor: X.dk2, titleFontFace: BODY,
			objectName: "budget chart",
		});
		const rx = L + 6.25, rw = R - rx;
		T(s, "土地購入時の主な諸費用", { x: rx, y: TOP, w: rw, h: 0.36, fontSize: 14, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "fees head" });
		const k = (t) => ({ text: t, options: { color: C.text1, fontSize: 10.5, valign: "middle" } });
		const v = (t, b) => ({ text: t, options: { color: C.text2, fontSize: 10.5, valign: "middle", align: "right", bold: !!b } });
		const rows = [
			[k("仲介手数料（上限・税込）"), v("1,161万6,000円", true)],
			[k("印紙税（売買契約書・軽減後）"), v("6万円", true)],
			[k("登録免許税（所有権移転）"), v("評価額×1.5%※")],
			[k("不動産取得税"), v("評価額×1/2×3%※")],
			[k("司法書士報酬・税の精算金"), v("実費")],
			[k("ローン関係費用（利用時）"), v("借入額の2%程度")],
			[{ text: "諸費用合計の目安", options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 11, valign: "middle" } }, { text: "約1,500〜1,800万円", options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 11, valign: "middle", align: "right" } }],
		];
		s.addTable(rows, { x: rx, y: TOP + 0.45, w: rw, colW: [2.35, rw - 2.35], rowH: [0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.5], border: { type: "solid", pt: 0.75, color: X.accent4 }, margin: [0.05, 0.1, 0.05, 0.1], objectName: "fees table" });
		T(s, "※評価額＝固定資産税評価額。登録免許税の軽減税率には適用期限があり、税額は税制改正の状況と評価額で変わります。不動産取得税は住宅の新築で軽減を受けられる場合があります。※建築費は延床約80坪を想定した目安で、構造・仕様・地盤により大きく変動します。設計料・外構・建物の登記・家具などは別途です。", { x: rx, y: TOP + 3.75, w: rw, h: 1.6, fontSize: 9.5, color: C.accent5, margin: 0, valign: "top", lineSpacingMultiple: 1.15, objectName: "budget footnote" });
		s.addNotes("総予算。土地3.5億＋諸費用約1,700万＋建物。建物は坪150・200・250万円の3パターン（延床80坪）。仲介手数料は上限額で計算。税額は評価額が分かり次第、正確な数字に差し替える。");
	}

	// ═════════ 11. 返済試算 ═════════
	if (FULL) {
		const s = content("価格と資金計画", "10  LOAN", "住宅ローン返済額の試算");
		const rates = [0.008, 0.012, 0.018];
		const amounts = [2e8, 3e8, 4e8];
		const man = (yen) => (yen / 10000).toFixed(1) + "万円";
		const hd = (t, a = "center") => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 12, valign: "middle", align: a } });
		const rows = [[hd("借入額", "left"), ...rates.map((r) => hd("金利 " + (r * 100).toFixed(1) + "%"))]];
		amounts.forEach((a) => {
			rows.push([
				{ text: a / 1e8 + "億円", options: { bold: true, color: C.text2, fill: { color: C.background2 }, fontSize: 13, valign: "middle" } },
				...rates.map((r) => ({ text: [{ text: "月々 " + man(loan(a, r)), options: { bold: true, fontSize: 14, color: C.text1, breakLine: true } }, { text: "総返済 約" + (loan(a, r) * 420 / 1e8).toFixed(2) + "億円", options: { fontSize: 10, color: C.accent5 } }], options: { align: "center", valign: "middle" } })),
			]);
		});
		s.addTable(rows, { x: L, y: TOP, w: 7.3, colW: [1.6, 1.9, 1.9, 1.9], rowH: [0.5, 1.15, 1.15, 1.15], border: { type: "solid", pt: 0.75, color: X.accent4 }, margin: [0.06, 0.12, 0.06, 0.12], objectName: "loan table" });
		T(s, "試算条件：返済期間35年・元利均等返済・ボーナス返済なし。金利は全期間一定と仮定した試算用の数値で、実際の金利・融資条件は金融機関の審査によります。", { x: L, y: TOP + 4.1, w: 7.3, h: 0.6, fontSize: 10, color: C.accent5, margin: 0, valign: "top", objectName: "loan conditions" });

		const rx = L + 7.65, rw = R - rx;
		s.addShape(pres.shapes.RECTANGLE, { x: rx, y: TOP, w: rw, h: 3.95, fill: { color: C.background2 }, line: { type: "none" }, objectName: "loan tip card" });
		await iconBadge(s, "LuLightbulb", rx + 0.25, TOP + 0.25, 0.5);
		T(s, "土地先行購入の注意点", { x: rx + 0.25, y: TOP + 0.85, w: rw - 0.5, h: 0.35, fontSize: 13, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "loan tip head" });
		T(s, "注文住宅では土地の決済が建物の完成より先になるため、土地代金の融資（土地先行融資・つなぎ融資など）の手配が必要です。建築会社・金融機関とスケジュールを早めにすり合わせておくと安心です。", { x: rx + 0.25, y: TOP + 1.3, w: rw - 0.5, h: 2.5, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.2, objectName: "loan tip body" });

		const by = TOP + 4.85;
		todoBox(s, L, by, CW, 0.75, "【任意】お客様の自己資金・ご希望の借入額が分かれば、この欄に個別の資金計画（自己資金／借入額／月々の返済額）を記入してください。", "personal plan placeholder");
		s.addNotes("返済試算。金利0.8・1.2・1.8%の3パターンで感応度を見せる。実際の金利は提携金融機関の最新条件で確認。土地先行融資・つなぎ融資の段取りを早めに説明する。");
	}

	// ═════════ 12. 購入の流れ ═════════
	if (FULL) pres.addSection({ title: "ご購入の流れ" });
	if (FULL) {
		const s = content("ご購入の流れ", "11  PROCESS", "ご購入から建築までの流れ");
		const steps = [
			["現地見学", "道路の広さや周辺環境、日当たりを現地でご確認いただきます"],
			["プラン・資金計画", "ラフプランを基に建築会社と予算・規模を検討します"],
			["購入申込", "買付証明書で価格・条件をご提示いただきます"],
			["ローン事前審査", "土地・建物の総額で事前審査を受けます"],
			["売買契約", "重要事項説明で調査結果をご説明のうえ契約。手付金のお支払い"],
			["本審査・請負契約", "建築会社と工事請負契約、住宅ローン本審査"],
			["決済・お引渡し", "残代金をお支払いいただき引渡し。建築工事へ"],
		];
		const n = steps.length;
		const gx = CW / n;
		const ly = TOP + 0.9;
		s.addShape(pres.shapes.LINE, { x: L + gx / 2, y: ly, w: gx * (n - 1), h: 0, line: { color: C.accent4, width: 2.5 }, objectName: "process line" });
		steps.forEach(([h, b], i) => {
			const cx = L + gx * i + gx / 2;
			s.addShape(pres.shapes.OVAL, { x: cx - 0.33, y: ly - 0.33, w: 0.66, h: 0.66, fill: { color: i === n - 1 ? C.accent2 : C.text2 }, line: { color: "FFFFFF", width: 2 }, objectName: "step circle " + i });
			T(s, String(i + 1), { x: cx - 0.33, y: ly - 0.33, w: 0.66, h: 0.66, fontSize: 18, fontFace: HEAD, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, objectName: "step number " + i });
			T(s, h, { x: cx - gx / 2 + 0.06, y: ly + 0.5, w: gx - 0.12, h: 0.35, fontSize: 12, bold: true, color: C.text2, align: "center", valign: "top", margin: 0, objectName: "step head " + i });
			T(s, b, { x: cx - gx / 2 + 0.08, y: ly + 0.95, w: gx - 0.16, h: 1.3, fontSize: 11, color: C.text1, align: "left", valign: "top", margin: 0, lineSpacingMultiple: 1.15, objectName: "step body " + i });
		});
		const ty = TOP + 3.75;
		s.addShape(pres.shapes.RECTANGLE, { x: L, y: ty, w: CW, h: 1.55, fill: { color: C.background2 }, line: { type: "none" }, objectName: "process tip card" });
		await iconBadge(s, "LuClipboardCheck", L + 0.3, ty + 0.4, 0.7);
		T(s, "スムーズに進めるために", { x: L + 1.25, y: ty + 0.22, w: CW - 1.55, h: 0.35, fontSize: 14, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "process tip head" });
		T(s, "条件の良い土地は検討の速さが結果を左右します。住宅ローンの事前審査と、建物の規模・予算の方向性を先に固めておくと、購入申込から契約までを落ち着いて進められます。", { x: L + 1.25, y: ty + 0.6, w: CW - 1.55, h: 0.85, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", lineSpacingMultiple: 1.2, objectName: "process tip body" });
		s.addNotes("流れ。土地は先に決済、建物は後から。事前審査を先に済ませるメリットを伝える。");
	}

	// ═════════ 13. 調査事項 ═════════
	if (FULL) {
		const s = content("ご購入の流れ", "12  DUE DILIGENCE", "ご契約までに調査・ご説明する主な事項");
		const items = [
			["道路", "公道・私道の別、建築基準法上の道路の種別、セットバックの範囲"],
			["境界・測量", "境界標・確定測量図の有無、越境物の有無"],
			["登記", "2筆（東山一丁目・二丁目）それぞれの登記内容と面積"],
			["インフラ", "上下水道・ガス管の引込状況と口径"],
			["地盤・地中", "地盤の状況、地中埋設物・擁壁の有無"],
			["建築の法令", "絶対高さ・角地指定・新たな防火規制などの適用有無"],
			["災害リスク", "目黒区の洪水・内水氾濫・土砂災害ハザードマップ"],
			["周辺", "埋蔵文化財包蔵地の該当有無、通学区域"],
		];
		const cw = (CW - 0.3) / 2, chh = 1.15;
		for (let i = 0; i < items.length; i++) {
			const x = L + (i % 2) * (cw + 0.3), y = TOP + Math.floor(i / 2) * (chh + 0.18);
			s.addShape(pres.shapes.RECTANGLE, { x, y, w: cw, h: chh, fill: { color: "FFFFFF" }, line: { color: C.accent4, width: 1 }, objectName: "dd card " + i });
			await iconBadge(s, "LuCircleCheck", x + 0.22, y + (chh - 0.5) / 2, 0.5, { fill: C.background2, fg: X.dk2, objectName: "dd check " + i });
			T(s, items[i][0], { x: x + 0.9, y: y + 0.15, w: cw - 1.1, h: 0.32, fontSize: 13, bold: true, color: C.text2, margin: 0, valign: "middle", objectName: "dd head " + i });
			T(s, items[i][1], { x: x + 0.9, y: y + 0.5, w: cw - 1.1, h: 0.55, fontSize: 11, color: C.text1, margin: 0, valign: "top", objectName: "dd body " + i });
		}
		T(s, "これらは宅地建物取引業法に基づく重要事項説明で、書面にてご説明します。ご不明な点は事前にお問い合わせください。", { x: L, y: 7.05, w: CW, h: 0.4, fontSize: 10.5, color: C.accent5, margin: 0, valign: "top", objectName: "dd footnote" });
		s.addNotes("調査事項。先に開示しておくと信頼につながる。特に東側道路の種別とセットバック、2筆の登記、角地指定・絶対高さは役所調査後に結果をこのページへ追記してもよい。");
	}

	// ═════════ 14. お問い合わせ ═════════
	if (FULL) pres.addSection({ title: "お問い合わせ" });
	if (FULL) {
		const s = pres.addSlide({ masterName: "CLOSING", sectionTitle: "お問い合わせ" });
		T(s, "CONTACT", { x: 0.8, y: 1.0, w: 4, h: 0.3, fontSize: 11, bold: true, color: C.accent2, charSpacing: 3, margin: 0, objectName: "contact kicker" });
		T(s, "ご見学・ご相談はお気軽にどうぞ", { x: 0.8, y: 1.35, w: 7, h: 0.8, fontSize: 30, fontFace: HEAD, color: C.background1, margin: 0, valign: "middle", objectName: "contact title" });
		T(s, "現地のご案内、ラフプランや資金計画のご相談まで承ります。", { x: 0.8, y: 2.2, w: 7, h: 0.4, fontSize: 13, color: C.accent3, margin: 0, valign: "middle", objectName: "contact lead" });

		const rows = [
			["担当", "古山 拓輝"],
			["携帯", "080-5489-4552"],
			["Mail", "h-koyama@landix.jp"],
		];
		rows.forEach(([k, v], i) => {
			const y = 3.0 + i * 0.68;
			T(s, k, { x: 0.8, y, w: 0.9, h: 0.5, fontSize: 12, color: C.accent3, margin: 0, valign: "middle", objectName: "contact key " + i });
			T(s, v, { x: 1.7, y, w: 5.5, h: 0.5, fontSize: i === 1 ? 24 : 18, fontFace: i === 0 ? HEAD : BODY, bold: i === 1, color: C.background1, margin: 0, valign: "middle", objectName: "contact value " + i });
		});
		s.addShape(pres.shapes.LINE, { x: 0.8, y: 5.2, w: 6.4, h: 0, line: { color: C.accent1, width: 1 }, objectName: "contact divider" });
		T(s, [
			{ text: "株式会社ランディックス 桜新町本店", options: { bold: true, fontSize: 13, color: C.background1, breakLine: true } },
			{ text: "〒154-0014 東京都世田谷区新町3-22-2", options: { fontSize: 11, color: C.accent3, breakLine: true } },
			{ text: "TEL 03-3427-7711 ／ FAX 03-3427-7944 ／ 定休日 火曜日・水曜日", options: { fontSize: 11, color: C.accent3 } },
		], { x: 0.8, y: 5.35, w: 7.0, h: 1.0, margin: 0, valign: "top", paraSpaceAfter: 3, objectName: "company block" });
		T(s, "東京都知事免許(5)81306号 ／ (公社)全日本不動産協会会員 ／ (公財)東日本不動産流通機構会員 ／ (一社)不動産流通経営協会(FRK)会員 ／ (公社)首都圏不動産公正取引協議会加盟", { x: 0.8, y: 6.3, w: 10.1, h: 0.45, fontSize: 9, color: C.accent3, margin: 0, valign: "top", objectName: "license" });
		T(s, "本資料は2026年12月時点の情報に基づきます。試算・目安の数値は条件により変動し、将来の価格や融資を保証するものではありません。図面・記載内容と現況が異なる場合は現況を優先します。", { x: 0.8, y: 6.85, w: 10.1, h: 0.45, fontSize: 9, color: C.accent3, margin: 0, valign: "top", objectName: "disclaimer" });

		const tf = fitter([LOT], { x: 8.0, y: 1.2, w: 2.9, h: 3.9 });
		drawPoly(s, LOT, tf, { fill: { color: C.text2 }, line: { color: C.accent2, width: 1.5 }, objectName: "closing lot outline" });
		northArrow(s, 10.55, 0.9, C.accent2, "closing north");
		s.addNotes("お問い合わせ。名刺と一緒に渡す。");
	}

	await pres.writeFile({ fileName: OUT });
	await applyTheme(OUT, THEME);
	await patchEastAsianFonts(OUT);
	console.log("wrote " + OUT);
}

// テーマの東アジア文字用フォント（ea / Jpan）を指定する。pptxgenjs は latin しか書かないため。
async function patchEastAsianFonts(file) {
	const fs = require("fs");
	const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
	const zip = await JSZip.loadAsync(fs.readFileSync(file));
	const part = "ppt/theme/theme1.xml";
	let xml = await zip.file(part).async("string");
	const fix = (block, face) => block.replace(/<a:ea typeface="[^"]*"\/>/, `<a:ea typeface="${face}"/>`).replace(/<a:font script="Jpan" typeface="[^"]*"\/>/, `<a:font script="Jpan" typeface="${face}"/>`);
	xml = xml.replace(/<a:majorFont>[\s\S]*?<\/a:majorFont>/, (m) => fix(m, HEAD)).replace(/<a:minorFont>[\s\S]*?<\/a:minorFont>/, (m) => fix(m, BODY));
	if (!xml.includes(`<a:ea typeface="${HEAD}"/>`) || !xml.includes(`<a:ea typeface="${BODY}"/>`)) throw new Error("theme ea font patch failed");
	zip.file(part, xml);
	for (const name of Object.keys(zip.files)) if (zip.files[name].dir) delete zip.files[name];
	fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

build().catch((e) => { console.error(e); process.exit(1); });
