"""
Lyta UI — Özel bilgi/onay pencereleri ve dönüştürme özet diyaloğu.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lyta import APP_NAME, APP_SHORT
from lyta.i18n import t
from lyta.ui.theme import C, app_icon
from lyta.ui.widgets import card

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
        yes_text: str | None = None,
        no_text: str | None = None,
    ):
        super().__init__(parent)
        yes_text = yes_text or t("dlg.ok")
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
        paper: str = "A4",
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
        t_lbl = QLabel(t("dlg.summary_err" if has_err else "dlg.summary_title"))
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
            (t("dlg.m_written"), str(ok), C["ok"], t("dlg.m_sub", plate=plate_cnt, bent=bent_cnt)),
            (t("dlg.m_failed"), str(err), C["error"] if err else C["muted"], ""),
            (t("dlg.m_manual"), str(manual_cnt), C["manual"] if manual_cnt else C["muted"], ""),
            (t("dlg.m_skipped"), str(skip_cnt), C["muted"], ""),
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
            fl_lbl = QLabel(f"{t('dlg.format')}: <b>{fmt_label}</b>")
            fl_lbl.setStyleSheet(f"color:{C['text']}; font-size:9pt;")
            ol.addWidget(fl_lbl)
        if out_dir:
            ot = QLabel(t("dlg.out_folder"))
            ot.setStyleSheet(f"color:{C['muted']}; font-size:8.5pt; font-weight:600;")
            ov = QLabel(out_dir)
            ov.setWordWrap(True)
            ov.setTextInteractionFlags(Qt.TextSelectableByMouse)
            ov.setStyleSheet(f"color:{C['text']}; font-size:9pt;")
            ol.addWidget(ot)
            ol.addWidget(ov)
        else:
            ot = QLabel(t("dlg.out_source"))
            ot.setStyleSheet(f"color:{C['text']}; font-size:9.5pt; font-weight:600;")
            ol.addWidget(ot)
            if backup:
                ob = QLabel(t("dlg.out_backup"))
                ob.setStyleSheet(f"color:{C['muted']}; font-size:8.5pt;")
                ol.addWidget(ob)
        if csv_path:
            oc_lbl = QLabel(t("dlg.out_csv", name=os.path.basename(csv_path)))
            oc_lbl.setStyleSheet(f"color:{C['plate']}; font-size:8.5pt; font-weight:600;")
            ol.addWidget(oc_lbl)
        if overview_path:
            ov_lbl = QLabel(t("dlg.out_overview", name=os.path.basename(overview_path)))
            ov_lbl.setStyleSheet(f"color:{C['accent']}; font-size:8.5pt; font-weight:600;")
            ol.addWidget(ov_lbl)
        if pdf_path:
            op_lbl = QLabel(t("dlg.out_pdf", name=os.path.basename(pdf_path), n=pdf_pages, paper=paper))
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
            btn_open = QPushButton(t("dlg.open_folder"))
            btn_open.setCursor(Qt.PointingHandCursor)
            btn_open.clicked.connect(self._on_open)
            fl.addWidget(btn_open)
        if overview_path:
            btn_ov = QPushButton(t("dlg.open_overview"))
            btn_ov.setCursor(Qt.PointingHandCursor)
            btn_ov.clicked.connect(self._on_open_overview)
            fl.addWidget(btn_ov)
        if pdf_path:
            btn_pdf = QPushButton(t("dlg.open_pdf"))
            btn_pdf.setCursor(Qt.PointingHandCursor)
            btn_pdf.clicked.connect(self._on_open_pdf)
            fl.addWidget(btn_pdf)
        fl.addStretch(1)
        btn_ok = QPushButton(t("dlg.ok"))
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
    yes_text: str | None = None,
    no_text: str | None = None,
) -> bool:
    return LytaDialog(parent, title, message, kind="warn", yes_text=yes_text, no_text=no_text or t("dlg.cancel")).exec() == QDialog.Accepted
