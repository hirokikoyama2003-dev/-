#!/usr/bin/env python3
"""日本の分譲住宅「街並み完成予想CG」テイストの画像を Gemini API で生成する。

使い方:
  python3 render/townscape.py --preset twilight            # 夕景を1枚
  python3 render/townscape.py --preset daylight --n 2      # 昼景を2枚
  python3 render/townscape.py --preset twilight --dry-run  # プロンプトだけ表示
  python3 render/townscape.py --list-models                # 使える画像モデル一覧

APIキーは環境変数 GEMINI_API_KEY から読む（Claude のクラウド環境ではプロキシが付与する）。
出力は render/out/ に、画像（キャプション入りJPEG）・生成そのままのPNG・記録JSON の3点。
"""
import argparse
import base64
import datetime as dt
import io
import json
import os
import pathlib
import sys
import time

import requests
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
API = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3-pro-image-preview"
SECTIONS = [
    ("composition", "SCENE & COMPOSITION"),
    ("architecture", "ARCHITECTURE"),
    ("exterior", "EXTERIOR WORKS & PLANTING"),
    ("staging", "STAGING"),
    ("lighting", "LIGHTING"),
]
FONTS = [
    "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
]


def load_presets(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_prompt(data, preset, extra=""):
    common, p = data["common"], data["presets"][preset]
    parts = [common["task"]]
    parts += [f"{title}: {p[key]}" for key, title in SECTIONS if p.get(key)]
    parts.append(f"RENDER QUALITY: {common['render_quality']}")
    if extra:
        parts.append(f"ADDITIONAL DIRECTION: {extra}")
    parts.append(f"DO NOT include {common['avoid']}")
    return "\n\n".join(parts)


def headers():
    # クラウド環境ではプロキシが本物のキーに差し替えるので、未設定ならダミーを送る
    key = os.environ.get("GEMINI_API_KEY") or "set-GEMINI_API_KEY"
    return {"x-goog-api-key": key, "Content-Type": "application/json"}


def post(url, body, timeout=300, tries=4):
    for i in range(tries):
        r = requests.post(url, headers=headers(), json=body, timeout=timeout)
        if r.status_code in (429, 500, 502, 503, 504) and i < tries - 1:
            wait = 10 * 2 ** i
            print(f"  HTTP {r.status_code}、{wait}秒後に再試行", file=sys.stderr)
            time.sleep(wait)
            continue
        return r
    return r


def generate(model, prompt, aspect, size, seed=None):
    """Gemini の generateContent で画像を1枚作り、(画像バイト, モデルの文章) を返す。"""
    cfg = {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}
    if size:
        cfg["imageConfig"]["imageSize"] = size
    if seed is not None:
        cfg["seed"] = seed
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": cfg}
    url = f"{API}/models/{model}:generateContent"
    r = post(url, body)
    if r.status_code == 400 and size and "imageSize" in r.text:
        # imageSize に対応しないモデル（Flash 系など）は指定を外して再送
        cfg["imageConfig"].pop("imageSize")
        r = post(url, body)
    if r.status_code != 200:
        raise SystemExit(f"API エラー HTTP {r.status_code}: {r.text[:800]}")
    data = r.json()
    texts = []
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"]), " ".join(texts)
            if part.get("text"):
                texts.append(part["text"])
    reason = [c.get("finishReason") for c in data.get("candidates", [])]
    raise SystemExit(f"画像が返りませんでした: finishReason={reason} "
                     f"promptFeedback={data.get('promptFeedback')} text={' '.join(texts)[:300]}")


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def add_caption(im, text):
    """見本と同じく、右下に小さな白文字の注記を入れる。"""
    w, h = im.size
    f = font(max(14, round(h * 0.024)))
    draw = ImageDraw.Draw(im)
    l, t, r, b = draw.textbbox((0, 0), text, font=f)
    m = round(h * 0.018)
    x, y = w - (r - l) - m * 1.4, h - (b - t) - m - t
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x + 1, y + 1), text, font=f, fill=(0, 0, 0, 150))
    im = Image.alpha_composite(im.convert("RGBA"), shadow)
    ImageDraw.Draw(im).text((x, y), text, font=f, fill=(255, 255, 255, 235))
    return im.convert("RGB")


def list_models():
    r = requests.get(f"{API}/models", headers=headers(), params={"pageSize": 1000}, timeout=60)
    if r.status_code != 200:
        raise SystemExit(f"API エラー HTTP {r.status_code}: {r.text[:500]}")
    for m in r.json().get("models", []):
        name = m["name"].removeprefix("models/")
        if "image" in name or "imagen" in name:
            print(f"{name:45s} {m.get('displayName', '')}  {m.get('supportedGenerationMethods', [])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", default="twilight", help="twilight / daylight / cinematic")
    ap.add_argument("--presets-file", default=str(HERE / "presets.json"))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--aspect", default="16:9", help="例: 16:9, 21:9, 3:2")
    ap.add_argument("--size", default="2K", help="1K / 2K / 4K（対応モデルのみ）")
    ap.add_argument("--n", type=int, default=1, help="生成枚数")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--extra", default="", help="プロンプトに追記する指示")
    ap.add_argument("--caption", default="イメージCG", help="右下の注記（空文字で無し）")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--dry-run", action="store_true", help="プロンプトを表示して終了")
    ap.add_argument("--list-models", action="store_true")
    a = ap.parse_args()

    if a.list_models:
        return list_models()
    data = load_presets(a.presets_file)
    if a.preset not in data["presets"]:
        raise SystemExit(f"preset は {list(data['presets'])} から選んでください")
    prompt = build_prompt(data, a.preset, a.extra)
    if a.dry_run:
        print(prompt)
        return

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for i in range(1, a.n + 1):
        t0 = time.time()
        seed = None if a.seed is None else a.seed + i - 1
        print(f"[{i}/{a.n}] {a.model} / {a.preset} を生成中…", file=sys.stderr)
        raw, model_text = generate(a.model, prompt, a.aspect, a.size, seed)
        base = out / f"{stamp}_{a.preset}_{i}"
        im = Image.open(io.BytesIO(raw))
        im.save(f"{base}_raw.png")
        im = im.convert("RGB")
        if a.caption:
            im = add_caption(im, a.caption)
        im.save(f"{base}.jpg", quality=92, optimize=True)  # EXIF は付けない
        meta = {
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "model": a.model, "preset": a.preset, "aspect": a.aspect, "size": a.size,
            "seed": seed, "caption": a.caption, "pixels": im.size,
            "elapsed_s": round(time.time() - t0, 1), "model_text": model_text,
            "prompt": prompt,
        }
        pathlib.Path(f"{base}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{base}.jpg  ({im.size[0]}x{im.size[1]}, {meta['elapsed_s']}s)")


if __name__ == "__main__":
    main()
