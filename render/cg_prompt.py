#!/usr/bin/env python3
"""実写写真を「街並み完成予想CG」テイストに仕上げるための補助ツール（API・ネットワーク不使用）。

画像の生成は各自のツール（Geminiアプリ等）で行う。このツールは
  1. 写真と一緒に貼るプロンプトを組み立てる（prompt）
  2. 生成した画像に注記を入れ、位置情報などのEXIFを消して書き出す（finish）
の2つだけを行う。

使い方:
  python3 render/cg_prompt.py prompt --light twilight
  python3 render/cg_prompt.py prompt --light daylight --with foliage
  python3 render/cg_prompt.py list
  python3 render/cg_prompt.py finish 生成画像.png --with foliage --width 2400
"""
import argparse
import json
import os
import pathlib

from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = pathlib.Path(__file__).resolve().parent
BASE_NOTICE = "写真をCG加工したイメージです"
FONTS = [
    "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
]


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def split_opts(value):
    return [o for o in (value or "").split(",") if o]


def build_prompt(d, prop, light, opts):
    c = d["common"]
    staging = " ".join(d["options"][o]["text"] for o in opts)
    parts = [
        c["task"],
        f"PRESERVE: {c['keep']} {d['properties'][prop]['details']}",
        f"LIGHTING: {d['lighting'][light]['text']}",
    ]
    if staging:
        parts.append(f"STAGING: {staging}")
    parts += [c["quality"], c["avoid"]]
    return "\n\n".join(parts)


def notice(d, opts):
    return "。".join([BASE_NOTICE] + [d["options"][o]["notice"] for o in opts])


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def add_caption(im, text):
    """見本と同じく、右下に小さな白文字の注記を入れる。"""
    w, h = im.size
    f = font(max(14, round(h * 0.022)))
    draw = ImageDraw.Draw(im)
    l, t, r, b = draw.textbbox((0, 0), text, font=f)
    m = round(h * 0.018)
    x, y = w - (r - l) - m * 1.4, h - (b - t) - m - t
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x + 1, y + 1), text, font=f, fill=(0, 0, 0, 150))
    im = Image.alpha_composite(im.convert("RGBA"), shadow)
    ImageDraw.Draw(im).text((x, y), text, font=f, fill=(255, 255, 255, 235))
    return im.convert("RGB")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--presets", default=str(HERE / "presets.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="物件・ライティング・演出オプションの一覧")

    p = sub.add_parser("prompt", help="写真と一緒に貼るプロンプトを表示")
    p.add_argument("--property", default="fukasawa6")
    p.add_argument("--light", default="twilight", help="twilight / daylight / cinematic")
    p.add_argument("--with", dest="opts", default="", help="演出オプション（カンマ区切り）例: foliage,car")

    f = sub.add_parser("finish", help="生成画像に注記を入れ、EXIFを消して書き出す")
    f.add_argument("images", nargs="+")
    f.add_argument("--with", dest="opts", default="", help="使った演出オプション（注記に反映）")
    f.add_argument("--caption", help="注記を直接指定（空文字で注記なし）")
    f.add_argument("--width", type=int, help="横幅を指定して縮小（例: 2400）")
    f.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args()

    d = load(a.presets)
    if a.cmd == "list":
        for group in ("properties", "lighting", "options"):
            print(f"[{group}]")
            for k, v in d[group].items():
                print(f"  {k:12s} {v['label']}")
        return

    opts = split_opts(a.opts)
    unknown = [o for o in opts if o not in d["options"]]
    if unknown:
        raise SystemExit(f"不明なオプション: {unknown}（{list(d['options'])} から選択）")

    if a.cmd == "prompt":
        print(build_prompt(d, a.property, a.light, opts))
        print(f"\n# 注記の推奨: 「{notice(d, opts)}」", flush=True)
        return

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    caption = notice(d, opts) if a.caption is None else a.caption
    for src in a.images:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        if a.width and im.width > a.width:
            im = im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS)
        if caption:
            im = add_caption(im, caption)
        dst = out / (pathlib.Path(src).stem + "_cg.jpg")
        im.save(dst, quality=92, optimize=True)  # EXIF（位置情報など）は書き出さない
        print(f"{dst}  ({im.width}x{im.height})  注記: {caption or 'なし'}")


if __name__ == "__main__":
    main()
