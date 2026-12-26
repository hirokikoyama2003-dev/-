# 配置確認図（提供間取りに合わせた案）: 2F コの字＋前面フレーム、境界離隔、面積
from PIL import Image, ImageDraw, ImageFont
import math
S = 80; M = 150
SD, SW = 19.44, 7.07
RB = 0.7
X0 = RB + 0.6; XF = X0 + 1.0; XC = XF + 2.73
XPW = XF + 7.424; XPE = XF + 12.74; X1 = XF + 16.38 + 0.144
Y0 = 0.6; Y1 = Y0 + 5.46 + 0.144; YL = Y0 + 1.82; YB = Y0 + 2.73
W = int(SD * S + 2 * M + 260); H = int(SW * S + 2 * M + 190)
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
F = '/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf'
f = ImageFont.truetype(F, 26); fs = ImageFont.truetype(F, 21); fb = ImageFont.truetype(F, 34); ft = ImageFont.truetype(F, 18)
ox = M + 200
def P(x, y): return (ox + x * S, M + 40 + (SW - y) * S)
def rect(x0, y0, x1, y1, **k): d.rectangle([P(x0, y1), P(x1, y0)], **k)
def dashed(pts, col, w=3, dash=14):
    for (a, b) in zip(pts, pts[1:]):
        L = math.dist(a, b); n = max(2, int(L // dash))
        for i in range(0, n, 2):
            t0, t1 = i / n, min((i + 1) / n, 1)
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)], fill=col, width=w)
# 道路
d.rectangle([P(-2.3, SW + 0.9)[0], P(0, SW + 0.9)[1], P(0, -0.9)[0], P(0, -0.9)[1]], fill=(232, 232, 232))
d.text((P(-1.95, SW - 0.6)[0], P(0, SW - 0.6)[1]), '道路\n幅員4.0m', font=f, fill=(90, 90, 90))
d.rectangle([P(0, SW)[0], P(0, SW)[1], P(RB, 0)[0], P(RB, 0)[1]], fill=(222, 222, 222))
BODY = (214, 204, 188)
# 1階の室内（西棟の西端は2階下のピロティ）
rect(XC, Y0, XPW, Y1, fill=BODY)
rect(XPW, YL, XPE, Y1, fill=BODY)
rect(XPE, Y0, X1, Y1, fill=BODY)
# 2階下のピロティ: カーポート・駐輪・ポーチ
rect(XF, Y0, XC, Y1, fill=(200, 200, 200))
rect(X0, Y0, XF, Y1, fill=(222, 222, 222), outline=(120, 120, 120), width=2)          # 前面フレーム
rect(X0 + 0.17, 2.62, XF, 6.03, fill=(240, 246, 252), outline=(150, 160, 170), width=1)  # ボイド
d.line([P(X0 + 0.17, 2.62), P(XF, 6.03)], fill=(170, 180, 190), width=1); d.line([P(X0 + 0.17, 6.03), P(XF, 2.62)], fill=(170, 180, 190), width=1)
d.text((P(X0 + 0.2, 4.6)[0], P(0, 4.6)[1]), 'ボイド', font=ft, fill=(90, 100, 110))
d.text((P(X0 + 0.2, 1.8)[0], P(0, 1.8)[1]), 'フラット\nルーフ', font=ft, fill=(90, 90, 90))
d.text(P(XF + 0.5, 4.9), 'カーポート', font=fs, fill=(50, 50, 50))
d.text(P(XF + 0.5, 4.45), '（2階の下・西と北が開放）', font=ft, fill=(70, 70, 70))
d.text(P(XF + 0.25, 1.85), '駐輪', font=fs, fill=(50, 50, 50))
rect(XC - 0.93, Y0 + 0.18, XC, 2.40, fill=(226, 214, 190), outline=(140, 130, 110), width=2)
d.text(P(XC - 0.88, 1.75), 'ポーチ', font=ft, fill=(70, 60, 50))
d.line([P(XC - 0.02, 1.20), P(XC - 0.02, 2.09)], fill=(120, 70, 40), width=6)                # 玄関扉
d.text((P(XC + 0.08, 1.85)[0], P(0, 1.85)[1]), '玄関', font=ft, fill=(110, 70, 40))
d.text(P(XC + 1.0, 4.0), '浴室・洗面・ホール・WC', font=ft, fill=(90, 80, 70))
d.text(P(XPE + 0.5, 4.0), 'LDK 23.5J', font=fs, fill=(90, 80, 70))
d.text(P(XPW + 1.3, 4.4), 'LDK（2階: ホール）', font=ft, fill=(90, 80, 70))
# 中庭・バルコニー
rect(XPW, 0.05, XPE, YL, fill=(236, 240, 228))
d.text(P(XPW + 2.1, 1.45), '中庭', font=f, fill=(90, 110, 80))
d.text(P(XPW + 0.3, 0.9), '境界まで壁で閉じる（道路側から進入不可）', font=ft, fill=(170, 40, 40))
dashed([P(XPW, YL), P(XPE, YL), P(XPE, YB), P(XPW, YB), P(XPW, YL)], (120, 90, 60), 2, 9)
d.text(P(XPW + 0.15, YL + 0.3), '2階バルコニー（上部）', font=ft, fill=(110, 80, 50))
# 2階外形（コの字）
out2 = [(XF, Y0), (XPW, Y0), (XPW, YB), (XPE, YB), (XPE, Y0), (X1, Y0), (X1, Y1), (XF, Y1), (XF, Y0)]
d.line([P(*p) for p in out2], fill=(40, 40, 40), width=4)
# 壁（溶岩石・打放し）
LAVA = (52, 50, 48); CON = (150, 140, 124)
rect(XPW - 0.144, 0.05, XPW, Y0, fill=CON); rect(XPE, 0.05, XPE + 0.144, Y0, fill=CON)
rect(XPW, 0.05, XPE, 0.25, fill=LAVA)
rect(XC - 0.93, 2.40, XC, 2.60, fill=LAVA); rect(XC - 0.93, Y0, XC, Y0 + 0.18, fill=LAVA)
rect(X0, Y0, X0 + 0.17, 2.60, fill=CON); rect(X0, 6.03, XF, Y1, fill=CON)
d.text((P(XPW + 0.3, 0)[0], P(0, 0)[1] + 16), '溶岩石の塀 H2.1', font=fs, fill=(60, 56, 52))
d.text((P(0.75, 0)[0], P(0, 0)[1] + 16), '前面フレーム H3.86（間取りの出1,365→1,000）', font=fs, fill=(60, 56, 52))
# 最外部ライン（屋根端部・水切り含む）
dashed([P(X0 - 0.05, Y0 - 0.05), P(X1 + 0.05, Y0 - 0.05), P(X1 + 0.05, Y1 + 0.05), P(X0 - 0.05, Y1 + 0.05), P(X0 - 0.05, Y0 - 0.05)], (210, 40, 40), 3)
dashed([P(0, 0), P(0, SW)], (120, 120, 120), 2, 10)
d.line([P(RB, 0), P(SD, 0), P(SD, SW), P(RB, SW), P(RB, 0)], fill=(20, 20, 20), width=3)
d.text((P(-2.3, 0)[0], P(0, 0)[1] + 58), '破線：現況の敷地境界（想定）', font=fs, fill=(110, 110, 110))
d.text((P(RB, SW)[0] + 6, P(0, SW)[1] - 34), '道路境界線（2軒先の灰色ルーバーフェンスの道路側面に揃える）', font=fs, fill=(20, 20, 20))
def dim_v(x, ya, yb, txt, side=1):
    a, b = P(x, ya), P(x, yb)
    d.line([a, b], fill=(30, 30, 30), width=2)
    for p in (a, b): d.line([(p[0] - 8, p[1]), (p[0] + 8, p[1])], fill=(30, 30, 30), width=2)
    d.text((a[0] + 10 * side - (60 if side < 0 else 0), (a[1] + b[1]) / 2 - 13), txt, font=fs, fill=(30, 30, 30))
def dim_h(y, xa, xb, txt, dy=-34):
    a, b = P(xa, y), P(xb, y)
    d.line([a, b], fill=(30, 30, 30), width=2)
    for p in (a, b): d.line([(p[0], p[1] - 8), (p[0], p[1] + 8)], fill=(30, 30, 30), width=2)
    d.text(((a[0] + b[0]) / 2 - 24, a[1] + dy), txt, font=fs, fill=(30, 30, 30))
dim_v(17.0, 0, Y0, '600'); dim_v(17.0, Y1, SW, f'{(SW - Y1) * 1000:.0f}')
dim_h(1.6, X1, SD, f'{(SD - X1) * 1000:.0f}')
dim_h(6.6, RB, X0, '600'); dim_h(6.6, 0, RB, '700')
dim_h(SW + 0.55, RB, SD, '18,740'); dim_v(-0.45, 0, SW, '7,070', side=-1)
dim_h(-0.55, X0, XF, '1,000', dy=6); dim_h(-0.55, XF, X1, '16,524（2階 外壁面）', dy=6)
d.text((ox, 30), '配置確認図（提供間取り反映）  外壁面は全境界から600以上', font=fb, fill=(20, 20, 20))
# 面積（壁芯）
A_body = 16.38 * 5.46 - 5.46 * 1.82
A_frame = (XF + 0.072 - (X0 + 0.085)) * (Y1 - 0.087 - (Y0 + 0.085)) - (XF - X0 - 0.17) * (6.03 - 2.62)
A1 = (XPW - 0.072 - (XC + 0.072)) * 5.46 + 5.46 * 3.64 + 3.64 * 5.46
A2 = 7.28 * 5.46 + 5.46 * 2.73 + 3.64 * 5.46
Acp = 2.73 * 5.46
site = (SD - RB) * SW   # 132.49（前回までと同じ算定）
cov = A_body + A_frame
print('body', round(A_body, 2), 'frame', round(A_frame, 2), 'cov', round(cov, 2), round(cov / site * 100, 1), '1F', round(A1, 2), '2F', round(A2, 2), 'tot', round(A1 + A2, 2), 'cp', round(Acp, 2))
lx = ox; ly = H - 110
d.line([(lx, ly + 12), (lx + 50, ly + 12)], fill=(40, 40, 40), width=4); d.text((lx + 60, ly), '2階外壁面', font=fs, fill=(30, 30, 30))
dashed([(lx + 200, ly + 12), (lx + 260, ly + 12)], (210, 40, 40), 3); d.text((lx + 270, ly), '最外部（屋根端部・水切り）', font=fs, fill=(30, 30, 30))
d.line([(lx + 560, ly + 12), (lx + 610, ly + 12)], fill=(20, 20, 20), width=3); d.text((lx + 620, ly), '敷地境界線', font=fs, fill=(30, 30, 30))
d.text((lx + 790, ly), f'敷地 {site:.2f}㎡（後退後） / 建築面積 約{cov:.1f}㎡（{cov / site * 100:.1f}%）/ 延床 約{A1 + A2:.1f}㎡（容積 {(A1 + A2) / site * 100:.0f}%）', font=fs, fill=(30, 30, 30))
d.text((lx, ly + 34), f'※建築面積＝本体 {A_body:.1f}㎡ ＋ 前面フレームの屋根部分 約{A_frame:.1f}㎡。60%を超える分は、準防火地域内の準耐火建築物とする緩和（+10%）が前提。', font=ft, fill=(90, 90, 90))
d.text((lx, ly + 60), f'※カーポート・駐輪・ポーチ（2階下 約{Acp:.1f}㎡）は延床に含めず別記。車庫は延床の1/5まで容積対象外。面積は壁芯・概算。', font=ft, fill=(90, 90, 90))
nx, ny = W - 110, M + 60
d.polygon([(nx, ny - 40), (nx - 14, ny + 10), (nx + 14, ny + 10)], fill=(30, 30, 30)); d.text((nx - 9, ny + 14), 'N', font=f, fill=(30, 30, 30))
im.save('/tmp/claude-0/s/745558819432/mont/siteplan4.png'); print(im.size)
