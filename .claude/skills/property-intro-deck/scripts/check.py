"""出力した PDF を点検する：ページ数・容量・文字の大きさ・フォント埋め込み・表示規約で注意する用語・確認用画像.

  python check.py <work>/out/xxx-deck.pdf

結果の見方
- 7pt 未満の文字：表示規約（施行規則）では、広告の文字は原則7ポイント以上。回転した文字は計測が不正確なので除外。
- Type 3 フォント：可変フォントや縁取り文字で生じる。多いと重く、印刷所で嫌われる。静的フォント（setup.sh）を使う。
- 特定用語：「最高」「格安」「厳選」などは、合理的な根拠を本文に示せない限り使わない（表示規約 第18条）。
- 確認用画像：<pdf名>-sheet.png（全ページの一覧）と <pdf名>-pages/（1ページずつ）。必ず目で見ること。
"""
import logging
import re
import subprocess
import sys
from pathlib import Path

import pdfplumber
from PIL import Image

TERMS = ["完全", "完ぺき", "完璧", "絶対", "万全", "日本一", "日本初", "業界一", "超高級", "超一流", "当社だけ", "他に類を見ない", "抜群",
         "特選", "厳選", "最高", "最高級", "極上", "一級", "最新", "最適", "至便", "至近", "一流", "買得", "掘出", "土地値",
         "格安", "投売り", "破格", "特安", "激安", "バーゲンセール", "安値"]
LEFTOVER = [r"\{(st|fac|pt):", r"TODO", r"要確認", r"\?\?", r"XXX", r"○○"]


def main():
    logging.disable(logging.WARNING)
    pdf = Path(sys.argv[1]).resolve()
    size = pdf.stat().st_size / 1e6
    small, words, left = [], {}, []
    with pdfplumber.open(pdf) as doc:
        n = len(doc.pages)
        w_mm = doc.pages[0].width / 72 * 25.4
        h_mm = doc.pages[0].height / 72 * 25.4
        for i, page in enumerate(doc.pages, 1):
            sizes = [c["size"] for c in page.chars if c.get("upright", True) and abs(c["matrix"][1]) < 1e-3 and c["text"].strip()]
            if sizes and min(sizes) < 6.95:
                small.append((i, round(min(sizes), 2), sum(1 for s in sizes if s < 6.95)))
            text = page.extract_text() or ""
            for t in TERMS:
                if t in text:
                    for mo in re.finditer(re.escape(t), text):
                        ctx = text[max(0, mo.start() - 12): mo.end() + 12].replace("\n", " ")
                        words.setdefault(t, []).append((i, ctx))
            for pat in LEFTOVER:
                for mo in re.finditer(pat, text):
                    left.append((i, text[max(0, mo.start() - 15): mo.end() + 15].replace("\n", " ")))
    fonts = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True).stdout.splitlines()[2:]
    t3 = sum(1 for f in fonts if "Type 3" in f)
    noemb = [f.split()[0] for f in fonts if f.split() and " no " in f]

    print(f"ファイル: {pdf.name}  {n}ページ  {w_mm:.1f}×{h_mm:.1f}mm  {size:.1f}MB")
    print(f"フォント: {len(fonts)}件（Type 3: {t3}件{'・多すぎ' if t3 > 150 else ''}）" + (f"  埋め込みなし: {', '.join(noemb)}" if noemb else ""))
    if small:
        for p, m, k in small:
            print(f"  ⚠ {p}ページ: 7pt未満の文字 {k}字（最小 {m}pt）")
    else:
        print("文字の大きさ: すべて7pt以上（回転文字を除く）")
    for t, hits in words.items():
        for p, ctx in hits[:3]:
            print(f"  ⚠ 特定用語「{t}」 {p}ページ: …{ctx}…（根拠を示せないなら言い換え）")
    for p, ctx in left:
        print(f"  ⚠ 埋まっていない箇所 {p}ページ: …{ctx}…")
    if size > 15:
        print("  ⚠ 15MB超：メール添付には重い。画像の解像度・テクスチャを見直す")

    out = pdf.parent / f"{pdf.stem}-pages"
    out.mkdir(exist_ok=True)
    for f in out.glob("*.png"):
        f.unlink()
    subprocess.run(["pdftoppm", "-r", "60", "-png", str(pdf), str(out / "p")], check=True)
    ims = [Image.open(f) for f in sorted(out.glob("p-*.png"))]
    tw = 520
    thumbs = [im.resize((tw, round(im.height * tw / im.width))) for im in ims]
    th = thumbs[0].height
    cols = 3
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), "#8a8a8a")
    for i, im in enumerate(thumbs):
        sheet.paste(im, (8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + 8)))
    sheet_path = pdf.parent / f"{pdf.stem}-sheet.png"
    sheet.save(sheet_path)
    print(f"確認用画像: {sheet_path}  / 1ページずつ: {out}/")


if __name__ == "__main__":
    main()
