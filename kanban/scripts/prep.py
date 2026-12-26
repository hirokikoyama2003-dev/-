"""現地看板（A3×2枚 → 横長A2相当）の素材を準備する。

- 写真: LDK（元画像のまま、カラー）
- ロゴ: ブランドカラー版（shiryo/scripts/prep.py と同じ作り方）
- QRコード: 自社ポータルの物件ページ（現地看板経由と分かるパラメータ付き）

前提: flyer/scripts/fetch_assets.sh で元画像を取得済み
使い方: python3 kanban/scripts/prep.py
"""
import shutil
from pathlib import Path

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


def main():
    shutil.copy(FLYER_SRC / "kv-poster.jpg", OUT / "ldk.jpg")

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


if __name__ == "__main__":
    main()
