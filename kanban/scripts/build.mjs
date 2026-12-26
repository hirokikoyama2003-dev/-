// 現地看板 → PDF 2種
//  1) A3×2枚の分割PDF（左・右）… 社内プリンター・コンビニで「等倍（100%）」印刷し、端を突き合わせて貼る（切らない）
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
const SEAM = 289;      // つなぎ目（中央の白い溝 284〜294mm の真ん中）
// 切らずに突き合わせて貼る：左の紙は看板を右へ8mmずらして x=-8〜289 を、右の紙は x=289〜586 を印刷。
// 2枚を並べると 594×420mm（A2）。紙の端の印刷できない余白（約4〜5mm）は中央の白い溝に収まる。
const LEFT_FROM = SEAM - 297;  // -8
const RIGHT_FROM = SEAM;       // 289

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
  arg: { LEFT_FROM, RIGHT_FROM },
  fn: ({ LEFT_FROM, RIGHT_FROM, which }) => {
    const board = document.getElementById('board');
    // 元の @page（594×420）を A3縦に置き換える（@page が2つあると縮小して出力されるため）
    const base = document.querySelector('style');
    base.textContent = base.textContent.replace(/@page\s*\{[^}]*\}/, '@page { size: 297mm 420mm; margin: 0; }');
    const style = document.createElement('style');
    style.textContent = `
      .sheet { position: relative; width: 297mm; height: 420mm; overflow: hidden; break-after: page; }
      .sheet:last-child { break-after: auto; }
      .sheet .board { position: absolute; top: 0; }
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
    // 切り取り線・目印は入れない（2枚の端を突き合わせて裏からテープで留めるだけ）
    const left = mkSheet(LEFT_FROM, '');
    const right = mkSheet(RIGHT_FROM, '');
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
