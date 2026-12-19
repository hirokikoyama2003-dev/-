from PIL import Image, ImageDraw, ImageFont
S = 80; M = 150
SD, SW = 19.44, 7.07
RB = 0.7
X0, X1, Y0, Y1 = RB + 0.6, 18.84, 0.6, 6.47
XW, XE, YP = 7.0, 14.0, 4.0
W = int(SD*S + 2*M + 260); H = int(SW*S + 2*M + 120)
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
F = '/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf'
f = ImageFont.truetype(F, 26); fs = ImageFont.truetype(F, 21); fb = ImageFont.truetype(F, 34)
ox = M + 200
def P(x, y): return (ox + x*S, M + 40 + (SW - y)*S)
def rect(x0, y0, x1, y1, **k): d.rectangle([P(x0, y1), P(x1, y0)], **k)
def dashed(pts, col, w=3, dash=14):
    for (a, b) in zip(pts, pts[1:]):
        import math
        L = math.dist(a, b); n = int(L // dash)
        for i in range(0, n, 2):
            t0, t1 = i/n, min((i+1)/n, 1)
            d.line([(a[0]+(b[0]-a[0])*t0, a[1]+(b[1]-a[1])*t0), (a[0]+(b[0]-a[0])*t1, a[1]+(b[1]-a[1])*t1)], fill=col, width=w)
# 道路
d.rectangle([P(-2.3, SW+0.9)[0], P(0, SW+0.9)[1], P(0, -0.9)[0], P(0, -0.9)[1]], fill=(232, 232, 232))
d.text((P(-1.95, SW-0.6)[0], P(0, SW-0.6)[1]), '道路\n幅員4.0m', font=f, fill=(90, 90, 90))
# 建物（外壁面）
outline = [(X0, Y0), (XW, Y0), (XW, YP), (XE, YP), (XE, Y0), (X1, Y0), (X1, Y1), (X0, Y1), (X0, Y0)]
d.polygon([P(*p) for p in outline], fill=(214, 204, 188), outline=(60, 60, 60))
d.line([P(*p) for p in outline], fill=(40, 40, 40), width=4)
rect(XW, Y0, XE, YP, fill=(236, 240, 228))
d.text(P(XW + 2.2, 2.6), '中庭', font=f, fill=(90, 110, 80))
rect(X0, 0.9, XW, 3.9, outline=(120, 120, 120), width=2)
dim_h0 = None
d.text(P(X0 + 1.4, 2.7), 'ガレージ', font=fs, fill=(70, 70, 70))
# 中庭を閉じる縦格子フェンスと、道路側の袖壁
d.line([P(XW, 0.15), P(XE, 0.15)], fill=(150, 110, 60), width=6)
d.line([P(XW, 0.15), P(XW, Y0)], fill=(150, 110, 60), width=6); d.line([P(XE, 0.15), P(XE, Y0)], fill=(150, 110, 60), width=6)
rect(X0, 0.02, X0 + 0.18, Y0, fill=(120, 112, 100))
d.text((P(XW + 0.3, 0)[0], P(0, 0)[1] + 16), '縦格子フェンス H2.0（中庭の南面・両端を建物まで閉じる）', font=fs, fill=(150, 110, 60))
d.text((P(0.9, 0)[0], P(0, 0)[1] + 16), '袖壁 H2.0', font=fs, fill=(80, 74, 66))
d.text(P(XW + 0.6, 3.6), '道路から中庭へは進入不可（出入りは室内から）', font=fs, fill=(170, 40, 40))
# 最外部ライン（軒・樋・けらば含む）
dashed([P(RB + 0.5, 0.5), P(18.94, 0.5), P(18.94, 6.57), P(RB + 0.5, 6.57), P(RB + 0.5, 0.5)], (210, 40, 40), 3)
# 敷地境界
d.rectangle([P(0, SW)[0], P(0, SW)[1], P(RB, 0)[0], P(RB, 0)[1]], fill=(222, 222, 222))
dashed([P(0, 0), P(0, SW)], (120, 120, 120), 2, 10)
d.line([P(RB, 0), P(SD, 0), P(SD, SW), P(RB, SW), P(RB, 0)], fill=(20, 20, 20), width=3)
d.text((P(-2.2, 0)[0], P(0, 0)[1] + 30), '破線：現況縁石ライン', font=fs, fill=(110, 110, 110))
d.text((P(RB, SW)[0] + 6, P(0, SW)[1] - 34), '道路境界線（2軒先の灰色ルーバーフェンスの道路側面に揃える）', font=fs, fill=(20, 20, 20))
# 寸法
def dim_v(x, ya, yb, txt, side=1):
    a, b = P(x, ya), P(x, yb)
    d.line([a, b], fill=(30, 30, 30), width=2)
    for p in (a, b): d.line([(p[0]-8, p[1]), (p[0]+8, p[1])], fill=(30, 30, 30), width=2)
    d.text((a[0] + 10*side - (60 if side < 0 else 0), (a[1]+b[1])/2 - 13), txt, font=fs, fill=(30, 30, 30))
def dim_h(y, xa, xb, txt):
    a, b = P(xa, y), P(xb, y)
    d.line([a, b], fill=(30, 30, 30), width=2)
    for p in (a, b): d.line([(p[0], p[1]-8), (p[0], p[1]+8)], fill=(30, 30, 30), width=2)
    d.text(((a[0]+b[0])/2 - 22, a[1] - 34), txt, font=fs, fill=(30, 30, 30))
# 南（下）: 0.6 / 0.5
dim_v(16.0, 0, Y0, '600'); dim_v(17.4, 0, 0.5, '500')
dim_v(16.0, Y1, SW, '600'); dim_v(17.4, 6.57, SW, '500')
dim_h(1.6, X1, SD, '600'); dim_h(2.6, 18.94, SD, '500')
dim_h(5.6, RB, X0, '600'); dim_h(6.2, 0, RB, '700')
dim_h(SW + 0.55, RB, SD, '18,740'); dim_v(-0.45, 0, SW, '7,070', side=-1)
d.text((ox, 30), '配置確認図（案2）  外壁面は全境界から600、軒先・樋・けらば水切りを含む最外部（赤破線）を500以上確保', font=fb, fill=(20, 20, 20))
lx = ox; ly = H - 70
d.line([(lx, ly+12), (lx+50, ly+12)], fill=(40, 40, 40), width=4); d.text((lx+60, ly), '外壁面', font=fs, fill=(30, 30, 30))
dashed([(lx+170, ly+12), (lx+230, ly+12)], (210, 40, 40), 3); d.text((lx+240, ly), '最外部（軒・樋・水切り）', font=fs, fill=(30, 30, 30))
d.line([(lx+520, ly+12), (lx+570, ly+12)], fill=(20, 20, 20), width=3); d.text((lx+580, ly), '敷地境界線', font=fs, fill=(30, 30, 30))
d.text((lx+760, ly), '敷地132.49㎡ / 建築面積79.16㎡（59.7%）/ 延床158.32㎡ / 容積対象141.22㎡（106.6%）', font=fs, fill=(30, 30, 30))
# 方位
nx, ny = W - 110, M + 60
d.polygon([(nx, ny-40), (nx-14, ny+10), (nx+14, ny+10)], fill=(30, 30, 30)); d.text((nx-9, ny+14), 'N', font=f, fill=(30, 30, 30))
im.save('/tmp/claude-0/s/745558819432/mont/siteplan.png'); print(im.size)
