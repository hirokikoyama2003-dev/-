// SVG（または HTML）→ PNG。確認用（locate.svg・plan-*.svg・site.svg を目で見るとき）。
// 使い方: node render.js in.svg [out.png] [倍率=2]
// フォントは PID_FONTS（なければ ~/.cache/property-intro-deck/fonts）の静的フォントを読む。
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const os = require('os');
(async () => {
  const [, , src, outArg, sc] = process.argv;
  if (!src) { console.error('使い方: node render.js in.svg [out.png] [倍率]'); process.exit(1); }
  const out = outArg || src.replace(/\.(svg|html?)$/i, '') + '.png';
  const scale = parseFloat(sc || '2');
  const fonts = process.env.PID_FONTS || path.join(os.homedir(), '.cache', 'property-intro-deck', 'fonts');
  const link = (dir, w) => { const f = path.join(fonts, dir, `${w}.css`); return fs.existsSync(f) ? `<link rel="stylesheet" href="file://${f}">` : ''; };
  const css = [300, 400, 500, 600, 700, 800].map(w => link('noto-sans-jp-static', w)).join('') +
              [300, 400, 500].map(w => link('jost-static', w)).join('');
  const body = fs.readFileSync(src, 'utf8');
  const isSvg = /\.svg$/i.test(src);
  const html = isSvg
    ? `<!doctype html><html><head><meta charset="utf-8">${css}<style>body{margin:0;background:#fff}svg{display:block}</style></head><body>${body}</body></html>`
    : body;
  const tmp = path.join(path.dirname(path.resolve(out)), `.render-${process.pid}.html`);
  fs.writeFileSync(tmp, html);
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: scale, viewport: { width: 1600, height: 1000 } });
  await page.goto('file://' + tmp, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  if (isSvg) {
    await (await page.$('svg')).screenshot({ path: out });
  } else {
    await page.screenshot({ path: out, fullPage: true });
  }
  fs.unlinkSync(tmp);
  await browser.close();
  console.log(out);
})();
