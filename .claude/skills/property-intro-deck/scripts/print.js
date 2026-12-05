// HTML → PDF（用紙サイズは CSS の @page、背景色あり）。使い方: node print.js in.html out.pdf
const { chromium } = require('playwright');
(async () => {
  const [, , src, out] = process.argv;
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + src, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  await page.pdf({ path: out, preferCSSPageSize: true, printBackground: true });
  await browser.close();
})();
