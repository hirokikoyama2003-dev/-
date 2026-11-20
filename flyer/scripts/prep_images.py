"""白黒（スミ1色）印刷向けに画像を下ごしらえする。

- 写真: グレースケール化 → レベル補正 → 中間調を持ち上げ（印刷時のドットゲインで暗く沈むのを防ぐ）
        → シャドウ/ハイライトを網点が飛ばない範囲に収める → 軽いアンシャープ
- 間取り図: 色面を明るいグレーに、線を濃く
- 地図: 全体を明るく沈めて、上に重ねるラベルを目立たせる
- ロゴ: 白ロゴから黒ロゴを作る
- QRコード: 担当 古山宛ての予約メール（mailto）をSVGで作る

使い方: python3 flyer/scripts/prep_images.py
"""
from pathlib import Path
from urllib.parse import quote

import qrcode
import qrcode.image.svg
from PIL import Image, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src-img"
OUT = ROOT / "img"
OUT.mkdir(exist_ok=True)

# QRコード：担当 古山宛ての予約メール（件名・本文入り）を開く mailto リンク。
# 件名の「（チラシ）」でポスティング経由の反響を見分ける。
# 本文は短くしてQRの密度を抑える（読み取りやすさ優先）。
MAIL_TO = "h-koyama@landix.jp"
MAIL_SUBJECT = "深沢6丁目 見学予約（チラシ）"
MAIL_BODY = "お名前：\nご希望日時：\nお電話番号：\n"
QR_URL = f"mailto:{MAIL_TO}?subject={quote(MAIL_SUBJECT)}&body={quote(MAIL_BODY)}"


def tone_curve(gamma=0.86, black=14, white=248, contrast=0.12):
    """0-255 → 0-255 のLUT。gamma<1で中間調を明るく、contrastで軽いS字。"""
    lut = []
    for i in range(256):
        x = i / 255
        x = x ** gamma
        # 軽いS字カーブ（中間調のコントラストを少しだけ上げる）
        s = x + contrast * (x - 0.5) * (1 - abs(2 * x - 1))
        s = min(max(s, 0.0), 1.0)
        lut.append(round(black + (white - black) * s))
    return lut


def photo(name, gamma=0.86, contrast=0.12, cutoff=0.4):
    im = Image.open(SRC / f"{name}.jpg").convert("RGB")
    g = ImageOps.grayscale(im)
    g = ImageOps.autocontrast(g, cutoff=cutoff)
    g = g.point(tone_curve(gamma=gamma, contrast=contrast))
    g = g.filter(ImageFilter.UnsharpMask(radius=1.4, percent=70, threshold=2))
    g.save(OUT / f"{name}.jpg", quality=93, subsampling=0)


def floorplan():
    g = ImageOps.grayscale(Image.open(SRC / "floorplan.jpg").convert("RGB"))
    g = ImageOps.autocontrast(g, cutoff=0.2)

    def f(v):
        # 色面(およそ190以上)は明るい薄グレーに、線は濃く
        if v >= 190:
            return round(228 + (v - 190) * (255 - 228) / 65)
        return round(v * 0.8)

    g = g.point([f(i) for i in range(256)])
    g.save(OUT / "floorplan.png", optimize=True)


def map_base():
    im = Image.open(SRC / "map-osm.jpg").convert("RGB")
    # 桜新町駅〜現地〜駒沢公園が入る範囲に切り出し
    im = im.crop((150, 0, 1150, 640))
    g = ImageOps.grayscale(im)
    g = ImageOps.autocontrast(g, cutoff=0.5)
    # 明るい帯域(118〜250)に圧縮して、重ねる文字を目立たせる
    g = g.point([round(118 + i * (250 - 118) / 255) for i in range(256)])
    g.save(OUT / "map.jpg", quality=92, subsampling=0)


def logos():
    w = Image.open(SRC / "logo-white.png").convert("RGBA")
    w.save(OUT / "logo-white.png")
    black = Image.new("RGBA", w.size, (0, 0, 0, 0))
    black.putalpha(w.getchannel("A"))
    black.save(OUT / "logo-black.png")


def qr():
    q = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=0,
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    # optimize: パーセントエンコード部分を英数字モードで詰めて、QRを小さく（読み取りやすく）する
    q.add_data(QR_URL, optimize=20)
    q.make(fit=True)
    q.make_image().save(OUT / "qr.svg")
    print("QR version", q.version, "modules", q.modules_count, "->", QR_URL)


if __name__ == "__main__":
    for n in ["exterior", "kv-poster", "ldk-main", "ldk-terrace", "kitchen",
              "terrace", "bedroom", "garage-render", "park"]:
        photo(n)
    floorplan()
    map_base()
    logos()
    qr()
    print("done ->", OUT)
