"""
Lyta UI — Parça 2B önizleme alanı, özet kartları ve tablo bileşenleri.
"""
from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QStyledItemDelegate,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from lyta import core
from lyta.engine import preview_geometry
from lyta.exporters import pdf_bend_sheet
from lyta.i18n import t
from lyta.ui.theme import C

class PartPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.geo: dict | None = None
        self.sec: dict | None = None
        self.lang: str = "tr"
        self.vector_preview = True
        self.message = t("pv.empty", self.lang)
        self.setMinimumHeight(210)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._path = ""
        self._zoom = 1.0
        self._pan = QPointF()
        self._drag: QPointF | None = None

    def set_part(
        self,
        res: core.PartResult | None,
        vector_preview: bool = True,
        dim_mode: str = "OUTER",
        lang: str | None = None,
    ):
        if lang is not None:
            self.lang = lang
        self.vector_preview = vector_preview
        path = res.path if res else ""
        if path != self._path:
            self._path = path
            self._fit()
        self.geo = preview_geometry(res) if res else None
        self.sec = core.compute_bend_section_data(res, dim_mode=dim_mode) if (res and res.kind == core.KIND_BENT) else None
        if res is None:
            self.message = t("pv.empty", self.lang)
        elif self.geo is None:
            self.message = res.note or t("pv.empty", self.lang)
        self.update()

    # Tekerlek: yakınlaştır, sürükle: kaydır, çift tık: sığdır
    def _flat_w(self) -> int:
        return int(self.width() * 0.64) if self.sec is not None and self.width() >= 360 else self.width()

    def _fit(self):
        self._zoom, self._pan, self._drag = 1.0, QPointF(), None
        self.unsetCursor()
        self.update()

    def wheelEvent(self, e):
        pos = e.position()
        if not self.geo or not e.angleDelta().y() or pos.x() > self._flat_w():
            return
        zoom = max(1.0, min(40.0, self._zoom * 1.25 ** (e.angleDelta().y() / 120.0)))
        if zoom <= 1.0:
            self._fit()
            return
        rel = pos - QPointF(self._flat_w() / 2.0, self.height() / 2.0)
        self._pan = rel - (rel - self._pan) * (zoom / self._zoom)
        self._zoom = zoom
        self.setCursor(Qt.OpenHandCursor)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._zoom > 1.0:
            self._drag = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._pan += e.position() - self._drag
            self._drag = e.position()
            self.update()

    def mouseReleaseEvent(self, _):
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, _):
        self._fit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fbfcfe"))

        if not self.geo:
            p.setPen(QColor(C["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            return

        split_mode = (self.sec is not None) and (self.width() >= 360)
        flat_w = self._flat_w()
        flat_h = self.height()

        if split_mode:
            sec_box = QRectF(flat_w, 0, self.width() - flat_w, self.height())
            p.fillRect(sec_box, QColor("#f8fafc"))
            p.setPen(QPen(QColor(C["border"]), 1))
            p.drawLine(flat_w, 0, flat_w, self.height())
            p.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
            p.setPen(QColor(C["header"]))
            sec_title = (
                f"{t('dxf.section_aa', self.lang)} ({t('dxf.inner_dim', self.lang) if self.sec.get('dim_mode') == 'INNER' else t('dxf.outer_dim', self.lang)})"
            )
            p.drawText(QRectF(flat_w + 6, 4, sec_box.width() - 12, 16), Qt.AlignCenter, sec_title)
            pdf_bend_sheet.draw_folded_section(p, sec_box.adjusted(2, 18, -2, -2), self.sec, compact=True, lang=self.lang)

        p.save()
        p.setClipRect(QRectF(0, 0, flat_w, flat_h))

        outer = self.geo["outer"]
        xs = [pt[0] for pt in outer]
        ys = [pt[1] for pt in outer]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        w, h = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
        rot90 = h > w * 2.2
        vw, vh = (h, w) if rot90 else (w, h)
        bends = self.geo.get("bends") or []
        pad_l = 44
        pad_r = 44 if (self.sec and (self.sec["axis"] == "Y" or rot90)) else 24
        pad_t = 40 if self.sec else 28
        pad_b = 42
        sc = min((flat_w - pad_l - pad_r) / vw, (flat_h - pad_t - pad_b) / vh)
        ox = pad_l + (flat_w - pad_l - pad_r - vw * sc) / 2
        oy = pad_t + (flat_h - pad_t - pad_b + vh * sc) / 2
        if self._zoom > 1.0:
            cx, cy = flat_w / 2.0, flat_h / 2.0
            ox = cx + (ox - cx) * self._zoom + self._pan.x()
            oy = cy + (oy - cy) * self._zoom + self._pan.y()
            sc *= self._zoom

        clockwise = bool(self.sec and self.sec["axis"] == "X")

        def m(x, y):
            if rot90:
                u, v = pdf_bend_sheet.turn90(x, y, (x0, y0, x1, y1), clockwise)
                return QPointF(ox + u * sc, oy - v * sc)
            return QPointF(ox + (x - x0) * sc, oy - (y - y0) * sc)

        # dış kontur
        path = QPainterPath(m(*outer[0]))
        for pt in outer[1:]:
            path.lineTo(m(*pt))
        path.closeSubpath()
        for inner in self.geo["inner"]:
            ip = QPainterPath(m(*inner[0]))
            for pt in inner[1:]:
                ip.lineTo(m(*pt))
            ip.closeSubpath()
            path.addPath(ip)
        path.setFillRule(Qt.OddEvenFill)
        p.setBrush(QColor("#dbe6f7"))
        p.setPen(QPen(QColor("#1e3a8a"), 1.6))
        p.drawPath(path)

        # delikler (uyarılı delikler turuncu çerçeveli)
        warn_idx = self.geo.get("warn_hole_indices", set())
        for idx, hole in enumerate(self.geo["holes"]):
            is_warn = idx in warn_idx
            edge_col = QColor(C["warn"]) if is_warn else QColor("#1e3a8a")
            pen_w = 2.4 if is_warn else 1.3
            r = hole.d / 2 * sc
            c = m(hole.x, hole.y)
            if hole.ex or hole.ey:
                c2 = m(hole.x + hole.ex, hole.y + hole.ey)
                sp = QPainterPath()
                sp.moveTo(c)
                sp.lineTo(c2)
                p.save()
                p.setPen(QPen(edge_col, 2 * r + pen_w * 2, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(sp)
                p.setPen(QPen(QColor("#fef3c7" if is_warn else "#fbfcfe"), 2 * r, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(sp)
                p.restore()
            else:
                p.setBrush(QColor("#fef3c7" if is_warn else "#fbfcfe"))
                p.setPen(QPen(edge_col, pen_w))
                p.drawEllipse(c, r, r)

        # büküm çizgileri, açı rozetleri ve kol etiketleri
        if bends:
            b_mode = self.geo.get("bend_line_mode") or "KO_DASH"
            line_col = QColor("#dc2626") if b_mode != "NONE" else QColor("#94a3b8")
            badge_font = QFont("Segoe UI", 8, QFont.DemiBold)
            p.setFont(badge_font)
            fm = p.fontMetrics()
            placed_badges: list[QRectF] = []

            for idx, b in enumerate(bends, 1):
                if b_mode == "KO_DASH" and b.segments:
                    p.setPen(QPen(line_col, 2.0, Qt.SolidLine, Qt.RoundCap))
                    for p1, p2 in b.segments:
                        p.drawLine(m(*p1), m(*p2))
                elif b_mode == "NONE":
                    p.setPen(QPen(line_col, 1.3, Qt.DotLine))
                    p.drawLine(m(b.x1, b.y1), m(b.x2, b.y2))
                else:
                    p.setPen(QPen(line_col, 1.6, Qt.DashLine))
                    p.drawLine(m(b.x1, b.y1), m(b.x2, b.y2))

                b_lbl = core.format_bend_label(
                    b.angle, style="ui", index=(idx if len(bends) > 1 else None)
                )
                if len(bends) > core.MANY_BENDS:
                    # Silindirik sac: rozetler üst üste binmesin; açı ve konumlar alttaki listede
                    if idx not in (1, len(bends)):
                        continue
                    b_lbl = f"B{idx}"
                tw_b = fm.horizontalAdvance(b_lbl) + 10
                th_b = fm.height() + 4
                p1s, p2s = m(b.x1, b.y1), m(b.x2, b.y2)
                smx = (p1s.x() + p2s.x()) / 2.0
                smy = (p1s.y() + p2s.y()) / 2.0
                horiz_screen = abs(p1s.y() - p2s.y()) < abs(p1s.x() - p2s.x())

                if horiz_screen:
                    side_y = -1.0 if smy > flat_h / 2.0 else 1.0
                    bx_pos = max(8.0, min(smx - tw_b / 2.0, flat_w - tw_b - 8.0))
                    by_pos = smy + side_y * (th_b / 2.0 + 7.0) - th_b / 2.0
                else:
                    bx_pos = max(6.0, min(smx - tw_b / 2.0, flat_w - tw_b - 6.0))
                    by_pos = max(6.0, min(p1s.y(), p2s.y()) - th_b - 5.0)

                brect = QRectF(bx_pos, by_pos, tw_b, th_b)
                while any(brect.intersects(prev.adjusted(-2, -2, 2, 2)) for prev in placed_badges):
                    brect.translate(0, th_b + 3 if horiz_screen else -(th_b + 3))
                placed_badges.append(brect)

                p.save()
                p.setBrush(QColor(255, 255, 255, 238))
                p.setPen(QPen(line_col, 1.0))
                p.drawRoundedRect(brect, 4, 4)
                p.setPen(QColor("#b91c1c") if b_mode != "NONE" else QColor("#64748b"))
                p.drawText(brect, Qt.AlignCenter, b_lbl)
                p.restore()

        # Açınım üzerinde seri dayama ölçüleri (üst/alt/yan büküm aralıkları)
        if self.sec and len(bends) <= core.MANY_BENDS:
            p_ch = self.sec["primary_chain"]
            s_ch = self.sec["secondary_chain"]
            dim_f = pdf_bend_sheet._font(10)
            dim_c = QColor(C["accent"])
            if self.sec["axis"] == "Y" and s_ch and p_ch["edge_key"] == "left":
                p_ch = s_ch  # sol kenarda genel ölçü var; zincir sağ kenarın kendi değerleriyle çizilir
            if self.sec["axis"] == "X" and p_ch["edge_key"] == "bot" and s_ch:
                p_ch, s_ch = s_ch, p_ch
            if self.sec["axis"] == "X":
                pts_1 = [m(v, y1) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                n_1 = QPointF(0.0, -1.0) if not rot90 else QPointF(1.0, 0.0)
                pdf_bend_sheet._draw_chain_dim(p, pts_1, p_ch["segments"], n_1, 12.0, dim_c, dim_f)
                if s_ch:
                    pts_2 = [m(v, y0) for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    n_2 = QPointF(0.0, 1.0) if not rot90 else QPointF(-1.0, 0.0)
                    pdf_bend_sheet._draw_chain_dim(p, pts_2, s_ch["segments"], n_2, 12.0, QColor(C["plate"]), dim_f)
            else:
                pts_1 = [m(x1, v) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                n_1 = QPointF(1.0, 0.0) if not rot90 else QPointF(0.0, -1.0)
                pdf_bend_sheet._draw_chain_dim(p, pts_1, p_ch["segments"], n_1, 12.0, dim_c, dim_f)

        # lazer yazısı ve opsiyonel açılı markalama yazıları (SI / DXF markalama)
        all_marks = []
        if self.geo.get("mark"):
            all_marks.append(self.geo["mark"])
        all_marks.extend(self.geo.get("angle_marks") or [])
        for mark in all_marks:
            if not mark or not mark.get("rect"):
                continue
            rx0, ry0, rx1, ry1 = mark["rect"]
            c_a, c_b = m(rx0, ry0), m(rx1, ry1)
            box_rect = QRectF(c_a, c_b).normalized()
            p.save()
            p.setBrush(QColor(15, 118, 110, 26))
            p.setPen(QPen(QColor("#0f766e"), 1.0, Qt.DotLine))
            p.drawRoundedRect(box_rect, 3, 3)

            dxf_txt = mark.get("dxf_text") or mark["text"]
            if self.vector_preview:
                strokes = core.build_vector_text_strokes(
                    dxf_txt,
                    float(mark["x"]),
                    float(mark["y"]),
                    float(mark["height"]),
                    float(mark.get("angle", 0.0)),
                    bounds=(x0, y0, x1, y1),
                )
                p.setPen(QPen(QColor("#0f766e"), max(1.3, min(2.4, 0.14 * float(mark["height"]) * sc)),
                              Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                for st in strokes:
                    for i in range(len(st) - 1):
                        p.drawLine(m(*st[i]), m(*st[i + 1]))
            else:
                fnt = QFont("Consolas")
                fnt.setPixelSize(max(7, int(round(mark["height"] * sc * 0.95))))
                fnt.setBold(True)
                p.setFont(fnt)
                p.setPen(QColor("#0f766e"))
                disp_txt = mark["text"]
                p.translate(box_rect.center())
                draw_rot = -float(mark.get("angle", 0.0)) + ((90.0 if clockwise else -90.0) if rot90 else 0.0)
                if abs(draw_rot) > 1e-3:
                    p.rotate(draw_rot)
                bw_s = max(box_rect.width(), box_rect.height())
                bh_s = min(box_rect.width(), box_rect.height())
                p.drawText(QRectF(-bw_s / 2.0, -bh_s / 2.0, bw_s, bh_s), Qt.AlignCenter, disp_txt)
            p.restore()

        if rot90:
            p.save()
            p.setFont(QFont("Segoe UI", 7.5))
            p.setPen(QColor("#64748b"))
            p.drawText(QRectF(8, 5, flat_w - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, t("pdf.rot90", self.lang))
            p.restore()

        # dış ölçüler
        p.setPen(QPen(QColor(C["muted"]), 1))
        p.setFont(QFont("Segoe UI", 8.5))
        bl, br, tl = QPointF(ox, oy), QPointF(ox + vw * sc, oy), QPointF(ox, oy - vh * sc)
        ydim = bl.y() + 20
        p.drawLine(QPointF(bl.x(), ydim), QPointF(br.x(), ydim))
        p.drawLine(QPointF(bl.x(), ydim - 4), QPointF(bl.x(), ydim + 4))
        p.drawLine(QPointF(br.x(), ydim - 4), QPointF(br.x(), ydim + 4))
        p.drawText(QRectF(bl.x(), ydim + 2, br.x() - bl.x(), 16), Qt.AlignCenter, core.fmt_mm(vw))
        xdim = bl.x() - 20
        p.drawLine(QPointF(xdim, tl.y()), QPointF(xdim, bl.y()))
        p.drawLine(QPointF(xdim - 4, tl.y()), QPointF(xdim + 4, tl.y()))
        p.drawLine(QPointF(xdim - 4, bl.y()), QPointF(xdim + 4, bl.y()))
        p.save()
        p.translate(xdim - 4, (tl.y() + bl.y()) / 2)
        p.rotate(-90)
        p.drawText(QRectF(-60, -16, 120, 14), Qt.AlignCenter, core.fmt_mm(vh))
        p.restore()
        if self._zoom > 1.0:
            p.setPen(QColor(C["muted"]))
            p.drawText(QRectF(8, 5, flat_w - 16, 16), Qt.AlignRight | Qt.AlignVCenter,
                       f"{self._zoom:.1f}×  ·  {t('pv.fit', self.lang)}")
        p.restore()


# --------------------------------------------------------------------------- #
# Yardımcı widget'lar
# --------------------------------------------------------------------------- #
def card(title: str | None = None) -> tuple[QFrame, QVBoxLayout, QLabel | None]:
    f = QFrame()
    f.setObjectName("Card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    t_lbl = None
    if title:
        t_lbl = QLabel(title)
        t_lbl.setObjectName("CardTitle")
        lay.addWidget(t_lbl)
    return f, lay, t_lbl


def hint(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("Hint")
    l.setWordWrap(True)
    return l


# Windows ile gelen "Segoe MDL2 Assets" simgeleri
ICON_REFRESH = "\ue72c"
ICON_FOLDER = "\ued25"
ICON_WARN = "\ue7ba"


def glyph_icon(glyph: str, color: str, selected: str) -> QIcon:
    """Simge yazı tipinden, seçiliyken renk değiştiren liste simgesi."""
    icon = QIcon()
    font = QFont("Segoe MDL2 Assets")
    font.setPixelSize(32)
    for col, mode in ((color, QIcon.Normal), (selected, QIcon.Selected)):
        pm = QPixmap(36, 36)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(font)
        p.setPen(QColor(col))
        p.drawText(pm.rect(), Qt.AlignCenter, glyph)
        p.end()
        icon.addPixmap(pm, mode)
    return icon


ROW_PAD = 16


def _paint_separator(w: QWidget) -> None:
    """Aynı kartta üstünde görünen başka satır varsa araya ince çizgi koyar."""
    lay = w.parentWidget().layout() if w.parentWidget() else None
    if lay is None:
        return
    for i in range(lay.count()):
        other = lay.itemAt(i).widget()
        if other is w:
            return
        if other is not None and not other.isHidden():
            break
    p = QPainter(w)
    p.setPen(QColor("#edf0f4"))
    p.drawLine(ROW_PAD, 0, w.width() - ROW_PAD, 0)


class SwitchRow(QCheckBox):
    """Ayar satırı: solda ad ve isteğe bağlı kısa açıklama, sağda açma/kapama anahtarı."""

    def __init__(self, text: str = ""):
        super().__init__(text)
        self._desc = ""
        self._desc_color = C["muted"]
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_description(self, text: str, color: str | None = None):
        self._desc, self._desc_color = text, color or C["muted"]
        self._fit_height()
        self.update()

    def _desc_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        return f

    def _text_width(self) -> int:
        return max(80, self.width() - 2 * ROW_PAD - 56)

    def _measure(self, font: QFont, text: str) -> int:
        return QFontMetrics(font).boundingRect(QRect(0, 0, self._text_width(), 1000), Qt.TextWordWrap, text).height()

    def _fit_height(self):
        h = self._measure(self.font(), self.text() or " ") + 24
        if self._desc:
            h += self._measure(self._desc_font(), self._desc) + 2
        self.setFixedHeight(max(44, h))

    def sizeHint(self) -> QSize:
        return QSize(300, self.height())

    def setText(self, text: str):
        super().setText(text)
        self._fit_height()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            self._fit_height()

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _):
        _paint_separator(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, live = self.isChecked(), self.isEnabled()
        w = self._text_width()
        th = self._measure(self.font(), self.text() or " ")
        dh = self._measure(self._desc_font(), self._desc) + 2 if self._desc else 0
        y = (self.height() - th - dh) // 2
        p.setFont(self.font())
        p.setPen(QColor(C["text"] if live else "#a0a7b4"))
        p.drawText(QRect(ROW_PAD, y, w, th), Qt.TextWordWrap, self.text())
        if dh:
            p.setFont(self._desc_font())
            p.setPen(QColor(self._desc_color if live else "#a0a7b4"))
            p.drawText(QRect(ROW_PAD, y + th + 2, w, dh), Qt.TextWordWrap, self._desc)
        track = QRectF(self.width() - ROW_PAD - 38, (self.height() - 20) / 2, 38, 20)
        if on:
            p.setBrush(QColor(C["accent"] if live else "#b9cdf0"))
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(QColor("#ffffff" if live else "#f3f4f6"))
            p.setPen(QPen(QColor("#9aa4b2" if live else "#d6dbe3"), 1.4))
        p.drawRoundedRect(track.adjusted(0.7, 0.7, -0.7, -0.7), 9.3, 9.3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff" if on else ("#7b8594" if live else "#d6dbe3")))
        p.drawEllipse(QPointF(track.right() - 10 if on else track.left() + 10, track.center().y()), 6, 6)
        if self.hasFocus() and self.window().property("kbd"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(C["accent"]), 1))
            p.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 12, 12)


class _NoWheel(QObject):
    """Sayfa kaydırılırken üzerinden geçilen kutunun değeri yanlışlıkla değişmesin."""

    def eventFilter(self, _obj, e):
        if e.type() == QEvent.Wheel:
            e.ignore()
            return True
        return False


class FieldRow(QWidget):
    """Ayar satırı: solda ad, sağda seçim kutusu, sayı, yazı alanı veya düğme."""
    CONTROL_W = 330

    def __init__(self, label: QLabel, control: QWidget, wide: bool = True):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(ROW_PAD, 7, ROW_PAD, 7)
        lay.setSpacing(16)
        lay.addWidget(label, 1)
        if wide:
            control.setFixedWidth(self.CONTROL_W)
        lay.addWidget(control)
        self._filter = _NoWheel(self)
        control.installEventFilter(self._filter)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        _paint_separator(self)


class MarkSample(QWidget):
    """Lazer yazısının sacın üzerinde nasıl duracağını gösteren örnek."""

    def __init__(self):
        super().__init__()
        self._text = ""
        self._height = 10.0
        self._empty = ""
        self.setFixedHeight(120)

    def set_sample(self, text: str, height: float, empty: str):
        self._text, self._height, self._empty = text, height, empty
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        plate = QRectF(self.rect()).adjusted(ROW_PAD, 8, -ROW_PAD, -14)
        p.setBrush(QColor("#dbe6f7"))
        p.setPen(QPen(QColor("#1e3a8a"), 1.4))
        p.drawRect(plate)
        p.setBrush(QColor("#ffffff"))
        for x in (plate.left() + 26, plate.right() - 26):
            p.drawEllipse(QPointF(x, plate.center().y()), 9, 9)
        if not self._text:
            p.setPen(QColor(C["manual"]))
            p.drawText(plate.adjusted(48, 0, -48, 0), Qt.AlignCenter | Qt.TextWordWrap, self._empty)
            return
        # 1 mm = 2 px; uzun yazı sığacak kadar küçülür
        h = min(self._height * 2.0, plate.height() * 0.7, (plate.width() - 100) / max(1.0, len(self._text) * 0.62))
        x0 = plate.center().x() - (len(self._text) * 0.62 - 0.12) * h / 2
        y0 = plate.center().y() + h / 2
        p.setPen(QPen(QColor(C["plate"]), max(1.2, h * 0.08), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for stroke in core.build_vector_text_strokes(self._text, 0.0, 0.0, h):
            p.drawPolyline([QPointF(x0 + x, y0 - y) for x, y in stroke])


def icon_button(glyph: str) -> QToolButton:
    b = QToolButton()
    b.setObjectName("IconBtn")
    b.setText(glyph)
    b.setCursor(Qt.PointingHandCursor)
    return b


class StatChip(QFrame):
    def __init__(self, label: str, color: str, on_click=None):
        super().__init__()
        self._color = color
        self._on_click = on_click
        self._active = False
        if on_click is not None:
            self.setCursor(Qt.PointingHandCursor)
        self._apply_style()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 12, 4)
        lay.setSpacing(6)
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        self.value = QLabel("0")
        self.value.setStyleSheet("font-weight: 700;")
        self.lbl_widget = QLabel(label)
        self.lbl_widget.setStyleSheet(f"color: {C['muted']};")
        self.lbl_widget.setMinimumWidth(self.lbl_widget.fontMetrics().horizontalAdvance(label) + 10)
        lay.addWidget(dot)
        lay.addWidget(self.value)
        lay.addWidget(self.lbl_widget)

    def set_label(self, label: str):
        self.lbl_widget.setText(label)
        self.lbl_widget.setMinimumWidth(self.lbl_widget.fontMetrics().horizontalAdvance(label) + 10)
        if self._on_click is not None:
            self.setToolTip(label)

    def _apply_style(self):
        bg = "#eef4ff" if self._active else "#ffffff"
        bd = self._color if self._active else C["border"]
        bw = "1.5px" if self._active else "1px"
        self.setStyleSheet(
            f"StatChip {{ background: {bg}; border: {bw} solid {bd}; border-radius: 14px; }}"
            "StatChip:hover { background: #f8fafc; }"
            "StatChip QLabel { border: none; background: transparent; }"
        )

    def set_active(self, active: bool):
        if self._active != active:
            self._active = active
            self._apply_style()

    def mousePressEvent(self, e):
        if self._on_click and e.button() == Qt.LeftButton:
            self._on_click()
        super().mousePressEvent(e)

    def set(self, n: int):
        self.value.setText(str(n))

    def count(self) -> int:
        return int(self.value.text())


class NumItem(QTableWidgetItem):
    """Sayısal sıralama yapan tablo hücresi."""
    def __init__(self, text: str, value: float):
        super().__init__(text)
        self.setData(Qt.UserRole + 1, value)

    def __lt__(self, other):
        try:
            return float(self.data(Qt.UserRole + 1)) < float(other.data(Qt.UserRole + 1))
        except (TypeError, ValueError):
            return super().__lt__(other)


def natural_key(text: str) -> list[tuple[int, int, str]]:
    """PL/28 < PL/29 < PL/278 sıralaması için anahtar."""
    return [(0, int(s), "") if s.isdecimal() else (1, 0, s.lower()) for s in re.split(r"(\d+)", text) if s]


class PieceItem(QTableWidgetItem):
    """Poz numarasını doğal sırayla sıralayan hücre."""
    def __lt__(self, other):
        return natural_key(self.text()) < natural_key(other.text())


THUMB_ROLE = Qt.UserRole + 2   # (geometri, renk)
BADGE_ROLE = Qt.UserRole + 3   # (simge, renk) veya None


class ThumbDelegate(QStyledItemDelegate):
    """İlk sütunda parçanın küçük şekli; varsa köşesinde durum işareti."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        geo, color = index.data(THUMB_ROLE) or (None, C["skip"])
        col = QColor(color)
        box = QRectF(option.rect).adjusted(8, 5, -8, -5)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if geo:
            xs, ys = [q[0] for q in geo["outer"]], [q[1] for q in geo["outer"]]
            x0, y0 = min(xs), min(ys)
            w, h = max(max(xs) - x0, 1e-3), max(max(ys) - y0, 1e-3)
            sc = min(box.width() / w, box.height() / h)
            ox, oy = box.center().x() - w * sc / 2, box.center().y() + h * sc / 2

            def m(x, y):
                return QPointF(ox + (x - x0) * sc, oy - (y - y0) * sc)

            path = QPainterPath()
            path.setFillRule(Qt.OddEvenFill)
            for ring in (geo["outer"], *geo["inner"]):
                path.moveTo(m(*ring[0]))
                for q in ring[1:]:
                    path.lineTo(m(*q))
                path.closeSubpath()
            for hole in geo["holes"]:
                r = max(0.8, hole.d / 2 * sc)
                path.addEllipse(m(hole.x + hole.ex / 2, hole.y + hole.ey / 2),
                                r + abs(hole.ex) / 2 * sc, r + abs(hole.ey) / 2 * sc)
            fill = QColor(col)
            fill.setAlpha(45)
            p.setBrush(fill)
            p.setPen(QPen(col, 1.1))
            p.drawPath(path)
            p.setPen(QPen(QColor(C["error"]), 1.1))
            for b in geo.get("bends") or []:
                p.drawLine(m(b.x1, b.y1), m(b.x2, b.y2))
        else:
            p.setBrush(col)
            p.setPen(Qt.NoPen)
            p.drawEllipse(box.center(), 3, 3)
        badge = index.data(BADGE_ROLE)
        if badge:
            c = QPointF(box.right() + 1, box.bottom() - 4)
            p.setBrush(QColor(badge[1]))
            p.setPen(QPen(QColor("#ffffff"), 1.4))
            p.drawEllipse(c, 7, 7)
            p.setFont(QFont("Segoe UI Symbol", 6, QFont.Bold))
            p.drawText(QRectF(c.x() - 7, c.y() - 7, 14, 14), Qt.AlignCenter, badge[0])
        p.restore()


COLS = ["", "Parça", "Tür", "Kalınlık", "Ebat", "Malzeme", "Adet", "Not"]
QTY_COL = 6
NOTE_COL = 7


class QtyDelegate(QStyledItemDelegate):
    """Tablodaki Adet sütunu için satır içi sayı düzenleyicisi (0 ve altı => 0 / çıktı yok)."""

    def createEditor(self, parent, option, index):
        sp = QSpinBox(parent)
        sp.setRange(-999, 9999)
        sp.setAlignment(Qt.AlignCenter)
        sp.setFrame(False)
        sp.setStyleSheet(
            f"QSpinBox {{ background:#ffffff; border:2px solid {C['accent']}; border-radius:4px; padding:1px 4px; font-weight:600; min-height:0; max-height:60px; }}"
        )
        return sp

    def setEditorData(self, editor, index):
        val = core.parse_qty_int(str(index.data() or "0"), default=0)
        editor.setValue(val)
        editor.selectAll()

    def setModelData(self, editor, model, index):
        editor.interpretText()
        val = max(0, int(editor.value()))
        model.setData(index, str(val), Qt.EditRole)
