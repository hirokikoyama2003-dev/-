"""Map 欄の地図を作る。

出力: assets/map.png
・下地は支給のエリアマップ（OpenStreetMap ベース、瀬田1丁目一帯を赤い AREA で示す）の地図部分。
  別物件の文字（徒歩分数・価格・面積）が入った上下の帯は使わない。OpenStreetMap の出典表記は図中に残る。
・左上に、国土地理院の標準地図から作った円形の拡大図（色つき）を重ね、AREA から扇形でつなぐ。
  拡大図にはピンを立てず、「瀬田1丁目」一帯を淡い橙の円で示す（敷地を特定しない）。
・扇形は AREA の札から円へつなぐ。扇形の下になる札（AREA・駅名）は下地の画素を上に戻して隠れないようにする。
使い方: python3 -I build_map.py W_DXA H_DXA
"""
import math, sys, time, urllib.request
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).parent
SRC, OUT = HERE / "src", HERE / "assets"
CACHE = Path("/tmp/claude-0/s/724704357967/scratchpad/tiles")
CACHE.mkdir(parents=True, exist_ok=True)
SCALE = 4
F_JP_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SHIPPORI = "/tmp/claude-0/s/724704357967/scratchpad/fonts/ShipporiMinchoB1-{}.ttf"

BASE_CROP = (52, 266, 1028, 1187)  # 支給画像のうち地図部分
AREA = (35.6148, 139.6326)         # 瀬田1丁目のおおよその中心（敷地そのものではない）
AREA_R_M = 240                     # 拡大図に重ねるエリア円の半径（m）
# 下地の上での位置（地図部分に対する割合）
CIRCLE = (0.225, 0.20, 0.18)       # 拡大図の中心 x, y と半径（高さに対する割合）。駅名の札がない左上に置く
LABELS = [(0.286, 0.380, 0.432, 0.425)]  # 扇形がかかる駅名の札（桜新町駅）。上に戻す
RED_ZONE = (0.15, 0.48, 0.36, 0.67)      # AREA の札と赤い範囲がある所


def font(path, pt):
    return ImageFont.truetype(path, int(pt * SCALE * 96 / 72), index=0)


def deg2px(lat, lon, z):
    n = 256 * 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def tile(z, x, y, style):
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


def render(z, lat0, lon0, lat1, lon1, style):
    """緯度経度の範囲をタイルから切り出す（北西 lat1/lon0 〜 南東 lat0/lon1）"""
    x0, y0 = deg2px(lat1, lon0, z)
    x1, y1 = deg2px(lat0, lon1, z)
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    canvas = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            canvas.paste(tile(z, tx, ty, style), ((tx - tx0) * 256, (ty - ty0) * 256))
    box = (round(x0 - tx0 * 256), round(y0 - ty0 * 256), round(x1 - tx0 * 256), round(y1 - ty0 * 256))
    return canvas.crop(box)


def soften_std(im):
    """標準地図の橙色の建物をやわらかなベージュに置き換え、線を少し淡くする"""
    a = np.asarray(im.convert("RGB")).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    k = np.clip((255 - b) / 180, 0, 1)
    is_bldg = (r > 248) & (np.abs(g - (255 - k * 120)) < 14) & (k > 0.03)
    beige = np.array([234, 228, 218.0])
    out = a.copy()
    out[is_bldg] = (255 * (1 - k[is_bldg, None]) + beige * k[is_bldg, None])
    gray = (np.abs(r - g) < 6) & (np.abs(g - b) < 6) & (r < 140)
    out[gray] = out[gray] * 0.55 + 255 * 0.45 * 0.62
    return Image.fromarray(out.clip(0, 255).astype("uint8"), "RGB")


def text_halo(d, xy, s, f, fill, halo=(255, 255, 255), w=None, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=w or max(2, SCALE * 2), stroke_fill=halo)


def main(w_dxa, h_dxa):
    W, H = round(w_dxa / 15 * SCALE), round(h_dxa / 15 * SCALE)
    base = ImageOps.fit(Image.open(SRC / "area_map.webp").convert("RGB").crop(BASE_CROP), (W, H), Image.LANCZOS)
    img = base.convert("RGBA")

    # 赤い AREA の札を探し、扇形はその札から円へつなぐ
    a = np.asarray(base).astype(int)
    red = (a[..., 0] > 200) & (a[..., 1] < 110) & (a[..., 2] < 90)
    zx0, zy0, zx1, zy1 = (round(v * s) for v, s in zip(RED_ZONE, (W, H, W, H)))
    zone = np.zeros_like(red)
    zone[zy0:zy1, zx0:zx1] = True
    ys, xs = np.nonzero(red & zone)
    # 札（上の大きな赤い四角）と範囲（下の赤い形）を、赤い行の切れ目で分ける
    rows = np.unique(ys)
    gaps = np.nonzero(np.diff(rows) > 2)[0]
    split = rows[gaps[-1] + 1] if len(gaps) else rows[len(rows) // 2]
    sel = ys >= split
    ty0, ty1 = ys[~sel].min(), ys[~sel].max()   # 札（下の三角を含む）
    tx0, tx1 = xs[~sel].min(), xs[~sel].max()
    sx, sy = (tx0 + tx1) / 2, ty0 + (ty1 - ty0) * 0.4  # 扇形の先は札の裏に隠れる位置で止める

    # 円形の拡大図（色つきの標準地図、ピンなし）
    cx, cy, R = CIRCLE[0] * W, CIRCLE[1] * H, int(CIRCLE[2] * H)
    span = 0.0105
    z_lat = span * math.cos(math.radians(AREA[0]))
    zoom = render(16, AREA[0] - z_lat / 2, AREA[1] - span / 2, AREA[0] + z_lat / 2, AREA[1] + span / 2, "std")
    zoom = soften_std(zoom).resize((2 * R, 2 * R), Image.LANCZOS).convert("RGBA")
    m_per_px = span * math.cos(math.radians(AREA[0])) * 111320 / (2 * R)
    ar = AREA_R_M / m_per_px
    area = Image.new("RGBA", zoom.size, (0, 0, 0, 0))
    ImageDraw.Draw(area).ellipse([R - ar, R - ar, R + ar, R + ar], fill=(214, 92, 52, 70), outline=(200, 80, 40, 230), width=int(1.6 * SCALE))
    zoom = Image.alpha_composite(zoom, area)
    text_halo(ImageDraw.Draw(zoom, "RGBA"), (R, R - ar - 3 * SCALE), "瀬田1丁目",
              ImageFont.truetype(SHIPPORI.format("ExtraBold"), int(7 * SCALE * 96 / 72)), (120, 40, 20), w=int(1.6 * SCALE), anchor="ms")

    # 扇形（AREA → 円）
    ang = math.atan2(sy - cy, sx - cx)
    t1, t2 = ang + math.pi / 2, ang - math.pi / 2
    tip = (tx1 - tx0) * 0.3
    wedge = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(wedge).polygon(
        [(cx + R * math.cos(t1), cy + R * math.sin(t1)), (cx + R * math.cos(t2), cy + R * math.sin(t2)),
         (sx + tip * math.cos(t2), sy + tip * math.sin(t2)), (sx + tip * math.cos(t1), sy + tip * math.sin(t1))],
        fill=(60, 55, 50, 120))
    img = Image.alpha_composite(img, wedge.filter(ImageFilter.GaussianBlur(SCALE)))

    # 扇形の下になった札を上に戻す（AREA の赤い札・赤い範囲、駅名の札）
    keep = np.zeros((H, W), bool)
    keep[zy0:zy1, zx0:zx1] = red[zy0:zy1, zx0:zx1]
    keep[ty0:ty1 + 1, tx0:tx1 + 1] = True  # AREA の札（白い文字ごと）
    for x0, y0, x1, y1 in LABELS:
        keep[round(y0 * H):round(y1 * H), round(x0 * W):round(x1 * W)] = True
    img.paste(base.convert("RGBA"), (0, 0), Image.fromarray((keep * 255).astype("uint8"), "L"))

    # 円（影→地図→枠）
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([cx - R + 6, cy - R + 8, cx + R + 6, cy + R + 8], fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5 * SCALE)))
    mask = Image.new("L", (2 * R, 2 * R), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    img.paste(zoom, (round(cx - R), round(cy - R)), mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(60, 50, 42), width=3 * SCALE)

    # 拡大図の出典（地図の出典は下地の左下に OpenStreetMap の表記がある）
    text_halo(d, (W - 6 * SCALE, H - 5 * SCALE), "拡大図：地理院タイルを加工して作成",
              font(F_JP_R, 4.6), (90, 90, 90), w=SCALE, anchor="rs")

    img.convert("RGB").save(OUT / "map.png")
    print("map", img.size)


if __name__ == "__main__":
    main(float(sys.argv[1]), float(sys.argv[2]))
