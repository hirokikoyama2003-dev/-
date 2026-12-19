import sys
from PIL import Image, ImageDraw, ImageFont
src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src).convert('RGBA'); w, h = im.size
F = '/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf'
ft = ImageFont.truetype(F, int(w*0.017)); fb = ImageFont.truetype(F, int(w*0.0125)); fs = ImageFont.truetype(F, int(w*0.0095))
ov = Image.new('RGBA', im.size, (0,0,0,0)); d = ImageDraw.Draw(ov)
bw, bh = int(w*0.36), int(h*0.535); x0, y0 = w - bw - int(w*0.02), h - bh - int(h*0.03)
d.rounded_rectangle([x0, y0, x0+bw, y0+bh], 14, fill=(255,255,255,228))
im = Image.alpha_composite(im, ov); d = ImageDraw.Draw(im)
y = y0 + int(h*0.022); X = x0 + int(w*0.016)
d.text((X, y), '法規ボリュームと面積（概算）', font=ft, fill=(30,30,30)); y += int(h*0.05)
rows = [('敷地面積', '137.41㎡'), ('建築面積', '82.33㎡（建ぺい率 59.9% ／ 上限60%）'),
        ('1階 / 2階', '82.33㎡ / 82.33㎡'), ('延床面積', '164.66㎡（49.8坪）'),
        ('うち車庫（不算入）', '17.40㎡（延床の1/5＝32.9㎡以内）'), ('容積対象面積', '147.26㎡（容積率 107.2%）'),
        ('小屋裏ロフト', '天井1.4m以下・2階の1/2以内（不算入）'), ('最高高さ', '7.55m ／ 北軒5.2m・南軒6.5m')]
for k, v in rows:
    d.text((X, y), k, font=fb, fill=(90,90,90)); d.text((X+int(w*0.11), y), v, font=fb, fill=(25,25,25)); y += int(h*0.04)
y += int(h*0.01)
d.rectangle([X, y+4, X+int(w*0.018), y+int(h*0.022)], fill=(225,80,70))
d.text((X+int(w*0.025), y), '赤面：道路斜線1.25（後退0.5m緩和）／北側 第一種高度 5m+0.6d', font=fs, fill=(60,60,60)); y += int(h*0.028)
d.text((X+int(w*0.025), y), '　　　／絶対高さ10m（仮定）', font=fs, fill=(60,60,60)); y += int(h*0.035)
d.text((X, y), '※建ぺい60%は準防火地域内の準耐火建築物による緩和が前提。', font=fs, fill=(90,90,90)); y += int(h*0.028)
d.text((X, y), '※3階建ては北側高度斜線・日影規制で成立しにくく、2階＋ロフトが最大。', font=fs, fill=(90,90,90))
im.convert('RGB').save(dst, quality=92); print('saved')
