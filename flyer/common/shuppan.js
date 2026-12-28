// 売地チラシの書き出し（岡本3丁目・新町3丁目 共通）：検査 → 確認用PNG → A4版PDF → 塗り足し3mm付きPDF
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs'); const os = require('os');
const { execFileSync } = require('child_process');
module.exports = async ({ dir, name }) => {
  const out = path.join(dir, 'out'); fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 2 });
  await p.goto('file://' + path.join(dir, 'flyer.html')); await p.evaluate(() => document.fonts.ready);
  // 検査：紙面の余白・要素どうしの重なり・枠からのはみ出し・7pt未満の文字
  const bad = await p.evaluate(() => {
    const mm = 96 / 25.4, r = [], rg = e => { const x = document.createRange(); x.selectNodeContents(e); return x.getBoundingClientRect(); };
    const cg = [...document.querySelectorAll('.cg .cap,.gai .cap')];
    const box = s => [...document.querySelectorAll(s)].map(e => [s + ':' + e.textContent.trim().slice(0, 14), e.matches('img,.box,.cap,.tag,.gold,.qr,.maru') ? e.getBoundingClientRect() : rg(e), e]);
    const all = ['.eyebrow', 'h1', '.ts', '.ac', '.maru', '.cap', '.ad', '.tag', '.fr', '.ld', '.pp', '.un', '.box', '.gold', 'h2', '.hs', 'h3', '.facts div', '.sp p', '.t3', '.fl', '.tbl div', '.note', '.tel', '.cta', '.yt', '.qr'].flatMap(box);
    all.forEach(([n, q, e]) => { if (!cg.includes(e) && (q.left < 7.9 * mm || q.right > 201.2 * mm)) r.push(['余白', n, (q.left / mm).toFixed(1), (q.right / mm).toFixed(1)]); });
    for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) { const [m, a] = all[i], [n, c] = all[j];
      const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
      const yurusu = [['.pp', '.un'], ['.tag', '.pp'], ['.ld', '.pp'], ['.fr', '.pp'], ['h1', 'h1'], ['h1', '.ac'], ['h1', '.ts'], ['h1', '.maru']].some(([x, y]) => (m.startsWith(x) && n.startsWith(y)) || (m.startsWith(y) && n.startsWith(x)));   // 行の高さだけが重なる組
      if (w > 1 && h > (yurusu ? 14 : 2)) r.push(['重なり', m, n, (w / mm).toFixed(1), (h / mm).toFixed(1)]); }
    document.querySelectorAll('.box,.maru').forEach(e => { const q = e.getBoundingClientRect(); [...e.children].forEach((c, k) => { const t = rg(c);
      let half = q.width / 2 - 2; if (e.matches('.maru')) { const R = q.width / 2, d = Math.max(Math.abs(t.top - q.top - R), Math.abs(t.bottom - q.top - R)); half = Math.sqrt(Math.max(R * R - d * d, 0)) - 2; }
      if (t.width / 2 > half || t.bottom > q.bottom - 2) r.push(['枠からはみ出し', e.textContent]); }); });
    document.querySelectorAll('.facts div,.tbl div').forEach(e => { const s = e.querySelector('span'), c = rg(e.lastChild); if ((s && s.textContent && rg(s).right > c.left - 3) || c.right > e.getBoundingClientRect().right + 1) r.push(['表の文字', e.textContent]); });
    document.querySelectorAll('.card').forEach(k => { const q = k.getBoundingClientRect(); k.parentNode.querySelectorAll('.fl,.t3,img').forEach(e => { const c = e.matches('img') ? e.getBoundingClientRect() : rg(e); if (c.left > q.left - 2 && c.left < q.right && (c.right > q.right - 1 || c.bottom > q.bottom - 1 || c.top < q.top + 1 && c.bottom > q.top)) if (c.left >= q.left && c.top < q.bottom) r.push(['図面カードからはみ出し', e.textContent || e.getAttribute('src'), ((q.right - c.right) / mm).toFixed(1), ((q.bottom - c.bottom) / mm).toFixed(1), ((c.top - q.top) / mm).toFixed(1)]); }); });
    const small = [...document.querySelectorAll('.sheet *')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 7 * 96 / 72 - .05).map(e => e.textContent.slice(0, 20));
    const nb = rg(document.querySelector('.note')).bottom / mm; if (nb > 271.6) r.push(['注記が下帯にかかる']);
    return { layout: r, under7pt: small, note: nb.toFixed(1) };
  });
  console.log(name, JSON.stringify(bad));
  await p.screenshot({ path: path.join(out, 'preview.png'), clip: { x: 0, y: 0, width: 793.7, height: 1122.5 } });
  if (process.argv[2] === 'preview') return b.close();
  await p.pdf({ path: path.join(out, name + '_A4.pdf'), width: '210mm', height: '297mm', printBackground: true });
  // 塗り足し版は外側まで絵柄を作り、nuritashi.py で3mmに切りそろえる（端の白スジ防止）
  const raw = path.join(os.tmpdir(), name + '_raw.pdf');
  await p.addStyleTag({ content: ':root{--b:5mm} @page{size:220mm 307mm}' });
  await p.pdf({ path: raw, width: '220mm', height: '307mm', printBackground: true });
  console.log(execFileSync('python3', [path.join(__dirname, 'nuritashi.py'), 'ura', raw, path.join(out, name + '_A4_nuritashi3mm.pdf')], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim());
  await b.close();
};
