"""現地案内図（広域＋円形拡大）を国土地理院の淡色地図タイルから作る。

出力: assets/map.png
・背景は地理院タイル（淡色地図）をグレー寄りに整えたもの。出典表記を図中に入れる。
・駅は赤いマーカー＋駅名（日本語・英語）。
・現地を特定できないよう、敷地ではなく「瀬田1丁目」一帯の位置で示す。ピンは立てず、
  濃茶の四角ラベル→扇形→円形の拡大図（色つきの標準地図）にエリアの円を淡く重ねる。
・住所（番地）は書かない。
使い方: python3 -I build_map.py W_DXA H_DXA
"""
import io, math, sys, time, urllib.request
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageEnhance

HERE = Path(__file__).parent
OUT = HERE / "assets"
CACHE = Path("/tmp/claude-0/s/724704357967/scratchpad/tiles")
CACHE.mkdir(parents=True, exist_ok=True)
SCALE = 4
NOTO = "/usr/share/fonts/opentype/noto/"
F_JP_B = NOTO + "NotoSansCJK-Bold.ttc"
F_JP_R = NOTO + "NotoSansCJK-Regular.ttc"
F_SERIF_B = NOTO + "NotoSerifCJK-Bold.ttc"
F_SERIF_R = NOTO + "NotoSerifCJK-Regular.ttc"
SHIPPORI = "/tmp/claude-0/s/724704357967/scratchpad/fonts/ShipporiMinchoB1-{}.ttf"

AREA = (35.6148, 139.6326)  # 瀬田1丁目のおおよその中心（敷地そのものではない）
AREA_R_M = 240               # 拡大図に重ねるエリア円の半径（m）
STATIONS = [  # 名称, 英字, 緯度, 経度, ラベル位置(dx, dy の向き)
    ("二子玉川", "Futako-Tamagawa Sta.", 35.61179, 139.62680, "left"),
    ("上野毛", "Kaminoge Sta.", 35.61180, 139.63894, "right"),
    ("用賀", "Yoga Sta.", 35.62668, 139.63468, "right"),
    ("桜新町", "Sakura-shimmachi Sta.", 35.63155, 139.64480, "right"),
    ("等々力", "Todoroki Sta.", 35.60823, 139.64792, "right"),
    ("二子新地", "Futako-shinchi Sta.", 35.60720, 139.62245, "left"),
    ("高津", "Takatsu Sta.", 35.60318, 139.61696, "right"),
    ("溝の口", "Mizonokuchi Sta.", 35.59993, 139.61071, "right"),
]


def font(path, pt):
    return ImageFont.truetype(path, int(pt * SCALE * 96 / 72), index=0)


def deg2px(lat, lon, z):
    n = 256 * 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def tile(z, x, y, style="pale"):
    f = CACHE / f"{style}_{z}_{x}_{y}.png"
    if not f.exists():
        url = f"https://cyberjapandata.gsi.go.jp/xyz/{style}/{z}/{x}/{y}.png"
        for i in range(4):
            try:
                f.write_bytes(urllib.request.urlopen(url, timeout=20).read())
                break
            except Exception:
                time.sleep(2 ** i)
    return Image.open(f).convert("RGB")


def render(z, lat0, lon0, lat1, lon1, style="pale"):
    """緯度経度の範囲をタイルから切り出す（北西 lat1/lon0 〜 南東 lat0/lon1）"""
    x0, y0 = deg2px(lat1, lon0, z)
    x1, y1 = deg2px(lat0, lon1, z)
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    canvas = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            canvas.paste(tile(z, tx, ty, style), ((tx - tx0) * 256, (ty - ty0) * 256))
    box = (round(x0 - tx0 * 256), round(y0 - ty0 * 256), round(x1 - tx0 * 256), round(y1 - ty0 * 256))
    return canvas.crop(box), (x0, y0, x1, y1)


def tone(im, sat=0.25, bright=1.04):
    """参考例のような落ち着いたグレー基調にする"""
    im = ImageEnhance.Color(im).enhance(sat)
    return ImageEnhance.Brightness(im).enhance(bright)


def soften_std(im):
    """標準地図の橙色の建物をやわらかなベージュに置き換え、線を少し淡くする（参考例のような配色）"""
    a = np.asarray(im.convert("RGB")).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    k = np.clip((255 - b) / 180, 0, 1)                 # 白→橙(255,135,75) の混ざり具合
    is_bldg = (r > 248) & (np.abs(g - (255 - k * 120)) < 14) & (k > 0.03)
    beige = np.array([234, 228, 218.0])
    out = a.copy()
    out[is_bldg] = (255 * (1 - k[is_bldg, None]) + beige * k[is_bldg, None])
    gray = (np.abs(r - g) < 6) & (np.abs(g - b) < 6) & (r < 140)
    out[gray] = out[gray] * 0.55 + 255 * 0.45 * 0.62
    return Image.fromarray(out.clip(0, 255).astype("uint8"), "RGB")


def text_halo(d, xy, s, f, fill, halo=(255, 255, 255), w=None, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=w or max(2, SCALE * 2), stroke_fill=halo)


def station_marker(d, x, y):
    r = 7 * SCALE
    d.ellipse([x - r, y - r, x + r, y + r], fill=(200, 40, 45), outline="white", width=SCALE)
    d.rounded_rectangle([x - r * 0.45, y - r * 0.5, x + r * 0.45, y + r * 0.35], radius=SCALE, fill="white")
    d.ellipse([x - r * 0.22, y + r * 0.02, x + r * 0.22, y + r * 0.3], fill=(200, 40, 45))


def main(w_dxa, h_dxa):
    W, H = round(w_dxa / 15 * SCALE), round(h_dxa / 15 * SCALE)
    # 広域：二子玉川・上野毛・用賀・等々力・溝の口が入る範囲
    lon0, lon1 = 139.600, 139.664
    span_lat = (lon1 - lon0) * math.cos(math.radians(35.615)) * H / W
    lat_c = 35.6175
    lat0, lat1 = lat_c - span_lat / 2, lat_c + span_lat / 2
    BZ = 14  # 広域は情報を絞った縮尺で、参考例のようにやわらかく
    base, (bx0, by0, bx1, by1) = render(BZ, lat0, lon0, lat1, lon1)
    base = tone(base.resize((W, H), Image.LANCZOS), sat=0.15)
    base = Image.blend(base, Image.new("RGB", base.size, (250, 249, 246)), 0.35)
    img = base.convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")

    def to_xy(lat, lon):
        x, y = deg2px(lat, lon, BZ)
        return (x - bx0) / (bx1 - bx0) * W, (y - by0) / (by1 - by0) * H

    # 駅
    f_jp, f_en = font(F_JP_B, 7.5), font(F_JP_R, 5.2)
    for jp, en, la, lo, side in STATIONS:
        x, y = to_xy(la, lo)
        if not (0 < x < W and 0 < y < H):
            continue
        station_marker(d, x, y)
        gap = 10 * SCALE
        if side == "left":
            text_halo(d, (x - gap, y + 1.5 * SCALE), jp, f_jp, (35, 35, 35), anchor="rs")
            text_halo(d, (x - gap, y + 2 * SCALE), en, f_en, (70, 70, 70), anchor="rt")
        else:
            text_halo(d, (x + gap, y + 1.5 * SCALE), jp, f_jp, (35, 35, 35), anchor="ls")
            text_halo(d, (x + gap, y + 2 * SCALE), en, f_en, (70, 70, 70), anchor="lt")

    # 円形の拡大図（左上）
    R = int(min(W, H) * 0.235)
    cx, cy = int(W * 0.25), int(H * 0.30)
    span = 0.0105  # 拡大範囲（経度）。敷地が読み取れない縮尺にする
    z_lat = span * math.cos(math.radians(AREA[0]))
    zoom, _ = render(16, AREA[0] - z_lat / 2, AREA[1] - span / 2, AREA[0] + z_lat / 2, AREA[1] + span / 2, "std")
    zoom = soften_std(zoom).resize((2 * R, 2 * R), Image.LANCZOS).convert("RGBA")
    # エリアの円（ピンは立てない）
    m_per_px = span * math.cos(math.radians(AREA[0])) * 111320 / (2 * R)
    ar = AREA_R_M / m_per_px
    area = Image.new("RGBA", zoom.size, (0, 0, 0, 0))
    ad = ImageDraw.Draw(area)
    ad.ellipse([R - ar, R - ar, R + ar, R + ar], fill=(214, 92, 52, 70), outline=(200, 80, 40, 230), width=int(1.6 * SCALE))
    zoom = Image.alpha_composite(zoom, area)
    zd = ImageDraw.Draw(zoom, "RGBA")
    text_halo(zd, (R, R - ar - 3 * SCALE), "瀬田1丁目", ImageFont.truetype(SHIPPORI.format("ExtraBold"), int(7 * SCALE * 96 / 72)),
              (120, 40, 20), w=int(1.6 * SCALE), anchor="ms")

    # 扇形（現地ラベル → 円）
    sx, sy = to_xy(*AREA)
    bw, bh = 19 * SCALE, 13 * SCALE  # ラベルの半幅・半高
    box = bh
    ang = math.atan2(sy - cy, sx - cx)
    t1, t2 = ang + math.pi / 2, ang - math.pi / 2
    wedge = Image.new("RGBA", img.size, (0, 0, 0, 0))
    wd = ImageDraw.Draw(wedge)
    wd.polygon([(cx + R * math.cos(t1), cy + R * math.sin(t1)), (cx + R * math.cos(t2), cy + R * math.sin(t2)),
                (sx + box * math.cos(t1) * 0.8, sy + box * math.sin(t1) * 0.8), (sx + box * math.cos(t2) * 0.8, sy + box * math.sin(t2) * 0.8)],
               fill=(60, 55, 50, 150))
    img = Image.alpha_composite(img, wedge.filter(ImageFilter.GaussianBlur(SCALE)))
    d = ImageDraw.Draw(img, "RGBA")

    # 円（影→地図→枠）
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([cx - R + 6, cy - R + 8, cx + R + 6, cy + R + 8], fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5 * SCALE)))
    mask = Image.new("L", (2 * R, 2 * R), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    img.paste(zoom, (cx - R, cy - R), mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(60, 50, 42), width=3 * SCALE)

    # 現地ラベル（濃茶の四角）
    d.rectangle([sx - bw, sy - bh, sx + bw, sy + bh], fill=(74, 63, 52), outline=(255, 255, 255, 200), width=SCALE)
    sh = lambda w, pt: ImageFont.truetype(SHIPPORI.format(w), int(pt * SCALE * 96 / 72))
    d.text((sx, sy - 0.5 * SCALE), "瀬田1丁目", font=sh("ExtraBold", 5.8), fill="white", anchor="ms")
    d.text((sx, sy + 2 * SCALE), "LAND", font=sh("Medium", 4.8), fill=(230, 220, 205), anchor="mt")

    # 方位・出典
    nx, ny = W - 16 * SCALE, 16 * SCALE
    d.polygon([(nx, ny - 9 * SCALE), (nx - 5 * SCALE, ny + 5 * SCALE), (nx, ny + 2 * SCALE), (nx + 5 * SCALE, ny + 5 * SCALE)], fill=(60, 60, 60))
    d.text((nx, ny + 7 * SCALE), "N", font=font(F_JP_B, 5.5), fill=(60, 60, 60), anchor="mt")
    cred = "出典：国土地理院（地理院タイル）を加工して作成"
    text_halo(d, (W - 6 * SCALE, H - 5 * SCALE), cred, font(F_JP_R, 4.6), (90, 90, 90), w=SCALE, anchor="rs")

    img.convert("RGB").save(OUT / "map.png")
    print("map", img.size)


if __name__ == "__main__":
    main(float(sys.argv[1]), float(sys.argv[2]))
