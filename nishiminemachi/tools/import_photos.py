"""写真の原本を assets/src/ に取り込む（表札・ナンバーをぼかし、撮影情報を消す）。

  python3 tools/import_photos.py exterior=/path/IMG_5476.jpeg ldk=/path/IMG_2185.jpeg ...

原本はこのリポジトリに入れない（公開リポジトリのため。隣家の表札や車のナンバーが写っている）。
ぼかす場所は MASKS に、写真の幅・高さに対する割合（0〜1）で書く。原本の解像度が変わっても同じ場所になる。
取り込んだ写真は長辺 2048px 以下・EXIF なし（撮影日時・位置情報を残さない）で保存する。
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "src"
MAX_SIDE = 2048

# key: [(左, 上, 右, 下), ...]  割合。原本のファイル名はメモ
MASKS = {
    # IMG_5476：左の隣家の表札と郵便受けの名札
    "exterior": [(0.056, 0.708, 0.110, 0.745), (0.035, 0.736, 0.123, 0.778)],
    # IMG_5477：左の隣家の表札と郵便受け
    "exterior-front": [(0.171, 0.694, 0.205, 0.725)],
    # IMG_5474：左の隣家の表札2か所
    "exterior-side": [(0.061, 0.639, 0.097, 0.659), (0.206, 0.656, 0.231, 0.678)],
    # IMG_2077：右の車と、左の車庫の車のナンバー
    "street-1": [(0.902, 0.552, 0.969, 0.610), (0.238, 0.518, 0.261, 0.546)],
}


def blur_boxes(im, boxes):
    w, h = im.size
    for fx0, fy0, fx1, fy1 in boxes:
        box = (round(fx0 * w), round(fy0 * h), round(fx1 * w), round(fy1 * h))
        region = im.crop(box)
        r = max(6, round(min(region.size) * 0.45))
        # 文字が読めなくなるまで粗くしてから、なじませる
        small = region.resize((max(1, region.width // 10), max(1, region.height // 10)), Image.BILINEAR)
        region = small.resize(region.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(r))
        mask = Image.new("L", region.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, region.width - 1, region.height - 1), radius=r // 2, fill=255)
        im.paste(region, box, mask.filter(ImageFilter.GaussianBlur(2)))
    return im


def main(pairs):
    SRC.mkdir(parents=True, exist_ok=True)
    for pair in pairs:
        key, path = pair.split("=", 1)
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        im = blur_boxes(im, MASKS.get(key, []))
        out = SRC / f"{key}.jpg"
        im.save(out, "JPEG", quality=92, optimize=True)  # exif を渡さないので撮影情報は残らない
        print(f"assets/src/{key}.jpg {im.size[0]}x{im.size[1]}  ぼかし {len(MASKS.get(key, []))} か所")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
