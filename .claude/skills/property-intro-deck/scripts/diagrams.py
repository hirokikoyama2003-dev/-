"""路線の模式図とフロア構成図（property.json の rail / stack から）."""
from common import config, work_path
from plans import C

PT = .3528
INK, SUB, GOLD, BRAND = "#2e2e2e", "#6b6457", "#9c8456", "#4a3f2e"


def _t(x, y, s, size=7.4, col=INK, wt=700, anc="middle", lh=1.25):
    lines = str(s).split("\n")
    out = ""
    for i, ln in enumerate(lines):
        yy = y + (i - (len(lines) - 1) / 2) * size * PT * lh
        out += (f'<text x="{x:.2f}" y="{yy:.2f}" font-size="{size * PT:.2f}" font-weight="{wt}" fill="{col}" '
                f'text-anchor="{anc}" dominant-baseline="central">{ln}</text>')
    return out


def _tw(s, size):
    return size * PT * sum(1.0 if ord(ch) > 255 else .58 for ch in s)


def rail_svg(w=158):
    """路線を横一列に並べた模式図（rail.lines の1件が1段）。所要時間は載せない（時刻・列車で変わるため）。
    "…" は途中駅の省略（破線）。rail.svg_file があれば、その SVG をそのまま使う（手描きの路線図など）。"""
    r = config().get("rail") or {}
    if r.get("svg_file"):
        return work_path(r["svg_file"]).read_text(encoding="utf-8")
    lines = r.get("lines", [])
    row = r.get("row_mm", 31)
    h = row * len(lines) + 2
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}mm" height="{h}mm" font-family="\'Noto Sans JP\',sans-serif">']
    for li, ln in enumerate(lines):
        y = 15 + li * row
        main = li == 0 or ln.get("home")
        color = ln.get("color", GOLD if main else "#b9a479")
        sw = 1.9 if main else 1.4
        st = ln["stations"]
        lw = max([_tw(x, 7) for x in ln.get("left", "").split("\n")] + [0])
        rw = max([_tw(x, 7) for x in ln.get("right", "").split("\n")] + [0])
        x0 = 4 + (lw + 9 if ln.get("left") else 0)
        x1 = w - 4 - (rw + 9 if ln.get("right") else 0)
        xs = [x0 + (x1 - x0) * i / max(1, len(st) - 1) for i in range(len(st))]
        o.append(_t(1, y - 11, ln.get("name", ""), 8, color if main else SUB, 800, "start"))
        for i in range(len(st) - 1):
            dash = st[i] == "…" or st[i + 1] == "…"
            o.append(f'<path d="M{xs[i]:.1f} {y}H{xs[i + 1]:.1f}" stroke="{color}" stroke-width="{sw}"'
                     + (' stroke-dasharray="1.6 1.2"' if dash else "") + "/>")
        if ln.get("left"):
            o.append(f'<path d="M{x0 - 6:.1f} {y}H{x0:.1f}" stroke="{color}" stroke-width="{sw}" stroke-dasharray="1.6 1"/>'
                     f'<path d="M{x0 - 7:.1f} {y}l2.6 -1.8v3.6z" fill="{color}"/>')
            o.append(_t(x0 - 8.5, y, ln["left"], 7, SUB, 600, "end"))
        if ln.get("right"):
            o.append(f'<path d="M{x1:.1f} {y}H{x1 + 6:.1f}" stroke="{color}" stroke-width="{sw}" stroke-dasharray="1.6 1"/>'
                     f'<path d="M{x1 + 7:.1f} {y}l-2.6 -1.8v3.6z" fill="{color}"/>')
            o.append(_t(x1 + 8.5, y, ln["right"], 7, SUB, 600, "start"))
        tr = ln.get("transfers", {})
        for n, x in zip(st, xs):
            if n == "…":
                continue
            if n == ln.get("home"):
                o.append(f'<circle cx="{x:.1f}" cy="{y}" r="3" fill="{BRAND}" stroke="#fff" stroke-width=".6"/>')
                o.append(_t(x, y - 6.4, n, 9, BRAND, 800))
            else:
                o.append(f'<circle cx="{x:.1f}" cy="{y}" r="1.5" fill="#fff" stroke="{color}" stroke-width=".7"/>')
                nw = _tw(n, 7.4)
                tx, anc = (x + 1.5, "end") if x + nw / 2 > w - 1 else (x - 1.5, "start") if x - nw / 2 < 1 else (x, "middle")
                o.append(_t(tx, y - 4.9, n, 7.4, INK, 600, anc))
            if n in tr:
                k = tr[n].count("\n") + 1
                o.append(f'<path d="M{x:.1f} {y + 2.2}V{y + 4.4}" stroke="#a29a88" stroke-width=".45"/>')
                tw_ = max(_tw(q, 7) for q in tr[n].split("\n"))
                tx, anc = (x + 1.5, "end") if x + tw_ / 2 > w - 1 else (x - 1.5, "start") if x - tw_ / 2 < 1 else (x, "middle")
                o.append(_t(tx, y + 5.6 + 1.6 * k, tr[n], 7, SUB, 600, anc))
    o.append("</svg>")
    return "".join(o)


def stack_svg(w=150):
    """フロア構成の概念図（各階を横一列に。間取り図と同じ左右の向き）。"""
    s = config().get("stack")
    if not s:
        return ""
    x0, x1 = 16, w - 2
    rmin, rmax = s.get("range", [0, 10000])
    sx = (x1 - x0) / (rmax - rmin)
    top = 4
    hsum = sum(f.get("h", 19) for f in s["floors"])
    hh = top + hsum + 9
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {hh}" width="{w}mm" height="{hh}mm" font-family="\'Noto Sans JP\',sans-serif">']
    y = top
    for f in s["floors"]:
        h = f.get("h", 19)
        o.append(_t(x0 - 3, y + h / 2, f["name"], 9, INK, 400, "end"))
        for a, b, lab, key in f["segs"]:
            if s.get("flip"):
                xa, xb = x1 - (b - rmin) * sx, x1 - (a - rmin) * sx
            else:
                xa, xb = x0 + (a - rmin) * sx, x0 + (b - rmin) * sx
            o.append(f'<rect x="{xa:.2f}" y="{y:.2f}" width="{xb - xa:.2f}" height="{h}" fill="{C.get(key, key)}" stroke="#ffffff" stroke-width=".8"/>')
            if lab:
                o.append(_t((xa + xb) / 2, y + h / 2, lab, 8, INK, 700))
        y += h
    o.append(f'<path d="M{x0} {top + hsum}H{x1}" stroke="{INK}" stroke-width=".5"/>')
    if s.get("left"):
        o.append(_t(x0, top + hsum + 4, s["left"], 7.4, SUB, 700, "start"))
    if s.get("right"):
        o.append(_t(x1, top + hsum + 4, s["right"], 7.4, SUB, 700, "end"))
    o.append("</svg>")
    return "".join(o)
