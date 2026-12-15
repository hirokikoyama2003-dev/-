"""西嶺町 戸建のご案内メール（テキスト形式）をつくる。

  python3 tools/build_email.py

tools/mail/ のひな形に、tools/data.py の価格・日付・物件概要・会社情報を差し込み、
email/ にコピーして使えるテキストを書き出す。紹介資料（PDF・Web）と数字が必ずそろう。
書き出したあと、表示ルールとスマホでの読みやすさを機械的に確かめる（問題があれば止まる）。
"""
import html
import re
import sys
import unicodedata
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "email"
sys.path.insert(0, str(TOOLS))
import data as D  # noqa: E402

MAILS = [
    "1-shokai.txt",
    "2-shitsumon.txt",
    "3-machi.txt",
    "4-kengaku-orei.txt",
    "5-henshin.txt",
]

RULE = "━" * 14  # スマホ（縦）の1行に収まる長さ
MAX_LINE = 20    # 本文1行の上限（全角換算）。スマホ縦（iPhone 標準の文字サイズ）で折り返さない長さ

# 広告に使わない言葉（表示規約の特定用語・方針で使わない表現）
BANNED = ["完璧", "完全", "万全", "絶対", "日本一", "業界一", "最高", "最上級", "極上", "格安", "激安", "破格",
          "掘出", "掘り出し", "特選", "厳選", "閑静", "高級住宅", "田園調布エリア", "人気の学区", "値下", "1億円を切",
          "9,500", "南向き", "高台", "空き巣", "安全な街", "今だけ", "残りわずか"]


def plain(s):
    """data.py の HTML 片（<br>・<span>）をテキストに"""
    s = s.replace("<br>", "\n")
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def width(line):
    return sum(1 if unicodedata.east_asian_width(c) in "WFA" else 0.5 for c in line)


def context():
    spec = {k: plain(v) for k, v in D.SPEC}
    access = [f"{line}「{st}」駅 {walk}" for line, st, walk in D.ACCESS]
    fac = {name: (dist, walk) for _, name, dist, walk in D.FACILITIES}
    return dict(
        rule=RULE, price=f"{D.PRICE['amount']}{D.PRICE['unit']}", price_note=D.PRICE["note"],
        dates=D.DATES, spec=spec, access=access, fac=fac, company=D.COMPANY,
        groups=D.COMPANY["groups"].split("／"),
    )


def check(name, text):
    """送る前に機械的に確かめられることを確かめる"""
    errors = []
    body_parts = re.findall(r"▼ここから本文.*?\n(.*?)▲ここまで本文", text, flags=re.S)
    if not body_parts:
        errors.append("本文の目印（▼ここから本文〜▲ここまで本文）がない")
    for body in body_parts:
        ad = "販売価格" in body or "万円" in body
        for w in BANNED:
            if w in body:
                errors.append(f"使わない言葉「{w}」がある")
        # メールでは、沼部はいまは物件概要の交通欄だけ（資料ではサブの駅として見せる。本文に入れるならここを外す）
        outside = body.split("物件概要")[0]
        if "沼部" in outside:
            errors.append("「沼部」が物件概要より前に出ている")
        for line in body.splitlines():
            if line.startswith("http"):
                continue
            if width(line) > MAX_LINE:
                errors.append(f"1行が長い（{width(line):.0f}字）：{line[:24]}…")
        if ad:  # 価格を出すメールは広告。必要な表示をそろえる
            for need in ["取引態様", "取引条件の有効期限", "情報公開日", "次回更新予定日", "所在地", "交通",
                         D.COMPANY["license"], "配信不要"]:
                if need not in body:
                    errors.append(f"価格を出しているのに「{need}」がない")
    if errors:
        raise SystemExit(f"{name}:\n  " + "\n  ".join(errors))


def main():
    env = Environment(loader=FileSystemLoader(str(TOOLS / "mail")), autoescape=False,
                      keep_trailing_newline=True, undefined=StrictUndefined)
    OUT.mkdir(exist_ok=True)
    ctx = context()
    for name in MAILS:
        text = env.get_template(name).render(**ctx)
        text = re.sub(r"\n{3,}", "\n\n", text)
        check(name, text)
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"email/{name}")


if __name__ == "__main__":
    main()
