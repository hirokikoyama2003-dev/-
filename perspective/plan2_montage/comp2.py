# 現況写真 + レンダー（上方150px拡張）合成
import sys, numpy as np
from PIL import Image, ImageFilter, ImageDraw
PAD = 150
site = Image.open('site.jpg').convert('RGB'); W, H0 = site.size
S0 = np.asarray(site).astype(np.float32) / 255
L0 = S0.mean(2)

# ---------- 上方拡張: 空・電柱・電線を写真上端から延長
Lmax0 = np.asarray(Image.fromarray((L0*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))).astype(np.float32)/255
thin = (Lmax0 - L0) > 0.06                      # 細い暗線（電線）
pole = np.zeros_like(thin); pole[:, 745:812] = True
pole &= (S0[..., 2] - S0[..., 0]) < 0.30   # 電柱本体（灰色）だけ
# 空テンプレート: 上端20行から電線を除いた列ごとの色
top = S0[:24].copy(); m = thin[:24] & ~pole[:24]
skycol = np.zeros((W, 3), np.float32)
for x in range(W):
    ok = ~m[:, x]
    skycol[x] = top[ok, x].mean(0) if ok.any() else top[:, x].mean(0)
skycol = np.asarray(Image.fromarray((skycol[None]*255).astype(np.uint8)).resize((W, 1))).astype(np.float32)[0]/255
# 電柱以外は横方向に平滑化
sc2 = skycol.copy()
for c in range(3): sc2[740:818, c] = np.linspace(skycol[738, c], skycol[820, c], 78)
sm = np.asarray(Image.fromarray((sc2[None].repeat(8,0)*255).astype(np.uint8)).filter(ImageFilter.BoxBlur(25))).astype(np.float32)[0]/255
band = np.zeros(W, bool); band[745:812] = True
sat = skycol[:, 2] - skycol[:, 0]
palpha = np.clip((0.42 - sat) / 0.12, 0, 1) * band          # 灰色ほど電柱
palpha = np.convolve(palpha, [0.25, 0.5, 0.25], 'same')
base = np.where(band[:, None], skycol, sm)
grad = (S0[0:30].reshape(-1,3).mean(0) - S0[100:130].reshape(-1,3).mean(0)) / 100.0   # 1行あたりの変化
pad = np.zeros((PAD, W, 3), np.float32)
rng = np.random.default_rng(1)
xs = np.arange(W)
for j in range(PAD):
    d = PAD - j
    shift = 0.05 * d                               # 電柱の傾き（上ほど右へ）
    row = np.stack([np.interp(xs - shift, xs, base[:, c]) for c in range(3)], 1)
    skyonly = sm + grad * d
    pm = np.interp(xs - shift, xs, palpha)[:, None]
    row = row * pm + skyonly * (1 - pm)
    pad[j] = row + rng.normal(0, 0.004, (W, 1))
# 電線: 上端200行のハフ変換で直線を拾って延長
ys, xw = np.nonzero(thin[:200] & ~pole[:200] & (S0[:200, :, 2] > 0.35))
th = np.deg2rad(np.arange(-80, 81, 0.5)); diag = int(np.hypot(W, 200)) + 1
acc = np.zeros((len(th), 2*diag), np.int32)
for i, t in enumerate(th):
    r = np.round(xw*np.cos(t) + ys*np.sin(t)).astype(int) + diag
    np.add.at(acc[i], r, 1)
lines = []
A = acc.copy()
for _ in range(12):
    i, r = np.unravel_index(A.argmax(), A.shape)
    if A[i, r] < 120: break
    if not (abs(np.rad2deg(th[i])) < 8 and 730 < r - diag < 830):   # 電柱の輪郭は除外
        lines.append((th[i], r - diag, A[i, r]))
    A[max(0,i-6):i+7, max(0,r-12):r+13] = 0
print('wires', [(round(np.rad2deg(t),1), r, v) for t, r, v in lines])
canvas = np.concatenate([pad, S0], 0)
img = Image.fromarray((np.clip(canvas,0,1)*255).astype(np.uint8))
hi = Image.new('L', (W*4, (PAD+40)*4), 0); dr = ImageDraw.Draw(hi)
for t, r, v in lines:
    # x*cos + y*sin = r  （y は写真座標）。y=-PAD..0 の範囲で描く
    c, s = np.cos(t), np.sin(t)
    if abs(c) < 1e-3: continue
    y1, y2 = -PAD, 2
    x1, x2 = (r - s*y1)/c, (r - s*y2)/c
    dr.line([(x1*4, (y1+PAD)*4), (x2*4, (y2+PAD)*4)], fill=255, width=7)
wm = np.asarray(hi.resize((W, PAD+40), Image.LANCZOS)).astype(np.float32)[:PAD, :, None]/255
wcol = np.array([0.16, 0.24, 0.36], np.float32)
canvas[:PAD] = canvas[:PAD]*(1-wm*0.85) + wcol*wm*0.85
S = canvas; H = H0 + PAD

# ---------- レンダー合成
ren = Image.open(sys.argv[1]).convert('RGBA').resize((W, H), Image.LANCZOS)
R = np.asarray(ren).astype(np.float32) / 255
rgb, a = R[..., :3], R[..., 3:4]
lum = rgb.mean(axis=2, keepdims=True)
rgb = np.clip(lum + (rgb - lum) * 1.03, 0, 1) * 1.04
rgb = np.clip((rgb - 0.5) * 1.06 + 0.5 + 0.015, 0, 1)
comp = rgb * a + S * (1 - a)
# 手前の電線を戻す（空の内部だけ。境界は侵食して除外）
Simg = Image.fromarray((np.clip(S,0,1)*255).astype(np.uint8))
L = S.mean(2)
Lmax = np.asarray(Image.fromarray((L*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))).astype(np.float32)/255
med = np.asarray(Simg.filter(ImageFilter.MedianFilter(21))).astype(np.float32)/255
sky = (med[..., 2] > 0.55) & ((med[..., 2] - med[..., 0]) > 0.28)
sky = np.asarray(Image.fromarray((sky*255).astype(np.uint8)).filter(ImageFilter.MinFilter(25))) > 127
wire = ((Lmax - L) > 0.10) & sky
wire &= (np.arange(H)[:, None] < int(PAD + H0 * 0.40))
from scipy import ndimage
lab, n = ndimage.label(wire & (a[..., 0] > 0.5), np.ones((3, 3)))
for i, sl in enumerate(ndimage.find_objects(lab), 1):   # 建物上の短い断片（遠景の屋根際）は除外
    if max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) < 60: wire[sl][lab[sl] == i] = False
wm = Image.fromarray((wire * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
wm = np.clip(np.asarray(wm).astype(np.float32)[..., None] / 255 * 1.6, 0, 1) * (a > 0.5)
comp = comp * (1 - wm) + S * wm
im = Image.fromarray((np.clip(comp, 0, 1) * 255).astype(np.uint8))
im = im.filter(ImageFilter.UnsharpMask(radius=1.0, percent=35, threshold=2))
im.save(sys.argv[2], quality=93); print('saved', sys.argv[2], im.size)
if len(sys.argv) > 3: img.save(sys.argv[3], quality=90)
