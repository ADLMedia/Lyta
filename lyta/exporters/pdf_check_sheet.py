"""
Lyta Exporters — Kontrol föyü (PDF): kesimden gelen parçayı metreyle ölçüp pozunu ve adedini doğrulamak için.

Her kalınlık kendi sayfasında başlar. Parçada yalnız şekil, dış ölçüler, poz ve adet yazar.
Bükümlü parça büküldükten sonraki dış ölçüleriyle gösterilir; ölçüler metreyle okunacağı için tam mm'dir.
"""
from __future__ import annotations

import math
import os
from itertools import groupby

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFontMetricsF, QGuiApplication, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen,
)

from lyta import core
from lyta.core.models import Hole
from lyta.core.shape import Shape, _corners, _edges
from lyta.exporters.pdf_bend_sheet import INK, _draw_iso, _fit_text, _font
from lyta.exporters.pdf_part_list import draw_shape
from lyta.i18n import t

W, H, TOP, GAP = 760.0, 1090.0, 66.0, 8.0
GRIDS = ((2, 4), (3, 5))        # sütun × satır: az parçada kutular büyür
FILL = "#e9e9e9"
MAX_EDGES = 4
MANY_HOLES = 12


def _mm(v: float) -> str:
    return str(int(math.floor(v + 0.5)))


def _turned(sh: Shape) -> Shape:
    """Uzun kenarı yatay gelecek şekilde çevrilmiş parça (aynalanmaz)."""
    x0, y0, x1, y1 = sh.box
    if x1 - x0 >= y1 - y0:
        return sh
    return Shape(
        [(-y, x, b) for x, y, b in sh.outer],
        [[(-y, x, b) for x, y, b in ring] for ring in sh.inner],
        [Hole(-h.y, h.x, h.d, -h.ey, h.ex) for h in sh.holes],
    )


def _dim(p: QPainter, a: QPointF, b: QPointF, n: QPointF, off: float, text: str, px: int, taken: list[QRectF]) -> None:
    """a–b arasını n yönünde off kadar dışarıdan ölçülendirir; yazı dolu yere denk gelirse biraz daha açılır."""
    length = math.hypot(b.x() - a.x(), b.y() - a.y())
    u = QPointF((b.x() - a.x()) / length, (b.y() - a.y()) / length) if length > 1e-6 else QPointF(1.0, 0.0)
    p.setPen(QPen(QColor(INK), 0.8))
    a1, b1 = a + n * off, b + n * off
    for q, q1 in ((a, a1), (b, b1)):
        p.drawLine(q + n * 2.0, q1 + n * 3.0)
        p.drawLine(q1 - (u + n) * 3.0, q1 + (u + n) * 3.0)
    p.drawLine(a1, b1)
    p.setFont(_font(px, bold=True))
    fm = QFontMetricsF(p.font())
    tw, th = fm.horizontalAdvance(text) + 4.0, fm.height() * 0.86
    mid = (a1 + b1) / 2.0
    gap = (tw * abs(n.x()) + th * abs(n.y())) / 2.0 + 2.0
    for _ in range(6):
        c = mid + n * gap
        box = QRectF(c.x() - tw / 2.0, c.y() - th / 2.0, tw, th)
        if not any(box.intersects(o) for o in taken):
            break
        gap += 5.0
    taken.append(box)
    p.setPen(QColor(INK))
    p.drawText(box, Qt.AlignCenter, text)


def _draw_plate(p: QPainter, box: QRectF, sh: Shape, px: int) -> None:
    """Düz parça: en, boy ve çerçeveye oturmayan düz kenarların boyu."""
    sh = _turned(sh)
    x0, y0, x1, y1 = sh.box
    w, h = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    side = QFontMetricsF(_font(px, bold=True)).horizontalAdvance(_mm(h)) + 20.0
    art = box.adjusted(side, 6, -8, -(px + 20.0))
    sc = min(art.width() / w, art.height() / h)
    ox, oy = art.center().x() - w * sc / 2.0, art.center().y() + h * sc / 2.0
    draw_shape(p, art, sh, INK, FILL)
    left, right, top, bottom = ox, ox + w * sc, oy - h * sc, oy
    taken: list[QRectF] = []
    round_part = all(abs(q[2]) > 1e-9 for q in sh.outer) and abs(w - h) < 0.5
    _dim(p, QPointF(left, bottom), QPointF(right, bottom), QPointF(0, 1), 12.0, ("Ø" if round_part else "") + _mm(w), px, taken)
    if round_part:
        return
    _dim(p, QPointF(left, top), QPointF(left, bottom), QPointF(-1, 0), 10.0, _mm(h), px, taken)
    taken += [QRectF(left, bottom + 9, right - left, 6), QRectF(left - 13, top, 6, bottom - top)]

    # Eğik veya kısa kenarlar: metreyle ayrıca ölçülebilir; aynı boy bir kez yazılır
    body = QPainterPath()
    ring = _corners(sh.outer)
    pts = [QPointF(ox + (x - x0) * sc, oy - (y - y0) * sc) for x, y, _ in ring]
    for i, q in enumerate(pts):
        body.lineTo(q) if i else body.moveTo(q)
    body.closeSubpath()
    holes = [
        QRectF(
            ox + (min(hl.x, hl.x + hl.ex) - hl.d / 2.0 - x0) * sc, oy - (max(hl.y, hl.y + hl.ey) + hl.d / 2.0 - y0) * sc,
            (abs(hl.ex) + hl.d) * sc, (abs(hl.ey) + hl.d) * sc,
        ) for hl in sh.holes
    ]
    small = max(10, px - 4)
    p.setFont(_font(small))
    fm = QFontMetricsF(p.font())
    seen = {_mm(w), _mm(h)}
    edges = [(math.hypot(b[0] - a[0], b[1] - a[1]), i) for i, (a, b) in enumerate(_edges(ring)) if abs(a[2]) < 1e-9]
    shown = 0
    for length, i in sorted(edges, reverse=True):
        txt = _mm(length)
        if shown >= MAX_EDGES or length * sc < 12.0:
            break
        if txt in seen:
            continue
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n = QPointF(b.y() - a.y(), a.x() - b.x()) / math.hypot(b.x() - a.x(), b.y() - a.y())
        tw, th = fm.horizontalAdvance(txt) + 3.0, fm.height() * 0.8
        gap = (tw * abs(n.x()) + th * abs(n.y())) / 2.0 + 2.5
        for sign in (1.0, -1.0):
            c = (a + b) / 2.0 + n * gap * sign
            r = QRectF(c.x() - tw / 2.0, c.y() - th / 2.0, tw, th)
            cover = QPainterPath()
            cover.addRect(r)
            if not box.contains(r) or any(r.intersects(o) for o in (*taken, *holes)):
                continue
            if body.contains(cover) or not body.intersects(cover):
                p.setPen(QColor(INK))
                p.drawText(r, Qt.AlignCenter, txt)
                taken.append(r)
                seen.add(txt)
                shown += 1
                break


def _draw_bent(p: QPainter, box: QRectF, res: core.PartResult, sec: dict, px: int, lang: str) -> None:
    """Bükümlü parça: dış ölçülü kesit, yanında genel görünüş ve büküm boyu."""
    g = sec["section"]
    left = QRectF(box.left(), box.top(), box.width() * 0.60, box.height())
    far = sec["secondary_chain"]
    dims = []
    for k, sg in enumerate([] if g["many"] else g["segments"]):
        txt = _mm(sg["length"])
        if far:     # konik parça: kolun iki ucu farklı boydadır, ikisi de yazılır
            other = _mm(max(0.0, sg["length"] - sec["primary_chain"]["segments"][k] + far["segments"][k]))
            txt += f" / {other}" if other != txt else ""
        dims.append((sg["dim_p1"], sg["dim_p2"], QPointF(sg["dim_normal"][0], -sg["dim_normal"][1]), txt))
    # Yazının geldiği yanda yeri kadar, öbür yanda az boşluk: kesit olabildiğince büyük çizilir
    fm = QFontMetricsF(_font(px, bold=True))
    pads = [10.0, 10.0]
    for _, _, n, txt in dims or [(0, 0, QPointF(-1, 0), _mm(g["env_h"]))]:
        if abs(n.x()) > 0.3:
            i = 0 if n.x() < 0 else 1
            pads[i] = max(pads[i], fm.horizontalAdvance(txt) + 20.0)
    art = left.adjusted(pads[0], px + 14.0, -pads[1], -(px + 14.0))
    out = g["outline"]
    x0, x1 = min(q[0] for q in out), max(q[0] for q in out)
    y0, y1 = min(q[1] for q in out), max(q[1] for q in out)
    sc = min(art.width() / max(x1 - x0, 1e-3), art.height() / max(y1 - y0, 1e-3))
    ox, oy = art.center().x() - (x1 - x0) * sc / 2.0, art.center().y() + (y1 - y0) * sc / 2.0

    def m(q) -> QPointF:
        return QPointF(ox + (q[0] - x0) * sc, oy - (q[1] - y0) * sc)

    path = QPainterPath(m(out[0]))
    for q in out[1:]:
        path.lineTo(m(q))
    path.closeSubpath()
    p.setBrush(QColor("#bdbdbd"))
    p.setPen(QPen(QColor(INK), 1.2))
    p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    taken: list[QRectF] = [path.boundingRect()] if g["many"] else []
    if g["many"]:       # silindirik sac: tek tek kol yerine bütünün eni ve yüksekliği
        r = path.boundingRect()
        _dim(p, r.bottomLeft(), r.bottomRight(), QPointF(0, 1), 9.0, _mm(g["env_w"]), px, taken)
        _dim(p, r.topLeft(), r.bottomLeft(), QPointF(-1, 0), 9.0, _mm(g["env_h"]), px, taken)
    else:
        for d1, d2, n, txt in dims:
            _dim(p, m(d1), m(d2), n, 9.0, txt, px, taken)
    outer, inner, holes = core.extract_plate_geometry(res.output_lines)
    right = QRectF(left.right(), box.top(), box.right() - left.right(), box.height())
    if len(holes) > MANY_HOLES and min(h.d for h in holes) * right.width() / max(sec["plate_w"], sec["plate_h"]) < 2.5:
        holes = []      # uzun sacda sık delikler küçük resmi karartır
    _draw_iso(p, right.adjusted(2, 4, -4, -(px + 12.0)), sec, outer, inner, holes)
    p.setPen(QColor(INK))
    _fit_text(p, QRectF(right.left(), right.bottom() - px - 10.0, right.width() - 4, px + 6.0), Qt.AlignCenter,
              t("check.length", lang, v=_mm(sec["bend_len"])), px, True)


def export_check_pdf(
    results: list[core.PartResult], pdf_path: str, project_name: str = "", lang: str = "tr", standard: str = "AUTO"
) -> str:
    """Kalınlığa göre sayfalanmış kontrol föyünü yazar; parçalar büyükten küçüğe sıralanır."""
    if QGuiApplication.instance() is None:
        raise RuntimeError("QGuiApplication yok")
    several = len({r.material_new for r in results}) > 1
    rows = []
    for r in results:
        sec = core.compute_bend_section_data(r, dim_mode="OUTER") if r.bend_info else None
        sh = Shape.from_part(r)
        if sec:
            g = sec["section"]
            size = sorted((sec["bend_len"], g["env_w"], g["env_h"]), reverse=True)
        else:
            size = sorted((r.length, r.width) if not sh else (sh.box[2] - sh.box[0], sh.box[3] - sh.box[1]), reverse=True)
        key = (r.thickness, r.material_new if several else "")
        rows.append((key, [-round(v) for v in size], core.natural_sort_key(r.piece or r.filename), r, sec, sh))
    rows.sort(key=lambda q: q[:3])

    pages = []
    for key, grp in groupby(rows, key=lambda q: q[0]):
        items = list(grp)
        cols, lines = next((g for g in GRIDS if len(items) <= g[0] * g[1]), GRIDS[-1])
        step = cols * lines
        pages += [(key, items, items[i:i + step], cols, lines) for i in range(0, len(items), step)]

    spec = core.resolve_standard(standard, lang)
    os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
    writer = QPdfWriter(pdf_path)
    writer.setResolution(300)
    size = QPageSize.Letter if spec.paper_size == "LETTER" else QPageSize.A4
    writer.setPageLayout(QPageLayout(QPageSize(size), QPageLayout.Portrait, QMarginsF(8, 8, 8, 8), QPageLayout.Millimeter))
    writer.setTitle(t("check.title", lang))
    writer.setCreator("Lyta Nest Converter")
    p = QPainter(writer)
    if not p.isActive():
        raise OSError(pdf_path)
    try:
        area = writer.pageLayout().paintRectPixels(writer.resolution())
        sc = min(area.width() / W, area.height() / H)
        p.translate((area.width() - W * sc) / 2.0, 0)
        p.scale(sc, sc)
        mid_left, mid_right = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
        for no, ((thk, mat), items, part, cols, lines) in enumerate(pages, 1):
            if no > 1:
                writer.newPage()
            p.setPen(QColor(INK))
            _fit_text(p, QRectF(0, 0, 440, 34), mid_left, project_name or t("check.title", lang), 26, True, 12)
            _fit_text(p, QRectF(450, 0, W - 450, 40), mid_right, f"{core.fmt_thk(thk)} mm" + (f"  ·  {mat}" if mat else ""), 36, True, 16)
            total = sum(core.parse_qty_int(q[3].qty, default=1) for q in items)
            _fit_text(p, QRectF(0, 36, 440, 20), mid_left, t("check.sum", lang, n=len(items), qty=total), 14)
            _fit_text(p, QRectF(450, 40, W - 450, 18), mid_right, f"{t('pdf.page', lang)} {no} / {len(pages)}", 12)
            cw, ch = (W - GAP * (cols - 1)) / cols, (H - TOP - GAP * (lines - 1)) / lines
            big = cols == 2
            for i, (_, _, _, r, sec, sh) in enumerate(part):
                card = QRectF((i % cols) * (cw + GAP), TOP + (i // cols) * (ch + GAP), cw, ch)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(INK), 1.2))
                p.drawRect(card)
                strip = QRectF(card.left(), card.top(), cw, 34.0 if big else 30.0)
                p.drawLine(strip.bottomLeft(), strip.bottomRight())
                tick = strip.height() - 12.0
                p.drawRect(QRectF(strip.right() - tick - 6, strip.top() + 6, tick, tick))      # sayılınca işaretlenir
                qty_w = 0.36 * cw
                qty_r = strip.right() - tick - 14
                _fit_text(p, QRectF(qty_r - qty_w, strip.top(), qty_w, strip.height()), mid_right,
                          t("check.qty", lang, n=core.parse_qty_int(r.qty, default=1)), 22 if big else 18, True)
                _fit_text(p, QRectF(strip.left() + 8, strip.top(), qty_r - qty_w - strip.left() - 12, strip.height()),
                          mid_left, r.piece or os.path.splitext(r.filename)[0], 24 if big else 20, True)
                art = QRectF(card.left() + 5, strip.bottom() + 4, cw - 10, ch - strip.height() - 8)
                px = 19 if big else 15
                p.save()
                p.setClipRect(art)
                if sec:
                    _draw_bent(p, art, r, sec, px, lang)
                elif sh:
                    _draw_plate(p, art, sh, px)
                else:
                    p.setPen(QColor(INK))
                    _fit_text(p, art, Qt.AlignCenter, r.size_text, px, True)
                p.restore()
    finally:
        p.end()
    return pdf_path
