// node tools/render.js pdf <print.html> <out.pdf>
// node tools/render.js shot <page.html> <out.png> [width] [height] [fullPage:1|0] [scale]
// node tools/render.js pages <out.pdf> <outprefix>   (PDFの各ページをPNGで確認する)
const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const [mode, src, out, w, h, full, scale] = process.argv.slice(2);
  const browser = await chromium.launch();
  try {
    if (mode === 'pdf') {
      const page = await browser.newPage();
      await page.goto('file://' + path.resolve(src), { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      await page.pdf({ path: out, format: 'A4', printBackground: true, preferCSSPageSize: true,
                       margin: { top: 0, right: 0, bottom: 0, left: 0 } });
    } else if (mode === 'shot') {
      const ctx = await browser.newContext({ viewport: { width: +w || 390, height: +h || 844 },
                                             deviceScaleFactor: +scale || 1 });
      const page = await ctx.newPage();
      await page.goto('file://' + path.resolve(src), { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(300);
      await page.screenshot({ path: out, fullPage: full === '1' });
    } else if (mode === 'check') {
      // 各ページで中身が A4 に収まっているか（余白mm）を表示
      const page = await browser.newPage();
      await page.goto('file://' + path.resolve(src), { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      const r = await page.evaluate(() => [...document.querySelectorAll('.page')].map((p, i) => {
        const pb = p.getBoundingClientRect();
        const kids = [...p.children];
        const sum = kids.reduce((a, k) => { const cs = getComputedStyle(k); return a + k.getBoundingClientRect().height + (k.classList.contains("rf") ? 0 : parseFloat(cs.marginTop)) + parseFloat(cs.marginBottom); }, 0);
        const pad = parseFloat(getComputedStyle(p).paddingTop);
        const px2mm = 25.4 / 96;
        return `page ${i + 1}: free ${((pb.height - pad - sum) * px2mm).toFixed(1)}mm`;
      }));
      console.log(r.join('\n'));
    } else if (mode === 'printshot') {
      // 印刷用HTMLを画面表示のまま各ページを撮る
      const ctx = await browser.newContext({ viewport: { width: 900, height: 1200 }, deviceScaleFactor: +w || 1 });
      const page = await ctx.newPage();
      await page.goto('file://' + path.resolve(src), { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      const pages = await page.$$('.page');
      for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: `${out}-${i + 1}.png` });
    }
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
