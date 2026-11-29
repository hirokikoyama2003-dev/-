// 物件資料HTML → PDF（A4縦・カラー・リンク付き）→ プレビューPNG
// 使い方: node shiryo/scripts/build.mjs
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..');
const html = path.join(root, 'shiryo', 'index.html');
const out = path.join(root, 'output', 'shiryo');
mkdirSync(out, { recursive: true });

const pdf = path.join(out, '深沢6丁目_新築一戸建て_物件資料.pdf');
const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(html).href, { waitUntil: 'networkidle' });
await page.evaluate(() => document.fonts.ready);
await page.pdf({ path: pdf, preferCSSPageSize: true, printBackground: true });
await browser.close();
console.log('PDF:', pdf);

execFileSync('pdftoppm', ['-r', '110', '-png', pdf, path.join(out, 'preview')]);
console.log('preview PNG -> output/shiryo/preview-1..4.png');
