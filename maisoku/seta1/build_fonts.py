"""しっぽり明朝 B1（SIL OFL）を用意する。

・画像（帯・金色枠・キャッチ等）の描画用に、全文字入りの TTF をキャッシュへダウンロード
・Word に埋め込む本文用（Bold / Medium）は、JIS第1水準＋かな・記号＋図面で使う文字に絞って
  assets/fonts/ に書き出す。Word が太字を合成しないよう、各ウェイトを別ファミリー名にする。
HGP明朝E（ランディックスの既存図面の書体）に近い、太く格調のある明朝体として選んだ。
"""
import sys, urllib.request
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
CACHE = Path("/tmp/claude-0/s/724704357967/scratchpad/fonts")
OUT = HERE / "assets" / "fonts"
URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/shipporiminchob1/ShipporiMinchoB1-{}.ttf"
WEIGHTS = ["Medium", "Bold", "ExtraBold"]


def full(weight):
    f = CACHE / f"ShipporiMinchoB1-{weight}.ttf"
    if not f.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_bytes(urllib.request.urlopen(URL.format(weight), timeout=120).read())
    return f


def jis_chars():
    """JIS X 0208 の非漢字（1〜8区）と第1水準漢字（16〜47区）"""
    out = []
    for ku in list(range(1, 9)) + list(range(16, 48)):
        for ten in range(1, 95):
            try:
                out.append(bytes([0xA0 + ku, 0xA0 + ten]).decode("euc_jp"))
            except UnicodeDecodeError:
                pass
    return "".join(out)


def build_embed(weight, extra_text):
    family = f"Shippori Mincho B1 {weight}"
    font = TTFont(full(weight))
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.drop_tables += ["DSIG"]
    sub = subset.Subsetter(opts)
    text = "".join(chr(c) for c in range(0x20, 0x7F)) + jis_chars() + extra_text
    sub.populate(text=text)
    sub.subset(font)
    # 各ウェイトを「別ファミリーの Regular」にする（Word の擬似太字を避ける）
    name = font["name"]
    for rec in list(name.names):
        if rec.nameID in (16, 17, 21, 22):
            name.removeNames(nameID=rec.nameID)
    name.setName(family, 1, 3, 1, 0x409)
    name.setName("Regular", 2, 3, 1, 0x409)
    name.setName(family, 4, 3, 1, 0x409)
    name.setName(family.replace(" ", ""), 6, 3, 1, 0x409)
    for rec in name.names:  # 日本語名などの別言語レコードも揃える
        if rec.nameID in (1, 4):
            rec.string = family
        elif rec.nameID == 2:
            rec.string = "Regular"
    font["OS/2"].fsSelection = (font["OS/2"].fsSelection & ~0b100001) | 0b1000000  # REGULAR
    font["head"].macStyle = 0
    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / f"ShipporiMinchoB1-{weight}-embed.ttf"
    font.save(dst)
    return family, dst


if __name__ == "__main__":
    extra = Path(sys.argv[1]).read_text(encoding="utf-8") if len(sys.argv) > 1 else ""
    for w in WEIGHTS:
        full(w)
    for w in ("Bold",):  # 本文は Bold 1書体に統一（既存図面も HGP明朝E 1書体）
        fam, dst = build_embed(w, extra)
        print(fam, dst, dst.stat().st_size)
