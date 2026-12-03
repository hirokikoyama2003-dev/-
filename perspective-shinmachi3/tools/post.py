# -*- coding: utf-8 -*-
"""レンダリング後の仕上げ（Photoshop で行うレタッチ相当）
  1. 光源まわりのグロー（ブルーム）
  2. スプリットトーン（影をわずかに青、ハイライトを暖色に）
  3. 周辺減光（ビネット）
  4. アンシャープマスク
  5. 「※掲載の建物パースはイメージです。」の注記（不動産広告の慣行）
使い方: python3 post.py in.png out_base [--caption]
"""
import sys
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont

src, base = sys.argv[1], sys.argv[2]
caption = '--caption' in sys.argv

im = Image.open(src).convert('RGB')
a = np.asarray(im).astype(np.float32) / 255.0
H, W = a.shape[:2]
k = W / 2400.0


def to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def box_blur(x, r):
    r = max(1, int(r))
    c = np.cumsum(np.pad(x, ((0, 0), (r + 1, r), (0, 0)), mode='edge'), axis=1)
    x = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
    c = np.cumsum(np.pad(x, ((r + 1, r), (0, 0), (0, 0)), mode='edge'), axis=0)
    return (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)


def gblur(x, sigma):
    r = sigma * 1.0
    for _ in range(3):
        x = box_blur(x, r)
    return x


lin = to_lin(a)
lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]

# 1. bloom
thr = 0.45
bright = lin * np.clip((lum - thr) / (1 - thr), 0, 1)[..., None]
bloom = np.zeros_like(lin)
for sigma, w in ((4 * k, 0.45), (14 * k, 0.35), (45 * k, 0.3)):
    bloom += gblur(bright, sigma) * w
lin = lin + bloom * 0.55

# 2. split tone
lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
t = np.clip(lum / 0.35, 0, 1)[..., None]
t = t * t * (3 - 2 * t)
shadow_tint = np.array([0.97, 0.985, 1.035], np.float32)
high_tint = np.array([1.03, 1.0, 0.965], np.float32)
lin = lin * (shadow_tint * (1 - t) + high_tint * t)

# 3. vignette
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
rx = (xx - W / 2) / (W / 2); ry = (yy - H / 2) / (H / 2)
r2 = (rx * rx * 0.8 + ry * ry * 1.0)
vig = 1 - 0.16 * np.clip(r2, 0, 1.6) ** 1.4
lin = lin * vig[..., None]

out = Image.fromarray((to_srgb(lin) * 255 + 0.5).astype(np.uint8))
# 4. sharpen
out = out.filter(ImageFilter.UnsharpMask(radius=1.3 * k, percent=55, threshold=2))

out.save(base + '_clean.png', optimize=True)
out.save(base + '_clean.jpg', quality=93, subsampling=0)

if caption:
    d = ImageDraw.Draw(out)
    font = ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf', int(22 * k))
    txt = '※掲載の建物パースはイメージです。'
    bb = d.textbbox((0, 0), txt, font=font)
    x = W - (bb[2] - bb[0]) - int(36 * k); y = H - (bb[3] - bb[1]) - int(30 * k)
    d.text((x + 1, y + 1), txt, font=font, fill=(0, 0, 0))
    d.text((x, y), txt, font=font, fill=(236, 232, 226))
    out.save(base + '.png', optimize=True)
    out.save(base + '.jpg', quality=93, subsampling=0)
print('saved', base)
