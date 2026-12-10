#!/usr/bin/env python3
"""「街並み完成予想CG」テイストの画像用プロンプトを作る補助ツール（API・ネットワーク不使用）。

画像の生成は各自のツール（Geminiアプリ等）で行う。仕様は CLAUDE.md、プロンプト部品は presets.json。

  prompt  短い日本語の指示からプロンプトを作る（標準出力＝貼り付ける本文、標準エラー＝解釈と注記）
            python3 render/cg_prompt.py prompt "夕景の3棟並びで"
            python3 render/cg_prompt.py prompt "青空の角地バージョンで"
            python3 render/cg_prompt.py prompt "1727を夕景で"         （現地写真ベース。既定）
            python3 render/cg_prompt.py prompt "ガレージの写真を青空で"
  list    使える光・構図・建築テイスト・演出・物件・写真の一覧
  sheet   物件の全写真×全テイストのプロンプトを、コピーボタン付きの一覧ページ（HTML）にする
            python3 render/cg_prompt.py sheet --photos 写真のフォルダ
  compare 写真加工の前後を並べ、建物の輪郭がずれていないかを重ね合わせ画像で確認する
            python3 render/cg_prompt.py compare 元写真.jpg 生成画像.png
  finish  生成画像に注記を入れ、位置情報などのEXIFを消して書き出す
            python3 render/cg_prompt.py finish 生成画像.png --width 2400            （写真加工）
            python3 render/cg_prompt.py finish 生成画像.png --scene                  （写真なしの架空の街並み）
"""
import argparse
import base64
import io
import json
import os
import pathlib
import sys
import unicodedata

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = pathlib.Path(__file__).resolve().parent
PHOTO_NOTICE = "街並み完成CG"  # 完成済みの物件の写真加工。未完成の物件に「完成予想CG」は使わない
SCENE_NOTICE = "イメージCG"
NO_PHOTO = ("写真なし", "写真無し", "テキストのみ", "架空")
DEFAULTS = {"lighting": "twilight", "scenes": "row2"}
FONTS = [
    "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
]


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------- 短い指示の解釈 ----------

def first_match(table, text):
    for key, words in table.items():
        if not key.startswith("_") and any(w in text for w in words):
            return key
    return None


def find_photo(d, text, prop=None):
    """指示文に含まれる写真の呼び名（1727、正面、ガレージ など）から (物件, 写真) を探す。"""
    for pk, pv in d["properties"].items():
        if prop and pk != prop:
            continue
        for ik, iv in pv.get("photos", {}).items():
            if any(w in text for w in iv.get("aliases", [])):
                return pk, ik
    return prop, None


def interpret(d, request, overrides):
    """指示文から {mode, lighting, scene, style, options, property, photo} を決める。明示の引数が優先。

    既定は「現地写真をベースにテイストだけ変える」写真加工。架空の街並み（写真なし）になるのは、
    「写真なし・架空」と書かれたとき、または写真の指定がなく構図・建築の指定（3棟・角地など）があるときだけ。
    """
    t = unicodedata.normalize("NFKC", request or "")
    al = d["aliases"]
    no_photo = any(w in t for w in NO_PHOTO)
    prop = overrides.get("property") or first_match(al["properties"], t)
    photo_id = overrides.get("photo")
    if not photo_id and not no_photo:
        prop, photo_id = find_photo(d, t, prop)
    scene_kw = overrides.get("scene") or first_match(al["scenes"], t)
    style_kw = overrides.get("style") or first_match(al["styles"], t)
    asked_photo = bool(prop or photo_id) or any(w in t for w in al["photo"])
    notes = []
    if no_photo:
        mode = "scene"
    elif asked_photo:
        mode = "photo"
    elif scene_kw or style_kw:
        mode = "scene"
        notes.append("構図・建築の指定があるため、写真なし（架空の街並み）で作成しました。"
                     "現地写真をベースにする場合は写真名（1727・正面・ガレージなど）を入れてください")
    else:
        mode = "photo"
    r = {
        "mode": mode,
        "lighting": overrides.get("lighting") or first_match(al["lighting"], t),
        "scene": scene_kw,
        "style": style_kw,
        "options": overrides.get("options") or [k for k, w in al["options"].items()
                                                if not k.startswith("_") and any(x in t for x in w)],
        "property": prop,
        "photo": photo_id,
        "defaulted": [],
        "notes": notes,
    }
    bad = [o for o in r["options"] if o not in d["options"]]
    if bad:
        raise SystemExit(f"不明な演出オプション: {bad}（{list(d['options'])} から選択）")
    if not r["lighting"]:
        r["lighting"] = DEFAULTS["lighting"]
        r["defaulted"].append("光")
    if mode == "photo":
        if not r["property"]:
            if len(d["properties"]) != 1:
                raise SystemExit(f"どの物件の写真か指定してください: {list(d['properties'])}")
            r["property"] = next(iter(d["properties"]))
        photos = d["properties"][r["property"]].get("photos", {})
        if r["photo"] and r["photo"] not in photos:
            raise SystemExit(f"写真 {r['photo']} はありません: {list(photos)}")
        if not r["photo"]:
            r["notes"].append("写真の指定がないため、どの写真にも使える共通の文面です"
                              "（写真名を入れると、その写真に合わせた文面になります）")
        if scene_kw or style_kw:
            r["notes"].append("写真加工では構図と建築は写真のままなので、構図・建築の指定は使っていません")
        r["scene"] = r["style"] = None
    else:
        if r["options"]:  # 演出オプションは写真加工用（架空の街並みは植栽・車を仕様どおり入れる）
            r["notes"].append("演出オプションは写真加工用のため無視しました")
            r["options"] = []
        if not r["scene"]:
            r["scene"] = DEFAULTS["scenes"]
            r["defaulted"].append("構図")
        if not r["style"]:
            r["style"] = d["scenes"][r["scene"]]["style"]
    for group, key in (("lighting", r["lighting"]), ("scenes", r["scene"]), ("styles", r["style"]),
                       ("properties", r["property"])):
        if key and key not in d[group]:
            raise SystemExit(f"{group} に {key} はありません: {list(d[group])}")
    return r


def build_prompt(d, r):
    c = d["common"]
    light = d["lighting"][r["lighting"]]
    if r["mode"] == "scene":
        s = d["scenes"][r["scene"]]
        parts = [
            c["scene_task"],
            f"COMPOSITION: {s['composition']}",
            d["styles"][r["style"]]["text"],
            f"SETTING: {c['japan']}",
            c["exterior"],
            f"STAGING: {s['cars']} Generic car designs without logos or emblems. No people.",
            f"LIGHTING: {light['scene']}",
            f"{c['quality']} {c['scene_interiors']}",
            f"AVOID: {c['avoid_style']}; {c['avoid_scene']}.",
        ]
    else:
        prop = d["properties"][r["property"]]
        ph = prop.get("photos", {}).get(r.get("photo")) or {}
        parts = [c["photo_task"]]
        if ph:
            parts.append(f"THIS PHOTO: {ph['view'][0].upper()}{ph['view'][1:]}")
        parts.append(f"PRESERVE: {c['photo_keep']} {prop['details']}")
        parts.append(f"LIGHTING: {light['photo']}" + (f" {ph['light_hint']}" if ph.get("light_hint") else ""))
        real_car = "car" in r["options"] and prop.get("car_text")  # 権利を確認した実在車種（エンブレムも描く）
        if r["options"]:
            parts.append("STAGING: " + " ".join(prop["car_text"] if o == "car" and real_car else d["options"][o]["text"]
                                                for o in r["options"]))
        avoid = c["avoid_style"].replace("car emblems or ", "") if real_car else c["avoid_style"]
        parts += [c["quality"], f"AVOID: {c['avoid_photo']}; {avoid}."]
    return "\n\n".join(parts)


def notice(d, mode, options):
    if mode == "scene":
        return SCENE_NOTICE
    return "。".join([PHOTO_NOTICE] + [d["options"][o]["notice"] for o in options])


def describe(d, r):
    label = lambda group, key: d[group][key]["label"] if key else "—"
    if r["mode"] == "photo":
        prop = d["properties"][r["property"]]
        ph = prop.get("photos", {}).get(r["photo"])
        opts = "、".join(d["options"][o]["label"] for o in r["options"]) or "なし"
        s = (f"写真加工・テイストのみ変更（{prop['label']} / 写真={ph['label'] if ph else '指定なし'}）"
             f" / 光={label('lighting', r['lighting'])} / 演出={opts}")
        if ph and ph.get("warn"):
            s += f"\n# 注意: {ph['note']}"
    else:
        s = (f"写真なし（架空の街並み） / 光={label('lighting', r['lighting'])}"
             f" / 構図={label('scenes', r['scene'])} / 建築={label('styles', r['style'])}")
    if r["defaulted"]:
        s += f"\n# 指定がなかったため既定値: {'・'.join(r['defaulted'])}"
    for n in r["notes"]:
        s += f"\n# {n}"
    return s


# ---------- 画像の後処理 ----------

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


def edge_mask(im, size, share=0.08, blur=1.2):
    """輪郭の強い上位 share の画素を白にした二値画像。"""
    e = ImageOps.grayscale(im.resize(size, Image.LANCZOS)).filter(ImageFilter.GaussianBlur(blur))
    e = e.filter(ImageFilter.FIND_EDGES)
    hist, need, acc, thr = e.histogram(), share * size[0] * size[1], 0, 255
    for v in range(255, -1, -1):
        acc += hist[v]
        if acc >= need:
            thr = v
            break
    thr = max(thr, 12)
    return e.point(lambda p: 255 if p >= thr else 0)


def compare(orig_path, gen_path, out_dir, panel_w=900):
    orig = ImageOps.exif_transpose(Image.open(orig_path)).convert("RGB")
    gen = ImageOps.exif_transpose(Image.open(gen_path)).convert("RGB")
    ra, rb = orig.width / orig.height, gen.width / gen.height
    size = (panel_w, round(panel_w / ra))
    a, b = edge_mask(orig, size), edge_mask(gen, size)
    # 一致率: 壁や路面のざらつきを拾わないよう小さく・強めにぼかした輪郭で、元写真の線が生成画像の
    # ±1px 以内に残っている割合を測る（同構図で光だけ変えると約97%、3%ずれると約50%、別アングルで約30%）
    s_size = (480, round(480 / ra))
    sa, sb = edge_mask(orig, s_size, 0.05, 2.0), edge_mask(gen, s_size, 0.05, 2.0)
    hit = ImageChops.multiply(sa, sb.filter(ImageFilter.MaxFilter(3))).histogram()[255]
    score = hit / max(1, sa.histogram()[255])
    verdict = ("構図・形とも保たれている" if score >= 0.8 else
               "要確認（影の消失などでも下がる。重ね合わせ画像で建物の線を見る）" if score >= 0.6 else
               "構図か建物の形が変わっている可能性が高い")
    base = ImageEnhance.Brightness(ImageOps.grayscale(gen.resize(size)).convert("RGB")).enhance(0.35)
    overlay = ImageChops.lighter(base, Image.merge("RGB", (a, b, b)))
    head = 56
    sheet = Image.new("RGB", (panel_w * 3 + 20, size[1] + head), "white")
    draw, f = ImageDraw.Draw(sheet), font(26)
    titles = ["元写真", "生成画像", f"輪郭の重ね合わせ（赤=元写真のみ 水色=生成のみ 白=一致） 一致率{score:.0%}"]
    for i, (im, title) in enumerate(zip((orig.resize(size), gen.resize(size), overlay), titles)):
        x = i * (panel_w + 10)
        sheet.paste(im, (x, head))
        draw.text((x + 4, 12), title, font=f if i < 2 else font(20), fill="black")
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"compare_{pathlib.Path(gen_path).stem}.jpg"
    sheet.save(dst, quality=88)
    print(f"{dst}\n輪郭の一致率（目安）: {score:.0%} … {verdict}")
    if abs(ra - rb) / ra > 0.02:
        print(f"注意: 縦横比が違います（元 {ra:.3f} / 生成 {rb:.3f}）。構図が変わっていないか確認してください。")


def thumb_uri(path, size=640):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=72, optimize=True)  # EXIF（位置情報など）は入れない
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def sheet(d, prop_key, photos_dir, out_path):
    """物件の全写真 × 全テイストのプロンプトを、写真の縮小画像付きの一覧ページにする。"""
    prop = d["properties"][prop_key]
    photos = prop.get("photos", {})
    items = []
    for pid in prop.get("sheet_order", list(photos)):
        ph = photos[pid]
        path = pathlib.Path(photos_dir) / ph["file"]
        if not path.exists():
            print(f"見つからないため省略: {path}", file=sys.stderr)
            continue
        r = {"mode": "photo", "property": prop_key, "photo": pid, "options": [], "scene": None, "style": None}
        items.append({
            "id": pid, "label": ph["label"], "file": ph["file"], "note": ph.get("note", ""),
            "warn": bool(ph.get("warn")), "thumb": thumb_uri(path),
            "prompts": {lk: build_prompt(d, dict(r, lighting=lk)) for lk in d["lighting"]},
        })
    if not items:
        raise SystemExit("写真が1枚も見つかりません。--photos に写真のフォルダを指定してください")
    title = f"{prop.get('short', prop['label'])} CG加工プロンプト"
    data = {
        "notice": PHOTO_NOTICE,
        "lights": [{"id": k, "short": v.get("short", v["label"])} for k, v in d["lighting"].items()],
        "items": items,
    }
    html = (HERE / "sheet_template.html").read_text(encoding="utf-8")
    short = prop.get("short", prop["label"]).replace("&", "&amp;").replace("<", "&lt;")
    html = html.replace("__TITLE__", f"{short} CG加工プロンプト")
    html = html.replace("__H1__", f'{short} <span class="nw">CG加工プロンプト</span>')
    html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    print(f"{out_path}  （写真{len(items)}枚 × テイスト{len(d['lighting'])}種、{len(html) // 1024}KB）")
    return title


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--presets", default=str(HERE / "presets.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="光・構図・建築テイスト・演出・物件・写真の一覧")

    p = sub.add_parser("prompt", help="短い指示からプロンプトを作る")
    p.add_argument("request", nargs="?", default="", help="例: 夕景の3棟並びで")
    p.add_argument("--light", help="twilight / daylight / cinematic")
    p.add_argument("--scene", help="row2 / row3 / corner / common / street")
    p.add_argument("--style", help="modern / stone / gable")
    p.add_argument("--property", help="写真加工にする物件（例: fukasawa6）")
    p.add_argument("--image", help="写真加工にする写真（例: 1727。一覧は list）")
    p.add_argument("--with", dest="opts", default="", help="写真加工の演出（カンマ区切り）例: foliage,car")

    h = sub.add_parser("sheet", help="全写真×全テイストのプロンプト一覧ページを作る")
    h.add_argument("--photos", required=True, help="現地写真のフォルダ")
    h.add_argument("--property", default=None, help="物件（省略時は登録が1件ならそれ）")
    h.add_argument("--out", help="出力するHTMLのパス（既定: render/out/<物件>_sheet.html）")

    c = sub.add_parser("compare", help="写真加工の前後で建物の輪郭を比べる")
    c.add_argument("original")
    c.add_argument("generated")
    c.add_argument("--out", default=str(HERE / "out"))

    f = sub.add_parser("finish", help="生成画像に注記を入れ、EXIFを消して書き出す")
    f.add_argument("images", nargs="+")
    f.add_argument("--with", dest="opts", default="", help="使った演出オプション（注記に反映）")
    f.add_argument("--scene", action="store_true", help="写真なしの架空の街並み（注記を「イメージCG」に）")
    f.add_argument("--caption", help="注記を直接指定（空文字で注記なし）")
    f.add_argument("--width", type=int, help="横幅を指定して縮小（例: 2400）")
    f.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args()

    d = load(a.presets)
    if a.cmd == "list":
        for group in ("lighting", "scenes", "styles", "options", "properties"):
            print(f"[{group}]")
            for k, v in d[group].items():
                print(f"  {k:10s} {v['label']}")
                for ik, iv in v.get("photos", {}).items() if group == "properties" else ():
                    print(f"      {ik:12s} {iv['label']}  呼び名: {'・'.join(iv.get('aliases', []))}")
        return
    if a.cmd == "sheet":
        prop = a.property or (next(iter(d["properties"])) if len(d["properties"]) == 1 else None)
        if not prop:
            raise SystemExit(f"--property を指定してください: {list(d['properties'])}")
        return sheet(d, prop, a.photos, a.out or HERE / "out" / f"{prop}_sheet.html")
    if a.cmd == "compare":
        return compare(a.original, a.generated, pathlib.Path(a.out))

    opts = [o for o in a.opts.split(",") if o]
    if a.cmd == "prompt":
        r = interpret(d, a.request, {"lighting": a.light, "scene": a.scene, "style": a.style,
                                     "property": a.property, "photo": a.image, "options": opts})
        print(f"# 解釈: {describe(d, r)}\n# 注記の推奨: 「{notice(d, r['mode'], r['options'])}」",
              file=sys.stderr, flush=True)
        print(build_prompt(d, r))
        return

    bad = [o for o in opts if o not in d["options"]]
    if bad:
        raise SystemExit(f"不明な演出オプション: {bad}（{list(d['options'])} から選択）")
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    caption = a.caption if a.caption is not None else notice(d, "scene" if a.scene else "photo", opts)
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
