# 斜線チェック断面（提供間取り反映案）: 北側 第一種高度地区 H=5+0.6d / 道路斜線 1.25×L（後退緩和）
from PIL import Image, ImageDraw, ImageFont
import math
F = '/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf'
f = ImageFont.truetype(F, 24); fs = ImageFont.truetype(F, 20); fb = ImageFont.truetype(F, 32)
S = 70
W, H = 2100, 960
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
SW, RB = 7.07, 0.7
X0 = RB + 0.6; XF = X0 + 1.0; XC = XF + 2.73
Y0 = 0.6; Y1 = Y0 + 5.46 + 0.144; YB = Y0 + 2.73; YL = Y0 + 1.82
FT, ZS, FL2 = 3.86, 2.86, 3.30
zt = lambda y: 8.46 - 0.6 * (y - Y0)
def dashed(pts, col, w=3, dash=12):
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b); n = max(2, int(L // dash))
        for i in range(0, n, 2):
            t0, t1 = i / n, min((i + 1) / n, 1)
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)], fill=col, width=w)
def dot(p): d.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], fill=(20, 20, 20))
d.text((60, 25), '斜線チェック断面（提供間取り反映・本物件の条件） ― パースの外形はこの断面どおり', font=fb, fill=(20, 20, 20))
BODY = (214, 204, 188)
# ---- 左: 南北断面（西棟・ブリッジ、片流れ 6/10）
ox, oy = 120, 820
P = lambda y, z: (ox + y * S, oy - z * S)
d.line([P(-0.8, 0), P(SW + 1.2, 0)], fill=(40, 40, 40), width=3)
d.polygon([P(Y0, 0), P(Y1, 0), P(Y1, zt(Y1)), P(Y0, zt(Y0))], fill=BODY, outline=(40, 40, 40))
d.text((P(Y0 + 0.15, FL2 + 0.42)[0], P(0, FL2 + 0.42)[1]), '2階床 +3.30', font=fs, fill=(130, 120, 105))
dashed([P(Y0, FL2), P(Y1, FL2)], (150, 140, 125), 1, 6)
d.line([P(SW, 0), P(SW, 9.8)], fill=(20, 20, 20), width=2); d.text((P(SW, 9.8)[0] - 60, P(SW, 9.8)[1] - 30), '北側境界', font=fs, fill=(20, 20, 20))
d.line([P(0, 0), P(0, 9.8)], fill=(120, 120, 120), width=1); d.text((P(0, 9.8)[0] - 30, P(0, 9.8)[1] - 30), '南側境界', font=fs, fill=(90, 90, 90))
dashed([P(SW, 5.0), P(SW - 7.6, 5.0 + 0.6 * 7.6)], (210, 40, 40), 3)
d.text((P(SW - 1.2, 6.6)[0], P(0, 6.6)[1]), '第一種高度地区\nH=5m+0.6×d', font=f, fill=(210, 40, 40))
dashed([P(-0.8, 7.0), P(SW + 1.2, 7.0)], (60, 110, 200), 2)
d.text((P(SW + 1.25, 7.0)[0] - 330, P(0, 7.0)[1] - 30), '7m', font=fs, fill=(60, 110, 200))
for y in (Y1, Y0):
    z = zt(y); lim = 5 + 0.6 * (SW - y); dot(P(y, z))
d.text((P(Y1, zt(Y1))[0] + 12, P(0, zt(Y1))[1] + 4), f'北端 H{zt(Y1):.2f} ≦ 許容{5 + 0.6 * (SW - Y1):.2f}', font=fs, fill=(20, 20, 20))
d.text((P(Y0, zt(Y0))[0] + 14, P(0, zt(Y0))[1] + 26), f'南端 H{zt(Y0):.2f} ≦ 許容{5 + 0.6 * (SW - Y0):.2f}（余裕0.42）', font=fs, fill=(20, 20, 20))
d.text((P(0.9, 1.6)[0], P(0, 1.6)[1]), '西棟（道路側）断面', font=f, fill=(70, 60, 50))
d.text((P(-0.6, -0.6)[0], P(0, -0.6)[1]), '南', font=fs, fill=(60, 60, 60)); d.text((P(SW + 0.6, -0.6)[0], P(0, -0.6)[1]), '北', font=fs, fill=(60, 60, 60))
d.text((ox, oy + 62), '南北断面：屋根を高度斜線と平行（6/10）に、全長で0.42m下げる（d=北側境界からの水平距離）', font=fs, fill=(60, 60, 60))
d.text((ox, oy + 90), '※南側の軒は約8.5mで7mを超えるため、日影規制（第一種低層）の検討が別途必要', font=fs, fill=(60, 110, 200))
# ---- 右: 東西断面（南端 y=0.6 の位置。道路斜線・後退緩和）
ox, oy = 1120, 820
Q = lambda x, z: (ox + (x + 5.2) * S, oy - z * S)
d.line([Q(-5.2, 0), Q(8.2, 0)], fill=(40, 40, 40), width=3)
d.rectangle([Q(-4.0, 0.08)[0], Q(-4.0, 0.08)[1], Q(RB, 0)[0], Q(RB, 0)[1]], fill=(150, 150, 150))
d.text((Q(-3.1, 0.4)[0], Q(0, 0.4)[1]), '道路 4.0m＋後退0.7m', font=fs, fill=(60, 60, 60))
d.polygon([Q(X0, 0), Q(XF, 0), Q(XF, ZS), Q(XF, zt(Y0)), Q(8.2, zt(Y0)), Q(8.2, 0)], fill=BODY, outline=(40, 40, 40))
d.polygon([Q(X0, 0), Q(X0 + 0.17, 0), Q(X0 + 0.17, FT), Q(X0, FT)], fill=(196, 186, 170), outline=(40, 40, 40))
d.rectangle([Q(X0 + 0.17, FT)[0], Q(X0 + 0.17, FT)[1], Q(XF, ZS)[0], Q(XF, ZS)[1]], fill=(196, 186, 170), outline=(40, 40, 40))
d.rectangle([Q(X0 + 0.17, ZS)[0], Q(X0 + 0.17, ZS)[1], Q(XC, 0)[0], Q(XC, 0)[1]], fill=(236, 236, 236), outline=(120, 120, 120))
d.text((Q(XF - 0.3, 1.4)[0], Q(0, 1.4)[1]), '駐輪・ポーチ', font=fs, fill=(80, 80, 80))
d.text((Q(XF + 0.1, 6.2)[0], Q(0, 6.2)[1]), '2階（片流れの高い側）', font=fs, fill=(70, 60, 50))
d.line([Q(RB, 0), Q(RB, 9.8)], fill=(20, 20, 20), width=2); d.text((Q(RB, 9.8)[0] - 70, Q(RB, 9.8)[1] - 30), '道路境界', font=fs, fill=(20, 20, 20))
x_ref = -4.0 - (X0 - RB)
dashed([Q(x_ref, 0), Q(x_ref + 9.8 / 1.25, 9.8)], (210, 40, 40), 3)
d.text((Q(-4.9, 7.4)[0], Q(0, 7.4)[1]), '道路斜線 1.25×L', font=f, fill=(210, 40, 40))
d.text((Q(-4.9, 6.9)[0], Q(0, 6.9)[1]), '（前面フレームの後退0.6m分、反対側へ緩和）', font=fs, fill=(210, 40, 40))
limF = 1.25 * (XF - x_ref); lim0 = 1.25 * (X0 - x_ref)
dot(Q(XF, zt(Y0))); dot(Q(X0, FT))
d.text((Q(XF, zt(Y0))[0] + 12, Q(0, zt(Y0))[1] - 2), f'2階西面 南端 H{zt(Y0):.2f} ≦ 許容{limF:.2f}', font=fs, fill=(20, 20, 20))
d.text((Q(X0, FT)[0] + 12, Q(0, FT)[1] - 30), f'フレーム H{FT:.2f} ≦ 許容{lim0:.2f}', font=fs, fill=(20, 20, 20))
d.text((ox, oy + 62), '東西断面：道路境界からフレーム外面まで0.6m、2階西面まで1.6m', font=fs, fill=(60, 60, 60))
im.save('/tmp/claude-0/s/745558819432/mont/slant2.png'); print(im.size, round(limF, 2), round(lim0, 2))
