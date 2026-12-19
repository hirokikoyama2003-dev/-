# ================================================================ 案2: 容積最大・コの字パティオ・ビルトインガレージ
# 法規前提: 建ぺい60%(準防火地域×準耐火建築物の緩和) / 容積150% / 第一種高度地区 北側 H=5+0.6d
#           道路斜線 1.25×(道路幅4.0+後退距離×2) / 2階建て・軒高7m以下で日影対象外
# 配置: 外周 民法50cm確保 → 外形 6.07m × 18.44m、南に開く中庭を抜いて建築面積=82.4㎡(60%)
# ---- 色彩: パティオ画像（白い左官壁・オーク・黒の細い枠・淡いグレーの石）に合わせる
M['plaster'] = pbr('plaster', 'white_stucco_02', 1.8, tint=srgb(236, 232, 224), tint_mix=0.85, bump=0.35)
M['oak'] = pbr('oak', 'oak_wood_planks', 1.2, rot=(90, 0, 0), sat=0.85, bright=0.95)        # 横羽目（ガレージ扉）
M['oakv'] = pbr('oakv', 'white_oak_veneer', 0.5, sat=0.9, bright=1.0)                        # 縦目（玄関扉・軒天）
M['oakfence'] = pbr('oakfence', 'white_oak_veneer', 0.5, sat=0.9, bright=0.85)
M['deck'] = pbr('deck', 'oak_wood_planks', 1.2, sat=0.8, bright=0.85)
M['roof'] = pbr('roof', 'box_profile_metal_sheet', 2.0, tint=srgb(72, 72, 72), metal=0.55, rough_add=-0.05, bump=0.6, bump_dist=0.03)
M['stone'] = pbr('stone', 'concrete_floor_01', 2.0, sat=0.3, bright=1.25, bump=0.15)
M['fascia'] = mat('fascia', srgb(34, 34, 35), 0.4, 0.6)

# ---------------------------------------------------------------- site / ground
SD = 19.44; SW = 7.07
box('ground', -60, 80, -60, 80, -0.3, -0.02, 'grass')
box('road', -4.0, 0.0, -80, 80, -0.3, 0.0, 'asphalt')
box('gutterE', -0.35, 0.0, -80, 80, -0.3, 0.012, 'gutter')
box('gutterW', -4.0, -3.7, -80, 80, -0.3, 0.012, 'gutter')
box('site_gravel', 0, SD, 0, SW, -0.3, 0.015, 'gravel')
box('apron', 0.0, 0.5, 0.5, 4.3, -0.3, 0.03, 'stone')
box('approach', 0.0, 1.5, 4.45, 5.95, -0.3, 0.035, 'stone')
box('approach_gap', 0.0, 0.5, 4.3, 4.45, -0.3, 0.02, 'blackgravel')

# ---------------------------------------------------------------- building
X0, X1 = 0.5, 18.94          # 外形（東西）
Y0, Y1 = 0.5, 6.57           # 外形（南北）
XW, XE = 6.3, 13.7           # 中庭の東西範囲
YP = 4.5                     # 中庭の北端（北棟の南面）
YR = 2.57                    # 棟位置（北境界から4.5m）
H_N, H_R, H_S = 5.2, 7.55, 6.5   # 北軒(高度斜線5.3内) / 棟(7.7内) / 南軒
wing = [(Y0, 0.0), (Y1, 0.0), (Y1, H_N), (YR, H_R), (Y0, H_S)]
west = prism_x('Wwing', X0, XW, wing, 'plaster', 'roof')
east = prism_x('Ewing', XE, X1, wing, 'plaster', 'roof')
H_B = H_N + 0.6 * (Y1 - YP)  # 北棟: 北側の高度斜線と同じ勾配の片流れ
north = prism_x('Nbar', XW, XE, [(YP, 0.0), (Y1, 0.0), (Y1, H_N), (YP, H_B)], 'plaster', 'roof')

# 屋根の鼻先（薄い黒）
def edge(name, x0, x1, ya, za, yb, zb):
    roof_slab(name, x0, x1, ya, za, yb, zb, ov=0.06, th=0.05)
edge('Wr_s', X0, XW, Y0, H_S, YR, H_R); edge('Wr_n', X0, XW, Y1, H_N, YR, H_R)
edge('Er_s', XE, X1, Y0, H_S, YR, H_R); edge('Er_n', XE, X1, Y1, H_N, YR, H_R)
edge('Nr', XW - 0.08, XE + 0.08, Y1, H_N, YP, H_B)

# 道路斜線カット（西端）: z <= 1.25*(4.0 + a + x), a=0.5（後退距離）
def road_cut():
    return prism_y('rcut', -3, 10, [(-2.0, 1.25 * (4.0 + 0.5 + -2.0)), (8.0, 1.25 * (4.0 + 0.5 + 8.0)), (8.0, 40), (-2.0, 40)], 'roof')
for o in [west] + [ob for ob in list(sc.objects) if ob.name.startswith(('Wr_s', 'Wr_n'))]:
    cut(o, road_cut())

# ---- 西面（道路側）: ガレージ + 玄関ニッチ（深さ1.0）
cut(west, box('c', X0 - 0.05, X0 + 0.3, 0.75, 3.75, -0.1, 2.35, 'interior'))
box('gdoor', X0 + 0.25, X0 + 0.29, 0.75, 3.75, 0.0, 2.35, 'oak')
cut(west, box('c', X0 - 0.05, X0 + 1.0, 4.45, 5.95, -0.1, 2.5, 'plaster'))
box('edoor', X0 + 0.95, X0 + 0.99, 4.6, 5.5, 0.04, 2.45, 'oakv')
box('ehandle', X0 + 0.93, X0 + 0.95, 4.68, 4.70, 0.8, 1.8, 'alu')
box('eslit', X0 + 0.96, X0 + 1.0, 5.55, 5.9, 0.04, 2.45, 'glass')
box('esoffit', X0, X0 + 1.0, 4.45, 5.95, 2.48, 2.5, 'oakv')
box('elight', X0 + 0.35, X0 + 0.6, 5.05, 5.3, 2.46, 2.475, 'light')
box('estep', X0, X0 + 1.0, 4.45, 5.95, 0.0, 0.08, 'stone')
# 2F 西面: 縦スリット + 地窓的な横長窓（道路からの視線を避ける）
window(west, 'W', X0, 1.2, 1.6, 3.4, 5.6, depth=0.5)
window(west, 'W', X0, 4.0, 5.6, 3.3, 4.1, depth=0.5)
# 南面（西棟）2F
window(west, 'S', Y0, 1.6, 3.0, 3.8, 5.2, depth=0.5, mullions=1)
window(west, 'S', Y0, 4.0, 5.4, 3.8, 5.2, depth=0.5)
# 中庭側: ガレージと中庭のガラス間仕切り（ガレージビュー）、2F正方形窓
window(west, 'E', XW, 0.8, 3.7, 0.0, 2.4, depth=1.2, mullions=1, interior='interior2')
window(west, 'E', XW, 2.6, 3.6, 3.9, 4.9, depth=0.4)
# 北棟: 1F パティオギャラリー全面ガラス、2F 横連窓
window(north, 'S', YP, XW + 0.15, XE - 0.15, 0.0, 2.45, depth=1.4, mullions=3, interior='interior2')
window(north, 'S', YP, XW + 0.6, XE - 0.6, 3.9, 5.0, depth=0.5, mullions=2)
# 東棟: LDK → 中庭 大開口（引違い）、2F 正方形窓
window(east, 'W', XE, 0.75, 4.3, 0.0, 2.45, depth=1.6, mullions=1)
window(east, 'W', XE, 2.4, 3.4, 3.9, 4.9, depth=0.4)
# 東棟 南面
window(east, 'S', Y0, 14.4, 18.2, 0.0, 2.2, depth=1.4, mullions=2)
window(east, 'S', Y0, 14.3, 15.8, 3.8, 5.2, depth=0.5)
window(east, 'S', Y0, 16.8, 18.3, 3.8, 5.2, depth=0.5)
# 北面 小窓
window(west, 'N', Y1, 2.6, 3.4, 3.8, 4.5, depth=0.4)
window(east, 'N', Y1, 15.0, 16.6, 1.3, 1.9, depth=0.4)
window(north, 'N', Y1, 8.0, 9.6, 1.4, 2.0, depth=0.4)
# 縦樋（黒）
for (x, y) in ((XW - 0.04, Y0 + 0.03), (X1 - 0.04, Y0 + 0.03)):
    box('dp', x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.0, 6.4, 'alu')

# ---------------------------------------------------------------- 中庭（パティオ画像に合わせる）
box('deck', XW, XE, 2.1, YP, 0.0, 0.30, 'deck')
box('court_gravel', XW, XE, Y0, 2.1, -0.3, 0.03, 'gravel')
for i in range(4):
    box('stone', 7.2 + i * 1.5, 7.8 + i * 1.5, 1.0 + (i % 2) * 0.3, 1.45 + (i % 2) * 0.3, 0.0, 0.06, 'stone')
# 南面: オークの縦格子フェンス H2.0（光と風は通し、視線は切る）
for k in range(int((XE - XW) / 0.09)):
    x = XW + 0.02 + k * 0.09
    box('lv', x, x + 0.045, 0.12, 0.17, 0.0, 2.0, 'oakfence')
box('lvtop', XW, XE, 0.10, 0.19, 2.0, 2.04, 'fascia')
box('wall_s', 0.0, XW, 0.02, 0.15, 0.0, 0.4, 'blockwall')
box('wall_se', XE, SD, 0.02, 0.15, 0.0, 0.4, 'blockwall')
box('wall_n', 0.4, SD, 7.12, 7.27, 0.0, 0.5, 'blockwall')
box('fence_n', 0.4, SD, 7.17, 7.21, 0.5, 1.6, 'fence_al')
