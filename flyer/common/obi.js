// 下帯（表裏共通）。<footer data-obi="omote"> または "ura" に中身を入れる
(() => {
  const dir = document.currentScript.src.replace(/[^/]+$/, '');
  const text = {
    omote: { label: '内覧会のご予約・お問い合わせ', cta: ['各日6組限定・ご予約優先', '空きがあれば当日も可'], cap: ['内覧会のご予約', 'QRから電話できます'], qr: 'qr_tel.svg' },
    ura: { label: '土地のご相談・お問い合わせ', cta: ['一括・分割のどちらも', 'お気軽にご相談ください'], cap: ['会社紹介ムービー', 'YouTubeで公開中'], qr: 'qr_youtube.svg' },
    okamoto: { label: '土地のご相談・お問い合わせ', cta: ['現地をご案内します', 'お気軽にお電話ください'], cap: ['現地案内のご予約', 'QRから電話できます'], qr: 'qr_tel.svg' },
  };
  document.querySelectorAll('footer[data-obi]').forEach(f => {
    const t = text[f.dataset.obi];
    f.innerHTML = `<div class="bg"></div>
<div class="tel"><span>${t.label}</span><b>03-3427-7711</b></div>
<div class="cta">${t.cta.join('<br>')}</div>
<div class="co"><b>ランディックス 桜新町本店 ／ 受付 9:30〜18:30 ／ 定休日：火曜日・水曜日 ／ https://landix.jp/</b><br>株式会社ランディックス 桜新町本店　〒154-0014 東京都世田谷区新町3-22-2　東京都知事免許(5)第81306号　取引態様：媒介<br>(公社)全日本不動産協会会員／(公財)東日本不動産流通機構会員／(一社)不動産流通経営協会(FRK)／(公社)首都圏不動産公正取引協議会加盟</div>
<div class="yt"><img src="${dir}logo.svg"><p><b>${t.cap[0]}</b><br>${t.cap[1]}</p></div>
<div class="qr"><img src="${dir}${t.qr}"></div>`;
  });
})();
