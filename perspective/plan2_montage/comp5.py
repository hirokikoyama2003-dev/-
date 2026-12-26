# 夕景（ブルーアワー）合成: 現況写真を昼→夕に変換し、レンダー(EXR: Combined + Shadow Catcher)と合成
# usage: python3 comp3.py render.exr out.jpg [--exp 2.2] [--bgk 0.22]
import sys, numpy as np, OpenEXR
from PIL import Image, ImageFilter
from scipy import ndimage
arg = lambda k, d: float(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
EXP = arg('--exp', 1.0)      # 全体露出（線形倍率）
BGK = arg('--bgk', 0.20)     # 写真（地上部）の明るさ倍率
SKYK = arg('--skyk', 1.0)
PAD = int(arg('--pad', 150))
MONT = '/tmp/claude-0/s/745558819432/mont/'

def to_lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def to_srgb(c):
    c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)

f = OpenEXR.File(sys.argv[1])
P = {p.name(): p for p in f.parts}
C = [v for k, v in f.parts[0].channels.items()][0].pixels.astype(np.float32)
SCt = None
for p in f.parts:
    for k, v in p.channels.items():
        if k.endswith('Shadow Catcher') and 'Noisy' not in k: SCt = v.pixels.astype(np.float32)
H, W = C.shape[:2]
SCt = SCt[..., :3]
rgb, a = C[..., :3], C[..., 3:4]

bg8 = Image.open(MONT + ('bg_pad.png' if PAD == 150 else f'bg_pad{PAD}.png')).convert('RGB')
if bg8.size != (W, H): bg8 = bg8.resize((W, H), Image.LANCZOS)
S = np.asarray(bg8).astype(np.float32) / 255
sx = W / 2336.0
lin = to_lin(S)

# ---- 空の検出（電線を残すため、平滑化した空に対する比で置換）
med = np.asarray(bg8.filter(ImageFilter.MedianFilter(max(3, int(21 * sx) | 1)))).astype(np.float32) / 255
sky = (med[..., 2] > 0.55) & ((med[..., 2] - med[..., 0]) > 0.28)
DP = PAD - 150
sky[int((1179 + DP) * sx):] = False
lab, n = ndimage.label(sky)
if n:
    sizes = ndimage.sum(sky, lab, range(1, n + 1))
    keep = np.isin(lab, 1 + np.nonzero(sizes > 0.002 * H * W)[0])
    sky = keep
skym = Image.fromarray((sky * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0 * sx + 0.5))
skym = np.asarray(skym).astype(np.float32)[..., None] / 255
smooth = np.asarray(Image.fromarray((S * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(max(3, int(31 * sx) | 1)))).astype(np.float32) / 255
ratio = np.clip(to_lin(S).mean(2, keepdims=True) / np.maximum(to_lin(smooth).mean(2, keepdims=True), 1e-4), 0, 1.2)
yy = np.linspace(0, 1, H)[:, None, None]
hz = (0.53 * 1902 + DP) / (1902 + DP)                                     # 地平線付近（画像高さ比）
t = np.clip(yy / hz, 0, 1)
BRIGHT = '--bright' in sys.argv
if BRIGHT:   # 日没直後の明るい薄暮（参考写真の明るさ）
    top = to_lin(np.array([112, 160, 202]) / 255.0); mid = to_lin(np.array([168, 200, 222]) / 255.0); low = to_lin(np.array([222, 226, 224]) / 255.0)
else:
    top = to_lin(np.array([38, 62, 112]) / 255.0); mid = to_lin(np.array([96, 118, 160]) / 255.0); low = to_lin(np.array([196, 160, 150]) / 255.0)
g1 = np.clip(t / 0.65, 0, 1); g2 = np.clip((t - 0.65) / 0.35, 0, 1)
skycol = (top * (1 - g1) + mid * g1) * (1 - g2) + low * g2
skycol = skycol * SKYK
skyn = skycol * ratio
# 電線は空より暗く
# ---- 地上部: 暗く・青く・コントラストを圧縮（日向/日陰の差を弱める）
Y = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(2, keepdims=True)
GAM = arg('--gam', 0.72)
Yc = 0.18 * (np.maximum(Y, 1e-5) / 0.18) ** GAM
satk = arg('--sat', 0.62)
col = Yc + (lin * (Yc / np.maximum(Y, 1e-5)) - Yc) * satk
ground = col * BGK * (np.array([0.94, 0.98, 1.04]) if BRIGHT else np.array([0.80, 0.92, 1.16]))
bgd = ground * (1 - skym) + skyn * skym

# ---- セットバック部分（道路）: 写真の路面・側溝をカメラで再投影して貼る（色・質感が写真と一致する）
import json
from scipy.ndimage import map_coordinates
CAMJ = json.load(open(MONT + 'cam4.json')); Rm = np.array(CAMJ['R']); Cc = np.array(CAMJ['C']); fo = CAMJ['f']; ppx, ppy = CAMJ['pp']
RBd = arg('--rb', 0.7); SWd = 7.07
gy, gx = np.mgrid[0:H, 0:W].astype(np.float64)
u = gx / sx; v = gy / sx - PAD
d = np.stack([(u - ppx) / fo, -(v - ppy) / fo, np.ones_like(u)], -1) @ Rm      # = (R.T @ d) per pixel
tt = (0 - Cc[2]) / np.where(np.abs(d[..., 2]) < 1e-9, -1e-9, d[..., 2])
gxw = Cc[0] + tt * d[..., 0]; gyw = Cc[1] + tt * d[..., 1]
okg = tt > 0
def proj_px(X, Y):
    P = np.stack([X - Cc[0], Y - Cc[1], np.zeros_like(X) - Cc[2]], -1) @ Rm.T
    return (ppx + fo * P[..., 0] / P[..., 2]) * sx, (ppy - fo * P[..., 1] / P[..., 2] + PAD) * sx
XC_IN, XC_OUT = -0.75, -1.25            # 既存L型側溝（写真上の位置）
GW = XC_IN - XC_OUT                     # 側溝幅
zone_road = okg & (gyw > 0) & (gyw < SWd) & (gxw >= XC_OUT - 0.10) & (gxw < RBd - GW)
zone_gut = okg & (gyw > 0) & (gyw < SWd) & (gxw >= RBd - GW) & (gxw < RBd)
src_x = np.where(zone_gut, gxw - (RBd - XC_IN), gxw - (RBd - GW - XC_OUT) - 0.22)
# 写真の下端に近い参照点は道路方向に3m送った点と滑らかに混ぜる（継ぎ目を出さない）
suA, svA = proj_px(src_x, gyw)
suB, svB = proj_px(src_x, gyw + 3.0)
wB = np.clip((svA - (H - 90 * sx)) / (80 * sx), 0, 1)
wB = np.maximum(wB, ((suA < 2) | (suA > W - 3)).astype(np.float64))
wB = ndimage.gaussian_filter(wB, 3 * sx)[..., None]
zone = (zone_road | zone_gut).astype(np.float32)
zone = ndimage.gaussian_filter(zone, 0.7)[..., None]
resA = np.stack([map_coordinates(bgd[..., c], [svA, suA], order=1, mode='nearest') for c in range(3)], -1)
resB = np.stack([map_coordinates(bgd[..., c], [svB, suB], order=1, mode='nearest') for c in range(3)], -1)
res = (resA * (1 - wB) + resB * wB).astype(np.float32)
# 貼り込んだ路面の明るさを、すぐ外側の既存路面に合わせる（横断方向の明暗ムラを平らにする）
ring_out = okg & (gxw > XC_OUT - 0.6) & (gxw < XC_OUT - 0.15) & (gyw > 0.5) & (gyw < SWd)
Lres = res.mean(2)
if ring_out.sum() > 50:
    T = bgd[ring_out].mean(0)
    bins = np.floor((gxw - (XC_OUT - 0.10)) / 0.1).astype(int)
    gain = np.ones((H, W), np.float32)
    for bi in range(0, 20):
        sel = zone_road & (bins == bi) & (gyw > 0.5)
        if sel.sum() < 30: continue
        gain[zone_road & (bins == bi)] = T.mean() / max(Lres[sel].mean(), 1e-6)
    gain = ndimage.gaussian_filter(gain, 2 * sx)
    res = res * np.clip(gain, 0.6, 1.5)[..., None]
bgd = bgd * (1 - zone) + res * zone
# ---- 近隣の窓明かり・街灯（夕景らしさ）
def rect_mask(x0, y0, x1, y1):
    m = np.zeros((H, W, 1), np.float32)
    m[int((y0 + DP) * sx):int((y1 + DP) * sx) + 1, int(x0 * sx):int(x1 * sx) + 1] = 1
    return m
Ylin = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(2, keepdims=True)
for (x0, y0, x1, y1, k) in [(2309, 835, 2336, 938, 0.13), (2311, 1163, 2336, 1247, 0.12),
                            (969, 830, 981, 898, 0.16), (408, 948, 452, 970, 0.06)]:
    m = rect_mask(x0, y0, x1, y1)
    mean = (Ylin * m).sum() / max(m.sum(), 1)
    glass = np.clip((mean * 1.25 - Ylin) / max(mean, 1e-4) * 2.5, 0, 1) * m
    glass = np.asarray(Image.fromarray((glass[..., 0] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6 * sx + 0.3))).astype(np.float32)[..., None] / 255
    vg = np.clip(1.0 - (yy - y0 * sx / H) * 0.0, 0, 1)
    k *= arg('--glow', 1.0)
    bgd = bgd * (1 - glass) + np.maximum(bgd, glass * k * np.array([1.0, 0.70, 0.42])) * glass
# 街灯（LED）: 灯具下面の発光と路面の光だまり
lampm = rect_mask(636, 668, 735, 712) * (1 - skym)
bgd = bgd + lampm * np.array([2.4, 2.2, 1.9]) * arg('--glow', 1.0)
gy, gx = np.mgrid[0:H, 0:W]
pool = np.exp(-(((gx - 560 * sx) / (380 * sx)) ** 2 + ((gy - (1235 + DP) * sx) / (110 * sx)) ** 2))[..., None]
pool *= (gy[..., None] > (1080 + DP) * sx)
bgd = bgd * (1 + 1.1 * arg('--glow', 1.0) * pool * np.array([1.0, 0.97, 0.92]) * (1 - skym))
# ---- 背景の演出（建物を主役にする）: 奥行きに応じたぼかし＋かすみ＋彩度ダウン。--bgfx blur|cg
BGFX = sys.argv[sys.argv.index('--bgfx') + 1] if '--bgfx' in sys.argv else 'none'
if BGFX != 'none':
    lumw = np.array([0.2126, 0.7152, 0.0722], np.float32)
    src = bgd.astype(np.float32)
    if BGFX == 'cg':
        # CG風: エッジを残してテクスチャ（汚れ・葉・細かい凹凸）を平らにする
        import cv2
        mref = float(np.percentile(src, 99.5))
        g8 = (np.clip(src / mref, 0, 1) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8)
        f8 = cv2.edgePreservingFilter(g8[..., ::-1].copy(), flags=cv2.RECURS_FILTER, sigma_s=arg('--ss', 50), sigma_r=arg('--sr', 0.35))[..., ::-1]
        f8 = cv2.edgePreservingFilter(f8.copy(), flags=cv2.RECURS_FILTER, sigma_s=arg('--ss', 50) * 0.5, sigma_r=arg('--sr', 0.35))
        flat = (f8.astype(np.float32) / 255) ** 2.2 * mref
        # 近景の路面は質感を残し、遠景・隣家ほど平らに
        kf = np.clip(ndimage.gaussian_filter(np.clip((np.where(okg, tt * np.linalg.norm(d, axis=-1), 1e9) - 3.5) / 9.0, 0, 1), 8 * sx), 0, 1)[..., None] * 0.85 + 0.15
        src = np.where(src > mref, src, src * (1 - kf) + flat * kf)
    # 背景だけでぼかす（建物の下の写真は混ぜない＝正規化畳み込み）
    wbg = np.clip(1.0 - a[..., 0] * 1.5, 0, 1).astype(np.float32)
    dist = np.where(okg, tt * np.linalg.norm(d, axis=-1), 1e9)
    D0, D1 = arg('--d0', 4.5), arg('--d1', 14.0)
    kd = np.clip((dist - D0) / (D1 - D0), 0, 1).astype(np.float32)
    kd = ndimage.gaussian_filter(kd, 8 * sx)
    SMAX = arg('--blur', 10.0) * sx
    levels = [0.0, 0.25, 0.5, 0.75, 1.0]
    num = src * wbg[..., None]
    outs = []
    for lv in levels:
        s_ = lv * SMAX
        if s_ < 0.3:
            outs.append(src); continue
        nb = np.stack([ndimage.gaussian_filter(num[..., c], s_) for c in range(3)], -1)
        wb = ndimage.gaussian_filter(wbg, s_)[..., None]
        outs.append(np.where(wb > 1e-3, nb / np.maximum(wb, 1e-3), src))
    outs = np.stack(outs, 0)
    kk = kd * (len(levels) - 1)
    i0 = np.clip(np.floor(kk).astype(int), 0, len(levels) - 2)
    fr = (kk - i0)[..., None]
    ii, jj = np.mgrid[0:H, 0:W]
    res = outs[i0, ii, jj] * (1 - fr) + outs[i0 + 1, ii, jj] * fr
    del outs
    # 彩度を落とし、明るいかすみをかける（遠いほど強く）
    Yb = (res * lumw).sum(-1, keepdims=True)
    DES = arg('--desat', 0.35); HZ = arg('--haze', 0.18)
    nsky = 1 - skym                                       # 空（CGのグラデーション）はそのまま
    res = Yb + (res - Yb) * (1 - DES * (0.5 + 0.5 * kd[..., None]) * nsky)
    hzc = np.array([0.315, 0.33, 0.35], np.float32) * arg('--hzk', 1.0)
    hk = HZ * (0.35 + 0.65 * kd[..., None]) * nsky
    bgd = res * (1 - hk) + hzc * hk
# ---- 合成（Alpha Over: Combined + (1-α)·背景·ShadowCatcher）
SCe = np.where(SCt < 1, 1 - 0.55 * (1 - SCt), 1 + arg('--pool', 1.0) * (SCt - 1))          # 建物による空の遮蔽で路面が暗くなる効果は控えめに
comp = rgb + (1 - a) * bgd * SCe
comp *= EXP

# ---- ブルーム（灯具・窓まわりのにじみ）
br = np.clip(comp - 1.3, 0, None)
bl = np.zeros_like(comp)
for s, w in ((3, 0.25), (10, 0.18), (28, 0.10)):
    bl += np.stack([ndimage.gaussian_filter(br[..., c], s * sx * 2) for c in range(3)], 2) * w
comp = comp + bl

# ---- トーンマップ（肩を丸めるフィルミック風）→ sRGB
def tone(x):
    x = np.maximum(x, 0)
    a_, b_, c_, d_, e_ = 2.51, 0.03, 2.43, 0.59, 0.14          # ACES近似
    return np.clip((x * (a_ * x + b_)) / (x * (c_ * x + d_) + e_), 0, 1)
out = to_srgb(tone(comp * 0.8))
# ビネット
yy2, xx2 = np.mgrid[0:H, 0:W]
r2 = ((xx2 - W / 2) / (W / 2)) ** 2 + ((yy2 - H / 2) / (H / 2)) ** 2
out = out * (1 - 0.16 * np.clip(r2 - 0.25, 0, 1.5)[..., None])
# 粒子
rng = np.random.default_rng(3)
out = out + rng.normal(0, 0.006, out.shape[:2])[..., None]
im = Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))
im = im.filter(ImageFilter.UnsharpMask(radius=1.0, percent=30, threshold=2))
im.save(sys.argv[2], quality=94); print('saved', sys.argv[2], im.size)
