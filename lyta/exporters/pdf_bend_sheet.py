"""
Lyta Nest Converter - Kıvrılmış Sac Kesiti (2B) ve A4 Abkant Büküm Föyü (PDF).

- draw_folded_section(): Hem program içi önizlemede hem de A4 PDF sayfasında kullanılır.
- export_bend_pdf(): Tüm bükümlü parçaları tek bir A4 Yatay PDF kitapçığında toplar.
"""
from __future__ import annotations

import math
import os
from datetime import datetime

from PySide6.QtCore import Qt, QMarginsF, QPointF, QRectF
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize,
    QPainter, QPainterPath, QPdfWriter, QPen,
)

from lyta import core
from lyta.i18n import t


def _font(px: int, bold: bool = False, family: str = "Segoe UI") -> QFont:
    """Tüm cihazlarda (ekran, QImage, 300-DPI QPdfWriter) birebir aynı mantıksal piksel boyutunda font üretir."""
    f = QFont(family)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def draw_folded_section(
    p: QPainter, rect: QRectF, sec: dict, *, compact: bool = False, lang: str = "tr"
) -> None:
    """Kıvrılmış 2B sac kesitini ISO 128 / ASME Y14.3 kurallarına uygun 45° tarama, sürekli duvarlar ve deliklerle çizer."""
    sec_g = sec.get("section")
    if not sec_g or rect.width() < 40 or rect.height() < 40:
        return

    p.save()
    p.setClipRect(rect)

    sw = max(float(sec_g["sec_w"]), 1e-3)
    sh = max(float(sec_g["sec_h"]), 1e-3)

    pad_x = rect.width() * (0.20 if compact else 0.16)
    pad_top = rect.height() * (0.34 if compact else 0.28)
    pad_bot = rect.height() * (0.28 if compact else 0.22)
    avail_w = max(rect.width() - 2.0 * pad_x, 10.0)
    avail_h = max(rect.height() - pad_top - pad_bot, 10.0)
    sc = min(avail_w / sw, avail_h / sh)

    ox = rect.left() + (rect.width() - sw * sc) / 2.0
    oy = rect.top() + pad_top + (avail_h + sh * sc) / 2.0

    def m(pt: tuple[float, float]) -> QPointF:
        return QPointF(ox + pt[0] * sc, oy - pt[1] * sc)

    # 1. Kesit profilinin içini beyaz tabanla temizle (kesilen delik içleri taranmadan beyaz kalacak)
    poly_pts = sec_g["thick_poly"]
    outer_path = QPainterPath()
    if len(poly_pts) >= 3:
        outer_path.moveTo(m(poly_pts[0]))
        for pt in poly_pts[1:]:
            outer_path.lineTo(m(pt))
        outer_path.closeSubpath()
        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.NoPen)
        p.drawPath(outer_path)

    # 2. Dolu çelik bölgeleri (kesilen delikler hariç): açık çelik dolgusu + keskin 45° tarama çizgileri
    solid_quads = core.compute_section_solid_quads(sec_g)
    solid_path = QPainterPath()
    for quad in solid_quads:
        if len(quad) >= 3:
            qp = QPainterPath(m(quad[0]))
            for pt in quad[1:]:
                qp.lineTo(m(pt))
            qp.closeSubpath()
            solid_path.addPath(qp)

    if not solid_path.isEmpty():
        p.setBrush(QColor("#e2ebf7"))
        p.setPen(Qt.NoPen)
        p.drawPath(solid_path)

        # Kırpılmış 45° çapraz tarama (300-DPI PDF ve ekranda net görünür)
        p.save()
        p.setClipPath(solid_path, Qt.IntersectClip)
        br = solid_path.boundingRect().adjusted(-4.0, -4.0, 4.0, 4.0)
        step = 5.5 if compact else 6.8
        p.setPen(QPen(QColor("#5b7499"), 0.7 if compact else 0.85))
        span_h = br.height()
        x_cur = br.left() - span_h
        while x_cur <= br.right() + span_h:
            p.drawLine(QPointF(x_cur, br.bottom()), QPointF(x_cur + span_h, br.top()))
            x_cur += step
        p.restore()

    # 3. Sacın sürekli dış ve iç kenar profili (ASLA koparılmaz — delik arkasında sac devam eder!)
    if not outer_path.isEmpty():
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#1e3a8a"), 1.8 if compact else 2.2))
        p.drawPath(outer_path)

    # 4. Delik duvarları (kesilenler dolu çizgi, gizliler kesikli) ve nokta-kesik eksen çizgisi
    for sh in sec_g.get("sec_holes") or []:
        p_lb, p_lt = m(sh["lo_bot"]), m(sh["lo_top"])
        p_hb, p_ht = m(sh["hi_bot"]), m(sh["hi_top"])
        if sh["is_cut"]:
            p.setPen(QPen(QColor("#1e3a8a"), 1.5 if compact else 1.9))
        else:
            p.setPen(QPen(QColor("#64748b"), 1.0 if compact else 1.2, Qt.DashLine))
        p.drawLine(p_lb, p_lt)
        p.drawLine(p_hb, p_ht)
        p.setPen(QPen(QColor("#ea580c"), 0.9 if compact else 1.15, Qt.DashDotLine))
        p.drawLine(m(sh["cl_bot"]), m(sh["cl_top"]))

    placed_rects: list[QRectF] = []

    # Kol / segment uzunlukları: seçili dış veya iç yüzeyin köşelerinden gerçek CAD ölçü çizgisi
    p.setFont(_font(10 if compact else 11, bold=True))
    fm_leg = p.fontMetrics()
    dim_off = 12.0 if compact else 17.0
    dim_blue = QColor("#1d4ed8")
    for sg in sec_g["segments"]:
        a0 = m(sg["dim_p1"])
        b0 = m(sg["dim_p2"])
        dnx, dny = sg["dim_normal"][0], -sg["dim_normal"][1]  # Ekran Y aşağı
        a = QPointF(a0.x() + dnx * dim_off, a0.y() + dny * dim_off)
        b = QPointF(b0.x() + dnx * dim_off, b0.y() + dny * dim_off)
        ext_a = QPointF(a0.x() + dnx * (dim_off + 3.5), a0.y() + dny * (dim_off + 3.5))
        ext_b = QPointF(b0.x() + dnx * (dim_off + 3.5), b0.y() + dny * (dim_off + 3.5))

        p.setPen(QPen(dim_blue, 0.85 if compact else 1.0))
        p.drawLine(a0, ext_a)
        p.drawLine(b0, ext_b)
        p.drawLine(a, b)

        seg_px = math.hypot(b.x() - a.x(), b.y() - a.y())
        if seg_px > 2.0:
            ux, uy = (b.x() - a.x()) / seg_px, (b.y() - a.y()) / seg_px
            for pt_e in (a, b):
                p.drawLine(
                    QPointF(pt_e.x() - (ux + dnx) * 2.5, pt_e.y() - (uy + dny) * 2.5),
                    QPointF(pt_e.x() + (ux + dnx) * 2.5, pt_e.y() + (uy + dny) * 2.5),
                )

        txt = core.fmt_mm(sg["length"])
        tw = fm_leg.horizontalAdvance(txt) + 6
        th = fm_leg.height() + 2
        mx_d, my_d = (a.x() + b.x()) / 2.0, (a.y() + b.y()) / 2.0
        txt_off = 8.0 if compact else 10.0
        lx = mx_d + dnx * txt_off
        ly = my_d + dny * txt_off
        lrect = QRectF(
            max(rect.left() + 4, min(lx - tw / 2.0, rect.right() - tw - 4)),
            max(rect.top() + 4, min(ly - th / 2.0, rect.bottom() - th - 18)),
            tw, th,
        )
        p.setBrush(QColor(255, 255, 255, 228))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(lrect, 3, 3)
        p.setPen(dim_blue)
        p.drawText(lrect, Qt.AlignCenter, txt)
        placed_rects.append(lrect)

    # Büküm köşeleri ve açı rozetleri
    p.setFont(_font(10 if compact else 11, bold=True))
    fm_b = p.fontMetrics()
    n_corners = len(sec_g["corners"])

    for crn in sec_g["corners"]:
        cp = m(crn["pt"])
        p.setBrush(QColor("#dc2626"))
        p.setPen(QPen(QColor("#ffffff"), 1.0))
        p.drawEllipse(cp, 3.0 if compact else 3.8, 3.0 if compact else 3.8)

        ox_d, oy_d = crn["out_dir"]
        sx_d, sy_d = ox_d, -oy_d
        tag = f"B{crn['index']}: " if n_corners > 1 else ""
        arrow = "↑" if crn["dir_up"] else "↓"
        b_val = core.format_angle_val(crn["bend_angle"])
        i_val = core.format_angle_val(crn["inner_angle"])
        in_word = t("pdf.inner_short", lang)
        lbl = f"{tag}{arrow} {b_val}°" if compact else f"{tag}{arrow} {b_val}° ({in_word} {i_val}°)"

        tw = fm_b.horizontalAdvance(lbl) + 9
        th = fm_b.height() + 4
        dist = 24.0 if compact else 34.0
        cx_b = cp.x() + sx_d * dist
        cy_b = cp.y() + sy_d * dist
        if compact and sy_d < -0.2:
            cx_b = cp.x() + (1.0 if cp.x() >= rect.center().x() else -1.0) * (tw / 2.0 + 6.0)
            cy_b = min(cp.y() - th - 10.0, rect.top() + 18.0)
            bx = max(rect.left() + 4, min(cx_b - tw / 2.0, rect.right() - tw - 4))
            by = max(rect.top() + 2, cy_b)
        else:
            bx = max(rect.left() + 4, min(cx_b - tw / 2.0, rect.right() - tw - 4))
            by = max(rect.top() + 4, min(cy_b - th / 2.0, rect.bottom() - th - 18))
        brect = QRectF(bx, by, tw, th)

        tries = 0
        while any(brect.intersects(pr.adjusted(-2, -2, 2, 2)) for pr in placed_rects) and tries < 6:
            brect.translate(0, (th + 3) if sy_d >= 0 else -(th + 3))
            brect.moveLeft(max(rect.left() + 4, min(brect.left(), rect.right() - tw - 4)))
            brect.moveTop(max(rect.top() + 4, min(brect.top(), rect.bottom() - th - 18)))
            tries += 1
        placed_rects.append(brect)

        p.setPen(QPen(QColor("#dc2626"), 0.9, Qt.DashLine))
        p.drawLine(cp, brect.center())

        p.setBrush(QColor(255, 255, 255, 240))
        p.setPen(QPen(QColor("#dc2626"), 1.0))
        p.drawRoundedRect(brect, 4, 4)
        p.setPen(QColor("#b91c1c"))
        p.drawText(brect, Qt.AlignCenter, lbl)

    # Dış envanter / kalınlık notu (alt şerit)
    p.setFont(_font(9 if compact else 11))
    p.setPen(QColor("#475569"))
    mode_txt = t("pdf.sec_foot_inner", lang) if sec.get("dim_mode") == "INNER" else t("pdf.sec_foot_outer", lang)
    mode_part = "" if compact else t("pdf.sec_mode_part", lang, mode=mode_txt)
    foot_txt = t(
        "pdf.sec_foot",
        lang,
        t=core.fmt_thk(sec["t"]),
        mode_part=mode_part,
        w=core.fmt_mm(sec_g["env_w"]),
        h=core.fmt_mm(sec_g["env_h"]),
    )
    p.drawText(QRectF(rect.left() + 4, rect.bottom() - 18, rect.width() - 8, 15), Qt.AlignCenter, foot_txt)
    p.restore()


def _draw_chain_dim(
    p: QPainter,
    pts_px: list[QPointF],
    vals: list[float],
    normal: QPointF,
    offset_px: float,
    col: QColor,
    font: QFont,
) -> None:
    """Açınım kenarı boyunca seri dayama ölçü çizgilerini ve değerlerini çizer."""
    if len(pts_px) < 2 or len(vals) != len(pts_px) - 1:
        return
    p.save()
    p.setFont(font)
    fm = p.fontMetrics()
    sign = 1.0 if offset_px >= 0 else -1.0
    dx_off = normal.x() * offset_px
    dy_off = normal.y() * offset_px
    ext_x = normal.x() * (offset_px + sign * 4.0)
    ext_y = normal.y() * (offset_px + sign * 4.0)

    p.setPen(QPen(col, 0.9))
    for pt in pts_px:
        p.drawLine(pt, QPointF(pt.x() + ext_x, pt.y() + ext_y))

    for i in range(len(pts_px) - 1):
        a = QPointF(pts_px[i].x() + dx_off, pts_px[i].y() + dy_off)
        b = QPointF(pts_px[i + 1].x() + dx_off, pts_px[i + 1].y() + dy_off)
        seg_len = math.hypot(b.x() - a.x(), b.y() - a.y())
        if seg_len < 2.0:
            continue
        p.setPen(QPen(col, 1.0))
        p.drawLine(a, b)
        ux, uy = (b.x() - a.x()) / seg_len, (b.y() - a.y()) / seg_len
        for pt_e in (a, b):
            p.drawLine(
                QPointF(pt_e.x() - (ux + normal.x()) * 3.0, pt_e.y() - (uy + normal.y()) * 3.0),
                QPointF(pt_e.x() + (ux + normal.x()) * 3.0, pt_e.y() + (normal.y() + uy) * 3.0),
            )
        txt = core.fmt_mm(vals[i])
        tw = fm.horizontalAdvance(txt) + 6
        th = fm.height() + 2
        horiz = abs(b.x() - a.x()) >= abs(b.y() - a.y())
        mid = QPointF((a.x() + b.x()) / 2.0, (a.y() + b.y()) / 2.0)
        if horiz:
            trect = QRectF(mid.x() - tw / 2.0, mid.y() + (3.0 if offset_px >= 0 else -th - 2.0), tw, th)
            p.setBrush(QColor(255, 255, 255, 225))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(trect, 2, 2)
            p.setPen(col)
            p.drawText(trect, Qt.AlignCenter, txt)
        else:
            p.save()
            off_n = 8.0 if normal.x() * offset_px >= 0 else -8.0
            p.translate(mid.x() + off_n, mid.y())
            p.rotate(-90.0)
            trect = QRectF(-tw / 2.0, -th / 2.0, tw, th)
            p.setBrush(QColor(255, 255, 255, 230))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(trect, 2, 2)
            p.setPen(col)
            p.drawText(trect, Qt.AlignCenter, txt)
            p.restore()
    p.restore()


def draw_bend_sheet_page(
    p: QPainter,
    page_rect: QRectF,
    res: core.PartResult,
    page_no: int,
    total_pages: int,
    project_name: str = "",
    dim_mode: str = "OUTER",
    lang: str = "tr",
    standard: str = "AUTO",
) -> None:
    """Tek bir bükümlü parça için A4/Letter Yatay Abkant Operatör Büküm Föyü sayfası çizer."""
    spec = core.resolve_standard(standard, lang)
    sec = core.compute_bend_section_data(res, dim_mode=dim_mode)
    if not sec or not res.output_lines:
        return
    outer, inner, holes = core.extract_plate_geometry(res.output_lines)
    if len(outer) < 3:
        return

    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.fillRect(page_rect, QColor("#ffffff"))

    W, H = page_rect.width(), page_rect.height()
    xL, yT = page_rect.left(), page_rect.top()

    # Dış antet çerçevesi
    p.setPen(QPen(QColor("#cbd5e1"), 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawRect(page_rect.adjusted(2, 2, -2, -2))

    # Üst lacivert başlık şeridi
    hdr_h = 62.0
    hdr_rect = QRectF(xL + 2, yT + 2, W - 4, hdr_h)
    p.fillRect(hdr_rect, QColor("#14213d"))

    f_title = _font(17, bold=True)
    f_sub = _font(11)
    f_big = _font(15, bold=True)
    f_lbl = _font(10)

    p.setFont(f_title)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(xL + 16, yT + 8, 360, 24), Qt.AlignLeft | Qt.AlignVCenter, t("pdf.doc_title", lang))
    p.setFont(f_sub)
    p.setPen(QColor("#cbd5e1"))
    sub_txt = (
        f"{t('pdf.project', lang)}: {project_name or '—'}   |   "
        f"{t('pdf.date', lang)}: {datetime.now().strftime(spec.date_fmt)}   |   "
        f"{t('pdf.page', lang)} {page_no} / {total_pages}   |   {spec.short_label}"
    )
    p.drawText(QRectF(xL + 16, yT + 34, 480, 20), Qt.AlignLeft | Qt.AlignVCenter, sub_txt)

    # Üst şerit sağdaki parça künyesi kartları
    poz_txt = res.piece or os.path.splitext(res.filename)[0]
    mat_txt = res.material_new or res.material_old
    meta_items = [
        (t("pdf.meta_pos", lang), poz_txt, 140),
        (t("pdf.meta_qty", lang), res.qty or "1", 72),
        (t("pdf.meta_thk", lang), f"{core.fmt_thk(sec['t'])} mm", 85),
        (t("pdf.meta_mat", lang), mat_txt, 105),
        (t("pdf.meta_flat", lang), f"{core.fmt_mm(sec['plate_w'])} × {core.fmt_mm(sec['plate_h'])}", 145),
    ]
    rx_cur = xL + W - 14
    for lbl, val, cw in reversed(meta_items):
        rx_cur -= cw
        box = QRectF(rx_cur, yT + 10, cw, hdr_h - 18)
        p.fillRect(box, QColor("#22304f"))
        p.setPen(QPen(QColor("#33456b"), 1.0))
        p.drawRect(box)
        p.setFont(f_lbl)
        p.setPen(QColor("#94a3b8"))
        p.drawText(QRectF(box.left() + 6, box.top() + 3, cw - 12, 14), Qt.AlignLeft | Qt.AlignVCenter, lbl)
        p.setFont(f_big)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(box.left() + 6, box.top() + 18, cw - 12, 22), Qt.AlignLeft | Qt.AlignVCenter, val)
        rx_cur -= 8

    # Gövde alanı: Sol %54 Açınım + Dayama Ölçüleri | Sağ %46 Kesit + Büküm Tablosu
    gap = 12.0
    body_top = yT + hdr_h + 12
    body_h = H - hdr_h - 24
    left_w = (W - 24 - gap) * 0.54
    right_w = (W - 24 - gap) - left_w

    left_card = QRectF(xL + 12, body_top, left_w, body_h)
    right_top_h = (body_h - gap) * 0.54
    right_bot_h = (body_h - gap) - right_top_h
    right_top = QRectF(left_card.right() + gap, body_top, right_w, right_top_h)
    right_bot = QRectF(left_card.right() + gap, right_top.bottom() + gap, right_w, right_bot_h)

    def _draw_card_frame(r: QRectF, title: str) -> QRectF:
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor("#cbd5e1"), 1.0))
        p.drawRoundedRect(r, 6, 6)
        hdr_band = QRectF(r.left() + 1, r.top() + 1, r.width() - 2, 26)
        p.fillRect(hdr_band, QColor("#f1f5f9"))
        p.setPen(QPen(QColor("#e2e8f0"), 1.0))
        p.drawLine(QPointF(r.left(), hdr_band.bottom()), QPointF(r.right(), hdr_band.bottom()))
        p.setFont(_font(12, bold=True))
        p.setPen(QColor("#1e293b"))
        p.drawText(hdr_band.adjusted(10, 0, -10, 0), Qt.AlignLeft | Qt.AlignVCenter, title)
        return QRectF(r.left() + 8, hdr_band.bottom() + 6, r.width() - 16, r.bottom() - hdr_band.bottom() - 12)

    # --- SOL KART: 1. Açınım ve Dayama Ölçüleri ---
    flat_area = _draw_card_frame(left_card, t("pdf.card_flat", lang))
    x0, x1 = sec["plate_x0"], sec["plate_x1"]
    y0, y1 = sec["plate_y0"], sec["plate_y1"]
    pw, ph = sec["plate_w"], sec["plate_h"]
    rot90 = ph > pw * 1.45
    vw, vh = (ph, pw) if rot90 else (pw, ph)

    pad_l, pad_r, pad_t, pad_b = 58.0, 56.0, 56.0, 56.0
    sc = min((flat_area.width() - pad_l - pad_r) / vw, (flat_area.height() - pad_t - pad_b) / vh)
    ox = flat_area.left() + pad_l + (flat_area.width() - pad_l - pad_r - vw * sc) / 2.0
    oy = flat_area.top() + pad_t + (flat_area.height() - pad_t - pad_b + vh * sc) / 2.0

    def mf(x: float, y: float) -> QPointF:
        if rot90:
            return QPointF(ox + (y - y0) * sc, oy - (x - x0) * sc)
        return QPointF(ox + (x - x0) * sc, oy - (y - y0) * sc)

    # Dış + iç kontur
    fpath = QPainterPath(mf(*outer[0]))
    for pt in outer[1:]:
        fpath.lineTo(mf(*pt))
    fpath.closeSubpath()
    for ic in inner:
        ip = QPainterPath(mf(*ic[0]))
        for pt in ic[1:]:
            ip.lineTo(mf(*pt))
        ip.closeSubpath()
        fpath.addPath(ip)
    fpath.setFillRule(Qt.OddEvenFill)
    p.setBrush(QColor("#e0ecff"))
    p.setPen(QPen(QColor("#1e3a8a"), 1.5))
    p.drawPath(fpath)

    # Delikler / slotlar
    warn_idx = set((res.bend_info or {}).get("warn_hole_indices", []))
    for idx, hl in enumerate(holes):
        is_w = idx in warn_idx
        ec = QColor("#d97706") if is_w else QColor("#1e3a8a")
        fc = QColor("#fef3c7") if is_w else QColor("#ffffff")
        r_px = max(1.2, hl.d / 2.0 * sc)
        c1 = mf(hl.x, hl.y)
        if hl.ex or hl.ey:
            c2 = mf(hl.x + hl.ex, hl.y + hl.ey)
            sp = QPainterPath(c1)
            sp.lineTo(c2)
            p.save()
            p.setPen(QPen(ec, 2.0 * r_px + 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(sp)
            p.setPen(QPen(fc, 2.0 * r_px, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(sp)
            p.restore()
        else:
            p.setBrush(fc)
            p.setPen(QPen(ec, 1.2))
            p.drawEllipse(c1, r_px, r_px)

    # Büküm çizgileri ve B1/B2 rozetleri
    bends = (res.bend_info or {}).get("bends") or []
    p.setFont(_font(11, bold=True))
    fm_bdg = p.fontMetrics()
    b_rects: list[QRectF] = []
    for idx, b in enumerate(bends, 1):
        p.setPen(QPen(QColor("#dc2626"), 1.8, Qt.DashLine))
        p1s, p2s = mf(b.x1, b.y1), mf(b.x2, b.y2)
        p.drawLine(p1s, p2s)

        arrow = "↑" if b.angle >= 0 else "↓"
        lbl = f"B{idx}: {arrow} {core.format_angle_val(b.angle)}°"
        tw = fm_bdg.horizontalAdvance(lbl) + 8
        th = fm_bdg.height() + 3
        smx, smy = (p1s.x() + p2s.x()) / 2.0, (p1s.y() + p2s.y()) / 2.0
        horiz_s = abs(p1s.y() - p2s.y()) < abs(p1s.x() - p2s.x())
        if horiz_s:
            side = -1.0 if smy > flat_area.center().y() else 1.0
            brect = QRectF(smx - tw / 2.0, smy + side * 10.0 - th / 2.0, tw, th)
        else:
            brect = QRectF(smx - tw / 2.0, smy - th - 6.0, tw, th)
        while any(brect.intersects(pr.adjusted(-2, -2, 2, 2)) for pr in b_rects):
            brect.translate(0, th + 3 if horiz_s else -(th + 3))
        b_rects.append(brect)
        p.setBrush(QColor(255, 255, 255, 240))
        p.setPen(QPen(QColor("#dc2626"), 1.0))
        p.drawRoundedRect(brect, 3, 3)
        p.setPen(QColor("#b91c1c"))
        p.drawText(brect, Qt.AlignCenter, lbl)

    # Seri dayama ölçü zincirleri (Sol/Sağ veya Alt/Üst)
    f_dim = _font(11)
    dim_col = QColor("#1d4ed8")
    p_ch = sec["primary_chain"]
    s_ch = sec["secondary_chain"]

    if sec["axis"] == "X":
        # Y = y1 (Üst kenar) & Y = y0 (Alt kenar)
        pts_1 = [mf(v, y1) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
        norm_1 = QPointF(0.0, -1.0) if not rot90 else QPointF(1.0, 0.0)
        norm_2 = QPointF(0.0, 1.0) if not rot90 else QPointF(-1.0, 0.0)
        _draw_chain_dim(p, pts_1, p_ch["segments"], norm_1, 18.0, dim_col, f_dim)
        if s_ch:
            pts_2 = [mf(v, y0) for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
            _draw_chain_dim(p, pts_2, s_ch["segments"], norm_2, 18.0, QColor("#0f766e"), f_dim)
            _draw_chain_dim(p, [mf(x0, y1), mf(x1, y1)], [pw], norm_1, 44.0, QColor("#475569"), f_dim)
        else:
            _draw_chain_dim(p, [mf(x0, y0), mf(x1, y0)], [pw], norm_2, 18.0, QColor("#475569"), f_dim)
        # Büküm boyu
        pts_len = [mf(x0, y0), mf(x0, y1)]
        norm_len = QPointF(-1.0, 0.0) if not rot90 else QPointF(0.0, 1.0)
        _draw_chain_dim(p, pts_len, [ph], norm_len, 24.0, QColor("#475569"), f_dim)
    else:
        pts_1 = [mf(x1, v) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
        norm_1 = QPointF(1.0, 0.0) if not rot90 else QPointF(0.0, -1.0)
        norm_2 = QPointF(-1.0, 0.0) if not rot90 else QPointF(0.0, 1.0)
        _draw_chain_dim(p, pts_1, p_ch["segments"], norm_1, 18.0, dim_col, f_dim)
        if s_ch:
            pts_2 = [mf(x0, v) for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
            _draw_chain_dim(p, pts_2, s_ch["segments"], norm_2, 18.0, QColor("#0f766e"), f_dim)
            _draw_chain_dim(p, [mf(x1, y0), mf(x1, y1)], [ph], norm_1, 44.0, QColor("#475569"), f_dim)
        else:
            _draw_chain_dim(p, [mf(x0, y0), mf(x0, y1)], [ph], norm_2, 18.0, QColor("#475569"), f_dim)
        pts_len = [mf(x0, y0), mf(x1, y0)]
        norm_len = QPointF(0.0, 1.0) if not rot90 else QPointF(-1.0, 0.0)
        _draw_chain_dim(p, pts_len, [pw], norm_len, 24.0, QColor("#475569"), f_dim)

    if rot90:
        p.setFont(_font(10))
        p.setPen(QColor("#64748b"))
        p.drawText(QRectF(flat_area.left(), flat_area.top(), flat_area.width() - 4, 15), Qt.AlignRight | Qt.AlignVCenter, t("pdf.rot90", lang))

    # --- SAĞ ÜST KART: 2. Kesit A-A (Kıvrılmış Hali) ---
    sec_title = (
        t("pdf.card_sec_inner", lang)
        if sec.get("dim_mode") == "INNER"
        else t("pdf.card_sec_outer", lang)
    )
    sec_area = _draw_card_frame(right_top, sec_title)
    draw_folded_section(p, sec_area, sec, compact=False, lang=lang)

    # --- SAĞ ALT KART: 3. Abkant Operatör Büküm Tablosu ---
    tab_area = _draw_card_frame(right_bot, t("pdf.card_table", lang))
    col_specs = [
        (t("pdf.col_no", lang), 0.06),
        (t("pdf.col_left", lang), 0.16),
        (t("pdf.col_right", lang), 0.16),
        (t("pdf.col_dir", lang), 0.11),
        (t("pdf.col_angle", lang), 0.16),
        (t("pdf.col_inner", lang), 0.19),
        (t("pdf.col_len", lang), 0.16),
    ]
    tw_tot = tab_area.width()
    rh = 24.0
    th_hdr = 24.0
    tx0, ty0 = tab_area.left(), tab_area.top()

    # Tablo başlığı (sütun genişliğine göre taşma olmadan otomatik punto sığdırma)
    p.fillRect(QRectF(tx0, ty0, tw_tot, th_hdr), QColor("#e2e8f0"))
    p.setPen(QColor("#1e293b"))
    cx_t = tx0
    for cname, frac in col_specs:
        cw_t = tw_tot * frac
        avail_w = max(12.0, cw_t - 4.0)
        hdr_f = _font(10, bold=True)
        for sz in (10, 9, 8):
            cand = _font(sz, bold=True)
            if QFontMetricsF(cand).horizontalAdvance(cname) <= avail_w:
                hdr_f = cand
                break
            hdr_f = cand
        p.setFont(hdr_f)
        p.drawText(QRectF(cx_t + 2, ty0, cw_t - 4, th_hdr), Qt.AlignCenter, cname)
        cx_t += cw_t

    ty_r = ty0 + th_hdr
    p.setFont(_font(10))
    for i_r, row in enumerate(sec["schedule"]):
        r_h = rh if row["alt_from_start"] is None else 32.0
        row_rect = QRectF(tx0, ty_r, tw_tot, r_h)
        if i_r % 2 == 1:
            p.fillRect(row_rect, QColor("#f8fafc"))
        p.setPen(QPen(QColor("#e2e8f0"), 0.8))
        p.drawLine(QPointF(tx0, ty_r + r_h), QPointF(tx0 + tw_tot, ty_r + r_h))

        s_str = core.fmt_mm(row["from_start"])
        e_str = core.fmt_mm(row["from_end"])
        if row["alt_from_start"] is not None:
            top_w, bot_w = t("pdf.top_lbl", lang), t("pdf.bot_lbl", lang)
            s_str = f"{top_w}: {core.fmt_mm(row['from_start'])}\n{bot_w}: {core.fmt_mm(row['alt_from_start'])}"
            e_str = f"{top_w}: {core.fmt_mm(row['from_end'])}\n{bot_w}: {core.fmt_mm(row['alt_from_end'])}"
        dir_str = t("pdf.dir_up", lang) if row["dir_up"] else t("pdf.dir_down", lang)
        vals_r = [
            f"B{row['index']}",
            s_str,
            e_str,
            dir_str,
            f"{core.format_angle_val(row['bend_angle'])}°",
            f"{core.format_angle_val(row['inner_angle'])}°",
            core.fmt_mm(row["bend_len"]),
        ]
        cx_t = tx0
        for idx_c, ((_, frac), v_txt) in enumerate(zip(col_specs, vals_r)):
            cw_t = tw_tot * frac
            if idx_c in (0, 5):
                p.setFont(_font(11, bold=True))
                p.setPen(QColor("#1e3a8a") if idx_c == 0 else QColor("#b91c1c"))
            elif idx_c == 3:
                p.setFont(_font(10, bold=True))
                p.setPen(QColor("#0f766e") if row["dir_up"] else QColor("#7c3aed"))
            else:
                p.setFont(_font(10))
                p.setPen(QColor("#1f2937"))
            p.drawText(QRectF(cx_t + 3, ty_r + 1, cw_t - 6, r_h - 2), Qt.AlignCenter, v_txt)
            cx_t += cw_t
        ty_r += r_h

    # Operatör açıklayıcı notlar
    note_y = ty_r + 8
    if note_y + 20 < tab_area.bottom():
        warns_pdf: list[str] = []
        if sec.get("is_tapered"):
            warns_pdf.append(t("pdf.warn_tapered", lang))
        if sec.get("bd_zero"):
            warns_pdf.append(t("pdf.warn_bd_zero", lang))
        for w_msg in warns_pdf:
            warn_r = QRectF(tx0, note_y, tw_tot, 22.0)
            p.fillRect(warn_r, QColor("#fef3c7"))
            p.setPen(QPen(QColor("#d97706"), 0.8))
            p.drawRect(warn_r)
            p.setFont(_font(10, bold=True))
            p.setPen(QColor("#92400e"))
            p.drawText(warn_r.adjusted(6, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter, w_msg)
            note_y += 25.0
        p.setFont(_font(10))
        p.setPen(QColor("#475569"))
        op_note = t("pdf.op_note", lang)
        p.drawText(
            QRectF(tx0, note_y, tw_tot, max(24.0, tab_area.bottom() - note_y)),
            Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
            op_note,
        )

    p.restore()


def export_bend_pdf(
    bent_results: list[core.PartResult],
    pdf_path: str,
    project_name: str = "",
    dim_mode: str = "OUTER",
    lang: str = "tr",
    standard: str = "AUTO",
) -> str:
    """Tüm bükümlü parçaları tek bir A4 / US Letter Yatay Abkant Büküm Föyü PDF dosyasında toplar."""
    spec = core.resolve_standard(standard, lang)
    valid = [r for r in bent_results if core.compute_bend_section_data(r, dim_mode=dim_mode) is not None]
    if not valid:
        raise ValueError("PDF için bükümlü parça bulunamadı")
    os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)

    page_size = QPageSize(QPageSize.Letter) if spec.paper_size == "LETTER" else QPageSize(QPageSize.A4)
    writer = QPdfWriter(pdf_path)
    writer.setResolution(300)
    layout = QPageLayout(
        page_size,
        QPageLayout.Landscape,
        QMarginsF(8, 8, 8, 8),
        QPageLayout.Millimeter,
    )
    writer.setPageLayout(layout)
    writer.setTitle(t("pdf.doc_title", lang))
    writer.setCreator("Lyta Nest Converter")

    painter = QPainter(writer)
    try:
        # 300 DPI sayfa içeriğini 1120 × 790 mantıksal koordinat sistemine ölçekle
        paint_rect = writer.pageLayout().paintRectPixels(writer.resolution())
        logical_w, logical_h = 1120.0, 790.0
        scale = min(paint_rect.width() / logical_w, paint_rect.height() / logical_h)
        total = len(valid)
        for idx, res in enumerate(valid, 1):
            if idx > 1:
                writer.newPage()
            painter.save()
            dx_c = (paint_rect.width() - logical_w * scale) / 2.0
            dy_c = (paint_rect.height() - logical_h * scale) / 2.0
            painter.translate(dx_c, dy_c)
            painter.scale(scale, scale)
            draw_bend_sheet_page(
                painter, QRectF(0, 0, logical_w, logical_h), res, idx, total,
                project_name, dim_mode=dim_mode, lang=lang, standard=spec.code,
            )
            painter.restore()
    finally:
        painter.end()
    return pdf_path


def render_page_to_png(
    res: core.PartResult,
    png_path: str,
    project_name: str = "",
    dim_mode: str = "OUTER",
    lang: str = "tr",
    standard: str = "AUTO",
) -> str:
    """Test ve önizleme amaçlı tek sayfa Abkant Büküm Föyünü yüksek çözünürlüklü PNG'ye çizer."""
    img = QImage(1680, 1185, QImage.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    try:
        p.scale(1.5, 1.5)
        draw_bend_sheet_page(
            p, QRectF(0, 0, 1120, 790), res, 1, 1,
            project_name, dim_mode=dim_mode, lang=lang, standard=standard,
        )
    finally:
        p.end()
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    img.save(png_path)
    return png_path
