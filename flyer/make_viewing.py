"""内覧会版 flyer.html から、内覧会後（2027/1/8〜）に配る「ご見学随時受付」版 flyer_viewing.html を作る。
文言を変えるときは flyer.html を直してから build.sh を実行する（両方の版が作り直される）。"""
import re
import urllib.parse
from pathlib import Path

import segno

here = Path(__file__).parent
s = (here / "flyer.html").read_text(encoding="utf-8")

url = "mailto:h-koyama@landix.jp?subject=" + urllib.parse.quote("深沢6丁目 見学予約")
segno.make(url, error="m", micro=False).save(
    here / "img/qr-mail-viewing.svg", scale=10, border=0, dark="#000", light="#fff")

def sub(old, new, text, regex=False):
    out = re.sub(old, new, text, flags=re.S) if regex else text.replace(old, new)
    assert out != text, old[:40]
    return out

s = sub("<title>世田谷区深沢6丁目 新築戸建 ポスティングチラシ（A4両面）</title>",
        "<title>世田谷区深沢6丁目 新築戸建 ポスティングチラシ（A4両面・ご見学随時受付版）</title>", s)
s = sub('<div class="tag-new"><small>OPEN HOUSE</small><span>完成<br>内覧会</span><em>12/17〜27</em></div>',
        '<div class="tag-new"><small>VIEWING</small><span>ご見学<br>受付中</span><em>完成済・予約制</em></div>', s)
s = sub(r'<p class="oh-ttl">.*?<div class="tel">',
        '<p class="oh-ttl"><small>VIEWING</small>ご見学のご予約 受付中<span>会場：深沢6丁目 現地</span></p>\n'
        '      <p class="v-lead">完成済の建物を、ご都合のよい日時にご案内します。</p>\n'
        '      <p class="slots"><b>予約制</b>火・水曜を除く毎日ご案内 ・ ご家族やご親族とのご来場も歓迎します</p>\n'
        '      <div class="tel">', s, regex=True)
s = sub('<img src="img/qr-mail.svg" alt="内覧会予約メールQR">',
        '<img src="img/qr-mail-viewing.svg" alt="見学予約メールQR">', s)
s = sub('<h3>完成内覧会のご予約・お問い合わせ</h3>', '<h3>ご見学のご予約・お問い合わせ</h3>', s)
s = sub(r'<p class="lead">12/17.*?</p>',
        '<p class="lead">完成済のため、ご都合に合わせて実際の建物をご案内できます。ご所有不動産の売却・査定のご相談も承ります。</p>',
        s, regex=True)
s = sub('<img src="img/qr-mail.svg" alt="メール問い合わせQR">',
        '<img src="img/qr-mail-viewing.svg" alt="メール問い合わせQR">', s)
s = sub("</style>",
        ".v-lead{font-family:var(--serif);font-weight:600;font-size:11.5pt;letter-spacing:.08em;color:var(--navy);"
        "border-top:.25mm solid var(--line);border-bottom:.25mm solid var(--line);padding:1mm 0;margin-top:1.6mm}\n</style>", s)
(here / "flyer_viewing.html").write_text(s, encoding="utf-8")
print("wrote flyer_viewing.html")
