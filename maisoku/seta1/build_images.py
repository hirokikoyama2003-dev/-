"""販売図面用の画像素材を作る（写真のトリミング＋キャプション、差し込み枠、ラベル類）。

出力は assets/ 。寸法は build_docx.js から JSON で受け取り（DXA）、
印刷用に 96dpi の SCALE 倍で書き出す。キャプションは瀬田1丁目の図面と同じ
「白文字＋縁取り」を写真の右下に置く。
"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).parent
SRC, OUT = HERE / "src", HERE / "assets"
OUT.mkdir(exist_ok=True)
SCALE = 4

NOTO = "/usr/share/fonts/opentype/noto/"
SERIF_B = NOTO + "NotoSerifCJK-Bold.ttc"
SANS_R = NOTO + "NotoSansCJK-Regular.ttc"


def font(path, pt):
    return ImageFont.truetype(path, int(pt * SCALE * 96 / 72), index=0)


def px(dxa):
    return round(dxa / 15 * SCALE)


def draw_caption(img, text, pt=8.5, anchor_xy=None):
    """白文字＋濃い縁取り（参考図面のキャプション体裁）。右下基準。"""
    d = ImageDraw.Draw(img)
    f = font(SERIF_B, pt)
    m = 5 * SCALE
    x, y = anchor_xy or (img.width - m, img.height - m)
    d.text((x, y), text, font=f, fill="white", anchor="rd", stroke_width=int(1.6 * SCALE), stroke_fill=(25, 25, 25))
    return img


def photo(name, out, w_dxa, h_dxa, text, centering=(0.5, 0.5), pt=8.5):
    im = Image.open(SRC / name).convert("RGB")
    im = ImageOps.fit(im, (px(w_dxa), px(h_dxa)), Image.LANCZOS, centering=centering)
    draw_caption(im, text, pt)
    im.save(OUT / out, quality=92)


def placeholder(out, w_dxa, h_dxa, title):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), (214, 218, 224))
    d = ImageDraw.Draw(im)
    step = 22 * SCALE
    for x in range(-im.height, im.width, step):
        d.line([(x, im.height), (x + im.height, 0)], fill=(204, 208, 215), width=2 * SCALE)
    f1, f2 = font(SERIF_B, 15), font(SANS_R, 6.5)
    cx, cy = im.width / 2, im.height / 2
    d.text((cx, cy - 4 * SCALE), title, font=f1, fill=(95, 105, 120), anchor="md")
    for i, line in enumerate(("Wordで右クリック", "→「図の変更」で差し替え")):
        d.text((cx, cy + (6 + i * 11) * SCALE), line, font=f2, fill=(95, 105, 120), anchor="mt")
    im.save(OUT / out, quality=92)


def label_unpublished():
    """メイン写真左上の「未公開」（瀬田1丁目の「初公開」と同じ白抜き大文字）"""
    f = font(SERIF_B, 30)
    text = "未 公 開"
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    l, t, r, b = d0.textbbox((0, 0), text, font=f, stroke_width=3 * SCALE)
    pad = 8 * SCALE
    im = Image.new("RGBA", (r - l + pad * 2, b - t + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((pad - l + 2 * SCALE, pad - t + 2 * SCALE), text, font=f, fill=(0, 0, 0, 170),
                                stroke_width=3 * SCALE, stroke_fill=(0, 0, 0, 170))
    im = Image.alpha_composite(im, shadow.filter(ImageFilter.GaussianBlur(3 * SCALE)))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill="white", stroke_width=int(1.8 * SCALE),
                            stroke_fill=(122, 92, 46))
    im.save(OUT / "label_unpublished.png")
    return im.size


def floating_caption(out, text, pt=8.5):
    """差し込み枠の上に重ねるキャプション（写真を差し替えても残る）"""
    f = font(SERIF_B, pt)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    sw = int(1.6 * SCALE)
    l, t, r, b = d0.textbbox((0, 0), text, font=f, stroke_width=sw)
    im = Image.new("RGBA", (r - l + 2, b - t + 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((1 - l, 1 - t), text, font=f, fill="white", stroke_width=sw, stroke_fill=(25, 25, 25))
    im.save(OUT / out)
    return im.size


def under_construction(w_dxa, h_dxa):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([SCALE, SCALE, im.width - SCALE - 1, im.height - SCALE - 1], outline=(150, 150, 150), width=SCALE)
    d.text((im.width / 2, im.height / 2), "作成中", font=font(SERIF_B, 26), fill=(20, 20, 20), anchor="mm")
    im.save(OUT / "floorplan_wip.png")


if __name__ == "__main__":
    L = json.loads(sys.argv[1])
    photo("gaikan.jpg", "p_gaikan.jpg", *L["hero"], "外観パース（参考プラン）", (0.5, 0.6))
    photo("naikan.jpg", "p_naikan.jpg", *L["naikan"], "内観パース（参考プラン）", (0.45, 0.5))
    placeholder("site_photo.jpg", *L["site"], "現地写真")
    placeholder("road_photo.jpg", *L["road"], "前面道路")
    photo("takashimaya.jpg", "p_takashimaya.jpg", *L["side"], "玉川高島屋S・C（約870m）", (0.5, 0.45), 6.3)
    photo("rise.jpg", "p_rise.jpg", *L["side"], "二子玉川ライズ（約840m）", (0.5, 0.4), 6.3)
    under_construction(*L["floor"])
    sizes = {"label": label_unpublished(),
             "site": floating_caption("cap_site.png", "現地写真"),
             "road": floating_caption("cap_road.png", "前面道路")}
    print(json.dumps({k: [v[0] / SCALE, v[1] / SCALE] for k, v in sizes.items()}))
