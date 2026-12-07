"""見出し用の梅の花マーク（羽根木公園の梅にちなむ）を描いて ume.png に保存する。"""
import math
from PIL import Image, ImageDraw

S = 4
N = 240 * S
im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
cx = cy = N / 2
R, r = N * 0.25, N * 0.205
PLUM, GOLD = (176, 58, 86, 255), (201, 166, 92, 255)
for k in range(5):
    a = math.radians(-90 + 72 * k)
    x, y = cx + R * math.cos(a), cy + R * math.sin(a)
    d.ellipse([x - r, y - r, x + r, y + r], fill=PLUM)
for k in range(5):  # 花びらの切れ目
    a = math.radians(-90 + 36 + 72 * k)
    d.line([cx, cy, cx + N * 0.5 * math.cos(a), cy + N * 0.5 * math.sin(a)], fill=(0, 0, 0, 0), width=int(N * 0.018))
d.ellipse([cx - N * 0.10, cy - N * 0.10, cx + N * 0.10, cy + N * 0.10], fill=(246, 242, 231, 255))
for k in range(5):  # しべ
    a = math.radians(-90 + 72 * k)
    x, y = cx + N * 0.065 * math.cos(a), cy + N * 0.065 * math.sin(a)
    d.ellipse([x - N * 0.022, y - N * 0.022, x + N * 0.022, y + N * 0.022], fill=GOLD)
d.ellipse([cx - N * 0.03, cy - N * 0.03, cx + N * 0.03, cy + N * 0.03], fill=GOLD)
im.resize((240, 240), Image.LANCZOS).save("ume.png")
