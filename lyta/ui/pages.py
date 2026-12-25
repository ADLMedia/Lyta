"""
Lyta UI — Tekla bağlantısı ve Hakkında / güncelleme sayfaları.
"""
from __future__ import annotations

import sys
import webbrowser

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from lyta import APP_NAME, APP_VERSION
from lyta import tekla_install as ti
from lyta.core import updater
from lyta.i18n import t
from lyta.ui.dialogs import show_warn
from lyta.ui.theme import C, app_icon
from lyta.ui.widgets import SwitchRow, card, hint


class TeklaPage(QWidget):
    """Adet raporunu ve plaka makrosunu kurulu Tekla sürümlerine kurar / kaldırır."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.versions: list[ti.TeklaVersion] = []
        self.skip: list[str] = []   # kullanıcının bilerek kapattığı sürümler; ana ekranda uyarılmaz
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        def group() -> tuple[QLabel, QVBoxLayout]:
            title = QLabel()
            title.setObjectName("GroupTitle")
            lay.addWidget(title)
            box, box_lay, _ = card()
            box_lay.setContentsMargins(0, 0, 0, 0)
            box_lay.setSpacing(0)
            lay.addWidget(box)
            return title, box_lay

        self.t_report, self.rows = group()
        self.lbl_none = QLabel()
        self.lbl_none.setContentsMargins(16, 12, 16, 12)
        self.lbl_none.setWordWrap(True)
        self.btn_all = QPushButton()
        self.btn_all.setObjectName("Primary")
        self.btn_all.setCursor(Qt.PointingHandCursor)
        self.btn_all.setAutoDefault(False)
        self.btn_all.clicked.connect(lambda: self.install(self.versions))
        lay.addWidget(self.btn_all, 0, Qt.AlignLeft)
        self.t_use, use = group()
        self.lbl_macro, self.lbl_rpt = QLabel(), QLabel()
        for lbl in (self.lbl_macro, self.lbl_rpt):
            lbl.setWordWrap(True)
            lbl.setContentsMargins(16, 10, 16, 10)
            use.addWidget(lbl)
        self.t_assoc, assoc = group()
        self.chk_assoc = SwitchRow()
        self.chk_assoc.clicked.connect(self._toggle_assoc)
        assoc.addWidget(self.chk_assoc)

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def retranslate(self):
        self.t_report.setText(t("tk.report"))
        self.btn_all.setText(t("tk.all"))
        self.t_use.setText(t("tk.use"))
        self.lbl_macro.setText(t("tk.use_macro"))
        self.lbl_rpt.setText(t("tk.use_report"))
        self.lbl_none.setText(t("tk.none"))
        self.t_assoc.setText(t("tk.files"))
        self.chk_assoc.setText(t("tk.assoc"))
        if self.isVisible():
            self.refresh()

    def pending(self) -> list[ti.TeklaVersion]:
        """Bağlantısı eksik veya eski olan ve bilerek kapatılmamış sürümler."""
        return [v for v in self.versions if v.name not in self.skip and v.state != "ok"]

    def refresh(self):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w is not self.lbl_none:
                w.hide()
                w.deleteLater()
        self.versions = ti.find_tekla_versions()
        colors = {"ok": C["ok"], "old": C["warn"], "none": C["muted"]}
        states = []
        for v in self.versions:
            state = v.state
            states.append(state)
            row = SwitchRow(f"Tekla Structures {v.name}")
            row.set_description(t(f"tk.st_{state}"), colors[state])
            row.setChecked(state != "none")
            row.setToolTip("\n".join(str(f) for f in v.files if f.suffix != ".bmp"))
            row.clicked.connect(lambda on, ver=v: self.install([ver]) if on else self._remove(ver))
            self.rows.addWidget(row)
        self.rows.addWidget(self.lbl_none)
        self.lbl_none.setVisible(not self.versions)
        self.btn_all.setVisible(any(st != "ok" for st in states))
        self.chk_assoc.setChecked(ti.registered_command() == ti._open_command())
        self.changed.emit()

    def _run(self, actions) -> bool:
        errors = []
        for act in actions:
            try:
                act()
            except OSError as ex:
                errors.append(str(ex))
        self.refresh()
        if errors:
            show_warn(self.window(), t("tk.report"), t("tk.error") + "\n\n" + "\n".join(errors))
        return not errors

    def install(self, versions: list[ti.TeklaVersion]) -> bool:
        names = {v.name for v in versions}
        self.skip = [n for n in self.skip if n not in names]
        return self._run([v.install for v in versions] + [ti.register_file_association])

    def _remove(self, version: ti.TeklaVersion):
        self.skip = [*self.skip, version.name]
        self._run([version.remove])

    def _toggle_assoc(self, on: bool):
        self._run([ti.register_file_association if on else ti.unregister_file_association])


class _UpdateWorker(QThread):
    done = Signal(str, str)  # sürüm, hata

    def run(self):
        try:
            self.done.emit(updater.fetch_latest_version(), "")
        except Exception as ex:  # ağ, vekil sunucu veya yanıt biçimi
            self.done.emit("", str(ex) or type(ex).__name__)


class _DownloadWorker(QThread):
    progress = Signal(int)
    done = Signal(str)  # hata; boşsa yeni exe yerinde

    def __init__(self, version: str, exe: str, parent=None):
        super().__init__(parent)
        self._version, self._exe = version, exe

    def run(self):
        try:
            new = updater.download_update(self._version, self._exe + ".new", self.progress.emit)
            updater.swap_executable(new, self._exe)
            self.done.emit("")
        except Exception as ex:  # ağ, disk, yetki veya doğrulama
            self.done.emit(str(ex) or type(ex).__name__)


class AboutPage(QWidget):
    """Program bilgisi, sürüm denetimi ve güncelleme."""
    updated = Signal(str)   # yeni exe hazır: yolu

    def __init__(self):
        super().__init__()
        self._worker: _UpdateWorker | None = None
        self._download: _DownloadWorker | None = None
        self._exe = sys.executable if getattr(sys, "frozen", False) else ""
        self._result: tuple[str, str] | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)

        c1, l1, _ = card()
        l1.setContentsMargins(16, 16, 16, 16)
        l1.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(14)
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
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        l1.addWidget(self.lbl_status)
        row = QHBoxLayout()
        self.btn_site = QPushButton()
        self.btn_site.setCursor(Qt.PointingHandCursor)
        self.btn_site.clicked.connect(lambda: webbrowser.open(updater.REPO_URL))
        self.btn_check = QPushButton()
        self.btn_check.setCursor(Qt.PointingHandCursor)
        self.btn_check.clicked.connect(self.check)
        self.btn_download = QPushButton()
        self.btn_download.setObjectName("Primary")
        self.btn_download.setCursor(Qt.PointingHandCursor)
        self.btn_download.clicked.connect(self._on_download)
        row.addWidget(self.btn_check)
        row.addWidget(self.btn_download)
        row.addWidget(self.btn_site)
        row.addStretch(1)
        l1.addLayout(row)
        lay.addWidget(c1)

    def retranslate(self):
        self.lbl_desc.setText(t("ab.desc"))
        self.btn_site.setText(t("ab.site"))
        self.btn_check.setText(t("ab.check"))
        self.btn_download.setText(t("ab.update" if self._exe else "ab.download"))
        self._show_status()

    def _show_status(self):
        newer = False
        if self._worker is not None:
            msg = t("ab.checking")
        elif self._result is None:
            msg = ""
        else:
            latest, err = self._result
            newer = not err and updater.is_newer(latest, APP_VERSION)
            if err:
                msg = t("ab.error", err=err)
            else:
                msg = t("ab.newer" if newer else "ab.current", cur=APP_VERSION, latest=latest)
        self.lbl_status.setText(msg)
        self.lbl_status.setVisible(bool(msg))
        self.btn_check.setEnabled(self._worker is None)
        self.btn_download.setVisible(newer)

    def _on_download(self):
        if not self._exe:
            webbrowser.open(updater.RELEASES_URL)
            return
        if self._download is not None:
            return
        self._download = _DownloadWorker(self._result[0], self._exe, self)
        self._download.progress.connect(lambda n: self.lbl_status.setText(t("ab.downloading", p=n)))
        self._download.done.connect(self._on_downloaded)
        self.btn_download.setEnabled(False)
        self.btn_check.setEnabled(False)
        self.lbl_status.setText(t("ab.downloading", p=0))
        self._download.start()

    def _on_downloaded(self, err: str):
        self._download.wait()
        self._download = None
        self.btn_download.setEnabled(True)
        self.btn_check.setEnabled(True)
        if err:
            self.lbl_status.setText(t("ab.up_error", err=err))
            self._exe = ""      # ikinci denemede indirme sayfası açılsın
            self.btn_download.setText(t("ab.download"))
        else:
            self.updated.emit(sys.executable)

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
        for w in (self._worker, self._download):
            if w is not None:
                w.wait(60000)
