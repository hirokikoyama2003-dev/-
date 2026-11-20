// チラシHTML → PDF（社内プリンター用A4 / 印刷会社入稿用 塗り足し3mm）→ グレースケール化 → プレビューPNG
// 使い方: node flyer/scripts/build.mjs
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..');
const html = path.join(root, 'flyer', 'index.html');
const out = path.join(root, 'output');
const tmp = path.join(out, '.tmp');
mkdirSync(tmp, { recursive: true });

const variants = [
  { name: '深沢6丁目_完成見学会チラシ_A4_社内印刷用', bleed: 0 },
  { name: '深沢6丁目_完成見学会チラシ_入稿用_塗り足し3mm', bleed: 3 },
];

const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(html).href, { waitUntil: 'networkidle' });
await page.evaluate(() => document.fonts.ready);

for (const v of variants) {
  const w = 210 + v.bleed * 2;
  const h = 297 + v.bleed * 2;
  await page.evaluate(({ bleed, w, h }) => {
    document.documentElement.style.setProperty('--bleed', `${bleed}mm`);
    let s = document.getElementById('page-size');
    if (!s) { s = document.createElement('style'); s.id = 'page-size'; document.head.appendChild(s); }
    s.textContent = `@page { size: ${w}mm ${h}mm; margin: 0; }`;
  }, { bleed: v.bleed, w, h });
  const rgbPdf = path.join(tmp, `${v.name}_rgb.pdf`);
  await page.pdf({ path: rgbPdf, preferCSSPageSize: true, printBackground: true });

  // スミ1色印刷向けに、全要素をDeviceGrayへ変換（フォントは埋め込み）
  const grayPdf = path.join(out, `${v.name}.pdf`);
  execFileSync('gs', [
    '-q', '-dNOPAUSE', '-dBATCH', '-dSAFER',
    '-sDEVICE=pdfwrite', '-dCompatibilityLevel=1.6',
    '-sColorConversionStrategy=Gray', '-dProcessColorModel=/DeviceGray',
    '-dPDFSETTINGS=/prepress', '-dEmbedAllFonts=true', '-dSubsetFonts=true',
    '-dAutoRotatePages=/None',
    `-sOutputFile=${grayPdf}`, rgbPdf,
  ]);
  console.log('PDF:', grayPdf);
}
await browser.close();

// プレビュー（社内印刷用PDFから）
const a4 = path.join(out, `${variants[0].name}.pdf`);
execFileSync('pdftoppm', ['-r', '150', '-png', a4, path.join(out, 'preview')]);
if (!process.env.KEEP_TMP) rmSync(tmp, { recursive: true, force: true });
console.log('preview PNG -> output/preview-1.png (表面), preview-2.png (裏面)');
