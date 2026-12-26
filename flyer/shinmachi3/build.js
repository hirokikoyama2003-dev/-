// node build.js → out/ にA4版PDF・塗り足し3mm付きPDF・確認用PNGを書き出す
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
(async () => {
  const out = path.join(__dirname, 'out'); fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 2 });
  await p.goto('file://' + path.join(__dirname, 'flyer.html')); await p.evaluate(() => document.fonts.ready);
  // はみ出し検査：1行のはずの要素と、枠からあふれた要素
  const bad = await p.evaluate(() => {
    const r = [], mm = 96 / 25.4, box = e => e.getBoundingClientRect();
    const rg = e => { const x = document.createRange(); x.selectNodeContents(e); return x.getBoundingClientRect(); };
    const chk = (sel, right, bottom) => document.querySelectorAll(sel).forEach(e => { const c = rg(e);
      if (right && c.right > right * mm + 1) r.push([sel, e.textContent.trim().slice(0, 24), 'right ' + (c.right / mm).toFixed(1)]);
      if (bottom && c.bottom > bottom * mm + 1) r.push([sel, e.textContent.trim().slice(0, 24), 'bottom ' + (c.bottom / mm).toFixed(1)]); });
    chk('h1', 154); chk('.access', 201, 27); chk('.pr', 95); chk('.co', 163, 294); chk('.tel', 109.5); chk('.cta', 150.5, 283); chk('.yt', 201, 294); chk('.note', 157, 270.5);
    document.querySelectorAll('.tbl div,.fl').forEach(e => { if (e.scrollWidth > e.clientWidth + 1 || rg(e).right > box(e).right + 1) r.push(['overflow', e.textContent.trim().slice(0, 24)]); });
    document.querySelectorAll('.panel').forEach(pn => { const t = box(pn).top / mm; pn.querySelectorAll('.fl,.floors img,.pr').forEach(e => { const y = box(e).bottom / mm - t; if (y > 98.6) r.push(['panel bottom', e.textContent.trim().slice(0, 20) || e.src.split('/').pop(), y.toFixed(1)]); }); });
    const small = [...document.querySelectorAll('.sheet *')].filter(e => !e.closest('svg') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 7 * 96 / 72 - .05).map(e => e.textContent.slice(0, 20));
    return { layout: r, under7pt: small };
  });
  console.log(JSON.stringify(bad, null, 1));
  await p.pdf({ path: path.join(out, 'shinmachi3_ura_A4.pdf'), width: '210mm', height: '297mm', printBackground: true });
  await p.screenshot({ path: path.join(out, 'preview.png'), clip: { x: 0, y: 0, width: 793.7, height: 1122.5 } });
  // 塗り足し版は外側5mmまで絵柄を作り、nuritashi.py で3mmに切りそろえる（端の白スジ防止）
  const raw = path.join(require('os').tmpdir(), 'shinmachi3_raw.pdf');
  await p.addStyleTag({ content: ':root{--b:5mm} @page{size:220mm 307mm}' });
  await p.pdf({ path: raw, width: '220mm', height: '307mm', printBackground: true });
  console.log(require('child_process').execFileSync('python3', [path.join(__dirname, '../common/nuritashi.py'), 'ura', raw,
    path.join(out, 'shinmachi3_ura_A4_nuritashi3mm.pdf')]).toString().trim());
  await b.close();
})();
