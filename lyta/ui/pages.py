"""
Lyta UI — Tekla bağlantısı ve Hakkında / güncelleme sayfaları.
"""
from __future__ import annotations

import webbrowser

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from lyta import APP_NAME, APP_VERSION
from lyta import tekla_install as ti
from lyta.core import updater
from lyta.i18n import t
from lyta.ui.dialogs import show_warn
from lyta.ui.theme import C, app_icon
from lyta.ui.widgets import card, hint


class TeklaPage(QWidget):
    """Adet raporunu ve plaka makrosunu kurulu Tekla sürümlerine kurar / kaldırır."""

    def __init__(self):
        super().__init__()
        self.versions: list[ti.TeklaVersion] = []
        self.checks: list[QCheckBox] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        c1, l1, self.t_report = card("-")
        self.grid = QGridLayout()
        self.grid.setColumnStretch(1, 1)
        self.grid.setVerticalSpacing(8)
        self.grid.setHorizontalSpacing(16)
        l1.addLayout(self.grid)
        self.lbl_none = QLabel()
        self.lbl_none.setWordWrap(True)
        l1.addWidget(self.lbl_none)
        row = QHBoxLayout()
        self.btn_all = QPushButton()
        self.btn_all.setCursor(Qt.PointingHandCursor)
        self.btn_all.clicked.connect(self._install_all)
        row.addWidget(self.btn_all)
        row.addStretch(1)
        l1.addLayout(row)
        self.lbl_use = hint("-")
        l1.addWidget(self.lbl_use)
        lay.addWidget(c1)

        c2, l2, self.t_assoc = card("-")
        self.chk_assoc = QCheckBox()
        self.chk_assoc.clicked.connect(self._toggle_assoc)
        l2.addWidget(self.chk_assoc)
        self.lbl_assoc = hint("-")
        l2.addWidget(self.lbl_assoc)
        lay.addWidget(c2)

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def retranslate(self):
        self.t_report.setText(t("tk.report"))
        self.btn_all.setText(t("tk.all"))
        self.lbl_use.setText(t("tk.use"))
        self.lbl_none.setText(t("tk.none"))
        self.t_assoc.setText(t("tk.assoc_title"))
        self.chk_assoc.setText(t("tk.assoc"))
        self.lbl_assoc.setText(t("tk.assoc_hint"))
        if self.isVisible():
            self.refresh()

    def refresh(self):
        while self.grid.count():
            self.grid.takeAt(0).widget().deleteLater()
        self.versions = ti.find_tekla_versions()
        self.checks = []
        colors = {"ok": C["ok"], "old": C["warn"], "none": C["muted"]}
        for i, v in enumerate(self.versions):
            state = v.state
            chk = QCheckBox(f"Tekla {v.name}")
            chk.setChecked(state != "none")
            chk.setToolTip("\n".join(str(f) for f in v.files if f.suffix != ".bmp"))
            chk.clicked.connect(lambda on, ver=v: self._run([ver.install if on else ver.remove], bind=on))
            lbl = QLabel(t(f"tk.st_{state}"))
            lbl.setStyleSheet(f"color:{colors[state]};")
            self.grid.addWidget(chk, i, 0)
            self.grid.addWidget(lbl, i, 1)
            self.checks.append(chk)
        self.lbl_none.setVisible(not self.versions)
        self.btn_all.setEnabled(bool(self.versions))
        self.chk_assoc.setChecked(ti.registered_command() == ti._open_command())

    def _run(self, actions, bind: bool = False):
        errors = []
        for act in actions + ([ti.register_file_association] if bind else []):
            try:
                act()
            except OSError as ex:
                errors.append(str(ex))
        self.refresh()
        if errors:
            show_warn(self, t("tk.report"), t("tk.error") + "\n\n" + "\n".join(errors))

    def _install_all(self):
        self._run([v.install for v in self.versions], bind=True)

    def _toggle_assoc(self, on: bool):
        self._run([ti.register_file_association if on else ti.unregister_file_association])


class _UpdateWorker(QThread):
    done = Signal(str, str)  # sürüm, hata

    def run(self):
        try:
            self.done.emit(updater.fetch_latest_version(), "")
        except Exception as ex:  # ağ, vekil sunucu veya yanıt biçimi
            self.done.emit("", str(ex) or type(ex).__name__)


class AboutPage(QWidget):
    """Program bilgisi ve sürüm denetimi."""

    def __init__(self):
        super().__init__()
        self._worker: _UpdateWorker | None = None
        self._result: tuple[str, str] | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        c1, l1, self.t_about = card("-")
        row = QHBoxLayout()
        row.setSpacing(12)
        ico = QLabel()
        ico.setPixmap(app_icon().pixmap(48, 48))
        row.addWidget(ico, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        name = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        name.setStyleSheet("font-size:12pt; font-weight:600;")
        col.addWidget(name)
        self.lbl_desc = QLabel()
        self.lbl_desc.setWordWrap(True)
        col.addWidget(self.lbl_desc)
        self.lbl_legal = hint("© ADLMedia  ·  MIT")
        col.addWidget(self.lbl_legal)
        row.addLayout(col, 1)
        l1.addLayout(row)
        row = QHBoxLayout()
        self.btn_site = QPushButton()
        self.btn_site.setCursor(Qt.PointingHandCursor)
        self.btn_site.clicked.connect(lambda: webbrowser.open(updater.REPO_URL))
        row.addWidget(self.btn_site)
        row.addStretch(1)
        l1.addLayout(row)
        lay.addWidget(c1)

        c2, l2, self.t_update = card("-")
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        l2.addWidget(self.lbl_status)
        row = QHBoxLayout()
        self.btn_check = QPushButton()
        self.btn_check.setCursor(Qt.PointingHandCursor)
        self.btn_check.clicked.connect(self.check)
        self.btn_download = QPushButton()
        self.btn_download.setObjectName("Primary")
        self.btn_download.setCursor(Qt.PointingHandCursor)
        self.btn_download.clicked.connect(lambda: webbrowser.open(updater.RELEASES_URL))
        row.addWidget(self.btn_check)
        row.addWidget(self.btn_download)
        row.addStretch(1)
        l2.addLayout(row)
        lay.addWidget(c2)
        lay.addStretch(1)

    def retranslate(self):
        self.t_about.setText(t("tab.about"))
        self.lbl_desc.setText(t("ab.desc"))
        self.btn_site.setText(t("ab.site"))
        self.t_update.setText(t("ab.update"))
        self.btn_check.setText(t("ab.check"))
        self.btn_download.setText(t("ab.download"))
        self._show_status()

    def _show_status(self):
        newer = False
        if self._worker is not None:
            msg = t("ab.checking")
        elif self._result is None:
            msg = t("ab.idle", cur=APP_VERSION)
        else:
            latest, err = self._result
            newer = not err and updater.is_newer(latest, APP_VERSION)
            if err:
                msg = t("ab.error", err=err)
            else:
                msg = t("ab.newer" if newer else "ab.current", cur=APP_VERSION, latest=latest)
        self.lbl_status.setText(msg)
        self.btn_check.setEnabled(self._worker is None)
        self.btn_download.setVisible(newer)

    def check(self):
        if self._worker is not None:
            return
        self._worker = _UpdateWorker(self)
        self._worker.done.connect(self._on_done)
        self._worker.start()
        self._show_status()

    def _on_done(self, latest: str, err: str):
        self._worker.wait()
        self._worker = None
        self._result = (latest, err)
        self._show_status()

    def shutdown(self):
        """Pencere kapanırken süren denetimi bekler (en çok ağ zaman aşımı kadar)."""
        if self._worker is not None:
            self._worker.wait(10000)
