"""
Lyta Nest Converter - Kıvrılmış Sac Kesiti (2B) ve A4 Abkant Büküm Föyü (PDF).

- draw_folded_section(): Hem program içi önizlemede hem de A4 PDF sayfasında kullanılır.
- export_bend_pdf(): Tüm bükümlü parçaları tek bir A4 Yatay PDF kitapçığında toplar.

Föy siyah-beyaz yazıcıda okunacak şekilde çizilir: beyaz zemin, siyah çizgi, büyük yazı.
Renk bilgi taşımaz; büküm çizgisi kesik, yön ise ok ve yazıyla belirtilir.
"""
from __future__ import annotations

import math
import os
from datetime import datetime

from PySide6.QtCore import Qt, QMarginsF, QPointF, QRectF
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize,
    QPainter, QPainterPath, QPdfWriter, QPen, QPolygonF,
)

from lyta import core
from lyta.i18n import t


INK = "#000000"


def _font(px: int, bold: bool = False, family: str = "Segoe UI") -> QFont:
    """Tüm cihazlarda (ekran, QImage, 300-DPI QPdfWriter) birebir aynı mantıksal piksel boyutunda font üretir."""
    f = QFont(family)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def _mm(v: float) -> str:
    """Föy ölçüsü: 0,1 mm hassasiyet, tam sayıysa ondalıksız (dayama ölçüsü yuvarlanıp kaybolmasın)."""
    return core.fmt_mm(float(v))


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

    ink = QColor("#1e3a8a" if compact else INK)
    pad_x = rect.width() * 0.20 if compact else 84.0
    pad_top = rect.height() * 0.34 if compact else 44.0
    pad_bot = rect.height() * 0.28 if compact else 62.0
    avail_w = max(rect.width() - 2.0 * pad_x, 10.0)
    avail_h = max(rect.height() - pad_top - pad_bot, 10.0)
    sc = min(avail_w / sw, avail_h / sh)

    ox = rect.left() + (rect.width() - sw * sc) / 2.0
    oy = rect.top() + pad_top + (avail_h + sh * sc) / 2.0

    def m(pt: tuple[float, float]) -> QPointF:
        return QPointF(ox + pt[0] * sc, oy - pt[1] * sc)

    # 1. Kesit profilinin içini beyaz tabanla temizle (kesilen delik içleri taranmadan beyaz kalacak)
    poly_pts = sec_g["outline"]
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
        p.setBrush(QColor("#e2ebf7" if compact else "#ffffff"))
        p.setPen(Qt.NoPen)
        p.drawPath(solid_path)

        # Kırpılmış 45° çapraz tarama (300-DPI PDF ve ekranda net görünür)
        p.save()
        p.setClipPath(solid_path, Qt.IntersectClip)
        br = solid_path.boundingRect().adjusted(-4.0, -4.0, 4.0, 4.0)
        step = 5.5 if compact else 6.8
        p.setPen(QPen(QColor("#5b7499" if compact else "#777777"), 0.7))
        span_h = br.height()
        x_cur = br.left() - span_h
        while x_cur <= br.right() + span_h:
            p.drawLine(QPointF(x_cur, br.bottom()), QPointF(x_cur + span_h, br.top()))
            x_cur += step
        p.restore()

    # 3. Sacın sürekli dış ve iç kenar profili (ASLA koparılmaz — delik arkasında sac devam eder!)
    if not outer_path.isEmpty():
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 1.8 if compact else 2.2))
        p.drawPath(outer_path)

    # 4. Delik duvarları (kesilenler dolu çizgi, gizliler kesikli) ve nokta-kesik eksen çizgisi
    for sh in sec_g.get("sec_holes") or []:
        p_lb, p_lt = m(sh["lo_bot"]), m(sh["lo_top"])
        p_hb, p_ht = m(sh["hi_bot"]), m(sh["hi_top"])
        if sh["is_cut"]:
            p.setPen(QPen(ink, 1.5))
        else:
            p.setPen(QPen(QColor("#64748b"), 1.0, Qt.DashLine))
        p.drawLine(p_lb, p_lt)
        p.drawLine(p_hb, p_ht)
        p.setPen(QPen(QColor("#ea580c" if compact else INK), 0.9 if compact else 0.7, Qt.DashDotLine))
        p.drawLine(m(sh["cl_bot"]), m(sh["cl_top"]))

    placed_rects: list[QRectF] = []
    foot = 18.0 if compact else 0.0

    # Kol / segment uzunlukları: seçili dış veya iç yüzeyin köşelerinden gerçek CAD ölçü çizgisi
    many = sec_g["many"]
    p.setFont(_font(10 if compact else (13 if many else 17), bold=True))
    fm_leg = p.fontMetrics()
    dim_off = 12.0 if compact else 17.0
    dim_blue = QColor("#1d4ed8" if compact else INK)
    legs = sec_g["segments"]
    if many:
        # Silindirik sac: tek tek kol boyu tabloda; çizimde yalnız iki uçtaki düz kollar ölçülenir
        legs = [sg for sg in (legs[0], legs[-1]) if sg["length"] * sc > 40.0]
    for sg in legs:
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

        txt = core.fmt_mm(sg["length"]) if compact else _mm(sg["length"])
        tw = fm_leg.horizontalAdvance(txt) + 6
        th = fm_leg.height() + 2
        mx_d, my_d = (a.x() + b.x()) / 2.0, (a.y() + b.y()) / 2.0
        txt_off = 8.0 if compact else (tw * abs(dnx) + th * abs(dny)) / 2.0 + 2.0
        lx = mx_d + dnx * txt_off
        ly = my_d + dny * txt_off
        lrect = QRectF(
            max(rect.left() + 4, min(lx - tw / 2.0, rect.right() - tw - 4)),
            max(rect.top() + 4, min(ly - th / 2.0, rect.bottom() - th - foot)),
            tw, th,
        )
        p.setBrush(QColor(255, 255, 255, 228))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(lrect, 3, 3)
        p.setPen(dim_blue)
        p.drawText(lrect, Qt.AlignCenter, txt)
        placed_rects.append(lrect)

    # Büküm köşeleri ve açı rozetleri
    p.setFont(_font(10 if compact else 15, bold=True))
    fm_b = p.fontMetrics()
    n_corners = len(sec_g["corners"])
    if many:
        # Bütünün ölçüsü ve numara aralığı; açılar tabloda
        radii = sorted({round(c["radius"]) for c in sec_g["corners"] if c["radius"] > 0})
        turn = sum(c["bend_angle"] * (1 if c["dir_up"] else -1) for c in sec_g["corners"])
        note = [] if compact else [f"{_mm(sec_g['env_w'])} × {_mm(sec_g['env_h'])}"]
        note += [f"B1–B{n_corners}: {core.format_angle_val(turn)}°"]
        if radii:
            note.append(f"R {radii[0]}" if len(radii) == 1 else f"R {radii[0]}–{radii[-1]}")
        p.setPen(ink)
        p.drawText(rect.adjusted(4, 0, -4, -(foot + 2.0)), Qt.AlignHCenter | Qt.AlignBottom, "   ·   ".join(note))

    for crn in ([] if many else sec_g["corners"]):
        cp = m(crn["pt"])
        if compact:
            p.setBrush(QColor("#dc2626"))
            p.setPen(QPen(QColor("#ffffff"), 1.0))
            p.drawEllipse(cp, 3.0, 3.0)

        ox_d, oy_d = crn["out_dir"]
        sx_d, sy_d = ox_d, -oy_d
        tag = f"B{crn['index']}: " if n_corners > 1 else ""
        arrow = "↑" if crn["dir_up"] else "↓"
        b_val = core.format_angle_val(crn["bend_angle"])
        i_val = core.format_angle_val(crn["inner_angle"])
        # Föyde kesit üstünde tek açı yazar: abkanta girilen iç açı
        lbl = f"{tag}{arrow} {b_val}°" if compact else f"B{crn['index']}  {t('pdf.inner_short', lang)} {i_val}°"

        tw = fm_b.horizontalAdvance(lbl) + 9
        th = fm_b.height() + 4
        dist = 24.0 if compact else 62.0
        cx_b = cp.x() + sx_d * dist
        cy_b = cp.y() + sy_d * dist
        if compact and sy_d < -0.2:
            cx_b = cp.x() + (1.0 if cp.x() >= rect.center().x() else -1.0) * (tw / 2.0 + 6.0)
            cy_b = min(cp.y() - th - 10.0, rect.top() + 18.0)
            bx = max(rect.left() + 4, min(cx_b - tw / 2.0, rect.right() - tw - 4))
            by = max(rect.top() + 2, cy_b)
        else:
            bx = max(rect.left() + 4, min(cx_b - tw / 2.0, rect.right() - tw - 4))
            by = max(rect.top() + 4, min(cy_b - th / 2.0, rect.bottom() - th - foot))
        brect = QRectF(bx, by, tw, th)

        tries = 0
        while any(brect.intersects(pr.adjusted(-2, -2, 2, 2)) for pr in placed_rects) and tries < 6:
            brect.translate(0, (th + 3) if sy_d >= 0 else -(th + 3))
            brect.moveLeft(max(rect.left() + 4, min(brect.left(), rect.right() - tw - 4)))
            brect.moveTop(max(rect.top() + 4, min(brect.top(), rect.bottom() - th - foot)))
            tries += 1
        placed_rects.append(brect)

        p.setPen(QPen(QColor("#dc2626" if compact else INK), 0.9, Qt.DashLine if compact else Qt.SolidLine))
        p.drawLine(cp, brect.center())

        p.setBrush(QColor(255, 255, 255, 240))
        p.setPen(QPen(QColor("#dc2626" if compact else INK), 1.0))
        p.drawRoundedRect(brect, 4, 4)
        p.setPen(QColor("#b91c1c" if compact else INK))
        p.drawText(brect, Qt.AlignCenter, lbl)

    if not compact:
        p.restore()
        return
    # Dış envanter / kalınlık notu (alt şerit)
    p.setFont(_font(9))
    p.setPen(QColor("#475569"))
    foot_txt = t(
        "pdf.sec_foot",
        lang,
        t=core.fmt_thk(sec["t"]),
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


def turn90(x: float, y: float, box: tuple[float, float, float, float], clockwise: bool) -> tuple[float, float]:
    """Plaka noktasını 90° döndürür (box = x0, y0, x1, y1). Asla aynalamaz: aynalı çizimde büküm yönü ters okunur."""
    x0, y0, x1, y1 = box
    return (y - y0, x1 - x) if clockwise else (y1 - y, x - x0)


def edge_of(sec: dict, chain: dict) -> float:
    """Dayama ölçü zincirinin alındığı kenarın plaka koordinatı."""
    return {
        "bot": sec["plate_y0"], "top": sec["plate_y1"], "left": sec["plate_x0"], "right": sec["plate_x1"],
    }[chain["edge_key"]]


def _print_dim(
    p: QPainter, pts: list[QPointF], vals: list[float], normal: QPointF, offset: float, *, bold: bool = True, sparse: bool = False
) -> None:
    """Ölçü zinciri; yazılar çizginin dışında durur, dar aralıkta bir sıra daha dışarı kaçar."""
    p.save()
    p.setFont(_font(11 if sparse else 17, bold=bold))
    fm = p.fontMetrics()
    th = fm.height()
    moved = [pt + normal * offset for pt in pts]
    p.setPen(QPen(QColor(INK), 0.8))
    for pt, q in zip(pts, moved):
        p.drawLine(pt + normal * 4.0, q + normal * 5.0)
    lift = False
    for a, b, val in zip(moved, moved[1:], vals):
        length = math.hypot(b.x() - a.x(), b.y() - a.y())
        if length < 1.0:
            continue
        u = (b - a) / length
        p.setPen(QPen(QColor(INK), 1.0))
        p.drawLine(a, b)
        for q in (a, b):
            p.drawLine(q - (u + normal) * 4.0, q + (u + normal) * 4.0)
        txt = _mm(val)
        tw = fm.horizontalAdvance(txt) + 6
        if sparse and tw > length:
            continue        # çok bükümlü parçada sığmayan ölçü tabloda okunur
        lift = tw > length and not lift
        c = (a + b) / 2.0 + normal * (th / 2.0 + 2.0 + (th if lift else 0.0))
        p.save()
        p.translate(c)
        if abs(u.y()) > abs(u.x()):
            p.rotate(-90.0)
        r = QRectF(-tw / 2.0, -th / 2.0, tw, th)
        p.fillRect(r.adjusted(0, 2, 0, -2), QColor("#ffffff"))
        p.drawText(r, Qt.AlignCenter, txt)
        p.restore()
    p.restore()


def _clip_band(poly: list[tuple[float, float]], lo: float, hi: float) -> list[tuple[float, float]]:
    """(s, z) çokgeninin lo <= s <= hi aralığında kalan kısmı."""
    for lim, sign in ((lo, 1.0), (hi, -1.0)):
        out: list[tuple[float, float]] = []
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            da, db = (a[0] - lim) * sign, (b[0] - lim) * sign
            if da >= 0:
                out.append(a)
            if (da < 0) != (db < 0):
                f = da / (da - db)
                out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
        poly = out
        if not poly:
            break
    return poly


def _draw_iso(p: QPainter, rect: QRectF, sec: dict, outer, inner, holes) -> None:
    """Bükülmüş parçanın ölçeksiz üç boyutlu görünüşü (açınım konturu kolların üstüne katlanır)."""
    g = sec["section_1to1"]
    top, bot = g["top_s"], g["bot_s"]
    ch = sec["primary_chain"]
    ax_x = sec["axis"] == "X"
    s_lo = sec["plate_x0"] if ax_x else sec["plate_y0"]
    s_hi = sec["plate_x1"] if ax_x else sec["plate_y1"]
    bounds = [s_lo, *ch["cuts"], s_hi]
    smooth: set[int] = set()        # radyüsün içindeki ara çizgiler: yüzey sürer, kenar çizilmez
    if not g["many"] and any(len(a) > 1 for a in g["top_arcs"]):
        fine_t, fine_b, fine_s = [], [], []
        last = len(bounds) - 2
        for k in range(last + 1):
            tp, bp = [], []
            for out, face, arcs in ((tp, top, g["top_arcs"]), (bp, bot, g["bot_arcs"])):
                out += arcs[k - 1][len(arcs[k - 1]) // 2:] if k else [face[0]]
                out += arcs[k][:len(arcs[k]) // 2 + 1] if k < last else [face[-1]]
            mids = [((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0) for a, b in zip(tp, bp)]
            run = [0.0]
            for a, b in zip(mids, mids[1:]):
                run.append(run[-1] + math.dist(a, b))
            for i, (a, b, d) in enumerate(zip(tp, bp, run)):
                if k and i == 0:
                    continue        # önceki kolun son noktasıyla aynı
                fine_t.append(a)
                fine_b.append(b)
                fine_s.append(bounds[k] + (bounds[k + 1] - bounds[k]) * d / max(run[-1], 1e-6))
                left = len(g["top_arcs"][k - 1]) // 2 if k else 0
                right = len(g["top_arcs"][k]) // 2 if k < last else 0
                if 0 < i < left or (right and i > len(tp) - 1 - right):
                    smooth.add(len(fine_s) - 1)
        top, bot, bounds = fine_t, fine_b, fine_s
    # Kesite bakan göz: X ekseninde plakanın altında, Y ekseninde sağındadır
    zs = -1.0 if ax_x else 1.0
    big = max(g["sec_w"], g["sec_h"], 1.0)
    squeeze = min(1.0, 2.2 * big / max(sec["bend_len"], 1.0))
    ca, sa = math.cos(math.radians(-35.0)), math.sin(math.radians(-35.0))
    ce, se = math.cos(math.radians(27.0)), math.sin(math.radians(27.0))

    def sz(pt) -> tuple[float, float]:
        return (pt[0], pt[1]) if ax_x else (pt[1], pt[0])

    def world(face, k: int, s_v: float, z: float) -> tuple[float, float, float]:
        f = (s_v - bounds[k]) / max(bounds[k + 1] - bounds[k], 1e-6)
        (xa, ya), (xb, yb) = face[k], face[k + 1]
        return xa + (xb - xa) * f, ya + (yb - ya) * f, z * zs * squeeze

    def view(w) -> tuple[float, float, float]:
        xr, zr = w[0] * ca + w[2] * sa, -w[0] * sa + w[2] * ca
        return xr, w[1] * ce - zr * se, w[1] * se + zr * ce

    outline = [sz(q) for q in outer]
    rings = [[sz(q) for q in ic] for ic in inner]
    for h in holes:
        (hs, hz), (es, ez) = sz((h.x, h.y)), sz((h.ex, h.ey))
        ang = math.atan2(ez, es)
        rings.append([
            (hs + (es if i < 12 else 0.0) + h.d / 2.0 * math.cos(ang - math.pi / 2 + i * math.pi / 11 - (math.pi / 11 if i > 11 else 0)),
             hz + (ez if i < 12 else 0.0) + h.d / 2.0 * math.sin(ang - math.pi / 2 + i * math.pi / 11 - (math.pi / 11 if i > 11 else 0)))
            for i in range(24)
        ])

    legs = []
    for k in range(len(bounds) - 1):
        band = _clip_band(outline, bounds[k], bounds[k + 1])
        if len(band) < 3:
            continue
        cuts = [r for r in (_clip_band(ring, bounds[k], bounds[k + 1]) for ring in rings) if len(r) >= 3]
        faces = [[[view(world(face, k, *q)) for q in ring] for ring in (band, *cuts)] for face in (top, bot)]
        legs.append((sum(q[2] for q in faces[0][0]) / len(band), k, band, faces, cuts))
    pts = [q for leg in legs for face in leg[3] for q in face[0]]
    if not pts:
        return
    x0, x1 = min(q[0] for q in pts), max(q[0] for q in pts)
    y0, y1 = min(q[1] for q in pts), max(q[1] for q in pts)
    sc = min(rect.width() / max(x1 - x0, 1e-3), rect.height() / max(y1 - y0, 1e-3))
    ox = rect.center().x() - (x0 + x1) / 2.0 * sc
    oy = rect.center().y() + (y0 + y1) / 2.0 * sc

    def m(q) -> QPointF:
        return QPointF(ox + q[0] * sc, oy - q[1] * sc)

    def path_of(ring_list) -> QPainterPath:
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for ring in ring_list:
            path.addPolygon(QPolygonF([m(q) for q in ring]))
            path.closeSubpath()
        return path

    def area2(ring) -> float:
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))

    p.save()
    edge_pen = QPen(QColor(INK), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(edge_pen)
    for _, _k, band, (f_top, f_bot), cuts in sorted(legs, key=lambda leg: leg[0]):
        # Üst yüz bize dönükse üst, değilse alt yüz görünür; kenar duvarlarında da yalnızca bize bakanlar çizilir
        world_sign = 1.0 if ax_x else -1.0   # (s, z) dönüş yönünün yukarıdan bakışa göre işareti
        top_visible = area2(f_top[0]) * area2(band) * world_sign > 0
        near, far = (f_top, f_bot) if top_visible else (f_bot, f_top)
        turn = 1.0 if area2(near[0]) > 0 else -1.0
        n = len(band)
        soft = [bounds[i] for i in (_k, _k + 1) if i in smooth]

        def is_soft(q) -> bool:
            return any(abs(q[0] - v) < 1e-6 for v in soft)

        for i in range(n):
            j = (i + 1) % n
            if is_soft(band[i]) and is_soft(band[j]) and abs(band[i][0] - band[j][0]) < 1e-6:
                continue
            quad = [near[0][i], far[0][i], far[0][j], near[0][j]]
            if area2(quad) * turn > 0:
                p.setBrush(QColor("#a8a8a8"))
                if not soft:
                    p.drawPath(path_of([quad]))
                    continue
                p.setPen(QPen(QColor("#a8a8a8"), 0.8))
                p.drawPath(path_of([quad]))
                p.setPen(edge_pen)
                p.drawLine(m(quad[0]), m(quad[3]))
                p.drawLine(m(quad[1]), m(quad[2]))
                for v, a, b in ((i, quad[0], quad[1]), (j, quad[3], quad[2])):
                    if not is_soft(band[v]):
                        p.drawLine(m(a), m(b))
        fill = QColor("#f2f2f2" if top_visible else "#d4d4d4")
        p.setBrush(fill)
        if not soft:
            p.drawPath(path_of(near))
            continue
        p.setPen(QPen(fill, 0.8))
        p.drawPath(path_of(near))
        p.setPen(edge_pen)
        for flat, drawn in zip((band, *cuts), near):
            for i in range(len(flat)):
                j = (i + 1) % len(flat)
                if not (is_soft(flat[i]) and is_soft(flat[j]) and abs(flat[i][0] - flat[j][0]) < 1e-6):
                    p.drawLine(m(drawn[i]), m(drawn[j]))
    p.restore()


def _bend_labels(sec: dict, lang: str) -> list[str]:
    if len(sec["schedule"]) > core.MANY_BENDS:
        return [f"B{r['index']}" for r in sec["schedule"]]
    return [f"B{r['index']} {t('pdf.dir_up' if r['dir_up'] else 'pdf.dir_down', lang)}" for r in sec["schedule"]]


def _flat_layout(area: QRectF, sec: dict, lang: str) -> tuple[bool, tuple, float, float]:
    """Açınımın en büyük göründüğü yerleşim: (büküm çizgisi düşey mi, boşluklar, ölçek, toplam ölçünün uzaklığı)."""
    ax_x = sec["axis"] == "X"
    s_len, z_len = (sec["plate_w"], sec["plate_h"]) if ax_x else (sec["plate_h"], sec["plate_w"])
    fm = QFontMetricsF(_font(15, bold=True))
    fd = QFontMetricsF(_font(17, bold=True))
    lab_w = max(fm.horizontalAdvance(x) for x in _bend_labels(sec, lang)) + 14.0
    second = 34.0 if sec["secondary_chain"] else 0.0
    best = None
    for vertical in (True, False):
        for total_off in (62.0, 84.0):
            # (sol, üst, sağ, alt) boşluklar: ölçüler ve büküm etiketleri plakanın dışında kalır
            if vertical:
                w, h, pads = s_len, z_len, (52.0, total_off + 30.0, 24.0, second + 42.0 + 2 * fm.height())
            else:
                w, h, pads = z_len, s_len, (second + lab_w + 26.0, 14.0, total_off + 30.0, 52.0)
            sc = min((area.width() - pads[0] - pads[2]) / w, (area.height() - pads[1] - pads[3]) / h)
            narrow = any(v * sc < fd.horizontalAdvance(_mm(v)) + 6 for v in sec["primary_chain"]["segments"])
            if not narrow:
                break  # dar aralık yoksa ikinci sıra yazıya yer gerekmez
        if best is None or sc > best[2]:
            best = (vertical, pads, sc, total_off)
    return best


def _draw_flat(p: QPainter, area: QRectF, res: core.PartResult, sec: dict, outer, inner, holes, lang: str) -> bool:
    """Açınımı dayama ölçüleriyle çizer. Dönüş: büküm çizgileri kâğıtta düşeyse True (dayama soldan/sağdan)."""
    x0, x1, y0, y1 = sec["plate_x0"], sec["plate_x1"], sec["plate_y0"], sec["plate_y1"]
    ax_x = sec["axis"] == "X"
    s_len, z_len = (sec["plate_w"], sec["plate_h"]) if ax_x else (sec["plate_h"], sec["plate_w"])
    p_ch, s_ch = sec["primary_chain"], sec["secondary_chain"]
    many = len(sec["schedule"]) > core.MANY_BENDS
    p.setFont(_font(11 if many else 15, bold=True))
    fm = p.fontMetrics()

    labels = _bend_labels(sec, lang)
    lab_h = fm.height() + 6.0
    second = 34.0 if s_ch else 0.0
    vertical, pads, sc, total_off = _flat_layout(area, sec, lang)
    vw, vh = (s_len, z_len) if vertical else (z_len, s_len)
    left = area.left() + pads[0] + (area.width() - pads[0] - pads[2] - vw * sc) / 2.0
    base = area.top() + pads[1] + (area.height() - pads[1] - pads[3] + vh * sc) / 2.0
    turned = ax_x != vertical

    def mf(x: float, y: float) -> QPointF:
        if not turned:
            return QPointF(left + (x - x0) * sc, base - (y - y0) * sc)
        u, v = turn90(x, y, (x0, y0, x1, y1), clockwise=vertical)
        return QPointF(left + u * sc, base - v * sc)

    def at(s_v: float, edge: float) -> QPointF:
        return mf(s_v, edge) if ax_x else mf(edge, s_v)

    path = QPainterPath()
    path.setFillRule(Qt.OddEvenFill)
    for ring in (outer, *inner):
        path.addPolygon(QPolygonF([mf(*q) for q in ring]))
        path.closeSubpath()
    p.setBrush(QColor("#ececec"))
    p.setPen(QPen(QColor(INK), 2.0))
    p.drawPath(path)

    warn_idx = set((res.bend_info or {}).get("warn_hole_indices", []))
    for idx, hl in enumerate(holes):
        r = max(1.2, hl.d / 2.0 * sc)
        c1, c2 = mf(hl.x, hl.y), mf(hl.x + hl.ex, hl.y + hl.ey)
        slot = QPainterPath(c1)
        slot.lineTo(c2 if c1 != c2 else c1 + QPointF(0.01, 0.0))
        width = 3.6 if idx in warn_idx else 1.6
        p.setPen(QPen(QColor(INK), 2.0 * r + width, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(slot)
        p.setPen(QPen(QColor("#ffffff"), max(0.5, 2.0 * r - width), Qt.SolidLine, Qt.RoundCap))
        p.drawPath(slot)

    # Ana zincir üstte/sağda, büküm etiketleri karşı tarafta
    out = QPointF(0.0, -1.0) if vertical else QPointF(1.0, 0.0)
    lo, hi = (y0, y1) if ax_x else (x0, x1)
    mid_s = (p_ch["start"] + p_ch["end"]) / 2.0
    vec = at(mid_s, hi) - at(mid_s, lo)
    hi_is_out = vec.x() * out.x() + vec.y() * out.y() > 0
    out_edge, in_edge = (hi, lo) if hi_is_out else (lo, hi)
    out_ch, in_ch = p_ch, None
    if s_ch:
        out_ch, in_ch = (p_ch, s_ch) if abs(edge_of(sec, p_ch) - out_edge) < 1e-6 else (s_ch, p_ch)

    def chain_pts(ch: dict, edge: float) -> list[QPointF]:
        return [at(v, edge) for v in (ch["start"], *ch["cuts"], ch["end"])]

    _print_dim(p, chain_pts(out_ch, out_edge), out_ch["segments"], out, 20.0, sparse=many)
    s0, s1 = (x0, x1) if ax_x else (y0, y1)
    _print_dim(p, [at(s0, out_edge), at(s1, out_edge)], [s_len], out, total_off, bold=False)
    if in_ch:
        _print_dim(p, chain_pts(in_ch, in_edge), in_ch["segments"], out * -1.0, 12.0, sparse=many)
    side = QPointF(-1.0, 0.0) if vertical else QPointF(0.0, 1.0)
    _print_dim(p, [at(s0, lo), at(s0, hi)], [z_len], side, 20.0, bold=False)

    # Büküm çizgileri ve plakanın dışındaki etiketleri
    p.setFont(_font(11 if many else 15, bold=True))
    prev: list[QRectF] = []
    order = zip(sec["schedule"], labels) if vertical else reversed(list(zip(sec["schedule"], labels)))
    for row, lbl in order:
        a, b = at(row["coord"], out_edge), at(row["coord"], in_edge)
        p.setPen(QPen(QColor(INK), 2.4, Qt.DashLine if row["dir_up"] else Qt.DashDotLine, Qt.FlatCap))
        p.drawLine(a, b)
        tw = fm.horizontalAdvance(lbl) + (6.0 if many else 14.0)
        start = b - out * (4.0 + second)
        if vertical:
            box = QRectF(b.x() - tw / 2.0, start.y() + 14.0, tw, lab_h)
            box.moveLeft(max(area.left(), min(box.left(), area.right() - tw)))
            step = QPointF(0.0, lab_h + 3.0)
        else:
            box = QRectF(start.x() - 14.0 - tw, b.y() - lab_h / 2.0, tw, lab_h)
            step = QPointF(0.0, 4.0)
        while any(box.intersects(r) for r in prev):
            box.translate(step)
        prev.append(box)
        tip = QPointF(b.x(), box.top()) if vertical else QPointF(box.right(), box.center().y())
        p.setPen(QPen(QColor(INK), 0.8))
        p.drawLine(b - out * 2.0, tip)
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor(INK), 1.4))
        p.drawRoundedRect(box, 4, 4)
        p.drawText(box, Qt.AlignCenter, lbl)
    return vertical


def _fit_text(p: QPainter, r: QRectF, flags, text: str, px: int, bold: bool = False, min_px: int = 9) -> None:
    """Yazıyı kutuya sığana kadar küçültür."""
    while px > min_px and QFontMetricsF(_font(px, bold)).horizontalAdvance(text) > r.width():
        px -= 1
    p.setFont(_font(px, bold))
    p.drawText(r, flags, text)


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
    """Tek bir bükümlü parça için A4/Letter yatay föy sayfası: künye, açınım, bükülmüş hali ve büküm tablosu."""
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
    ink = QColor(INK)
    page = page_rect.adjusted(1.5, 1.5, -1.5, -1.5)
    left_mid = Qt.AlignLeft | Qt.AlignVCenter

    # --- Künye: atölyenin aradığı bilgi sırasıyla ---
    hdr_h = 74.0
    cells = [
        (t("pdf.meta_pos", lang), res.piece or os.path.splitext(res.filename)[0], 0.27, 36),
        (t("pdf.meta_qty", lang), res.qty or "1", 0.12, 36),
        (t("pdf.meta_thk", lang), f"{core.fmt_thk(sec['t'])} mm", 0.14, 28),
        (t("pdf.meta_mat", lang), res.material_new or res.material_old, 0.14, 28),
        (t("pdf.meta_flat", lang), ("≈ " if sec["flat_approx"] else "") + f"{_mm(sec['plate_w'])} × {_mm(sec['plate_h'])}", 0.17, 24),
    ]
    x = page.left()
    for lbl, val, frac, px in cells:
        w = page.width() * frac
        p.setPen(ink)
        p.setFont(_font(12))
        p.drawText(QRectF(x + 10, page.top() + 5, w - 16, 16), left_mid, lbl)
        _fit_text(p, QRectF(x + 10, page.top() + 21, w - 16, hdr_h - 25), left_mid, val, px, True, 12)
        x += w
        p.setPen(QPen(ink, 1.0))
        p.drawLine(QPointF(x, page.top()), QPointF(x, page.top() + hdr_h))
    info = QRectF(x + 10, page.top() + 6, page.right() - x - 16, hdr_h - 12)
    p.setPen(ink)
    for i, txt in enumerate((
        project_name or "—", datetime.now().strftime(spec.date_fmt), f"{t('pdf.page', lang)} {page_no} / {total_pages}",
    )):
        _fit_text(p, QRectF(info.left(), info.top() + i * info.height() / 3, info.width(), info.height() / 3),
                  left_mid, txt, 13)

    # --- Alttaki büküm tablosu; yüksekliği büküm sayısına göre ---
    sched = sec["schedule"]
    warns = [t(key, lang) for flag, key in (
        ("is_tapered", "pdf.warn_tapered"), ("bd_zero", "pdf.warn_bd_zero"), ("flat_approx", "pdf.warn_flat_approx"),
    ) if sec.get(flag)]
    tapered = bool(sec["secondary_chain"])
    row_h = min(48.0 if tapered else 34.0, 290.0 / len(sched))
    head_h, note_h = 28.0, 24.0
    tab_h = head_h + row_h * len(sched)
    tab_top = page.bottom() - note_h - 24.0 * len(warns) - tab_h
    body = QRectF(page.left(), page.top() + hdr_h, page.width(), tab_top - page.top() - hdr_h)

    def panel(r: QRectF, title: str) -> QRectF:
        p.setPen(ink)
        p.setFont(_font(14, bold=True))
        p.drawText(QRectF(r.left() + 10, r.top() + 5, r.width() - 20, 20), left_mid, title)
        return r.adjusted(10, 28, -10, -8)

    flat_box = QRectF(body.left(), body.top(), body.width() * 0.56, body.height())
    right = QRectF(flat_box.right(), body.top(), body.width() - flat_box.width(), body.height())
    sec_box = QRectF(right.left(), right.top(), right.width(), right.height() * 0.54)
    iso_box = QRectF(right.left(), sec_box.bottom(), right.width(), right.height() - sec_box.height())
    # Uzun ince parçada açınım sayfayı boydan boya kaplar, diğer iki görünüş altına iner
    wide = QRectF(body.left(), body.top(), body.width(), body.height() * 0.47)
    if _flat_layout(wide.adjusted(10, 28, -10, -8), sec, lang)[2] > 1.25 * _flat_layout(
        flat_box.adjusted(10, 28, -10, -8), sec, lang
    )[2]:
        flat_box = wide
        sec_box = QRectF(body.left(), wide.bottom(), body.width() / 2.0, body.height() - wide.height())
        iso_box = sec_box.translated(sec_box.width(), 0.0)
    vertical = _draw_flat(p, panel(flat_box, t("pdf.card_flat", lang)), res, sec, outer, inner, holes, lang)
    draw_folded_section(
        p, panel(sec_box, t("pdf.card_sec_inner" if dim_mode == "INNER" else "pdf.card_sec_outer", lang)), sec, lang=lang
    )
    _draw_iso(p, panel(iso_box, t("pdf.card_iso", lang)).adjusted(30, 0, -30, -4), sec, outer, inner, holes)

    # --- Tablo ---
    froms = ("pdf.from_left", "pdf.from_right") if vertical else ("pdf.from_bottom", "pdf.from_top")
    cols = [
        (t("pdf.col_no", lang), 0.08), (t("pdf.col_dir", lang), 0.16), (t("pdf.col_inner", lang), 0.17),
        (t(froms[0], lang), 0.15), (t(froms[1], lang), 0.15), (t("pdf.col_len", lang), 0.12),
        (t("pdf.col_radius", lang), 0.07), (t("pdf.col_angle", lang), 0.10),
    ]
    p.fillRect(QRectF(page.left(), tab_top, page.width(), head_h), QColor("#e4e4e4"))
    px = int(min(20.0, row_h * 0.62)) if not tapered else 15
    # Konik parçada her kenarın kendi dayaması: kenarın kâğıttaki yeri yazılır
    names = _edge_names(sec, vertical, lang) if tapered else ("", "")
    for i in range(-1, len(sched)):
        y = tab_top + (head_h + i * row_h if i >= 0 else 0.0)
        h = row_h if i >= 0 else head_h
        x = page.left()
        if i < 0:
            vals = [c[0] for c in cols]
        else:
            r = sched[i]
            d1, d2 = _mm(r["from_start"]), _mm(r["from_end"])
            if tapered:
                d1 = f"{names[0]}: {d1}\n{names[1]}: {_mm(r['alt_from_start'])}"
                d2 = f"{names[0]}: {d2}\n{names[1]}: {_mm(r['alt_from_end'])}"
            vals = [
                f"B{r['index']}", t("pdf.dir_up" if r["dir_up"] else "pdf.dir_down", lang),
                f"{core.format_angle_val(r['inner_angle'])}°", d1, d2, _mm(r["bend_len"]),
                f"{r['radius']:g}" if r["radius"] else "—", f"{core.format_angle_val(r['bend_angle'])}°",
            ]
        p.setPen(QPen(ink, 1.0))
        p.drawLine(QPointF(page.left(), y), QPointF(page.right(), y))
        for c, ((_, frac), val) in enumerate(zip(cols, vals)):
            w = page.width() * frac
            cell = QRectF(x + 4, y, w - 8, h)
            p.setPen(ink)
            if "\n" in val:
                p.setFont(_font(px, bold=True))
                p.drawText(cell, Qt.AlignCenter, val)
            else:
                _fit_text(p, cell, Qt.AlignCenter, val, 13 if i < 0 else px, i < 0 or c < 5)
            x += w
            if c < len(cols) - 1:
                p.setPen(QPen(ink, 0.6))
                p.drawLine(QPointF(x, y), QPointF(x, y + h))

    y = tab_top + tab_h
    p.setPen(QPen(ink, 1.0))
    p.drawLine(QPointF(page.left(), y), QPointF(page.right(), y))
    for msg in warns:
        p.setPen(ink)
        mark = QRectF(page.left() + 10, y + 3, 18, 18)
        p.fillRect(mark, ink)
        _fit_text(p, QRectF(mark.right() + 8, y, page.width() - 50, 24), left_mid, msg, 15, True)
        p.setPen(QColor("#ffffff"))
        p.drawText(mark, Qt.AlignCenter, "!")
        y += 24.0
    p.setPen(ink)
    _fit_text(p, QRectF(page.left() + 10, y, page.width() - 20, note_h), left_mid, t("pdf.op_note", lang), 13)

    # Çerçeveler en son: çizimlerin üstünde kesintisiz kalır
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink, 1.0))
    p.drawLine(QPointF(page.left(), body.top()), QPointF(page.right(), body.top()))
    for box in (flat_box, sec_box, iso_box):
        p.drawRect(box)
    p.setPen(QPen(ink, 2.0))
    p.drawRect(page)
    p.restore()


def _edge_names(sec: dict, vertical: bool, lang: str) -> tuple[str, str]:
    """Konik parçada ana ve ikinci zincirin kenar adı, kâğıttaki yönüyle (üst/alt veya sol/sağ)."""
    key = sec["primary_chain"]["edge_key"]
    # Düşey büküm çizgisi: X ekseni olduğu gibi, Y ekseni saat yönünde döner (sol kenar üste gelir)
    # Yatay büküm çizgisi: Y ekseni olduğu gibi, X ekseni ters yönde döner (üst kenar sola gelir)
    first = key in ("top", "left")
    pair = ("pdf.top_lbl", "pdf.bot_lbl") if vertical else ("pdf.left_lbl", "pdf.right_lbl")
    a, b = t(pair[0], lang), t(pair[1], lang)
    return (a, b) if first else (b, a)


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
        raise ValueError(t("err.no_bent", lang))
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
    img = QImage(1680, 1185, QImage.Format_RGB32)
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
