# 斜線チェック断面（本物件の条件）: 北側 第一種高度地区 H=5+0.6d / 道路斜線 1.25×L（後退緩和）
from PIL import Image, ImageDraw, ImageFont
F = '/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf'
f = ImageFont.truetype(F, 24); fs = ImageFont.truetype(F, 20); fb = ImageFont.truetype(F, 32)
S = 70
W, H = 2100, 920
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
SW, RB, X0, Y0, Y1, TOP = 7.07, 0.7, 1.3, 0.6, 6.47, 6.95
ztop = lambda y: min(TOP, 4.92 + 0.6 * (SW - y))
YK = SW - (TOP - 4.92) / 0.6
def dashed(pts, col, w=3, dash=12):
    import math
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b); n = max(2, int(L // dash))
        for i in range(0, n, 2):
            t0, t1 = i / n, min((i + 1) / n, 1)
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)], fill=col, width=w)
d.text((60, 25), '斜線チェック断面（本物件の条件で作成） ― パースの外形はこの断面どおり', font=fb, fill=(20, 20, 20))
# ---- 左: 南北断面（北側 第一種高度地区）
ox, oy = 120, 800
P = lambda y, z: (ox + y * S, oy - z * S)
d.line([P(-0.8, 0), P(SW + 1.2, 0)], fill=(40, 40, 40), width=3)
prof = [(Y0, 0), (Y1, 0), (Y1, ztop(Y1)), (YK, TOP), (Y0, TOP)]
d.polygon([P(*p) for p in prof], fill=(214, 204, 188), outline=(40, 40, 40))
d.line([P(SW, 0), P(SW, 9.6)], fill=(20, 20, 20), width=2); d.text((P(SW, 9.6)[0] - 60, P(SW, 9.6)[1] - 30), '北側境界', font=fs, fill=(20, 20, 20))
d.line([P(0, 0), P(0, 9.6)], fill=(120, 120, 120), width=1); d.text((P(0, 9.6)[0] - 30, P(0, 9.6)[1] - 30), '南側境界', font=fs, fill=(90, 90, 90))
dashed([P(SW, 5.0), P(SW - 7.5, 5.0 + 0.6 * 7.5)], (210, 40, 40), 3)
d.text((P(SW - 3.0, 9.0)[0], P(0, 9.0)[1]), '第一種高度地区 H=5m+0.6×d', font=f, fill=(210, 40, 40))
dashed([P(-0.8, 7.0), P(SW + 1.2, 7.0)], (60, 110, 200), 2)
d.text((P(SW + 1.25, 7.0)[0] + 6, P(0, 7.0)[1] - 12), '軒高7m（以下で日影規制対象外）', font=fs, fill=(60, 110, 200))
for y in (Y1, YK):
    z = ztop(y); lim = 5 + 0.6 * (SW - y)
    d.ellipse([P(y, z)[0] - 5, P(y, z)[1] - 5, P(y, z)[0] + 5, P(y, z)[1] + 5], fill=(20, 20, 20))
d.text((P(Y1, ztop(Y1))[0] + 12, P(0, ztop(Y1))[1] + 4), f'H{ztop(Y1):.2f} ≦ 許容{5 + 0.6 * (SW - Y1):.2f}', font=fs, fill=(20, 20, 20))
d.text((P(YK, TOP)[0] - 210, P(0, TOP)[1] - 40), f'H{TOP:.2f} ≦ 許容{5 + 0.6 * (SW - YK):.2f}', font=fs, fill=(20, 20, 20))
d.text((P(1.2, 3.0)[0], P(0, 3.0)[1]), '西棟（道路側）', font=f, fill=(70, 60, 50))
d.text((P(-0.6, -0.6)[0], P(0, -0.6)[1]), '南', font=fs, fill=(60, 60, 60)); d.text((P(SW + 0.6, -0.6)[0], P(0, -0.6)[1]), '北', font=fs, fill=(60, 60, 60))
d.text((ox, oy + 62), '南北断面：北側の上端を高度斜線に沿って傾斜（d=北側境界からの水平距離）', font=fs, fill=(60, 60, 60))
# ---- 右: 東西断面（道路斜線・後退緩和）
ox, oy = 1120, 800
Q = lambda x, z: (ox + (x + 5.2) * S, oy - z * S)
d.line([Q(-5.2, 0), Q(8.2, 0)], fill=(40, 40, 40), width=3)
d.rectangle([Q(-4.0, 0.08)[0], Q(-4.0, 0.08)[1], Q(RB, 0)[0], Q(RB, 0)[1]], fill=(150, 150, 150))
d.text((Q(-3.1, 0.4)[0], Q(0, 0.4)[1]), '道路 4.0m＋後退0.7m', font=fs, fill=(60, 60, 60))
d.polygon([Q(X0, 0), Q(8.2, 0), Q(8.2, TOP), Q(X0, TOP)], fill=(214, 204, 188), outline=(40, 40, 40))
d.line([Q(RB, 0), Q(RB, 9.6)], fill=(20, 20, 20), width=2); d.text((Q(RB, 9.6)[0] - 70, Q(RB, 9.6)[1] - 30), '道路境界', font=fs, fill=(20, 20, 20))
x_ref = -4.0 - (X0 - RB)
dashed([Q(x_ref, 0), Q(x_ref + 9.6 / 1.25, 9.6)], (210, 40, 40), 3)
d.text((Q(-4.9, 6.2)[0], Q(0, 6.2)[1]), '道路斜線 1.25×L', font=f, fill=(210, 40, 40))
d.text((Q(-4.9, 5.7)[0], Q(0, 5.7)[1]), '（建物後退0.6m分、反対側へ緩和）', font=fs, fill=(210, 40, 40))
lim = 1.25 * (X0 - x_ref)
d.ellipse([Q(X0, TOP)[0] - 5, Q(X0, TOP)[1] - 5, Q(X0, TOP)[0] + 5, Q(X0, TOP)[1] + 5], fill=(20, 20, 20))
d.text((Q(X0, TOP)[0] + 12, Q(0, TOP)[1] + 4), f'H{TOP:.2f} ≦ 許容{lim:.2f}', font=fs, fill=(20, 20, 20))
d.text((Q(2.6, 3.0)[0], Q(0, 3.0)[1]), '西棟', font=f, fill=(70, 60, 50))
d.text((ox, oy + 62), '東西断面：道路境界（2軒先のフェンスライン）から外壁まで0.6m', font=fs, fill=(60, 60, 60))
im.save('/tmp/claude-0/s/745558819432/mont/slant.png'); print(im.size, round(YK, 2), round(lim, 2))
