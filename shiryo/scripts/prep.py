"""物件資料（資料請求用PDF）の素材を準備する。

- 写真・間取り図はカラーのまま img/ へ（長辺1800px以内に揃える）
- ロゴ: 白ロゴからブランドカラー（#FE3500）版を作る
- QRコード: 担当 古山宛ての見学予約メール（件名で「資料」経由と分かる）

前提: flyer/scripts/fetch_assets.sh と shiryo/scripts/fetch_assets.sh で元画像を取得済み
使い方: python3 shiryo/scripts/prep.py
"""
from pathlib import Path
from urllib.parse import quote

import qrcode
import qrcode.image.svg
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
FLYER_SRC = ROOT / "flyer" / "src-img"
SRC = ROOT / "shiryo" / "src-img"
OUT = ROOT / "shiryo" / "img"
OUT.mkdir(parents=True, exist_ok=True)

BRAND = (254, 53, 0)  # #FE3500

MAIL_TO = "h-koyama@landix.jp"
MAIL_SUBJECT = "深沢6丁目 見学予約（資料）"
MAIL_BODY = "お名前：\nご希望日時：\nお電話番号：\n"
MAIL_URL = f"mailto:{MAIL_TO}?subject={quote(MAIL_SUBJECT)}&body={quote(MAIL_BODY)}"


def save_photo(src: Path, name: str, max_side=1800, quality=86):
    im = Image.open(src).convert("RGB")
    im.thumbnail((max_side, max_side), Image.LANCZOS)
    im.save(OUT / f"{name}.jpg", quality=quality, optimize=True, progressive=True)


def main():
    for n in ["exterior", "kv-poster", "ldk-main", "ldk-terrace", "kitchen",
              "ldk-tile", "terrace", "bedroom", "garage-render", "park"]:
        save_photo(FLYER_SRC / f"{n}.jpg", n)
    save_photo(FLYER_SRC / "floorplan.jpg", "floorplan", max_side=2000, quality=90)

    for n in ["st-sakurashinmachi", "st-komazawadaigaku", "summit", "park-portal",
              "sch-fukasawa-e", "sch-fukasawa-j"]:
        save_photo(SRC / f"{n}.jpg", n)
    Image.open(SRC / "main-1.png").convert("RGB").save(OUT / "area-map.png", optimize=True)

    w = Image.open(FLYER_SRC / "logo-white.png").convert("RGBA")
    logo = Image.new("RGBA", w.size, BRAND + (0,))
    logo.putalpha(w.getchannel("A"))
    logo.save(OUT / "logo-brand.png")
    w.save(OUT / "logo-white.png")

    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0,
                      image_factory=qrcode.image.svg.SvgPathImage)
    q.add_data(MAIL_URL, optimize=20)
    q.make(fit=True)
    q.make_image().save(OUT / "qr-mail.svg")
    print("QR version", q.version, "->", MAIL_URL)
    print("done ->", OUT)


if __name__ == "__main__":
    main()
