// node build.js → 表面の下帯を共通書式に差し替えた塗り足し付きPDFを書き出す（RGB）
const { chromium } = require('playwright'); const path = require('path'); const { execFileSync } = require('child_process');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 832, height: 1161 } });
  await p.goto('file://' + path.join(__dirname, 'obi.html')); await p.evaluate(() => document.fonts.ready);
  const raw = path.join(require('os').tmpdir(), 'fukasawa6_obi.pdf');
  await p.pdf({ path: raw, width: '220mm', height: '307mm', printBackground: true, preferCSSPageSize: true }); await b.close();
  console.log(execFileSync('python3', [path.join(__dirname, 'kasaneru.py'), path.join(__dirname, 'moto_omote.pdf'), raw,
    path.join(__dirname, 'fukasawa6_omote_A4_nuritashi3mm.pdf')]).toString().trim());
})();
