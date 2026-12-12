"""西嶺町 戸建の紹介資料をつくる。

  python3 tools/build.py

出力
  brochure/index.html                 スマホ向けの紹介ページ（1ファイル完結：写真・フォントを埋め込み）
  brochure/nishiminemachi-shokai.pdf  A4縦 4ページの紹介資料（メール添付用）

写真を差し替えるときは assets/src/ の同名ファイルを置き換えて再実行する。
フォント（Noto Sans JP / Shippori Mincho）は初回に .cache/fonts/ へ自動で取得する。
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

FONTS = {
    "NotoSansJP": ("NotoSansJP[wght].ttf", "notosansjp/NotoSansJP%5Bwght%5D.ttf", "100 900"),
    "ShipporiMincho": ("ShipporiMincho-SemiBold.ttf", "shipporimincho/ShipporiMincho-SemiBold.ttf", "600"),
}

# 画像ごとの拡大率（元写真が小さいため、ブラウザ任せより綺麗に拡大しておく）
SCALE = {
    "exterior": 1.5, "exterior-wide": 2, "sakurazaka": 2, "ldk": 2.4, "kitchen": 2.4,
    "street-1": 2.4, "street-2": 2.4, "street-3": 2.4, "street-4": 2.4,
    "plan-1f": 2, "plan-2f": 1.5, "plan-loft": 1.5, "landix-logo": 0.5,
}


def fonts():
    d = CACHE / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for fam, (name, gh, _w) in FONTS.items():
        p = d / name
        if not p.exists():
            url = "https://raw.githubusercontent.com/google/fonts/main/ofl/" + gh
            print("download", url)
            p.write_bytes(urllib.request.urlopen(url, timeout=180).read())
        paths[fam] = p
    return paths


def process_images():
    """拡大・軽いシャープ処理をして、web用(WebP)と印刷用(JPEG)のバイト列を返す"""
    web, prn = {}, {}
    for key, k in SCALE.items():
        ext = ".png" if key == "landix-logo" else ".jpg"
        im = Image.open(SRC / (key + ext))
        im = im.convert("RGBA" if key == "landix-logo" else "RGB")
        w, h = im.size
        im = im.resize((round(w * k), round(h * k)), Image.LANCZOS)
        if key.startswith(("plan-", "landix")):
            pass
        else:
            im = im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
        b = io.BytesIO()
        if key == "landix-logo":
            im.save(b, "PNG", optimize=True)
            web[key] = prn[key] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            continue
        im.save(b, "WEBP", quality=80, method=6)
        web[key] = "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
        b = io.BytesIO()
        im.save(b, "JPEG", quality=84, optimize=True, progressive=True)
        prn[key] = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    return web, prn


def context(img):
    captions = {p["key"]: p["caption"] for p in D.PHOTOS}
    viewer = {}
    for r in D.REASONS:
        if r["img"]:
            viewer.setdefault(r["img"], captions[r["img"]])
    for p in D.PHOTOS:
        viewer.setdefault(p["key"], p["caption"])
    for pl in D.PLANS:
        viewer[pl["key"]] = f"間取り図（{pl['label']}）"
    mailto = "mailto:{}?subject={}&body={}".format(
        D.AGENT["mail"],
        urllib.request.quote(D.MAIL_SUBJECT),
        urllib.request.quote(D.MAIL_BODY),
    )
    spec = dict(D.SPEC)
    order = [("販売価格", "所在地"), ("交通",), ("土地面積", "建物面積"), ("私道負担", "間取り"),
             ("構造", "築年月"), ("土地権利", "地目"), ("用途地域", "防火指定"),
             ("建ぺい率／容積率", "接道"), ("駐車場", "現況"), ("引渡し", "取引態様")]
    assert sorted(sum(map(list, order), [])) == sorted(spec), "SPEC と印刷用の並びがずれている"
    spec_pairs = [[(k, spec[k].replace("<br>", "　／　")) for k in row] for row in order]
    return dict(
        title=D.TITLE, dates=D.DATES, price=D.PRICE, hero=D.HERO, key_facts=D.KEY_FACTS,
        letter=D.LETTER, reasons=D.REASONS, photos=D.PHOTOS, plans=D.PLANS, plan_note=D.PLAN_NOTE,
        day=D.DAY, town=D.TOWN, facilities=D.FACILITIES, facilities_note=D.FACILITIES_NOTE,
        access=D.ACCESS, spec=D.SPEC, spec_pairs=spec_pairs, spec_terms=D.SPEC_TERMS,
        company=D.COMPANY, agent=D.AGENT, disclaimer=D.DISCLAIMER, img=img,
        photo_caption=captions, viewer_json=json.dumps(viewer, ensure_ascii=False), mailto=mailto,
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
    for fam, (name, _gh, weight) in FONTS.items():
        data = subset_woff2(paths[fam], text)
        print(f"font {fam}: {len(data)//1024} KB")
        css.append("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');"
                   "font-weight:%s;font-display:swap}" % (fam, base64.b64encode(data).decode(), weight))
    return "\n".join(css)


def static_instances(path, weights=(400, 700)):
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
    for w, p in static_instances(paths["NotoSansJP"]).items():
        css.append("@font-face{font-family:'NotoSansJP';src:url('%s');font-weight:%d}" % (p.as_uri(), w))
    css.append("@font-face{font-family:'ShipporiMincho';src:url('%s');font-weight:600}" % paths["ShipporiMincho"].as_uri())
    return "\n".join(css)


def main():
    OUT.mkdir(exist_ok=True)
    (CACHE / "build").mkdir(parents=True, exist_ok=True)
    paths = fonts()
    web_img, prn_img = process_images()
    env = Environment(loader=FileSystemLoader(str(TOOLS)), autoescape=True, trim_blocks=False)

    # Web：一度描画して使う文字を集め、その文字だけのフォントを埋め込む
    tpl = env.get_template("web.html")
    ctx = context(web_img)
    draft = tpl.render(fontface="", **ctx)
    page = tpl.render(fontface=fontface_web(paths, visible_text(draft)), **ctx)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"brochure/index.html {len(page.encode())//1024} KB")

    # 印刷用：HTML を書き出し、Chromium で A4 PDF に
    tpl = env.get_template("print.html")
    doc = tpl.render(fontface=fontface_print(paths), **context(prn_img))
    src = CACHE / "build" / "print.html"
    src.write_text(doc, encoding="utf-8")
    pdf = OUT / "nishiminemachi-shokai.pdf"
    subprocess.run(["node", str(TOOLS / "render.js"), "pdf", str(src), str(pdf)], check=True)
    print(f"{pdf.relative_to(ROOT)} {pdf.stat().st_size//1024} KB")


if __name__ == "__main__":
    main()
