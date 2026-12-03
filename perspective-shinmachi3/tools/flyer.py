# -*- coding: utf-8 -*-
"""販売図面（Word から書き出した PDF）の左上「現地写真」を外観パースに差し替える。

  - 写真の画像（/Image104, 928×633）を、同じ縦横比に切り出したパースに置き換える（配置・切り抜きはそのまま）
  - 「現地写真」の文字と白いぼかし（/Image200）を消し、他の「内観パース」と同じ体裁（黒の極太明朝＋白いぼかし）で
    「外観パース」を画像に描き込む
  - 画像左下に「※掲載の建物パースはイメージです。」

使い方: python3 flyer.py 元.pdf パース.png 出力.pdf フォント.woff [フォント2.woff ...]
  フォント: Noto Serif JP 900（@fontsource/noto-serif-jp の woff。文字ごとに含まれるファイルを自動で選ぶ）
"""
import sys, io
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DecodedStreamObject
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont

src_pdf, persp, out_pdf = sys.argv[1:4]
font_files = sys.argv[4:]

# --- PDF 上の配置（pt）: 元の content stream より
IMG_X, IMG_Y, IMG_W, IMG_H = 0.0, 366.22, 334.4, 227.9      # /Image104
LABEL_RIGHT, LABEL_BASE, LABEL_PT = 312.77, 379.75, 12.0   # 「現地写真」の右端・ベースライン・文字サイズ
OUT_W, OUT_H = 1856, 1266                                   # 元画像 928×633 の2倍
S = OUT_W / IMG_W                                           # px / pt

cmaps = {f: TTFont(f).getBestCmap() for f in font_files}


def font_for(ch, size):
    for f in font_files:
        if ord(ch) in cmaps[f]:
            return ImageFont.truetype(f, size)
    raise SystemExit(f'font has no glyph for {ch!r}')


def draw_text(img_size, text, x, base, size, tracking=0.0, prop_kana=0.0):
    """1文字ずつ描いて（サブセットごとにフォントが分かれるため）マスクを返す"""
    m = Image.new('L', img_size, 0); d = ImageDraw.Draw(m)
    cx = x
    for ch in text:
        f = font_for(ch, size)
        asc = f.getmetrics()[0]
        d.text((cx, base - asc), ch, font=f, fill=255)
        adv = f.getlength(ch)
        if prop_kana and ch in 'パース':
            adv *= (1 - prop_kana)
        cx += adv + tracking
    return m, cx - x


def text_width(text, size, tracking=0.0, prop_kana=0.0):
    w = 0.0
    for ch in text:
        adv = font_for(ch, size).getlength(ch)
        if prop_kana and ch in 'パース':
            adv *= (1 - prop_kana)
        w += adv + tracking
    return w - tracking


# --- パースを元写真と同じ縦横比に切り出す（中央）
im = Image.open(persp).convert('RGB')
W, H = im.size
ar = OUT_W / OUT_H
if W / H > ar:
    cw = round(H * ar); x0 = (W - cw) // 2
    im = im.crop((x0, 0, x0 + cw, H))
else:
    ch_ = round(W / ar); y0 = (H - ch_) // 2
    im = im.crop((0, y0, W, y0 + ch_))
im = im.resize((OUT_W, OUT_H), Image.LANCZOS).convert('RGBA')

# --- 「外観パース」: 黒の極太明朝 + 白いぼかし（他の「内観パース」と同じ体裁）
size = round(LABEL_PT * S)
label = '外観パース'
pk = 0.12                                              # HGP明朝E に寄せて仮名をやや詰める
tw = text_width(label, size, prop_kana=pk)
x = LABEL_RIGHT * S - tw
base = (IMG_Y + IMG_H - LABEL_BASE) * S
mask, _ = draw_text(im.size, label, x, base, size, prop_kana=pk)
glow = mask.filter(ImageFilter.MaxFilter(int(1.5 * S) | 1)).filter(ImageFilter.GaussianBlur(1.4 * S))
glow = glow.point(lambda v: min(255, int(v * 2.2)))
white = Image.new('RGBA', im.size, (255, 255, 255, 0)); white.putalpha(glow.point(lambda v: int(v * 0.96)))
im = Image.alpha_composite(im, white)
black = Image.new('RGBA', im.size, (0, 0, 0, 0)); black.putalpha(mask)
im = Image.alpha_composite(im, black)

# --- 注記（左下・白文字、薄い影）
note = '※掲載の建物パースはイメージです。'
nsize = round(5.6 * S)
nmask, _ = draw_text(im.size, note, 7.0 * S, (IMG_H - 6.0) * S, nsize)
shadow = nmask.filter(ImageFilter.GaussianBlur(0.35 * S)).point(lambda v: int(v * 0.75))
sh = Image.new('RGBA', im.size, (0, 0, 0, 0)); sh.putalpha(shadow)
im = Image.alpha_composite(im, sh)
wt = Image.new('RGBA', im.size, (240, 237, 232, 0)); wt.putalpha(nmask)
im = Image.alpha_composite(im, wt).convert('RGB')
im.save(out_pdf.rsplit('.', 1)[0] + '_slot.png')

# --- PDF を書き換え
r = PdfReader(src_pdf)
w = PdfWriter(clone_from=r)
page = w.pages[0]
done = False
for pim in page.images:
    if pim.name.rsplit('.', 1)[0] == 'Image104':      # リソース名で特定（複製するとオブジェクト番号は変わる）
        pim.replace(im, quality=92)
        done = True
assert done, 'photo image not found'
data = page.get_contents().get_data()
old_txt = b'[<0FB505E203D910C7>] TJ'          # 「現地写真」
old_glow = b'/Image200 Do'                      # その白いぼかし
assert data.count(old_txt) == 1 and data.count(old_glow) == 1
data = data.replace(old_txt, b'[] TJ').replace(old_glow, b'')
st = DecodedStreamObject(); st.set_data(data)
page[NameObject('/Contents')] = w._add_object(st.flate_encode())
w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
with open(out_pdf, 'wb') as fh:
    w.write(fh)
print('saved', out_pdf)
