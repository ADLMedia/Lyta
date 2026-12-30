"""
Lyta UI — Özel bilgi/onay pencereleri ve dönüştürme özet diyaloğu.
"""
from __future__ import annotations

import os
import subprocess

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lyta import APP_NAME
from lyta.i18n import t
from lyta.ui.theme import C, app_icon

_KIND_STYLE = {
    "info": ("i", C["accent"]),
    "ok": ("✓", C["ok"]),
    "warn": ("!", C["warn"]),
    "error": ("✗", C["error"]),
}


def _build_shell(dlg: QDialog, kind: str, title: str) -> tuple[QVBoxLayout, QHBoxLayout]:
    """Bütün pencerelerin ortak iskeleti: solda durum simgesi, sağda başlık ve içerik, altta düğmeler."""
    dlg.setWindowTitle(APP_NAME)
    dlg.setWindowIcon(app_icon())
    dlg.setModal(True)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)

    body = QFrame()
    body.setObjectName("DialogBody")
    bl = QHBoxLayout(body)
    bl.setContentsMargins(22, 20, 24, 20)
    bl.setSpacing(16)
    sym, col = _KIND_STYLE.get(kind, _KIND_STYLE["info"])
    badge = QLabel(sym)
    badge.setFixedSize(32, 32)
    badge.setAlignment(Qt.AlignCenter)
    badge.setStyleSheet(f"background:{col}; color:#ffffff; border-radius:16px; font-weight:700; font-size:12pt;")
    bl.addWidget(badge, 0, Qt.AlignTop)
    content = QVBoxLayout()
    content.setSpacing(8)
    t_lbl = QLabel(title)
    t_lbl.setObjectName("PartTitle")
    t_lbl.setWordWrap(True)
    t_lbl.setMinimumHeight(32)
    content.addWidget(t_lbl)
    bl.addLayout(content, 1)
    root.addWidget(body, 1)

    ftr = QFrame()
    ftr.setObjectName("DialogFooter")
    fl = QHBoxLayout(ftr)
    fl.setContentsMargins(16, 10, 16, 10)
    fl.setSpacing(8)
    root.addWidget(ftr)
    return content, fl


def _button(text: str, slot, primary: bool = False) -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    btn.clicked.connect(slot)
    btn.setAutoDefault(primary)
    if primary:
        btn.setObjectName("Primary")
        btn.setDefault(True)
    return btn


def _text(text: str, muted: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setWordWrap(True)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if muted:
        lbl.setObjectName("Muted")
    return lbl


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
        self.setMinimumWidth(440)
        self.setMaximumWidth(580)
        content, fl = _build_shell(self, kind, title)
        content.addWidget(_text(message))
        content.addStretch(1)
        fl.addStretch(1)
        if no_text:
            fl.addWidget(_button(no_text, self.reject))
        fl.addWidget(_button(yes_text or t("dlg.ok"), self.accept, primary=True))


class ConvertSummaryDialog(QDialog):
    """Dönüştürme tamamlandığında gösterilen özet penceresi."""
    MAX_ERRORS = 8

    def __init__(
        self,
        parent: QWidget | None,
        *,
        ok: int,
        errors: list[str],
        plate_cnt: int,
        bent_cnt: int,
        manual_cnt: int,
        skip_cnt: int,
        out_dir: str | None,
        backup: bool,
        csv_path: str | None = None,
        pdf_path: str | None = None,
        pdf_pages: int = 0,
        overview_path: str | None = None,
        summary_path: str | None = None,
        check_path: str | None = None,
        make_package=None,
    ):
        super().__init__(parent)
        self.open_requested = False
        self.setMinimumWidth(500)
        self.setMaximumWidth(640)
        title = t("dlg.summary_done_err", ok=ok, err=len(errors)) if errors else t("dlg.summary_done", ok=ok)
        content, fl = _build_shell(self, "warn" if errors else "ok", title)

        parts = [t(key, n=n) for key, n in (
            ("dlg.n_plate", plate_cnt), ("dlg.n_bent", bent_cnt), ("dlg.n_manual", manual_cnt), ("dlg.n_skip", skip_cnt),
        ) if n]
        content.addWidget(_text(" · ".join(parts), muted=True))
        if errors:
            shown = errors[:self.MAX_ERRORS]
            if len(errors) > len(shown):
                shown.append(f"… +{len(errors) - len(shown)}")
            err_lbl = _text("\n".join(shown))
            err_lbl.setStyleSheet(f"color:{C['error']};")
            content.addWidget(err_lbl)
        content.addWidget(_text(out_dir or t("dlg.out_source")))
        if not out_dir and backup:
            content.addWidget(_text(t("dlg.out_backup"), muted=True))
        for path, label in (
            (overview_path, t("dlg.out_overview")),
            (check_path, t("check.title")),
            (pdf_path, t("dlg.out_pdf", n=pdf_pages)),
            (csv_path, t("dlg.out_csv")),
            (summary_path, t("sum.title")),
        ):
            if path:
                self._add_link(content, label, path)
        self._links = content
        self._make_package = make_package
        content.addStretch(1)

        if make_package:
            self.btn_package = _button(t("pkg.btn"), self._on_package)
            fl.addWidget(self.btn_package)
        fl.addStretch(1)
        fl.addWidget(_button(t("dlg.open_folder"), self._on_open))
        fl.addWidget(_button(t("dlg.ok"), self.accept, primary=True))

    def _add_link(self, content: QVBoxLayout, label: str, path: str, at: int = -1):
        btn = _button(f"{label}  –  {os.path.basename(path)}", lambda _=False, p=path: self._open_file(p))
        btn.setObjectName("FileLink")
        btn.setToolTip(path)
        content.insertWidget(at, btn)

    def _on_package(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            path, err = self._make_package(), ""
        except Exception as ex:  # disk dolu, dosya açık, yetki yok…
            path, err = "", str(ex)
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            show_warn(self, t("pkg.done"), t("pkg.error", err=err))
            return
        self.btn_package.setEnabled(False)
        self._add_link(self._links, t("pkg.done"), path, self._links.count() - 1)
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])

    def _on_open(self):
        self.open_requested = True
        self.accept()

    @staticmethod
    def _open_file(path: str):
        if os.path.exists(path):
            os.startfile(path)


def show_info(parent: QWidget | None, title: str, message: str, kind: str = "info") -> None:
    LytaDialog(parent, title, message, kind=kind).exec()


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
