"""
Lyta UI — Ana pencere (PySide6) ve uygulama başlatıcısı.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import traceback
from dataclasses import replace
from datetime import datetime

from PySide6.QtCore import QByteArray, QItemSelectionModel, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lyta import APP_NAME, APP_SHORT, APP_VERSION, core
from lyta.core.compare import active_delta, apply_delta, clear_delta, folder_stamp
from lyta.core.summary import duplicate_groups
from lyta.core.updater import remove_leftovers
from lyta.engine import LytaEngine, preview_geometry
from lyta.engine.pipeline import default_output_folder
from lyta.tekla_install import refresh_file_association
from lyta.i18n import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, set_language, t
from lyta.core.qty_report import is_folder_link, norm_mark, profile_matches, read_qty_report
from lyta.ui.dialogs import ConvertSummaryDialog, ask_confirm, show_info, show_warn
from lyta.ui.pages import AboutPage, TeklaPage
from lyta.ui.theme import C, KIND_COLORS, app_icon, apply_light_palette, build_qss
from lyta.ui.widgets import (
    BADGE_ROLE,
    COLS,
    ICON_FOLDER,
    ICON_REFRESH,
    ICON_WARN,
    NOTE_COL,
    QTY_COL,
    THUMB_ROLE,
    FieldRow,
    MarkSample,
    NumItem,
    PartPreview,
    PieceItem,
    QtyDelegate,
    StatChip,
    SwitchRow,
    ThumbDelegate,
    card,
    glyph_icon,
    icon_button,
)

DEFAULT_DIRS: list[str] = []


class MainWindow(QMainWindow):
    def __init__(self, link: str = ""):
        """link: Tekla makrosunun klasör bağlantısı; verilirse son klasör yerine o yüklenir."""
        super().__init__()
        self.s = core.Settings.load()
        set_language(self.s.language)
        self.engine = LytaEngine(self.s)
        self.results: list[core.PartResult] = []
        self.written: dict[str, list[str] | str] = {}
        self.filter_kind: str | None = None
        self.restart_exe = ""          # güncellemeden sonra başlatılacak yeni sürüm
        self._delta_note = ""
        self._twins: dict[str, str] = {}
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
        self._build_settings_dialog()

        work = QWidget()
        wl = QVBoxLayout(work)
        wl.setContentsMargins(16, 12, 16, 12)
        wl.setSpacing(10)
        wl.addWidget(self._build_delta_bar())
        wl.addLayout(self._build_stats_row())
        split = self.split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(12)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_table_card())
        split.addWidget(self._build_part_panel())
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes(self.s.split_sizes if len(self.s.split_sizes) == 2 else [640, 660])
        wl.addWidget(split, 1)

        self.body = QStackedWidget()
        self.body.addWidget(self._build_empty_page())
        self.body.addWidget(work)
        root.addWidget(self.body, 1)
        self.footer = self._build_footer()
        root.addWidget(self.footer)

        for sp in (*self.findChildren(QAbstractSpinBox), *self.settings_dlg.findChildren(QAbstractSpinBox)):
            sp.lineEdit().setTextMargins(6, 0, 0, 0)  # QSS padding sayı kutusunun yazısına işlemiyor
        self._apply_settings_to_ui()
        self._retranslate_ui()
        self._loading = False
        self._reanalyze_timer = QTimer(self, singleShot=True, interval=250)
        self._reanalyze_timer.timeout.connect(lambda: self.analyze(keep_selection=True))
        self._update_bend_controls()
        self._update_mark_controls()
        self._update_output_controls()

        for keys, slot in (
            ("F5", lambda: self.analyze(keep_selection=True)),
            ("Ctrl+O", self.browse_source),
            ("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll())),
            ("Ctrl+Return", self.btn_convert.click),
        ):
            QShortcut(QKeySequence(keys), self, activated=slot)
        if self.s.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.s.window_geometry.encode("ascii", "ignore")))

        self.tekla_page.skip = self.s.tekla_skip
        self.tekla_page.changed.connect(self._update_tekla_warning)
        QTimer.singleShot(0, self.tekla_page.refresh)

        self.table.setFocus()
        if link:
            self.load_qty_report(link)
        else:
            if os.path.isdir(self.s.last_source_dir):
                self.src_edit.setText(self.s.last_source_dir)
            self.analyze()

    # ------------------------------------------------------------- header
    def _build_header(self) -> QWidget:
        w = QFrame()
        w.setObjectName("Header")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(8)

        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(26, 26))
        lay.addWidget(icon)
        t_lbl = QLabel(APP_SHORT)
        t_lbl.setObjectName("AppTitle")
        lay.addWidget(t_lbl)
        lay.addSpacing(12)

        self.src_edit = QLineEdit()
        self.src_edit.returnPressed.connect(self.analyze)
        lay.addWidget(self.src_edit, 1)
        self.btn_src_browse = QPushButton()
        self.btn_src_browse.clicked.connect(self.browse_source)
        self.btn_src_refresh = icon_button(ICON_REFRESH)
        self.btn_src_refresh.clicked.connect(lambda: self.analyze(keep_selection=True))
        self.btn_src_open = icon_button(ICON_FOLDER)
        self.btn_src_open.clicked.connect(lambda: self._open_dir(self.src_edit.text().strip()))
        self.btn_qty = QPushButton()
        self.btn_qty.clicked.connect(lambda: self.load_qty_report())
        self.btn_cmp = QPushButton()
        self.btn_cmp.clicked.connect(self.compare_revision)
        self.btn_settings = QPushButton()
        self.btn_settings.clicked.connect(self._open_settings)
        for b in (self.btn_src_browse, self.btn_src_refresh, self.btn_src_open):
            lay.addWidget(b)
        lay.addSpacing(12)
        self.btn_tekla = icon_button(ICON_WARN)
        self.btn_tekla.setObjectName("WarnBtn")
        self.btn_tekla.clicked.connect(self._install_tekla)
        self.btn_tekla.hide()
        lay.addWidget(self.btn_tekla)
        for b in (self.btn_qty, self.btn_cmp, self.btn_settings):
            lay.addWidget(b)
        for b in (self.btn_src_browse, self.btn_qty, self.btn_cmp, self.btn_settings):
            b.setCursor(Qt.PointingHandCursor)
        return w

    def _build_delta_bar(self) -> QWidget:
        """Yalnız revizyon farkları çevrilirken görünen şerit: durum hiçbir zaman gizli kalmaz."""
        self.delta_bar = QFrame()
        self.delta_bar.setObjectName("DeltaBar")
        lay = QHBoxLayout(self.delta_bar)
        lay.setContentsMargins(14, 6, 6, 6)
        self.lbl_delta = QLabel()
        self.lbl_delta.setWordWrap(True)
        self.btn_delta = QPushButton()
        self.btn_delta.setCursor(Qt.PointingHandCursor)
        self.btn_delta.clicked.connect(self._drop_delta)
        lay.addWidget(self.lbl_delta, 1)
        lay.addWidget(self.btn_delta)
        self.delta_bar.hide()
        return self.delta_bar

    def _update_delta_bar(self):
        lang = self.s.language
        delta = active_delta(self.s, self.src_edit.text().strip())
        if delta:
            base = os.path.normpath(delta.get("base") or "")
            c = self._counts()
            self.lbl_delta.setText(t(
                "cmp.bar", lang, n=c[core.KIND_PLATE] + c[core.KIND_BENT],
                base=os.sep.join(base.split(os.sep)[-2:]),
            ))
            self.lbl_delta.setToolTip(base)
        elif self._delta_note:
            self.lbl_delta.setText(t(self._delta_note, lang))
            self.lbl_delta.setToolTip("")
        self.btn_delta.setText(t("cmp.bar_off" if delta else "cmp.bar_ok", lang))
        self.delta_bar.setVisible(bool(delta or self._delta_note))

    def _drop_delta(self):
        self._delta_note = ""
        if clear_delta(self.s, self.src_edit.text().strip()):
            self.s.save()
            self.analyze(keep_selection=True)
        else:
            self._update_delta_bar()

    def compare_revision(self):
        folder = self.src_edit.text().strip()
        if not self.results:
            return
        from lyta.ui.compare_dialog import CompareDialog

        dlg = CompareDialog(self, self.s, folder)
        if dlg.exec() != QDialog.Accepted:
            return
        n = apply_delta(self.s, folder, dlg.base, dlg.items, self.results)
        self._delta_note = ""
        self.s.save()
        self.log(t("cmp.bar", self.s.language, n=n, base=dlg.base))
        self.analyze()

    def show_summary(self):
        from lyta.ui.compare_dialog import SummaryDialog

        SummaryDialog(self, self.results, self.s).exec()

    def _build_empty_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(14)
        self.lbl_empty = QLabel()
        self.lbl_empty.setObjectName("EmptyText")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        self.btn_empty = QPushButton()
        self.btn_empty.setObjectName("Primary")
        self.btn_empty.setCursor(Qt.PointingHandCursor)
        self.btn_empty.clicked.connect(self.browse_source)
        lay.addStretch(1)
        lay.addWidget(self.lbl_empty)
        lay.addWidget(self.btn_empty, 0, Qt.AlignCenter)
        lay.addStretch(1)
        return w

    # ------------------------------------------------------------- stats
    def _build_stats_row(self) -> QHBoxLayout:
        lay = QHBoxLayout()
        lay.setSpacing(8)
        self.chip_total = StatChip("", C["accent"], lambda: self._set_filter(None))
        self.chip_plate = StatChip("", C["plate"], lambda: self._set_filter(core.KIND_PLATE))
        self.chip_bent = StatChip("", C["bent"], lambda: self._set_filter(core.KIND_BENT))
        self.chip_warn = StatChip("", C["warn"], lambda: self._set_filter("WARN"))
        self.chip_manual = StatChip("", C["manual"], lambda: self._set_filter(core.KIND_MANUAL))
        self.chip_skip = StatChip("", C["skip"], lambda: self._set_filter(core.KIND_SKIP))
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
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self._apply_filter)
        lay.addWidget(self.search)
        return lay

    # ------------------------------------------------------------- table
    def _build_table_card(self) -> QWidget:
        f, lay, _ = card()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.table.setItemDelegateForColumn(0, ThumbDelegate(self.table))
        self.table.setItemDelegateForColumn(QTY_COL, QtyDelegate(self.table))
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSortIndicatorClearable(False)
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        for i, wdt in enumerate((54, 90, 74, 62, 88, 98, 50)):
            self.table.setColumnWidth(i, wdt)
        self.table.sortByColumn(1, Qt.AscendingOrder)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.itemChanged.connect(self._on_table_item_changed)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.doubleClicked.connect(self._on_table_double_clicked)
        lay.addWidget(self.table, 1)
        self.lbl_table_info = QLabel()
        self.btn_summary = QPushButton()
        self.btn_summary.setObjectName("LinkBtn")
        self.btn_summary.setCursor(Qt.PointingHandCursor)
        self.btn_summary.clicked.connect(self.show_summary)
        info = QFrame()
        info.setObjectName("TableInfo")
        il = QHBoxLayout(info)
        il.setContentsMargins(12, 4, 6, 4)
        il.addWidget(self.lbl_table_info, 1)
        il.addWidget(self.btn_summary)
        lay.addWidget(info)
        return f

    # ------------------------------------------------------------- side panel
    def _build_part_panel(self) -> QWidget:
        inner, lay, _ = card()
        lay.setContentsMargins(14, 10, 14, 12)

        self.pv_title = QLabel("—")
        self.pv_title.setObjectName("PartTitle")
        self.btn_sec_outer = QPushButton()
        self.btn_sec_inner = QPushButton()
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
            btn.clicked.connect(lambda _=False, md=mode: self._set_section_dim_mode(md))
            self.sec_dim_grp.addButton(btn)
            sdl.addWidget(btn)
        self.sec_dim_bar.setVisible(False)
        th = QHBoxLayout()
        th.addWidget(self.pv_title)
        th.addStretch(1)
        th.addWidget(self.sec_dim_bar)
        lay.addLayout(th)

        self.preview = PartPreview()
        self.preview.setStyleSheet(f"border: 1px solid {C['border']}; border-radius: 6px;")
        lay.addWidget(self.preview, 1)

        self.pv_details = QLabel("")
        self.pv_details.setWordWrap(True)
        self.pv_details.setTextFormat(Qt.RichText)
        self.pv_details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.pv_details)

        # Parçaya özel ayarlar
        self.ov_card = QWidget()
        ov_lay = QVBoxLayout(self.ov_card)
        ov_lay.setContentsMargins(0, 4, 0, 0)
        ov_lay.setSpacing(8)
        self.ov_title = QLabel()
        self.ov_title.setObjectName("CardTitle")
        ov_lay.addWidget(self.ov_title)

        ov_top = QHBoxLayout()
        ov_top.setSpacing(12)
        self.ov_include = QCheckBox(t("part.override_include"))
        self.ov_flip = QCheckBox(t("part.override_flip"))
        self.ov_flip.setToolTip(t("part.override_flip_tooltip"))
        self.ov_reset = QPushButton(t("part.override_reset"))
        self.ov_reset.setCursor(Qt.PointingHandCursor)
        ov_top.addWidget(self.ov_include)
        ov_top.addWidget(self.ov_flip)
        ov_top.addStretch(1)
        ov_top.addWidget(self.ov_reset)
        ov_lay.addLayout(ov_top)

        ov_form = self.ov_form = QFormLayout()
        ov_form.setHorizontalSpacing(12)
        ov_form.setVerticalSpacing(8)

        qty_mat_row = QHBoxLayout()
        qty_mat_row.setSpacing(6)
        self.ov_qty = QSpinBox()
        self.ov_qty.setRange(0, 9999)
        self.ov_qty.setSpecialValueText(t("part.override_qty_zero"))
        self.ov_qty.setFixedWidth(74)
        self.ov_qty.setToolTip(t("part.override_qty_tooltip"))
        self.ov_qty_orig_lbl = QLabel("")
        self.ov_qty_orig_lbl.setStyleSheet(f"color: {C['muted']}; font-size: 8.5pt;")
        self.lbl_ov_mat = QLabel(t("part.override_mat"))
        self.ov_mat = QComboBox()
        self.ov_mat.addItem(t("part.override_mat_global"), None)
        self.ov_mat.addItem(t("part.override_mat_ms"), "MS")
        self.ov_mat.addItem(t("part.override_mat_ss"), "SS")
        self.ov_mat.addItem(t("part.override_mat_al"), "AL")
        self.ov_mat.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ov_mat.setMinimumContentsLength(10)
        qty_mat_row.addWidget(self.ov_qty)
        qty_mat_row.addWidget(self.ov_qty_orig_lbl)
        qty_mat_row.addSpacing(4)
        qty_mat_row.addWidget(self.lbl_ov_mat)
        qty_mat_row.addWidget(self.ov_mat, 1)
        self.lbl_ov_qty = QLabel(t("part.override_qty"))
        ov_form.addRow(self.lbl_ov_qty, qty_mat_row)

        bd_row = QHBoxLayout()
        bd_row.setSpacing(6)
        self.ov_bd_mode = QComboBox()
        self.ov_bd_mode.addItem(t("part.override_bd_global"), "GLOBAL")
        self.ov_bd_mode.addItem(t("part.override_bd_zero"), "ZERO")
        self.ov_bd_mode.addItem(t("part.override_bd_manual"), "MANUAL")
        self.ov_bd_spin = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=100.0, singleStep=0.5, suffix=" mm")
        self.ov_bd_spin.setFixedWidth(84)
        bd_row.addWidget(self.ov_bd_mode, 1)
        bd_row.addWidget(self.ov_bd_spin)
        self.lbl_ov_bd = QLabel(t("part.override_bd"))
        ov_form.addRow(self.lbl_ov_bd, bd_row)
        self.ov_bd_row = bd_row

        mk_row = QHBoxLayout()
        mk_row.setSpacing(6)
        self.ov_mark_mode = QComboBox()
        self.ov_mark_mode.addItem(t("part.override_mark_global"), "GLOBAL")
        self.ov_mark_mode.addItem(t("part.override_mark_off"), "OFF")
        self.ov_mark_mode.addItem(t("part.override_mark_custom"), "CUSTOM")
        self.ov_mark_mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ov_mark_mode.setMinimumContentsLength(8)
        self.ov_mark_edit = QLineEdit()
        self.ov_mark_edit.setPlaceholderText(t("part.override_mark_ph"))
        mk_row.addWidget(self.ov_mark_mode, 1)
        mk_row.addWidget(self.ov_mark_edit, 1)
        self.lbl_ov_mark = QLabel(t("part.override_mark"))
        ov_form.addRow(self.lbl_ov_mark, mk_row)

        for lbl in (self.lbl_ov_qty, self.lbl_ov_mat, self.lbl_ov_bd, self.lbl_ov_mark):
            lbl.setFixedHeight(self.ov_mat.sizeHint().height())  # etiket ile kutu aynı hizada
        ov_lay.addLayout(ov_form)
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

        return inner

    def _build_settings_dialog(self):
        """Ayarlar, işlem kaydı ve Hakkında: solda konu listesi, sağda satır satır ayarlar."""
        self.settings_dlg = QDialog(self)
        self.settings_dlg.setWindowIcon(app_icon())
        self.settings_dlg.resize(860, 640)
        dl = QHBoxLayout(self.settings_dlg)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(0)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(186)
        self.nav.setIconSize(QSize(18, 18))
        self.pages = QStackedWidget()
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        dl.addWidget(self.nav)
        dl.addWidget(self.pages, 1)
        self.page_titles: list[QLabel] = []

        def add_page(glyph: str, scroll: bool = True) -> QVBoxLayout:
            pg = QWidget()
            pg.setObjectName("Page")
            pl = QVBoxLayout(pg)
            pl.setContentsMargins(24, 18, 24, 20)
            pl.setSpacing(8)
            title = QLabel()
            title.setObjectName("PageTitle")
            pl.addWidget(title)
            self.page_titles.append(title)
            page: QWidget = pg
            if scroll:
                page = QScrollArea()
                page.setWidgetResizable(True)
                page.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                page.setWidget(pg)
            self.nav.addItem(QListWidgetItem(glyph_icon(glyph, C["muted"], C["accent"]), ""))
            self.pages.addWidget(page)
            return pl

        def group(page: QVBoxLayout, *rows: QWidget) -> QLabel:
            title = QLabel()
            title.setObjectName("GroupTitle")
            page.addWidget(title)
            box, lay, _ = card()
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            for r in rows:
                lay.addWidget(r)
            page.addWidget(box)
            return title

        def combo(*items: tuple[str, object]) -> QComboBox:
            cb = QComboBox()
            for text, data in items:
                cb.addItem(text, data)
            return cb

        def note() -> QLabel:
            lbl = QLabel()
            lbl.setObjectName("RowNote")
            lbl.setWordWrap(True)
            return lbl

        def spin(**kw) -> QDoubleSpinBox:
            return QDoubleSpinBox(**kw)

        # --- Genel ---
        page = add_page("\ue713")
        self.lbl_lang_set, self.lbl_standard, self.lbl_mat_map = QLabel(), QLabel(), QLabel()
        self.cb_lang_set = combo(*((LANGUAGE_NAMES[c], c) for c in SUPPORTED_LANGUAGES))
        self.cb_standard = combo(("", "AUTO"), ("", "ISO_DIN"), ("", "ASME"))
        self.t_card_locale = group(
            page, FieldRow(self.lbl_lang_set, self.cb_lang_set), FieldRow(self.lbl_standard, self.cb_standard)
        )
        self.cb_material = combo(("", "AUTO"), ("", "MS"), ("", "SS"), ("", "AL"), ("", "NONE"))
        self.chk_fl, self.chk_l = SwitchRow(), SwitchRow()
        self.t_card_material = group(page, FieldRow(self.lbl_mat_map, self.cb_material), self.chk_fl, self.chk_l)
        self.chk_cut = SwitchRow()
        self.lbl_min_hole, self.lbl_min_edge = QLabel(), QLabel()
        self.sp_min_hole = spin(decimals=2, minimum=0.1, maximum=3.0, singleStep=0.1, suffix=" × t")
        self.sp_min_edge = spin(decimals=2, minimum=0.1, maximum=3.0, singleStep=0.1, suffix=" × t")
        self.t_card_check = group(
            page,
            self.chk_cut,
            FieldRow(self.lbl_min_hole, self.sp_min_hole, wide=False),
            FieldRow(self.lbl_min_edge, self.sp_min_edge, wide=False),
        )
        self.lbl_reset, self.lbl_clear_ov = QLabel(), QLabel()
        self.btn_reset_settings, self.btn_clear_ov = QPushButton(), QPushButton()
        self.btn_reset_settings.clicked.connect(self._ask_reset_settings)
        self.btn_clear_ov.clicked.connect(self._clear_all_overrides)
        for btn in (self.btn_reset_settings, self.btn_clear_ov):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setAutoDefault(False)
        self.t_card_reset = group(
            page,
            FieldRow(self.lbl_reset, self.btn_reset_settings, wide=False),
            FieldRow(self.lbl_clear_ov, self.btn_clear_ov, wide=False),
        )
        page.addStretch(1)

        # --- Büküm ---
        page = add_page("\ue7ad")
        self.lbl_bend_mode, self.lbl_method, self.lbl_radius = QLabel(), QLabel(), QLabel()
        self.lbl_k, self.lbl_n = QLabel(), QLabel()
        self.cb_bend_mode = combo(("", "UNFOLD_BD"), ("", "UNFOLD_NO_BD"), ("", "SECTION_ONLY"), ("", "SKIP_MANUAL"))
        self.cb_method = combo(("", "SHARP"), ("", "DIN6935"), ("", "KFACTOR"), ("", "TFACTOR"))
        self.chk_rfile, self.chk_recalc_ka = SwitchRow(), SwitchRow()
        self.sp_radius = spin(decimals=1, minimum=0.0, maximum=100.0, singleStep=0.5, suffix=" mm")
        self.sp_k = spin(decimals=3, minimum=0.0, maximum=0.5, singleStep=0.01)
        self.sp_n = spin(decimals=2, minimum=0.0, maximum=5.0, singleStep=0.05, suffix=" × t")
        self.lbl_bd_example = note()
        self.t_card_bend = group(
            page,
            FieldRow(self.lbl_bend_mode, self.cb_bend_mode),
            FieldRow(self.lbl_method, self.cb_method),
            self.chk_rfile,
            FieldRow(self.lbl_radius, self.sp_radius, wide=False),
            FieldRow(self.lbl_k, self.sp_k, wide=False),
            FieldRow(self.lbl_n, self.sp_n, wide=False),
            self.chk_recalc_ka,
            self.lbl_bd_example,
        )
        self.lbl_sec_dim, self.lbl_bendline = QLabel(), QLabel()
        self.cb_sec_dim = combo(("", "OUTER"), ("", "INNER"))
        self.cb_bendline = combo(("", "KO_DASH"), ("", "KO"), ("", "KA"), ("", "NONE"))
        self.chk_bend_pdf, self.chk_dxf_display, self.chk_bend_mark_angle = SwitchRow(), SwitchRow(), SwitchRow()
        self.t_card_section = group(
            page,
            self.chk_bend_pdf,
            self.chk_dxf_display,
            FieldRow(self.lbl_sec_dim, self.cb_sec_dim),
            FieldRow(self.lbl_bendline, self.cb_bendline),
            self.chk_bend_mark_angle,
        )
        page.addStretch(1)

        # --- Çıktı ---
        page = add_page("\ue74e")
        self.lbl_dxf_name = QLabel()
        self.cb_dxf_name = combo(("", "DETAILED"), ("", "SIMPLE"))
        self.lbl_dxf_name_example = note()
        self.chk_dxf_name_mat, self.chk_dxf_group_thk = SwitchRow(), SwitchRow()
        self.chk_dxf_overview, self.chk_dxf_csv, self.chk_check_pdf = SwitchRow(), SwitchRow(), SwitchRow()
        self.chk_over, self.chk_backup = SwitchRow(), SwitchRow()
        self.t_card_names = group(
            page,
            FieldRow(self.lbl_dxf_name, self.cb_dxf_name),
            self.lbl_dxf_name_example,
            self.chk_dxf_name_mat,
            self.chk_dxf_group_thk,
        )
        self.t_card_files = group(
            page, self.chk_check_pdf, self.chk_dxf_overview, self.chk_dxf_csv, self.chk_over, self.chk_backup
        )
        self.lbl_dxf_geom, self.lbl_dxf_cut_layer = QLabel(), QLabel()
        self.lbl_dxf_layer, self.lbl_dxf_text = QLabel(), QLabel()
        self.cb_dxf_geom = combo(("", "LINE_ARC"), ("", "LWPOLYLINE"))
        self.cb_dxf_cut_layer = combo(("", "0"), ("", "CUT"))
        self.cb_dxf_layer = combo(("MARK", "MARK"), ("SCRIBE", "SCRIBE"), ("2", "2"))
        self.cb_dxf_text = combo(("", "VECTOR"), ("", "TEXT"))
        self.t_card_dxf = group(
            page,
            FieldRow(self.lbl_dxf_geom, self.cb_dxf_geom),
            FieldRow(self.lbl_dxf_cut_layer, self.cb_dxf_cut_layer),
            FieldRow(self.lbl_dxf_layer, self.cb_dxf_layer),
            FieldRow(self.lbl_dxf_text, self.cb_dxf_text),
        )
        page.addStretch(1)

        # --- Markalama ---
        page = add_page("\ue70f")
        self.chk_mark, self.chk_mark_piece, self.chk_mark_proj = SwitchRow(), SwitchRow(), SwitchRow()
        self.lbl_mark_proj, self.lbl_mark_custom, self.lbl_mark_h = QLabel(), QLabel(), QLabel()
        self.ed_mark_proj, self.ed_mark_custom = QLineEdit(), QLineEdit()
        self.sp_mark_h = spin(decimals=0, minimum=4, maximum=30, singleStep=1, suffix=" mm")
        self.mark_sample = MarkSample()
        self.t_card_mark = group(page, self.chk_mark)
        self.t_card_mark.hide()
        self.t_card_mark_content = group(
            page,
            self.chk_mark_piece,
            self.chk_mark_proj,
            FieldRow(self.lbl_mark_proj, self.ed_mark_proj),
            FieldRow(self.lbl_mark_custom, self.ed_mark_custom),
            FieldRow(self.lbl_mark_h, self.sp_mark_h, wide=False),
        )
        self.t_card_mark_sample = group(page, self.mark_sample)
        self.mark_sample.parentWidget().layout().setContentsMargins(0, 8, 0, 0)
        page.addStretch(1)

        # --- Tekla, işlem kaydı, Hakkında ---
        page = add_page("\ue71b")
        self.tekla_page = TeklaPage()
        page.addWidget(self.tekla_page)
        page.addStretch(1)
        page = add_page("\ue81c", scroll=False)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        page.addWidget(self.log_view, 1)
        page = add_page("\ue946")
        self.about_page = AboutPage()
        self.about_page.updated.connect(self._restart_updated)
        page.addWidget(self.about_page)
        page.addStretch(1)
        self.nav.setCurrentRow(0)

        self.cb_lang_set.currentIndexChanged.connect(self._on_settings_lang_changed)
        for cb in (
            self.cb_standard, self.cb_material, self.cb_bend_mode,
            self.cb_method, self.cb_bendline, self.cb_sec_dim,
            self.cb_dxf_geom, self.cb_dxf_cut_layer,
            self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name,
        ):
            cb.currentIndexChanged.connect(self._on_setting_changed)
        for chk in (
            self.chk_fl, self.chk_l, self.chk_cut, self.chk_rfile, self.chk_recalc_ka, self.chk_over, self.chk_backup,
            self.chk_bend_mark_angle, self.chk_bend_pdf, self.chk_check_pdf, self.chk_mark, self.chk_mark_piece, self.chk_mark_proj,
            self.chk_dxf_name_mat, self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv, self.chk_dxf_display,
        ):
            chk.toggled.connect(self._on_setting_changed)
        for sp in (self.sp_radius, self.sp_k, self.sp_n, self.sp_mark_h, self.sp_min_hole, self.sp_min_edge):
            sp.setFixedWidth(110)
            sp.valueChanged.connect(self._on_setting_changed)
        self.ed_mark_proj.textChanged.connect(self._on_setting_changed)
        self.ed_mark_custom.textChanged.connect(self._on_setting_changed)

    def _restart_updated(self, exe: str):
        self.restart_exe = exe
        self.settings_dlg.close()
        self.close()

    def _update_tekla_warning(self):
        """Tekla kurulu ama Lyta bağlantısı eksik veya eskiyse başlıkta uyarı simgesi gösterir."""
        pending = self.tekla_page.pending()
        self.btn_tekla.setVisible(bool(pending))
        if pending:
            key = "tk.warn_old" if all(v.state == "old" for v in pending) else "tk.warn_none"
            names = ", ".join(v.name for v in pending)
            self.btn_tekla.setToolTip(t(key, self.s.language, names=names))
        if self.s.tekla_skip != self.tekla_page.skip:
            self.s.tekla_skip = self.tekla_page.skip
            self.s.save()

    def _install_tekla(self):
        pending = self.tekla_page.pending()
        if pending and self.tekla_page.install(pending):
            names = ", ".join(v.name for v in pending)
            show_info(
                self, t("tk.done", self.s.language, names=names),
                f"{t('tk.use_macro', self.s.language)}\n\n{t('tk.restart', self.s.language)}", kind="ok",
            )

    def _open_settings(self):
        self.settings_dlg.show()
        self.settings_dlg.raise_()
        self.settings_dlg.activateWindow()

    # ------------------------------------------------------------- footer
    def _build_footer(self) -> QWidget:
        w = QFrame()
        w.setObjectName("Footer")
        row = QHBoxLayout(w)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(6)

        self.fmt_btn_grp = QButtonGroup(self)
        self.fmt_btn_grp.setExclusive(True)
        self.btn_fmt_dxf = QPushButton("DXF")
        self.btn_fmt_nc1 = QPushButton("NC1")
        self.btn_fmt_both = QPushButton("DXF + NC1")
        seg = QHBoxLayout()
        seg.setSpacing(0)
        row.addLayout(seg)
        for btn, fm, pos in (
            (self.btn_fmt_dxf, "DXF", "first"), (self.btn_fmt_nc1, "NC1", "mid"), (self.btn_fmt_both, "BOTH", "last"),
        ):
            btn.setObjectName("SegBtn")
            btn.setProperty("seg", pos)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, f=fm: self._set_output_format(f))
            self.fmt_btn_grp.addButton(btn)
            seg.addWidget(btn)
        row.addSpacing(10)

        self.out_edit = QLineEdit()
        self.out_edit.setClearButtonEnabled(True)
        row.addWidget(self.out_edit, 1)
        self.btn_out = QPushButton()
        self.btn_out.setCursor(Qt.PointingHandCursor)
        self.btn_out.clicked.connect(self.browse_output)
        row.addWidget(self.btn_out)
        self.btn_out_open = icon_button(ICON_FOLDER)
        self.btn_out_open.clicked.connect(lambda: self._open_dir(self._output_dir() or self.src_edit.text().strip()))
        row.addWidget(self.btn_out_open)
        row.addSpacing(10)

        self.progress = QProgressBar()
        self.progress.setFixedWidth(150)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        row.addWidget(self.progress)
        self.btn_convert = QPushButton()
        self.btn_convert.setObjectName("Primary")
        self.btn_convert.setCursor(Qt.PointingHandCursor)
        self.btn_convert.clicked.connect(self.convert)
        row.addWidget(self.btn_convert)

        self.out_edit.editingFinished.connect(self._on_setting_changed)
        self.out_edit.textChanged.connect(self._on_out_text_changed)
        return w

    # ------------------------------------------------------------- language & i18n


    def _on_settings_lang_changed(self):
        if self._loading:
            return
        lang = self.cb_lang_set.currentData()
        if lang and lang != self.s.language:
            self._switch_language(lang)

    def _switch_language(self, lang: str):
        self._loading = True
        self.s.language = set_language(lang)
        self.cb_lang_set.setCurrentIndex(max(0, self.cb_lang_set.findData(self.s.language)))
        self._retranslate_ui()
        self._loading = False
        self.s.save()
        self._update_bend_controls()
        self._update_mark_controls()
        self._update_output_controls()
        if self.results and os.path.isdir(self.src_edit.text().strip()):
            self.analyze(keep_selection=True)
        else:
            self._fill_table(keep_selection=True)

    def _retranslate_ui(self):
        lang = self.s.language
        self.src_edit.setPlaceholderText(t("header.source_placeholder", lang))
        self.btn_src_browse.setText(t("header.browse", lang))
        self.btn_empty.setText(t("header.browse", lang))
        self.btn_src_refresh.setToolTip(f"{t('header.refresh', lang)} (F5)")
        self.btn_src_browse.setToolTip("Ctrl+O")
        self.search.setToolTip("Ctrl+F")
        self.btn_convert.setToolTip("Ctrl+Enter")
        self.preview.setToolTip(t("pv.zoom_tip", lang))
        self.btn_src_open.setToolTip(t("header.open_folder", lang))
        self.btn_qty.setText(t("qty.btn", lang))
        self.btn_qty.setToolTip(t("qty.tip", lang))
        self.btn_settings.setText(t("tab.settings", lang))
        self.btn_cmp.setText(t("cmp.btn", lang))
        self.btn_cmp.setToolTip(t("cmp.tip", lang))
        self.btn_summary.setText(t("sum.title", lang))
        self.settings_dlg.setWindowTitle(f"{APP_SHORT} · {t('tab.settings', lang)}")

        # Stat chips & search
        self.chip_total.set_label(t("chip.total", lang))
        self.chip_plate.set_label(t("chip.plate", lang))
        self.chip_bent.set_label(t("chip.bent", lang))
        self.chip_warn.set_label(t("chip.warn", lang))
        self.chip_manual.set_label(t("chip.manual", lang))
        self.chip_skip.set_label(t("chip.skip", lang))
        self.search.setPlaceholderText(t("search.placeholder", lang))

        # Table headers
        self.table.setHorizontalHeaderLabels([
            "",
            t("col.piece", lang),
            t("col.kind", lang),
            t("col.thickness", lang),
            t("col.size", lang),
            t("col.material", lang),
            t("col.qty", lang),
            t("col.note", lang),
        ])
        if self.table.horizontalHeaderItem(QTY_COL):
            self.table.horizontalHeaderItem(QTY_COL).setTextAlignment(Qt.AlignCenter)
            self.table.horizontalHeaderItem(QTY_COL).setToolTip(t("col.qty_tooltip", lang))

        # Settings topics
        for i, key in enumerate((
            "set.sub_general", "set.sub_bend", "set.sub_output", "set.sub_mark", "", "tab.log", "tab.about",
        )):
            self.nav.item(i).setText(t(key, lang) if key else "Tekla")
            self.page_titles[i].setText(self.nav.item(i).text())
        self.tekla_page.retranslate()
        self.about_page.retranslate()

        # Part tab
        self.btn_sec_outer.setText(t("part.outer_dim", lang))
        self.btn_sec_inner.setText(t("part.inner_dim", lang))
        for btn in (self.btn_sec_outer, self.btn_sec_inner):
            btn.setToolTip(t("part.sec_dim_tooltip", lang))
        self.ov_include.setText(t("part.override_include", lang))
        self.ov_flip.setText(t("part.override_flip", lang))
        self.ov_flip.setToolTip(t("part.override_flip_tooltip", lang))
        self.ov_reset.setText(t("part.override_reset", lang))
        self.lbl_ov_qty.setText(t("part.override_qty", lang))
        self.ov_qty.setSpecialValueText(t("part.override_qty_zero", lang))
        self.ov_qty.setToolTip(t("part.override_qty_tooltip", lang))
        self.lbl_ov_mat.setText(t("part.override_mat", lang))
        self.lbl_ov_bd.setText(t("part.override_bd", lang))
        self.lbl_ov_mark.setText(t("part.override_mark", lang))
        self.ov_mark_edit.setPlaceholderText(t("part.override_mark_ph", lang))

        def _relabel_combo(cb: QComboBox, pairs: tuple[tuple[object, str], ...]):
            cb.blockSignals(True)
            for val, key in pairs:
                i = cb.findData(val)
                if i >= 0:
                    cb.setItemText(i, t(key, lang))
            cb.blockSignals(False)

        _relabel_combo(self.ov_mat, (
            (None, "part.override_mat_global"), ("MS", "part.override_mat_ms"),
            ("SS", "part.override_mat_ss"), ("AL", "part.override_mat_al"),
        ))
        _relabel_combo(self.ov_bd_mode, (
            ("GLOBAL", "part.override_bd_global"), ("ZERO", "part.override_bd_zero"), ("MANUAL", "part.override_bd_manual"),
        ))
        _relabel_combo(self.ov_mark_mode, (
            ("GLOBAL", "part.override_mark_global"), ("OFF", "part.override_mark_off"), ("CUSTOM", "part.override_mark_custom"),
        ))

        # Settings: 1. General & Standard
        self.t_card_locale.setText(t("set.card_locale", lang))
        self.lbl_lang_set.setText(t("set.language", lang))
        self.lbl_standard.setText(t("set.standard", lang))
        _relabel_combo(self.cb_standard, (
            ("AUTO", "set.std_auto"), ("ISO_DIN", "set.std_iso"), ("ASME", "set.std_asme"),
        ))
        self.t_card_material.setText(t("set.card_material", lang))
        self.lbl_mat_map.setText(t("set.mat_map", lang))
        _relabel_combo(self.cb_material, (
            ("AUTO", "set.mat_auto"), ("MS", "set.mat_ms"), ("SS", "set.mat_ss"),
            ("AL", "set.mat_al"), ("NONE", "set.mat_none"),
        ))
        self.chk_fl.setText(t("set.chk_fl", lang))
        self.chk_l.setText(t("set.chk_l", lang))
        self.chk_l.set_description(t("set.chk_l_tip", lang))
        self.t_card_check.setText(t("set.card_check", lang))
        self.chk_cut.setText(t("set.chk_cut", lang))
        self.chk_cut.set_description(t("set.chk_cut_note", lang))
        self.lbl_min_hole.setText(t("set.min_hole", lang))
        self.lbl_min_edge.setText(t("set.min_edge", lang))
        self.t_card_reset.setText(t("set.card_reset", lang))
        self.lbl_reset.setText(t("set.lbl_reset", lang))
        self.lbl_clear_ov.setText(t("set.lbl_clear_ov", lang))
        self.btn_reset_settings.setText(t("set.btn_reset", lang))
        self.btn_clear_ov.setText(t("set.btn_clear_ov", lang))

        # Settings: 2. Bending & Section
        self.t_card_bend.setText(t("set.card_bend", lang))
        self.lbl_bend_mode.setText(t("set.bend_mode", lang))
        _relabel_combo(self.cb_bend_mode, (
            ("UNFOLD_BD", "set.bend_mode_bd"), ("UNFOLD_NO_BD", "set.bend_mode_nobd"),
            ("SECTION_ONLY", "set.bend_mode_3view"), ("SKIP_MANUAL", "set.bend_mode_skip"),
        ))
        self.lbl_method.setText(t("set.bend_method", lang))
        _relabel_combo(self.cb_method, (
            ("SHARP", "set.method_sharp"), ("DIN6935", "set.method_din"), ("KFACTOR", "set.method_k"), ("TFACTOR", "set.method_t"),
        ))
        self.lbl_radius.setText(t("set.inner_radius", lang))
        self.chk_rfile.setText(t("set.radius_file", lang))
        self.chk_recalc_ka.setText(t("set.recalc_ka", lang))
        self.chk_recalc_ka.set_description(t("set.recalc_ka_note", lang))
        self.lbl_k.setText(t("set.k_factor", lang))
        self.lbl_n.setText(t("set.t_factor", lang))
        self.t_card_section.setText(t("set.card_section", lang))
        self.lbl_sec_dim.setText(t("set.sec_dim", lang))
        _relabel_combo(self.cb_sec_dim, (("OUTER", "set.sec_outer"), ("INNER", "set.sec_inner")))
        self.lbl_bendline.setText(t("set.bend_line", lang))
        _relabel_combo(self.cb_bendline, (
            ("KO_DASH", "set.bl_dash"), ("KO", "set.bl_solid"), ("KA", "set.bl_ka"), ("NONE", "set.bl_none"),
        ))
        self.chk_bend_pdf.setText(t("set.chk_bend_pdf", lang))
        self.chk_dxf_display.setText(t("set.chk_dxf_display", lang))
        self.chk_bend_mark_angle.setText(t("set.chk_bend_angle", lang))

        # Settings: 3. Output & DXF
        self.t_card_dxf.setText(t("set.card_dxf", lang))
        self.t_card_files.setText(t("set.card_files", lang))
        self.t_card_names.setText(t("set.card_names", lang))
        self.chk_over.setText(t("footer.overwrite", lang))
        self.chk_over.set_description(t("set.over_note", lang))
        self.lbl_dxf_geom.setText(t("set.dxf_geom", lang))
        _relabel_combo(self.cb_dxf_geom, (("LINE_ARC", "set.dxf_geom_line"), ("LWPOLYLINE", "set.dxf_geom_poly")))
        self.lbl_dxf_cut_layer.setText(t("set.dxf_cut_layer", lang))
        _relabel_combo(self.cb_dxf_cut_layer, (("0", "set.dxf_cut_0"), ("CUT", "set.dxf_cut_cut")))
        self.lbl_dxf_layer.setText(t("set.dxf_layer", lang))
        self.lbl_dxf_text.setText(t("set.dxf_text", lang))
        _relabel_combo(self.cb_dxf_text, (("VECTOR", "set.dxf_text_vec"), ("TEXT", "set.dxf_text_txt")))
        self.lbl_dxf_name.setText(t("set.dxf_name", lang))
        _relabel_combo(self.cb_dxf_name, (("DETAILED", "set.dxf_name_det"), ("SIMPLE", "set.dxf_name_simple")))
        self.chk_dxf_name_mat.setText(t("set.chk_dxf_mat", lang))
        self.chk_dxf_group_thk.setText(t("set.chk_dxf_group", lang))
        self.chk_dxf_overview.setText(t("set.chk_dxf_overview", lang))
        self.chk_dxf_csv.setText(t("set.chk_dxf_csv", lang))
        self.chk_check_pdf.setText(t("set.chk_check_pdf", lang))
        self.chk_backup.setText(t("set.chk_backup", lang))

        # Settings: 4. Marking
        self.t_card_mark_content.setText(t("set.card_mark", lang))
        self.t_card_mark_sample.setText(t("set.card_mark_sample", lang))
        self.chk_mark.setText(t("set.chk_mark", lang))
        self.chk_mark_piece.setText(t("set.chk_mark_piece", lang))
        self.chk_mark_proj.setText(t("set.chk_mark_proj", lang))
        self.lbl_mark_proj.setText(t("set.mark_proj", lang))
        self.lbl_mark_custom.setText(t("set.mark_custom", lang))
        self.ed_mark_custom.setPlaceholderText(t("set.mark_custom_ph", lang))
        self.lbl_mark_h.setText(t("set.mark_height", lang))

        # Footer
        self.btn_out.setText(t("header.browse", lang))
        self.btn_out_open.setToolTip(t("header.open_folder", lang))
        self._update_tekla_warning()
        self._update_convert_btn_text()

    # ------------------------------------------------------------- settings sync
    def _apply_settings_to_ui(self):
        s = self.s

        def set_combo(cb: QComboBox, val):
            i = cb.findData(val)
            cb.setCurrentIndex(max(0, i))

        set_combo(self.cb_lang_set, s.language)
        set_combo(self.cb_standard, s.drawing_standard)
        set_combo(self.cb_material, s.material_mode)
        if not s.unfold_l:
            bm = "SKIP_MANUAL"
        elif s.bend_section_only:
            bm = "SECTION_ONLY"
        elif not s.apply_bend_deduction:
            bm = "UNFOLD_NO_BD"
        else:
            bm = "UNFOLD_BD"
        set_combo(self.cb_bend_mode, bm)
        set_combo(self.cb_method, s.bend_method)
        set_combo(self.cb_bendline, s.bend_line)
        set_combo(self.cb_sec_dim, s.section_dim_mode)
        self.chk_fl.setChecked(s.convert_fl)
        self.chk_l.setChecked(s.convert_l)
        self.chk_cut.setChecked(s.check_cut)
        self.sp_min_hole.setValue(s.check_hole_ratio)
        self.sp_min_edge.setValue(s.check_edge_ratio)
        self.chk_rfile.setChecked(s.radius_from_file)
        self.chk_recalc_ka.setChecked(s.recalc_ka)
        self.chk_backup.setChecked(s.backup)
        self.sp_radius.setValue(s.inner_radius)
        self.sp_k.setValue(s.k_factor)
        self.sp_n.setValue(s.t_factor)
        self.chk_over.setChecked(not s.separate_output)
        self.out_edit.setText(s.output_dir)
        self.chk_mark.setChecked(s.mark_enabled)
        self.chk_mark_piece.setChecked(s.mark_include_piece)
        self.chk_mark_proj.setChecked(s.mark_include_project)
        self.ed_mark_proj.setText(s.mark_project_name)
        self.ed_mark_custom.setText(s.mark_custom_text)
        self.sp_mark_h.setValue(s.mark_height)
        self._apply_format_buttons(s.output_format)
        set_combo(self.cb_dxf_geom, s.dxf_geometry_mode)
        set_combo(self.cb_dxf_cut_layer, s.dxf_cut_layer)
        set_combo(self.cb_dxf_layer, s.dxf_mark_layer)
        set_combo(self.cb_dxf_text, s.dxf_text_mode)
        set_combo(self.cb_dxf_name, s.dxf_name_mode)
        self.chk_dxf_name_mat.setChecked(s.dxf_name_include_material)
        self.chk_dxf_group_thk.setChecked(s.dxf_group_by_thickness)
        self.chk_dxf_overview.setChecked(s.dxf_export_overview)
        self.chk_bend_mark_angle.setChecked(s.bend_mark_angle)
        self.chk_bend_pdf.setChecked(s.export_bend_pdf)
        self.chk_check_pdf.setChecked(s.export_check_pdf)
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
        s.language = self.cb_lang_set.currentData() or s.language
        s.drawing_standard = self.cb_standard.currentData() or "AUTO"
        s.material_mode = self.cb_material.currentData()
        bm = self.cb_bend_mode.currentData()
        if bm == "SKIP_MANUAL":
            s.unfold_l, s.apply_bend_deduction, s.bend_section_only = False, True, False
        elif bm == "SECTION_ONLY":
            s.unfold_l, s.apply_bend_deduction, s.bend_section_only = True, True, True
        elif bm == "UNFOLD_NO_BD":
            s.unfold_l, s.apply_bend_deduction, s.bend_section_only = True, False, False
        else:
            s.unfold_l, s.apply_bend_deduction, s.bend_section_only = True, True, False
        s.bend_method = self.cb_method.currentData()
        s.bend_line = self.cb_bendline.currentData()
        s.section_dim_mode = self.cb_sec_dim.currentData()
        s.convert_fl = self.chk_fl.isChecked()
        s.convert_l = self.chk_l.isChecked()
        s.check_cut = self.chk_cut.isChecked()
        s.check_hole_ratio = round(self.sp_min_hole.value(), 2)
        s.check_edge_ratio = round(self.sp_min_edge.value(), 2)
        s.radius_from_file = self.chk_rfile.isChecked()
        s.recalc_ka = self.chk_recalc_ka.isChecked()
        s.backup = self.chk_backup.isChecked()
        s.inner_radius = self.sp_radius.value()
        s.k_factor = self.sp_k.value()
        s.t_factor = self.sp_n.value()
        s.separate_output = not self.chk_over.isChecked()
        s.output_dir = self.out_edit.text().strip()
        s.bend_mark_angle = self.chk_bend_mark_angle.isChecked()
        s.export_bend_pdf = self.chk_bend_pdf.isChecked()
        s.export_check_pdf = self.chk_check_pdf.isChecked()
        s.mark_enabled = self.chk_mark.isChecked()
        s.mark_include_piece = self.chk_mark_piece.isChecked()
        s.mark_include_project = self.chk_mark_proj.isChecked()
        s.mark_project_name = self.ed_mark_proj.text().strip()
        s.mark_custom_text = self.ed_mark_custom.text().strip()
        s.mark_height = self.sp_mark_h.value()
        s.output_format = self._current_fmt()
        s.dxf_geometry_mode = self.cb_dxf_geom.currentData() or "LINE_ARC"
        s.dxf_cut_layer = self.cb_dxf_cut_layer.currentData() or "0"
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

    def _ask_reset_settings(self):
        lang = self.s.language
        if ask_confirm(self.settings_dlg, t("dlg.reset_title", lang), t("dlg.reset_msg", lang), yes_text=t("dlg.yes", lang)):
            self._reset_settings()

    def _reset_settings(self):
        src = self.s.last_source_dir
        ovs = dict(self.s.overrides)
        lang = self.s.language
        self.s = core.Settings(
            last_source_dir=src, overrides=ovs, language=lang,
            window_geometry=self.s.window_geometry, split_sizes=self.s.split_sizes,
            tekla_skip=self.s.tekla_skip, deltas=self.s.deltas,
        )
        self._loading = True
        self._apply_settings_to_ui()
        self._retranslate_ui()
        self._loading = False
        self.s.save()
        self._on_setting_changed()

    def _clear_all_overrides(self):
        if not self.s.overrides:
            show_info(self.settings_dlg, t("dlg.clear_ov_title"), t("part.override_empty"))
            return
        if not ask_confirm(
            self.settings_dlg, t("dlg.clear_ov_title"),
            t("dlg.clear_ov_msg"),
            yes_text=t("dlg.yes"),
        ):
            return
        self.s.overrides.clear()
        self.s.deltas.clear()
        self.s.save()
        self.analyze(keep_selection=True)

    def _update_bend_controls(self):
        bm = self.cb_bend_mode.currentData()
        bd_on = bm == "UNFOLD_BD"
        method = self.cb_method.currentData()
        uses_r = method in ("DIN6935", "KFACTOR")
        has_method = bm in ("UNFOLD_BD", "SECTION_ONLY")     # üç görünüşte de köşenin nasıl çizileceğini belirler

        self.chk_rfile.setVisible(has_method and uses_r)
        self.chk_recalc_ka.setVisible(bd_on)
        for wdg, visible in (
            (self.cb_method, has_method),
            (self.sp_radius, has_method and uses_r and not self.chk_rfile.isChecked()),
            (self.sp_k, has_method and method == "KFACTOR"),
            (self.sp_n, has_method and method == "TFACTOR"),
        ):
            wdg.parentWidget().setVisible(visible)
        self.chk_bend_mark_angle.setEnabled(self.cb_bendline.currentData() != "NONE")
        self.lbl_bd_example.setVisible(bd_on)
        for sp in (self.sp_min_hole, self.sp_min_edge):
            sp.parentWidget().setVisible(self.chk_cut.isChecked())
        if bd_on:
            t_mm = 8.0
            bd, label = core.bend_deduction(t_mm, 1.5 * t_mm, self.s)
            self.lbl_bd_example.setText(
                f"8 mm, 110 + 60 L → BD <b>{bd:.1f} mm</b> → <b>{170 - bd:.1f} mm</b>"
                f"  ·  {label}"
            )

    def _update_mark_controls(self):
        on = self.chk_mark.isChecked()
        for title in (self.t_card_mark_content, self.t_card_mark_sample):
            title.setVisible(on)
        self.chk_mark_piece.parentWidget().setVisible(on)
        self.mark_sample.parentWidget().setVisible(on)
        self.ed_mark_proj.parentWidget().setVisible(self.chk_mark_proj.isChecked())

        lang = self.s.language
        folder = self.src_edit.text().strip() if hasattr(self, "src_edit") else ""
        auto_proj = core.detect_project_name(folder)
        if auto_proj:
            self.ed_mark_proj.setPlaceholderText(t("set.mark_proj_auto", lang, proj=auto_proj))
        else:
            self.ed_mark_proj.setPlaceholderText(t("set.mark_proj_ph", lang))

        if on:
            use_tr = self._current_fmt() in ("DXF", "BOTH")
            sample = core.build_mark_text(
                "PLK\\1", folder or "PROJE_ADI", self.s, core.PartOverride(), preserve_turkish=use_tr
            )
            self.mark_sample.set_sample(sample, self.s.mark_height, t("set.mark_empty_msg", lang))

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
        verb = t("footer.convert", self.s.language)
        self.btn_convert.setText(f"{verb} ({n})" if n else verb)
        self.btn_convert.setEnabled(n > 0)

    def _update_output_controls(self):
        fmt = self._current_fmt()
        has_dxf = fmt in ("DXF", "BOTH")
        has_nc1 = fmt in ("NC1", "BOTH")

        self.chk_over.setEnabled(has_nc1)
        if not has_nc1 and self.chk_over.isChecked():
            self.chk_over.blockSignals(True)
            self.chk_over.setChecked(False)
            self.chk_over.blockSignals(False)
        sep = not self.chk_over.isChecked()
        for wdg in (self.cb_dxf_geom, self.cb_dxf_cut_layer, self.lbl_dxf_geom, self.lbl_dxf_cut_layer,
                    self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name,
                    self.lbl_dxf_layer, self.lbl_dxf_text, self.lbl_dxf_name,
                    self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv):
            wdg.setEnabled(has_dxf)
        self.chk_dxf_name_mat.setEnabled(has_dxf and self.cb_dxf_name.currentData() != "SIMPLE")
        self.chk_dxf_display.setEnabled(has_dxf)

        lang = self.s.language
        if self.cb_dxf_name.currentData() == "SIMPLE":
            ex_name = "PLK_1.dxf"
        elif self.chk_dxf_name_mat.isChecked():
            ex_name = "PLK_1_MS_8mm_x2.dxf"
        else:
            ex_name = "PLK_1_8mm_x2.dxf"
        ex_key = "set.dxf_example_group" if self.chk_dxf_group_thk.isChecked() else "set.dxf_example_flat"
        self.lbl_dxf_name_example.setText(t(ex_key, lang, ex=ex_name))
        self.lbl_dxf_name_example.setVisible(has_dxf)

        sub_dir = default_output_folder(fmt, self.s.language)
        self.out_edit.setPlaceholderText(
            t("footer.auto_placeholder", lang, sub=sub_dir) if sep else t("footer.over_placeholder", lang)
        )
        self.out_edit.setEnabled(sep)
        self.btn_out.setEnabled(sep)
        self.chk_backup.setVisible(not sep)
        self._update_convert_btn_text()

    def _output_dir(self) -> str | None:
        fmt = self._current_fmt()
        if fmt != "DXF" and self.chk_over.isChecked():
            return None
        txt = self.out_edit.text().strip()
        if txt:
            return txt
        src = self.src_edit.text().strip()
        if not src:
            return None
        sub_dir = default_output_folder(fmt, self.s.language)
        return os.path.join(src, sub_dir)

    # ------------------------------------------------------------- actions
    def browse_source(self):
        start = self.src_edit.text().strip()
        if not os.path.isdir(start):
            start = next((d for d in DEFAULT_DIRS if os.path.isdir(d)), os.path.expanduser("~"))
        d = QFileDialog.getExistingDirectory(self, t("dlg.pick_source", self.s.language), start)
        if d:
            self.src_edit.setText(os.path.normpath(d))
            self.analyze()

    def browse_output(self):
        start = self._output_dir() or self.src_edit.text().strip()
        d = QFileDialog.getExistingDirectory(self, t("dlg.pick_output", self.s.language), start)
        if d:
            self.out_edit.setText(os.path.normpath(d))
            self._on_setting_changed()

    def load_qty_report(self, path: str = ""):
        """Tekla rapor çıktısındaki adetleri yüklü parçalara uygular."""
        lang = self.s.language
        title = t("qty.title", lang)
        if path and is_folder_link(path):
            self.src_edit.setText(os.path.dirname(os.path.abspath(path)))
            # Başka projeden kalan sabit klasöre yazmasın: çıktı model klasöründe, plakaların yanında kalır
            self.out_edit.clear()
            self.analyze()
            return
        if not self.results:
            show_info(self, title, t("qty.no_parts", lang))
            return
        if not path:
            src = self.src_edit.text().strip()
            reports = os.path.join(os.path.dirname(os.path.normpath(src)), "Reports")
            path, _ = QFileDialog.getOpenFileName(
                self, t("qty.pick", lang), reports if os.path.isdir(reports) else src,
                f"{t('qty.filter', lang)} (*.lyta *.xsr *.txt);;* (*)",
            )
            if not path:
                return
        # Poz numaraları projeler arasında tekrar eder: başka modelin listesi sessizce uygulanmasın
        rep_dir = os.path.dirname(os.path.abspath(path))
        if os.path.basename(rep_dir).lower() == "reports":
            model = os.path.normcase(os.path.dirname(rep_dir)) + os.sep
            src = self.src_edit.text().strip()
            if not os.path.normcase(os.path.abspath(src) + os.sep).startswith(model) and not ask_confirm(
                self, title, t("qty.other_model", lang, path=path, src=src)
            ):
                return
        try:
            rep = read_qty_report(path, {norm_mark(r.piece) for r in self.results if r.piece})
        except OSError as ex:
            show_warn(self, title, str(ex))
            return
        if rep.error == "assembly" or not rep.quantities:
            show_warn(self, title, t("qty.assembly" if rep.error == "assembly" else "qty.none", lang))
            return
        # Liste ne kesileceğini kendisi söyler; revizyon farkıyla üst üste binmesin
        if clear_delta(self.s, self.src_edit.text().strip()):
            self._delta_note = "cmp.bar_report"
            self.analyze(keep_selection=True)
        changed = same = 0
        missing: list[str] = []
        mismatch: list[str] = []
        for r in self.results:
            mark = norm_mark(r.piece)
            if mark not in rep.quantities:
                missing.append(r.piece or r.filename)
                continue
            new_qty = rep.quantities[mark]
            if not all(profile_matches(row, r.profile) for row in rep.rows[mark]):
                mismatch.append(r.piece)
            if new_qty == core.parse_qty_int(r.qty, default=1):
                same += 1
                continue
            self.log(f"  {r.piece}: {r.qty} → {new_qty}")
            orig_qty = core.parse_qty_int(r.qty_orig, default=1)
            ov = replace(r.override, qty=None if new_qty == orig_qty and new_qty > 0 else new_qty)
            self.s.set_override(r.path, ov)
            changed += 1
        self.s.save()
        self.analyze(keep_selection=True)
        msg = t("qty.done", lang, n=changed, same=same)
        self.log(f"{title}: {os.path.basename(path)}  ·  {msg}")
        for key, names in (("qty.missing", missing), ("qty.profile", mismatch), ("qty.stale", sorted(rep.stale))):
            if names:
                msg += f"\n\n{t(key, lang)}:\n{', '.join(names)}"
        (show_warn if mismatch or rep.stale else show_info)(self, title, msg)

    def open_external(self, path: str):
        """Tekla'nın açtığı .lyta dosyasını bu pencerede uygular."""
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()
        if path:
            self.load_qty_report(path)

    def _open_dir(self, path: str):
        if path and os.path.isdir(path):
            os.startfile(path)
        else:
            show_info(
                self,
                t("dlg.folder_missing_title", self.s.language),
                t("dlg.folder_missing_msg", self.s.language, path=path),
            )

    def analyze(self, keep_selection: bool = False):
        self._reanalyze_timer.stop()
        folder = self.src_edit.text().strip()
        sel_paths = [r.path for r in self._selected_results()] if keep_selection else []
        self.results = []
        if not keep_selection:
            self.written = {}
        if not os.path.isdir(folder):
            self._fill_table()
            if folder:
                self.log(t("log.bad_folder", self.s.language, path=folder))
                self.lbl_empty.setText(t("log.bad_folder", self.s.language, path=folder))
            return
        if os.path.normcase(folder) != os.path.normcase(self.s.last_source_dir):
            self._delta_note = ""
        self.s.last_source_dir = folder
        delta = active_delta(self.s, folder)
        if delta and delta.get("stamp") != folder_stamp(folder):
            clear_delta(self.s, folder)
            self.s.save()
            self._delta_note = "cmp.bar_stale"
        files = core.list_nc1(folder)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for p in files:
                try:
                    self.results.append(self.engine.analyze_file(p))
                except Exception as ex:
                    self.results.append(core.PartResult(os.path.basename(p), p, core.KIND_ERROR, note=str(ex)))
        finally:
            QApplication.restoreOverrideCursor()
        saved = (active_delta(self.s, folder) or {}).get("saved") or {}
        for r in self.results:
            before = saved.get(core.config._norm_key(r.path))
            if before and before.get("include", True) and not r.override.include:
                r.note = t("cmp.not_needed", self.s.language)
        self._twins = {
            r.path: ", ".join(x.piece for x in g if x is not r) for g in duplicate_groups(self.results) for r in g
        }
        self._fill_table(keep_paths=sel_paths)
        self._update_delta_bar()
        self._update_mark_controls()
        counts = self._counts()
        warn_cnt = sum(1 for r in self.results if r.warnings)
        self.log(t(
            "log.scan",
            self.s.language,
            path=folder,
            n=len(files),
            plate=counts[core.KIND_PLATE],
            bent=counts[core.KIND_BENT],
            warn=warn_cnt,
            manual=counts[core.KIND_MANUAL],
            skip=counts[core.KIND_SKIP],
        ))

    def _counts(self) -> dict:
        d = {k: 0 for k in KIND_COLORS}
        for r in self.results:
            d[r.kind] += 1
        return d


    def convert(self):
        lang = self.s.language
        todo = [r for r in self.results if r.kind in (core.KIND_PLATE, core.KIND_BENT)]
        if not todo:
            show_info(self, t("dlg.no_parts_title", lang), t("dlg.no_parts_msg", lang))
            return
        out_dir = self._output_dir()
        self._read_settings_from_ui()
        fmt = self.s.output_format if self.s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
        src_dir = self.src_edit.text().strip()
        if out_dir is None and fmt in ("NC1", "BOTH"):
            changed = sum(1 for r in todo if r.needs_write)
            if not ask_confirm(
                self,
                t("dlg.overwrite_title", lang),
                t("dlg.overwrite_backup" if self.s.backup else "dlg.overwrite_nobackup", lang, n=changed),
                yes_text=t("dlg.overwrite_yes", lang),
            ):
                return
        elif out_dir is not None and fmt in ("NC1", "BOTH") and os.path.abspath(out_dir) == os.path.abspath(src_dir):
            show_warn(self, t("dlg.invalid_out_title", lang), t("dlg.invalid_out_msg", lang))
            return

        self.s.save()
        self.engine.settings = self.s
        self.btn_convert.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setMaximum(len(todo))

        def _on_progress(idx, _total, part_res, targets, exc):
            self.written[part_res.path] = targets if exc is None else "HATA"
            self.progress.setValue(idx)
            QApplication.processEvents()

        report = self.engine.convert(
            self.results,
            source_dir=src_dir,
            output_dir=out_dir,
            on_progress=_on_progress,
            on_log=self.log,
        )

        self.progress.setVisible(False)
        self.btn_convert.setEnabled(True)
        self._fill_table(keep_selection=True)

        counts = report.counts
        open_folder = out_dir or src_dir
        dlg = ConvertSummaryDialog(
            self,
            ok=report.ok,
            errors=[f"{os.path.basename(p)}: {msg}" for p, msg in report.errors.items()],
            plate_cnt=counts[core.KIND_PLATE],
            bent_cnt=counts[core.KIND_BENT],
            manual_cnt=counts[core.KIND_MANUAL],
            skip_cnt=counts[core.KIND_SKIP],
            out_dir=out_dir,
            backup=self.s.backup and fmt in ("NC1", "BOTH"),
            csv_path=report.csv_path,
            pdf_path=report.pdf_path,
            pdf_pages=report.pdf_pages,
            overview_path=report.overview_path,
            summary_path=report.summary_path,
            check_path=report.check_path,
            make_package=(lambda: self.engine.build_package(report, todo, src_dir)) if report.ok else None,
        )
        dlg.exec()
        if dlg.open_requested and open_folder:
            self._open_dir(open_folder)

    # ------------------------------------------------------------- table fill
    def _fill_table(self, keep_selection: bool = False, keep_paths: list[str] | None = None):
        if keep_paths is None:
            keep_paths = [r.path for r in self._selected_results()] if keep_selection else []
        keep_set = set(keep_paths)

        has_dir = os.path.isdir(self.src_edit.text().strip())
        self.lbl_empty.setText(t("empty.no_files" if has_dir else "empty.pick", self.s.language))
        self.body.setCurrentIndex(1 if self.results else 0)
        self.footer.setVisible(bool(self.results))
        self.btn_qty.setEnabled(bool(self.results))
        self.btn_cmp.setEnabled(bool(self.results))

        self.table.blockSignals(True)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.results))
        bold = QFont("Segoe UI", 9)
        bold.setBold(True)
        for row, r in enumerate(self.results):
            color = KIND_COLORS[r.kind]
            kind_txt = t(f"kind.{r.kind}", self.s.language)
            status = self.written.get(r.path)
            badge = True
            if status == "HATA":
                st_txt, st_col, st_tip = "✗", C["error"], t("tip.write_error", self.s.language)
            elif status:
                st_txt, st_col, st_tip = "✓", C["ok"], t("tip.written", self.s.language)
            elif r.warnings:
                st_txt, st_col, st_tip = "!", C["warn"], r.warnings[0]
            elif not r.override.is_default():
                st_txt, st_col, st_tip = "✎", C["accent"], t("tip.override", self.s.language)
            else:
                st_txt, st_col, st_tip = "", color, t("tip.ready", self.s.language)
                badge = False

            it0 = NumItem("", " ✎✓!✗".index(st_txt or " "))
            it0.setData(THUMB_ROLE, (preview_geometry(r), color))
            it0.setData(BADGE_ROLE, (st_txt, st_col) if badge else None)
            it0.setData(Qt.UserRole, row)
            it0.setToolTip(st_tip)
            qty_num = core.parse_qty_int(r.qty, default=0)
            qty_item = NumItem(r.qty, float(qty_num))
            qty_item.setTextAlignment(Qt.AlignCenter)
            if r.override.qty is not None:
                qty_item.setFont(bold)
                if qty_num <= 0:
                    qty_item.setForeground(QColor(C["manual"]))
                    qty_item.setToolTip(t("tip.qty_zero", self.s.language, orig=r.qty_orig or "1"))
                else:
                    qty_item.setForeground(QColor(C["accent"]))
                    qty_item.setToolTip(t("tip.qty_changed", self.s.language, orig=r.qty_orig or "1"))
            else:
                qty_item.setToolTip(t("col.qty_tooltip", self.s.language))

            cells = [
                it0,
                PieceItem(r.piece or r.filename),
                QTableWidgetItem(kind_txt),
                NumItem(core.fmt_thk(r.thickness) if r.thickness else "", r.thickness),
                NumItem(r.size_text, r.length * r.width),
                QTableWidgetItem(
                    f"{r.material_new} ({r.material_old})" if r.material_new and r.material_new != r.material_old
                    else r.material_old
                ),
                qty_item,
                QTableWidgetItem(self._note_text(r)),
            ]
            cells[1].setToolTip(r.filename)
            cells[2].setForeground(QColor(color))
            cells[2].setToolTip(r.profile)
            cells[NOTE_COL].setToolTip(r.note)
            if r.warnings:
                cells[NOTE_COL].setForeground(QColor(C["warn"]))
            if r.kind == core.KIND_SKIP:
                for idx_c, c in enumerate(cells[1:], 1):
                    if idx_c == 2:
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
        has_notes = any(self._note_text(r) for r in self.results)
        self.table.setColumnHidden(NOTE_COL, not has_notes)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(has_notes)
        hh.setSectionResizeMode(1, QHeaderView.Interactive if has_notes else QHeaderView.Stretch)
        if has_notes:
            self.table.setColumnWidth(1, 90)

        c = self._counts()
        warn_cnt = sum(1 for r in self.results if r.warnings)
        self.chip_total.set(len(self.results))
        self.chip_plate.set(c[core.KIND_PLATE])
        self.chip_bent.set(c[core.KIND_BENT])
        self.chip_warn.set(warn_cnt)
        self.chip_manual.set(c[core.KIND_MANUAL] + c[core.KIND_ERROR])
        self.chip_skip.set(c[core.KIND_SKIP])
        # Listeyi daraltmayan (0 veya tümü olan) filtreler gösterilmez; uyarılar her zaman görünür
        total = len(self.results)
        for kind, chip in self._chips_by_filter.items():
            n = chip.count()
            must = kind in ("WARN", core.KIND_MANUAL)
            chip.setVisible(kind is not None and n > 0 and (must or n < total))
        self.chip_total.setVisible(any(not ch.isHidden() for k, ch in self._chips_by_filter.items() if k is not None))
        if self.filter_kind is not None and self._chips_by_filter[self.filter_kind].isHidden():
            self._set_filter(None)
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
        self._update_table_info()
        self._show_preview(self._selected_results())

    @staticmethod
    def _note_text(r: core.PartResult) -> str:
        """Yalnızca kullanıcının bilmesi gereken not: uyarılar ve parçanın neden dönüştürülmediği."""
        if r.warnings:
            return " · ".join(r.warnings)
        return "" if r.kind in (core.KIND_PLATE, core.KIND_BENT) else r.note

    def _set_filter(self, kind):
        self.filter_kind = kind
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
        self._update_table_info()

    def _update_table_info(self):
        """Tablonun altındaki toplam: birden çok parça seçiliyse seçilenler, değilse görünenler."""
        lang = self.s.language
        visible = [
            self.results[self.table.item(row, 0).data(Qt.UserRole)]
            for row in range(self.table.rowCount()) if not self.table.isRowHidden(row)
        ]
        paths = {r.path for r in self._selected_results()}
        sel = [r for r in visible if r.path in paths]
        shown = sel if len(sel) > 1 else visible
        todo = [r for r in shown if r.kind in (core.KIND_PLATE, core.KIND_BENT)]
        total = sum(core.parse_qty_int(r.qty, default=0) for r in todo)
        self.lbl_table_info.setText(
            t("table.sum_sel" if len(sel) > 1 else "table.sum", lang, n=len(todo), qty=total)
        )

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
        self._update_table_info()
        self._show_preview(self._selected_results())

    def _show_preview(self, sel: list[core.PartResult]):
        if not sel:
            self.preview.set_part(None)
            self.pv_title.setText("")
            self.sec_dim_bar.setVisible(False)
            self.pv_details.setVisible(False)
            self._populate_override_card([])
            return

        r = sel[0]
        lang = self.s.language
        dim_mode = self.s.section_dim_mode
        vec_pv = self.s.output_format in ("DXF", "BOTH") and self.s.dxf_text_mode == "VECTOR"
        self.sec_dim_bar.setVisible(r.kind == core.KIND_BENT and bool(r.bend_info))
        self.btn_sec_outer.setChecked(dim_mode != "INNER")
        self.btn_sec_inner.setChecked(dim_mode == "INNER")
        self.preview.set_part(r, vector_preview=vec_pv, dim_mode=dim_mode, lang=lang)
        title = f"{r.piece or r.filename}  ·  {r.profile}" if r.profile else r.piece or r.filename
        if len(sel) > 1:
            title = f"{title}  {t('part.more_parts', lang, n=len(sel) - 1)}"
        self.pv_title.setText(title)

        rows: list[tuple[str, str]] = []
        for w_txt in r.warnings:
            rows.append((
                f"<span style='color:{C['warn']}; font-weight:600'>{t('part.det_warn', lang)}</span>",
                f"<span style='color:#92400e; font-weight:600'>{w_txt}</span>",
            ))
        if r.bend_info:
            bi = r.bend_info
            if bi.get("source") == "KA":
                bends_list = bi.get("bends") or []
                ka_src_lbl = (
                    t("part.det_ka_nobd", lang, n=len(bends_list))
                    if bi.get("bd_zero")
                    else bi["bd_label"]
                    if bi.get("bd_changed")
                    else t("part.det_ka_tekla", lang, n=len(bends_list))
                )
                rows.append((
                    t("part.det_cut_size", lang),
                    f"<b>{r.size_text} mm</b>, t = {core.fmt_thk(bi['t'])} mm  "
                    f"<span style='color:{C['muted']}'>({ka_src_lbl})</span>",
                ))
                bd_src = bi.get("bd_source", t("core.src_global", lang))
                if bi.get("bd_zero"):
                    ka_bd_txt = f"<b style='color:{C['manual']}'>{t('part.det_bd_off_ka', lang)}</b> — {t('part.det_bd_off_ka_desc', lang, src=bd_src)}"
                elif bi.get("bd_changed"):
                    ka_bd_txt = f"{bi['bd']:g} mm  ({bi['bd_label']}, {bd_src})"
                else:
                    ka_bd_txt = t("part.det_bd_tekla_desc", lang, bd=f"{bi.get('bd', 0):g}", src=bd_src)
                rows.append((t("part.det_bd", lang), ka_bd_txt))
                up_w, dn_w = t("part.dir_up", lang), t("part.dir_down", lang)
                for idx, b in enumerate(bends_list, 1):
                    if abs(b.x1 - b.x2) < 0.5:
                        axis_txt = f"x = {core.fmt_mm(b.x1)} mm"
                    elif abs(b.y1 - b.y2) < 0.5:
                        axis_txt = f"y = {core.fmt_mm(b.y1)} mm"
                    else:
                        axis_txt = f"({core.fmt_mm(b.x1)}, {core.fmt_mm(b.y1)}) → ({core.fmt_mm(b.x2)}, {core.fmt_mm(b.y2)})"
                    k_lbl = t("part.det_bend_idx", lang, i=idx) if len(bends_list) > 1 else t("part.det_bend", lang)
                    ic_val = core.format_angle_val(max(0.0, 180.0 - abs(b.angle)))
                    b_lbl = core.format_bend_label(
                        b.angle, style="ui_long", radius=b.radius, up_word=up_w, down_word=dn_w
                    )
                    rows.append((
                        k_lbl,
                        f"{axis_txt} · <b>{b_lbl}</b> · {t('part.det_inner_angle', lang)}: <b>{ic_val}°</b>",
                    ))
            else:
                bd_is_zero = abs(float(bi["bd"])) < 1e-6
                bd_txt = (
                    f"<b style='color:{C['manual']}'>{t('part.det_bd_off_ka', lang)}</b> — {t('part.det_bd_off_l_desc', lang, src=bi['bd_source'])}"
                    if bd_is_zero
                    else f"{bi['bd']:g} mm  ({bi['bd_label']}, {bi['bd_source']})"
                )
                rows.append((t("part.det_bd", lang), bd_txt))
        if self.preview.geo and self.preview.geo["holes"]:
            rows.append((t("part.det_holes", lang), self._hole_text(self.preview.geo["holes"])))
        if r.path in self._twins:
            rows.append((t("part.det_twin", lang), self._twins[r.path]))
        if r.mark_info:
            m_disp = (
                r.mark_info.get("dxf_text") or r.mark_info["text"]
                if self.s.output_format in ("DXF", "BOTH")
                else r.mark_info["text"]
            )
            rows.append((t("part.det_mark", lang), f"<b>{m_disp}</b> ({r.mark_info['height']} mm)"))
        if r.note and r.kind not in (core.KIND_PLATE, core.KIND_BENT) and self.preview.geo:
            rows.append((t("part.det_status", lang), r.note))
        st = self.written.get(r.path)
        if st:
            st_txt = t("part.det_err", lang) if st == "HATA" else (", ".join(st) if isinstance(st, list) else str(st))
            rows.append((t("part.det_output", lang), st_txt))

        html = "<table cellspacing='0' cellpadding='1'>" + "".join(
            f"<tr><td style='color:{C['muted']}; padding-right:12px; vertical-align:top'>{k}</td><td>{v}</td></tr>"
            for k, v in rows
        ) + "</table>"
        self.pv_details.setText(html)
        self.pv_details.setVisible(bool(rows))
        self._populate_override_card(sel)

    @staticmethod
    def _hole_text(holes) -> str:
        """2 × Ø18 · 1 × Ø18×40 (oval: çap × toplam boy)."""
        groups: dict[tuple[float, float], int] = {}
        for h in holes:
            ext = (h.ex ** 2 + h.ey ** 2) ** 0.5
            key = (round(h.d, 2), round(h.d + ext, 1) if ext > 1e-6 else 0.0)
            groups[key] = groups.get(key, 0) + 1
        return " · ".join(
            f"<b>{n} × Ø{d:g}{f'×{length:g}' if length else ''}</b>" for (d, length), n in sorted(groups.items())
        )

    def _show_general_values(self, sel: list[core.PartResult]):
        """'Genel ayar' seçeneğinin yanında o parçada gerçekte uygulanan değeri yazar."""
        lang = self.s.language

        def common(vals):
            vals = set(vals)
            return vals.pop() if len(vals) == 1 else ""

        use_dxf = self.s.output_format in ("DXF", "BOTH")
        mark = t("part.general_off", lang) if not self.s.mark_enabled else common(
            ((r.mark_info.get("dxf_text") if use_dxf else "") or r.mark_info["text"]) if r.mark_info else "" for r in sel
        )
        bd = common(f"{float(r.bend_info['bd']):g} mm" if r.bend_info and "bd" in r.bend_info else "" for r in sel)
        for cb, data, key, val, is_general in (
            (self.ov_mat, None, "part.override_mat_global",
             common(r.material_new or r.material_old for r in sel), all(r.override.material is None for r in sel)),
            (self.ov_mark_mode, "GLOBAL", "part.override_mark_global",
             mark, all(r.override.mark_text is None for r in sel)),
            (self.ov_bd_mode, "GLOBAL", "part.override_bd_global",
             bd, all(r.override.bd_mm is None for r in sel)),
        ):
            txt = t(key, lang)
            cb.setItemText(cb.findData(data), f"{txt}: {val}" if val and is_general else txt)

    # ------------------------------------------------------------- part overrides
    def _populate_override_card(self, sel: list[core.PartResult]):
        self._loading_part = True
        try:
            lang = self.s.language
            has_sel = bool(sel)
            # Dönüştürülemeyen profillerde ayar gösterilmez; kullanıcının kapattığı parça geri açılabilmelidir
            self.ov_card.setVisible(any(
                r.kind not in (core.KIND_SKIP, core.KIND_ERROR) or not r.override.is_default() for r in sel
            ))
            if not has_sel:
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

            self.ov_title.setVisible(len(sel) > 1)
            if len(sel) > 1:
                self.ov_title.setText(t("part.override_multi", lang, n=len(sel)))

            ovs = [r.override for r in sel]
            all_bent_any = all(r.kind == core.KIND_BENT for r in sel)
            all_l_bent = all(
                r.kind == core.KIND_BENT and (r.bend_info or {}).get("source", "L") == "L"
                for r in sel
            )

            self.ov_include.setChecked(all(o.include for o in ovs))
            self.ov_flip.setEnabled(all_l_bent)
            self.ov_flip.setVisible(all_l_bent)
            self.ov_form.setRowVisible(self.ov_bd_row, all_bent_any)
            self.ov_flip.setChecked(all_l_bent and all(o.flip for o in ovs))

            self.ov_qty.setEnabled(all(r.kind != core.KIND_ERROR for r in sel))
            cur_qtys = [core.parse_qty_int(r.qty, default=0) for r in sel]
            self.ov_qty.setValue(max(0, cur_qtys[0]))
            if len(sel) == 1:
                orig_s = sel[0].qty_orig or "1"
                self.ov_qty_orig_lbl.setText(
                    t("part.qty_orig_lbl", lang, orig=orig_s) if sel[0].override.qty is not None else ""
                )
            else:
                self.ov_qty_orig_lbl.setText(t("part.qty_multi_lbl", lang, n=len(sel)))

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
            self.ov_bd_spin.setVisible(self.ov_bd_mode.currentData() == "MANUAL")
            self._show_general_values(sel)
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
        self.ov_bd_spin.setVisible(manual)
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

    def _set_included(self, on: bool):
        for r in self._selected_results():
            ov = replace(r.override, include=on)
            if on and ov.qty is not None and ov.qty <= 0:
                ov = replace(ov, qty=None)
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
        sel = self._selected_results()
        off = [x for x in sel if not x.override.include or (x.override.qty is not None and x.override.qty <= 0)]
        if any(x.kind in (core.KIND_PLATE, core.KIND_BENT) for x in sel):
            m.addAction(QAction(t("menu.exclude", self.s.language), self, triggered=lambda: self._set_included(False)))
        if off:
            m.addAction(QAction(t("menu.include", self.s.language), self, triggered=lambda: self._set_included(True)))
        if any(not x.override.is_default() for x in sel):
            m.addAction(QAction(t("menu.reset", self.s.language), self, triggered=self._reset_selected_overrides))
        if not m.isEmpty():
            m.addSeparator()
        a1 = QAction(t("menu.open_source", self.s.language), self, triggered=lambda: self._open_selected(source=True))
        a2 = QAction(
            t("menu.show_source", self.s.language),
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
                    m.addAction(QAction(t("menu.open_output", self.s.language, name=bn), self, triggered=lambda _=False, p=op: os.startfile(p)))
                else:
                    m.addAction(QAction(t("menu.open_output", self.s.language, name=bn), self, triggered=lambda _=False, p=op: subprocess.Popen(["notepad", p])))
            m.addAction(
                QAction(
                    t("menu.show_output", self.s.language),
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
                    if os.path.isdir(p) or p.lower().endswith((".nc1", ".xsr", ".lyta")):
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
                if os.path.isfile(p) and p.lower().endswith((".xsr", ".lyta")):
                    e.acceptProposedAction()
                    QTimer.singleShot(0, lambda: self.load_qty_report(p))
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
        self.s.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        if self.results:
            self.s.split_sizes = self.split.sizes()
        self.s.save()
        self.about_page.shutdown()
        super().closeEvent(e)


def main():
    refresh_file_association()
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ADLMedia.Lyta.App")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    report = next((os.path.abspath(a) for a in sys.argv[1:] if a.lower().endswith((".lyta", ".xsr"))), "")
    pipe = f"Lyta-{os.environ.get('USERNAME', '')}"
    if report:
        # Lyta zaten açıksa listeyi ona devret
        sock = QLocalSocket()
        sock.connectToServer(pipe)
        if sock.waitForConnected(500):
            if sys.platform == "win32":
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
            sock.write(report.encode("utf-8"))
            sock.waitForBytesWritten(2000)
            sock.disconnectFromServer()
            return
    app.setStyle("Fusion")
    apply_light_palette(app)
    app.setStyleSheet(build_qss())
    app.setWindowIcon(app_icon())
    try:
        folder_link = report if report and is_folder_link(report) else ""
        w = MainWindow(folder_link)
    except Exception:
        QMessageBox.critical(None, APP_NAME, traceback.format_exc())
        raise
    server = QLocalServer(app)

    def _incoming():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForDisconnected(2000)
        path = bytes(conn.readAll()).decode("utf-8", "replace")
        conn.deleteLater()
        QTimer.singleShot(0, lambda: w.open_external(path))

    server.newConnection.connect(_incoming)
    server.listen(pipe)
    w.show()
    if getattr(sys, "frozen", False):
        QTimer.singleShot(5000, lambda: remove_leftovers(sys.executable))
    if report and not folder_link:
        QTimer.singleShot(0, lambda: w.open_external(report))
    code = app.exec()
    if w.restart_exe:
        server.close()
        # Tek dosyalı exe'nin yeni süreci eskisinin geçici klasörünü kullanmasın
        subprocess.Popen([w.restart_exe], env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    sys.exit(code)
