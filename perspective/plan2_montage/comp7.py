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
if '--patch' in sys.argv:     # 部分再レンダー（全体サイズ・枠外は空）を矩形内だけ差し替え（縁は8pxでなじませる）
    i_ = sys.argv.index('--patch'); fp_ = OpenEXR.File(sys.argv[i_ + 1]); pu0, pv0, pu1, pv1 = [int(x) for x in sys.argv[i_ + 2:i_ + 6]]
    Cp = [v for k, v in fp_.parts[0].channels.items()][0].pixels.astype(np.float32)
    SCp = None
    for p_ in fp_.parts:
        for k, v in p_.channels.items():
            if k.endswith('Shadow Catcher') and 'Noisy' not in k: SCp = v.pixels.astype(np.float32)[..., :3]
    wp = np.zeros((H, W), np.float32); wp[pv0 + 6:pv1 - 6, pu0 + 6:pu1 - 6] = 1
    wp = ndimage.gaussian_filter(wp, 3)[..., None]
    C = C * (1 - wp) + Cp * wp; SCt = SCt * (1 - wp) + SCp * wp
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
if '--bluesky' in sys.argv:   # 青い晴天（現況写真の空の色を基準に、天頂の濃い青→地平線の淡い青）
    top = to_lin(np.array([50, 116, 204]) / 255.0); mid = to_lin(np.array([92, 164, 234]) / 255.0); low = to_lin(np.array([196, 220, 238]) / 255.0)
elif BRIGHT:   # 日没直後の明るい薄暮（参考写真の明るさ）
    top = to_lin(np.array([112, 160, 202]) / 255.0); mid = to_lin(np.array([168, 200, 222]) / 255.0); low = to_lin(np.array([222, 226, 224]) / 255.0)
else:
    top = to_lin(np.array([38, 62, 112]) / 255.0); mid = to_lin(np.array([96, 118, 160]) / 255.0); low = to_lin(np.array([196, 160, 150]) / 255.0)
g1 = np.clip(t / 0.65, 0, 1); g2 = np.clip((t - 0.65) / 0.35, 0, 1)
skycol = (top * (1 - g1) + mid * g1) * (1 - g2) + low * g2
skycol = skycol * SKYK
skyn = skycol * ratio
DAY = '--day' in sys.argv          # 晴天の昼景：写真（空も含め）はそのまま、レンダーを写真に合わせる
if DAY: skyn = lin * SKYK
# 電線は空より暗く
# ---- 地上部: 暗く・青く・コントラストを圧縮（日向/日陰の差を弱める）
Y = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(2, keepdims=True)
GAM = arg('--gam', 0.72)
Yc = 0.18 * (np.maximum(Y, 1e-5) / 0.18) ** GAM
satk = arg('--sat', 0.62)
col = Yc + (lin * (Yc / np.maximum(Y, 1e-5)) - Yc) * satk
ground = col * BGK * (np.array([1.0, 1.0, 1.0]) if DAY else np.array([0.94, 0.98, 1.04]) if BRIGHT else np.array([0.80, 0.92, 1.16]))
bgd = ground * (1 - skym) + skyn * skym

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
# ---- 道路を綺麗にする（--cleanroad）: ひび・補修跡・汚れを消し、新しいアスファルトとL型側溝に置き換える
#      明るさは写真の路面から「横断方向×縦断方向」のなだらかな分布だけを取り出して使う（光の向き・遠近の明暗は残る）
#      計画地の前面（0<y<7.07）は道路境界RBまで道路とし、L型側溝をRB沿いに移設して描く（再投影は使わない）
CLEAN = '--cleanroad' in sys.argv
if CLEAN:
    TEX = '/tmp/claude-0/s/745558819432/tex/'
    lumw3 = np.array([0.2126, 0.7152, 0.0722], np.float32)
    XLG, XL, XG0, XG1 = -4.75, -4.40, -1.25, -0.75        # 左側溝・アスファルト左端・既存L型側溝（右）
    RBc, GWc = arg('--rb', 0.7), 0.5
    YMAX, YFADE = arg('--ymax', 26.0), arg('--yfade', 6.0)
    front = okg & (gyw > 0) & (gyw < 7.07)
    dgx_u, dgx_v = np.gradient(np.where(okg, gxw, 0)); dgy_u, dgy_v = np.gradient(np.where(okg, gyw, 0))
    mpp = np.sqrt(np.maximum(dgx_u ** 2 + dgy_u ** 2, dgx_v ** 2 + dgy_v ** 2))
    mppx = np.maximum(np.hypot(dgx_u, dgx_v), 1e-5)      # 1画素あたりの x 方向の変化（縁の被覆率に使う）
    def tex_pyr(name):
        t = np.asarray(Image.open(TEX + name).convert('L')).astype(np.float32) / 255
        hp = t / np.maximum(ndimage.gaussian_filter(t, 48, mode='wrap'), 1e-3)
        hp = 1 + (hp - 1) / max(float(hp.std()), 1e-4)        # 標準偏差1に正規化
        return [hp] + [ndimage.gaussian_filter(hp, 0.6 * 2 ** k, mode='wrap') for k in range(1, 8)]
    def tex_sample(pyr, X, Y, size_m, sel, sharp=1.0):
        n = pyr[0].shape[0]
        tu = (X[sel] / size_m * n) % n; tv = (Y[sel] / size_m * n) % n
        lev = np.clip(np.log2(np.maximum(mpp[sel] * n / size_m, 1.0)) - sharp, 0, len(pyr) - 1.001)
        l0 = np.floor(lev).astype(int); fr_ = lev - l0
        out = np.zeros(sel.sum(), np.float32)
        for k in range(len(pyr) - 1):
            m0 = l0 == k
            if not m0.any(): continue
            a0 = map_coordinates(pyr[k], [tv[m0], tu[m0]], order=1, mode='grid-wrap')
            a1 = map_coordinates(pyr[k + 1], [tv[m0], tu[m0]], order=1, mode='grid-wrap')
            out[m0] = a0 * (1 - fr_[m0]) + a1 * fr_[m0]
        # 遠いほど1画素に多くの骨材が入る → 振幅を自然に下げる
        att = np.maximum(mpp[sel] * n / size_m / 2 ** sharp, 1.0) ** -arg('--attp', 0.3)
        return 1 + (out - 1) * att
    def profile(vals, keys, edges, sig):
        idx = np.clip(np.digitize(keys, edges) - 1, 0, len(edges) - 2)
        med = np.full(len(edges) - 1, np.nan, np.float32)
        for i in range(len(edges) - 1):
            m_ = idx == i
            if m_.sum() > 40: med[i] = np.median(vals[m_])
        ok_ = ~np.isnan(med)
        med = np.interp(np.arange(len(med)), np.nonzero(ok_)[0], med[ok_]).astype(np.float32)
        return ndimage.gaussian_filter1d(med, sig, mode='nearest'), (edges[:-1] + edges[1:]) / 2
    def mottle(X, Y, sel, cell, amp, seed):
        rng_ = np.random.default_rng(seed)
        g = ndimage.gaussian_filter(rng_.normal(0, 1, (160, 160)).astype(np.float32), 1.2, mode='wrap'); g /= g.std()
        return 1 + amp * map_coordinates(g, [(Y[sel] / cell) % 160, (X[sel] / cell) % 160], order=1, mode='grid-wrap')
    Yb_ = (bgd * lumw3).sum(-1)
    # -- アスファルト（前面は道路境界の手前の側溝まで）
    ALLSB = '--allsb' in sys.argv          # 隣地も同じラインで道路後退
    # 電柱（そのまま残す）の画面上のシルエット
    from PIL import ImageDraw as _ID
    _pm = Image.new('L', (W, H), 0); _dr = _ID.Draw(_pm)
    def _pp3(X, Y, Z):
        q = Rm @ (np.array([X, Y, Z]) - Cc); return ((ppx + fo * q[0] / q[2]) * sx, (ppy - fo * q[1] / q[2] + PAD) * sx), fo * sx / q[2]
    Lp, Rp_ = [], []
    for zz in np.linspace(-0.05, 13.0, 60):
        (cu, cv), k_ = _pp3(-0.26, 7.32, zz); r_ = (0.19 - 0.07 * zz / 13.0) * k_ + 2.5
        Lp.append((cu - r_, cv)); Rp_.append((cu + r_, cv))
    _dr.polygon(Lp + Rp_[::-1], fill=255)
    polem = np.asarray(_pm) > 0
    # 根元は円柱との交差で正確に（下端が丸く接地する形）：視線が地面より先に円柱（半径0.19）に当たる画素
    ox_, oy_ = Cc[0] + 0.26, Cc[1] - 7.32
    A_ = d[..., 0] ** 2 + d[..., 1] ** 2; B_ = 2 * (ox_ * d[..., 0] + oy_ * d[..., 1]); Q_ = ox_ ** 2 + oy_ ** 2 - 0.19 ** 2
    disc = B_ ** 2 - 4 * A_ * Q_
    t_in = (-B_ - np.sqrt(np.maximum(disc, 0))) / (2 * A_)
    z_in = Cc[2] + t_in * d[..., 2]
    hitc = (disc > 0) & (t_in > 0) & (z_in >= 0.0)
    low = gy >= (_pp3(-0.26, 7.32, 1.2)[0][1])            # 1.2m より下は円柱交差で決める
    polem = np.where(low, ndimage.binary_dilation(hitc, iterations=1), polem)
    # 既存南側擁壁（y -0.16〜0, 高さ0.8）の道路側端を x=0.25 → RB に切り詰め：新しい端面に旧端面の写真を写す
    SW0, SWN, SWH = 0.25, RBc, 0.80
    endm = np.zeros((H, W), bool)
    if ALLSB:
        _em = Image.new('L', (W, H), 0)
        _ID.Draw(_em).polygon([_pp3(SWN, yy, zz)[0] for yy, zz in [(-0.16, -0.05), (-0.16, SWH), (0.0, SWH), (0.0, -0.05)]], fill=255)
        endm = np.asarray(_em) > 0
        ts_ = (SWN - Cc[0]) / d[..., 0][endm]
        Ye, Ze = Cc[1] + ts_ * d[..., 1][endm], Cc[2] + ts_ * d[..., 2][endm]
        Pq = np.stack([np.full_like(Ye, SW0) - Cc[0], Ye - Cc[1], Ze - Cc[2]], -1) @ Rm.T
        su = (ppx + fo * Pq[:, 0] / Pq[:, 2]) * sx - 0.5; sv = (ppy - fo * Pq[:, 1] / Pq[:, 2] + PAD) * sx - 0.5
        bg0 = bgd.copy()
        for ch in range(3):
            bgd[..., ch][endm] = map_coordinates(bg0[..., ch], [sv, su], order=1, mode='nearest')
    keep = polem | endm
    if ALLSB:
        road = okg & (gxw > XL) & (gyw > -3.0) & (gyw < YMAX) & (gxw < RBc - GWc + 1.5 * mppx) & ~keep
    else:
        road = okg & (gxw > XL) & (gyw > -3.0) & (gyw < YMAX) & ((gxw < XG0 - 0.01) | (front & (gxw < RBc - GWc)))
    samp = okg & (gxw > XL + 0.1) & (gxw < XG0 - 0.05) & (gyw > -1.0) & (gyw < 20.0)
    colr = np.median(bgd[samp], 0); Lr = float(np.median(Yb_[samp]))
    latp, clat = profile(Yb_[samp] / Lr, gxw[samp], np.arange(XL + 0.1, XG0 - 0.05 + 0.001, 0.15), 2.5)
    lonp, clon = profile(Yb_[samp] / Lr, gyw[samp], np.arange(-1.0, 20.01, 1.0), 2.0)
    shade = np.clip(np.interp(gxw[road], clat, latp), 0.92, 1.08) * np.clip(np.interp(gyw[road], clon, lonp), 0.9, 1.1)
    asp = tex_pyr('clean_asphalt_Diffuse.jpg')
    det = 1 + (tex_sample(asp, gxw, gyw, 2.1, road) - 1) * arg('--asd', 0.075)
    det *= mottle(gxw, gyw, road, 0.35, 0.025, 11)
    tint = colr / max(colr.mean(), 1e-6); tint = 1 + (tint - 1) * arg('--rtint', 0.5)
    clean = np.zeros_like(bgd); cleanG = np.zeros_like(bgd)
    clean[road] = (Lr * arg('--roadk', 1.0) * shade * det)[:, None] * tint[None, :]
    # -- L型側溝: 写真の横断断面の明暗だけ使う（縦方向の汚れ・欠けは消す）。前面はRB沿いに移設
    con = tex_pyr('concrete_floor_01_Diffuse.jpg')
    def gutter(sel_src, sel_dst, xs0, xs1, shift, seed):
        colg = np.median(bgd[sel_src], 0); Lg = float(np.median(Yb_[sel_src]))
        gp, cg_ = profile(Yb_[sel_src] / Lg, gxw[sel_src], np.arange(xs0, xs1 + 0.001, 0.02), 0.8)
        g_full = np.clip(np.interp(np.clip(gxw[sel_dst] - shift, xs0 + 0.02, xs1 - 0.04), cg_, gp), 0.55, 1.45)
        dg = 1 + (tex_sample(con, gxw, gyw, 2.0, sel_dst) - 1) * 0.06
        dg *= mottle(gxw, gyw, sel_dst, 0.3, 0.02, seed)
        jt = np.abs(((gyw[sel_dst] + 0.37) % 2.0) - 1.0)    # 2m ごとの継ぎ目
        jw = 0.006 + mpp[sel_dst] * 0.7
        joint = 1 - 0.25 * np.clip((jt - (1.0 - jw)) / jw, 0, 1)
        tg = colg / max(colg.mean(), 1e-6); tg = 1 + (tg - 1) * 0.5
        cleanG[sel_dst] = (Lg * g_full * dg * joint)[:, None] * tg[None, :]
    gsrc = okg & (gxw >= XG0) & (gxw <= XG1) & (gyw > 0.5) & (gyw < 14.0)
    if ALLSB:
        gR_old = np.zeros_like(okg)
        gR_new = okg & (gyw > -3.0) & (gyw < YMAX) & (gxw >= RBc - GWc - 1.5 * mppx) & (gxw < RBc + 1.5 * mppx) & ~keep
    else:
        gR_old = okg & (gxw >= XG0 - 0.01) & (gxw <= XG1 + 0.01) & (gyw > -3.0) & (gyw < YMAX) & ~front
        gR_new = front & (gxw >= RBc - GWc) & (gxw < RBc)
    if gR_old.any(): gutter(gsrc, gR_old, XG0, XG1, 0.0, 21)
    gutter(gsrc, gR_new, XG0, XG1, (RBc - GWc) - XG0, 21)
    gLsrc = okg & (gxw >= XLG) & (gxw <= XL) & (gyw > 3.0) & (gyw < 14.0)
    gL = okg & (gxw >= XLG) & (gxw <= XL + 0.01) & (gyw > -3.0) & (gyw < YMAX)
    if gLsrc.sum() > 500: gutter(gLsrc, gL, XLG, XL, 0.0, 31)
    else: gL[:] = False
    gm_ = gR_old | gR_new | gL
    covg = np.where(gR_new & road, np.clip((gxw - (RBc - GWc)) / mppx + 0.5, 0, 1), np.where(gm_, 1.0, 0.0)).astype(np.float32)[..., None]
    clean = clean * (1 - covg) + cleanG * covg
    # 接地の陰：電柱の根元・切り詰めた擁壁の端
    rr_ = np.hypot(gxw + 0.26, gyw - 7.32)
    ao = 1 - 0.42 * np.exp(-(np.clip(rr_ - 0.19, 0, None) / 0.2) ** 2)
    if ALLSB:
        dyw = np.clip(gyw, -0.16, 0.0); de_ = np.hypot(np.clip(SWN - gxw, 0, None), gyw - dyw)
        ao *= 1 - 0.3 * np.exp(-(de_ / 0.14) ** 2)
    clean *= ao.astype(np.float32)[..., None]
    allm = road | gm_
    wcl = allm.astype(np.float32) * np.clip((YMAX - gyw) / YFADE, 0, 1) * np.clip((gxw - (XLG - 0.05)) / 0.15, 0, 1)
    near_ = (front | (ALLSB & (gyw < YMAX - YFADE))) & (gxw < RBc + 0.02)
    wcl = np.where(near_, np.maximum(wcl, allm.astype(np.float32)), wcl)
    wcl = np.where(keep, 0.0, wcl)
    if ALLSB: wcl = wcl * np.clip((RBc - gxw) / mppx + 0.5, 0, 1)
    wcl = ndimage.gaussian_filter(wcl, 0.35 * sx); wcl = np.where(polem, 0.0, wcl)[..., None]
    filled = np.where(allm[..., None], clean, bgd)
    if '--dbg' in sys.argv:
        sl = (slice(1330, 1380), slice(560, 680)); np.savez('/tmp/claude-0/s/745558819432/plan/dbg.npz', wcl=wcl[sl], allm=allm[sl], clean=clean[sl], bgd=bgd[sl], covg=covg[sl], gn=gR_new[sl], road=road[sl], gx=gxw[sl], mppx=mppx[sl], cg=cleanG[sl])
    bgd = bgd * (1 - wcl) + filled * wcl
# ---- セットバック部分（道路）: 写真の路面・側溝をカメラで再投影して貼る（色・質感が写真と一致する）
if not CLEAN:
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
        if DAY: kf = kf * (1 - skym)          # 昼景は写真の空をそのまま（電線のにじみを出さない）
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
SCe = np.where(SCt < 1, 1 - arg('--scs', 0.55) * (1 - SCt), 1 + arg('--pool', 1.0) * (SCt - 1))          # 建物による空の遮蔽で路面が暗くなる効果は控えめに
RCON = arg('--rcon', 1.0)
if RCON != 1.0:   # レンダー部分だけ中間調まわりのコントラストを上げる（アルファを外してから）
    au = np.maximum(a, 1e-4); cu = np.maximum(rgb / au, 0)
    rgb = np.where(a > 1e-4, 0.18 * (cu / 0.18) ** RCON * a, rgb)
comp = rgb * arg('--rk', 1.0) + (1 - a) * bgd * SCe
comp *= EXP

# ---- ブルーム（灯具・窓まわりのにじみ）
br = np.clip(comp - arg('--bth', 1.3), 0, None)
bl = np.zeros_like(comp)
for s, w in ((3, 0.25), (10, 0.18), (28, 0.10)):
    bl += np.stack([ndimage.gaussian_filter(br[..., c], s * sx * 2) for c in range(3)], 2) * w
comp = comp + bl

# ---- トーンマップ（肩を丸めるフィルミック風）→ sRGB
def tone(x):
    x = np.maximum(x, 0)
    a_, b_, c_, d_, e_ = 2.51, 0.03, 2.43, 0.59, 0.14          # ACES近似
    return np.clip((x * (a_ * x + b_)) / (x * (c_ * x + d_) + e_), 0, 1)
if DAY:   # 写真の階調はそのまま（0.8 まで線形）、それより明るいところだけ柔らかく丸める
    k0 = 0.8; xx_ = np.maximum(comp, 0)
    out = to_srgb(np.where(xx_ < k0, xx_, k0 + (1 - k0) * (1 - np.exp(-(xx_ - k0) / (1 - k0)))))
else:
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
