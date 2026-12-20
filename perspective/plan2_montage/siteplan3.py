from PIL import Image, ImageDraw, ImageFont
S = 80; M = 150
SD, SW = 19.44, 7.07
RB = 0.7
X0, X1, Y0, Y1 = RB + 0.6, 18.84, 0.6, 6.47
XW, XE, YP = 7.0, 14.0, 4.0
W = int(SD*S + 2*M + 260); H = int(SW*S + 2*M + 150)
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
# 建物（2階ボックス外壁面）
outline = [(X0, Y0), (XW, Y0), (XW, YP), (XE, YP), (XE, Y0), (X1, Y0), (X1, Y1), (X0, Y1), (X0, Y0)]
d.polygon([P(*p) for p in outline], fill=(214, 204, 188), outline=(60, 60, 60))
rect(XW, Y0, XE, YP, fill=(236, 240, 228))
d.text(P(XW + 2.2, 2.6), '中庭', font=f, fill=(90, 110, 80))
# 1階: 開放型ビルトインガレージ・玄関ポーチ・植栽（2階ボックスの下）
rect(X0, 0.75, 6.55, 3.975, fill=(196, 196, 196), outline=(120, 120, 120), width=2)
d.text(P(X0 + 2.4, 2.75), 'ビルトインガレージ', font=fs, fill=(50, 50, 50))
d.text(P(X0 + 2.4, 2.3), '（1階・前面開放）', font=fs, fill=(70, 70, 70))
rect(2.32, 4.05, 3.9, 6.32, fill=(226, 214, 190), outline=(140, 130, 110), width=2)
d.text(P(2.45, 5.55), '玄関', font=fs, fill=(70, 60, 50)); d.text(P(2.45, 5.15), 'ポーチ', font=fs, fill=(70, 60, 50))
rect(RB, 4.75, 2.0, SW, fill=(200, 216, 190))
d.text(P(0.78, 6.6), '植栽', font=fs, fill=(60, 90, 60))
# 2階ロッジア（上部）
dashed([P(X0, Y0), P(X0 + 2.2, Y0), P(X0 + 2.2, Y0 + 2.6), P(X0, Y0 + 2.6), P(X0, Y0)], (120, 90, 60), 3, 10)
d.text(P(X0 + 0.12, Y0 + 1.75), '2階ロッジア', font=fs, fill=(110, 80, 50)); d.text(P(X0 + 0.12, Y0 + 1.37), '（上部）', font=fs, fill=(110, 80, 50))
d.line([P(*p) for p in outline], fill=(40, 40, 40), width=4)
# 溶岩石の塀・袖壁
LAVA = (52, 50, 48)
rect(XW - 0.3, 0.35, XE + 0.05, 0.7, fill=LAVA)          # 中庭の南面 H2.1
rect(X0, 0.04, X0 + 0.25, Y0 + 0.1, fill=LAVA)          # 南側通路の入口 H2.0
rect(X0 + 0.25, Y0 + 0.1, XW - 0.3, Y0 + 0.4, fill=LAVA)  # 1階南面
rect(2.0, 4.75, 2.32, Y1, fill=LAVA)                     # 玄関の目隠し壁 H2.0
d.text((P(XW + 0.3, 0)[0], P(0, 0)[1] + 16), '溶岩石の塀 H2.1（中庭の南面を閉じる）', font=fs, fill=(60, 56, 52))
d.text((P(0.9, 0)[0], P(0, 0)[1] + 16), '袖壁 H2.0', font=fs, fill=(60, 56, 52))
d.text(P(XW + 0.6, 3.6), '道路から中庭へは進入不可（出入りは室内から）', font=fs, fill=(170, 40, 40))
# 最外部ライン（軒・樋・けらば含む）
dashed([P(RB + 0.5, 0.5), P(18.94, 0.5), P(18.94, 6.57), P(RB + 0.5, 6.57), P(RB + 0.5, 0.5)], (210, 40, 40), 3)
# 敷地境界
d.rectangle([P(0, SW)[0], P(0, SW)[1], P(RB, 0)[0], P(RB, 0)[1]], fill=(222, 222, 222))
dashed([P(0, 0), P(0, SW)], (120, 120, 120), 2, 10)
d.line([P(RB, 0), P(SD, 0), P(SD, SW), P(RB, SW), P(RB, 0)], fill=(20, 20, 20), width=3)
d.text((P(-2.3, 0)[0], P(0, 0)[1] + 58), '破線：現況の敷地境界（想定）', font=fs, fill=(110, 110, 110))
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
dim_h(4.3, RB, X0, '600'); dim_h(6.2, 0, RB, '700')
dim_h(SW + 0.55, RB, SD, '18,740'); dim_v(-0.45, 0, SW, '7,070', side=-1)
d.text((ox, 30), '配置確認図（案2・参考写真の構成）  外壁面は全境界から600、最外部（赤破線）は500以上', font=fb, fill=(20, 20, 20))
lx = ox; ly = H - 80
d.line([(lx, ly+12), (lx+50, ly+12)], fill=(40, 40, 40), width=4); d.text((lx+60, ly), '外壁面', font=fs, fill=(30, 30, 30))
dashed([(lx+170, ly+12), (lx+230, ly+12)], (210, 40, 40), 3); d.text((lx+240, ly), '最外部（軒・樋・水切り）', font=fs, fill=(30, 30, 30))
d.line([(lx+520, ly+12), (lx+570, ly+12)], fill=(20, 20, 20), width=3); d.text((lx+580, ly), '敷地境界線', font=fs, fill=(30, 30, 30))
d.text((lx+760, ly), '敷地132.49㎡ / 建築面積79.16㎡（59.7%）/ 延床 約142.7㎡ / 容積対象 約125.8㎡（約95%）', font=fs, fill=(30, 30, 30))
# 方位
nx, ny = W - 110, M + 60
d.polygon([(nx, ny-40), (nx-14, ny+10), (nx+14, ny+10)], fill=(30, 30, 30)); d.text((nx-9, ny+14), 'N', font=f, fill=(30, 30, 30))
d.text((lx, ly + 32), '※ガレージ約16.9㎡は延床の1/5以内のため容積対象から除外。ロッジアは開放性のあるバルコニーとして不算入。', font=fs, fill=(90, 90, 90))
im.save('/tmp/claude-0/s/745558819432/mont/siteplan3.png'); print(im.size)
