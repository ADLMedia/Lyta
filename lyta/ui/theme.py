"""
Lyta UI — Tema renk paleti, QSS stil sayfası, ikon ve kaynak yolu çözücüsü.
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from lyta import core


def resource_path(name: str) -> str:
    """Frozen (.exe) modda _MEIPASS, geliştirme modunda repo kökünü esas alır."""
    if hasattr(sys, "_MEIPASS"):
        base = getattr(sys, "_MEIPASS")
    else:
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, name)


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
#Header QComboBox#LangCombo {{
    background: #22304f; color: #ffffff; border: 1px solid #35476e;
    border-radius: 6px; padding: 4px 22px 4px 10px; font-weight: 600; min-width: 68px;
}}
#Header QComboBox#LangCombo:hover {{ background: #2c3e66; border-color: #4b6599; }}
#Header QLabel#StdBadge {{
    background: #1e2d4a; color: #93c5fd; border: 1px solid #35476e;
    border-radius: 6px; padding: 4px 9px; font-size: 8.5pt; font-weight: 600;
}}
QTabWidget#SubTabs::pane {{ border: none; background: {C['panel']}; }}
QTabWidget#SubTabs QTabBar::tab {{
    background: #f1f5f9; color: {C['muted']}; border: 1px solid {C['border']};
    border-radius: 6px; padding: 5px 10px; margin-right: 4px; margin-top: 6px; margin-bottom: 4px;
    font-size: 8.5pt; font-weight: 500;
}}
QTabWidget#SubTabs QTabBar::tab:selected {{
    background: #e3ebfb; color: {C['accent']}; border-color: {C['accent']}; font-weight: 600;
}}
QTabWidget#SubTabs QTabBar::tab:hover {{ color: {C['text']}; }}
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
    path = os.path.join(tmp, "lyta_check.png")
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

    arrow_path = os.path.join(tmp, "lyta_chevron.png")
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
    for rel in (os.path.join("assets", "app.ico"), "app.ico"):
        ico = resource_path(rel)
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
