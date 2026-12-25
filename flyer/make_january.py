"""12月の内覧会版 flyer.html から、1/8以降に配る「1月の完成内覧会」版 flyer_january.html を作る。
文言を変えるときは flyer.html を直してから build.sh を実行する（両方の版が作り直される）。"""
import re
import urllib.parse
from pathlib import Path

import segno

here = Path(__file__).parent
s = (here / "flyer.html").read_text(encoding="utf-8")

# 開催日（2027年1月）。火・水は定休日。1/11は成人の日
DAYS = [(9, "土"), (10, "日"), (11, "祝"), (14, "木"), (15, "金"), (16, "土"), (17, "日"), (18, "月")]

url = "mailto:h-koyama@landix.jp?subject=" + urllib.parse.quote("深沢6丁目 1月内覧会予約")
segno.make(url, error="m", micro=False).save(
    here / "img/qr-mail-january.svg", scale=10, border=0, dark="#000", light="#fff")


def sub(old, new, text, regex=False):
    out = re.sub(old, new, text, flags=re.S) if regex else text.replace(old, new)
    assert out != text, old[:40]
    return out


chips = "".join(
    f'<span class="d{" we" if w in "土日祝" else ""}"><b>1/{d}</b>{w}</span>' for d, w in DAYS)
s = sub("<title>世田谷区深沢6丁目 新築戸建 ポスティングチラシ（A4両面）</title>",
        "<title>世田谷区深沢6丁目 新築戸建 ポスティングチラシ（A4両面・1月内覧会版）</title>", s)
s = sub("<em>12/17〜27</em>", "<em>1/9〜18</em>", s)
s = sub(r'<div class="days">.*?</div>', f'<div class="days">{chips}</div>', s, regex=True)
s = sub('<img src="img/qr-mail.svg" alt="内覧会予約メールQR">',
        '<img src="img/qr-mail-january.svg" alt="内覧会予約メールQR">', s)
s = sub(r'<p class="lead">12/17.*?</p>',
        '<p class="lead">1/9（土）〜18（月）※12・13日を除く　各日6組限定・ご予約優先。日程外のご見学、売却・査定のご相談も承ります。</p>',
        s, regex=True)
s = sub('<img src="img/qr-mail.svg" alt="メール問い合わせQR">',
        '<img src="img/qr-mail-january.svg" alt="メール問い合わせQR">', s)
s = sub('<p class="slots"><b>各日4組限定</b>11:00／13:00／15:00／17:00 ・ ご予約優先（空きがあれば当日のご来場も可）</p>',
        '<p class="slots"><b>各日6組限定</b>10:00／11:00／13:00／14:00／15:00／16:00 ・ ご予約優先（空きがあれば当日も可）</p>', s)
s = sub("</style>", ".days{grid-template-columns:repeat(8,1fr)}\n</style>", s)
(here / "flyer_january.html").write_text(s, encoding="utf-8")
print("wrote flyer_january.html")
