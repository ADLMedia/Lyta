"""
Lyta Exporters — Resimli parça listesi PDF'i (gönderim paketine eklenir).
"""
from __future__ import annotations

import os

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen

from lyta import core
from lyta.core.shape import Shape, flatten
from lyta.core.summary import part_weight
from lyta.exporters.pdf_bend_sheet import _fit_text, _font
from lyta.i18n import t

W, H = 760.0, 1090.0
ROW_H, TOP, HEAD_H = 62.0, 64.0, 26.0
#        anahtar, genişlik, hizalama
COLS = (
    ("shape", 104.0, Qt.AlignCenter), ("pos", 146.0, Qt.AlignLeft), ("thickness", 76.0, Qt.AlignCenter),
    ("material", 108.0, Qt.AlignCenter), ("size", 122.0, Qt.AlignCenter), ("qty", 60.0, Qt.AlignCenter),
    ("kg", 66.0, Qt.AlignRight), ("kg_total", 78.0, Qt.AlignRight),
)


def draw_shape(p: QPainter, box: QRectF, shape: Shape, line: str = "#111111", fill: str = "#eef1f5") -> None:
    """Parçayı kutuya sığdırıp çizer (delikler boş)."""
    x0, y0, x1, y1 = shape.box
    w, h = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    sc = min(box.width() / w, box.height() / h)
    ox, oy = box.center().x() - w * sc / 2.0, box.center().y() + h * sc / 2.0

    def m(x: float, y: float) -> QPointF:
        return QPointF(ox + (x - x0) * sc, oy - (y - y0) * sc)

    body = QPainterPath()
    body.setFillRule(Qt.OddEvenFill)
    for ring in (shape.outer, *shape.inner):
        pts = flatten(ring)
        body.moveTo(m(*pts[0]))
        for q in pts[1:]:
            body.lineTo(m(*q))
        body.closeSubpath()
    p.setBrush(QColor(fill))
    p.setPen(QPen(QColor(line), 1.0))
    p.drawPath(body)
    for hl in shape.holes:
        r = max(0.8, hl.d / 2.0 * sc)
        a, b = m(hl.x, hl.y), m(hl.x + hl.ex, hl.y + hl.ey)
        slot = QPainterPath(a)
        slot.lineTo(b if a != b else a + QPointF(0.01, 0.0))
        p.setPen(QPen(QColor(line), 2.0 * r + 1.0, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(slot)
        p.setPen(QPen(QColor("#ffffff"), max(0.4, 2.0 * r - 1.0), Qt.SolidLine, Qt.RoundCap))
        p.drawPath(slot)
    p.setPen(QPen(QColor(line), 1.0, Qt.DashLine))
    for b in shape.bends:
        p.drawLine(m(b.x1, b.y1), m(b.x2, b.y2))


def export_part_list_pdf(
    results: list[core.PartResult], pdf_path: str, project_name: str = "", lang: str = "tr", standard: str = "AUTO"
) -> str:
    """Her satırda parçanın şekli, pozu, kalınlığı, malzemesi, ebadı, adedi ve ağırlığı olan liste."""
    rows = [(r, sh) for r in results for sh in (Shape.from_part(r),) if sh]
    rows.sort(key=lambda q: (q[0].material_new, q[0].thickness, core.natural_sort_key(q[0].piece)))
    spec = core.resolve_standard(standard, lang)
    os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
    writer = QPdfWriter(pdf_path)
    writer.setResolution(300)
    size = QPageSize.Letter if spec.paper_size == "LETTER" else QPageSize.A4
    writer.setPageLayout(QPageLayout(QPageSize(size), QPageLayout.Portrait, QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter))
    writer.setTitle(t("plist.title", lang))
    writer.setCreator("Lyta Nest Converter")

    per_page = int((H - TOP - HEAD_H - 40.0) // ROW_H)
    pages = max(1, -(-len(rows) // per_page))
    total_qty = sum(core.parse_qty_int(r.qty, default=1) for r, _ in rows)
    total_kg = sum(core.parse_qty_int(r.qty, default=1) * part_weight(r, sh) for r, sh in rows)
    p = QPainter(writer)
    try:
        area = writer.pageLayout().paintRectPixels(writer.resolution())
        sc = min(area.width() / W, area.height() / H)
        p.translate((area.width() - W * sc) / 2.0, 0)
        p.scale(sc, sc)
        for page in range(pages):
            if page:
                writer.newPage()
            p.setPen(QColor("#111111"))
            _fit_text(p, QRectF(0, 0, 520, 30), Qt.AlignLeft | Qt.AlignVCenter, project_name or t("plist.title", lang), 22, bold=True)
            p.setFont(_font(12))
            p.drawText(QRectF(0, 32, 520, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       t("plist.sum", lang, n=len(rows), qty=total_qty, kg=f"{total_kg:,.1f}"))
            p.drawText(QRectF(520, 0, W - 520, 30), Qt.AlignRight | Qt.AlignVCenter, f"{page + 1} / {pages}")
            x, y = 0.0, TOP
            p.fillRect(QRectF(0, y, W, HEAD_H), QColor("#e6e9ee"))
            for key, w, al in COLS:
                p.setPen(QColor("#111111"))
                _fit_text(p, QRectF(x + 5, y, w - 10, HEAD_H), al | Qt.AlignVCenter, t(f"plist.{key}", lang), 11, bold=True, min_px=7)
                x += w
            y += HEAD_H
            for r, sh in rows[page * per_page:(page + 1) * per_page]:
                n, kg = core.parse_qty_int(r.qty, default=1), part_weight(r, sh)
                bends = ", ".join(core.format_bend_label(b.angle) for b in sh.bends)
                vals = ("", r.piece or r.filename, f"{core.fmt_thk(r.thickness)} mm", r.material_new or r.material_old,
                        r.size_text, str(n), f"{kg:.2f}", f"{kg * n:.1f}")
                draw_shape(p, QRectF(8, y + 7, COLS[0][1] - 16, ROW_H - 14), sh)
                x = 0.0
                for (key, w, al), val in zip(COLS, vals):
                    p.setPen(QColor("#111111"))
                    cell = QRectF(x + 5, y, w - 10, ROW_H)
                    if key == "pos" and bends:
                        _fit_text(p, cell.adjusted(0, 12, 0, -28), al | Qt.AlignVCenter, val, 15, bold=True)
                        _fit_text(p, cell.adjusted(0, 32, 0, -10), al | Qt.AlignVCenter, bends, 11)
                    elif val:
                        big = key in ("pos", "qty")
                        _fit_text(p, cell, al | Qt.AlignVCenter, val, 15 if big else 13, bold=big)
                    x += w
                y += ROW_H
                p.setPen(QPen(QColor("#b8bec8"), 0.7))
                p.drawLine(QPointF(0, y), QPointF(W, y))
    finally:
        p.end()
    return pdf_path
