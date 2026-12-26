"""現地看板（A3×2枚 → 横長A2相当）の素材を準備する。

- 写真: LDK（元画像のまま、カラー）。地下ガレージ写真は配布中チラシPDFから取り出して img/garage.jpg に置く
- 間取り図: B1F・1F・2F を横一列に組み直す
- ロゴ: ブランドカラー版（shiryo/scripts/prep.py と同じ作り方）
- QRコード: 自社ポータルの物件ページ（現地看板経由と分かるパラメータ付き）、年末年始の連絡用メール（mailto）

前提: flyer/scripts/fetch_assets.sh で元画像を取得済み
使い方: python3 kanban/scripts/prep.py
"""
import shutil
from pathlib import Path
from urllib.parse import quote

import qrcode
import qrcode.image.svg
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
FLYER_SRC = ROOT / "flyer" / "src-img"
OUT = ROOT / "kanban" / "img"
OUT.mkdir(parents=True, exist_ok=True)

BRAND = (254, 53, 0)  # #FE3500
PORTAL_URL = ("https://portal-landix.jp/house/fukasawa6-1218"
              "?utm_source=signboard&utm_medium=offline&utm_campaign=fukasawa6-1218")
# 年末年始（12/29〜1/6）の連絡用：担当 古山宛ての予約メール（件名で「現地看板」経由と分かる）
MAIL_URL = ("mailto:h-koyama@landix.jp?subject=" + quote("深沢6丁目 見学のお問い合わせ（現地看板）")
            + "&body=" + quote("お名前：\nご希望日時：\nお電話番号：\n"))
# iPhoneでGmailアプリを使う人向け：Gmailアプリの作成画面を直接開くURL（googlegmail スキーム）
GMAIL_URL = ("googlegmail:///co?to=h-koyama@landix.jp&subject=" + quote("深沢6丁目 見学のお問い合わせ（現地看板）")
             + "&body=" + quote("お名前：\nご希望日時：\nお電話番号：\n"))


def plan_wide():
    """間取り図（縦並び）を B1F・1F・2F の横一列に組み直す（看板の横長スペース用）。"""
    src = Image.open(FLYER_SRC / "floorplan.jpg").convert("RGB")
    b1 = src.crop((10, 555, 365, 1098))
    f1 = src.crop((380, 555, 985, 1098))
    f2 = src.crop((380, 10, 985, 553))
    compass = src.crop((120, 300, 215, 410))
    gap = 24
    w = b1.width + f1.width + f2.width + gap * 2
    h = max(b1.height, f1.height, f2.height)
    out = Image.new("RGB", (w, h), "white")
    x = 0
    for im in (b1, f1, f2):
        out.paste(im, (x, h - im.height))
        x += im.width + gap
    out.paste(compass, (b1.width - compass.width - 4, 6))
    out.save(OUT / "plan-wide.png", optimize=True)


def main():
    shutil.copy(FLYER_SRC / "kv-poster.jpg", OUT / "ldk.jpg")
    plan_wide()

    w = Image.open(FLYER_SRC / "logo-white.png").convert("RGBA")
    logo = Image.new("RGBA", w.size, BRAND + (0,))
    logo.putalpha(w.getchannel("A"))
    logo.save(OUT / "logo-brand.png")

    # 屋外で少し離れて読み取るので、誤り訂正は Q（汚れ・反射に強め）
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, border=0,
                      image_factory=qrcode.image.svg.SvgPathImage)
    q.add_data(PORTAL_URL)
    q.make(fit=True)
    q.make_image().save(OUT / "qr-portal.svg")
    print("QR version", q.version, "modules", q.modules_count, "->", PORTAL_URL)

    m = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0,
                      image_factory=qrcode.image.svg.SvgPathImage)
    m.add_data(MAIL_URL, optimize=20)
    m.make(fit=True)
    m.make_image().save(OUT / "qr-mail.svg")
    print("mail QR version", m.version, "modules", m.modules_count)

    gq = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0,
                       image_factory=qrcode.image.svg.SvgPathImage)
    gq.add_data(GMAIL_URL, optimize=20)
    gq.make(fit=True)
    gq.make_image().save(OUT / "qr-gmail.svg")
    print("gmail QR version", gq.version, "modules", gq.modules_count)


if __name__ == "__main__":
    main()
