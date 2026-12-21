"""販売図面用の画像素材を作る（写真のトリミング＋キャプション、差し込み枠、ラベル類）。

出力は assets/ 。サイズは build_docx.js のレイアウト（DXA）に合わせた縦横比で、
印刷用に 1px(96dpi) あたり SCALE 倍の解像度で書き出す。
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).parent
SRC, OUT = HERE / "src", HERE / "assets"
OUT.mkdir(exist_ok=True)
SCALE = 4  # 96dpi × 4 ≒ 384dpi

NOTO = "/usr/share/fonts/opentype/noto/"
SERIF_B = NOTO + "NotoSerifCJK-Bold.ttc"
SERIF_R = NOTO + "NotoSerifCJK-Regular.ttc"
SANS_R = NOTO + "NotoSansCJK-Regular.ttc"
NAVY = (22, 43, 72)
RED = (190, 22, 34)


def font(path, px):
    return ImageFont.truetype(path, int(px), index=0)


def px(dxa):
    """DXA → 出力ピクセル"""
    return round(dxa / 15 * SCALE)


def caption(img, text, size=11):
    """写真右下に白地のキャプション（参考図面と同じ体裁）"""
    d = ImageDraw.Draw(img, "RGBA")
    f = font(SERIF_R, size * SCALE)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    pad_x, pad_y, m = 9 * SCALE, 4 * SCALE, 6 * SCALE
    w, h = r - l + pad_x * 2, b - t + pad_y * 2
    x0, y0 = img.width - w - m, img.height - h - m
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(255, 255, 255, 225))
    d.text((x0 + pad_x - l, y0 + pad_y - t), text, font=f, fill=(40, 40, 40))
    return img


def photo(name, out, w_dxa, h_dxa, text, centering=(0.5, 0.5)):
    im = Image.open(SRC / name).convert("RGB")
    im = ImageOps.fit(im, (px(w_dxa), px(h_dxa)), Image.LANCZOS, centering=centering)
    caption(im, text)
    im.save(OUT / out, quality=92)


def placeholder(out, w_dxa, h_dxa, title, note):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), (214, 218, 224))
    d = ImageDraw.Draw(im)
    # 斜線ハッチで「差し替え枠」と一目でわかるように
    step = 22 * SCALE
    for x in range(-im.height, im.width, step):
        d.line([(x, im.height), (x + im.height, 0)], fill=(204, 208, 215), width=2 * SCALE)
    f1, f2 = font(SERIF_B, 22 * SCALE), font(SANS_R, 10 * SCALE)
    for txt, f, dy in ((title, f1, -14), (note, f2, 22)):
        l, t, r, b = d.textbbox((0, 0), txt, font=f)
        d.text(((im.width - (r - l)) / 2 - l, im.height / 2 + dy * SCALE - (b - t) / 2 - t),
               txt, font=f, fill=(95, 105, 120))
    im.save(OUT / out, quality=92)


def label_unpublished():
    """左上の「未公開」ラベル（赤い正方形を縦に3つ）"""
    cell, gap, n = 44 * SCALE, 4 * SCALE, 3
    im = Image.new("RGBA", (cell, cell * n + gap * (n - 1)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font(SERIF_B, 32 * SCALE)
    for i, ch in enumerate("未公開"):
        y = i * (cell + gap)
        d.rectangle([0, y, cell - 1, y + cell - 1], fill=RED, outline=(255, 255, 255), width=SCALE)
        l, t, r, b = d.textbbox((0, 0), ch, font=f)
        d.text(((cell - (r - l)) / 2 - l, y + (cell - (b - t)) / 2 - t), ch, font=f, fill="white")
    im.save(OUT / "label_unpublished.png")


def floating_caption(out, text):
    """差し込み写真の上に重ねるキャプション（写真を差し替えても残る）"""
    f = font(SERIF_R, 11 * SCALE)
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    pad_x, pad_y = 9 * SCALE, 4 * SCALE
    im = Image.new("RGBA", (r - l + pad_x * 2, b - t + pad_y * 2), (255, 255, 255, 225))
    ImageDraw.Draw(im).text((pad_x - l, pad_y - t), text, font=f, fill=(40, 40, 40))
    im.save(OUT / out)
    return im.size


def under_construction(w_dxa, h_dxa):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([SCALE, SCALE, im.width - SCALE - 1, im.height - SCALE - 1], outline=(150, 150, 150), width=SCALE)
    f = font(SERIF_B, 46 * SCALE)
    l, t, r, b = d.textbbox((0, 0), "作成中", font=f)
    d.text(((im.width - (r - l)) / 2 - l, (im.height - (b - t)) / 2 - t), "作成中", font=f, fill=(20, 20, 20))
    im.save(OUT / "floorplan_wip.png")


def access_badge():
    s = 58 * SCALE
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, s - 1, s - 1], fill=(246, 244, 238))
    f = font(SERIF_R, 9 * SCALE)
    l, t, r, b = d.textbbox((0, 0), "ACCESS", font=f)
    d.text(((s - (r - l)) / 2 - l, (s - (b - t)) / 2 - t), "ACCESS", font=f, fill=NAVY)
    im.save(OUT / "access_badge.png")


if __name__ == "__main__":
    import json, sys
    L = json.loads(sys.argv[1])  # build_docx.js と同じ寸法を受け取る
    placeholder("site_photo.jpg", *L["site"], "現地写真", "Wordで右クリック →「図の変更」で差し替え")
    placeholder("road_photo.jpg", *L["road"], "前面道路", "Wordで右クリック →「図の変更」で差し替え")
    photo("takashimaya.jpg", "p_takashimaya.jpg", *L["top3"], "玉川高島屋S・C（約870m）", (0.5, 0.45))
    photo("rise.jpg", "p_rise.jpg", *L["side"], "二子玉川ライズ（約840m）", (0.5, 0.35))
    photo("shakeshack.jpg", "p_shakeshack.jpg", *L["side"], "Shake Shack 二子玉川（約900m）", (0.5, 0.55))
    label_unpublished()
    sizes = {k: floating_caption(f"cap_{k}.png", t) for k, t in (("site", "現地写真"), ("road", "現地写真（前面道路）"))}
    under_construction(*L["floor"])
    access_badge()
    print(json.dumps({k: [v[0] / SCALE, v[1] / SCALE] for k, v in sizes.items()}))
