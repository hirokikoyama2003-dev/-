"""販売図面用の画像素材を作る。

ランディックス「瀬田1丁目 売地」図面の体裁を再現する：
・物件名／交通／価格の帯：左上の濃紺から右下の青みがかった紺への斜めグラデーション（ミッドナイトネイビー）、
  金のグラデーション文字＋影、白枠の「Access」「販売価格」
・金色のアピール枠：メタリックな金のグラデーション、白文字（濃い光彩）と黒文字（白い光彩）
・キャッチ：太い明朝の黒文字に柔らかな影
・「未公開」：白抜き文字に金の光彩
・見出しの印：金の太い枠＋紺のひし形（中心に金のひし形）
色は参考図面から読み取った値。書体はしっぽり明朝 B1（HGP明朝E に近い太い明朝）。
寸法は build_docx.js から JSON で受け取る（DXA）。96dpi の SCALE 倍で書き出す。
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).parent
SRC, OUT = HERE / "src", HERE / "assets"
OUT.mkdir(exist_ok=True)
CACHE = Path("/tmp/claude-0/s/724704357967/scratchpad/fonts")
SCALE = 4
FEAT = ["palt"]  # かなを詰める（HGP明朝E のプロポーショナル幅に寄せる）


def F(weight, px):
    return ImageFont.truetype(str(CACHE / f"ShipporiMinchoB1-{weight}.ttf"), max(1, int(px)), layout_engine=ImageFont.Layout.RAQM)


def px(dxa):
    return round(dxa / 15 * SCALE)


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gradient(shape, stops, t):
    """t（0〜1 の配列）に沿って色を補間した RGB 配列"""
    pos = np.array([s for s, _ in stops])
    cols = np.array([hexrgb(c) for _, c in stops], dtype=float)
    out = np.zeros(shape + (3,))
    for ch in range(3):
        out[..., ch] = np.interp(t, pos, cols[:, ch])
    return out


GOLD_TEXT = [(0, "#fff4b8"), (0.28, "#ffe594"), (0.55, "#f0cf6e"), (0.8, "#c99a1c"), (1, "#e4c25f")]


# ---------------------------------------------------------------- 文字の描画
def text_mask(size, xy, text, font, anchor="ls"):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).text(xy, text, font=font, fill=255, anchor=anchor, features=FEAT)
    return m


def put(canvas, xy, text, font, fill="white", anchor="ls", shadow=None, glow=None):
    """canvas(RGBA) に効果つきで文字を置く。fill は色 or "gold"。戻り値は文字の右端 x。"""
    mask = text_mask(canvas.size, xy, text, font, anchor)
    bbox = mask.getbbox()
    if not bbox:
        return xy[0]
    if glow:  # (色, 太らせ px, ぼかし px, 濃さ)
        col, grow, blur, a = glow
        g = mask.filter(ImageFilter.MaxFilter(grow * 2 + 1)) if grow else mask
        g = g.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(min(255, v * a)))
        canvas.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", canvas.size, col).split(), g)))
    if shadow:  # (dx, dy, ぼかし, 濃さ)
        dx, dy, blur, a = shadow
        s = ImageChops.offset(mask, int(dx), int(dy)).filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * a))
        canvas.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", canvas.size, (0, 0, 0)).split(), s)))
    if fill == "gold":
        x0, y0, x1, y1 = bbox
        t = np.clip((np.arange(canvas.size[1])[:, None] - y0) / max(1, y1 - y0), 0, 1) * np.ones((1, canvas.size[0]))
        rgb = Image.fromarray(gradient(t.shape, GOLD_TEXT, t).astype("uint8"), "RGB")
    else:
        rgb = Image.new("RGB", canvas.size, fill)
    canvas.alpha_composite(Image.merge("RGBA", (*rgb.split(), mask)))
    return bbox[2]


def width(text, font):
    return font.getlength(text, features=FEAT)


def run_line(canvas, x, base, runs):
    """[(文字, font, fill, shadow, glow)] を左から順に並べる"""
    for text, font, fill, shadow, glow in runs:
        put(canvas, (x, base), text, font, fill, "ls", shadow, glow)
        x += width(text, font)
    return x


# ---------------------------------------------------------------- 帯
# 地の色（左上→右下の斜めグラデーション）。参考図面の紺〜水色とは変え、深い紺の濃淡にしている
BAND_STOPS = [(0, "#070c17"), (0.3, "#132039"), (0.6, "#2c4670"), (1, "#5f81b2")]


def band(w_dxa, h_dxa, safe_top=0, safe_right=0, stops=None, out="band.png"):
    """地のグラデーションは用紙の上端・右端まで。文字は端から safe 分だけ内側の範囲に置く。"""
    FW, FH = px(w_dxa), px(h_dxa)
    yy, xx = np.mgrid[0:FH, 0:FW]
    t = np.clip(xx / FW * 0.62 + yy / FH * 0.38, 0, 1)
    bg = gradient((FH, FW), stops or BAND_STOPS, t)
    full = Image.fromarray(bg.astype("uint8"), "RGB").convert("RGBA")
    W, H = FW - px(safe_right), FH - px(safe_top)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    sh = (H * 0.010, H * 0.014, H * 0.010, 0.75)   # 金文字の影
    wsh = (H * 0.006, H * 0.008, H * 0.006, 0.55)  # 白文字の影

    # 1段目：-Seta 1cho-me LAND-　瀬田1丁目　売地
    put(im, (W * 0.487, H * 0.335), "-Seta 1cho-me LAND-", F("ExtraBold", H * 0.155), "gold", "rs", sh)
    put(im, (W * 0.503, H * 0.345), "瀬田1丁目　売地", F("ExtraBold", H * 0.285), "gold", "ls", sh)

    # 2段目：白枠の見出し
    def label_box(x, y_top, text, size):
        f = F("Bold", size)
        tw = width(text, f)
        pad = size * 0.28
        h = size * 1.32
        d.rectangle([x, y_top, x + tw + pad * 2, y_top + h], outline="white", width=max(2, int(SCALE * 0.9)))
        put(im, (x + pad, y_top + h * 0.80), text, f, "white", "ls")
    label_box(W * 0.019, H * 0.395, "Access", H * 0.088)
    label_box(W * 0.505, H * 0.405, "販売価格", H * 0.078)

    # 3段目：交通（2駅）
    small, mid, big = F("Bold", H * 0.074), F("Bold", H * 0.148), F("ExtraBold", H * 0.205)
    name_x = W * 0.022 + width("田園都市線", small) + W * 0.012
    put(im, (W * 0.022, H * 0.665), "大井町線", small, "white", "ls", wsh)
    put(im, (W * 0.022, H * 0.752), "田園都市線", small, "white", "ls", wsh)
    run_line(im, name_x, H * 0.752, [("「二子玉川」", mid, "white", wsh, None), ("駅 徒歩 ", small, "white", wsh, None),
                                     ("11", big, "gold", sh, None), (" 分", small, "white", wsh, None)])
    put(im, (W * 0.022, H * 0.952), "大井町線", small, "white", "ls", wsh)
    run_line(im, name_x, H * 0.952, [("「上野毛」", mid, "white", wsh, None), ("駅 徒歩 ", small, "white", wsh, None),
                                     ("8", big, "gold", sh, None), (" 分", small, "white", wsh, None)])

    # 価格
    pf, uf = F("ExtraBold", H * 0.40), F("ExtraBold", H * 0.205)
    price_w = width("65，000", pf) + width("万円", uf)
    x = W * 0.745 - price_w / 2
    run_line(im, x, H * 0.925, [("65，000", pf, "gold", (H * 0.014, H * 0.02, H * 0.012, 0.8), None),
                                ("万円", uf, "gold", sh, None)])
    full.alpha_composite(im, (0, px(safe_top)))
    full.convert("RGB").save(OUT / out)


# ---------------------------------------------------------------- 金色のアピール枠
# まぶしくならないよう、中央の照りを抑えたサテン調の金（明暗差を小さく）
GOLD_H = [(0, "#b8913f"), (0.15, "#c29d4e"), (0.32, "#cfae63"), (0.5, "#dcc07c"),
          (0.68, "#cdac60"), (0.86, "#bf9a4a"), (1, "#b28a38")]


def gold_boxes(w_dxa, box_dxa, gap_dxa, rows):
    W, bh, gap = px(w_dxa), px(box_dxa), px(gap_dxa)
    H = bh * len(rows) + gap * (len(rows) - 1)
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    sh_off, bw = int(3.5 * SCALE), W - int(5 * SCALE)
    DARK = ((45, 30, 8), int(1.5 * SCALE), 2.2 * SCALE, 1.15)  # 白文字のまわりの濃い光彩（控えめ）
    LIGHT = ((246, 232, 196), SCALE, 2 * SCALE, 0.7)           # 黒文字のまわりの淡い光彩（白飛びしない程度）
    for i, (l1, l2) in enumerate(rows):
        y0 = i * (bh + gap)
        h = bh - sh_off
        # 影
        shadow = Image.new("L", im.size, 0)
        ImageDraw.Draw(shadow).rectangle([sh_off, y0 + sh_off, bw + sh_off, y0 + h + sh_off], fill=120)
        shadow = shadow.filter(ImageFilter.GaussianBlur(2 * SCALE))
        im.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", im.size, (90, 90, 90)).split(), shadow)))
        # 金の面（横グラデーション＋上端の照り）
        yy, xx = np.mgrid[0:h, 0:bw]
        face = gradient((h, bw), GOLD_H, xx / bw)
        shine = np.clip(1 - yy / (h * 0.35), 0, 1)[..., None] * 0.15
        face = face * (1 - shine) + np.array(hexrgb("#f3e3b8")) * shine
        face *= (1 - np.clip((yy - h * 0.85) / (h * 0.15), 0, 1) * 0.08)[..., None]
        im.paste(Image.fromarray(face.astype("uint8"), "RGB"), (0, y0))
        # 文字（1行目・2行目とも中央揃え）
        for runs, base, size in ((l1, 0.46, 0.34), (l2, 0.86, 0.305)):
            f = F("ExtraBold", h * size)
            total = sum(width(s, f) for s, _ in runs)
            x = bw / 2 - total / 2
            for s, color in runs:
                put(im, (x, y0 + h * base), s, f, "white" if color == "w" else (15, 12, 8), "ls",
                    None, DARK if color == "w" else LIGHT)
                x += width(s, f)
    im.convert("RGB").save(OUT / "gold_boxes.png")


# ---------------------------------------------------------------- キャッチ
def catch(w_dxa, h_dxa, text):
    W, H = px(w_dxa), px(h_dxa)
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    size = H * 0.62
    f = F("ExtraBold", size)
    while width(text, f) > W * 0.97:
        size *= 0.98
        f = F("ExtraBold", size)
    x = (W - width(text, f)) / 2
    put(im, (x, H * 0.70), text, f, (12, 12, 12), "ls", (0, size * 0.10, size * 0.06, 0.38))
    im.convert("RGB").save(OUT / "catch.png")


# ---------------------------------------------------------------- 写真・枠・ラベル
def caption(img, text, pt=8.5, right_dxa=0):
    """右下の白抜きキャプション。right_dxa は用紙の端に接する写真で文字を内側へ逃がす量。"""
    f = F("Bold", pt * SCALE * 96 / 72)
    m = 5 * SCALE
    d = ImageDraw.Draw(img)
    d.text((img.width - m - px(right_dxa), img.height - m), text, font=f, fill="white", anchor="rd", features=FEAT,
           stroke_width=int(1.5 * SCALE), stroke_fill=(20, 20, 20))


def photo(name, out, w_dxa, h_dxa, text, centering=(0.5, 0.5), pt=8.5, right_dxa=0):
    im = Image.open(SRC / name).convert("RGB")
    im = ImageOps.fit(im, (px(w_dxa), px(h_dxa)), Image.LANCZOS, centering=centering)
    caption(im, text, pt, right_dxa)
    im.save(OUT / out, quality=92)


def stacked(name, out, w_dxa, h_dxa, panels, text, pt=7, gap_dxa=50):
    """上下2枚組のパース（浴室・洗面）を、縦長の枠に上下に並べる。
    panels: [(切り抜き範囲, 横方向の中心)]。間は白い細線、キャプションは下の写真の右下。"""
    src = Image.open(SRC / name).convert("RGB")
    W, H, gap = px(w_dxa), px(h_dxa), px(gap_dxa)
    ph = (H - gap) // 2
    im = Image.new("RGB", (W, H), "white")
    for i, (box, cx) in enumerate(panels):
        part = ImageOps.fit(src.crop(box), (W, ph if i == 0 else H - gap - ph), Image.LANCZOS, centering=(cx, 0.5))
        im.paste(part, (0, 0 if i == 0 else ph + gap))
    caption(im, text, pt)
    im.save(OUT / out, quality=92)


def area_map(w_dxa, h_dxa):
    """支給のエリアマップ（瀬田1丁目一帯を AREA で示す。敷地は特定しない）から地図部分だけを使う。
    上下の文字（別物件の徒歩分数・価格・面積）は載せない。OpenStreetMap の出典表記は地図内に残る。"""
    src = Image.open(SRC / "area_map.webp").convert("RGB").crop((52, 266, 1028, 1187))
    ImageOps.fit(src, (px(w_dxa), px(h_dxa)), Image.LANCZOS).save(OUT / "map.png")


def placeholder(out, w_dxa, h_dxa, title):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), (214, 218, 224))
    d = ImageDraw.Draw(im)
    for x in range(-im.height, im.width, 22 * SCALE):
        d.line([(x, im.height), (x + im.height, 0)], fill=(204, 208, 215), width=2 * SCALE)
    cx, cy = im.width / 2, im.height / 2
    d.text((cx, cy - 4 * SCALE), title, font=F("ExtraBold", 20 * SCALE), fill=(95, 105, 120), anchor="md", features=FEAT)
    f2 = F("Bold", 8.5 * SCALE)
    for i, line in enumerate(("Wordで右クリック", "→「図の変更」で差し替え")):
        d.text((cx, cy + (6 + i * 12) * SCALE), line, font=f2, fill=(95, 105, 120), anchor="mt", features=FEAT)
    im.save(OUT / out, quality=92)


def label_unpublished(hero_h_dxa):
    """「未 公 開」：白抜き＋金の光彩（参考図面の「初公開」と同じ）"""
    size = px(hero_h_dxa) * 0.118
    f = F("ExtraBold", size)
    text = "未 公 開"
    pad = int(size * 0.3)
    im = Image.new("RGBA", (int(width(text, f)) + pad * 2, int(size * 1.25) + pad * 2), (0, 0, 0, 0))
    put(im, (pad, pad + size * 1.0), text, f, (255, 255, 255), "ls", None, ((190, 152, 52), int(size * 0.06), size * 0.07, 2.4))
    im.save(OUT / "label_unpublished.png")
    return im.size


def floating_caption(out, text, pt=8.5):
    f = F("Bold", pt * SCALE * 96 / 72)
    sw = int(1.5 * SCALE)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    l, t, r, b = d0.textbbox((0, 0), text, font=f, stroke_width=sw, features=FEAT)
    im = Image.new("RGBA", (r - l + 2, b - t + 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((1 - l, 1 - t), text, font=f, fill="white", stroke_width=sw, stroke_fill=(20, 20, 20), features=FEAT)
    im.save(OUT / out)
    return im.size


def land_plan(w_dxa, h_dxa):
    """区画図：周りの白い余白を詰め、枠の縦横比に合わせて白で足す（拡大はしない）"""
    src = Image.open(SRC / "landplan.png").convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", src.size, "white"), src).convert("RGB")
    ink = ImageChops.difference(flat, Image.new("RGB", flat.size, "white")).convert("L").point(lambda v: 255 if v > 12 else 0)
    l, t, r, b = ink.getbbox()
    pad = 4
    im = flat.crop((max(l - pad, 0), max(t - pad, 0), min(r + pad, flat.width), min(b + pad, flat.height)))
    want = h_dxa / w_dxa
    if im.height / im.width > want:  # 縦長すぎ → 左右に白
        cw, ch = round(im.height / want), im.height
    else:
        cw, ch = im.width, round(im.width * want)
    canvas = Image.new("RGB", (cw, ch), "white")
    canvas.paste(im, ((cw - im.width) // 2, (ch - im.height) // 2))
    canvas.save(OUT / "p_landplan.png")


def under_construction(w_dxa, h_dxa):
    im = Image.new("RGB", (px(w_dxa), px(h_dxa)), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([SCALE, SCALE, im.width - SCALE - 1, im.height - SCALE - 1], outline=(150, 150, 150), width=SCALE)
    size = min(36, w_dxa / 15 * 0.75 / 3)  # 枠の幅に収まる大きさ
    d.text((im.width / 2, im.height / 2), "作成中", font=F("ExtraBold", size * SCALE), fill=(20, 20, 20), anchor="mm", features=FEAT)
    im.save(OUT / "floorplan_wip.png")


def heading_icon(dxa=270):
    """見出しの印：金の太い枠に紺、中心に小さな金のひし形（遠目にも目立つよう大きめ・高コントラスト）。
    大きく描いてから縮小し、縁をなめらかにする。"""
    s = px(dxa) * 2 * 8
    yy, xx = np.mgrid[0:s, 0:s]
    t = (xx + yy) / (2 * s)
    gold = Image.fromarray(gradient((s, s), [(0, "#f6e2a2"), (0.35, "#e2c172"), (0.65, "#c9a04a"), (1, "#a97f2c")], t).astype("uint8"), "RGB")
    navy = Image.fromarray(gradient((s, s), [(0, "#3a5784"), (0.5, "#1d2f4f"), (1, "#0a1220")], t).astype("uint8"), "RGB")

    def diamond(inset):
        m = Image.new("L", (s, s), 0)
        c = s / 2
        ImageDraw.Draw(m).polygon([(c, inset), (s - 1 - inset, c), (c, s - 1 - inset), (inset, c)], fill=255)
        return m

    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    im.paste(gold, (0, 0), diamond(0))
    im.paste(navy, (0, 0), diamond(s * 0.16))
    im.paste(gold, (0, 0), diamond(s * 0.38))
    im.resize((s // 8, s // 8), Image.LANCZOS).save(OUT / "icon_mark.png")


if __name__ == "__main__":
    L = json.loads(sys.argv[1])
    band(*L["band"])
    gold_boxes(L["gold"][0], L["gold"][1], L["gold"][2], [
        ([("北東側 約5.8m 公道", "w")], [("開放感ある前面道路", "k")]),
        ([("492.56m²の広大な敷地", "w")], [("静穏とゆとりを備えた、品格ある邸宅地", "k")]),
        ([("お好きなハウスメーカーで", "k")], [("唯一無二", "w"), ("の邸宅設計を", "k")]),
    ])
    catch(*L["catch"], "国分寺崖線の緑に抱かれ、二子玉川を日常に。492.56m²の悠然たる邸宅地。")
    land_plan(*L["land"])
    photo("gaikan.jpg", "p_gaikan.jpg", *L["hero"], "外観パース（参考プラン）", (0.5, 0.6))
    photo("naikan.jpg", "p_naikan.jpg", *L["naikan"], "内観パース（参考プラン）", (0.45, 0.5))
    # 元画像は上が浴室・下が洗面の2枚組（間に白線、下端に黒い帯）
    stacked("bath_vanity.jpg", "p_bath.jpg", *L["bath"], [((0, 0, 1179, 388), 0.6), ((0, 391, 1179, 786), 0.36)],
            "浴室・洗面パース（参考プラン）")
    placeholder("site_photo.jpg", *L["site"], "現地写真")
    area_map(*L["map"])
    safe_x, safe_top = L["safe"]
    photo("takashimaya.jpg", "p_takashimaya.jpg", *L["side"], "玉川高島屋S・C（約910m）", (0.5, 0.45), 6.3, safe_x)
    photo("rise.jpg", "p_rise.jpg", *L["side"], "二子玉川ライズ（約800m）", (0.5, 0.4), 6.3, safe_x)
    under_construction(*L["floor"])
    heading_icon()
    sizes = {"label": label_unpublished(L["hero"][1] - safe_top),  # 端まで伸ばした分は文字の大きさに含めない
             "site": floating_caption("cap_site.png", "現地写真")}
    print(json.dumps({k: [v[0] / SCALE, v[1] / SCALE] for k, v in sizes.items()}))
