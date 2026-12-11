#!/usr/bin/env python3
"""現地写真のテイストだけを変える加工（AI・API・ネットワーク不使用。numpy と Pillow のみ）。

建物・外構・周辺の形は動かさず、次の処理だけを行う。
  空の差し替え（色で判定した空の部分だけ）／全体の光の色と明るさ／窓・ガレージ・照明の点灯／
  路面の照り返し／光のにじみ・周辺減光・シャープネス
  CGパースの構図：写真から解いたカメラ（または写真の縦線 frame.verticals）で縦線を垂直に直し、16:9 に切り出す（frame。--keep-frame で元の構図）／
  細かなざらつきをならす／仮置きの物を周りの画素で埋める（remove）／他人の車のナンバーをぼかす（privacy）
  周辺の家・塀・歩道の汚れ・ざらつきをならす（tidy）／周辺の家をうっすらぼかす（soften）／暗い植栽の葉を明るい緑にする（greenery）／ユーザーが指定した電柱・電線だけを消す（poles・wires）
窓や照明の位置は presets.json の photos.<写真>.grade に、写真の幅・高さに対する比率（0〜1）で登録する。
--with foliage,car を付けると、既存の木に葉を付け、ガレージをCGで描き直して高級車を置く（staging.py）。右下の注記は「街並み完成CG」だけ。
--shutter を付けると、同じ物件のシャッター閉の写真（stage.shutter の from）からシャッターの面を切り出し、
開口の四隅（quad_here）に貼る（シャッターを閉めた状態。車は置かない）。端の線は仕上げの構図で地面から垂直に立て、
両端の黒いガイドレールと下端の座板も描く。
新しい写真で見た工事の進捗（階段の色など）は recolor で合わせる（形は変えない）。
日なた・日かげ・濡れ跡でまばらな階段の色は stairs でコンクリートと木の踏板それぞれ1つの色にそろえる。

  python3 render/grade.py --photos 写真のフォルダ --image 1727 --light twilight
  python3 render/grade.py --photos 写真のフォルダ --light all          （登録済みの全写真×全テイスト）
  python3 render/grade.py --photos 写真のフォルダ --light all --with foliage,car --ref   （--ref は compare 用の元写真）
  python3 render/grade.py --photos 写真のフォルダ --image 1726 --light all --with foliage --shutter   （シャッター閉）
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cg_prompt import add_caption, notice  # noqa: E402

# テイストごとの空と色調。色は sRGB の 0〜255。
LOOKS = {
    "twilight": {
        # 日没前後の夕景（自然な色）：上空はくすんだ水色、太陽の側の低い空は金色〜クリーム色。
        # 雲は太陽の側から照らし、縁は金色、陰はやわらかな青灰色（cloud_shade・cloud_absorb・cloud_ambient）
        "sky": [(0.00, (104, 140, 162)), (0.35, (140, 168, 182)), (0.65, (182, 198, 198)), (0.85, (214, 212, 198)),
                (1.00, (234, 220, 190))],
        "sun": (0.2, 0.95, 0.42, (255, 216, 152)), "sun_curve": 1.0,
        "cloud_top": (232, 228, 220), "cloud_low": (248, 216, 170), "cloud_shade": (150, 160, 176),
        "cloud_absorb": 0.25, "cloud_ambient": 0.5, "cloud_cover": 0.44, "cloud_lit": 0.0, "cloud_mix": 1.5,
        "cloud_base": 6, "cloud_stretch": 1.8, "cloud_soft": 0.12, "cloud_res": 2,
        "exposure": 0.92, "tint": (0.99, 0.96, 0.96), "sat": 1.0, "flatten": 0.55,
        "glow": 0.75, "win": 1.1, "garage_gain": 5.0, "garage_fill": 0.24, "lamp": 1.0, "wet": 0.55, "bloom": 0.45,
        "vignette": 0.30, "ambient": (0.010, 0.009, 0.012), "levels": (0.05, 0.86, 0.30), "even_pct": 15, "leaf": 0.7,
    },
    "daylight": {
        "sky": [(0.00, (66, 140, 214)), (0.45, (104, 170, 230)), (0.80, (158, 202, 240)),
                (1.00, (206, 226, 244))],
        "cloud_top": (255, 255, 255), "cloud_low": (236, 241, 248), "cloud_cover": 0.40,
        "cloud_base": 4, "cloud_stretch": 2.2, "cloud_soft": 0.22, "cloud_lit": -0.06, "cloud_core": 0.04,
        "exposure": 1.08, "tint": (1.02, 1.00, 0.98), "sat": 1.0, "flatten": 0.62,
        "levels": (0.02, 0.96, 0.12), "even_pct": 55,
        "glow": 0.22, "win": 0.9, "garage_gain": 2.2, "garage_fill": 0.05, "lamp": 0.15, "wet": 0.0, "bloom": 0.25,
        "vignette": 0.16,
        "ambient": (0.0, 0.0, 0.0),
    },
    "cinematic": {
        "sky": [(0.00, (62, 122, 134)), (0.50, (112, 164, 170)), (0.85, (168, 200, 200)),
                (1.00, (206, 220, 214))],
        "cloud_top": (226, 236, 236), "cloud_low": (236, 240, 234), "cloud_cover": 0.42,
        "cloud_base": 3, "cloud_stretch": 4.5, "cloud_soft": 0.22, "cloud_lit": 0.0, "cloud_core": 0.10,
        "exposure": 0.86, "tint": (0.95, 1.00, 1.03), "sat": 0.72, "flatten": 0.60,
        "levels": (0.04, 0.93, 0.22), "even_pct": 30,
        "glow": 0.55, "win": 1.2, "garage_gain": 3.2, "garage_fill": 0.09, "lamp": 0.45, "wet": 0.30, "bloom": 0.40,
        "vignette": 0.30,
        "ambient": (0.0, 0.004, 0.006), "teal_orange": 0.35, "contrast": 1.18,
    },
}
WARM = np.array([1.00, 0.70, 0.38], np.float32)    # 2700K 前後の電球色（線形）
SPOT = np.array([1.00, 0.70, 0.40], np.float32)
WTS = np.array([0.2126, 0.7152, 0.0722], np.float32)  # 線形の明るさの重み


# ---------- 基本処理 ----------

def lin(a):
    return np.power(np.clip(a, 0, 1), 2.2)


def srgb(a):
    return np.power(np.clip(a, 0, 1), 1 / 2.2)


def _box(a, r, axis):
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def blur(a, sigma):
    """ガウスぼかしの近似（縮小→箱型ぼかし3回→拡大）。a は (H,W) か (H,W,C)。"""
    if sigma < 0.6:
        return a
    h, w = a.shape[:2]
    f = max(1, int(sigma // 6))
    chans = [a] if a.ndim == 2 else [a[..., i] for i in range(a.shape[2])]
    out = []
    for ch in chans:
        small = ch
        if f > 1:
            small = np.asarray(Image.fromarray(ch, "F").resize((max(1, w // f), max(1, h // f)), Image.BOX))
        r = max(1, int(round(sigma / f - 0.5)))
        for _ in range(3):
            small = _box(_box(small, r, 0), r, 1)
        if f > 1:
            small = np.asarray(Image.fromarray(small, "F").resize((w, h), Image.BILINEAR))
        out.append(small)
    return out[0] if a.ndim == 2 else np.stack(out, -1)


def vblur(a, r):
    for _ in range(3):
        a = _box(a, max(1, int(r)), 0)
    return a


def _vrank(a, k, fn):
    r = k // 2
    p = np.pad(a, ((r, r), (0, 0)), mode="edge")
    out = p[0:a.shape[0]].copy()
    for i in range(1, k):
        fn(out, p[i:i + a.shape[0]], out=out)
    return out


def deshadow(rgb, mask, k):
    """電線などの細い影の線を消す。縦方向の「閉じ処理」なので、斜め・水平の細い暗線は消え、
    縦の建築の線（リブの端・サッシ）は残る。mask の範囲だけ。小さな凹凸（質感）は残す。"""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
    closed = _vrank(_vrank(lum, k, np.maximum), k, np.minimum)
    ratio = blur(closed, 3.0) / blur(lum, 3.0)
    ratio = 1 + (ratio - 1) * smooth(1.03, 1.10, ratio)  # 質感による小さな差は無視する
    core = closed / lum
    core = blur((1 + (core - 1) * smooth(1.08, 1.20, core)).astype(np.float32), 0.8)
    ratio = np.clip(np.maximum(ratio, core), 1, 2.5)
    return rgb * (1 + (ratio[..., None] - 1) * mask[..., None])


def _line_response(lum, angles, w):
    """細くまっすぐな暗い線らしさ（半分の解像度）と、向きの候補（度）。"""
    k = max(3, int(w / 220) | 1)
    closed = _vrank(_vrank(lum, k, np.maximum), k, np.minimum)
    th = np.clip(closed - lum, 0, None)
    hh, ww = lum.shape
    small = np.asarray(Image.fromarray(th.astype(np.float32), "F").resize((ww // 2, hh // 2), Image.BOX))
    L = max(9, int(w / 60) | 1)  # 線の方向に平均する（質感の点は消え、線だけが残る）
    degs = np.arange(-85, 91, 5)
    resp = []
    for a in np.radians(degs):
        acc = np.zeros_like(small)
        for t in range(-(L // 2), L // 2 + 1):
            acc += np.roll(np.roll(small, int(round(-t * np.sin(a))), 0), int(round(t * np.cos(a))), 1)
        resp.append(acc / L)
    resp = np.stack(resp)
    ok = (degs >= angles[0]) & (degs <= angles[1])
    return resp[ok].max(0) - np.median(resp, 0)


def _fill_lines(rgb, sub, ms, lum, lines, gx, gy, W, box):
    """line_shadows の fill：線ごとに、帯を縦にずらした所の画素で埋める。ずらす向きは、ほかの線の帯にかからない方。"""
    y0, y1, x0, x1 = box
    hb = 0.9 * W  # 帯の半分の幅（線と直角に）
    bands = [np.abs(gx * np.sin(a) + gy * np.cos(a) - rho) for a, rho in lines]
    for n_, (a, rho) in enumerate(lines):
        sh = int(np.ceil(2 * (hb + 2) / max(abs(np.cos(a)), 0.2))) + 2  # 帯の縦の厚み＋少し
        others = np.zeros_like(lum, bool)
        for k_, b in enumerate(bands):
            if k_ != n_:
                others |= b <= hb + 2
        band = np.clip((hb + 2 - bands[n_]) / 3, 0, 1) * ms
        if band.max() <= 0:
            continue
        best = None
        for dy in (sh, -sh):  # dy>0：上の画素を使う
            src_band = np.roll(band, -dy, 0) > 0  # 使う画素の位置
            bad = (src_band & others).sum() + (src_band & (np.roll(ms, -dy, 0) < 0.5)).sum()
            bad += src_band[-dy:].sum() if dy > 0 else src_band[:-dy].sum()  # 範囲の外（反対側に回り込む所）
            if best is None or bad < best[0]:
                best = (bad, dy)
        dy = best[1]
        src = np.roll(sub, dy, 0)
        Ls = src @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
        Lt = sub @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
        r = blur(Lt, 1.0) / blur(Ls, 2.0)
        dk = Image.fromarray(smooth(0.98, 0.88, r).astype(np.float32), "F").filter(ImageFilter.MaxFilter(5))
        m = band * blur(np.asarray(dk, np.float32), 1.0)
        sub = sub * (1 - m[..., None]) + src * m[..., None]
    rgb = rgb.copy()
    rgb[y0:y1, x0:x1] = sub
    return rgb


def line_shadows(rgb, poly, angles, w, max_lines=10, fill=False):
    """壁に落ちた電線の影を消す。影の線をまっすぐな線として見つけ（ハフ変換）、線に沿って
    断面の暗さ（色ごと）を測り、その分だけ明るさを戻す。質感は割り算なので残る。
    angles：消す線の向きの範囲（度。右上がりが正）。水平の目地や縦のリブ・サッシは範囲の外なので残る。
    fill：縦のフィン・リブが並ぶ面用。線の帯を、すぐ上（または下）の同じ面の画素で埋める（影より暗くない所は触らない）。
    縦にずらすだけなので、フィンの縁は動かない。"""
    h = rgb.shape[0]
    m = poly_mask((h, w), [poly], w * 0.002)
    xs, ys = [q[0] * w for q in poly], [q[1] * h for q in poly]
    x0, x1 = max(0, int(min(xs)) - 8), min(w, int(max(xs)) + 9)
    y0, y1 = max(0, int(min(ys)) - 8), min(h, int(max(ys)) + 9)
    sub = rgb[y0:y1, x0:x1]
    ms = m[y0:y1, x0:x1]
    lum = sub @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
    R = _line_response(lum, angles, w)
    msm = np.asarray(Image.fromarray(ms.astype(np.float32), "F").resize(R.shape[::-1], Image.BOX))
    yy, xx = np.nonzero((R > 0.03) & (msm > 0.99))
    wt = R[yy, xx]
    # ハフ変換：向き a（0.5度刻み）と原点からの距離 rho（半分の解像度で1px刻み）
    degs = np.arange(angles[0], angles[1] + 0.01, 0.5)
    diag = int(np.hypot(*R.shape)) + 2
    acc = np.zeros((len(degs), 2 * diag), np.float32)
    for i, a in enumerate(np.radians(degs)):
        rho = np.round(xx * np.sin(a) + yy * np.cos(a)).astype(int) + diag
        acc[i] = np.bincount(rho, wt, 2 * diag)
    acc = blur(acc, 1.0)
    lines = []
    top = float(acc.max())
    for _ in range(max_lines):
        i, j = np.unravel_index(np.argmax(acc), acc.shape)
        if acc[i, j] < max(0.15 * top, w * 0.0015):  # 弱い（短い・薄い）ものは線とみなさない（誤って拾っても、断面が暗くなければ何もしない）
            break
        lines.append((np.radians(degs[i]), (j - diag) * 2.0))
        acc[max(0, i - 10):i + 11, max(0, j - 12):j + 13] = 0  # 同じ影を少し違う向きで二重に拾わない
    if not lines:
        return rgb
    gy, gx = np.mgrid[0:y1 - y0, 0:x1 - x0].astype(np.float32)
    W = max(4.0, w / 240)  # 影の半分の幅の上限（px）
    D = int(np.ceil(2.6 * W))
    lvl = blur(lum, w / 150)
    inside = np.nonzero(ms > 0.99)
    X, Y, V = gx[inside], gy[inside], (lum / lvl)[inside]
    for n_, (a, rho) in enumerate(lines):  # 向きと位置を、線の芯がいちばん暗くなる所に合わせ直す
        best = None
        for da in np.radians(np.arange(-3, 3.01, 0.25)):
            aa = a + da
            dist = X * np.sin(aa) + Y * np.cos(aa) - rho
            band = np.abs(dist) < 9
            db_, vb = dist[band], V[band]
            for dr in np.arange(-8, 8.01, 0.5):
                on = np.abs(db_ - dr) < 0.7
                if on.sum() < 20:
                    continue
                v = float(vb[on].mean())
                if best is None or v < best[0]:
                    best = (v, aa, rho + dr)
        if best:
            lines[n_] = (best[1], best[2])
    if fill:
        return _fill_lines(rgb, sub, ms, lum, lines, gx, gy, W, (y0, y1, x0, x1))
    # 窓など広く暗い所は測らず、明るくもしない。細い影の芯は縦の閉じ処理で明るくなるので区別できる
    k = max(3, int(w / 220) | 1)
    wall = smooth(0.45, 0.65, _vrank(_vrank(lum, k, np.maximum), k, np.minimum) / lvl)
    for a, rho in lines:
        for _pass in range(2):  # 2回目は、1回目で残ったうすい芯を測り直して消す
            n = np.array([np.sin(a), np.cos(a)], np.float32)
            d = gx * n[0] + gy * n[1] - rho
            s = gx * np.cos(a) - gy * np.sin(a)
            sel = (np.abs(d) <= D) & (ms > 0.5)
            if not sel.any():
                continue
            sb_size = max(6.0, w / 300)
            s0 = s[sel].min()
            sb = ((s[sel] - s0) / sb_size).astype(int)
            nb, nd = sb.max() + 1, 2 * D + 1
            dd = np.arange(nd) - D
            good = wall[sel]
            fs = np.clip((s[sel] - s0) / sb_size - 0.5, 0, nb - 1.001)
            # 写真のゆがみや柱の出で、影は少し曲がり・ずれる：区間ごとに芯（いちばん暗い所）の位置を測ってそろえる
            ker5 = np.ones(5, np.float32)
            i_ = sb * nd + np.round(d[sel]).astype(int) + D
            c0 = np.apply_along_axis(lambda v: np.convolve(v, ker5, "same"), 0, np.bincount(i_, good, nb * nd).reshape(nb, nd))
            l0 = np.apply_along_axis(lambda v: np.convolve(v, ker5, "same"), 0,
                                     np.bincount(i_, (sub[sel] @ np.array([0.2126, 0.7152, 0.0722], np.float32)) * good,
                                                 nb * nd).reshape(nb, nd))
            prof = np.where((np.abs(dd) <= W)[None] & (c0 > 6), l0 / np.maximum(c0, 1e-3), np.inf)
            off = np.where(np.isfinite(prof.min(1)), np.argmin(prof, 1) - D, 0).astype(np.float32)
            off = np.array([np.median(off[max(0, i - 2):i + 3]) for i in range(nb)], np.float32)
            da = d[sel] - np.interp(fs, np.arange(nb), off)
            db = np.clip(np.round(da).astype(int) + D, 0, nd - 1)
            idx = sb * nd + db
            cnt = np.bincount(idx, good, nb * nd).reshape(nb, nd)
            mean = np.stack([np.bincount(idx, sub[sel][:, c] * good, nb * nd).reshape(nb, nd) for c in range(3)], -1)
            ker = np.ones(7, np.float32)  # 線に沿ってならす
            cs = np.apply_along_axis(lambda v: np.convolve(v, ker, "same"), 0, cnt)
            mean = np.stack([np.apply_along_axis(lambda v: np.convolve(v, ker, "same"), 0, mean[..., c]) for c in range(3)], -1)
            mean = mean / np.maximum(cs, 1e-3)[..., None]
            side = (np.abs(dd) >= 1.3 * W)
            refs = []
            for sd in (dd <= -1.3 * W, dd >= 1.3 * W):  # 両側の明るさ（片側ずつ。間は直線でつなぐので、明るさの傾きを影と取り違えない）
                c_ = cs[:, sd].sum(1)
                refs.append(((mean[:, sd] * cs[:, sd, None]).sum(1) / np.maximum(c_, 1e-3)[:, None], c_))
            (rn, cn), (rp, cp) = refs
            rn = np.where((cn > 12)[:, None], rn, rp)
            rp = np.where((cp > 12)[:, None], rp, rn)
            f = np.clip((dd + 1.3 * W) / (2.6 * W), 0, 1)[None, :, None]
            ref = rn[:, None] * (1 - f) + rp[:, None] * f
            ratio = np.clip(mean / np.maximum(ref, 1e-4), 0.15, 1.0)
            ratio[:, side] = 1.0
            ratio = np.where(cs[..., None] > 12, ratio, 1.0)
            # 影が本当にある所だけ直す（芯が両側よりはっきり暗い所）。影の無い所の質感のゆらぎで明るくしない
            core = ratio[:, np.abs(dd) <= W].mean(-1).min(1)
            pw = smooth(0.97, 0.91, core)
            if (pw > 0.5).mean() < 0.3:  # 線のごく一部しか暗くない：影の縁や質感を拾った線なので使わない
                continue
            ratio = 1 - (1 - ratio) * pw[:, None, None]
            pw_s = lambda f_, pw=pw: np.interp(f_, np.arange(nb), pw)  # noqa: E731
            # 画素ごとに、線に沿った位置と線からの距離で、暗さの比を読む
            fd = np.clip(da + D, 0, nd - 1.001)
            i0, j0 = fs.astype(int), fd.astype(int)
            i1, j1 = np.minimum(i0 + 1, nb - 1), np.minimum(j0 + 1, nd - 1)
            ti, tj = (fs - i0)[:, None], (fd - j0)[:, None]
            rr = (ratio[i0, j0] * (1 - ti) * (1 - tj) + ratio[i1, j0] * ti * (1 - tj)
                  + ratio[i0, j1] * (1 - ti) * tj + ratio[i1, j1] * ti * tj)
            sub[sel] = sub[sel] * (1 + (1 / rr - 1) * (ms[sel] * wall[sel])[:, None])
            # 残った細い芯：芯の画素を、線と直角に数px離れた両側の明るさにそろえる（両側の明るさが違う所＝物の縁は触らない）
            on = np.abs(da) <= 2.5
            if on.any():
                py, px = np.nonzero(sel)
                py, px = py[on], px[on]
                sh = max(4.0, W * 0.45)
                wts3 = np.array([0.2126, 0.7152, 0.0722], np.float32)
                Ls = blur(sub @ wts3, 0.6) + 0.004
                hh_, ww_ = Ls.shape

                def at(oy, ox):
                    return Ls[np.clip(np.round(py + oy).astype(int), 0, hh_ - 1), np.clip(np.round(px + ox).astype(int), 0, ww_ - 1)]
                l1, l2 = at(sh * n[1], sh * n[0]), at(-sh * n[1], -sh * n[0])
                ref2 = 0.5 * (l1 + l2)
                same = smooth(1.35, 1.15, np.maximum(l1, l2) / np.minimum(l1, l2))
                g2 = np.clip(ref2 / Ls[py, px], 1.0, 3.0)
                g2 = 1 + (g2 - 1) * smooth(1.04, 1.12, g2) * same * pw_s(fs[on]) * wall[py, px] * ms[py, px]
                sub[py, px] = sub[py, px] * g2[:, None]
    rgb[y0:y1, x0:x1] = sub
    return rgb


def clean_ground(rgb, poly, w, marks=(), level=1.0, grain_k=0.75):
    """道路の汚れ（しみ・補修の跡・落ち葉・ひび）と日なた・日かげ（電線・電柱の影）をならし、
    均一できれいなアスファルトにする。細かな粒は元の写真のものを使う。
    marks は白線の帯（その中の白線だけを残し、かかった影の分だけ明るさをそろえる）。縁石・側溝は poly の外に置く。
    level はそろえる明るさの倍率、grain_k は粒の強さ（近くに大きく写ったアスファルトは上げる）。"""
    h = rgb.shape[0]
    m = poly_mask((h, w), [poly], w * 0.002)
    xs, ys = [q[0] * w for q in poly], [q[1] * h for q in poly]
    pad = int(w * 0.03)
    x0, x1 = max(0, int(min(xs)) - pad), min(w, int(max(xs)) + pad)
    y0, y1 = max(0, int(min(ys)) - pad), min(h, int(max(ys)) + pad)
    sub, ms = rgb[y0:y1, x0:x1], m[y0:y1, x0:x1]
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    Y = sub @ wts + 0.004
    keep = np.zeros_like(Y)
    if marks:
        # 白線：線の向き（横向きに近い）に沿って平均し、上下の両側より明るい所。粒のざらつきに負けない
        band = poly_mask((h, w), list(marks), w * 0.002)[y0:y1, x0:x1]
        Yb = blur(Y, 1.5)
        hi = np.zeros_like(Y)
        L = max(5, int(w * 0.005))
        for deg in (-30, -15, 0, 15, 30):
            dx, dy = np.cos(np.radians(deg)), np.sin(np.radians(deg))
            Yd = np.zeros_like(Yb)
            for t in range(-L, L + 1):
                Yd += np.roll(np.roll(Yb, int(round(t * dy)), 0), int(round(t * dx)), 1)
            Yd /= 2 * L + 1
            for o in (int(w * 0.0075), int(w * 0.015)):
                up = np.pad(Yd, ((o, 0), (0, 0)), mode="edge")[:-o]
                dn = np.pad(Yd, ((0, o), (0, 0)), mode="edge")[o:]
                hi = np.maximum(hi, np.minimum(Yd / up, Yd / dn))
        keep = Image.fromarray((smooth(1.08, 1.2, hi) * band).astype(np.float32), "F").filter(ImageFilter.MaxFilter(5))
        keep = np.clip(blur(np.asarray(keep, np.float32), 1.5), 0, 1) * band
    asp = (1 - keep) * (ms > 0.5)
    # アスファルトの明るさ（縁を保つ）：白線は周りのアスファルトで埋めてから、中央値でならす
    fill = blur(Y * asp, w * 0.004) / (blur(asp, w * 0.004) + 1e-4)
    Yf = np.where(keep > 0.3, fill, Y)
    u8 = Image.fromarray((np.clip(Yf / 1.2, 0, 1) * 255).astype(np.uint8))
    lvl = blur(np.asarray(u8.filter(ImageFilter.MedianFilter(9)), np.float32) / 255 * 1.2 + 0.004, 1.0)
    sel = asp > 0.5
    if sel.sum() < 100:
        return rgb
    target = float(np.percentile(lvl[sel], 60)) * level
    sunny = sel & (lvl > np.median(lvl[sel]))
    col = np.array([np.median((sub[..., c] / Y)[sunny]) for c in range(3)], np.float32)
    col = col / (col @ wts)  # アスファルトの色（明るさ1）
    # 粒：明るさとの比。影の縁のずれ（にじみ）や日かげの雑音で粒が強い所は、日なたの強さまで弱める
    g = np.log(Y / lvl)
    s = np.sqrt(blur(g * g, w * 0.004))
    s_ref = float(np.median(s[sunny]))
    g = g * np.minimum(1.0, s_ref / np.maximum(s, 1e-4))
    grain = np.exp(np.clip(g, -0.18, 0.22) * grain_k)
    asphalt = (target * grain)[..., None] * col  # 色は一様に（日かげの青みを残さない）
    na = blur(asp, w * 0.006)
    shade = np.where(na > 0.05, blur(lvl * asp, w * 0.006) / np.maximum(na, 1e-4), target)  # 白線にかかった影も同じだけ戻す
    lines = sub * np.clip(target / np.maximum(shade, 1e-3), 0.5, 3.0)[..., None]
    res = asphalt * (1 - keep[..., None]) + lines * keep[..., None]
    rgb[y0:y1, x0:x1] = sub * (1 - ms[..., None]) + np.clip(res, 0, 1) * ms[..., None]
    return rgb


def road_flatten(L, mask, w):
    """路面・土間に落ちた日なたと日かげの差（電柱・電線・建物の影）をならす。白線は残す。
    近くの日なたの明るさを基準に、暗い所だけを持ち上げる。"""
    h = L.shape[0]
    lum = L @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.002
    f = 4
    small = Image.fromarray(lum, "F").resize((w // f, h // f), Image.BOX)
    k = max(3, int(w * 0.02 / f) | 1)
    opened = small.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))  # 白線など細い明部を除く
    tiny = opened.resize((w // 16, h // 16), Image.BOX)
    big = max(3, int(w * 0.20 / 16) | 1)
    ref = np.asarray(tiny.filter(ImageFilter.MaxFilter(big)), np.float32)
    ref = blur(ref, big / 2)
    ref = np.asarray(Image.fromarray(ref, "F").resize((w, h), Image.BILINEAR))
    lb = np.asarray(opened.resize((w, h), Image.BILINEAR))
    lb = blur(lb, w * 0.002)
    corr = np.clip(ref / (lb + 1e-4), 1.0, 5.0)
    return L * (1 + (corr[..., None] - 1) * mask[..., None])


def even_panel(L, mask, w, pct=50, vp=None):
    """閉じたシャッターなど、横の目地が並ぶ面の日なた・日かげをならす（L は線形）。
    目地1本分の高さで閉じた明るさを「板の面の明るさ」として割り、pct パーセンタイルの明るさにそろえる。
    模様は目地に沿ってならし（JPEG のブロックと雑音が消える）、暗く沈んでいた所は、
    同じ目地の明るい所の模様を目地に沿って延ばして描き直す。色は面の平均の色に寄せる。
    目地の向きは、わずかな傾きなら自動で測る。斜めから写して目地が1点に集まる面は、
    その消失点 vp（正規化座標）を渡す。"""
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    ys, xs = np.nonzero(mask > 0.5)
    if ys.size < 200:
        return L
    pad = int(w * 0.02)
    y0, y1 = max(0, ys.min() - pad), min(L.shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(L.shape[1], xs.max() + pad + 1)
    sub, ms = L[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    m = (ms > 0.5).astype(np.float32)
    lum = sub @ wts + 1e-4
    # 目地1本分の高さで閉じる（細い暗い目地だけが消え、日なたと日かげの境目はずれない）
    face = _vrank(_vrank(np.where(m > 0, _box(lum, 2, 1), 0), 9, np.maximum), 9, np.minimum)
    illum = np.where(m > 0, blur(face, 1.5), 1) + 1e-4
    lvl = float(np.percentile(illum[m > 0], pct))
    corr = lvl / illum
    tex = np.clip(lum / illum, 0.2, 1.5)
    hh, ww = tex.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    cols = np.arange(ww, dtype=np.float32)
    ok = (m > 0) & (corr < 4)
    # 目地に沿った高さ k：列 x では y = a(x) + k * b(x)
    if vp is not None:
        vx, vy = vp[0] * L.shape[1] - x0, vp[1] * L.shape[0] - y0
        used = np.nonzero(m.any(0))[0]
        xr = float(used[np.argmax(np.abs(vx - used))])  # 消失点から遠い端（目地がいちばん粗い所）を基準にする
        b = (vx - cols) / (vx - xr)
        a = vy * (1 - b)
    else:
        best = (-1.0, 0.0)  # わずかな傾き：並べ直したとき、行ごとの平均がいちばんくっきりする傾き
        if ok.sum() > 500:
            for sl in np.linspace(-0.05, 0.05, 101):
                k = np.round(yy - sl * xx).astype(int) + int(abs(sl) * ww) + 1
                n = np.bincount(k[ok], None, hh + ww // 10 + 4)
                pr = np.where(n > 20, np.bincount(k[ok], tex[ok], n.size) / np.maximum(n, 1), np.nan)
                sc = float(np.nanmean(np.diff(pr) ** 2))
                if sc > best[0]:
                    best = (sc, sl)
        a, b = best[1] * cols, np.ones_like(cols)
    b = np.maximum(b, 0.05)
    kk = (yy - a) / b
    k0 = int(np.floor(kk[m > 0].min())) - 2
    K = int(np.ceil(kk[m > 0].max())) - k0 + 3
    ky = a[None, :] + (np.arange(K, dtype=np.float32)[:, None] + k0) * b[None, :]
    r0 = np.clip(np.floor(ky).astype(int), 0, hh - 1)
    r1 = np.clip(r0 + 1, 0, hh - 1)
    rf = np.clip(ky - np.floor(ky), 0, 1).astype(np.float32)
    inside = (ky >= 0) & (ky <= hh - 1)
    xi = np.arange(ww)[None, :]

    def to_rect(arr):  # 目地が水平に並ぶよう、列ごとに縦にずらして伸ばす
        return np.where(inside, arr[r0, xi] * (1 - rf) + arr[r1, xi] * rf, 0).astype(np.float32)

    kf = kk - k0
    q0 = np.clip(np.floor(kf).astype(int), 0, K - 1)
    q1 = np.clip(q0 + 1, 0, K - 1)
    qf = np.clip(kf - np.floor(kf), 0, 1).astype(np.float32)

    def from_rect(arr):
        return arr[q0, xx.astype(int)] * (1 - qf) + arr[q1, xx.astype(int)] * qf

    rm = to_rect(m)
    rtex = to_rect(tex) * rm

    def along(r):  # 目地に沿ったならし（面の外は数えない）
        return from_rect(_box(rtex, r, 1) / (_box(rm, r, 1) + 1e-6))

    t1 = along(max(2, int(w * 0.004)))
    t2 = along(max(4, int(w * 0.012)))
    t2 = t2 + 0.8 * (t2 - _box(_box(t2, 2, 0), 2, 0))
    a1 = 0.5 + 0.5 * smooth(1.5, 4.0, corr)
    a2 = smooth(5.0, 12.0, corr)
    t = tex * (1 - a1) + t1 * a1
    t = t * (1 - a2) + t2 * a2
    if ok.sum() > 500 and (corr > 2.5).any():
        wt = to_rect(np.where(m > 0, 1 / np.maximum(corr, 1.0) ** 4, 0).astype(np.float32))
        wt = wt / (wt.max(1, keepdims=True) + 1e-12)  # 目地ごとに、いちばん明るい所を手本にする
        rr = rtex * wt
        num, den = np.zeros_like(rr), np.zeros_like(rr)
        for r in (4, 12, 36, 108, 324, 972):  # 近い所ほど重く、遠い所まで届く重み
            c = (2 * r + 1) * r ** -1.5
            num += _box(rr, r, 1) * c
            den += _box(wt, r, 1) * c
        rt = from_rect(np.where(den > 1e-9, num / np.maximum(den, 1e-12), 1.0))
        g1, g2 = (m > 0) & (corr < 2), (m > 0) & (corr > 8)
        lo = _box(_box(rt, 6, 0), 6, 1)
        if g1.sum() > 100 and g2.sum() > 100:  # 延ばした模様は薄くなるので、明るい所の濃さに戻す
            hp = tex - _box(_box(tex, 6, 0), 6, 1)
            gain = float(np.clip(np.std(hp[g1]) / (np.std((rt - lo)[g2]) + 1e-6), 1, 2.5))
            rt = lo + (rt - lo) * (1 + (gain - 1) * smooth(2.5, 8.0, corr))
        a3 = smooth(2.5, 8.0, corr)
        t = t * (1 - a3) + rt * a3
    good = (m > 0) & (corr < 2)
    src = good if good.sum() > 100 else (m > 0)
    col = np.array([np.median((sub[..., c] / lum)[src]) for c in range(3)], np.float32)
    dd = smooth(1.5, 5.0, corr)[..., None]
    chroma = (sub / lum[..., None]) * (1 - dd) * 0.4 + col * (1 - (1 - dd) * 0.4)
    res = chroma * lvl * t[..., None]
    out = L.copy()
    out[y0:y1, x0:x1] = sub * (1 - ms[..., None]) + res * ms[..., None]
    return out


def ground_even(L, mask, w, pct=50):
    """路面・土間の日なたと日かげ（撮影者や建物の影も）を、その範囲の明るさの pct パーセンタイルにそろえる。
    夕景は低め（日なたを日かげ側へ下げる）、青空は中間。白線のような細い明部は残す。
    大きく持ち上げる所は、ノイズと色むらが出ないよう、なめらかにして路面の平均の色に寄せる。"""
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = L @ wts + 1e-4
    m_big = blur(lum, w * 0.02)
    lb = blur(np.minimum(lum, m_big * 1.4), w * 0.0015)  # 白線など、周りより明るい所は基準にしない
    m3 = mask > 0.5
    if not m3.any():
        return L
    lvl = float(np.percentile(lb[m3], pct))
    corr = np.clip(lvl / (lb + 1e-4), 0.05, 20.0)
    near = m3 & (np.abs(lb / lvl - 1) < 0.25)  # 基準の明るさに近い所の色（日かげの青みを持ち込まない）
    src = near if near.sum() > 100 else m3
    col = np.array([np.median(L[..., c][src]) for c in range(3)], np.float32)
    col = col / (col @ wts + 1e-6)  # 路面の平均の色（明るさ1）
    deep = smooth(1.8, 3.5, corr)[..., None]
    lum_s = blur(lum, max(1.0, w / 900))
    mid = L * corr[..., None]
    tint = smooth(1.15, 1.8, corr)[..., None] * 0.85  # 持ち上げた日かげの青みを、路面の色に寄せる
    mid = mid * (1 - tint) + col * (mid @ wts)[..., None] * tint
    res = mid * (1 - deep) + col * (lum_s * corr)[..., None] * deep
    # ほとんど黒くつぶれた影（撮影者の影など）は、同じ路面の日なたの質感で埋める
    black = smooth(3.0, 6.0, corr) * m3
    if black.max() > 0.5:
        h = L.shape[0]
        tex = np.clip(lum / (blur(lum, w * 0.006) + 1e-4), 0.4, 2.0)
        dark_rows = ((corr > 1.5) & m3).sum(1) / np.maximum(m3.sum(1), 1)  # 影がかかっていない行を手本に
        inside = m3.mean(1) > 0.6
        rowmed = np.array([np.median(r[m]) if m.any() else 0 for r, m in zip(lum, m3)], np.float32)
        ref = float(np.median(rowmed[inside & (dark_rows < 0.01)])) if (inside & (dark_rows < 0.01)).any() else 1.0
        flatrow = np.abs(blur(rowmed[:, None], 2.0)[:, 0] / (ref + 1e-6) - 1) < 0.12  # 白線のある行は除く
        good = inside & (dark_rows < 0.01) & flatrow
        good = np.convolve(good.astype(np.float32), np.ones(9) / 9, "same") > 0.99  # 白線の縁も避ける
        runs, start = [], None
        for y, g in enumerate(np.append(good, False)):
            if g and start is None:
                start = y
            if not g and start is not None:
                runs.append((start, y - 1)); start = None
        runs = [r for r in runs if r[1] - r[0] > h * 0.02]
        if runs:
            y0, y1 = max(runs, key=lambda r: r[1])  # いちばん手前（下）の、影のない帯
            y0 = max(y0, y1 - int(h * 0.08))
            band = tex[y0:y1 + 1]
            n = band.shape[0]
            idx = np.arange(h) % (2 * n)
            idx = np.where(idx < n, idx, 2 * n - 1 - idx)  # 折り返して並べ、継ぎ目を目立たせない
            fill = band[idx]
            synth = col * (lvl * fill)[..., None]
            b = np.clip(blur(black.astype(np.float32), w * 0.004) * 3.0, 0, 1)[..., None] * m3[..., None]  # 影の縁（半影）まで覆う
            res = res * (1 - b) + synth * b
    return L * (1 - mask[..., None]) + res * mask[..., None]


def guided(p, r, eps):
    """縁を残してならす（自己ガイドのガイデッドフィルタ）。p は (H,W)。"""
    def bx(a):
        return _box(_box(a, r, 0), r, 1)
    m = bx(p)
    v = bx(p * p) - m * m
    a = v / (v + eps)
    return bx(a) * p + bx(m - a * m)


def _rank2(a, k, fn):
    """縦横 k 画素の最大値／最小値フィルタ（fn は np.maximum か np.minimum）。"""
    return _vrank(_vrank(a, k, fn).T.copy(), k, fn).T.copy()


def remove_pole(rgb, poly, w, side="both"):
    """電柱を、行ごとに左右の画素の折り返しで埋める（both は左右を混ぜる。left / right はその側だけ）。
    電柱の傾きに沿って多角形で囲む。金具・電線の残りは remove_wires で消す。"""
    h = rgb.shape[0]
    y0, y1, x0, x1 = _region(poly, h, w, 12)
    soft = poly_mask((h, w), [poly], w * 0.0008)[y0:y1, x0:x1]
    hard = soft > 0.02
    fill = rgb[y0:y1, x0:x1].copy()
    for r in range(y1 - y0):
        idx = np.flatnonzero(hard[r])
        if not idx.size:
            continue
        a, b = x0 + idx[0] - 1, x0 + idx[-1] + 1
        xs = np.arange(a, b + 1)
        left = rgb[y0 + r, np.clip(2 * a - xs, 0, w - 1)]
        right = rgb[y0 + r, np.clip(2 * b - xs, 0, w - 1)]
        t = {"left": 0.0, "right": 1.0}.get(side, None)
        t = ((xs - a) / max(1, b - a))[:, None] if t is None else t
        fill[r, xs - x0] = left * (1 - t) + right * t
    rgb[y0:y1, x0:x1] = rgb[y0:y1, x0:x1] * (1 - soft[..., None]) + fill * soft[..., None]
    return rgb


def remove_wires(rgb, poly, w, size=0.005, thr=0.25, sky=False):
    """多角形の中の、周りより暗い細い線（電線・電柱の金具）を、周りの写っている画素で埋める。
    size は線の太さの上限（画面幅比）、thr は周りとの明るさの差（対数）。
    sky=True は空だけの所：空の色でない物をすべて空の色で埋める（太さは問わない。屋根の縁は多角形の外に置く）。
    窓枠・目地・枝のある面は、電線に沿って細く囲み、thr を上げる。"""
    h = rgb.shape[0]
    s = max(2.0, size * w)
    k = int(s) * 2 + 1
    y0, y1, x0, x1 = _region(poly, h, w, k * 2)
    sub = rgb[y0:y1, x0:x1]
    ms = poly_mask((h, w), [poly], 1.0)[y0:y1, x0:x1]
    Y = sub @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
    if sky:  # 空はなめらかなので、太い金具まで入る大きさで閉じ、少しでも暗い所と空の色でない所を埋める
        kk = int(w * 0.01) * 2 + 1
        cl = _rank2(_rank2(Y, kk, np.maximum), kk, np.minimum)
        m = np.maximum(smooth(0.03, 0.09, np.log(cl / Y)), 1 - sky_alpha(sub, 9.0)) * ms
        s = w * 0.012
    else:
        cl = _rank2(_rank2(Y, k, np.maximum), k, np.minimum)  # 細い暗い線だけが埋まる
        m = smooth(thr * 0.6, thr, np.log(cl / Y)) * ms
    m = np.asarray(Image.fromarray(m.astype(np.float32), "F").filter(ImageFilter.MaxFilter(5)), np.float32)
    m = np.clip(blur(m, 1.0) * 1.3, 0, 1) * ms
    if sky:  # 多角形の中の空だけから、なめらかな面（2次式）と細かな揺らぎで埋める
        known = ((1 - m) * (ms > 0.99))[..., None]
        hh, ww = Y.shape
        yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        xx, yy = xx / ww, yy / hh
        A = np.stack([np.ones_like(xx), xx, yy, xx * xx, xx * yy, yy * yy], -1)
        sel = known[::4, ::4, 0] > 0.9
        coef = np.linalg.lstsq(A[::4, ::4][sel], sub[::4, ::4][sel], rcond=None)[0]
        fit = (A @ coef).astype(np.float32)
        sup = blur(known[..., 0], s)
        f = fit + blur((sub - fit) * known, s) / np.maximum(sup, 1e-4)[..., None] * smooth(0.05, 0.3, sup)[..., None]
    else:
        known = (1 - m)[..., None] ** 2
        f = blur(sub * known, s) / np.maximum(blur(known, s), 1e-4)
        f2 = blur(sub * known, s * 3) / np.maximum(blur(known, s * 3), 1e-4)
        f = np.where((blur(known[..., 0], s) > 0.2)[..., None], f, f2)
    rgb[y0:y1, x0:x1] = sub * (1 - m[..., None]) + f * m[..., None]
    return rgb


def _offset(a, dx, dy):
    """b[y, x] = a[y + dy, x + dx]（範囲の外は端の値）。"""
    h, w = a.shape[:2]
    return a[np.clip(np.arange(h) + dy, 0, h - 1)][:, np.clip(np.arange(w) + dx, 0, w - 1)]


def _shift(a, dx, dy):
    return np.roll(np.roll(a, dy, 0), dx, 1)


def remove_wire_line(rgb, line, w, band=0.005, size=0.003, thr=0.12, side="both"):
    """壁や手すりの前を通る電線を、線に沿った帯の中だけで消す。line は電線に沿った折れ線。
    線の向きと直角にだけ閉じて埋めるので、電線と向きの違う縦格子・目地・窓枠の縦の線は残る。
    side：left / right はその側の画素だけで埋める（すぐ横に白い見切りや別の色の面があるとき）。"""
    h = rgb.shape[0]
    bp, r = band * w, int(size * w) + 2
    for (ax, ay), (bx, by) in zip(line[:-1], line[1:]):
        p0, p1 = np.array([ax * w, ay * h]), np.array([bx * w, by * h])
        L = float(np.hypot(*(p1 - p0)))
        t = (p1 - p0) / max(L, 1e-6)
        n = np.array([-t[1], t[0]])
        pad = int(bp + 3 * r) + 4
        x0, x1 = max(0, int(min(p0[0], p1[0])) - pad), min(w, int(max(p0[0], p1[0])) + pad)
        y0, y1 = max(0, int(min(p0[1], p1[1])) - pad), min(h, int(max(p0[1], p1[1])) + pad)
        sub = rgb[y0:y1, x0:x1]
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        u = (xx - p0[0]) * t[0] + (yy - p0[1]) * t[1]
        v = (xx - p0[0]) * n[0] + (yy - p0[1]) * n[1]
        bm = smooth(bp, bp - 2, np.abs(v)) * smooth(-r, 0, u) * smooth(L + r, L, u)
        Y = sub @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
        offs = [(int(round(i * n[0])), int(round(i * n[1]))) for i in range(-r, r + 1)]
        mx = Y.copy()
        for dx, dy in offs:
            mx = np.maximum(mx, _shift(Y, dx, dy))
        cl = mx.copy()
        for dx, dy in offs:
            cl = np.minimum(cl, _shift(mx, dx, dy))
        m = smooth(thr * 0.5, thr, np.log(cl / Y)) * bm
        m = np.maximum.reduce([m, _shift(m, *offs[r - 1]), _shift(m, *offs[r + 1])])
        m = np.clip(blur(m, 0.8) * 1.2, 0, 1) * (bm > 0.01)
        d = r + 1
        dx, dy = int(round(d * n[0])), int(round(d * n[1]))
        A, B = _shift(sub, dx, dy), _shift(sub, -dx, -dy)  # A は p − d·n、B は p + d·n の画素
        if side == "both":
            kA, kB = _shift(1 - m, dx, dy)[..., None], _shift(1 - m, -dx, -dy)[..., None]
            f = (A * kA + B * kB) / np.maximum(kA + kB, 1e-3)
        else:
            f = B if (side == "left") == (n[0] < 0) else A
        rgb[y0:y1, x0:x1] = sub * (1 - m[..., None]) + f * m[..., None]
    return rgb


def leaf_mask(rgb, poly, w):
    """多角形の中の葉（緑・紅葉の色の所と、逆光で暗くつぶれた所）を 0〜1 で出す。
    空のすき間・明るい壁・日かげの灰色の壁（青みのある無彩色）は入らない。"""
    h = rgb.shape[0]
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / (mx + 0.02)
    green = smooth(-0.01, 0.03, g - np.maximum(r, b))
    autumn = smooth(0.05, 0.12, r - g) * smooth(0.30, 0.45, sat)  # 紅葉（ベージュの壁・れんがは入らない濃さ）
    dark = 1 - smooth(0.08, 0.18, lum)
    m = np.maximum(np.maximum(green, autumn), dark) * (1 - sky_alpha(rgb, 9.0))
    return blur(m * poly_mask((h, w), [poly], w * 0.003), 1.0)


def brighten_leaves(base, rgb, poly, w, look, lift=0.45, sat=1.2, tint=0.5):
    """植栽の葉を明るく、みずみずしい色にする（線形の base に掛ける）。見た目の明るさ（ガンマ）で暗い葉ほど
    持ち上げ（lift。0.45 で、暗い葉はおよそ2〜3倍の明るさに見える。夕景は look の leaf で弱める）、色を少し濃くし（sat）、
    暗くて色の出ない葉は、同じ木の日なたの葉の色（元写真の色にテイストの色味を掛けたもの）に寄せる（tint）。
    テイストの環境光（夕景の青み）は持ち上げない。形は変えない。"""
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    m = leaf_mask(rgb, poly, w)
    sel = m > 0.5
    if not sel.any():
        return base
    amb = np.array(look.get("ambient", (0, 0, 0)), np.float32)
    b0 = np.clip(base - amb, 0, None)
    Y = b0 @ wts + 1e-4
    lift = lift * look.get("leaf", 1.0)
    yp, top = Y ** (1 / 2.2), 0.85
    yp2 = np.where(yp < top, top * (np.minimum(yp, top) / top) ** (1 - lift), yp)
    gain = np.clip((yp2 / yp) ** 2.2, 1.0, 12.0)
    ratio = b0 / Y[..., None]  # 色（明るさ 1 あたり）
    L = lin(rgb)
    lum = rgb @ wts
    lit = sel & (lum > np.median(lum[sel])) & (rgb[..., 1] > rgb[..., 0])
    if lit.sum() > 50:  # 日なたの葉の色。暗い葉ほど強くそれに寄せる
        tgt = np.median(L[lit] / (L[lit] @ wts + 1e-4)[:, None], 0) * np.array(look["tint"], np.float32)
        tgt = tgt / float(tgt @ wts)
        dk = (0.3 + 0.7 * (1 - smooth(0.06, 0.18, lum)))[..., None] * tint
        ratio = ratio * (1 - dk) + tgt * dk
    ratio = 1 + (ratio - 1) * sat
    new = np.clip(ratio, 0, None) * (Y * gain)[..., None] + amb
    return base * (1 - m[..., None]) + new * m[..., None]


def _region(poly, h, w, pad):
    xs, ys = [q[0] * w for q in poly], [q[1] * h for q in poly]
    return (max(0, int(min(ys)) - pad), min(h, int(max(ys)) + pad), max(0, int(min(xs)) - pad), min(w, int(max(xs)) + pad))


def _gauss(a, sigma):
    """小さな半径の正確なガウスぼかし（縦・横に分け、ずらした画素を重みを付けて足す）。"""
    r = max(1, int(np.ceil(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2).astype(np.float32)
    k /= k.sum()
    for axis in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (r, r)
        p = np.pad(a, pad, mode="edge")
        n = a.shape[axis]
        a = sum(kk * np.take(p, np.arange(i, i + n), axis=axis) for i, kk in enumerate(k))
    return a


def soften(arrs, poly, w, sigma=1.0, keep=()):
    """周辺の家を、わかるかわからないかくらいにうっすらぼかす（浅い被写界深度のように）。
    範囲の中の画素だけで平均するので、物件の色はにじまない。範囲の縁は内側でなだらかにつなぐ。
    sigma は 2400 幅のときの画素数（既定 1.0）。keep は範囲から除く所（物件の木など）。arrs をその場で書き換える。"""
    h = arrs[0].shape[0]
    s = sigma * w / 2400
    y0, y1, x0, x1 = _region(poly, h, w, int(6 * s) + 2)
    m = poly_mask((h, w), [poly], 0)[y0:y1, x0:x1]
    if keep:
        m = m * (1 - poly_mask((h, w), keep, 0)[y0:y1, x0:x1])
    den = _gauss(m, s)[..., None] + 1e-6
    a = (m * smooth(0.5, 1.0, _gauss(m, s * 2)))[..., None]
    for arr in arrs:  # 明るさの見え方に近い空間で平均する（葉のすき間の空が玉ボケのように広がらない）
        reg = arr[y0:y1, x0:x1]
        b = (_gauss(np.sqrt(np.clip(reg, 0, None)) * m[..., None], s) / den) ** 2
        arr[y0:y1, x0:x1] = reg + (b - reg) * a


def tidy_surface(rgb, poly, w, k=1.0, bright=False, keep=(), size=1.0, masked=False, tol=0.3, sky_sat=0.10, relief=(0.0, 0.0)):
    """周辺の家・塀・歩道などの面をCGらしく整える：しみ・雨だれ・汚れ・ざらつきを消して面を均一にする
    （k＝1 で中くらい、1.3 でモルタルの塀、2 で吹き付け・ジョリパットの深い凹凸まで。細かな質感は少し残す）。
    形・色・素材の種類は変えない。縁・目地・窓・電線・電柱など、まわりとの差が大きい所は元のまま残す。
    葉（緑・紅葉）と空の画素、keep の多角形の中は触らない。
    bright：壁に落ちた日だまり・窓の反射の、まわりより明るく暖かい斑もならす（白い樋や窓の映り込みは残す）。
    size：ならす凹凸の大きさ（1 で吹き付けの粒ほど。左官の波模様のような大きなうねりは 2〜3）。
    masked：細い面（縦のフィンの間など）用。まわりの壁の明るさから大きく外れる画素（スリット窓・影の側面・ガラス）を
    平均に入れずにならし、それらの画素は元のまま残す（tol：壁とみなす明るさの差。対数で 0.3 ほど）。
    sky_sat：葉・空とみなす色の鮮やかさの下限（物件の外壁は 0.35：空を映した青みのある暗い壁のくぼみを、空と取り違えない）。
    relief：ならして消えた分のうち、元に戻す割合（うねり, 細かな粒）。素材の質感を残すため（物件の外壁は既定で 0.35, 0.85：うねりは3割ほどに抑え、左官の細かな粒はほぼ残す）。"""
    h = rgb.shape[0]
    y0, y1, x0, x1 = _region(poly, h, w, int(w * 0.012))
    ms = poly_mask((h, w), [poly], w * 0.002)[y0:y1, x0:x1]
    if keep:
        ms = ms * (1 - poly_mask((h, w), list(keep), w * 0.002)[y0:y1, x0:x1])
    sub = rgb[y0:y1, x0:x1]
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    r_, g_, b_ = sub[..., 0], sub[..., 1], sub[..., 2]
    mx, mn = sub.max(-1), sub.min(-1)
    sat = (mx - mn) / (mx + 0.02)
    leaf = ((g_ > r_ * 1.03) & (g_ > b_ * 1.03)) | (r_ > g_ * 1.35)
    sky = (b_ > r_ * 1.25) & (b_ > g_ * 1.04)
    nat = (smooth(sky_sat, sky_sat + 0.12, sat) * (leaf | sky)).astype(np.float32)
    nat = blur(np.asarray(Image.fromarray(nat, "F").filter(ImageFilter.MaxFilter(5)), np.float32), 1.5)
    # 明るさだけをならす（色は元の画素のまま。縁で色がずれない）。強い縁は残し、しみ・雨だれ・塗りのむらは消し、
    # 吹き付け・リシンなどの粗い凹凸は弱め、細かな質感は半分ほど残す
    Y = sub @ wts + 0.004
    r = max(3, int(w / 220 * size))
    wall = None
    if masked:  # 壁の明るさに近い画素だけで平均する
        lr = np.log(Y)
        m0 = np.ones_like(Y)
        for tl in (tol * 2, tol):
            ref = blur(lr * m0, r * 2) / (blur(m0, r * 2) + 1e-6)
            m0 = smooth(tl * 1.5, tl, np.abs(lr - ref)).astype(np.float32)
        # 外れる画素のうち、小さな点（凹凸のくぼみの影）は壁とみなす：開く処理で細い点を消す
        kk = max(3, int(w / 480) | 1)
        wall = 1 - _rank2(_rank2(1 - m0, kk, np.minimum), kk + 4, np.maximum)  # スリットの縁の数画素も元のまま
        base = blur(Y * wall, r * 0.5) / (blur(wall, r * 0.5) + 1e-6)
    else:
        base = guided(Y, r, (0.09 * k) ** 2)
    det = Y - base
    lo = blur(det, 2.5)
    Yo = base + lo * max(0.0, 1 - 0.85 * k) + (det - lo) * max(0.15, 1 - 0.5 * k)
    # 元との差がとても大きい所（電線・電柱・窓の縁・手すりなど）は元のまま。
    # k が 1.3 を超えると（吹き付け・ジョリパットの深い凹凸をならす強さ）、残す差の目安も上げる
    if relief[0] or relief[1]:  # 消した凹凸の一部を戻す：うねりは弱く、細かな粒は多めに（質感を残す）
        D = Y - Yo
        Dl = blur(D, max(1.0, w / 1600))
        Yo = Yo + Dl * relief[0] + (D - Dl) * relief[1]
    dif = np.abs(np.log(np.maximum(Yo, 1e-3) / Y))
    ex = max(0.0, k - 1.3)
    hold = smooth(0.35 + 0.5 * ex, 0.60 + 0.7 * ex, dif)
    Yo = Yo * (1 - hold) + Y * hold
    if wall is not None:
        Yo = Y + (Yo - Y) * wall
    out = sub * (Yo / Y)[..., None]
    if bright:  # 日だまり・反射：まわりより暖かく明るい斑を、斑を除いたまわりの壁の明るさと色にそろえる（細かな質感は残す）
        q = 4
        Yb = blur(Yo, 2.0)
        wm = blur(sub[..., 0] - sub[..., 2], 2.0) / blur(Y, 2.0)  # 暖かさ
        inside = (ms > 0.5) & (nat < 0.5)
        wfill = np.where(inside, wm, float(np.median(wm[inside])))[::q, ::q]
        u8 = Image.fromarray((np.clip(wfill + 0.5, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(41))
        wmed = blur(np.asarray(u8.resize(sub.shape[1::-1], Image.BILINEAR), np.float32) / 255 - 0.5, 3.0)
        patch = smooth(0.025, 0.06, wm - wmed)
        okm = ms * (1 - patch) * (1 - nat)
        sg = w * 0.012
        den = blur(okm, sg) + 1e-4
        lvl = blur(Yb * okm, sg) / den
        chroma = blur(out * okm[..., None], sg) / (blur(Yb * okm, sg)[..., None] + 1e-4)  # 斑を除いた壁の色（明るさ1）
        pw = patch * smooth(1.02, 1.10, Yb / np.maximum(lvl, 1e-3))
        pw = blur(np.asarray(Image.fromarray(pw.astype(np.float32), "F").filter(ImageFilter.MaxFilter(13)), np.float32), 3.0)
        pw = pw * smooth(0.70, 0.88, Yb / np.maximum(lvl, 1e-3)) * smooth(-0.06, -0.02, wm - wmed)  # 窓枠・ガラスなどは残す
        # 細かな質感：段差を残す中央値との比（斑の縁や中の桟の影は、細かな質感とみなさない）
        md = np.asarray(Image.fromarray((np.clip(Yo / 1.2, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5)),
                        np.float32) / 255 * 1.2 + 0.004
        grain = np.clip(Yo / md, 0.95, 1.05)
        rep = (lvl * grain)[..., None] * chroma
        out = out * (1 - pw[..., None]) + rep * pw[..., None]
    m = (ms * (1 - nat))[..., None]
    rgb = rgb.copy()
    rgb[y0:y1, x0:x1] = sub * (1 - m) + np.clip(out, 0, 1) * m
    return rgb


def _maxf(m, k):
    """真偽の面を k 画素の四角で太らせる"""
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(k)), np.uint8) > 127


def _shift_fill(out, band, ok, pref, w):
    """影の縁の帯を、帯の外の画素で埋める。写す所は区画ごとに、ずらすと帯のまわりの目地が最もよく重なる向きと距離を探す
    （舗装の目地の繰り返しの1つ分ずらすので、目地が帯を越えて続き、縁の線が残らない）。pref（日なた）から写すのを優先する。"""
    H, W = band.shape
    rmax, tile = max(12, int(w * 0.0125)), max(48, int(w * 0.04))
    Yo = out @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 0.004
    hp = np.log(Yo) - np.log(blur(Yo, 2.5))  # 目地の模様（明るさの差は見ない）
    ring = _maxf(band, 2 * (rmax // 2) + 1) & ok
    cand = [(dy, dx) for dy in range(-rmax, rmax + 1) for dx in range(-rmax, rmax + 1) if 4 <= np.hypot(dy, dx) <= rmax]

    def valid(yy, xx, m):
        g = (yy >= 0) & (yy < H) & (xx >= 0) & (xx < W)
        g[g] = m[yy[g], xx[g]]
        return g

    acc, wsum = np.zeros((H, W, 3), np.float32), np.zeros((H, W), np.float32)
    for ty in range(0, H, tile // 2):
        for tx in range(0, W, tile // 2):
            sl = (slice(ty, ty + tile), slice(tx, tx + tile))
            by, bx = np.nonzero(band[sl])
            qy, qx = np.nonzero(ring[sl])
            if len(by) < 10 or len(qy) < 30:
                continue
            by, bx, qy, qx = by + ty, bx + tx, qy + ty, qx + tx
            sc = []
            for dy, dx in cand:
                cov = valid(by + dy, bx + dx, pref).mean()
                if cov < 0.3:
                    continue
                g = valid(qy + dy, qx + dx, ok)
                if g.sum() < 20:
                    continue
                e = float(np.mean((hp[qy[g], qx[g]] - hp[qy[g] + dy, qx[g] + dx]) ** 2))
                sc.append((e * (1 + 0.004 * np.hypot(dy, dx)) / (0.5 + cov), dy, dx))
            if not sc:
                continue
            sc = sorted(sc)
            # 区画は半分ずつ重ね、中心ほど重く混ぜる
            wy = 1 - np.abs((by - ty + 0.5) / tile * 2 - 1)
            wx = 1 - np.abs((bx - tx + 0.5) / tile * 2 - 1)
            wgt = np.clip(wy * wx, 1e-3, None)
            todo = np.ones(len(by), bool)
            for i, (e, dy, dx) in enumerate(sc[:8] + sc[:8] + sc[8:]):  # 日なたから写せない画素は、影の側（明るくした所）から
                g = todo & valid(by + dy, bx + dx, pref if i < min(8, len(sc)) else ok)
                if g.any():
                    np.add.at(acc, (by[g], bx[g]), out[by[g] + dy, bx[g] + dx] * wgt[g, None])
                    np.add.at(wsum, (by[g], bx[g]), wgt[g])
                    todo &= ~g
                if not todo.any():
                    break
    hit = wsum > 0
    res = out.copy()
    res[hit] = acc[hit] / wsum[hit][:, None]
    return res, hit


def relight_shade(rgb, poly, w, level=1.0):
    """土間・歩道に落ちたはっきりした影（建物の影）を、日なたと同じ明るさと色に戻す。
    目地などの細い線は影とみなさない（閉じ処理で消してから影を判定）。明るさの倍率は場所ごと（影は縁の近くほど空の光で明るい）で、
    縁のすぐ両側の明るさをそろえる（level：縁の日なたに対する明るさ）。影の縁の帯（半影・カメラのシャープ処理の縁取り・細い影の先）は、
    目地の繰り返しの分ずらした帯の外の画素で埋めるので、縁に線が残らない。"""
    h = rgb.shape[0]
    y0, y1, x0, x1 = _region(poly, h, w, int(w * 0.01))
    ms = poly_mask((h, w), [poly], w * 0.002)[y0:y1, x0:x1]
    sub = rgb[y0:y1, x0:x1]
    wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
    Y = sub @ wts + 0.004
    lg = np.log(Y)
    u8 = Image.fromarray((np.clip((lg + 6) / 6, 0, 1) * 255).astype(np.uint8))
    k = max(5, int(w / 400) | 1)
    cl = np.asarray(u8.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)), np.float32) / 255 * 6 - 6
    cl = blur(cl, 1.5)
    sel = ms > 0.5
    if sel.sum() < 200:
        return rgb
    lo, hi = np.percentile(cl[sel], 15), np.percentile(cl[sel], 85)
    if hi - lo < 0.25:  # 影がない
        return rgb
    t = (lo + hi) / 2
    sh0 = blur(smooth(t + 0.08, t - 0.08, cl), 1.2)  # 影の割合（範囲の縁で切る前）
    sh = sh0 * ms
    sun, shade = sel & (sh < 0.1), sel & (sh > 0.9)
    if sun.sum() < 50 or shade.sum() < 50:
        return rgb
    Yl = np.log(blur(Y, 2.0))

    def near_mean(m, s):  # m の画素だけで平均した、場所ごとの明るさ（対数）
        m = m.astype(np.float32)
        g = float(Yl[m > 0].mean())
        return (blur(Yl * m, s) + 0.02 * g) / (blur(m, s) + 0.02)
    D = np.clip(near_mean(sun, w * 0.03) - near_mean(shade, w * 0.003), 0, None)
    col = np.array([np.median((sub[..., c] / Y)[sun]) for c in range(3)], np.float32)  # 日なたの色（明るさ1）
    Yd = guided(Y, 1, 2e-5)  # 影の中の暗い雑音を、明るくする前に少しならす（目地は残す）
    Yb = Y * (1 - sh) + Yd * sh
    chroma = (sub / Y[..., None]) * (1 - sh[..., None]) + col * sh[..., None]
    out = (Yb * np.exp(sh * D))[..., None] * chroma
    # 目地・石の細かな濃淡を日なたにそろえる（写真は暗い所の濃淡を強めて写すので、明るくすると影だった所だけざらつく）
    Yo = out @ wts + 0.004
    det = np.log(Yo) - np.log(blur(Yo, 3.0))
    cs, cd = sel & (sh < 0.02), sel & (sh > 0.98)
    if cs.sum() > 50 and cd.sum() > 50:
        c = float(np.clip(det[cs].std() / max(det[cd].std(), 1e-4), 0.4, 1.0))
        out = out * np.exp(det * (c - 1) * sh)[..., None]
    # 縁の帯：影の判定が切り替わる所を両側に bw 画素ずつ広げる
    k2 = 2 * max(2, round(4 * w / 2400)) + 1
    band = _maxf((sh0 > 0.03) & (sh0 < 0.97), k2) & (ms > 0.3)
    # 帯のすぐ外の両側の明るさをそろえる（明るくした影が日なたより暗い・明るいと、縁が段差に見える）
    ring = _maxf(band, k2 + 6) & ~band & sel
    Yo = out @ wts + 0.004
    a_sun, a_sh = ring & (sh < 0.5), ring & (sh >= 0.5)
    r = float(np.median(Yo[a_sun]) / np.median(Yo[a_sh])) if a_sun.sum() > 50 and a_sh.sum() > 50 else 1.0
    out = out * np.exp(sh * np.log(np.clip(r, 0.5, 2.0) * level))[..., None]
    # 帯につながって残った暗い所（判定より細い影の先・小石の影）も帯に入れる
    Yo = out @ wts + 0.004
    lsun = np.exp(near_mean(sun & ~band, w * 0.01))
    dark = sel & ((blur(Yo, 1.0) < 0.68 * lsun) | (Yo < 0.45 * lsun))
    grow = band.copy()
    for _ in range(int(w * 0.3)):
        nxt = _maxf(grow, 3) & (dark | band)
        if (nxt == grow).all():
            break
        grow = nxt
    band = band | (_maxf(grow & ~band, 5) & (ms > 0.3))
    ok = sel & ~band
    filled, hit = _shift_fill(out, band, ok, ok & (sh0 < 0.1), w)
    fb = blur((band & hit).astype(np.float32), 0.6)[..., None]
    out = out * (1 - fb) + filled * fb
    rgb = rgb.copy()
    rgb[y0:y1, x0:x1] = np.clip(sub * (1 - ms[..., None]) + out * ms[..., None], 0, 1)
    return rgb


def clean(rgb, cfg):
    """ユーザーが指定した電柱・電線と、仮置きの物（コーン・ホースなど）をとなりの画素で埋め、
    他人の車のナンバーとエンブレムをぼかす。
    remove の from：up / down / left / right はその側の折り返し、[dx, dy] はずらした所から写す。"""
    h, w = rgb.shape[:2]
    for item in cfg.get("poles", []):  # ユーザーが消すと指定した電柱
        rgb = remove_pole(rgb, item["poly"], w, item.get("from", "both"))
    for item in cfg.get("wires", []):  # ユーザーが消すと指定した電線（電柱の金具も）
        if "line" in item:  # 壁の前を通る電線：線に沿った帯の中だけ
            rgb = remove_wire_line(rgb, item["line"], w, item.get("band", 0.005), item.get("size", 0.003),
                                   item.get("thr", 0.12), item.get("side", "both"))
        else:
            rgb = remove_wires(rgb, item["poly"], w, item.get("size", 0.005), item.get("thr", 0.25), item.get("sky", False))
    for item in cfg.get("remove", []):
        poly = item["poly"]
        x0, x1 = max(0, int(min(q[0] for q in poly) * w) - 3), min(w, int(max(q[0] for q in poly) * w) + 4)
        y0, y1 = max(0, int(min(q[1] for q in poly) * h) - 3), min(h, int(max(q[1] for q in poly) * h) + 4)
        ys, xs = np.mgrid[y0:y1, x0:x1]
        side = item.get("from", "up")
        if isinstance(side, list):  # 縁の向きに沿ってずらした所から写す
            xs, ys = xs + int(round(side[0] * w)), ys + int(round(side[1] * h))
        elif side == "up":
            ys = 2 * y0 - 1 - ys
        elif side == "down":
            ys = 2 * y1 - 1 - ys
        elif side == "left":
            xs = 2 * x0 - 1 - xs
        else:
            xs = 2 * x1 - 1 - xs
        fill = rgb[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)]
        m = poly_mask((h, w), [poly], w * 0.0012)[y0:y1, x0:x1, None]
        if item.get("dark_only"):  # 影だけを埋める：写す先より明るい物（影にかかった小枝など）は元のまま
            wts = np.array([0.2126, 0.7152, 0.0722], np.float32)
            r = blur(rgb[y0:y1, x0:x1] @ wts + 0.004, 1.0) / blur(fill @ wts + 0.004, 2.0)
            dk = Image.fromarray(smooth(0.95, 0.86, r).astype(np.float32), "F").filter(ImageFilter.MaxFilter(5))
            m = m * blur(np.asarray(dk, np.float32), 1.0)[..., None]
        rgb[y0:y1, x0:x1] = rgb[y0:y1, x0:x1] * (1 - m) + fill * m
    for item in cfg.get("ground_clean", []):  # 道路の汚れと影をならす（白線の帯 marks は残す）
        rgb = clean_ground(rgb, item["poly"], w, item.get("marks", ()), item.get("level", 1.0), item.get("grain", 0.75))
    for item in cfg.get("shade", []):  # 土間・歩道の建物の影
        rgb = relight_shade(rgb, item["poly"], w, item.get("level", 1.0))
    for item in cfg.get("tidy", []):  # 周辺の家・塀・歩道の面をCGらしく整える
        rgb = tidy_surface(rgb, item["poly"], w, item.get("k", 1.0), item.get("bright", False), item.get("keep", ()))
    for poly in cfg.get("privacy", []):
        m = poly_mask((h, w), [poly], w * 0.002)[..., None]
        rgb = rgb * (1 - m) + blur(rgb, w * 0.005) * m
    return rgb


def sample(img, xs, ys):
    """双線形の読み出し（xs, ys は画素の座標。範囲外は端の色）。"""
    h, w = img.shape[:2]
    xs = np.clip(xs, 0, w - 1.001)
    ys = np.clip(ys, 0, h - 1.001)
    x0, y0 = xs.astype(int), ys.astype(int)
    fx, fy = (xs - x0)[..., None].astype(np.float32), (ys - y0)[..., None].astype(np.float32)
    top = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    bot = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return (top * (1 - fy) + bot * fy).astype(np.float32)


def _frame_h(w, h, cfg):
    """縦線を垂直にする補正の射影変換（補正後の画面 → 元の写真。3×3）。"""
    fr = cfg.get("frame", {})
    camspec = cfg.get("stage", {}).get("camera")
    f = np.hypot(w, h) * fr.get("f35", camspec["f35"] if camspec else 14) / 43.27
    pitch, roll = fr.get("pitch"), fr.get("roll", 0.0)
    if fr.get("verticals"):  # 写真の縦線（[上の点, 下の点]。比率）が集まる点から、あおりと傾きを求める
        ls = [np.cross([x0 * w, y0 * h, 1.0], [x1 * w, y1 * h, 1.0]) for (x0, y0), (x1, y1) in fr["verticals"]]
        vp = np.linalg.svd(np.array([q / np.hypot(q[0], q[1]) for q in ls]))[2][-1]
        d = np.array([(vp[0] - w / 2 * vp[2]) / f, (vp[1] - h / 2 * vp[2]) / f, vp[2]])
        d = d / np.linalg.norm(d) * np.sign(d[1])
        pitch, roll = np.degrees(np.arcsin(d[2])), np.degrees(np.arctan2(-d[0], d[1]))
    elif pitch is None and camspec:
        import staging
        cam, _ = staging.solve_camera(w, h, camspec)
        f, fwd = cam.f, cam.R[2]
        pitch = np.degrees(np.arcsin(-fwd[1]))
    pitch = np.radians(pitch or 0.0)
    roll = np.radians(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])   # 水平のカメラ → 元のカメラ
    cr, sr = np.cos(roll), np.sin(roll)
    Rx = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]]) @ Rx
    q = Rx.T @ np.array([0, 0, 1.0])
    cx2, cy2 = w / 2 - f * q[0] / q[2], h / 2 - f * q[1] / q[2]   # 元の画面の中心が、補正後も中心に来るように
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]])
    K2i = np.linalg.inv(np.array([[f, 0, cx2], [0, f, cy2], [0, 0, 1]]))
    return K @ Rx @ K2i


def plumb_vp(w, h, cfg):
    """補正の後に垂直になる線が、元の写真で集まる点（同次座標。無限遠なら最後が 0）。"""
    return _frame_h(w, h, cfg) @ np.array([0.0, 1.0, 0.0])


def _plumb(top, bot, vp):
    """辺（上の点・下の点）を、補正の後に垂直になる向きに直す。辺の中点を通し、上下の高さはそのまま。"""
    m = (np.asarray(top, float) + np.asarray(bot, float)) / 2
    d = vp[:2] - m * vp[2]
    d = d / d[1]
    return m + d * (top[1] - m[1]), m + d * (bot[1] - m[1])


def reframe_map(w, h, cfg):
    """縦線を垂直にし（あおりの補正。シフトレンズと同じ）、16:9 に切り出す写像。
    戻り値：出力の (幅, 高さ) と、出力の各画素が元の写真のどこを読むか（xs, ys）。"""
    fr = cfg.get("frame", {})
    Hm = _frame_h(w, h, cfg)
    W, H = w, int(round(w * 9 / 16))
    zoom = fr.get("zoom", 1.0)

    def grid(z, step=1):
        cw = w / z
        ch = cw * 9 / 16
        left = (w - cw) * fr.get("x", 0.5)
        top = (h - ch) * fr.get("y", 0.3)
        u, v = np.meshgrid(np.arange(0, W, step) + 0.5, np.arange(0, H, step) + 0.5)
        P = np.stack([left + u / W * cw, top + v / H * ch, np.ones_like(u)], -1) @ Hm.T
        return P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]

    for _ in range(40):  # 補正で欠けた隅が入らないところまで寄る
        xs, ys = grid(zoom, 16)
        if (xs >= 0).all() and (xs <= w - 1).all() and (ys >= 0).all() and (ys <= h - 1).all():
            break
        zoom *= 1.01
    xs, ys = grid(zoom)
    return (W, H), xs.astype(np.float32), ys.astype(np.float32)


def _homography(src, dst):
    """4組の点から射影変換（3×3）を求める。"""
    A, b = [], []
    for (x, y), (X, Y) in zip(src, dst):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
        b += [X, Y]
    return np.append(np.linalg.solve(np.array(A, float), np.array(b, float)), 1).reshape(3, 3)


def shutter_texture(src, quad, ref, pct=35, width=1200, aspect=2.24 / 6.0):
    """同じ物件のシャッター閉の写真から、シャッターの面を切り出す。差し込んだ日と日かげをならし（even_panel）、
    正面から見た長方形にする。quad：シャッターの四隅（左上・右上・右下・左下。画面の比率）。
    ref：明るさの基準にする面（シャッターの横の門柱のタイルなど。同じ軒の下で光の当たり方が近い所）。
    戻り値：(テクスチャ（線形）, 基準の面に対するシャッターの明るさの比)。"""
    L = lin(np.asarray(src, np.float32) / 255)
    h, w = L.shape[:2]
    lum_ref = float(np.median((L @ WTS)[poly_mask((h, w), [ref], 0) > 0.5]))
    L = even_panel(L, poly_mask((h, w), [quad], w * 0.001), w, pct)
    th, ss = int(round(width * aspect)), 2
    u, v = np.meshgrid((np.arange(width * ss) + 0.5) / (width * ss), (np.arange(th * ss) + 0.5) / (th * ss))
    Hm = _homography([(0, 0), (1, 0), (1, 1), (0, 1)], [(x * w, y * h) for x, y in quad])
    P = np.stack([u, v, np.ones_like(u)], -1) @ Hm.T
    tex = sample(L, P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]).reshape(th, ss, width, ss, 3).mean((1, 3))
    return tex, float(np.median(tex @ WTS)) / lum_ref


def place_shutter(rgb, sh, cam, clip_poly, vp=None):
    """閉じたシャッターを開口に貼る。明るさは基準の面（ref_here。切り出した写真の ref と同じ物）との比で合わせ、
    上の方は軒の陰（top_shade）で少し暗くする。
    quad_here（開口の四隅：左上・右上・右下・左下。元の写真の比率。両端のガイドレールの外側と、床の線）があれば、
    その四角に射影変換で貼る。縁はぼかさず、vp（補正の後に垂直になる線が集まる点）があれば左右の辺をその向きに直すので、
    仕上げの構図で端の線が地面から垂直に立つ。u：見えている横の範囲（手前の柱に隠れる端は 1 より小さく）。
    無ければ、写真から解いたカメラで開口の面（世界座標の z の平面。x・y の範囲）に貼り、clip_poly の外には貼らない。
    rails：両端の黒いガイドレールの幅（m。[左, 右]）、bottom：下端の黒い座板の高さ（m）、rail_k：その明るさ（シャッターとの比）。"""
    h, w = rgb.shape[:2]
    spec, tex = sh["spec"], sh["tex"]
    ref = poly_mask((h, w), [spec["ref_here"]], 0) > 0.5
    target = sh["ratio"] * float(np.median((lin(rgb) @ WTS)[ref])) * spec.get("gain", 1.0)
    tex = tex * (target / float(np.median(tex @ WTS)))
    (xa, xb), (ya, yb), zw = spec.get("x", [0.0, 6.0]), spec.get("y", [0.0, 2.24]), spec.get("z", 0.0)
    if spec.get("quad_here"):
        q = np.array(spec["quad_here"], float) * [w, h]
        if vp is not None and spec.get("plumb", True):
            q[0], q[3] = _plumb(q[0], q[3], vp)
            q[1], q[2] = _plumb(q[1], q[2], vp)
        poly, ss = q, 4
    else:
        poly, ss = np.array(clip_poly) * [w, h], 3
    x0, y0 = np.maximum(np.floor(poly.min(0)).astype(int) - 2, 0)
    x1, y1 = np.minimum(np.ceil(poly.max(0)).astype(int) + 2, [w, h])
    gx, gy = np.meshgrid(x0 + (np.arange((x1 - x0) * ss) + 0.5) / ss, y0 + (np.arange((y1 - y0) * ss) + 0.5) / ss)
    if spec.get("quad_here"):
        P = np.stack([gx, gy, np.ones_like(gx)], -1) @ np.linalg.inv(_homography([(0, 0), (1, 0), (1, 1), (0, 1)], q)).T
        u, v = P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]
        ua, ub = spec.get("u", [0.0, 1.0])
        cover = ((u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)).astype(np.float32)
        u = ua + u * (ub - ua)
    else:
        d = cam.rays(gx, gy)
        t = (zw - cam.C[2]) / d[..., 2]
        u = (cam.C[0] + t * d[..., 0] - xa) / (xb - xa)
        v = (yb - cam.C[1] - t * d[..., 1]) / (yb - ya)
        cover = ((u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)).astype(np.float32)
    th, tw = tex.shape[:2]
    col = sample(tex, u * (tw - 1), v * (th - 1))
    (rl, rr), bb = spec.get("rails", [0.0, 0.0]), spec.get("bottom", 0.0)
    metal = (u * (xb - xa) < rl) | ((1 - u) * (xb - xa) < rr) | ((1 - v) * (yb - ya) < bb)
    col = np.where(metal[..., None], target * spec.get("rail_k", 0.1) * np.array([1.0, 1.0, 1.06], np.float32), col)
    col = col * (1 - spec.get("top_shade", 0.25) * smooth(0.3, 0.0, v))[..., None]

    def down(a):
        return a.reshape(y1 - y0, ss, x1 - x0, ss, *a.shape[2:]).mean((1, 3))

    a = down(cover)
    col = down(col * cover[..., None]) / np.maximum(a, 1e-6)[..., None]
    if not spec.get("quad_here"):
        a = a * poly_mask((h, w), [clip_poly], w * 0.0008)[y0:y1, x0:x1]
    a = a[..., None]
    rgb[y0:y1, x0:x1] = rgb[y0:y1, x0:x1] * (1 - a) + srgb(col) * a
    return rgb


def recolor(rgb, poly, w, concrete=(1.0, 1.0, 1.0), wood=(1.0, 1.0, 1.0), max_lum=None):
    """新しい写真で見た工事の進捗に合わせて、範囲の中の色を寄せる（階段の段のコンクリートと木の踏板など。形は変えない）。
    暖かい色（木）と灰色（コンクリート）を色で分け、それぞれに（明るさ, 彩度, 明暗の差）の倍率を掛ける。
    max_lum：これより明るい所（線形の明るさ）は触らない（段の横の白い壁を守る）。"""
    h = rgb.shape[0]
    y0, y1, x0, x1 = _region(poly, h, w, 4)
    m = poly_mask((h, w), [poly], w * 0.0008)[y0:y1, x0:x1]
    L = lin(rgb[y0:y1, x0:x1])
    lum = np.maximum(L @ WTS, 1e-5)
    wood_w = smooth(0.35, 0.75, (L[..., 0] - L[..., 2]) / lum)[..., None]
    mean = np.maximum(blur(lum, w * 0.003), 1e-5)
    chroma = L / lum[..., None]

    def adj(gain, sat, con):
        return (1 + (chroma - 1) * sat) * (mean * gain * (lum / mean) ** con)[..., None]

    out = adj(*concrete) * (1 - wood_w) + adj(*wood) * wood_w
    if max_lum:
        m = m * smooth(max_lum * 1.15, max_lum * 0.85, lum)
    rgb[y0:y1, x0:x1] = srgb(L + (out - L) * m[..., None])
    return rgb


STAIR_CONCRETE = (0.99, 1.0, 1.034)  # 現地写真の段のコンクリートの色（白い壁を白としたとき）
STAIR_WOOD = (1.326, 0.932, 0.711)  # 同じく木の踏板（明るいオーク）


def _hblur(a, s):
    """横だけのぼかし（段に沿って平均する）"""
    r = int(3 * s) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    p = np.pad(a, ((0, 0), (r, r)), mode="edge")
    out = np.zeros_like(a)
    for i, kv in enumerate(k):
        out += kv * p[:, i:i + a.shape[1]]
    return out


def unify_stairs(rgb, polys, ref, w, concrete=0.65, wood=0.8, face=0.6, grain=0.8,
                 concrete_rgb=STAIR_CONCRETE, wood_rgb=STAIR_WOOD):
    """階段の段の色をそろえる：日なた・日かげ・雨の濡れ跡でまばらな色を、コンクリートと木の踏板それぞれ1つの色にする（形は変えない）。
    明るさは同じ写真の白い壁（ref の多角形。段と同じ軒の下）に対する倍率（concrete・wood。線形）で決め、色は現地写真の色。
    段の面ごとの明暗（踏面は明るく、蹴上げは暗い）は、段に沿って平均した明暗の差を face の割合で残す。しみ・濡れ跡・日だまりは消える。
    細かな質感（木目・コンクリートの粒）は grain の割合で残す。polys は段の輪郭に沿わせた多角形（日の当たり方の違う段の組ごとに分ける）。"""
    h = rgb.shape[0]
    y0, y1, x0, x1 = _region([p for poly in polys for p in poly], h, w, 8)
    L = lin(rgb[y0:y1, x0:x1])
    lum = np.maximum(L @ WTS, 1e-5)
    lg = np.log(lum)
    Lr = lin(rgb[poly_mask((h, w), [ref], 0) > 0.5])
    wl = float(np.median(Lr @ WTS))
    wc = np.median(Lr, 0) / max(wl, 1e-5)  # 壁の色＝この光での白
    ww = smooth(0.2, 0.45, blur((L[..., 0] - L[..., 2]) / lum, 1.0))  # 木（暖かい色）の割合
    masks = [poly_mask((h, w), [p], w * 0.0008)[y0:y1, x0:x1] for p in polys]
    mall = np.clip(sum(masks), 0, 1)

    def nb(x, q, s, f=blur):  # q の画素だけで平均する
        return f(x * q, s) / np.maximum(f(q, s), 1e-4)

    out = np.zeros_like(L)
    for q, level, crgb in ((1 - ww, concrete, concrete_rgb), (ww, wood, wood_rgb)):
        col = np.array(crgb, np.float32) * wc
        col /= float(col @ WTS)
        acc, accw = np.zeros_like(lum), np.zeros_like(lum)
        for mp in masks:  # 段の組ごと（日なたの組と日かげの組を混ぜない）
            qm = q * (mp > 0.5)
            if qm.sum() < 30:
                continue
            Ls = nb(lg, qm, 1.2)
            dev = np.clip(Ls - nb(Ls, qm, w * 0.006), -0.5, 0.35)  # 段の大きさより細かな明暗
            dev = nb(dev, qm, w * 0.005, _hblur)  # 段に沿って平均：面ごとの明暗は残り、しみ・濡れ跡は消える
            o = np.log(level * wl) + face * dev + grain * np.clip(lg - Ls, -0.4, 0.4)
            acc += o * mp
            accw += mp
        out += np.exp(acc / np.maximum(accw, 1e-4))[..., None] * col * q[..., None]
    rgb = rgb.copy()
    rgb[y0:y1, x0:x1] = srgb(L * (1 - mall[..., None]) + out * mall[..., None])
    return rgb


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def poly_mask(shape, polys, feather):
    h, w = shape
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon([(x * w, y * h) for x, y in p], fill=255)
    a = np.asarray(m, np.float32) / 255
    return blur(a, feather) if feather else a


def fbm(h, w, seed, base=6, octaves=5, stretch=3.0):
    """横に伸びた雲用のフラクタルノイズ（0〜1）。"""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gh = base * 2 ** o
        gw = int(gh * w / h / stretch) + 3
        g = rng.random((gh + 2, gw)).astype(np.float32)
        acc += amp * np.asarray(Image.fromarray(g, "F").resize((w, h), Image.BICUBIC))
        tot += amp
        amp *= 0.5
    acc /= tot
    return (acc - acc.min()) / (acc.max() - acc.min() + 1e-6)


# ---------- 各工程 ----------

def sky_alpha(rgb, sky_max):
    """色から空らしさ（0〜1）を出す。電線・木の枝・建物は空にならない。"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = rgb.shape[0]
    a = smooth(0.10, 0.26, b - r) * smooth(0.30, 0.50, b) * smooth(-0.02, 0.06, b - g)
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    return a * (1 - smooth(sky_max - 0.04, sky_max, y))


def make_sky(h, w, look, horizon, seed, sun_x=None):
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None] / max(horizon, 0.05)
    y = np.clip(y, 0, 1)
    stops = look["sky"]
    col = np.zeros((h, 1, 3), np.float32)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        k = np.clip((y - t0) / (t1 - t0), 0, 1)[..., None]
        seg = (y >= t0)[..., None] & (y <= t1)[..., None]
        val = np.array(c0, np.float32) / 255 * (1 - k) + np.array(c1, np.float32) / 255 * k
        col = np.where(seg, val, col)
    glow, scol = None, None
    if look.get("sun"):  # 太陽の側の地平線を明るく暖かく（x、強さ、幅、色）。写真ごとに sun_x で位置を変える
        sx, power, width, color = look["sun"]
        sx = sx if sun_x is None else sun_x
        xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
        glow = (power * np.exp(-((xx - sx) / width) ** 2) * y ** look.get("sun_curve", 1.0))[..., None]
        scol = np.array(color, np.float32) / 255
        col = col * (1 - glow) + scol * glow
    sky = lin(np.broadcast_to(col, (h, w, 3)).copy())
    r = look.get("cloud_res", 4)  # 雲の模様を作る縮小率（小さいほど輪郭がくっきり）
    hs, ws = h // r, w // r
    n = fbm(hs, ws, seed, base=look.get("cloud_base", 3), octaves=6, stretch=look.get("cloud_stretch", 3.2))
    c = 1 - look["cloud_cover"]
    d = smooth(c, c + look.get("cloud_soft", 0.16), n)
    sh = max(2, hs // 60)
    under = np.clip(d - np.vstack([d[sh:], np.repeat(d[-1:], sh, 0)]), 0, 1)  # 雲の下側の縁
    light = None
    if glow is not None:  # 太陽の側から雲を照らす：太陽の方向に重なる雲が多いほど暗い（陰は青灰色、縁は金色）
        vx = -0.8 if sx < 0.5 else 0.8  # 太陽は地平線の下、左右どちらかの側
        step = max(1, hs // 120)
        occ = sum(_offset(d, int(round(vx * k * step)), int(round(0.6 * k * step))) for k in range(1, 11))
        amb = look.get("cloud_ambient", 0.0)  # 陰にも回る空の光（陰の明るさの下限）
        light = amb + (1 - amb) * np.exp(-occ * look.get("cloud_absorb", 0.35))
    rs = lambda a: np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w, h), Image.BICUBIC))
    d, under, n = rs(d), rs(under), rs(n)
    dens = np.clip(d, 0, 1) * smooth(0.0, 0.18, y) * 0.92
    ym = y[..., None] ** look.get("cloud_mix", 1.0)  # 大きいほど、雲の暖色が地平線の近くだけになる
    ccol = (np.array(look["cloud_top"], np.float32) / 255 * (1 - ym)
            + np.array(look["cloud_low"], np.float32) / 255 * ym)
    inner = np.clip((n - c) * 2.5, 0, 1)[..., None]
    lit = np.clip(under * 3.0, 0, 1)[..., None]
    cl = look.get("cloud_lit", 0.35)  # 正：下側の縁が夕日で明るい／負：下側が灰色の積雲
    if light is not None:
        lc = ccol * (1 - glow * 0.8) + scol * glow * 0.8  # 太陽に近い雲ほど金色に照らされる
        li = np.clip(rs(light), 0, 1)[..., None]
        shade = np.array(look.get("cloud_shade", look["cloud_top"]), np.float32) / 255
        cloud = shade * (1 - li) + lc * li + max(0.0, cl) * lit * (np.array(look["cloud_low"], np.float32) / 255)
    else:
        cloud = ccol * (1.0 - look.get("cloud_core", 0.18) * inner) * (1 + min(0.0, cl) * lit) \
            + max(0.0, cl) * lit * (np.array(look["cloud_low"], np.float32) / 255)
    cloud = lin(np.clip(cloud, 0, 1))
    return sky * (1 - dens[..., None]) + cloud * dens[..., None]


def point_light(h, w, x, y, rad, power, color, squash=1.0):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d2 = ((xx - x * w) / (rad * w)) ** 2 + ((yy - y * h) / (rad * w * squash)) ** 2
    return np.exp(-d2)[..., None] * power * color


def grade(img, cfg, look, seed=7, stage=(), frame=True, shutter=None):
    rgb = clean(np.asarray(img, np.float32) / 255, cfg)
    h, w = rgb.shape[:2]
    for item in cfg.get("recolor", []):  # 新しい写真で見た工事の進捗（階段の色など）
        rgb = recolor(rgb, item["poly"], w, item.get("concrete", (1, 1, 1)), item.get("wood", (1, 1, 1)), item.get("max_lum"))
    st = cfg.get("stairs")
    if st:  # 階段の段の色をそろえる（日なた・日かげ・濡れ跡のむらを消す）
        rgb = unify_stairs(rgb, st["polys"], st["ref"], w, st.get("concrete", 0.65), st.get("wood", 0.8), st.get("face", 0.6),
                           st.get("grain", 0.8), st.get("concrete_rgb", STAIR_CONCRETE), st.get("wood_rgb", STAIR_WOOD))
    if shutter is not None:  # シャッターを閉めた状態：シャッター閉の写真から切り出した面を開口に貼る
        import staging
        cam, _ = staging.solve_camera(w, h, cfg["stage"]["camera"])
        vp = plumb_vp(w, h, cfg) if frame else None  # 仕上げの構図で端の線が垂直に立つよう
        rgb = place_shutter(rgb, shutter, cam, cfg["stage"].get("clip", cfg["garage"]), vp)
    for item in cfg.get("shadow_lines", []):  # 壁に落ちた電線の影の線
        rgb = np.clip(line_shadows(rgb, item["poly"], item["angles"], w, fill=item.get("fill", False)), 0, 1)
    for item in cfg.get("facade", []):  # 物件の外壁の凹凸（左官の波模様など）をならす。電線の影を消した後に
        rgb = tidy_surface(rgb, item["poly"], w, item.get("k", 2.0), False, item.get("keep", ()), item.get("size", 2.0),
                           item.get("masked", False), item.get("tol", 0.3), sky_sat=0.35,
                           relief=item.get("relief", (0.35, 0.85)))
    if frame:  # CGの仕上げ：写真の細かなざらつき・汚れをならす（縁と素材の凹凸は残す）
        r, k = max(1, int(w / 1200)), cfg.get("smooth", 0.65)
        g = np.stack([guided(rgb[..., c], r, 0.0012) for c in range(3)], -1)
        rgb = np.clip(rgb * (1 - k) + g * k, 0, 1)
    if cfg.get("deshadow"):
        k = max(3, int(w / 220) | 1)
        rgb = np.clip(deshadow(rgb, poly_mask((h, w), cfg["deshadow"], w * 0.002), k), 0, 1)
    L0 = lin(rgb)
    lum = (L0 @ np.array([0.2126, 0.7152, 0.0722], np.float32))
    illum = blur(lum, w * 0.02) + 0.02

    # 1) 日なた・日かげの差を弱めてから、テイストの露出と色に寄せる
    flat = L0 / illum[..., None] ** look["flatten"] * float(np.mean(illum)) ** look["flatten"]
    if cfg.get("road") and cfg.get("road_flatten", True):
        flat = road_flatten(flat, poly_mask((h, w), [cfg["road"]], w * 0.006), w)
    for item in cfg.get("even", []):  # 多角形か {"poly", "pct"}（pct：そろえる明るさ。閉じたシャッターなど路面以外の面）
        poly, pct = (item["poly"], item.get("pct")) if isinstance(item, dict) else (item, None)
        flat = ground_even(flat, poly_mask((h, w), [poly], w * 0.004), w, look.get("even_pct", 50) if pct is None else pct)
    for item in cfg.get("panel", []):  # 閉じたシャッターなど横目地の面の日なた・日かげ（{"poly", "pct", "vp"}。vp は斜めの面の目地の消失点）
        flat = even_panel(flat, poly_mask((h, w), [item["poly"]], w * 0.001), w, item.get("pct", 50), item.get("vp"))
    if cfg.get("road"):  # 路面の白線・日なたの照り返しが光りすぎないよう抑える
        rmask = poly_mask((h, w), [cfg["road"]], w * 0.004)
        fl = flat @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        t = float(np.median(fl[rmask > 0.5])) * 2.4 if (rmask > 0.5).any() else 1.0
        over = np.clip(fl - t, 0, None)
        k = (t + over * 0.5) / np.maximum(fl, 1e-6)
        k = np.where(fl > t, k, 1.0)
        flat = flat * (1 + (k[..., None] - 1) * rmask[..., None])
    base = flat * look["exposure"] * np.array(look["tint"], np.float32)
    bl = base @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    base = bl[..., None] + (base - bl[..., None]) * look["sat"] + np.array(look["ambient"], np.float32)
    for item in cfg.get("greenery", []):  # 植栽の葉を明るく
        base = brighten_leaves(base, rgb, item["poly"], w, look, item.get("lift", 0.45), item.get("sat", 1.2), item.get("tint", 0.5))
    albedo = np.clip(flat * 1.4, 0, 1)

    # 2) 空を差し替える（色で判定した部分だけ）
    sa = sky_alpha(rgb, cfg.get("sky_max", 0.65))[..., None]
    if cfg.get("sky_fill"):  # 白く飛んで色では空と判定できない所（多角形の中はすべて空）
        sa = np.maximum(sa, poly_mask((h, w), cfg["sky_fill"], w * 0.001)[..., None])
    sky = make_sky(h, w, look, cfg.get("horizon", 0.6), seed, cfg.get("sun_x"))
    out = base * (1 - sa) + sky * sa

    # 3) 照明：窓の発光、ガレージ内、照明器具
    emit = np.zeros_like(out)
    if cfg.get("windows"):
        wm = poly_mask((h, w), cfg["windows"], w * 0.0008)[..., None]
        ref = lum[wm[..., 0] > 0.5]
        lo, hi = (np.percentile(ref, 5), np.percentile(ref, 98)) if ref.size else (0, 1)
        tex = 0.65 + 0.6 * np.clip((lum - lo) / (hi - lo + 1e-6), 0, 1)[..., None]
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        win = WARM * look["win"] * tex * (0.8 + 0.35 * smooth(0.15, 0.5, yy)) * look["glow"]
        k = min(1.0, look["glow"] * 1.2)
        out = out * (1 - wm * k) + win * wm * k
        spill = blur(win * wm, w * 0.006)  # 見込み・リブの側面に光が回る
        out += albedo * spill * 1.6 * (1 - wm)
        emit += win * wm
    if cfg.get("garage") and shutter is None:  # 開いたガレージの中の明かり（シャッターを閉めたときは無し）
        gm = poly_mask((h, w), [cfg["garage"]], w * 0.003)[..., None]
        ys, ye = min(p[1] for p in cfg["garage"]), max(p[1] for p in cfg["garage"])
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        field = 0.45 + 0.55 * (1 - smooth(ys, ye, yy))
        sm = blur(L0, max(1.0, w / 1600))  # 持ち上げるとノイズが出るので少しならす
        ref = sm[gm[..., 0] > 0.9].mean(1)
        white = np.percentile(ref, 92) if ref.size else 1.0
        lifted = np.clip(sm / (white + 1e-5), 0, 1.6)  # 白い壁がおよそ 1
        ll = lifted @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        lifted = 0.22 + 0.78 * (0.75 * ll[..., None] + 0.25 * lifted) ** 0.6  # 色は照明の色に寄せ、暗い奥を開く
        light = look["garage_fill"] * field
        xs = [q[0] for q in cfg["garage"]]
        for x, y, rad, power, *rest in cfg.get("lamps", []):
            if min(xs) < x < max(xs) and ys < y < ye:  # 天井の照明による壁・床の光だまり
                light = light + point_light(h, w, x, y, rad, power * look["lamp"], 1.0, rest[0])[..., :1]
        inside = lifted * 0.8 * light * SPOT
        k = min(1.0, look["garage_gain"] / 5)
        out = out * (1 - gm * k) + inside * gm * k
        emit += inside * gm * 0.35
    # 演出：ガレージの中を、写真から解いた寸法のCG（壁・床・天井の照明）で描き直し、車を置く
    st = cfg.get("stage", {})
    cg_garage = "car" in stage and bool(st.get("cars"))
    if cg_garage:
        import staging
        cam, _ = staging.solve_camera(w, h, st["camera"])
        env = staging.measure_env(out, sa[..., 0], cfg, look)
        clip_poly = st.get("clip", cfg["garage"])
        y0, y1, x0, x1, img, em = staging.render_garage((h, w), cam, st, env, look, clip_poly)
        clip = poly_mask((h, w), [clip_poly], w * 0.0008)[y0:y1, x0:x1, None]
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - clip) + img * clip
        emit[y0:y1, x0:x1] = emit[y0:y1, x0:x1] * (1 - clip) + em * clip
    for poly, gain in cfg.get("washes", []):  # 照明に照らされた玄関まわりなど
        m = poly_mask((h, w), [poly], w * 0.006)[..., None]
        wl = (base @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        lit = (0.6 * wl + 0.4 * base) * SPOT * gain * look["lamp"] + base * (1 - look["lamp"])
        out = out * (1 - m) + lit * m
    gx = [q[0] for q in cfg.get("garage", [[0, 0]])]
    gy = [q[1] for q in cfg.get("garage", [[0, 0]])]
    for x, y, rad, power, *rest in cfg.get("lamps", []):
        if cg_garage and min(gx) < x < max(gx) and min(gy) < y < max(gy):
            continue  # CGのガレージは照明の光だまりを自分で計算している
        if shutter is not None and min(gx) < x < max(gx) and y > min(gy):
            continue  # シャッターを閉めたら、ガレージの中の照明と、そこから土間にこぼれる光は無い
        squash = rest[0] if rest else 1.0
        pl = point_light(h, w, x, y, rad, power * look["lamp"], SPOT, squash)
        out += albedo * pl
        emit += pl * 0.15
    for x, y, rad, power in cfg.get("sources", []):  # 器具そのものの小さな光
        if shutter is not None and min(gx) < x < max(gx) and min(gy) < y < max(gy):
            continue
        src = point_light(h, w, x, y, rad, power * look["lamp"], WARM + 0.25)
        out += src
        emit += src
    for item in cfg.get("soften", []):  # 周辺の家をうっすらぼかす（物件が引き立つ）
        soften((out, emit), item["poly"], w, item.get("sigma", 1.0), item.get("keep", ()))

    # 演出：既存の木の葉（stage の設定。--with で選ぶ）
    if "foliage" in stage:
        import staging
        for tree in st.get("trees", []):
            y0, y1, x0, x1, alpha, col, shadow = staging.render_foliage(rgb, out, sa[..., 0], tree, look)
            reg = out[y0:y1, x0:x1]
            if shadow.any():  # 葉の影は壁にだけ落とす
                wall = 1 - sa[y0:y1, x0:x1, 0]
                if tree.get("shadow_clip"):
                    wall = wall * poly_mask((h, w), [tree["shadow_clip"]], w * 0.002)[y0:y1, x0:x1]
                reg = reg * (1 - tree.get("shadow_k", 0.45) * shadow * wall)[..., None]
            a = alpha[..., None]
            out[y0:y1, x0:x1] = reg * (1 - a) + col * a
            emit[y0:y1, x0:x1] *= 1 - a

    # 4) 濡れた路面に、灯りがぼんやり映り込む
    if look["wet"] and cfg.get("road"):
        rm = poly_mask((h, w), [cfg["road"]], w * 0.004)[..., None]
        axis = cfg.get("road_axis", 0.7)
        ys = np.clip((2 * axis * h - np.arange(h)).astype(int), 0, h - 1)
        refl = blur(np.ascontiguousarray(emit[ys]), w * 0.007)
        refl = vblur(refl, h * 0.02) * 0.7
        yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        top = min(p[1] for p in cfg["road"])
        fres = 1 - 0.75 * smooth(top, 1.0, yy)  # 遠いほど強く映る
        sheen = lin(np.array(look["sky"][-2][1], np.float32) / 255) * 0.10 * fres
        out = out * (1 - rm * 0.65) + blur(out, max(1.0, w / 800)) * rm * 0.65  # 舗装の粒をなめらかに
        out = out * (1 - rm * 0.6 * look["wet"]) + (refl * 0.55 * fres + sheen) * rm * look["wet"]  # 濡れた路面は暗く、映り込みは明るく

    # 5) 縦線を垂直にして 16:9 に切り出す（パースの構図。frame の設定）
    if frame:
        (w, h), xs, ys = reframe_map(w, h, cfg)
        out = sample(out, xs, ys)

    # 6) 仕上げ：光のにじみ、ティール＆オレンジ、コントラスト、トーンカーブ、周辺減光
    bright = np.clip(out - 0.6, 0, None)
    out += (blur(bright, w * 0.004) * 0.9 + blur(bright, w * 0.018) * 0.6) * look["bloom"]
    if look.get("teal_orange"):
        l2 = (out @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        k = look["teal_orange"]
        out = out * (1 + k * (smooth(0.0, 0.25, l2) - 0.5) * np.array([0.35, 0.05, -0.35], np.float32))
    out = out * (1 + out / 2.25) / (1 + out)  # 明るいところをなめらかに丸める
    if look.get("contrast"):
        m = 0.18
        out = m * (np.clip(out, 1e-6, None) / m) ** look["contrast"]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2) / 0.5
    out *= (1 - look["vignette"] * r2 ** 1.3)[..., None]
    v = srgb(out)
    if look.get("levels"):  # 黒を締め、白を伸ばす（パースらしいメリハリ）
        lo, hi, sc = look["levels"]
        v = np.clip((v - lo) / (hi - lo), 0, 1)
        v = v + sc * v * (1 - v) * (2 * v - 1)
    res = Image.fromarray((np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8))
    return res.filter(ImageFilter.UnsharpMask(radius=max(1, w / 1600), percent=70, threshold=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photos", required=True, help="現地写真のフォルダ")
    ap.add_argument("--property", help="物件（省略時は登録が1件ならそれ）")
    ap.add_argument("--image", default="all", help="写真（例: 1727。all で登録済みの全写真）")
    ap.add_argument("--light", default="twilight", help="twilight / daylight / cinematic / all")
    ap.add_argument("--width", type=int, default=2400, help="書き出す横幅（px）")
    ap.add_argument("--with", dest="options", default="", help="演出（foliage,car）")
    ap.add_argument("--shutter", action="store_true",
                    help="シャッターを閉めた状態にする（stage.shutter の写真からシャッターの面を切り出して貼る。車は置かない）")
    ap.add_argument("--caption", help="右下の注記（既定は「街並み完成CG」。空文字で無し）")
    ap.add_argument("--keep-frame", action="store_true", help="縦線の補正と 16:9 の切り出しをせず、写真の構図のまま")
    ap.add_argument("--ref", action="store_true", help="比較用に、元写真を同じ構図に切り出しただけの画像（_frame.jpg）も書き出す")
    ap.add_argument("--out", default=str(HERE / "out" / "graded"))
    a = ap.parse_args()

    d = json.loads((HERE / "presets.json").read_text(encoding="utf-8"))
    options = [o for o in a.options.split(",") if o]
    for o in options:
        if o not in ("foliage", "car"):
            raise SystemExit(f"--with に使えるのは foliage と car です: {o}")
    if a.shutter and "car" in options:
        raise SystemExit("シャッターを閉めた写真には車を置きません（--shutter と --with car は一緒に使えません）")
    prop = a.property or (next(iter(d["properties"])) if len(d["properties"]) == 1 else None)
    if not prop:
        raise SystemExit(f"--property を指定してください: {list(d['properties'])}")
    photos = d["properties"][prop]["photos"]
    ids = [i for i in d["properties"][prop].get("sheet_order", photos) if "grade" in photos[i]] \
        if a.image == "all" else [a.image]
    lights = list(LOOKS) if a.light == "all" else [a.light]
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for pid in ids:
        ph = photos.get(pid)
        if not ph or "grade" not in ph:
            raise SystemExit(f"写真 {pid} には加工用の位置情報（grade）が登録されていません")
        src = ImageOps.exif_transpose(Image.open(pathlib.Path(a.photos) / ph["file"])).convert("RGB")
        if src.width > a.width:
            src = src.resize((a.width, round(src.height * a.width / src.width)), Image.LANCZOS)
        if a.ref and not a.keep_frame:  # compare に渡す元写真（同じ縦線の補正と切り出し）
            (fw, fh), xs, ys = reframe_map(src.width, src.height, ph["grade"])
            ref = sample(np.asarray(src, np.float32) / 255, xs, ys)
            Image.fromarray((np.clip(ref, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / f"{prop}_{pid}_frame.jpg", quality=92)
        caption = notice(d, "photo", options) if a.caption is None else a.caption  # 「街並み完成CG」
        sh = None
        if a.shutter:
            spec = ph["grade"].get("stage", {}).get("shutter")
            if not spec:
                raise SystemExit(f"写真 {pid} には stage.shutter（シャッター閉の写真と、その四隅）が登録されていません")
            s2 = ImageOps.exif_transpose(Image.open(pathlib.Path(a.photos) / photos[spec["from"]]["file"])).convert("RGB")
            if s2.width > a.width:
                s2 = s2.resize((a.width, round(s2.height * a.width / s2.width)), Image.LANCZOS)
            tex, ratio = shutter_texture(s2, spec["quad"], spec["ref"], spec.get("pct", 35))
            sh = dict(tex=tex, ratio=ratio, spec=spec)
        for lk in lights:
            res = grade(src, ph["grade"], LOOKS[lk], stage=options, frame=not a.keep_frame, shutter=sh)
            if caption:
                res = add_caption(res, caption)
            dst = out / ("_".join([prop, pid, lk] + options + (["shutter"] if a.shutter else [])) + ".jpg")
            res.save(dst, quality=92, optimize=True)  # EXIF（位置情報など）は書き出さない
            print(f"{dst}  ({res.width}x{res.height})")


if __name__ == "__main__":
    main()
