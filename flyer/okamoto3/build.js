// node build.js [preview] → out/ に A4版PDF・塗り足し3mm付きPDF・確認用PNG を書き出す
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs'); const os = require('os');
const { execFileSync } = require('child_process');
const out = path.join(__dirname, 'out'); fs.mkdirSync(out, { recursive: true });
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 2 });
  await p.goto('file://' + path.join(__dirname, 'flyer.html')); await p.evaluate(() => document.fonts.ready);
  // 検査：紙面の余白・要素どうしの重なり・7pt未満の文字
  const bad = await p.evaluate(() => {
    const mm = 96 / 25.4, r = [], rg = e => { const x = document.createRange(); x.selectNodeContents(e); return x.getBoundingClientRect(); };
    const box = s => [...document.querySelectorAll(s)].map(e => [s + ':' + e.textContent.trim().slice(0, 14), e.tagName === 'IMG' || e.matches('.box,.cap,.pill,.qr') ? e.getBoundingClientRect() : rg(e)]);
    const all = ['.eyebrow', 'h1', '.access', '.top .cap', '.pl', '.pp', '.free', '.box', '.cg .cap', '.facts div', 'h2', '.hs', '.pill', '.sp p', 'h3', '.tbl div', '.note', '.tel', '.cta', '.yt', '.qr'].flatMap(box);
    all.forEach(([n, q]) => { if (!n.startsWith('.cg') && (q.left < 7.9 * mm || q.right > 201.2 * mm)) r.push(['余白', n, (q.left / mm).toFixed(1), (q.right / mm).toFixed(1)]); });
    for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) { const [m, a] = all[i], [n, c] = all[j];
      const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top); if (w > 2 && h > 10 && !(m.startsWith('.pl') && n.startsWith('.pp')) && !(m.startsWith('h1') && n.startsWith('h1'))) r.push(['重なり', m, n, (w / mm).toFixed(1), (h / mm).toFixed(1)]); }
    const small = [...document.querySelectorAll('.sheet *')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 7 * 96 / 72 - .05).map(e => e.textContent.slice(0, 20));
    const nb = rg(document.querySelector('.note')).bottom; if (nb > 271.6 * mm) r.push(['注記が下帯にかかる']);
    document.querySelectorAll('.box').forEach(e => { if ([...e.children].some(c => rg(c).width > e.clientWidth - 2)) r.push(['箱からはみ出し', e.textContent]); });
    document.querySelectorAll('.box u').forEach(e => { if (e.getBoundingClientRect().bottom > e.parentNode.getBoundingClientRect().bottom - 2) r.push(['箱の下に接する', e.textContent]); });
    document.querySelectorAll('.facts div').forEach(e => { const a = rg(e.firstChild), c = rg(e.lastChild); if (a.right > c.left - 3 || c.right > e.getBoundingClientRect().right + 1) r.push(['条件表の文字', e.textContent]); });
    return { layout: r, under7pt: small, note: (rg(document.querySelector('.note')).bottom / mm).toFixed(1) };
  });
  console.log(JSON.stringify(bad));
  const n = 'okamoto3';
  await p.screenshot({ path: path.join(out, 'preview.png'), clip: { x: 0, y: 0, width: 793.7, height: 1122.5 } });
  if (process.argv[2] === 'preview') return b.close();
  await p.pdf({ path: path.join(out, n + '_A4.pdf'), width: '210mm', height: '297mm', printBackground: true });
  // 塗り足し版は外側まで絵柄を作り、nuritashi.py で3mmに切りそろえる（端の白スジ防止）
  const raw = path.join(os.tmpdir(), n + '_raw.pdf');
  await p.addStyleTag({ content: ':root{--b:5mm} @page{size:220mm 307mm}' });
  await p.pdf({ path: raw, width: '220mm', height: '307mm', printBackground: true });
  console.log(execFileSync('python3', [path.join(__dirname, '../common/nuritashi.py'), 'ura', raw, path.join(out, n + '_A4_nuritashi3mm.pdf')], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim());
  await b.close();
})();
