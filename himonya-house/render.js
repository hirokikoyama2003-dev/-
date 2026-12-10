// HTML → PDF（1600×900px のページ）と、確認用のスライド画像を書き出す。
// 使い方: node render.js <input.html> <output.pdf> <previewDir>
const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const [html, pdf, previewDir] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.resolve(html), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: pdf, width: '1600px', height: '900px', printBackground: true, preferCSSPageSize: true });
  if (previewDir) {
    const slides = await page.$$('section.slide');
    for (let i = 0; i < slides.length; i++) {
      await slides[i].screenshot({ path: path.join(previewDir, String(i + 1).padStart(2, '0') + '.png') });
    }
  }
  await browser.close();
})();
