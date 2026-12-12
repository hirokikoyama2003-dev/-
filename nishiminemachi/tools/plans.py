"""間取り図（自前の作図）。

販売図面の画像は使わず、壁・窓・建具・設備の位置をトレースした座標から SVG を描く。
座標は各階の元図（assets/src/plan-*.jpg）のピクセル。scale で 2階図の縮尺にそろえる。
rotate=True でスマホ向けに 90° 回して縦長にする（文字は回さない）。
"""
import math
from html import escape

FLOORS = {
    "2f": {
        "label": "2階", "scale": 1.0, "size": (1260, 490), "origin": (70, 8), "north": (1200, 430),
        "walls": [(77, 14, 1253, 28), (77, 14, 92, 389), (77, 374, 112, 389), (97, 374, 112, 481),
                  (97, 466, 744, 481), (729, 255, 744, 481), (729, 255, 1253, 268), (1239, 14, 1253, 268)],
        "windows": [(183, 14, 239, 28), (250, 14, 306, 28), (474, 14, 530, 28),
                    (77, 106, 92, 152), (77, 253, 92, 360),
                    (190, 466, 235, 481), (250, 466, 295, 481), (310, 466, 355, 481), (474, 466, 520, 481), (673, 466, 718, 481),
                    (729, 271, 744, 433), (946, 255, 1097, 268), (1239, 117, 1253, 173)],
        "parts": [(452, 28, 461, 118), (730, 28, 740, 118), (740, 110, 813, 118),
                  (870, 28, 880, 122), (870, 187, 880, 255), (880, 110, 945, 120),
                  (790, 200, 800, 255), (330, 165, 338, 240)],
        "thin": [(547, 110, 730, 117), (938, 28, 945, 110), (739, 192, 870, 200)],
        "rooms": [
            ("live", [(92, 28), (452, 28), (452, 118), (870, 118), (870, 192), (739, 192), (739, 255), (729, 255),
                      (729, 466), (112, 466), (112, 389), (92, 389)]),
            ("stair", [(461, 28), (730, 28), (730, 110), (461, 110)]),
            ("wet", [(740, 28), (870, 28), (870, 110), (740, 110)]),
            ("store", [(880, 28), (938, 28), (938, 110), (880, 110)]),
            ("bed", [(945, 28), (1239, 28), (1239, 255), (880, 255), (880, 120), (945, 120)]),
            ("store", [(739, 200), (790, 200), (790, 255), (739, 255)]),
            ("store", [(800, 200), (870, 200), (870, 255), (800, 255)]),
            ("out", [(744, 268), (1175, 268), (1175, 347), (843, 347), (843, 481), (744, 481)]),
        ],
        "bands": [[(1175, 268), (1175, 347), (843, 347), (843, 481), (744, 481), (744, 466), (828, 466),
                   (828, 332), (1160, 332), (1160, 268)]],
        "doors": [((865, 113), 52, 180, 90), ((880, 122), 62, 90, 0)],
        "fix": [
            ("box", (92, 28, 325, 67)), ("dash", (340, 35, 398, 93)), ("dash", (264, 75, 320, 130)),
            ("counter", (92, 170, 330, 232)), ("counter", (92, 232, 338, 262)),
            ("hob", (115, 187, 8)), ("hob", (150, 187, 8)), ("hob", (132, 205, 8)),
            ("sink", (218, 179, 293, 222)),
            ("dash", (385, 249, 448, 370)), ("poly", [(385, 249), (416, 370), (448, 249)]),
            ("dash", (106, 237, 455, 466)),
            ("toilet", (752, 50, 812, 94, "r")), ("box", (832, 30, 858, 42)),
        ],
        "stairs": {"lines": [(x, 28, x, 110) for x in range(550, 711, 20)] + [(461, 57, 547, 110), (502, 28, 547, 110)],
                   "arrow": [(505, 70), (712, 70)]},
        "labels": [
            ([("LDK", "xl"), ("約20.3帖", "l"), ("床暖房", "s")], 595, 350),
            ("キッチン", 200, 122, "m"), ("カウンター", 215, 252, "xs", "v"), ("冷蔵庫", 369, 69, "xs"), ("床下収納", 292, 108, "xs"),
            ("はしご", 416, 390, "xs"), ("ロフト（上部）", 280, 440, "s", "v"),
            ([("洋室", "l"), ("約6.0帖", "m")], 1062, 168),
            ("トイレ", 843, 76, "s"), ("収納", 909, 74, "s"), ("棚", 764, 232, "xs"), ("物入", 835, 232, "xs"),
            ("バルコニー", 1000, 305, "m", "v"),
        ],
    },
    "1f": {
        "label": "1階", "scale": 1.852, "size": (650, 290), "origin": (36, 4), "north": (630, 250),
        "walls": [(41, 9, 676, 17), (41, 9, 49, 208), (41, 200, 60, 208), (52, 200, 60, 254), (52, 247, 411, 254),
                  (403, 103, 411, 254), (403, 135, 676, 143), (669, 9, 676, 143), (404, 17, 410, 64)],
        "windows": [(199, 9, 238, 17), (253, 9, 272, 17), (366, 9, 425, 17), (431, 9, 459, 17),
                    (41, 38, 49, 80), (65, 247, 89, 254), (131, 247, 212, 254), (300, 247, 377, 254),
                    (669, 62, 676, 91), (544, 135, 620, 143)],
        "gaps": [(413, 135, 461, 143)],
        "parts": [(130, 17, 136, 62), (49, 98, 248, 103), (243, 17, 248, 67), (278, 58, 337, 62),
                  (322, 17, 326, 58), (337, 17, 340, 62), (340, 60, 404, 64),
                  (49, 103, 252, 108), (288, 103, 404, 108),
                  (52, 200, 92, 205), (88, 200, 92, 248),
                  (470, 17, 475, 22), (470, 56, 475, 62), (490, 62, 497, 135), (497, 94, 531, 98)],
        "thin": [(88, 108, 92, 200), (528, 98, 531, 135)],
        "rooms": [
            ("wet", [(49, 17), (130, 17), (130, 98), (49, 98)]),
            ("wet", [(136, 17), (243, 17), (243, 98), (136, 98)]),
            ("wet", [(248, 17), (322, 17), (322, 58), (248, 58)]),
            ("store", [(326, 17), (337, 17), (337, 58), (326, 58)]),
            ("stair", [(340, 17), (404, 17), (404, 60), (340, 60)]),
            ("hall", [(248, 62), (404, 62), (404, 64), (410, 64), (410, 17), (472, 17), (474, 81), (408, 105),
                      (404, 103), (248, 103)]),
            ("out", [(408, 107), (474, 84), (475, 135), (411, 135)]),
            ("bed", [(92, 108), (403, 108), (403, 247), (92, 247)]),
            ("store", [(49, 108), (88, 108), (88, 200), (49, 200)]),
            ("bed", [(475, 17), (669, 17), (669, 135), (531, 135), (531, 94), (497, 94), (497, 62), (475, 62)]),
            ("store", [(497, 98), (528, 98), (528, 135), (497, 135)]),
            ("store", [(475, 63), (490, 63), (490, 135), (475, 135)]),
        ],
        "bands": [[(408, 104), (473, 80), (474, 85), (409, 109)]],
        "doors": [((131, 97), 33, 270, 180), ((243, 100), 33, 270, 180), ((278, 62), 28, 180, 90),
                  ((288, 105), 36, 180, 90), ((473, 22), 34, 90, 0), ((415, 139), 45, 0, 90)],
        "fix": [
            ("tub", (52, 21, 85, 93)), ("dash", (141, 20, 172, 48)), ("dash", (141, 70, 172, 98)),
            ("sink", (197, 19, 238, 43)), ("toilet", (279, 25, 313, 52, "l")),
            ("line", (49, 157, 79, 157)),
            ("outline", [(411, 143), (480, 143), (480, 290), (412, 290), (412, 213), (480, 213)]),
            ("line", (412, 250, 462, 232)), ("line", (432, 290, 462, 232)), ("line", (462, 213, 462, 290)),
            ("outline", [(290, 255), (378, 255), (378, 277), (290, 277), (290, 255)]),
        ],
        "stairs": {"lines": [(x, 17, x, 60) for x in (352, 364, 376, 388)],
                   "arrow": [(398, 39), (348, 39)]},
        "labels": [
            ([("洋室", "l"), ("約12.3帖", "m")], 245, 186),
            ("浴室", 108, 60, "s"), ("洗面室", 200, 66, "s"), ("洗濯機", 156, 34, "xs"),
            ("トイレ", 262, 40, "xs"), ("廊下", 330, 84, "s"),
            ("玄関", 444, 124, "s"), ("ポーチ", 446, 184, "s"),
            ([("洋室", "l"), ("約5.6帖", "m")], 585, 72),
            ("収納", 68, 140, "xs"), ("収納", 513, 118, "xs"),
        ],
    },
    "loft": {
        "label": "ロフト", "scale": 1.0, "size": (660, 300), "origin": (92, 40),
        "walls": [(99, 84, 463, 97), (99, 84, 113, 334), (99, 322, 739, 334), (449, 46, 739, 58),
                  (449, 46, 463, 322), (726, 46, 739, 334)],
        "windows": [(530, 322, 585, 334), (600, 322, 660, 334)],
        "parts": [], "thin": [],
        "rooms": [("live", [(113, 97), (449, 97), (449, 322), (113, 322)]),
                  ("void", [(463, 58), (726, 58), (726, 322), (463, 322)])],
        "bands": [], "doors": [],
        "fix": [("dash", (386, 115, 449, 235)), ("poly", [(386, 115), (417, 235), (449, 115)]),
                ("box", (202, 271, 217, 286))],
        "stairs": None,
        "labels": [([("ロフト", "l"), ("約6.0帖", "m")], 270, 214), ("はしご", 417, 255, "xs")],
    },
}

FILL = {"live": "var(--fp-live)", "bed": "var(--fp-bed)", "wet": "var(--fp-wet)", "store": "var(--fp-store)",
        "stair": "#fff", "hall": "var(--fp-hall)", "out": "#fff", "void": "var(--fp-void)"}
SIZE = {"xl": 34, "l": 25, "m": 20, "s": 17, "xs": 13.5}


def _arc_points(c, r, a0, a1, n=14):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
    return pts


def render(key, rotate=False, text_scale=1.0, north=True, cls="fp"):
    f = FLOORS[key]
    s = f["scale"]
    ox, oy = f["origin"]
    W, H = f["size"]
    W2, H2 = W * s, H * s

    def T(p):
        x, y = (p[0] - ox) * s, (p[1] - oy) * s
        return (H2 - y, x) if rotate else (x, y)

    def pts(seq):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in map(T, seq))

    def rect(r):
        x0, y0, x1, y1 = r[:4]
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    out = []
    vb = (H2, W2) if rotate else (W2, H2)
    out.append(f'<svg class="{cls}" viewBox="0 0 {vb[0]:.0f} {vb[1]:.0f}" role="img" '
               f'aria-label="間取り図（{f["label"]}）" xmlns="http://www.w3.org/2000/svg">')
    for kind, poly in f["rooms"]:
        out.append(f'<polygon points="{pts(poly)}" fill="{FILL[kind]}"/>')
    for fx in f["fix"]:
        k, v = fx
        if k == "box":
            out.append(f'<polygon points="{pts(rect(v))}" class="fx-box"/>')
        elif k == "counter":
            out.append(f'<polygon points="{pts(rect(v))}" class="fx-c"/>')
        elif k == "dash":
            out.append(f'<polygon points="{pts(rect(v))}" class="fx-d"/>')
        elif k == "poly":
            out.append(f'<polyline points="{pts(v)}" class="fx-d" fill="none"/>')
        elif k == "outline":
            out.append(f'<polyline points="{pts(v)}" class="fx-o" fill="none"/>')
        elif k == "line":
            out.append(f'<polyline points="{pts([v[:2], v[2:]])}" class="fx-o" fill="none"/>')
        elif k == "hob":
            cx, cy = T(v[:2])
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{v[2] * s:.1f}" class="fx-o" fill="none"/>')
        elif k == "sink":
            out.append(f'<polygon points="{pts(rect(v))}" class="fx-c"/>')
            x0, y0, x1, y1 = v
            cx, cy = T(((x0 + x1) / 2, (y0 + y1) / 2))
            rx, ry = (x1 - x0) * 0.36 * s, (y1 - y0) * 0.32 * s
            if rotate:
                rx, ry = ry, rx
            out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" class="fx-o" fill="none"/>')
        elif k == "tub":
            x0, y0, x1, y1 = v
            a, b = T((x0, y0)), T((x1, y1))
            X0, X1, Y0, Y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
            out.append(f'<rect x="{X0:.1f}" y="{Y0:.1f}" width="{X1 - X0:.1f}" height="{Y1 - Y0:.1f}" rx="{8 * s:.1f}" class="fx-c"/>')
            i = 4 * s
            out.append(f'<rect x="{X0 + i:.1f}" y="{Y0 + i:.1f}" width="{X1 - X0 - 2 * i:.1f}" height="{Y1 - Y0 - 2 * i:.1f}" rx="{6 * s:.1f}" class="fx-o" fill="none"/>')
        elif k == "toilet":
            x0, y0, x1, y1, side = v
            tw = (x1 - x0) * 0.28
            tank = (x0, y0, x0 + tw, y1) if side == "r" else (x1 - tw, y0, x1, y1)
            out.append(f'<polygon points="{pts(rect(tank))}" class="fx-c"/>')
            bx0, bx1 = (x0 + tw, x1) if side == "r" else (x0, x1 - tw)
            cx, cy = T(((bx0 + bx1) / 2, (y0 + y1) / 2))
            rx, ry = (bx1 - bx0) / 2 * s, (y1 - y0) * 0.36 * s
            if rotate:
                rx, ry = ry, rx
            out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" class="fx-c"/>')
    if f["stairs"]:
        for l in f["stairs"]["lines"]:
            out.append(f'<polyline points="{pts([l[:2], l[2:]])}" class="fx-o" fill="none"/>')
        a, b = f["stairs"]["arrow"]
        out.append(f'<polyline points="{pts([a, b])}" class="fx-a" fill="none"/>')
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        hl = 12
        h1 = (b[0] - hl * math.cos(ang - 0.45), b[1] - hl * math.sin(ang - 0.45))
        h2 = (b[0] - hl * math.cos(ang + 0.45), b[1] - hl * math.sin(ang + 0.45))
        out.append(f'<polygon points="{pts([b, h1, h2])}" class="fx-ah"/>')
    for poly in f["bands"]:
        out.append(f'<polygon points="{pts(poly)}" class="band"/>')
    for r in f["parts"]:
        out.append(f'<polygon points="{pts(rect(r))}" class="part"/>')
    for r in f["thin"]:
        out.append(f'<polygon points="{pts(rect(r))}" class="thin"/>')
    for r in f["walls"]:
        out.append(f'<polygon points="{pts(rect(r))}" class="wall"/>')
    for r in f.get("gaps", []):
        out.append(f'<polygon points="{pts(rect(r))}" fill="#fff"/>')
    for r in f["windows"]:
        x0, y0, x1, y1 = r
        out.append(f'<polygon points="{pts(rect(r))}" class="win"/>')
        if x1 - x0 > y1 - y0:
            m = (y0 + y1) / 2
            out.append(f'<polyline points="{pts([(x0, m), (x1, m)])}" class="win-l" fill="none"/>')
        else:
            m = (x0 + x1) / 2
            out.append(f'<polyline points="{pts([(m, y0), (m, y1)])}" class="win-l" fill="none"/>')
    for hinge, r, a0, a1 in f["doors"]:
        arc = _arc_points(hinge, r, a0, a1)
        leaf = [hinge, arc[-1]]
        out.append(f'<polyline points="{pts(arc)}" class="door-a" fill="none"/>')
        out.append(f'<polyline points="{pts(leaf)}" class="door-l" fill="none"/>')
    for lab in f["labels"]:
        if isinstance(lab[0], list):           # 複数行：回しても縦に積む
            lines, x, y = lab
            X, Y = T((x, y))
            hs = [SIZE[sz] * text_scale * 1.3 for _t, sz in lines]
            top = Y - sum(hs) / 2
            for (text, size), h in zip(lines, hs):
                fs = SIZE[size] * text_scale
                out.append(f'<text x="{X:.1f}" y="{top + h / 2 + fs * 0.36:.1f}" font-size="{fs:.1f}" class="t-{size}" text-anchor="middle">{escape(text)}</text>')
                top += h
            continue
        text, x, y, size = lab[:4]
        flags = lab[4] if len(lab) > 4 else ""
        X, Y = T((x, y))
        fs = SIZE[size] * text_scale
        if rotate and "v" in flags:            # 細長い場所は縦書きに
            out.append(f'<text x="{X:.1f}" y="{Y:.1f}" font-size="{fs:.1f}" class="t-{size}" text-anchor="middle" '
                       f'writing-mode="vertical-rl" style="writing-mode:vertical-rl">{escape(text)}</text>')
        else:
            out.append(f'<text x="{X:.1f}" y="{Y + fs * 0.36:.1f}" font-size="{fs:.1f}" class="t-{size}" text-anchor="middle">{escape(text)}</text>')
    if north:
        # 方位：図の左が北
        cx, cy = T(f["north"])
        R = 18 * text_scale
        d = (0, -1) if rotate else (-1, 0)
        tip = (cx + d[0] * R, cy + d[1] * R)
        px, py = -d[1], d[0]
        base1 = (cx - d[0] * R * 0.55 + px * R * 0.5, cy - d[1] * R * 0.55 + py * R * 0.5)
        base2 = (cx - d[0] * R * 0.55 - px * R * 0.5, cy - d[1] * R * 0.55 - py * R * 0.5)
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R + 4 * text_scale:.1f}" class="n-c"/>')
        out.append(f'<polygon points="{tip[0]:.1f},{tip[1]:.1f} {base1[0]:.1f},{base1[1]:.1f} {cx:.1f},{cy:.1f} {base2[0]:.1f},{base2[1]:.1f}" class="n-a"/>')
        lx, ly = cx - d[0] * (R + 14 * text_scale), cy - d[1] * (R + 14 * text_scale)
        out.append(f'<text x="{tip[0] + d[0] * 13 * text_scale:.1f}" y="{tip[1] + d[1] * 13 * text_scale + 5 * text_scale:.1f}" font-size="{13 * text_scale:.1f}" class="t-n" text-anchor="middle">N</text>')
    out.append("</svg>")
    return "".join(out)


STYLE = """
.fp{display:block;width:100%;height:auto;--fp-live:#f1ede4;--fp-bed:#f4f3f0;--fp-wet:#e8eef1;--fp-store:#e4e1da;--fp-hall:#faf9f7;--fp-void:#f4f4f3}
.fp .wall{fill:var(--fp-wall,#1a1a1a)}
.fp .part{fill:var(--fp-wall,#1a1a1a)}
.fp .thin{fill:#fff;stroke:var(--fp-wall,#1a1a1a);stroke-width:1.4}
.fp .band{fill:#d6d6d6;stroke:#8c8c8c;stroke-width:1}
.fp .win{fill:#fff;stroke:var(--fp-wall,#1a1a1a);stroke-width:1.2}
.fp .win-l{stroke:var(--fp-wall,#1a1a1a);stroke-width:1.2}
.fp .door-a{stroke:#8c8c8c;stroke-width:1.3;stroke-dasharray:4 3}
.fp .door-l{stroke:var(--fp-wall,#1a1a1a);stroke-width:2.2}
.fp .fx-box{fill:var(--fp-store);stroke:#8c8c8c;stroke-width:1.2}
.fp .fx-c{fill:#fff;stroke:#6e6e6e;stroke-width:1.3}
.fp .fx-o{stroke:#6e6e6e;stroke-width:1.3}
.fp .fx-d{fill:none;stroke:#8c8c8c;stroke-width:1.3;stroke-dasharray:6 4}
.fp .fx-a{stroke:var(--fp-accent,#1a1a1a);stroke-width:2}
.fp .fx-ah{fill:var(--fp-accent,#1a1a1a)}
.fp text{font-family:var(--sans);fill:#1a1a1a;font-weight:500}
.fp .t-xl,.fp .t-l{font-weight:700}
.fp .t-xl{fill:var(--fp-accent,#1a1a1a);font-family:var(--num,var(--sans))}
.fp .t-xs{fill:#5e5e5e}
.fp .n-c{fill:#fff;stroke:#8c8c8c;stroke-width:1.2}
.fp .n-a{fill:#1a1a1a}
.fp .t-n{font-weight:700;font-family:var(--num,var(--sans))}
"""
