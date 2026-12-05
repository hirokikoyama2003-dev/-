"""トレースした間取り（plans/<階>.json）を元図面の画像に重ねて、ずれを確かめる.

  python overlay.py <work> <階> <図面.png> --p0 0,0=812,1460 --p1 9100,3855=2970,545
  → <work>/out/overlay-<階>.png

--p0 / --p1 は「図面座標(mm)=画像のピクセル」を2点。通り芯の交点（X1/Y1 と、対角の通り芯）を使うと正確。
図面座標は plan-json.md と同じ（x=図面の右、y=図面の上、rotate なし）。
元図面は薄く、トレースは色で描く：壁＝赤、窓＝青、ドア・引戸・折れ戸・開口＝緑、床の塗り・設備＝橙の細線、
部屋名＝紫の十字と番号（番号と部屋名は標準出力）。色の線が黒い線に乗っていれば合っている。
"""
import argparse
import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import config, work_path


def parse_pt(s):
    a, b = s.split("=")
    x, y = (float(v) for v in a.split(","))
    px, py = (float(v) for v in b.split(","))
    return (x, y), (px, py)


def jp_font(size):
    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", ":lang=ja"], capture_output=True, text=True).stdout.strip()
        if path:
            return ImageFont.truetype(path, size)
    except (OSError, FileNotFoundError):
        pass
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("floor", help="階の名前（plan.floors[].name）か plans/ の JSON ファイル")
    ap.add_argument("image", help="元図面の画像（pdftoppm で作った PNG）")
    ap.add_argument("--p0", required=True, help="図面座標=ピクセル（例 0,0=812,1460）")
    ap.add_argument("--p1", required=True, help="もう1点（対角の通り芯の交点など）")
    ap.add_argument("--margin", type=float, default=1200, help="切り出す余白（図面 mm）")
    ap.add_argument("--out")
    a = ap.parse_args()

    cfg = config(a.work)
    fl = next((f for f in cfg.get("plan", {}).get("floors", []) if f.get("name") == a.floor), None)
    fpath = Path(a.work) / (fl["file"] if fl else a.floor)
    items = json.loads(fpath.read_text(encoding="utf-8"))["items"]

    (x0, y0), (u0, v0) = parse_pt(a.p0)
    (x1, y1), (u1, v1) = parse_pt(a.p1)
    kx = (u1 - u0) / (x1 - x0) if x1 != x0 else None
    ky = (v0 - v1) / (y1 - y0) if y1 != y0 else None
    kx, ky = kx or ky, ky or kx
    if not kx:
        raise SystemExit("--p0 と --p1 は x か y の少なくとも一方が違う点にしてください")
    if abs(kx - ky) / max(kx, ky) > .02:
        print(f"注意: 縦横の縮尺が {abs(kx - ky) / max(kx, ky):.1%} 違います（点の読み違いか、画像のゆがみ）")

    def P(p):
        return u0 + (p[0] - x0) * kx, v0 - (p[1] - y0) * ky

    k = (kx + ky) / 2
    src = Image.open(a.image).convert("RGB")
    xs = [c for e in items for key in ("a", "b", "hinge", "closed", "open", "at") if key in e for c in [e[key][0]]]
    ys = [c for e in items for key in ("a", "b", "hinge", "closed", "open", "at") if key in e for c in [e[key][1]]]
    for e in items:
        if "r" in e:
            xs += e["r"][:2]
            ys += e["r"][2:]
    m = a.margin
    L, T = P((min(xs) - m, max(ys) + m))
    R, B = P((max(xs) + m, min(ys) - m))
    box = tuple(int(v) for v in (max(0, L), max(0, T), min(src.width, R), min(src.height, B)))
    base = Image.blend(src, Image.new("RGB", src.size, "white"), .45)
    ov = Image.new("RGBA", src.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = jp_font(max(12, int(170 * k)))
    lw = lambda mm: max(2, int(round(mm * k)))
    RED, BLUE, GREEN, ORANGE, PURPLE = (220, 30, 30, 200), (20, 90, 230, 230), (0, 150, 70, 230), (240, 140, 0, 170), (150, 40, 180, 255)
    n = 0
    for e in items:
        t = e.get("t")
        if t == "wall":
            w = {"ext": 150, "int": 95}.get(e.get("w", "int"), e.get("w", 95))
            d.line([P(e["a"]), P(e["b"])], fill=RED, width=lw(float(w)))
        elif t == "window":
            d.line([P(e["a"]), P(e["b"])], fill=BLUE, width=lw(60))
        elif t == "door":
            h, c_, o = P(e["hinge"]), P(e["closed"]), P(e["open"])
            d.line([h, o], fill=GREEN, width=lw(30))
            r = math.dist(h, c_)
            a1 = math.degrees(math.atan2(c_[1] - h[1], c_[0] - h[0]))
            a2 = math.degrees(math.atan2(o[1] - h[1], o[0] - h[0]))
            lo, hi = sorted((a1, a2))
            if hi - lo > 180:
                lo, hi = hi, lo + 360
            d.arc([h[0] - r, h[1] - r, h[0] + r, h[1] + r], lo, hi, fill=GREEN, width=lw(20))
        elif t in ("sliding", "folding", "opening"):
            d.line([P(e["a"]), P(e["b"])], fill=GREEN, width=lw(40))
        elif t in ("rect", "heat", "hatch", "stairs") and "r" in e:
            rx0, rx1, ry0, ry1 = e["r"]
            (pa, pb), (pc, pd) = P((rx0, ry1)), P((rx1, ry0))
            d.rectangle([pa, pb, pc, pd], outline=ORANGE, width=lw(15))
        elif t == "poly":
            d.polygon([P(p) for p in e["pts"]], outline=ORANGE)
        elif t == "ellipse":
            cx, cy = P(e["c"])
            rx, ry = e["r"][0] * k, e["r"][1] * k
            d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=ORANGE, width=lw(15))
        elif t == "label":
            n += 1
            cx, cy = P(e["at"])
            s = lw(120)
            d.line([cx - s, cy, cx + s, cy], fill=PURPLE, width=lw(20))
            d.line([cx, cy - s, cx, cy + s], fill=PURPLE, width=lw(20))
            d.text((cx + s, cy + s * .3), f'{n} {e.get("name", "")} {e.get("sub", "")}'.replace("\n", ""), fill=PURPLE, font=font)
            print(f'{n}: {e.get("name", "")} {e.get("sub", "")}'.replace("\n", ""))
    img = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB").crop(box)
    out = Path(a.out) if a.out else work_path("out", f"overlay-{Path(a.floor).stem}.png")
    out.parent.mkdir(exist_ok=True)
    img.save(out)
    print(out, img.size, f"（{k:.4f} px/mm）")


if __name__ == "__main__":
    main()
