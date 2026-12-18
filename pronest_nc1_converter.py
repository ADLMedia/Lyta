"""
Lyta Nest Converter - Arayüz (PySide6)

Akış: Kaynak klasör seç -> dosyalar otomatik analiz edilir (dosyalara henüz
yazılmaz) -> tabloda ve Parça sekmesinde sonucu/uyarıları kontrol et -> "Dönüştür".
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import traceback
from datetime import datetime

from PySide6.QtCore import Qt, QItemSelectionModel, QPointF, QRectF, QTimer
from PySide6.QtGui import (
    QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox,
    QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QSizePolicy, QSpinBox, QSplitter, QStyledItemDelegate, QTableWidget,
    QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pronest_core as core  # noqa: E402
import pronest_pdf  # noqa: E402

APP_SHORT = "Lyta"
APP_NAME = "Lyta Nest Converter"
APP_VERSION = "1.0.1"

DEFAULT_DIRS: list[str] = []


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# --------------------------------------------------------------------------- #
# Tema & terimler
# --------------------------------------------------------------------------- #
C = {
    "bg": "#f3f5f8",
    "panel": "#ffffff",
    "border": "#dde2ea",
    "text": "#1f2937",
    "muted": "#6b7280",
    "header": "#14213d",
    "accent": "#1d63d8",
    "accent_h": "#1752b6",
    "plate": "#0f766e",
    "bent": "#7c3aed",
    "manual": "#b45309",
    "warn": "#d97706",
    "skip": "#9ca3af",
    "error": "#dc2626",
    "ok": "#16a34a",
}

KIND_META = {
    core.KIND_PLATE: ("Düz sac", C["plate"]),
    core.KIND_BENT: ("Bükümlü", C["bent"]),
    core.KIND_MANUAL: ("Kontrol gerekli", C["manual"]),
    core.KIND_SKIP: ("Atlanacak", C["skip"]),
    core.KIND_ERROR: ("Hata", C["error"]),
}

QSS = f"""
* {{ font-family: 'Segoe UI'; font-size: 9.5pt; color: {C['text']}; }}
QMainWindow, #Central {{ background: {C['bg']}; }}
#Header {{ background: {C['header']}; }}
#Header QLabel {{ color: #ffffff; }}
#AppTitle {{ font-size: 14pt; font-weight: 600; }}
#AppSub {{ color: #a9b4c8; font-size: 9pt; }}
#Header QLineEdit {{
    background: #22304f; color: #ffffff; border: 1px solid #33456b;
    border-radius: 6px; padding: 6px 10px; selection-background-color: {C['accent']};
}}
#Header QPushButton {{
    background: #22304f; color: #ffffff; border: 1px solid #33456b;
    border-radius: 6px; padding: 6px 14px;
}}
#Header QPushButton:hover {{ background: #2c3d63; }}

#Card {{ background: {C['panel']}; border: 1px solid {C['border']}; border-radius: 8px; }}
#CardTitle {{ font-weight: 600; font-size: 10pt; }}
#Muted {{ color: {C['muted']}; }}
#Hint {{ color: {C['muted']}; font-size: 8.5pt; }}

QPushButton {{
    background: #ffffff; border: 1px solid {C['border']}; border-radius: 6px; padding: 6px 14px;
}}
QPushButton:hover {{ background: #f0f3f8; }}
QPushButton:disabled {{ color: #a0a7b4; }}
#Primary {{
    background: {C['accent']}; color: #ffffff; border: none; font-weight: 600;
    padding: 9px 26px; font-size: 10.5pt;
}}
#Primary:hover {{ background: {C['accent_h']}; }}
#Primary:disabled {{ background: #9fb8e6; color: #eef3fb; }}
QPushButton#SegBtn {{
    background: #ffffff; border: 1px solid {C['border']}; border-radius: 6px;
    padding: 5px 12px; color: {C['text']}; font-weight: 500;
}}
QPushButton#SegBtn:hover {{ background: #eef3fb; border-color: #b7ccf2; }}
QPushButton#SegBtn:checked {{
    background: {C['accent']}; border-color: {C['accent']}; color: #ffffff; font-weight: 600;
}}
QPushButton#SecBtn {{
    background: #ffffff; border: 1px solid {C['border']}; border-radius: 5px;
    padding: 2px 9px; font-size: 8.5pt; color: {C['muted']};
}}
QPushButton#SecBtn:hover {{ background: #eef3fb; color: {C['text']}; }}
QPushButton#SecBtn:checked {{
    background: #e3ebfb; border-color: {C['accent']}; color: {C['accent']}; font-weight: 600;
}}

QToolButton#Filter {{
    background: transparent; border: 1px solid transparent; border-radius: 14px;
    padding: 4px 12px; color: {C['muted']};
}}
QToolButton#Filter:hover {{ background: #e8edf5; }}
QToolButton#Filter:checked {{ background: #e3ebfb; color: {C['accent']}; border-color: #c4d5f5; font-weight: 600; }}

QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {{
    background: #ffffff; border: 1px solid {C['border']}; border-radius: 6px; padding: 5px 8px;
}}
QComboBox {{ padding: 5px 26px 5px 8px; }}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {C['accent']}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; width: 24px; border: none;
}}
QComboBox::down-arrow {{ image: url(%ARROW%); width: 10px; height: 10px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0px; border: none; }}
QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow {{ width: 0px; height: 0px; }}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled {{ background: #f3f4f6; color: #9ca3af; }}

QTableWidget {{
    background: #ffffff; border: none; gridline-color: #eef1f5;
    selection-background-color: #e3ebfb; selection-color: {C['text']};
    alternate-background-color: #fafbfd;
}}
QHeaderView::section {{
    background: #f7f9fc; border: none; border-bottom: 1px solid {C['border']};
    padding: 7px 8px; font-weight: 600; color: {C['muted']};
}}
QTabWidget::pane {{ border: none; background: {C['panel']}; }}
QTabBar::tab {{
    background: transparent; padding: 9px 16px; color: {C['muted']};
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {C['accent']}; border-bottom-color: {C['accent']}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {C['text']}; }}

QGroupBox {{ border: none; }}
QProgressBar {{
    background: #e7ebf1; border: none; border-radius: 4px; height: 8px; text-align: center;
}}
QProgressBar::chunk {{ background: {C['accent']}; border-radius: 4px; }}
QPlainTextEdit {{ background: #0f172a; color: #e2e8f0; border: none; font-family: Consolas; font-size: 9pt; }}
QScrollArea {{ border: none; background: transparent; }}
QSplitter::handle {{ background: {C['bg']}; }}
QCheckBox, QRadioButton {{ spacing: 7px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 15px; height: 15px; border: 1px solid #b6bfcc; background: #ffffff;
}}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {C['accent']}; }}
QCheckBox::indicator:checked {{
    background: {C['accent']}; border-color: {C['accent']}; image: url(%CHECK%);
}}
QRadioButton::indicator:checked {{
    border: 1px solid {C['accent']};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {C['accent']}, stop:0.45 {C['accent']}, stop:0.55 #ffffff, stop:1 #ffffff);
}}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: #f3f4f6; border-color: #d6dbe3; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: #a0a7b4; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cbd5e1; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #94a3b8; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ width: 0px; height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #cbd5e1; border-radius: 4px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: #94a3b8; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; height: 0px; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

QDialog, QMessageBox {{ background: {C['bg']}; color: {C['text']}; }}
QMenu {{ background: #ffffff; color: {C['text']}; border: 1px solid {C['border']}; border-radius: 6px; padding: 4px; }}
QMenu::item {{ padding: 6px 14px; border-radius: 4px; color: {C['text']}; }}
QMenu::item:selected {{ background: #e3ebfb; color: {C['accent']}; }}
QComboBox QAbstractItemView {{
    background: #ffffff; color: {C['text']}; border: 1px solid {C['border']};
    selection-background-color: #e3ebfb; selection-color: {C['text']}; outline: 0;
}}
QToolTip {{ background: {C['header']}; color: #ffffff; border: none; padding: 5px 8px; border-radius: 4px; }}
#DialogHeader {{ background: {C['header']}; }}
#DialogHeader QLabel {{ color: #ffffff; }}
#DialogFooter {{ background: #ffffff; border-top: 1px solid {C['border']}; }}
"""


def apply_light_palette(app: QApplication) -> None:
    """Windows koyu modu açıkken bile uygulamanın açık temasını korur."""
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(C["bg"]))
    pal.setColor(QPalette.WindowText, QColor(C["text"]))
    pal.setColor(QPalette.Base, QColor("#ffffff"))
    pal.setColor(QPalette.AlternateBase, QColor("#fafbfd"))
    pal.setColor(QPalette.Text, QColor(C["text"]))
    pal.setColor(QPalette.Button, QColor("#ffffff"))
    pal.setColor(QPalette.ButtonText, QColor(C["text"]))
    pal.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
    pal.setColor(QPalette.ToolTipText, QColor(C["text"]))
    pal.setColor(QPalette.Highlight, QColor(C["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.PlaceholderText, QColor(C["skip"]))
    app.setPalette(pal)


def build_qss() -> str:
    """Onay işareti ve combobox ok görsellerini üretip stil sayfasına yerleştirir."""
    import tempfile
    tmp = tempfile.gettempdir()
    path = os.path.join(tmp, "pronest_nc1_check.png")
    pm = QPixmap(30, 30)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    pth = QPainterPath()
    pth.moveTo(7, 15.5)
    pth.lineTo(12.5, 21)
    pth.lineTo(23, 9)
    p.drawPath(pth)
    p.end()
    pm.save(path)

    arrow_path = os.path.join(tmp, "pronest_nc1_chevron.png")
    apm = QPixmap(20, 20)
    apm.fill(Qt.transparent)
    ap = QPainter(apm)
    ap.setRenderHint(QPainter.Antialiasing)
    ap.setPen(QPen(QColor("#6b7280"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    apth = QPainterPath()
    apth.moveTo(5, 7.5)
    apth.lineTo(10, 12.5)
    apth.lineTo(15, 7.5)
    ap.drawPath(apth)
    ap.end()
    apm.save(arrow_path)

    return (
        QSS.replace("%CHECK%", path.replace("\\", "/"))
        .replace("%ARROW%", arrow_path.replace("\\", "/"))
    )


def app_icon() -> QIcon:
    ico = resource_path("app.ico")
    if os.path.exists(ico):
        return QIcon(ico)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(C["accent"]))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 12, 12)
    p.setPen(QPen(QColor("#ffffff"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    path.moveTo(20, 16)
    path.lineTo(20, 46)
    path.lineTo(46, 46)
    p.drawPath(path)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------- #
# Önizleme çizimi
# --------------------------------------------------------------------------- #
class PartPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.geo: dict | None = None
        self.sec: dict | None = None
        self.vector_preview = True
        self.message = "Önizleme için listeden bir parça seçin"
        self.setMinimumHeight(174)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_part(self, res: core.PartResult | None, vector_preview: bool = True, dim_mode: str = "OUTER"):
        self.vector_preview = vector_preview
        self.geo = core.preview_geometry(res) if res else None
        self.sec = core.compute_bend_section_data(res, dim_mode=dim_mode) if (res and res.kind == core.KIND_BENT) else None
        if res is None:
            self.message = "Önizleme için listeden bir parça seçin"
        elif self.geo is None:
            self.message = "Bu parça için önizleme yok\n" + (res.note or "")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fbfcfe"))
        p.setPen(QPen(QColor("#eef1f6"), 1))
        for x in range(0, self.width(), 20):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 20):
            p.drawLine(0, y, self.width(), y)

        if not self.geo:
            p.setPen(QColor(C["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            return

        split_mode = (self.sec is not None) and (self.width() >= 360)
        flat_w = int(self.width() * 0.64) if split_mode else self.width()
        flat_h = self.height()

        if split_mode:
            sec_box = QRectF(flat_w, 0, self.width() - flat_w, self.height())
            p.fillRect(sec_box, QColor("#f8fafc"))
            p.setPen(QPen(QColor(C["border"]), 1))
            p.drawLine(flat_w, 0, flat_w, self.height())
            p.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
            p.setPen(QColor(C["header"]))
            sec_title = "Kıvrılmış kesit (İç yüzey)" if self.sec.get("dim_mode") == "INNER" else "Kıvrılmış kesit (Dış yüzey)"
            p.drawText(QRectF(flat_w + 6, 4, sec_box.width() - 12, 16), Qt.AlignCenter, sec_title)
            pronest_pdf.draw_folded_section(p, sec_box.adjusted(2, 18, -2, -2), self.sec, compact=True)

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

        def m(x, y):
            if rot90:
                return QPointF(ox + (y - y0) * sc, oy - (x - x0) * sc)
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
        if self.sec:
            p_ch = self.sec["primary_chain"]
            s_ch = self.sec["secondary_chain"]
            dim_f = pronest_pdf._font(10)
            dim_c = QColor(C["accent"])
            if self.sec["axis"] == "X":
                pts_1 = [m(v, y1) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                n_1 = QPointF(0.0, -1.0) if not rot90 else QPointF(1.0, 0.0)
                pronest_pdf._draw_chain_dim(p, pts_1, p_ch["segments"], n_1, 12.0, dim_c, dim_f)
                if s_ch:
                    pts_2 = [m(v, y0) for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    n_2 = QPointF(0.0, 1.0) if not rot90 else QPointF(-1.0, 0.0)
                    pronest_pdf._draw_chain_dim(p, pts_2, s_ch["segments"], n_2, 12.0, QColor(C["plate"]), dim_f)
            else:
                pts_1 = [m(x1, v) for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                n_1 = QPointF(1.0, 0.0) if not rot90 else QPointF(0.0, -1.0)
                pronest_pdf._draw_chain_dim(p, pts_1, p_ch["segments"], n_1, 12.0, dim_c, dim_f)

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
                draw_rot = -float(mark.get("angle", 0.0)) - (90.0 if rot90 else 0.0)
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
            p.drawText(QRectF(8, 5, flat_w - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, "↻ 90° yatay görünüm")
            p.restore()

        # dış ölçüler
        p.setPen(QPen(QColor(C["muted"]), 1))
        p.setFont(QFont("Segoe UI", 8.5))
        if rot90:
            bl, br, tl = m(x0, y0), m(x0, y1), m(x1, y0)
        else:
            bl, br, tl = m(x0, y0), m(x1, y0), m(x0, y1)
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


class StatChip(QFrame):
    def __init__(self, label: str, color: str, on_click=None):
        super().__init__()
        self._color = color
        self._on_click = on_click
        self._active = False
        if on_click is not None:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(f"{label.capitalize()} filtresini uygula")
        self._apply_style()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 12, 6)
        lay.setSpacing(7)
        dot = QLabel()
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
        self.value = QLabel("0")
        self.value.setStyleSheet("font-weight: 700; font-size: 11pt;")
        txt = QLabel(label)
        txt.setStyleSheet(f"color: {C['muted']};")
        txt.setMinimumWidth(txt.fontMetrics().horizontalAdvance(label) + 10)
        lay.addWidget(dot)
        lay.addWidget(self.value)
        lay.addWidget(txt)

    def _apply_style(self):
        bg = "#eef4ff" if self._active else "#ffffff"
        bd = self._color if self._active else C["border"]
        bw = "1.5px" if self._active else "1px"
        self.setStyleSheet(
            f"StatChip {{ background: {bg}; border: {bw} solid {bd}; border-radius: 8px; }}"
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


# --------------------------------------------------------------------------- #
# Tek tasarım dilli diyaloglar
# --------------------------------------------------------------------------- #
_KIND_STYLE = {
    "info": ("i", C["accent"]),
    "ok": ("✓", C["ok"]),
    "warn": ("!", C["warn"]),
    "error": ("✗", C["error"]),
}


class LytaDialog(QDialog):
    """Uygulamanın genel tasarım diliyle uyumlu bilgi / uyarı / onay penceresi."""
    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        kind: str = "info",
        yes_text: str = "Tamam",
        no_text: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setMinimumWidth(420)
        self.setMaximumWidth(560)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Üst lacivert başlık şeridi
        hdr = QFrame()
        hdr.setObjectName("DialogHeader")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(10)

        sym, col = _KIND_STYLE.get(kind, _KIND_STYLE["info"])
        badge = QLabel(sym)
        badge.setFixedSize(26, 26)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            f"background:{col}; color:#ffffff; border-radius:13px; font-weight:700; font-size:10.5pt;"
        )
        hl.addWidget(badge)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("color:#ffffff; font-size:11pt; font-weight:600;")
        hl.addWidget(t_lbl, 1)

        brand = QLabel(APP_SHORT)
        brand.setStyleSheet("color:#a9b4c8; font-size:9pt; font-weight:600;")
        hl.addWidget(brand)
        root.addWidget(hdr)

        # Gövde
        body = QWidget()
        body.setStyleSheet(f"background:{C['bg']};")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 14, 16, 14)
        box, box_lay, _ = card()
        msg_lbl = QLabel(message)
        msg_lbl.setWordWrap(True)
        msg_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        msg_lbl.setStyleSheet(f"color:{C['text']}; font-size:9.5pt; line-height:1.35;")
        box_lay.addWidget(msg_lbl)
        bl.addWidget(box)
        root.addWidget(body, 1)

        # Alt buton şeridi
        ftr = QFrame()
        ftr.setObjectName("DialogFooter")
        fl = QHBoxLayout(ftr)
        fl.setContentsMargins(16, 10, 16, 10)
        fl.setSpacing(8)
        fl.addStretch(1)
        if no_text:
            btn_no = QPushButton(no_text)
            btn_no.setCursor(Qt.PointingHandCursor)
            btn_no.clicked.connect(self.reject)
            fl.addWidget(btn_no)
        btn_yes = QPushButton(yes_text)
        btn_yes.setObjectName("Primary")
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.setDefault(True)
        btn_yes.clicked.connect(self.accept)
        fl.addWidget(btn_yes)
        root.addWidget(ftr)


class ConvertSummaryDialog(QDialog):
    """Dönüştürme tamamlandığında gösterilen özet penceresi."""
    def __init__(
        self,
        parent: QWidget | None,
        *,
        ok: int,
        err: int,
        plate_cnt: int,
        bent_cnt: int,
        manual_cnt: int,
        skip_cnt: int,
        out_dir: str | None,
        backup: bool,
        fmt_label: str = "",
        csv_path: str | None = None,
        pdf_path: str | None = None,
        pdf_pages: int = 0,
        overview_path: str | None = None,
    ):
        super().__init__(parent)
        self.open_requested = False
        self.pdf_path = pdf_path
        self.overview_path = overview_path
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Başlık şeridi
        hdr = QFrame()
        hdr.setObjectName("DialogHeader")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(18, 14, 18, 14)
        hl.setSpacing(12)

        has_err = err > 0
        sym, col = ("!", C["warn"]) if has_err else ("✓", C["ok"])
        badge = QLabel(sym)
        badge.setFixedSize(30, 30)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            f"background:{col}; color:#ffffff; border-radius:15px; font-weight:700; font-size:12pt;"
        )
        hl.addWidget(badge)

        tbox = QVBoxLayout()
        tbox.setSpacing(1)
        t_lbl = QLabel("Dönüştürme hatalarla tamamlandı" if has_err else "Dönüştürme tamamlandı")
        t_lbl.setStyleSheet("color:#ffffff; font-size:11.5pt; font-weight:600;")
        s_lbl = QLabel(APP_NAME)
        s_lbl.setStyleSheet("color:#a9b4c8; font-size:8.5pt;")
        tbox.addWidget(t_lbl)
        tbox.addWidget(s_lbl)
        hl.addLayout(tbox, 1)
        root.addWidget(hdr)

        # Gövde
        body = QWidget()
        body.setStyleSheet(f"background:{C['bg']};")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 14, 16, 14)
        bl.setSpacing(10)

        # 4 metrik kartı
        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        metrics = [
            ("Yazılan", str(ok), C["ok"], f"{plate_cnt} düz sac · {bent_cnt} bükümlü"),
            ("Hatalı", str(err), C["error"] if err else C["muted"], ""),
            ("Kontrol", str(manual_cnt), C["manual"] if manual_cnt else C["muted"], ""),
            ("Atlanan", str(skip_cnt), C["muted"], ""),
        ]
        for label, val, mcol, sub_txt in metrics:
            mc, ml, _ = card()
            ml.setContentsMargins(12, 10, 12, 10)
            ml.setSpacing(2)
            v_lbl = QLabel(val)
            v_lbl.setStyleSheet(f"color:{mcol}; font-size:17pt; font-weight:700;")
            k_lbl = QLabel(label)
            k_lbl.setStyleSheet(f"color:{C['text']}; font-size:9pt; font-weight:600;")
            ml.addWidget(v_lbl)
            ml.addWidget(k_lbl)
            if sub_txt:
                sub_l = QLabel(sub_txt)
                sub_l.setStyleSheet(f"color:{C['muted']}; font-size:8pt;")
                ml.addWidget(sub_l)
            ml.addStretch(1)
            mrow.addWidget(mc, 1)
        bl.addLayout(mrow)

        # Çıktı konumu kartı
        oc, ol, _ = card()
        ol.setContentsMargins(14, 10, 14, 10)
        ol.setSpacing(3)
        if fmt_label:
            fl_lbl = QLabel(f"Format: <b>{fmt_label}</b>")
            fl_lbl.setStyleSheet(f"color:{C['text']}; font-size:9pt;")
            ol.addWidget(fl_lbl)
        if out_dir:
            ot = QLabel("Çıktı klasörü")
            ot.setStyleSheet(f"color:{C['muted']}; font-size:8.5pt; font-weight:600;")
            ov = QLabel(out_dir)
            ov.setWordWrap(True)
            ov.setTextInteractionFlags(Qt.TextSelectableByMouse)
            ov.setStyleSheet(f"color:{C['text']}; font-size:9pt;")
            ol.addWidget(ot)
            ol.addWidget(ov)
        else:
            ot = QLabel("Kaynak klasörüne yazıldı")
            ot.setStyleSheet(f"color:{C['text']}; font-size:9.5pt; font-weight:600;")
            ol.addWidget(ot)
            if backup:
                ob = QLabel("NC1 üzerine yazılırken .bak yedek dosyaları oluşturuldu")
                ob.setStyleSheet(f"color:{C['muted']}; font-size:8.5pt;")
                ol.addWidget(ob)
        if csv_path:
            oc_lbl = QLabel(f"Parça listesi: {os.path.basename(csv_path)}")
            oc_lbl.setStyleSheet(f"color:{C['plate']}; font-size:8.5pt; font-weight:600;")
            ol.addWidget(oc_lbl)
        if overview_path:
            ov_lbl = QLabel(f"Tüm kesimler DXF: {os.path.basename(overview_path)} (1:1 ölçek · kategorili)")
            ov_lbl.setStyleSheet(f"color:{C['accent']}; font-size:8.5pt; font-weight:600;")
            ol.addWidget(ov_lbl)
        if pdf_path:
            op_lbl = QLabel(f"Abkant büküm föyü: {os.path.basename(pdf_path)} ({pdf_pages} sayfa · A4)")
            op_lbl.setStyleSheet(f"color:{C['bent']}; font-size:8.5pt; font-weight:600;")
            ol.addWidget(op_lbl)
        bl.addWidget(oc)
        root.addWidget(body, 1)

        # Alt buton şeridi
        ftr = QFrame()
        ftr.setObjectName("DialogFooter")
        fl = QHBoxLayout(ftr)
        fl.setContentsMargins(16, 10, 16, 10)
        fl.setSpacing(8)
        if out_dir or csv_path or pdf_path or overview_path:
            btn_open = QPushButton("Çıktı klasörünü aç")
            btn_open.setCursor(Qt.PointingHandCursor)
            btn_open.clicked.connect(self._on_open)
            fl.addWidget(btn_open)
        if overview_path:
            btn_ov = QPushButton("Özet DXF'i aç")
            btn_ov.setCursor(Qt.PointingHandCursor)
            btn_ov.clicked.connect(self._on_open_overview)
            fl.addWidget(btn_ov)
        if pdf_path:
            btn_pdf = QPushButton("Abkant PDF'i aç")
            btn_pdf.setCursor(Qt.PointingHandCursor)
            btn_pdf.clicked.connect(self._on_open_pdf)
            fl.addWidget(btn_pdf)
        fl.addStretch(1)
        btn_ok = QPushButton("Tamam")
        btn_ok.setObjectName("Primary")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        fl.addWidget(btn_ok)
        root.addWidget(ftr)

    def _on_open(self):
        self.open_requested = True
        self.accept()

    def _on_open_overview(self):
        if self.overview_path and os.path.exists(self.overview_path):
            os.startfile(self.overview_path)

    def _on_open_pdf(self):
        if self.pdf_path and os.path.exists(self.pdf_path):
            os.startfile(self.pdf_path)


def show_info(parent: QWidget | None, title: str, message: str) -> None:
    LytaDialog(parent, title, message, kind="info").exec()


def show_warn(parent: QWidget | None, title: str, message: str) -> None:
    LytaDialog(parent, title, message, kind="warn").exec()


def ask_confirm(
    parent: QWidget | None,
    title: str,
    message: str,
    yes_text: str = "Devam et",
    no_text: str = "Vazgeç",
) -> bool:
    return LytaDialog(parent, title, message, kind="warn", yes_text=yes_text, no_text=no_text).exec() == QDialog.Accepted


# --------------------------------------------------------------------------- #
# Ana pencere
# --------------------------------------------------------------------------- #
COLS = ["", "Dosya", "Parça", "Tür", "Kalınlık", "Kesim ölçüsü", "Malzeme", "Adet", "Not"]
QTY_COL = 7


class QtyDelegate(QStyledItemDelegate):
    """Tablodaki Adet sütunu için satır içi sayı düzenleyicisi (0 ve altı => 0 / çıktı yok)."""

    def createEditor(self, parent, option, index):
        sp = QSpinBox(parent)
        sp.setRange(-999, 9999)
        sp.setAlignment(Qt.AlignCenter)
        sp.setFrame(False)
        sp.setStyleSheet(
            f"QSpinBox {{ background:#ffffff; border:2px solid {C['accent']}; border-radius:4px; padding:1px 4px; font-weight:600; }}"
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = core.Settings.load()
        self.results: list[core.PartResult] = []
        self.written: dict[str, list[str] | str] = {}
        self.filter_kind: str | None = None
        self._loading = True
        self._loading_part = False

        self.setWindowTitle(f"{APP_NAME}  ·  v{APP_VERSION}")
        self.setWindowIcon(app_icon())
        self.resize(1380, 860)
        self.setMinimumSize(1100, 700)
        self.setAcceptDrops(True)

        central = QWidget()
        central.setObjectName("Central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 14, 16, 0)
        bl.setSpacing(12)
        bl.addLayout(self._build_stats_row())

        split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(12)
        split.addWidget(self._build_table_card())
        split.addWidget(self._build_side_panel())
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([810, 530])
        bl.addWidget(split, 1)
        root.addWidget(body, 1)
        root.addWidget(self._build_footer())

        self._apply_settings_to_ui()
        self._loading = False
        self._reanalyze_timer = QTimer(self, singleShot=True, interval=250)
        self._reanalyze_timer.timeout.connect(lambda: self.analyze(keep_selection=True))
        self._update_bend_controls()
        self._update_mark_controls()
        self._update_output_controls()

        start = self.s.last_source_dir if os.path.isdir(self.s.last_source_dir) else ""
        if start:
            self.src_edit.setText(start)
            self.analyze()
        else:
            self._show_preview([])
            self.log("Başlamak için kaynak NC1 klasörünü seçin.")

    # ------------------------------------------------------------- header
    def _build_header(self) -> QWidget:
        w = QFrame()
        w.setObjectName("Header")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(34, 34))
        lay.addWidget(icon)
        tbox = QVBoxLayout()
        tbox.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("AppTitle")
        sub = QLabel("Tekla DSTV (.nc1)  ·  ProNest NC1 / DXF çıktı, açınım ve markalama")
        sub.setObjectName("AppSub")
        tbox.addWidget(t)
        tbox.addWidget(sub)
        lay.addLayout(tbox)
        lay.addSpacing(26)

        lbl = QLabel("Kaynak klasör")
        lbl.setStyleSheet("color:#a9b4c8;")
        lay.addWidget(lbl)
        self.src_edit = QLineEdit()
        self.src_edit.setPlaceholderText("DSTV (.nc1) dosyalarının bulunduğu klasör…")
        self.src_edit.returnPressed.connect(self.analyze)
        lay.addWidget(self.src_edit, 1)
        b1 = QPushButton("Gözat…")
        b1.clicked.connect(self.browse_source)
        b2 = QPushButton("Yenile")
        b2.clicked.connect(self.analyze)
        b3 = QPushButton("Klasörü aç")
        b3.clicked.connect(lambda: self._open_dir(self.src_edit.text().strip()))
        for b in (b1, b2, b3):
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)
        return w

    # ------------------------------------------------------------- stats
    def _build_stats_row(self) -> QHBoxLayout:
        lay = QHBoxLayout()
        lay.setSpacing(8)
        self.chip_total = StatChip("dosya", C["accent"], lambda: self._set_filter(None))
        self.chip_plate = StatChip("düz sac", C["plate"], lambda: self._set_filter(core.KIND_PLATE))
        self.chip_bent = StatChip("bükümlü", C["bent"], lambda: self._set_filter(core.KIND_BENT))
        self.chip_warn = StatChip("uyarı", C["warn"], lambda: self._set_filter("WARN"))
        self.chip_manual = StatChip("kontrol gerekli", C["manual"], lambda: self._set_filter(core.KIND_MANUAL))
        self.chip_skip = StatChip("atlanacak", C["skip"], lambda: self._set_filter(core.KIND_SKIP))
        self._chips_by_filter = {
            None: self.chip_total,
            core.KIND_PLATE: self.chip_plate,
            core.KIND_BENT: self.chip_bent,
            "WARN": self.chip_warn,
            core.KIND_MANUAL: self.chip_manual,
            core.KIND_SKIP: self.chip_skip,
        }
        self.chip_total.set_active(True)
        for chip in (self.chip_total, self.chip_plate, self.chip_bent,
                     self.chip_warn, self.chip_manual, self.chip_skip):
            lay.addWidget(chip)
        lay.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Dosya / parça ara…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self._apply_filter)
        lay.addWidget(self.search)
        return lay

    # ------------------------------------------------------------- table
    def _build_table_card(self) -> QWidget:
        f, lay, _ = card()
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(4)

        fl = QHBoxLayout()
        fl.setContentsMargins(12, 0, 12, 0)
        fl.setSpacing(4)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons: dict[str | None, QToolButton] = {}
        filters = (
            ("Tümü", None),
            ("Düz sac", core.KIND_PLATE),
            ("Bükümlü", core.KIND_BENT),
            ("Uyarılı", "WARN"),
            ("Kontrol gerekli", core.KIND_MANUAL),
            ("Atlanacak", core.KIND_SKIP),
        )
        for text, kind in filters:
            b = QToolButton()
            b.setObjectName("Filter")
            b.setText(text)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=kind: self._set_filter(k))
            self.filter_group.addButton(b)
            self.filter_buttons[kind] = b
            fl.addWidget(b)
            if kind is None:
                b.setChecked(True)
        fl.addStretch(1)
        lay.addLayout(fl)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeaderItem(QTY_COL).setToolTip(
            "Adet (düzenlemek için çift tıklayın — 0 yapılırsa çıktı alınmaz)"
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.table.setItemDelegateForColumn(QTY_COL, QtyDelegate(self.table))
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        for i, wdt in enumerate((26, 115, 80, 118, 62, 125, 115, 58)):
            self.table.setColumnWidth(i, wdt)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.itemChanged.connect(self._on_table_item_changed)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.doubleClicked.connect(self._on_table_double_clicked)
        lay.addWidget(self.table, 1)
        return f

    # ------------------------------------------------------------- side panel
    def _build_side_panel(self) -> QWidget:
        f, lay, _ = card()
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_part_tab(), "Parça")
        self.tabs.addTab(self._build_settings_tab(), "Genel ayarlar")
        self.tabs.addTab(self._build_log_tab(), "İşlem kaydı")
        lay.addWidget(self.tabs)
        return f

    def _build_part_tab(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(12, 6, 12, 8)
        lay.setSpacing(5)

        self.pv_title = QLabel("—")
        self.pv_title.setStyleSheet("font-size: 11.5pt; font-weight: 600;")
        self.btn_sec_outer = QPushButton("Dış ölçü")
        self.btn_sec_inner = QPushButton("İç ölçü")
        self.sec_dim_grp = QButtonGroup(self)
        self.sec_dim_grp.setExclusive(True)
        self.sec_dim_bar = QWidget()
        sdl = QHBoxLayout(self.sec_dim_bar)
        sdl.setContentsMargins(0, 0, 0, 0)
        sdl.setSpacing(4)
        for btn, mode in ((self.btn_sec_outer, "OUTER"), (self.btn_sec_inner, "INNER")):
            btn.setObjectName("SecBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip("Kesit A-A ölçülerini sacın dış veya iç yüzeyine göre gösterir")
            btn.clicked.connect(lambda _=False, md=mode: self._set_section_dim_mode(md))
            self.sec_dim_grp.addButton(btn)
            sdl.addWidget(btn)
        self.sec_dim_bar.setVisible(False)
        self.pv_warn_badge = QLabel("Uyarı")
        self.pv_warn_badge.setStyleSheet(
            f"color:{C['warn']}; background:#fef3c7; border:1px solid {C['warn']}; "
            "border-radius:10px; padding:2px 10px; font-weight:600;"
        )
        self.pv_warn_badge.setVisible(False)
        self.pv_kind = QLabel("")
        th = QHBoxLayout()
        th.addWidget(self.pv_title)
        th.addStretch(1)
        th.addWidget(self.sec_dim_bar)
        th.addWidget(self.pv_warn_badge)
        th.addWidget(self.pv_kind)
        lay.addLayout(th)

        self.preview = PartPreview()
        self.preview.setStyleSheet(f"border: 1px solid {C['border']}; border-radius: 6px;")
        lay.addWidget(self.preview, 1)

        self.pv_details = QLabel("")
        self.pv_details.setWordWrap(True)
        self.pv_details.setTextFormat(Qt.RichText)
        self.pv_details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.pv_details)

        # Bu parçaya özel ayarlar kartı
        self.ov_card, ov_lay, self.ov_title = card("Bu parçaya özel ayarlar")
        ov_lay.setContentsMargins(12, 6, 12, 6)
        ov_lay.setSpacing(4)
        self.ov_include = QCheckBox("Dönüştürmeye dahil et")
        self.ov_flip = QCheckBox("Delik tarafını çevir (büküm tarafı ters ise)")
        ov_lay.addWidget(self.ov_include)
        ov_lay.addWidget(self.ov_flip)

        ov_form = QFormLayout()
        ov_form.setHorizontalSpacing(10)
        ov_form.setVerticalSpacing(4)

        qty_row = QHBoxLayout()
        self.ov_qty = QSpinBox()
        self.ov_qty.setRange(0, 9999)
        self.ov_qty.setSpecialValueText("0 (Çıktı yok)")
        self.ov_qty.setFixedWidth(118)
        self.ov_qty.setToolTip("0 yapılırsa bu parça için çıktı (DXF/NC1/PDF) üretilmez")
        self.ov_qty_orig_lbl = QLabel("")
        self.ov_qty_orig_lbl.setStyleSheet(f"color: {C['muted']}; font-size: 8.5pt;")
        qty_row.addWidget(self.ov_qty)
        qty_row.addWidget(self.ov_qty_orig_lbl, 1)
        ov_form.addRow("Adet", qty_row)

        bd_row = QHBoxLayout()
        self.ov_bd_mode = QComboBox()
        self.ov_bd_mode.addItem("Genel ayarı kullan", "GLOBAL")
        self.ov_bd_mode.addItem("Düşüm yapma (0 mm — tam boy)", "ZERO")
        self.ov_bd_mode.addItem("Elle gir", "MANUAL")
        self.ov_bd_spin = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=100.0, singleStep=0.5, suffix=" mm")
        self.ov_bd_spin.setFixedWidth(92)
        bd_row.addWidget(self.ov_bd_mode, 1)
        bd_row.addWidget(self.ov_bd_spin)
        ov_form.addRow("Büküm düşümü", bd_row)

        self.ov_mat = QComboBox()
        self.ov_mat.addItem("Genel ayarı kullan", None)
        self.ov_mat.addItem("MS (Siyah sac)", "MS")
        self.ov_mat.addItem("SS (Paslanmaz)", "SS")
        self.ov_mat.addItem("AL (Alüminyum)", "AL")
        self.ov_mat.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ov_mat.setMinimumContentsLength(10)
        ov_form.addRow("Malzeme", self.ov_mat)

        mk_row = QHBoxLayout()
        self.ov_mark_mode = QComboBox()
        self.ov_mark_mode.addItem("Genel ayarı kullan", "GLOBAL")
        self.ov_mark_mode.addItem("Bu parçada kapalı", "OFF")
        self.ov_mark_mode.addItem("Özel yazı", "CUSTOM")
        self.ov_mark_mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ov_mark_mode.setMinimumContentsLength(10)
        self.ov_mark_edit = QLineEdit()
        self.ov_mark_edit.setPlaceholderText("Özel yazı…")
        mk_row.addWidget(self.ov_mark_mode, 1)
        mk_row.addWidget(self.ov_mark_edit, 1)
        ov_form.addRow("Lazer yazısı", mk_row)

        ov_lay.addLayout(ov_form)

        self.ov_reset = QPushButton("Genel ayarlara döndür")
        self.ov_reset.setCursor(Qt.PointingHandCursor)
        ov_lay.addWidget(self.ov_reset, 0, Qt.AlignLeft)
        lay.addWidget(self.ov_card)

        self.ov_include.toggled.connect(self._on_part_override_changed)
        self.ov_flip.toggled.connect(self._on_part_override_changed)
        self.ov_qty.valueChanged.connect(self._on_part_qty_changed)
        self.ov_bd_mode.currentIndexChanged.connect(self._on_part_bd_mode_changed)
        self.ov_bd_spin.valueChanged.connect(self._on_part_override_changed)
        self.ov_mat.currentIndexChanged.connect(self._on_part_override_changed)
        self.ov_mark_mode.currentIndexChanged.connect(self._on_part_mark_mode_changed)
        self.ov_mark_edit.editingFinished.connect(self._on_part_override_changed)
        self.ov_reset.clicked.connect(self._reset_selected_overrides)

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(inner)
        inner.setStyleSheet(f"background: {C['panel']};")
        return sa

    def _build_settings_tab(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(12)

        # --- Malzeme ve profil
        c1, l1, _ = card("Malzeme ve profil")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.cb_material = QComboBox()
        for key, txt in (
            ("AUTO", "Otomatik (S235 → MS, 304 → SS, Alu → AL)"),
            ("MS", "Tümünü MS yap"),
            ("SS", "Tümünü SS yap"),
            ("AL", "Tümünü AL yap"),
            ("NONE", "Değiştirme"),
        ):
            self.cb_material.addItem(txt, key)
        form.addRow("Malzeme eşleme", self.cb_material)
        l1.addLayout(form)
        self.chk_fl = QCheckBox("FL (lama) profillerini de düz sac olarak işle")
        l1.addWidget(self.chk_fl)
        l1.addWidget(hint("Profil adı 'PL' yapılır; PL ve BL ile başlayan düz saclar işlenir."))
        lay.addWidget(c1)

        # --- Büküm açınımı ve uzama düşümü
        c2, l2, _ = card("Büküm açınımı ve uzama düşümü")
        self.chk_unfold = QCheckBox("Bükümlü (L) parçaları düz sac açınımına çevir")
        self.chk_apply_bd = QCheckBox("Büküm uzama düşümü uygula (sac uzadığı için açınımı küçült)")
        self.chk_bend_section_only = QCheckBox(
            "Bükümlülerde sadece 3 görünüş + kesit çıkar (açınım yok)"
        )
        l2.addWidget(self.chk_unfold)
        l2.addWidget(self.chk_apply_bd)
        l2.addWidget(self.chk_bend_section_only)

        self.bend_form = QFormLayout()
        self.bend_form.setHorizontalSpacing(14)
        self.bend_form.setVerticalSpacing(8)

        self.cb_method = QComboBox()
        self.cb_method.addItem("Otomatik (DIN 6935)", "DIN6935")
        self.cb_method.addItem("Sabit K-faktörü", "KFACTOR")
        self.cb_method.addItem("Sabit düşüm (kalınlık × katsayı)", "TFACTOR")
        self.lbl_method = QLabel("Hesap yöntemi")
        self.bend_form.addRow(self.lbl_method, self.cb_method)

        rrow = QHBoxLayout()
        self.chk_rfile = QCheckBox("Dosyadan al")
        self.sp_radius = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=100.0, singleStep=0.5, suffix=" mm")
        self.sp_radius.setFixedWidth(100)
        rrow.addWidget(self.chk_rfile)
        rrow.addSpacing(8)
        rrow.addWidget(self.sp_radius)
        rrow.addStretch(1)
        self.radius_row_widget = QWidget()
        self.radius_row_widget.setLayout(rrow)
        rrow.setContentsMargins(0, 0, 0, 0)
        self.lbl_radius = QLabel("İç büküm radyüsü")
        self.bend_form.addRow(self.lbl_radius, self.radius_row_widget)

        self.sp_k = QDoubleSpinBox(decimals=3, minimum=0.0, maximum=0.5, singleStep=0.01)
        self.lbl_k = QLabel("K-faktörü")
        self.bend_form.addRow(self.lbl_k, self.sp_k)

        self.sp_n = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=5.0, singleStep=0.05, suffix=" × t")
        self.lbl_n = QLabel("Düşüm katsayısı")
        self.bend_form.addRow(self.lbl_n, self.sp_n)
        l2.addLayout(self.bend_form)

        self.lbl_bd_example = QLabel("")
        self.lbl_bd_example.setStyleSheet(
            "background:#f5f3ff; color:#5b21b6; border:1px solid #ddd6fe; border-radius:6px; padding:8px;"
        )
        self.lbl_bd_example.setWordWrap(True)
        l2.addWidget(self.lbl_bd_example)
        l2.addWidget(hint(
            "Büküm uzama düşümü kapatıldığında hem L profillerde hem de Tekla KA bükümlü plakalarda "
            "sac küçültülmez; kesim açınımı dış kol boylarının tam toplamı (BD = 0 mm) olarak verilir."
        ))
        lay.addWidget(c2)

        # --- Abkant föyü ve büküm gösterimi
        c_disp, l_disp, _ = card("Abkant föyü ve büküm gösterimi")
        disp_form = QFormLayout()
        disp_form.setLabelAlignment(Qt.AlignLeft)
        disp_form.setHorizontalSpacing(14)
        disp_form.setVerticalSpacing(8)

        self.cb_sec_dim = QComboBox()
        self.cb_sec_dim.addItem("Dış yüzey — dıştan dışa (Önerilen)", "OUTER")
        self.cb_sec_dim.addItem("İç yüzey — içten içe", "INNER")
        disp_form.addRow("Kesit ölçüsü", self.cb_sec_dim)

        self.cb_bendline = QComboBox()
        self.cb_bendline.addItem("Kesik çizgi (Önerilen)", "KO_DASH")
        self.cb_bendline.addItem("Düz çizgi", "KO")
        self.cb_bendline.addItem("Yalnızca büküm verisi (KA)", "KA")
        self.cb_bendline.addItem("Ekleme", "NONE")
        disp_form.addRow("Büküm çizgisi", self.cb_bendline)
        l_disp.addLayout(disp_form)

        self.chk_bend_pdf = QCheckBox("A4 Abkant Büküm Föyü oluştur (abkant_bukum_foyu.pdf)")
        self.chk_dxf_display = QCheckBox("DXF içine büküm ölçüleri ve Kesit A-A çizimi ekle (DISPLAY)")
        self.chk_bend_mark_angle = QCheckBox("Büküm açısını sac üzerine lazerle kazı (markalama katmanı)")
        l_disp.addWidget(self.chk_bend_pdf)
        l_disp.addWidget(self.chk_dxf_display)
        l_disp.addWidget(self.chk_bend_mark_angle)
        lay.addWidget(c_disp)

        # --- Lazer markalama (parça yazısı)
        c_mark, l_mark, _ = card("Lazer markalama (parça yazısı)")
        self.chk_mark = QCheckBox("Parçalara lazer yazısı ekle")
        l_mark.addWidget(self.chk_mark)

        mk_checks = QHBoxLayout()
        self.chk_mark_piece = QCheckBox("Poz numarasını ekle")
        self.chk_mark_proj = QCheckBox("Proje adını ekle")
        mk_checks.addWidget(self.chk_mark_piece)
        mk_checks.addWidget(self.chk_mark_proj)
        mk_checks.addStretch(1)
        l_mark.addLayout(mk_checks)

        self.mark_form = QFormLayout()
        self.mark_form.setHorizontalSpacing(14)
        self.mark_form.setVerticalSpacing(8)
        self.ed_mark_proj = QLineEdit()
        self.ed_mark_proj.setPlaceholderText("Boş bırakılırsa klasörden otomatik alınır")
        self.mark_form.addRow("Proje adı", self.ed_mark_proj)

        self.ed_mark_custom = QLineEdit()
        self.ed_mark_custom.setPlaceholderText("Örn. PROJE1, REV3 (isteğe bağlı)")
        self.mark_form.addRow("Özel yazı", self.ed_mark_custom)

        self.sp_mark_h = QDoubleSpinBox(decimals=0, minimum=4, maximum=30, singleStep=1, suffix=" mm")
        self.sp_mark_h.setFixedWidth(90)
        self.mark_form.addRow("Yazı yüksekliği", self.sp_mark_h)
        l_mark.addLayout(self.mark_form)

        self.lbl_mark_example = QLabel("")
        self.lbl_mark_example.setStyleSheet(
            "background:#f0fdfa; color:#0f766e; border:1px solid #ccfbf1; border-radius:6px; padding:8px;"
        )
        self.lbl_mark_example.setWordWrap(True)
        l_mark.addWidget(self.lbl_mark_example)
        l_mark.addWidget(hint("DXF'te seçili markalama katmanına (ACI 2), NC1'de SI bloğuna yazılır."))
        lay.addWidget(c_mark)

        # --- DXF ve dosya ayarları
        c_dxf, l_dxf, _ = card("DXF ve dosya ayarları")
        dxf_form = QFormLayout()
        dxf_form.setLabelAlignment(Qt.AlignLeft)
        dxf_form.setHorizontalSpacing(14)
        dxf_form.setVerticalSpacing(8)

        self.cb_dxf_layer = QComboBox()
        self.cb_dxf_layer.addItem("MARK (ACI 2 - Sarı)", "MARK")
        self.cb_dxf_layer.addItem("SCRIBE (ACI 2 - Sarı)", "SCRIBE")
        self.cb_dxf_layer.addItem("2 (ACI 2 - Sarı)", "2")
        self.lbl_dxf_layer = QLabel("Markalama katmanı")
        dxf_form.addRow(self.lbl_dxf_layer, self.cb_dxf_layer)

        self.cb_dxf_text = QComboBox()
        self.cb_dxf_text.addItem("Vektör çizgi (Önerilen)", "VECTOR")
        self.cb_dxf_text.addItem("DXF TEXT", "TEXT")
        self.lbl_dxf_text = QLabel("DXF yazı tipi")
        dxf_form.addRow(self.lbl_dxf_text, self.cb_dxf_text)

        self.cb_dxf_name = QComboBox()
        self.cb_dxf_name.addItem("Detaylı ({poz}_{kalinlik}mm_x{adet}.dxf)", "DETAILED")
        self.cb_dxf_name.addItem("Sade ({poz}.dxf)", "SIMPLE")
        self.lbl_dxf_name = QLabel("Dosya adlandırma")
        dxf_form.addRow(self.lbl_dxf_name, self.cb_dxf_name)
        l_dxf.addLayout(dxf_form)

        self.chk_dxf_name_mat = QCheckBox("Dosya adında malzemeyi yaz (MS / SS / AL)")
        self.chk_dxf_group_thk = QCheckBox("Kalınlığa ve bükümlülere göre alt klasörle (8mm\\, 10mm\\, Bukumlu\\)")
        self.chk_dxf_overview = QCheckBox("Tüm kesimleri tek özet DXF dosyasında topla (tum_kesimler.dxf)")
        self.chk_dxf_csv = QCheckBox("Özet parça listesi oluştur (parca_listesi.csv)")
        self.chk_backup = QCheckBox("NC1 üzerine yazarken .bak yedeği oluştur")
        l_dxf.addWidget(self.chk_dxf_name_mat)
        l_dxf.addWidget(self.chk_dxf_group_thk)
        l_dxf.addWidget(self.chk_dxf_overview)
        l_dxf.addWidget(self.chk_dxf_csv)
        l_dxf.addWidget(self.chk_backup)
        self.lbl_dxf_name_example = QLabel("")
        self.lbl_dxf_name_example.setStyleSheet(
            "background:#f8fafc; color:#334155; border:1px solid #e2e8f0; border-radius:6px; padding:6px 8px; font-size:8.5pt;"
        )
        l_dxf.addWidget(self.lbl_dxf_name_example)
        l_dxf.addWidget(hint(
            "Kesim: CUT (ACI 1 - Kırmızı)  ·  Markalama: MARK / SCRIBE / 2 (ACI 2 - Sarı)  ·  DXF R2000 (1:1 mm)"
        ))

        btn_row = QHBoxLayout()
        rs = QPushButton("Varsayılanlara dön")
        rs.setCursor(Qt.PointingHandCursor)
        rs.clicked.connect(self._reset_settings)
        rs_ov = QPushButton("Tüm parça ayarlarını sil")
        rs_ov.setCursor(Qt.PointingHandCursor)
        rs_ov.clicked.connect(self._clear_all_overrides)
        btn_row.addWidget(rs)
        btn_row.addWidget(rs_ov)
        btn_row.addStretch(1)
        l_dxf.addLayout(btn_row)
        lay.addWidget(c_dxf)
        lay.addStretch(1)

        for wdg in (self.cb_material, self.cb_method, self.cb_bendline, self.cb_sec_dim,
                    self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name):
            wdg.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            wdg.setMinimumContentsLength(12)
            wdg.currentIndexChanged.connect(self._on_setting_changed)
        for wdg in (self.chk_fl, self.chk_unfold, self.chk_apply_bd, self.chk_bend_section_only, self.chk_rfile, self.chk_backup,
                    self.chk_bend_mark_angle, self.chk_bend_pdf, self.chk_mark, self.chk_mark_piece, self.chk_mark_proj,
                    self.chk_dxf_name_mat, self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv, self.chk_dxf_display):
            wdg.toggled.connect(self._on_setting_changed)
        for wdg in (self.sp_radius, self.sp_k, self.sp_n):
            wdg.setFixedWidth(110)
            wdg.valueChanged.connect(self._on_setting_changed)
        self.sp_mark_h.valueChanged.connect(self._on_setting_changed)
        self.ed_mark_proj.textChanged.connect(self._on_setting_changed)
        self.ed_mark_custom.textChanged.connect(self._on_setting_changed)

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(inner)
        inner.setStyleSheet(f"background: {C['panel']};")
        return sa

    def _build_log_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        lay.addWidget(self.log_view)
        return w

    # ------------------------------------------------------------- footer
    def _build_footer(self) -> QWidget:
        w = QFrame()
        w.setStyleSheet(f"QFrame#Footer {{ background: #ffffff; border-top: 1px solid {C['border']}; }}")
        w.setObjectName("Footer")
        fl_root = QVBoxLayout(w)
        fl_root.setContentsMargins(20, 9, 20, 10)
        fl_root.setSpacing(7)

        # Üst satır: Çıktı klasörü hedefi
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("<b>Klasör</b>"))
        self.rb_sep = QRadioButton("Ayrı klasöre kaydet")
        self.rb_over = QRadioButton("Kaynak dosyaların üzerine yaz")
        grp = QButtonGroup(self)
        grp.addButton(self.rb_sep)
        grp.addButton(self.rb_over)
        row1.addWidget(self.rb_sep)
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Otomatik: <kaynak>\\Lyta_DXF")
        self.out_edit.setClearButtonEnabled(True)
        self.out_edit.setMinimumWidth(280)
        row1.addWidget(self.out_edit, 1)
        self.btn_out = QPushButton("Gözat…")
        self.btn_out.setCursor(Qt.PointingHandCursor)
        self.btn_out.clicked.connect(self.browse_output)
        self.btn_out_open = QPushButton("Aç")
        self.btn_out_open.setCursor(Qt.PointingHandCursor)
        self.btn_out_open.clicked.connect(lambda: self._open_dir(self._output_dir() or ""))
        row1.addWidget(self.btn_out)
        row1.addWidget(self.btn_out_open)
        row1.addWidget(self.rb_over)
        fl_root.addLayout(row1)

        # Alt satır: Doğrudan çıktı formatı seçimi (DXF / NC1 / DXF+NC1) + Dönüştür
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(QLabel("<b>Çıktı türü</b>"))
        self.btn_fmt_dxf = QPushButton("Sadece DXF")
        self.btn_fmt_nc1 = QPushButton("Sadece NC1")
        self.btn_fmt_both = QPushButton("DXF + NC1")
        self.fmt_btn_grp = QButtonGroup(self)
        self.fmt_btn_grp.setExclusive(True)
        for btn, fm in ((self.btn_fmt_dxf, "DXF"), (self.btn_fmt_nc1, "NC1"), (self.btn_fmt_both, "BOTH")):
            btn.setObjectName("SegBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, f=fm: self._set_output_format(f))
            self.fmt_btn_grp.addButton(btn)
            row2.addWidget(btn)

        self.lbl_out_hint = QLabel("")
        self.lbl_out_hint.setStyleSheet(f"color: {C['muted']}; font-size: 8.5pt; padding-left: 6px;")
        row2.addWidget(self.lbl_out_hint, 1)

        self.progress = QProgressBar()
        self.progress.setFixedWidth(150)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        row2.addWidget(self.progress)
        self.btn_convert = QPushButton("Dönüştür")
        self.btn_convert.setObjectName("Primary")
        self.btn_convert.setCursor(Qt.PointingHandCursor)
        self.btn_convert.clicked.connect(self.convert)
        row2.addWidget(self.btn_convert)
        fl_root.addLayout(row2)

        self.rb_sep.toggled.connect(self._update_output_controls)
        self.rb_sep.toggled.connect(self._on_setting_changed)
        self.out_edit.editingFinished.connect(self._on_setting_changed)
        self.out_edit.textChanged.connect(self._on_out_text_changed)
        return w

    # ------------------------------------------------------------- settings sync
    def _apply_settings_to_ui(self):
        s = self.s

        def set_combo(cb: QComboBox, val):
            i = cb.findData(val)
            cb.setCurrentIndex(max(0, i))

        set_combo(self.cb_material, s.material_mode)
        set_combo(self.cb_method, s.bend_method)
        set_combo(self.cb_bendline, s.bend_line)
        set_combo(self.cb_sec_dim, s.section_dim_mode)
        self.chk_fl.setChecked(s.convert_fl)
        self.chk_unfold.setChecked(s.unfold_l)
        self.chk_apply_bd.setChecked(s.apply_bend_deduction)
        self.chk_bend_section_only.setChecked(s.bend_section_only)
        self.chk_rfile.setChecked(s.radius_from_file)
        self.chk_backup.setChecked(s.backup)
        self.sp_radius.setValue(s.inner_radius)
        self.sp_k.setValue(s.k_factor)
        self.sp_n.setValue(s.t_factor)
        self.rb_sep.setChecked(s.separate_output)
        self.rb_over.setChecked(not s.separate_output)
        self.out_edit.setText(s.output_dir)
        self.chk_mark.setChecked(s.mark_enabled)
        self.chk_mark_piece.setChecked(s.mark_include_piece)
        self.chk_mark_proj.setChecked(s.mark_include_project)
        self.ed_mark_proj.setText(s.mark_project_name)
        self.ed_mark_custom.setText(s.mark_custom_text)
        self.sp_mark_h.setValue(s.mark_height)
        self._apply_format_buttons(s.output_format)
        set_combo(self.cb_dxf_layer, s.dxf_mark_layer)
        set_combo(self.cb_dxf_text, s.dxf_text_mode)
        set_combo(self.cb_dxf_name, s.dxf_name_mode)
        self.chk_dxf_name_mat.setChecked(s.dxf_name_include_material)
        self.chk_dxf_group_thk.setChecked(s.dxf_group_by_thickness)
        self.chk_dxf_overview.setChecked(s.dxf_export_overview)
        self.chk_bend_mark_angle.setChecked(s.bend_mark_angle)
        self.chk_bend_pdf.setChecked(s.export_bend_pdf)
        self.chk_dxf_csv.setChecked(s.dxf_export_csv)
        self.chk_dxf_display.setChecked(s.dxf_include_display)

    def _apply_format_buttons(self, fmt: str):
        f = fmt if fmt in ("DXF", "NC1", "BOTH") else "DXF"
        self.btn_fmt_dxf.setChecked(f == "DXF")
        self.btn_fmt_nc1.setChecked(f == "NC1")
        self.btn_fmt_both.setChecked(f == "BOTH")

    def _current_fmt(self) -> str:
        if self.btn_fmt_nc1.isChecked():
            return "NC1"
        if self.btn_fmt_both.isChecked():
            return "BOTH"
        return "DXF"

    def _read_settings_from_ui(self):
        s = self.s
        s.material_mode = self.cb_material.currentData()
        s.bend_method = self.cb_method.currentData()
        s.bend_line = self.cb_bendline.currentData()
        s.section_dim_mode = self.cb_sec_dim.currentData()
        s.convert_fl = self.chk_fl.isChecked()
        s.unfold_l = self.chk_unfold.isChecked()
        s.apply_bend_deduction = self.chk_apply_bd.isChecked()
        s.bend_section_only = self.chk_bend_section_only.isChecked()
        s.radius_from_file = self.chk_rfile.isChecked()
        s.backup = self.chk_backup.isChecked()
        s.inner_radius = self.sp_radius.value()
        s.k_factor = self.sp_k.value()
        s.t_factor = self.sp_n.value()
        s.separate_output = self.rb_sep.isChecked()
        s.output_dir = self.out_edit.text().strip()
        s.bend_mark_angle = self.chk_bend_mark_angle.isChecked()
        s.export_bend_pdf = self.chk_bend_pdf.isChecked()
        s.mark_enabled = self.chk_mark.isChecked()
        s.mark_include_piece = self.chk_mark_piece.isChecked()
        s.mark_include_project = self.chk_mark_proj.isChecked()
        s.mark_project_name = self.ed_mark_proj.text().strip()
        s.mark_custom_text = self.ed_mark_custom.text().strip()
        s.mark_height = self.sp_mark_h.value()
        s.output_format = self._current_fmt()
        s.dxf_mark_layer = self.cb_dxf_layer.currentData()
        s.dxf_text_mode = self.cb_dxf_text.currentData()
        s.dxf_name_mode = self.cb_dxf_name.currentData()
        s.dxf_name_include_material = self.chk_dxf_name_mat.isChecked()
        s.dxf_group_by_thickness = self.chk_dxf_group_thk.isChecked()
        s.dxf_export_overview = self.chk_dxf_overview.isChecked()
        s.dxf_export_csv = self.chk_dxf_csv.isChecked()
        s.dxf_include_display = self.chk_dxf_display.isChecked()

    def _on_setting_changed(self, *_):
        if self._loading:
            return
        self._read_settings_from_ui()
        self._update_bend_controls()
        self._update_mark_controls()
        self._update_output_controls()
        self._reanalyze_timer.start()

    def _reset_settings(self):
        src = self.s.last_source_dir
        ovs = dict(self.s.overrides)
        self.s = core.Settings(last_source_dir=src, overrides=ovs)
        self._loading = True
        self._apply_settings_to_ui()
        self._loading = False
        self.s.save()
        self._on_setting_changed()

    def _clear_all_overrides(self):
        if not self.s.overrides:
            show_info(self, "Parça ayarları", "Kayıtlı parça ayarı bulunmuyor.")
            return
        if not ask_confirm(
            self, "Parça ayarlarını sil",
            f"Tüm kayıtlı parça ayarları ({len(self.s.overrides)} parça) silinsin mi?",
            yes_text="Evet, sil",
        ):
            return
        self.s.overrides.clear()
        self.s.save()
        self.analyze(keep_selection=True)

    def _update_bend_controls(self):
        on = self.chk_unfold.isChecked()
        sec_only = self.chk_bend_section_only.isChecked()
        bd_on = on and (not sec_only) and self.chk_apply_bd.isChecked()
        method = self.cb_method.currentData()
        uses_r = method in ("DIN6935", "KFACTOR")

        self.chk_apply_bd.setEnabled(not sec_only)
        self.cb_method.setEnabled(bd_on)
        self.lbl_method.setEnabled(bd_on)
        self.cb_bendline.setEnabled(True)
        self.chk_bend_mark_angle.setEnabled(self.cb_bendline.currentData() != "NONE")
        self.bend_form.setRowVisible(self.radius_row_widget, uses_r)
        self.chk_rfile.setEnabled(bd_on and uses_r)
        self.sp_radius.setEnabled(bd_on and uses_r and not self.chk_rfile.isChecked())
        self.lbl_radius.setEnabled(bd_on and uses_r)

        self.bend_form.setRowVisible(self.sp_k, method == "KFACTOR")
        self.sp_k.setEnabled(bd_on and method == "KFACTOR")
        self.lbl_k.setEnabled(bd_on and method == "KFACTOR")

        self.bend_form.setRowVisible(self.sp_n, method == "TFACTOR")
        self.sp_n.setEnabled(bd_on and method == "TFACTOR")
        self.lbl_n.setEnabled(bd_on and method == "TFACTOR")

        if sec_only:
            self.lbl_bd_example.setText(
                "<b>Sadece 3 görünüş + kesit modu açık:</b> Bükümlü parçalarda düz açınım (CUT) üretilmez. "
                "Hem kendi DXF dosyasında hem de <b>tum_kesimler.dxf</b> içinde 1:1 ölçekli Üst Görünüş, "
                "Ön Görünüş, Kesit A-A ve kesit işaretleri çizilir; bükümcü açınım payını kendisi belirler."
            )
        elif not self.chk_apply_bd.isChecked():
            self.lbl_bd_example.setText(
                "<b>Büküm uzama düşümü devre dışı (BD = 0 mm)</b> — Tüm bükümlü plakalarda (L ve Tekla KA) "
                "açınım küçültülmez; kesim boyu dış kol ölçülerinin tam toplamı olarak çıkar "
                "(Örn. 40 + 287 + 40 → <b>367 mm</b>)."
            )
        else:
            t = 8.0
            bd, label = core.bend_deduction(t, 1.5 * t, self.s)
            self.lbl_bd_example.setText(
                f"Örnek (8 mm sac, 110 + 60 L): Büküm düşümü <b>{bd:.1f} mm</b> → Açınım <b>{170 - bd:.1f} mm</b>"
                f"<br><span style='font-size:8pt'>{label}</span>"
            )

    def _update_mark_controls(self):
        on = self.chk_mark.isChecked()
        for wdg in (self.chk_mark_piece, self.chk_mark_proj, self.ed_mark_custom, self.sp_mark_h):
            wdg.setEnabled(on)
        self.ed_mark_proj.setEnabled(on and self.chk_mark_proj.isChecked())

        folder = self.src_edit.text().strip() if hasattr(self, "src_edit") else ""
        auto_proj = core.detect_project_name(folder)
        if auto_proj:
            self.ed_mark_proj.setPlaceholderText(f"Otomatik: {auto_proj}")
        else:
            self.ed_mark_proj.setPlaceholderText("Boş bırakılırsa klasörden otomatik alınır")

        if not on:
            self.lbl_mark_example.setText("Lazer yazısı kapalı (sadece parçaya özel ayar varsa eklenir).")
        else:
            use_tr = self._current_fmt() in ("DXF", "BOTH")
            sample = core.build_mark_text(
                "PLK\\1", folder or "PROJE_ADI", self.s, core.PartOverride(), preserve_turkish=use_tr
            )
            self.lbl_mark_example.setText(
                f"Örnek yazı: <b>{sample}</b>" if sample else "En az bir yazı içeriği seçin veya özel yazı girin."
            )

    def _set_output_format(self, fmt: str):
        self._apply_format_buttons(fmt)
        self._on_setting_changed()

    def _set_section_dim_mode(self, mode: str):
        i = self.cb_sec_dim.findData(mode)
        if i >= 0:
            self.cb_sec_dim.setCurrentIndex(i)

    def _on_out_text_changed(self, txt: str):
        if self._loading:
            return
        if not txt.strip():
            self._on_setting_changed()

    def _update_convert_btn_text(self):
        c = self._counts()
        n = c[core.KIND_PLATE] + c[core.KIND_BENT]
        fmt = self._current_fmt()
        pref = "DXF" if fmt == "DXF" else ("NC1" if fmt == "NC1" else "DXF + NC1")
        self.btn_convert.setText(f"{pref} Dönüştür  ({n})" if n else f"{pref} Dönüştür")
        self.btn_convert.setEnabled(n > 0)

    def _update_output_controls(self):
        fmt = self._current_fmt()
        is_dxf_only = fmt == "DXF"
        has_dxf = fmt in ("DXF", "BOTH")
        has_nc1 = fmt in ("NC1", "BOTH")

        if is_dxf_only:
            self.rb_over.setEnabled(False)
            if self.rb_over.isChecked():
                self.rb_sep.blockSignals(True)
                self.rb_over.blockSignals(True)
                self.rb_sep.setChecked(True)
                self.rb_sep.blockSignals(False)
                self.rb_over.blockSignals(False)
        else:
            self.rb_over.setEnabled(True)

        sep = self.rb_sep.isChecked()
        for wdg in (self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name,
                    self.lbl_dxf_layer, self.lbl_dxf_text, self.lbl_dxf_name,
                    self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv):
            wdg.setEnabled(has_dxf)
        self.chk_dxf_name_mat.setEnabled(has_dxf and self.cb_dxf_name.currentData() != "SIMPLE")
        self.chk_dxf_display.setEnabled(has_dxf)

        if hasattr(self, "lbl_dxf_name_example"):
            if self.cb_dxf_name.currentData() == "SIMPLE":
                ex_name = "PLK_1.dxf"
            elif self.chk_dxf_name_mat.isChecked():
                ex_name = "PLK_1_MS_8mm_x2.dxf"
            else:
                ex_name = "PLK_1_8mm_x2.dxf"
            if self.chk_dxf_group_thk.isChecked():
                self.lbl_dxf_name_example.setText(
                    f"Örnek DXF yolu: <b>8mm\\{ex_name}</b>  ·  Bükümlüler: <b>Bukumlu\\</b>"
                )
            else:
                self.lbl_dxf_name_example.setText(f"Örnek DXF yolu: <b>{ex_name}</b>")
            self.lbl_dxf_name_example.setEnabled(has_dxf)

        sub_dir = "Lyta_DXF" if fmt == "DXF" else ("Lyta_Cikti" if fmt == "BOTH" else "Lyta_NC1")
        self.out_edit.setPlaceholderText(f"Otomatik: <kaynak>\\{sub_dir}")
        self.out_edit.setEnabled(sep)
        self.btn_out.setEnabled(sep)
        self.btn_out_open.setEnabled(sep)
        self.chk_backup.setEnabled((not sep) and has_nc1)
        if hasattr(self, "lbl_out_hint"):
            thk_tag = " · kalınlığa göre alt klasör" if (has_dxf and self.chk_dxf_group_thk.isChecked()) else ""
            if fmt == "DXF":
                self.lbl_out_hint.setText(f"Yalnızca .dxf üretilir{thk_tag}")
            elif fmt == "NC1":
                self.lbl_out_hint.setText("Yalnızca .nc1 üretilir")
            else:
                self.lbl_out_hint.setText(
                    f"DXF\\ ve NC1\\ alt klasörlerine ayrı yazılır{thk_tag}" if sep else f"NC1 üzerine, DXF \\Lyta_DXF içine yazılır{thk_tag}"
                )
        if hasattr(self, "btn_convert"):
            self._update_convert_btn_text()

    def _output_dir(self) -> str | None:
        fmt = self._current_fmt()
        if fmt != "DXF" and not self.rb_sep.isChecked():
            return None
        txt = self.out_edit.text().strip()
        if txt:
            return txt
        src = self.src_edit.text().strip()
        if not src:
            return None
        sub_dir = "Lyta_DXF" if fmt == "DXF" else ("Lyta_Cikti" if fmt == "BOTH" else "Lyta_NC1")
        return os.path.join(src, sub_dir)

    # ------------------------------------------------------------- actions
    def browse_source(self):
        start = self.src_edit.text().strip()
        if not os.path.isdir(start):
            start = next((d for d in DEFAULT_DIRS if os.path.isdir(d)), os.path.expanduser("~"))
        d = QFileDialog.getExistingDirectory(self, "Kaynak NC1 klasörünü seçin", start)
        if d:
            self.src_edit.setText(os.path.normpath(d))
            self.analyze()

    def browse_output(self):
        start = self._output_dir() or self.src_edit.text().strip()
        d = QFileDialog.getExistingDirectory(self, "Çıktı klasörünü seçin", start)
        if d:
            self.out_edit.setText(os.path.normpath(d))
            self._on_setting_changed()

    def _open_dir(self, path: str):
        if path and os.path.isdir(path):
            os.startfile(path)
        else:
            show_info(self, "Klasör bulunamadı", f"Klasör henüz mevcut değil:\n{path}")

    def analyze(self, keep_selection: bool = False):
        folder = self.src_edit.text().strip()
        sel_paths = [r.path for r in self._selected_results()] if keep_selection else []
        self.results = []
        if not keep_selection:
            self.written = {}
        if not os.path.isdir(folder):
            self._fill_table()
            if folder:
                self.log(f"Geçersiz klasör: {folder}")
            return
        self.s.last_source_dir = folder
        files = core.list_nc1(folder)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for p in files:
                try:
                    self.results.append(core.analyze_file(p, self.s))
                except Exception as ex:
                    self.results.append(core.PartResult(os.path.basename(p), p, core.KIND_ERROR, note=str(ex)))
        finally:
            QApplication.restoreOverrideCursor()
        self._fill_table(keep_paths=sel_paths)
        self._update_mark_controls()
        counts = self._counts()
        warn_cnt = sum(1 for r in self.results if r.warnings)
        self.log(
            f"Analiz: {folder}  ·  {len(files)} dosya  ·  {counts[core.KIND_PLATE]} düz sac  ·  "
            f"{counts[core.KIND_BENT]} bükümlü  ·  {warn_cnt} uyarı  ·  "
            f"{counts[core.KIND_MANUAL]} kontrol gerekli  ·  {counts[core.KIND_SKIP]} atlanacak"
        )

    def _counts(self) -> dict:
        d = {k: 0 for k in KIND_META}
        for r in self.results:
            d[r.kind] += 1
        return d

    def convert(self):
        todo = [r for r in self.results if r.kind in (core.KIND_PLATE, core.KIND_BENT)]
        if not todo:
            show_info(self, "Dönüştürme", "Dönüştürülecek parça bulunamadı.")
            return
        out_dir = self._output_dir()
        self._read_settings_from_ui()
        fmt = self.s.output_format if self.s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
        if out_dir is None and fmt in ("NC1", "BOTH"):
            changed = sum(1 for r in todo if r.needs_write)
            if not ask_confirm(
                self, "Kaynak dosyaların üzerine yaz",
                f"{changed} kaynak NC1 dosyasının üzerine yazılacak"
                f"{' (.bak yedeği alınarak)' if self.s.backup else ' (yedeksiz)'}.\nDevam edilsin mi?",
                yes_text="Üzerine yaz",
            ):
                return
        elif out_dir is not None and fmt in ("NC1", "BOTH") and os.path.abspath(out_dir) == os.path.abspath(self.src_edit.text().strip()):
            show_warn(self, "Geçersiz çıktı klasörü", "Çıktı klasörü kaynak klasörle aynı olamaz.")
            return

        self.s.save()
        self.btn_convert.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setMaximum(len(todo))
        ok = err = 0
        used_dxf_names: set[str] = set()
        csv_rows: list[dict] = []
        fmt_names = {
            "DXF": f"DXF (R2000 · Kesim: CUT · Markalama: {self.s.dxf_mark_layer})",
            "BOTH": f"NC1 + DXF (Kesim: CUT · Markalama: {self.s.dxf_mark_layer})",
            "NC1": "NC1 (DSTV)",
        }
        self.log(f"Dönüştürme başladı [{fmt}] → {out_dir or 'kaynak klasörü'}")
        for i, r in enumerate(todo, 1):
            try:
                targets = core.write_outputs(r, self.s, out_dir, used_dxf_names=used_dxf_names)
                self.written[r.path] = targets
                for tp in targets:
                    if tp.lower().endswith(".dxf"):
                        bends_list = (r.bend_info or {}).get("bends") or []
                        bends_csv = "; ".join(
                            core.format_bend_label(b.angle, style="dxf", radius=b.radius)
                            for b in bends_list
                        )
                        csv_dosya = (
                            os.path.join(core.dxf_category_folder(r), os.path.basename(tp))
                            if self.s.dxf_group_by_thickness
                            else os.path.basename(tp)
                        )
                        csv_rows.append({
                            "Poz": r.piece or os.path.splitext(r.filename)[0],
                            "Malzeme": r.material_new or r.material_old,
                            "Kalinlik": core.fmt_thk(r.thickness) if r.thickness else "",
                            "Adet": r.qty or "1",
                            "Bukumler": bends_csv,
                            "Dosya": csv_dosya,
                        })
                ok += 1
                out_names = ", ".join(os.path.basename(tp) for tp in targets)
                self.log(f"  ✓ {r.filename} → {out_names}  ·  {r.note}")
            except Exception as ex:
                err += 1
                self.written[r.path] = "HATA"
                self.log(f"  ✗ {r.filename}  ·  {ex}")
            self.progress.setValue(i)
            QApplication.processEvents()

        csv_path: str | None = None
        overview_path: str | None = None
        src_dir = self.src_edit.text().strip()
        dxf_root_dir = (
            (os.path.join(out_dir, "DXF") if out_dir else os.path.join(src_dir, "Lyta_DXF"))
            if fmt == "BOTH"
            else (out_dir or os.path.join(src_dir, "Lyta_DXF"))
        )
        proj = self.s.mark_project_name.strip() or core.detect_project_name(src_dir)

        if fmt in ("DXF", "BOTH") and self.s.dxf_export_overview and todo:
            try:
                overview_path = core.export_overview_dxf(
                    todo,
                    self.s,
                    os.path.join(dxf_root_dir, "tum_kesimler.dxf"),
                    project_name=proj,
                )
                self.log(f"  ✓ Tüm kesimler özet DXF yazıldı: {overview_path}")
            except Exception as ex:
                self.log(f"  ✗ tum_kesimler.dxf yazılamadı: {ex}")

        if fmt in ("DXF", "BOTH") and self.s.dxf_export_csv and csv_rows:
            try:
                csv_path = core.write_part_list_csv(csv_rows, dxf_root_dir)
                self.log(f"  ✓ Parça listesi yazıldı: {csv_path}")
            except Exception as ex:
                self.log(f"  ✗ parca_listesi.csv yazılamadı: {ex}")

        pdf_path: str | None = None
        pdf_pages = 0
        bent_todo = [r for r in todo if r.kind == core.KIND_BENT and r.bend_info]
        if self.s.export_bend_pdf and bent_todo:
            try:
                pdf_dir = out_dir or (os.path.join(src_dir, "Lyta_DXF") if fmt == "BOTH" else src_dir)
                pdf_path = pronest_pdf.export_bend_pdf(
                    bent_todo,
                    os.path.join(pdf_dir, "abkant_bukum_foyu.pdf"),
                    project_name=proj,
                    dim_mode=self.s.section_dim_mode,
                )
                pdf_pages = len(bent_todo)
                self.log(f"  ✓ Abkant büküm föyü PDF yazıldı ({pdf_pages} sayfa): {pdf_path}")
            except Exception as ex:
                self.log(f"  ✗ abkant_bukum_foyu.pdf yazılamadı: {ex}")

        self.progress.setVisible(False)
        self.btn_convert.setEnabled(True)
        self._fill_table(keep_selection=True)

        counts = self._counts()
        self.log(f"Tamamlandı: {ok} parça yazıldı, {err} hata.")
        open_folder = out_dir or src_dir
        out_notes: list[str] = []
        if out_dir and fmt == "BOTH":
            out_notes.append("DXF\\ ve NC1\\")
        if fmt in ("DXF", "BOTH") and self.s.dxf_group_by_thickness:
            out_notes.append("kalınlık ve Bukumlu\\ alt klasörlerinde")
        shown_out = f"{out_dir}  ({', '.join(out_notes)})" if (out_dir and out_notes) else out_dir
        dlg = ConvertSummaryDialog(
            self,
            ok=ok,
            err=err,
            plate_cnt=counts[core.KIND_PLATE],
            bent_cnt=counts[core.KIND_BENT],
            manual_cnt=counts[core.KIND_MANUAL],
            skip_cnt=counts[core.KIND_SKIP],
            out_dir=shown_out,
            backup=self.s.backup and fmt in ("NC1", "BOTH"),
            fmt_label=fmt_names[fmt],
            csv_path=csv_path,
            pdf_path=pdf_path,
            pdf_pages=pdf_pages,
            overview_path=overview_path,
        )
        dlg.exec()
        if dlg.open_requested and open_folder:
            self._open_dir(open_folder)

    # ------------------------------------------------------------- table fill
    def _fill_table(self, keep_selection: bool = False, keep_paths: list[str] | None = None):
        if keep_paths is None:
            keep_paths = [r.path for r in self._selected_results()] if keep_selection else []
        keep_set = set(keep_paths)

        self.table.blockSignals(True)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.results))
        bold = QFont("Segoe UI", 9)
        bold.setBold(True)
        for row, r in enumerate(self.results):
            kind_txt, color = KIND_META[r.kind]
            status = self.written.get(r.path)
            if status == "HATA":
                st_txt, st_col, st_tip = "✗", C["error"], "Yazma hatası"
            elif status:
                st_txt, st_col, st_tip = "✓", C["ok"], "Yazıldı"
            elif r.warnings:
                st_txt, st_col, st_tip = "⚠", C["warn"], r.warnings[0]
            elif not r.override.is_default():
                st_txt, st_col, st_tip = "✎", C["accent"], "Parçaya özel ayar"
            else:
                st_txt, st_col, st_tip = "●", color, "Hazır"

            it0 = QTableWidgetItem(st_txt)
            it0.setForeground(QColor(st_col))
            it0.setTextAlignment(Qt.AlignCenter)
            it0.setData(Qt.UserRole, row)
            it0.setToolTip(st_tip)
            qty_num = core.parse_qty_int(r.qty, default=0)
            qty_item = NumItem(r.qty, float(qty_num))
            qty_item.setTextAlignment(Qt.AlignCenter)
            if r.override.qty is not None:
                qty_item.setFont(bold)
                if qty_num <= 0:
                    qty_item.setForeground(QColor(C["manual"]))
                    qty_item.setToolTip(f"Orijinal adet: {r.qty_orig or '1'} — 0 olduğu için çıktı alınmaz (çift tıklayıp değiştirin)")
                else:
                    qty_item.setForeground(QColor(C["accent"]))
                    qty_item.setToolTip(f"Düzenlenmiş adet (orijinal: {r.qty_orig or '1'}) — çift tıklayıp değiştirin")
            else:
                qty_item.setToolTip("Adeti düzenlemek için çift tıklayın (0 yapılırsa çıktı alınmaz)")

            cells = [
                it0,
                QTableWidgetItem(r.filename),
                QTableWidgetItem(r.piece),
                QTableWidgetItem(kind_txt),
                NumItem(core.fmt_thk(r.thickness) if r.thickness else "", r.thickness),
                NumItem(r.size_text, r.length * r.width),
                QTableWidgetItem(
                    f"{r.material_new}  ({r.material_old})" if r.material_new and r.material_new != r.material_old
                    else r.material_old
                ),
                qty_item,
                QTableWidgetItem(r.note),
            ]
            cells[3].setForeground(QColor(color))
            cells[3].setFont(bold)
            cells[8].setToolTip(r.note)
            if r.warnings:
                cells[8].setForeground(QColor(C["warn"]))
            if r.kind == core.KIND_SKIP:
                for idx_c, c in enumerate(cells[1:], 1):
                    if idx_c == 3:
                        c.setForeground(QColor(color))
                    elif idx_c == QTY_COL and r.override.qty is not None:
                        c.setForeground(QColor(C["manual"]))
                    else:
                        c.setForeground(QColor(C["skip"]))
            for col, it in enumerate(cells):
                if col == QTY_COL:
                    it.setFlags(it.flags() | Qt.ItemIsEditable)
                else:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row, col, it)
        self.table.setSortingEnabled(True)

        c = self._counts()
        warn_cnt = sum(1 for r in self.results if r.warnings)
        self.chip_total.set(len(self.results))
        self.chip_plate.set(c[core.KIND_PLATE])
        self.chip_bent.set(c[core.KIND_BENT])
        self.chip_warn.set(warn_cnt)
        self.chip_manual.set(c[core.KIND_MANUAL] + c[core.KIND_ERROR])
        self.chip_skip.set(c[core.KIND_SKIP])
        self._update_convert_btn_text()
        self._apply_filter()

        sel_model = self.table.selectionModel()
        sel_model.clearSelection()
        restored = 0
        if keep_set:
            for row in range(self.table.rowCount()):
                idx_item = self.table.item(row, 0)
                if idx_item and self.results[idx_item.data(Qt.UserRole)].path in keep_set:
                    sel_model.select(
                        self.table.model().index(row, 0),
                        QItemSelectionModel.Select | QItemSelectionModel.Rows,
                    )
                    restored += 1
        if not restored and self.table.rowCount():
            for row in range(self.table.rowCount()):
                if not self.table.isRowHidden(row):
                    self.table.selectRow(row)
                    break
        self.table.blockSignals(False)
        self._show_preview(self._selected_results())

    def _set_filter(self, kind):
        self.filter_kind = kind
        if hasattr(self, "filter_buttons") and kind in self.filter_buttons:
            self.filter_buttons[kind].setChecked(True)
        if hasattr(self, "_chips_by_filter"):
            for k, ch in self._chips_by_filter.items():
                ch.set_active(k == kind)
        self._apply_filter()

    def _apply_filter(self):
        q = self.search.text().strip().lower()
        for row in range(self.table.rowCount()):
            r = self.results[self.table.item(row, 0).data(Qt.UserRole)]
            if self.filter_kind == "WARN":
                kind_ok = bool(r.warnings)
            elif self.filter_kind is None:
                kind_ok = True
            elif self.filter_kind == core.KIND_MANUAL:
                kind_ok = r.kind in (core.KIND_MANUAL, core.KIND_ERROR)
            else:
                kind_ok = r.kind == self.filter_kind
            text_ok = not q or q in r.filename.lower() or q in r.piece.lower() or q in r.profile.lower()
            self.table.setRowHidden(row, not (kind_ok and text_ok))

    def _selected_results(self) -> list[core.PartResult]:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        out = []
        for idx in rows:
            it = self.table.item(idx.row(), 0)
            if it:
                out.append(self.results[it.data(Qt.UserRole)])
        return out

    def _selected_result(self) -> core.PartResult | None:
        sel = self._selected_results()
        return sel[0] if sel else None

    def _on_select(self):
        self._show_preview(self._selected_results())

    def _show_preview(self, sel: list[core.PartResult]):
        if not sel:
            self.preview.set_part(None)
            self.pv_title.setText("—")
            self.sec_dim_bar.setVisible(False)
            self.pv_warn_badge.setVisible(False)
            self.pv_kind.setText("")
            self.pv_details.setText("")
            self._populate_override_card([])
            return

        r = sel[0]
        dim_mode = self.s.section_dim_mode
        vec_pv = self.s.output_format in ("DXF", "BOTH") and self.s.dxf_text_mode == "VECTOR"
        self.sec_dim_bar.setVisible(r.kind == core.KIND_BENT and bool(r.bend_info))
        self.btn_sec_outer.setChecked(dim_mode != "INNER")
        self.btn_sec_inner.setChecked(dim_mode == "INNER")
        self.preview.set_part(r, vector_preview=vec_pv, dim_mode=dim_mode)
        kind_txt, color = KIND_META[r.kind]
        title = r.piece or r.filename
        if len(sel) > 1:
            title = f"{title}  (+{len(sel) - 1} parça)"
        self.pv_title.setText(title)
        self.pv_warn_badge.setVisible(bool(r.warnings))
        self.pv_kind.setText(kind_txt)
        self.pv_kind.setStyleSheet(
            f"color:{color}; border:1px solid {color}; border-radius:10px; padding:2px 10px; font-weight:600;"
        )

        rows: list[tuple[str, str]] = []
        for w_txt in r.warnings:
            rows.append((
                f"<span style='color:{C['warn']}; font-weight:600'>Uyarı</span>",
                f"<span style='color:#92400e; font-weight:600'>{w_txt}</span>",
            ))
        mat_txt = f"{r.material_new} ({r.material_old})" if r.material_new and r.material_new != r.material_old else r.material_old
        if r.override.qty is not None:
            if core.parse_qty_int(r.qty, default=0) <= 0:
                qty_disp = f"<b style='color:{C['manual']}'>0 (Çıktı alınmayacak)</b> <span style='color:{C['muted']}'>(orijinal: {r.qty_orig or '1'})</span>"
            else:
                qty_disp = f"<b style='color:{C['accent']}'>{r.qty}</b> <span style='color:{C['muted']}'>(orijinal: {r.qty_orig or '1'})</span>"
        else:
            qty_disp = f"<b>{r.qty or '1'}</b>"
        rows += [
            ("Dosya / Profil", f"<b>{r.filename}</b>  ·  {r.profile or '—'}"),
            ("Malzeme / Adet", f"{mat_txt or '—'}  ·  {qty_disp}"),
        ]
        if r.bend_info:
            bi = r.bend_info
            sec_d = core.compute_bend_section_data(r, dim_mode=dim_mode)
            if bi.get("source") == "KA":
                bends_list = bi.get("bends") or []
                ka_src_lbl = (
                    f"Düşümsüz tam dış boy · {len(bends_list)} büküm"
                    if bi.get("bd_zero")
                    else f"Tekla hazır açınım · {len(bends_list)} büküm"
                )
                rows.append((
                    "Kesim ölçüsü",
                    f"<b>{r.size_text} mm</b>, t = {core.fmt_thk(bi['t'])} mm  "
                    f"<span style='color:{C['muted']}'>({ka_src_lbl})</span>",
                ))
                bd_src = bi.get("bd_source", "Genel")
                if bi.get("bd_zero"):
                    ka_bd_txt = f"<b style='color:{C['manual']}'>Kapalı (0 mm)</b> — tam dış kol toplamı ({bd_src})"
                else:
                    ka_bd_txt = f"~{bi.get('bd', 0):g} mm (Tekla açınım düşümü, {bd_src})"
                rows.append(("Büküm düşümü", ka_bd_txt))
                for idx, b in enumerate(bends_list, 1):
                    if abs(b.x1 - b.x2) < 0.5:
                        axis_txt = f"x = {core.fmt_mm(b.x1)} mm"
                    elif abs(b.y1 - b.y2) < 0.5:
                        axis_txt = f"y = {core.fmt_mm(b.y1)} mm"
                    else:
                        axis_txt = f"({core.fmt_mm(b.x1)}, {core.fmt_mm(b.y1)}) → ({core.fmt_mm(b.x2)}, {core.fmt_mm(b.y2)})"
                    k_lbl = f"Büküm {idx}" if len(bends_list) > 1 else "Büküm"
                    ic_val = core.format_angle_val(max(0.0, 180.0 - abs(b.angle)))
                    rows.append((
                        k_lbl,
                        f"{axis_txt} · <b>{core.format_bend_label(b.angle, style='ui_long', radius=b.radius)}</b> · Abkant iç açı: <b>{ic_val}°</b>",
                    ))
            else:
                bd_is_zero = abs(float(bi["bd"])) < 1e-6
                bd_txt = (
                    f"<b style='color:{C['manual']}'>Kapalı (0 mm)</b> — tam kol toplamı ({bi['bd_source']})"
                    if bd_is_zero
                    else f"{bi['bd']:g} mm  ({bi['bd_label']}, {bi['bd_source']})"
                )
                rows += [
                    (
                        "Kesim ölçüsü",
                        f"<b>{core.fmt_mm(bi['length'])} × {core.fmt_mm(bi['w'])} mm</b>, t = {core.fmt_thk(bi['t'])} mm  "
                        f"<span style='color:{C['muted']}'>(Kollar: v={core.fmt_mm(bi['leg_v'])}, u={core.fmt_mm(bi['leg_u'])})</span>",
                    ),
                    ("Büküm düşümü", bd_txt),
                    (
                        "Büküm / Delik",
                        f"Alt kenardan {core.fmt_mm(bi['y_bend'])} mm (90° · İç açı: 90°)  ·  "
                        f"{'Delik tarafı ters çevrildi' if bi['flipped'] else 'Delik tarafı normal'}",
                    ),
                ]
            if sec_d:
                p_ch = sec_d["primary_chain"]
                s_ch = sec_d["secondary_chain"]
                ch_txt = " + ".join(core.fmt_mm(v) for v in p_ch["segments"]) + f" mm ({p_ch['label']})"
                if s_ch:
                    ch_txt += "<br>" + " + ".join(core.fmt_mm(v) for v in s_ch["segments"]) + f" mm ({s_ch['label']})"
                rows.append(("Dayama aralıkları", ch_txt))
                mode_s = "İç yüzey" if dim_mode == "INNER" else "Dış yüzey"
                leg_str = " / ".join(core.fmt_mm(sg["length"]) for sg in sec_d["section"]["segments"])
                rows.append(("Kesit kol boyları", f"<b>{leg_str} mm</b> ({mode_s})"))
        elif r.size_text:
            rows.append(("Kesim ölçüsü", f"<b>{r.size_text} mm</b>, t = {core.fmt_thk(r.thickness)} mm"))
        if r.mark_info:
            m_disp = (
                r.mark_info.get("dxf_text") or r.mark_info["text"]
                if self.s.output_format in ("DXF", "BOTH")
                else r.mark_info["text"]
            )
            rows.append(("Lazer yazısı", f"<b>{m_disp}</b> ({r.mark_info['height']} mm)"))
        if r.note and not r.bend_info:
            rows.append(("Durum", r.note))
        st = self.written.get(r.path)
        if st:
            st_txt = "Hata" if st == "HATA" else (", ".join(st) if isinstance(st, list) else str(st))
            rows.append(("Çıktı", st_txt))

        html = "<table cellspacing='0' cellpadding='1'>" + "".join(
            f"<tr><td style='color:{C['muted']}; padding-right:12px; vertical-align:top'>{k}</td><td>{v}</td></tr>"
            for k, v in rows
        ) + "</table>"
        self.pv_details.setText(html)
        self._populate_override_card(sel)

    # ------------------------------------------------------------- part overrides
    def _populate_override_card(self, sel: list[core.PartResult]):
        self._loading_part = True
        try:
            has_sel = bool(sel)
            self.ov_card.setEnabled(has_sel)
            if not has_sel:
                self.ov_title.setText("Bu parçaya özel ayarlar")
                self.ov_include.setChecked(True)
                self.ov_flip.setChecked(False)
                self.ov_flip.setEnabled(False)
                self.ov_qty.setValue(1)
                self.ov_qty.setEnabled(False)
                self.ov_qty_orig_lbl.setText("")
                self.ov_bd_mode.setCurrentIndex(0)
                self.ov_bd_mode.setEnabled(False)
                self.ov_bd_spin.setEnabled(False)
                self.ov_mat.setCurrentIndex(0)
                self.ov_mark_mode.setCurrentIndex(0)
                self.ov_mark_mode.setEnabled(False)
                self.ov_mark_edit.setText("")
                self.ov_mark_edit.setVisible(False)
                self.ov_reset.setEnabled(False)
                return

            if len(sel) == 1:
                self.ov_title.setText("Bu parçaya özel ayarlar")
            else:
                self.ov_title.setText(f"Bu parçaya özel ayarlar ({len(sel)} parça seçili)")

            ovs = [r.override for r in sel]
            all_bent_any = all(r.kind == core.KIND_BENT for r in sel)
            all_l_bent = all(
                r.kind == core.KIND_BENT and (r.bend_info or {}).get("source", "L") == "L"
                for r in sel
            )

            self.ov_include.setChecked(all(o.include for o in ovs))
            self.ov_flip.setEnabled(all_l_bent)
            self.ov_flip.setChecked(all_l_bent and all(o.flip for o in ovs))

            self.ov_qty.setEnabled(all(r.kind != core.KIND_ERROR for r in sel))
            cur_qtys = [core.parse_qty_int(r.qty, default=0) for r in sel]
            self.ov_qty.setValue(max(0, cur_qtys[0]))
            if len(sel) == 1:
                orig_s = sel[0].qty_orig or "1"
                self.ov_qty_orig_lbl.setText(f"Orijinal: {orig_s}")
            else:
                self.ov_qty_orig_lbl.setText(f"{len(sel)} parçaya uygulanır")

            self.ov_bd_mode.setEnabled(all_bent_any)
            manual_idx = self.ov_bd_mode.findData("MANUAL")
            if manual_idx >= 0 and self.ov_bd_mode.model():
                item = self.ov_bd_mode.model().item(manual_idx)
                if item is not None:
                    item.setEnabled(all_l_bent)
            bds = [o.bd_mm for o in ovs]
            if all_bent_any and all(b is not None for b in bds):
                if all(abs(float(b)) < 1e-6 for b in bds):
                    self.ov_bd_mode.setCurrentIndex(max(0, self.ov_bd_mode.findData("ZERO")))
                    self.ov_bd_spin.setEnabled(False)
                    self.ov_bd_spin.setValue(0.0)
                elif all_l_bent:
                    self.ov_bd_mode.setCurrentIndex(max(0, self.ov_bd_mode.findData("MANUAL")))
                    self.ov_bd_spin.setEnabled(True)
                    self.ov_bd_spin.setValue(float(bds[0]))
                else:
                    self.ov_bd_mode.setCurrentIndex(max(0, self.ov_bd_mode.findData("GLOBAL")))
                    self.ov_bd_spin.setEnabled(False)
                    self.ov_bd_spin.setValue(0.0)
            else:
                self.ov_bd_mode.setCurrentIndex(max(0, self.ov_bd_mode.findData("GLOBAL")))
                self.ov_bd_spin.setEnabled(False)
                if sel[0].bend_info and "bd" in sel[0].bend_info:
                    self.ov_bd_spin.setValue(float(sel[0].bend_info["bd"]))
                else:
                    self.ov_bd_spin.setValue(0.0)

            mats = {o.material for o in ovs}
            mat_val = next(iter(mats)) if len(mats) == 1 else None
            idx = self.ov_mat.findData(mat_val)
            self.ov_mat.setCurrentIndex(max(0, idx))

            self.ov_mark_mode.setEnabled(True)
            mks = {o.mark_text for o in ovs}
            if len(mks) == 1:
                mv = next(iter(mks))
                if mv is None:
                    self.ov_mark_mode.setCurrentIndex(0)
                    self.ov_mark_edit.setText("")
                    self.ov_mark_edit.setVisible(False)
                elif mv == "":
                    self.ov_mark_mode.setCurrentIndex(1)
                    self.ov_mark_edit.setText("")
                    self.ov_mark_edit.setVisible(False)
                else:
                    self.ov_mark_mode.setCurrentIndex(2)
                    self.ov_mark_edit.setText(mv)
                    self.ov_mark_edit.setVisible(True)
            else:
                self.ov_mark_mode.setCurrentIndex(0)
                self.ov_mark_edit.setText("")
                self.ov_mark_edit.setVisible(False)

            self.ov_reset.setEnabled(any(not o.is_default() for o in ovs))
        finally:
            self._loading_part = False

    def _on_table_double_clicked(self, index):
        if index.column() != QTY_COL:
            self._open_selected(source=True)

    def _on_table_item_changed(self, item: QTableWidgetItem):
        if item.column() != QTY_COL:
            return
        idx_item = self.table.item(item.row(), 0)
        if not idx_item:
            return
        res_idx = idx_item.data(Qt.UserRole)
        if res_idx is None or not (0 <= res_idx < len(self.results)):
            return
        r = self.results[res_idx]
        new_qty = max(0, core.parse_qty_int(item.text(), default=0))
        orig_qty = core.parse_qty_int(r.qty_orig, default=1)
        cur = r.override
        qty_ov = None if (new_qty == orig_qty and new_qty > 0) else new_qty
        ov = core.PartOverride(
            include=cur.include,
            flip=cur.flip,
            bd_mm=cur.bd_mm,
            material=cur.material,
            mark_text=cur.mark_text,
            qty=qty_ov,
        )
        self.s.set_override(r.path, ov)
        self.s.save()
        QTimer.singleShot(0, lambda: self.analyze(keep_selection=True))

    def _on_part_qty_changed(self, val: int):
        if self._loading_part:
            return
        sel = self._selected_results()
        if not sel:
            return
        new_qty = max(0, int(val))
        for r in sel:
            cur = r.override
            orig_qty = core.parse_qty_int(r.qty_orig, default=1)
            qty_ov = None if (new_qty == orig_qty and new_qty > 0) else new_qty
            ov = core.PartOverride(
                include=cur.include,
                flip=cur.flip,
                bd_mm=cur.bd_mm,
                material=cur.material,
                mark_text=cur.mark_text,
                qty=qty_ov,
            )
            self.s.set_override(r.path, ov)
        self.s.save()
        self.analyze(keep_selection=True)

    def _on_part_bd_mode_changed(self):
        if self._loading_part:
            return
        manual = self.ov_bd_mode.currentData() == "MANUAL"
        self.ov_bd_spin.setEnabled(manual and self.ov_bd_mode.isEnabled())
        self._on_part_override_changed()

    def _on_part_mark_mode_changed(self):
        if self._loading_part:
            return
        mode = self.ov_mark_mode.currentData()
        self.ov_mark_edit.setVisible(mode == "CUSTOM")
        if mode == "CUSTOM":
            if not self.ov_mark_edit.text().strip():
                r0 = self._selected_result()
                if r0 and r0.piece:
                    self.ov_mark_edit.setText(core.sanitize_mark_text(r0.piece))
            self.ov_mark_edit.setFocus()
        self._on_part_override_changed()

    def _on_part_override_changed(self, *_):
        if self._loading_part:
            return
        sel = self._selected_results()
        if not sel:
            return
        inc = self.ov_include.isChecked()
        flip_en = self.ov_flip.isEnabled()
        flip = self.ov_flip.isChecked() if flip_en else False
        bd_en = self.ov_bd_mode.isEnabled()
        bd_mode = self.ov_bd_mode.currentData() if bd_en else "GLOBAL"
        if bd_mode == "ZERO":
            bd_val = 0.0
        elif bd_mode == "MANUAL":
            bd_val = round(self.ov_bd_spin.value(), 2)
        else:
            bd_val = None
        mat = self.ov_mat.currentData()

        mk_mode = self.ov_mark_mode.currentData()
        if mk_mode == "OFF":
            mk_val: str | None = ""
        elif mk_mode == "CUSTOM":
            mk_val = self.ov_mark_edit.text().strip()
            if not mk_val:
                mk_val = None
        else:
            mk_val = None

        for r in sel:
            cur = r.override
            is_bent = r.kind == core.KIND_BENT
            is_l_bent = is_bent and (r.bend_info or {}).get("source", "L") == "L"
            if is_l_bent:
                part_bd = bd_val
            elif is_bent:
                part_bd = 0.0 if bd_mode == "ZERO" else None
            else:
                part_bd = cur.bd_mm
            ov = core.PartOverride(
                include=inc,
                flip=flip if is_l_bent else cur.flip,
                bd_mm=part_bd,
                material=mat,
                mark_text=mk_val,
                qty=cur.qty,
            )
            self.s.set_override(r.path, ov)
        self.s.save()
        self.analyze(keep_selection=True)

    def _reset_selected_overrides(self):
        sel = self._selected_results()
        if not sel:
            return
        for r in sel:
            self.s.set_override(r.path, core.PartOverride())
        self.s.save()
        self.analyze(keep_selection=True)

    # ------------------------------------------------------------- context menu & drag/drop
    def _table_menu(self, pos):
        r = self._selected_result()
        if not r:
            return
        m = QMenu(self)
        a1 = QAction("Kaynak dosyayı aç", self, triggered=lambda: self._open_selected(source=True))
        a2 = QAction(
            "Kaynak klasörde göster",
            self,
            triggered=lambda: subprocess.Popen(["explorer", "/select,", os.path.normpath(r.path)]),
        )
        m.addAction(a1)
        m.addAction(a2)
        out = self.written.get(r.path)
        if out and out != "HATA":
            paths = out if isinstance(out, list) else [out]
            m.addSeparator()
            for op in paths:
                bn = os.path.basename(op)
                if op.lower().endswith(".dxf"):
                    m.addAction(QAction(f"Çıktıyı aç ({bn})", self, triggered=lambda _=False, p=op: os.startfile(p)))
                else:
                    m.addAction(QAction(f"Çıktıyı aç ({bn})", self, triggered=lambda _=False, p=op: subprocess.Popen(["notepad", p])))
            m.addAction(
                QAction(
                    "Çıktı klasöründe göster",
                    self,
                    triggered=lambda _=False, p=paths[0]: subprocess.Popen(["explorer", "/select,", os.path.normpath(p)]),
                )
            )
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _open_selected(self, source: bool = True):
        r = self._selected_result()
        if r and os.path.exists(r.path):
            subprocess.Popen(["notepad", r.path])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            for url in e.mimeData().urls():
                if url.isLocalFile():
                    p = url.toLocalFile()
                    if os.path.isdir(p) or p.lower().endswith(".nc1"):
                        e.acceptProposedAction()
                        return
        e.ignore()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                p = os.path.normpath(url.toLocalFile())
                if os.path.isdir(p):
                    self.src_edit.setText(p)
                    self.analyze()
                    e.acceptProposedAction()
                    return
                if os.path.isfile(p) and p.lower().endswith(".nc1"):
                    self.src_edit.setText(os.path.dirname(p))
                    self.analyze()
                    e.acceptProposedAction()
                    return
        e.ignore()

    # ------------------------------------------------------------- misc
    def log(self, text: str):
        self.log_view.appendPlainText(f"[{datetime.now():%H:%M:%S}] {text}")

    def closeEvent(self, e):
        self._read_settings_from_ui()
        self.s.save()
        super().closeEvent(e)


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UM.Lyta.NestConverter")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_light_palette(app)
    app.setStyleSheet(build_qss())
    app.setWindowIcon(app_icon())
    try:
        w = MainWindow()
    except Exception:
        QMessageBox.critical(None, APP_NAME, traceback.format_exc())
        raise
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
