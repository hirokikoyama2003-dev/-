"""西嶺町 戸建の紹介資料をつくる。

  python3 tools/build.py

出力
  brochure/nishiminemachi-shokai.pdf  詳細版：A4横 14ページの紹介資料（メール添付用）
  brochure/nishiminemachi-gaiyou.pdf  概要版：A4縦 4ページ（印刷・手渡し用）
  brochure/index.html                 スマホ向けの紹介ページ（1ファイル完結：写真・フォントを埋め込み）

  python3 tools/build.py [teaser|print|web]   # 片方だけ作るとき

写真を差し替えるときは assets/src/ の同名ファイルを置き換えて再実行する。
フォント（Zen Kaku Gothic New / Outfit）は初回に .cache/fonts/ へ自動で取得する。
間取り図は tools/plans.py、地図と路線図は tools/maps.py で作図する（販売図面の画像は使わない）。
"""
import base64
import html
import io
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SRC = ROOT / "assets" / "src"
OUT = ROOT / "brochure"
CACHE = ROOT / ".cache"
sys.path.insert(0, str(TOOLS))
import data as D  # noqa: E402

# (CSS上の名前, ウェイト, ファイル名, google/fonts 上のパス)。Outfit は可変フォント
FONTS = [
    ("ZenKaku", 300, "ZenKakuGothicNew-Light.ttf", "zenkakugothicnew/ZenKakuGothicNew-Light.ttf"),
    ("ZenKaku", 400, "ZenKakuGothicNew-Regular.ttf", "zenkakugothicnew/ZenKakuGothicNew-Regular.ttf"),
    ("ZenKaku", 500, "ZenKakuGothicNew-Medium.ttf", "zenkakugothicnew/ZenKakuGothicNew-Medium.ttf"),
    ("ZenKaku", 700, "ZenKakuGothicNew-Bold.ttf", "zenkakugothicnew/ZenKakuGothicNew-Bold.ttf"),
    ("ZenKaku", 900, "ZenKakuGothicNew-Black.ttf", "zenkakugothicnew/ZenKakuGothicNew-Black.ttf"),
    ("Outfit", "500 700", "Outfit[wght].ttf", "outfit/Outfit%5Bwght%5D.ttf"),
]
WEB_FONTS = {("ZenKaku", 400), ("ZenKaku", 700), ("ZenKaku", 900), ("Outfit", "500 700")}

# 印刷での写真の枠（print.html の実寸 mm）。この比率で切り出し、300dpi 相当に縮小する
PRINT_BOX = {
    "exterior": (82, 98), "exterior-front": (48.3, 52), "street-1": (38.7, 52),
    "ldk": (48.3, 52), "kitchen": (38.7, 52), "washroom": (48.3, 52), "bath": (38.7, 52),
    "street-4": (88.5, 52), "sakurazaka-wide": (80, 64),
}
PRINT_DPI = 300
WEB_MAX = 1400  # Web は切り出さずに全体を持つ（拡大表示で写真全体を見せる）。長辺の上限 px


def fonts():
    d = CACHE / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for fam, w, name, gh in FONTS:
        p = d / name
        if not p.exists():
            url = "https://raw.githubusercontent.com/google/fonts/main/ofl/" + gh
            print("download", url)
            p.write_bytes(urllib.request.urlopen(url, timeout=180).read())
        paths[(fam, w)] = p
    return paths


def fit(im, w, h):
    """w×h にする。縮小は LANCZOS、小さい元写真（販売図面から取ったもの）は拡大して軽くシャープに"""
    if w <= im.width:
        return im.resize((w, h), Image.LANCZOS)
    return im.resize((w, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))


def crop_to(im, aspect, focus, zoom=1.0):
    """aspect（幅/高さ）で、focus（0〜1）を中心に切り出す。zoom=1 で入る限り大きく、1.25 なら一回り寄る"""
    w, h = im.size
    if w / h > aspect:
        cw, ch = round(h * aspect / zoom), round(h / zoom)
    else:
        cw, ch = round(w / zoom), round(w / aspect / zoom)
    x = min(max(round(focus[0] * w - cw / 2), 0), w - cw)
    y = min(max(round(focus[1] * h - ch / 2), 0), h - ch)
    return im.crop((x, y, x + cw, y + ch))


def data_uri(im, fmt, **kw):
    b = io.BytesIO()
    im.save(b, fmt, **kw)
    mime = {"WEBP": "image/webp", "JPEG": "image/jpeg", "PNG": "image/png"}[fmt]
    return f"data:{mime};base64," + base64.b64encode(b.getvalue()).decode()


def process_images():
    """web用(WebP・全体)と印刷用(JPEG・枠の比率に切り出し)の data URI を返す"""
    web, prn = {}, {}
    logo = Image.open(SRC / "landix-logo.png").convert("RGBA")
    logo = logo.resize((logo.width // 2, logo.height // 2), Image.LANCZOS)
    web["landix-logo"] = prn["landix-logo"] = data_uri(logo, "PNG", optimize=True)
    for p in D.PHOTOS:
        key = p["key"]
        im = Image.open(SRC / f"{key}.jpg").convert("RGB")
        # Web：長辺 WEB_MAX まで。小さい写真は2倍に拡大
        k = WEB_MAX / max(im.size) if max(im.size) > WEB_MAX else (2 if max(im.size) < 1000 else 1)
        web[key] = data_uri(fit(im, round(im.width * k), round(im.height * k)), "WEBP", quality=78, method=6)
        if key in PRINT_BOX:
            wmm, hmm = PRINT_BOX[key]
            c = crop_to(im, wmm / hmm, p["focus"], p.get("zoom", 1.0))
            pw = round(wmm / 25.4 * PRINT_DPI)
            prn[key] = data_uri(fit(c, pw, round(pw * hmm / wmm)), "JPEG", quality=84, optimize=True, progressive=True)
    return web, prn


def walk_rows():
    """「家から歩いて」の棒グラフ用。道路距離の短い順、目盛りは0〜1,000m"""
    rows = []
    for tag, name, dist, walk in D.FACILITIES:
        m = int(re.sub(r"\D", "", dist))
        rows.append({"tag": tag, "name": name, "dist": dist, "walk": walk, "m": m, "w": round(m / 10, 1)})
    return sorted(rows, key=lambda r: r["m"])


def context(img):
    import plans as P
    captions = {p["key"]: p["caption"] for p in D.PHOTOS}
    pos = {p["key"]: f'{p["focus"][0]*100:.0f}% {p["focus"][1]*100:.0f}%' for p in D.PHOTOS}
    viewer = {p["key"]: p["caption"] for p in D.PHOTOS}
    svg = {pl["key"]: P.render(pl["key"], north=pl["key"] != "loft") for pl in D.PLANS}
    svg_m = {pl["key"]: P.render(pl["key"], rotate=pl["key"] != "loft", text_scale=1.25, north=pl["key"] != "loft",
                                 cls="fp fp-m") for pl in D.PLANS}
    spec = dict(D.SPEC)
    order = [("販売価格", "所在地"), ("交通",), ("通学区域",), ("土地面積", "建物面積"), ("私道負担", "間取り"),
             ("構造", "築年月"), ("土地権利", "地目"), ("用途地域", "防火指定"),
             ("建ぺい率／容積率", "接道"), ("駐車場", "現況"), ("引渡し", "取引態様")]
    assert sorted(sum(map(list, order), [])) == sorted(spec), "SPEC と印刷用の並びがずれている"
    spec_pairs = [[(k, spec[k].replace("<br>", "　／　")) for k in row] for row in order]
    return dict(
        title=D.TITLE, dates=D.DATES, price=D.PRICE, hero=D.HERO, key_facts=D.KEY_FACTS,
        letter=D.LETTER, reasons=D.REASONS, photos=D.PHOTOS, plans=D.PLANS, plan_memo=D.PLAN_MEMO,
        plan_note=D.PLAN_NOTE, plan_svg=svg, plan_svg_m=svg_m, plan_style=P.STYLE,
        day=D.DAY, town=D.TOWN, walk=walk_rows(), facilities_note=D.FACILITIES_NOTE,
        access=D.ACCESS, access_note=D.ACCESS_NOTE, spec=D.SPEC, spec_pairs=spec_pairs, spec_terms=D.SPEC_TERMS,
        company=D.COMPANY, disclaimer=D.DISCLAIMER, img=img,
        photo_caption=captions, pos=pos, viewer_json=json.dumps(viewer, ensure_ascii=False),
    )


def visible_text(doc):
    doc = re.sub(r"(?s)<style.*?</style>|<script.*?</script>", "", doc)
    doc = re.sub(r'data:[^"\')]+', "", doc)
    text = html.unescape(re.sub(r"<[^>]+>", " ", doc))
    attrs = " ".join(html.unescape(a) for a in re.findall(r'(?:alt|aria-label|content)="([^"]*)"', doc))
    return text + attrs + "".join(chr(c) for c in range(0x20, 0x7F)) + "（）／〜、。「」・＋：％"


def subset_woff2(path, text):
    from fontTools import subset
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    f = subset.load_font(str(path), opts)
    s = subset.Subsetter(opts)
    s.populate(text=text)
    s.subset(f)
    b = io.BytesIO()
    subset.save_font(f, b, opts)
    return b.getvalue()


def fontface_web(paths, text):
    css = []
    for fam, w, name, _gh in FONTS:
        if (fam, w) not in WEB_FONTS:
            continue
        data = subset_woff2(paths[(fam, w)], text)
        print(f"font {fam} {w}: {len(data)//1024} KB")
        css.append("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');"
                   "font-weight:%s;font-display:swap}" % (fam, base64.b64encode(data).decode(), w))
    return "\n".join(css)


def static_instances(path, weights):
    """可変フォントを固定ウェイトに展開（PDFに Type 3 ではなく通常のフォントとして埋め込むため）"""
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    out = {}
    for w in weights:
        p = path.with_name(f"{path.stem.split('[')[0]}-{w}.ttf")
        if not p.exists():
            f = instancer.instantiateVariableFont(TTFont(str(path)), {"wght": w})
            f.save(str(p))
        out[w] = p
    return out


def fontface_print(paths):
    css = []
    for fam, w, name, _gh in FONTS:
        if fam == "Outfit":
            for ww, p in static_instances(paths[(fam, w)], (300, 500, 600, 700)).items():
                css.append("@font-face{font-family:'Outfit';src:url('%s');font-weight:%d}" % (p.as_uri(), ww))
        else:
            css.append("@font-face{font-family:'%s';src:url('%s');font-weight:%d}" % (fam, paths[(fam, w)].as_uri(), w))
    return "\n".join(css)


def main():
    OUT.mkdir(exist_ok=True)
    (CACHE / "build").mkdir(parents=True, exist_ok=True)
    paths = fonts()
    web_img, prn_img = process_images()
    env = Environment(loader=FileSystemLoader(str(TOOLS)), autoescape=True, trim_blocks=False)

    only = sys.argv[1] if len(sys.argv) > 1 else ""  # "teaser" / "print" / "web" で一つだけ作る

    # Web：一度描画して使う文字を集め、その文字だけのフォントを埋め込む
    if only in ("", "web"):
        build_web(env, paths, web_img)
    if only in ("", "print"):
        build_print(env, paths, prn_img)
    if only in ("", "teaser"):
        build_teaser(env, paths, prn_img)


def build_web(env, paths, web_img):
    tpl = env.get_template("web.html")
    ctx = context(web_img)
    draft = tpl.render(fontface="", **ctx)
    page = tpl.render(fontface=fontface_web(paths, visible_text(draft)), **ctx)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"brochure/index.html {len(page.encode())//1024} KB")



def build_print(env, paths, prn_img):
    """印刷用：HTML を書き出し、Chromium で A4 PDF に"""
    tpl = env.get_template("print.html")
    doc = tpl.render(fontface=fontface_print(paths), **context(prn_img))
    src = CACHE / "build" / "print.html"
    src.write_text(doc, encoding="utf-8")
    pdf = OUT / "nishiminemachi-gaiyou.pdf"
    subprocess.run(["node", str(TOOLS / "render.js"), "pdf", str(src), str(pdf)], check=True)
    print(f"{pdf.relative_to(ROOT)} {pdf.stat().st_size//1024} KB")


# ---------------------------------------------------------------- 詳細版（A4横）
TEASER_DPI = 220
_pic_cache = {}


def pic(key, wmm, hmm, focus=None, zoom=None):
    """写真を枠（mm）の比率に切り出して data URI に。focus・zoom でページごとに寄せ方を変えられる"""
    k = (key, wmm, hmm, focus, zoom)
    if k not in _pic_cache:
        p = next((p for p in D.PHOTOS if p["key"] == key), {"focus": (.5, .5)})  # 裏表紙の店内写真など、物件写真以外
        im = Image.open(SRC / f"{key}.jpg").convert("RGB")
        c = crop_to(im, wmm / hmm, focus or p["focus"], zoom or p.get("zoom", 1.0))
        pw = round(wmm / 25.4 * TEASER_DPI)
        pw = min(pw, max(c.width, round(pw * .75)))  # 元の画素より大きくしすぎない
        _pic_cache[k] = data_uri(fit(c, pw, round(pw * hmm / wmm)), "JPEG", quality=82, optimize=True, progressive=True)
    return _pic_cache[k]


def texture():
    """表紙の地：チャコールの石目（つや消しの石の肌。大小の鉱物の粒と、ゆるいむら。毎回同じ模様）

    真っ黒の平らな地は重く沈んで見えるため、色は大きく変えずに、石の質感が見える程度に明るさと粒を足している。
    """
    import numpy as np
    w, h = 1754, 1240  # 150dpi
    rng = np.random.default_rng(5)

    def norm(a):
        return (a - a.mean()) / (a.std() + 1e-6)

    def noise(c):
        gw, gh = w // c + 3, h // c + 3
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8))
        g = g.resize((gw * c, gh * c), Image.BICUBIC).filter(ImageFilter.GaussianBlur(c / 2.5))
        return norm(np.asarray(g, np.float32)[:h, :w])

    def fbm(cells, gain=.55):
        out, amp = 0, 1.0
        for c in cells:
            out, amp = out + amp * noise(c), amp * gain
        return norm(out)

    def blobs(sigma):
        g = Image.fromarray((rng.random((h, w)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma))
        return norm(np.asarray(g, np.float32))

    t = .27 + .05 * fbm((480, 220, 100, 44))                      # ゆるいむら
    dens = (fbm((260, 110)) * .25 + 1).clip(.7, 1.3)              # 粒の多いところ・少ないところ
    for sig, thr, a in ((1.4, 1.55, .8), (2.4, 1.7, 1.0), (4.0, 1.9, .7)):
        t += .10 * a * np.clip((blobs(sig) * dens - thr) / .35, 0, 1)    # 明るい粒
        t -= .08 * a * np.clip((-blobs(sig) * dens - thr) / .35, 0, 1)   # 暗い粒
    t = np.clip(t + .02 * rng.standard_normal((h, w)).astype(np.float32), 0, 1)
    lo, hi = np.array((26, 26, 25), np.float32), np.array((100, 97, 91), np.float32)
    rgb = lo + (hi - lo) * t[..., None]
    # 周辺をごく少しだけ落とす
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx / w - .5) / .62) ** 2 + ((yy / h - .5) / .7) ** 2
    rgb *= (1 - .06 * np.clip(d, 0, 1))[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    return data_uri(img, "JPEG", quality=84, optimize=True, progressive=True)


def teaser_context(img):
    import plans as P
    ctx = context(img)
    maps_dir = ROOT / "assets" / "maps"
    maps = {k: (maps_dir / f"{k}.svg").read_text(encoding="utf-8") for k in ("wide", "town", "school", "green", "roads", "route")}
    spec = dict(D.SPEC)
    ctx.update(
        name=D.NAME, summary=D.SUMMARY, town_page=D.TOWN_PAGE, school_page=D.SCHOOL_PAGE, life_page=D.LIFE_PAGE,
        green_page=D.GREEN_PAGE, access_page=D.ACCESS_PAGE, points=D.POINTS, gallery=D.GALLERY,
        plan_pages=D.PLAN_PAGES, closing=D.CLOSING, maps=maps, texture=texture(),
        detail=[(k, spec[k]) for k in D.DETAIL_KEYS], nurseries=[f for f in D.FACILITIES if f[0] == "保育園"],
        attr="地図データ © OpenStreetMap contributors, Overture Maps Foundation",
        plan_svg={pl["key"]: P.render(pl["key"], north=pl["key"] != "loft") for pl in D.PLANS},
    )
    return ctx


def build_teaser(env, paths, img):
    env.globals["pic"] = pic
    tpl = env.get_template("teaser.html")
    doc = tpl.render(fontface=fontface_print(paths), **teaser_context(img))
    src = CACHE / "build" / "teaser.html"
    src.write_text(doc, encoding="utf-8")
    pdf = OUT / "nishiminemachi-shokai.pdf"
    subprocess.run(["node", str(TOOLS / "render.js"), "pdf", str(src), str(pdf)], check=True)
    print(f"{pdf.relative_to(ROOT)} {pdf.stat().st_size//1024} KB")


if __name__ == "__main__":
    main()
