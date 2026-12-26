// 現地看板 → PDF 2種
//  1) A3×2枚の分割PDF（左・右）… 社内プリンター・コンビニで「等倍（100%）」印刷し、のりしろで貼り合わせる
//  2) A2 1枚のPDF … 印刷店・大判プリンター用
// 使い方: node kanban/scripts/build.mjs
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..');
const html = path.join(root, 'kanban', 'index.html');
const out = path.join(root, 'output', 'kanban');
mkdirSync(out, { recursive: true });

const BOARD_W = 578;   // 看板の幅（mm）
const SEAM = 289;      // つなぎ目（中央の白い溝）
const OVERLAP = 16;    // のりしろ：右の紙は看板の x=281 から印刷する
const RIGHT_FROM = 297 - OVERLAP; // 281

const browser = await chromium.launch();

async function render(setup, pdfPath) {
  const page = await browser.newPage();
  await page.goto(pathToFileURL(html).href, { waitUntil: 'networkidle' });
  await page.evaluate(setup.fn, setup.arg);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(300);
  await page.pdf({ path: pdfPath, preferCSSPageSize: true, printBackground: true });
  await page.close();
  console.log('PDF:', pdfPath);
}

// 1) A3×2枚
const tilePdf = path.join(out, '深沢6丁目_現地看板_A3×2枚_等倍印刷.pdf');
const tileSetup = {
  arg: { SEAM, RIGHT_FROM },
  fn: ({ SEAM, RIGHT_FROM, which }) => {
    const board = document.getElementById('board');
    // 元の @page（594×420）を A3縦に置き換える（@page が2つあると縮小して出力されるため）
    const base = document.querySelector('style');
    base.textContent = base.textContent.replace(/@page\s*\{[^}]*\}/, '@page { size: 297mm 420mm; margin: 0; }');
    const style = document.createElement('style');
    style.textContent = `
      .sheet { position: relative; width: 297mm; height: 420mm; overflow: hidden; break-after: page; }
      .sheet:last-child { break-after: auto; }
      .sheet .board { position: absolute; top: 0; }
      .mk { position: absolute; background: #000; }
      .guide { position: absolute; top: 0; bottom: 0; border-left: .25mm dashed #9a9a9a; }
      .vt { position: absolute; writing-mode: vertical-rl; font-family: "Noto Sans JP", sans-serif; font-size: 7pt; font-weight: 700; color: #555; white-space: nowrap; letter-spacing: .05em; }
      .scale { position: absolute; width: .5mm; height: 50mm; background: #000; }
      .scale::before, .scale::after { content: ""; position: absolute; left: -1mm; width: 2.5mm; height: .4mm; background: #000; }
      .scale::before { top: 0; } .scale::after { bottom: 0; }
    `;
    document.head.appendChild(style);
    const mkSheet = (offset, extra) => {
      const s = document.createElement('div');
      s.className = 'sheet';
      const b = board.cloneNode(true);
      b.removeAttribute('id');
      b.style.left = `${-offset}mm`;
      s.appendChild(b);
      s.insertAdjacentHTML('beforeend', extra);
      return s;
    };
    // 左の紙：x=289 の線に右の紙の切り口を合わせる（289〜297mm は右の紙の下に隠れる）
    const left = mkSheet(0, `
      <div class="guide" style="left:${SEAM}mm"></div>
      <div class="mk" style="left:${SEAM - 0.2}mm; top:5mm; width:.4mm; height:5mm"></div>
      <div class="mk" style="left:${SEAM - 0.2}mm; top:410mm; width:.4mm; height:5mm"></div>
      <div class="vt" style="left:291.2mm; top:30mm">【左の紙 1/2】のりしろ：右の紙の切り口を、この破線に合わせて重ねて貼る</div>
      <div class="vt" style="left:291.2mm; top:250mm">等倍（100%）で印刷。右の黒線が50mmか確認 →</div>
      <div class="scale" style="left:294.5mm; top:340mm"></div>`);
    // 右の紙：x=8mm（看板の x=289）で切り落とす
    const cut = SEAM - RIGHT_FROM; // 8
    const right = mkSheet(RIGHT_FROM, `
      <div class="guide" style="left:${cut}mm"></div>
      <div class="mk" style="left:${cut - 0.2}mm; top:5mm; width:.4mm; height:5mm"></div>
      <div class="mk" style="left:${cut - 0.2}mm; top:410mm; width:.4mm; height:5mm"></div>
      <div class="vt" style="left:4.6mm; top:30mm">【右の紙 2/2】✂ 破線で切り落とし、左の紙の破線に重ねる</div>
      <div class="vt" style="left:4.6mm; top:250mm">切り落とす部分（印刷されなくても問題ありません）</div>`);
    document.body.innerHTML = '';
    // 1ページに2枚並べると Chromium が全体を縮小するため、1枚ずつ書き出して後で結合する
    document.body.append(which === 'left' ? left : right);
  },
};
const tileParts = [];
for (const which of ['left', 'right']) {
  const part = path.join(out, `.tile-${which}.pdf`);
  await render({ fn: tileSetup.fn, arg: { ...tileSetup.arg, which } }, part);
  tileParts.push(part);
}
execFileSync('pdfunite', [...tileParts, tilePdf]);
tileParts.forEach((f) => rmSync(f));
console.log('PDF:', tilePdf);

// 2) A2 1枚（594×420mm、看板を中央に配置）
const a2Pdf = path.join(out, '深沢6丁目_現地看板_A2_1枚.pdf');
await render({
  arg: { BOARD_W },
  fn: ({ BOARD_W }) => {
    const board = document.getElementById('board');
    const wrap = document.createElement('div');
    wrap.style.cssText = `width:594mm;height:420mm;padding-left:${(594 - BOARD_W) / 2}mm;background:#fff`;
    board.replaceWith(wrap);
    wrap.appendChild(board);
  },
}, a2Pdf);

await browser.close();

execFileSync('pdftoppm', ['-r', '40', '-png', a2Pdf, path.join(out, 'preview-A2')]);
execFileSync('pdftoppm', ['-r', '40', '-png', tilePdf, path.join(out, 'preview-A3')]);
console.log('preview PNG -> output/kanban/');
