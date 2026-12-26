"""間取り図の元画像を階ごとに切り出して img/ に書き出す。
使い方: python3 prepare_plans.py <一括の間取り図> <分割の間取り図>
一括の図面を差し替えたら IKKATSU の座標（元画像のpx）だけ直す。"""
import sys
from PIL import Image, ImageDraw

IKKATSU = {  # 914x513px の図面での座標: 切り出し範囲, 消す「1F」等の文字
    "3f": ((600, 11, 870, 183), (748, 179, 772, 196)),
    "2f": ((469, 201, 901, 500), (879, 471, 904, 488)),
    "1f": ((13, 201, 445, 500), (424, 469, 446, 486)),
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
        c.resize((c.width * 3, c.height * 3), Image.LANCZOS).save(f"img/ikkatsu-{k}.png", optimize=True)
    im = Image.open(bunkatsu).convert("RGB")
    s = im.width / 1600
    for k, box in BUNKATSU.items():
        im.crop(tuple(round(v * s) for v in box)).save(f"img/bunkatsu-{k}.png", optimize=True)

main(*sys.argv[1:3])
