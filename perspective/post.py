import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
import numpy as np

src, dst, title = sys.argv[1], sys.argv[2], sys.argv[3]
dusk = '--dusk' in sys.argv
im = Image.open(src).convert('RGB')
a = np.asarray(im).astype(np.float32) / 255.0
# やわらかいSカーブ
a = a + 0.06 * np.sin(2 * np.pi * a) * -0.5 * (1 if not dusk else 0.6)
a = np.clip(a, 0, 1)
# わずかに暖色寄せ（昼）/ 寒暖差（夕）
if not dusk:
    a[..., 0] *= 1.012; a[..., 2] *= 0.985
# 周辺減光
h, w = a.shape[:2]
yy, xx = np.mgrid[0:h, 0:w]
r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
vig = 1 - 0.16 * np.clip(r - 0.55, 0, None) ** 1.6
a = a * vig[..., None]
im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
im = im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
im = ImageEnhance.Color(im).enhance(1.04)

d = ImageDraw.Draw(im)
fb = ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf', int(w * 0.0145))
fs = ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf', int(w * 0.0085))
pad = int(w * 0.018)
note = '※掲載のパースは計画段階の図面を基に描き起こしたイメージで、実際とは異なります。外構・植栽・近隣建物は想定・簡略表現です。'
# 下部に薄い帯
band = int(w * 0.034)
ov = Image.new('RGBA', im.size, (0, 0, 0, 0))
od = ImageDraw.Draw(ov)
od.rectangle([0, h - band, w, h], fill=(20, 20, 20, 120))
im = Image.alpha_composite(im.convert('RGBA'), ov).convert('RGB')
d = ImageDraw.Draw(im)
d.text((pad, h - band / 2), title, font=fb, fill=(245, 243, 238), anchor='lm')
d.text((w - pad, h - band / 2), note, font=fs, fill=(225, 222, 215), anchor='rm')
im.save(dst, quality=92)
print('saved', dst)
