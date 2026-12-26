"""間取り図の元画像を階ごとに切り出して img/ に書き出す。
使い方: python3 prepare_plans.py <一括の間取り図> <分割の間取り図>
一括の図面を差し替えたら IKKATSU の座標（元画像のpx）だけ直す。"""
import sys
from PIL import Image, ImageDraw

IKKATSU = {  # 1500x842px の図面での座標: 切り出し範囲, 消す「1F」等の文字
    "3f": ((984, 20, 1428, 298), (1228, 295, 1272, 314)),
    "2f": ((768, 330, 1478, 822), (1442, 771, 1482, 792)),
    "1f": ((20, 330, 730, 822), (696, 769, 734, 788)),
}
BUNKATSU = {  # 幅1600pxに換算した座標（3階分の左右をそろえてある）
    "loft": (28, 197, 1552, 681), "2f": (28, 821, 1552, 1305), "1f": (28, 1446, 1552, 1930),
}

def main(ikkatsu, bunkatsu):
    im = Image.open(ikkatsu).convert("RGB")
    d = ImageDraw.Draw(im)
    for _, label in IKKATSU.values():
        d.rectangle(label, fill="white")
    for k, (box, _) in IKKATSU.items():
        c = im.crop(box)
        c.resize((c.width * 2, c.height * 2), Image.LANCZOS).save(f"img/ikkatsu-{k}.png", optimize=True)
    im = Image.open(bunkatsu).convert("RGB")
    s = im.width / 1600
    for k, box in BUNKATSU.items():
        im.crop(tuple(round(v * s) for v in box)).save(f"img/bunkatsu-{k}.png", optimize=True)

main(*sys.argv[1:3])
