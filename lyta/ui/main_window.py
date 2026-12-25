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

from PySide6.QtCore import Qt, QItemSelectionModel, QTimer
from PySide6.QtGui import QAction, QColor, QFont
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from lyta import APP_NAME, APP_SHORT, APP_VERSION, core
from lyta.engine import LytaEngine
from lyta.engine.pipeline import default_output_folder
from lyta.tekla_install import refresh_file_association
from lyta.i18n import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, set_language, t
from lyta.core.qty_report import is_folder_link, norm_mark, profile_matches, read_qty_report
from lyta.ui.dialogs import ConvertSummaryDialog, ask_confirm, show_info, show_warn
from lyta.ui.pages import AboutPage, TeklaPage
from lyta.ui.theme import C, KIND_COLORS, app_icon, apply_light_palette, build_qss
from lyta.ui.widgets import COLS, QTY_COL, NumItem, PartPreview, QtyDelegate, StatChip, card, hint

DEFAULT_DIRS: list[str] = []


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = core.Settings.load()
        set_language(self.s.language)
        self.engine = LytaEngine(self.s)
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
        self._retranslate_ui()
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
            self.log(t("log.start_hint", self.s.language))

    # ------------------------------------------------------------- header
    def _build_header(self) -> QWidget:
        w = QFrame()
        w.setObjectName("Header")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(10)

        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(32, 32))
        lay.addWidget(icon)
        tbox = QVBoxLayout()
        tbox.setSpacing(0)
        t_lbl = QLabel(APP_NAME)
        t_lbl.setObjectName("AppTitle")
        self.lbl_app_sub = QLabel(t("app.subtitle"))
        self.lbl_app_sub.setObjectName("AppSub")
        tbox.addWidget(t_lbl)
        tbox.addWidget(self.lbl_app_sub)
        lay.addLayout(tbox)
        lay.addSpacing(20)

        self.lbl_src_folder = QLabel(t("header.source_folder"))
        self.lbl_src_folder.setStyleSheet("color:#a9b4c8;")
        lay.addWidget(self.lbl_src_folder)
        self.src_edit = QLineEdit()
        self.src_edit.setPlaceholderText(t("header.source_placeholder"))
        self.src_edit.returnPressed.connect(self.analyze)
        lay.addWidget(self.src_edit, 1)
        self.btn_src_browse = QPushButton(t("header.browse"))
        self.btn_src_browse.clicked.connect(self.browse_source)
        self.btn_src_refresh = QPushButton(t("header.refresh"))
        self.btn_src_refresh.clicked.connect(self.analyze)
        self.btn_src_open = QPushButton(t("header.open_folder"))
        self.btn_src_open.clicked.connect(lambda: self._open_dir(self.src_edit.text().strip()))
        self.btn_qty = QPushButton(t("qty.btn"))
        self.btn_qty.setToolTip(t("qty.tip"))
        self.btn_qty.clicked.connect(lambda: self.load_qty_report())
        for b in (self.btn_src_browse, self.btn_src_refresh, self.btn_src_open, self.btn_qty):
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)

        lay.addSpacing(6)
        self.lbl_std_badge = QLabel("ISO/DIN")
        self.lbl_std_badge.setObjectName("StdBadge")
        self.lbl_std_badge.setToolTip(t("header.std_tooltip"))
        lay.addWidget(self.lbl_std_badge)

        self.cb_lang_hdr = QComboBox()
        self.cb_lang_hdr.setObjectName("LangCombo")
        self.cb_lang_hdr.setToolTip(t("header.lang_tooltip"))
        self.cb_lang_hdr.setCursor(Qt.PointingHandCursor)
        for code in SUPPORTED_LANGUAGES:
            self.cb_lang_hdr.addItem(f"{code.upper()} · {LANGUAGE_NAMES[code]}", code)
        self.cb_lang_hdr.currentIndexChanged.connect(self._on_header_lang_changed)
        lay.addWidget(self.cb_lang_hdr)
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
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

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
        self.about_page = AboutPage()
        self.tabs.addTab(self.about_page, t("tab.about"))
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

        # Kompakt 2 sütunlu parça bazlı ayarlar kartı
        self.ov_card, ov_lay, self.ov_title = card(t("part.override_title"))
        ov_lay.setContentsMargins(12, 7, 12, 7)
        ov_lay.setSpacing(6)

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

        ov_form = QFormLayout()
        ov_form.setHorizontalSpacing(8)
        ov_form.setVerticalSpacing(5)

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

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(inner)
        inner.setStyleSheet(f"background: {C['panel']};")
        return sa

    def _build_settings_tab(self) -> QWidget:
        wrap = QWidget()
        wlay = QVBoxLayout(wrap)
        wlay.setContentsMargins(10, 4, 10, 8)
        wlay.setSpacing(4)

        self.sub_tabs = QTabWidget()
        self.sub_tabs.setObjectName("SubTabs")
        self.sub_tabs.setDocumentMode(True)

        def _make_scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
            pg = QWidget()
            pg.setStyleSheet(f"background: {C['panel']};")
            pl = QVBoxLayout(pg)
            pl.setContentsMargins(4, 8, 6, 10)
            pl.setSpacing(10)
            sa = QScrollArea()
            sa.setWidgetResizable(True)
            sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sa.setWidget(pg)
            return sa, pl

        # --- Alt sekme 1: Genel & Standart ---
        pg_gen, l_gen = _make_scroll_page()

        c_loc, l_loc, self.t_card_locale = card(t("set.card_locale"))
        loc_form = QFormLayout()
        loc_form.setLabelAlignment(Qt.AlignLeft)
        loc_form.setHorizontalSpacing(14)
        loc_form.setVerticalSpacing(8)

        self.cb_lang_set = QComboBox()
        for code in SUPPORTED_LANGUAGES:
            self.cb_lang_set.addItem(f"{LANGUAGE_NAMES[code]} ({code.upper()})", code)
        self.lbl_lang_set = QLabel(t("set.language"))
        loc_form.addRow(self.lbl_lang_set, self.cb_lang_set)

        self.cb_standard = QComboBox()
        self.cb_standard.addItem(t("set.std_auto"), "AUTO")
        self.cb_standard.addItem(t("set.std_iso"), "ISO_DIN")
        self.cb_standard.addItem(t("set.std_asme"), "ASME")
        self.lbl_standard = QLabel(t("set.standard"))
        loc_form.addRow(self.lbl_standard, self.cb_standard)

        self.cb_unit = QComboBox()
        self.cb_unit.addItem(t("set.unit_mm"), "MM")
        self.cb_unit.addItem(t("set.unit_inch_soon"), "INCH")
        # 3. aşama Imperial: seçenek görünür ama henüz metrik kilitli
        model_u = self.cb_unit.model()
        if model_u and hasattr(model_u, "item"):
            it_in = model_u.item(1)
            if it_in:
                it_in.setEnabled(False)
        self.lbl_unit = QLabel(t("set.unit"))
        loc_form.addRow(self.lbl_unit, self.cb_unit)

        l_loc.addLayout(loc_form)
        self.lbl_std_hint = hint(t("set.std_hint"))
        l_loc.addWidget(self.lbl_std_hint)
        l_gen.addWidget(c_loc)

        c1, l1, self.t_card_material = card(t("set.card_material"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.cb_material = QComboBox()
        for key, k_tr in (
            ("AUTO", "set.mat_auto"),
            ("MS", "set.mat_ms"),
            ("SS", "set.mat_ss"),
            ("AL", "set.mat_al"),
            ("NONE", "set.mat_none"),
        ):
            self.cb_material.addItem(t(k_tr), key)
        self.lbl_mat_map = QLabel(t("set.mat_map"))
        form.addRow(self.lbl_mat_map, self.cb_material)
        l1.addLayout(form)
        self.chk_fl = QCheckBox(t("set.chk_fl"))
        l1.addWidget(self.chk_fl)
        self.chk_l = QCheckBox(t("set.chk_l"))
        self.chk_l.setToolTip(t("set.chk_l_tip"))
        l1.addWidget(self.chk_l)
        self.lbl_mat_hint = hint(t("set.mat_hint"))
        l1.addWidget(self.lbl_mat_hint)

        btn_row = QHBoxLayout()
        self.btn_reset_settings = QPushButton(t("set.btn_reset"))
        self.btn_reset_settings.setCursor(Qt.PointingHandCursor)
        self.btn_reset_settings.clicked.connect(self._reset_settings)
        self.btn_clear_ov = QPushButton(t("set.btn_clear_ov"))
        self.btn_clear_ov.setCursor(Qt.PointingHandCursor)
        self.btn_clear_ov.clicked.connect(self._clear_all_overrides)
        btn_row.addWidget(self.btn_reset_settings)
        btn_row.addWidget(self.btn_clear_ov)
        btn_row.addStretch(1)
        l1.addLayout(btn_row)
        l_gen.addWidget(c1)
        l_gen.addStretch(1)

        # --- Alt sekme 2: Büküm & Kesit ---
        pg_bend, l_bend_pg = _make_scroll_page()

        c2, l2, self.t_card_bend = card(t("set.card_bend"))
        bm_form = QFormLayout()
        bm_form.setLabelAlignment(Qt.AlignLeft)
        bm_form.setHorizontalSpacing(14)
        bm_form.setVerticalSpacing(8)
        self.cb_bend_mode = QComboBox()
        self.cb_bend_mode.addItem(t("set.bend_mode_bd"), "UNFOLD_BD")
        self.cb_bend_mode.addItem(t("set.bend_mode_nobd"), "UNFOLD_NO_BD")
        self.cb_bend_mode.addItem(t("set.bend_mode_3view"), "SECTION_ONLY")
        self.cb_bend_mode.addItem(t("set.bend_mode_skip"), "SKIP_MANUAL")
        self.lbl_bend_mode = QLabel(t("set.bend_mode"))
        bm_form.addRow(self.lbl_bend_mode, self.cb_bend_mode)
        l2.addLayout(bm_form)

        self.bend_form = QFormLayout()
        self.bend_form.setHorizontalSpacing(14)
        self.bend_form.setVerticalSpacing(8)

        self.cb_method = QComboBox()
        self.cb_method.addItem(t("set.method_din"), "DIN6935")
        self.cb_method.addItem(t("set.method_k"), "KFACTOR")
        self.cb_method.addItem(t("set.method_t"), "TFACTOR")
        self.lbl_method = QLabel(t("set.bend_method"))
        self.bend_form.addRow(self.lbl_method, self.cb_method)

        rrow = QHBoxLayout()
        self.chk_rfile = QCheckBox(t("set.radius_file"))
        self.sp_radius = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=100.0, singleStep=0.5, suffix=" mm")
        self.sp_radius.setFixedWidth(100)
        rrow.addWidget(self.chk_rfile)
        rrow.addSpacing(8)
        rrow.addWidget(self.sp_radius)
        rrow.addStretch(1)
        self.radius_row_widget = QWidget()
        self.radius_row_widget.setLayout(rrow)
        rrow.setContentsMargins(0, 0, 0, 0)
        self.lbl_radius = QLabel(t("set.inner_radius"))
        self.bend_form.addRow(self.lbl_radius, self.radius_row_widget)

        self.sp_k = QDoubleSpinBox(decimals=3, minimum=0.0, maximum=0.5, singleStep=0.01)
        self.lbl_k = QLabel(t("set.k_factor"))
        self.bend_form.addRow(self.lbl_k, self.sp_k)

        self.sp_n = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=5.0, singleStep=0.05, suffix=" × t")
        self.lbl_n = QLabel(t("set.t_factor"))
        self.bend_form.addRow(self.lbl_n, self.sp_n)
        l2.addLayout(self.bend_form)

        self.lbl_bd_example = QLabel("")
        self.lbl_bd_example.setStyleSheet(
            "background:#f5f3ff; color:#5b21b6; border:1px solid #ddd6fe; border-radius:6px; padding:8px;"
        )
        self.lbl_bd_example.setWordWrap(True)
        l2.addWidget(self.lbl_bd_example)
        l_bend_pg.addWidget(c2)

        c_disp, l_disp, self.t_card_section = card(t("set.card_section"))
        disp_form = QFormLayout()
        disp_form.setLabelAlignment(Qt.AlignLeft)
        disp_form.setHorizontalSpacing(14)
        disp_form.setVerticalSpacing(8)

        self.cb_sec_dim = QComboBox()
        self.cb_sec_dim.addItem(t("set.sec_outer"), "OUTER")
        self.cb_sec_dim.addItem(t("set.sec_inner"), "INNER")
        self.lbl_sec_dim = QLabel(t("set.sec_dim"))
        disp_form.addRow(self.lbl_sec_dim, self.cb_sec_dim)

        self.cb_bendline = QComboBox()
        self.cb_bendline.addItem(t("set.bl_dash"), "KO_DASH")
        self.cb_bendline.addItem(t("set.bl_solid"), "KO")
        self.cb_bendline.addItem(t("set.bl_ka"), "KA")
        self.cb_bendline.addItem(t("set.bl_none"), "NONE")
        self.lbl_bendline = QLabel(t("set.bend_line"))
        disp_form.addRow(self.lbl_bendline, self.cb_bendline)
        l_disp.addLayout(disp_form)

        self.chk_bend_pdf = QCheckBox(t("set.chk_bend_pdf"))
        self.chk_dxf_display = QCheckBox(t("set.chk_dxf_display"))
        self.chk_bend_mark_angle = QCheckBox(t("set.chk_bend_angle"))
        l_disp.addWidget(self.chk_bend_pdf)
        l_disp.addWidget(self.chk_dxf_display)
        l_disp.addWidget(self.chk_bend_mark_angle)
        l_bend_pg.addWidget(c_disp)
        l_bend_pg.addStretch(1)

        # --- Alt sekme 3: Çıktı & DXF ---
        pg_dxf, l_dxf_pg = _make_scroll_page()

        c_dxf, l_dxf, self.t_card_dxf = card(t("set.card_dxf"))
        dxf_form = QFormLayout()
        dxf_form.setLabelAlignment(Qt.AlignLeft)
        dxf_form.setHorizontalSpacing(14)
        dxf_form.setVerticalSpacing(8)

        self.cb_dxf_geom = QComboBox()
        self.cb_dxf_geom.addItem(t("set.dxf_geom_line"), "LINE_ARC")
        self.cb_dxf_geom.addItem(t("set.dxf_geom_poly"), "LWPOLYLINE")
        self.lbl_dxf_geom = QLabel(t("set.dxf_geom"))
        dxf_form.addRow(self.lbl_dxf_geom, self.cb_dxf_geom)

        self.cb_dxf_cut_layer = QComboBox()
        self.cb_dxf_cut_layer.addItem(t("set.dxf_cut_0"), "0")
        self.cb_dxf_cut_layer.addItem(t("set.dxf_cut_cut"), "CUT")
        self.lbl_dxf_cut_layer = QLabel(t("set.dxf_cut_layer"))
        dxf_form.addRow(self.lbl_dxf_cut_layer, self.cb_dxf_cut_layer)

        self.cb_dxf_layer = QComboBox()
        self.cb_dxf_layer.addItem("MARK (ACI 2)", "MARK")
        self.cb_dxf_layer.addItem("SCRIBE (ACI 2)", "SCRIBE")
        self.cb_dxf_layer.addItem("2 (ACI 2)", "2")
        self.lbl_dxf_layer = QLabel(t("set.dxf_layer"))
        dxf_form.addRow(self.lbl_dxf_layer, self.cb_dxf_layer)

        self.cb_dxf_text = QComboBox()
        self.cb_dxf_text.addItem(t("set.dxf_text_vec"), "VECTOR")
        self.cb_dxf_text.addItem(t("set.dxf_text_txt"), "TEXT")
        self.lbl_dxf_text = QLabel(t("set.dxf_text"))
        dxf_form.addRow(self.lbl_dxf_text, self.cb_dxf_text)

        self.cb_dxf_name = QComboBox()
        self.cb_dxf_name.addItem(t("set.dxf_name_det"), "DETAILED")
        self.cb_dxf_name.addItem(t("set.dxf_name_simple"), "SIMPLE")
        self.lbl_dxf_name = QLabel(t("set.dxf_name"))
        dxf_form.addRow(self.lbl_dxf_name, self.cb_dxf_name)
        l_dxf.addLayout(dxf_form)

        self.chk_dxf_name_mat = QCheckBox(t("set.chk_dxf_mat"))
        self.chk_dxf_group_thk = QCheckBox(t("set.chk_dxf_group"))
        self.chk_dxf_overview = QCheckBox(t("set.chk_dxf_overview"))
        self.chk_dxf_csv = QCheckBox(t("set.chk_dxf_csv"))
        self.chk_backup = QCheckBox(t("set.chk_backup"))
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
        self.lbl_dxf_hint = hint(t("set.dxf_hint"))
        l_dxf.addWidget(self.lbl_dxf_hint)
        l_dxf_pg.addWidget(c_dxf)
        l_dxf_pg.addStretch(1)

        # --- Alt sekme 4: Markalama ---
        pg_mark, l_mark_pg = _make_scroll_page()

        c_mark, l_mark, self.t_card_mark = card(t("set.card_mark"))
        self.chk_mark = QCheckBox(t("set.chk_mark"))
        l_mark.addWidget(self.chk_mark)

        mk_checks = QHBoxLayout()
        self.chk_mark_piece = QCheckBox(t("set.chk_mark_piece"))
        self.chk_mark_proj = QCheckBox(t("set.chk_mark_proj"))
        mk_checks.addWidget(self.chk_mark_piece)
        mk_checks.addWidget(self.chk_mark_proj)
        mk_checks.addStretch(1)
        l_mark.addLayout(mk_checks)

        self.mark_form = QFormLayout()
        self.mark_form.setHorizontalSpacing(14)
        self.mark_form.setVerticalSpacing(8)
        self.ed_mark_proj = QLineEdit()
        self.ed_mark_proj.setPlaceholderText(t("set.mark_proj_ph"))
        self.lbl_mark_proj = QLabel(t("set.mark_proj"))
        self.mark_form.addRow(self.lbl_mark_proj, self.ed_mark_proj)

        self.ed_mark_custom = QLineEdit()
        self.ed_mark_custom.setPlaceholderText(t("set.mark_custom_ph"))
        self.lbl_mark_custom = QLabel(t("set.mark_custom"))
        self.mark_form.addRow(self.lbl_mark_custom, self.ed_mark_custom)

        self.sp_mark_h = QDoubleSpinBox(decimals=0, minimum=4, maximum=30, singleStep=1, suffix=" mm")
        self.sp_mark_h.setFixedWidth(90)
        self.lbl_mark_h = QLabel(t("set.mark_height"))
        self.mark_form.addRow(self.lbl_mark_h, self.sp_mark_h)
        l_mark.addLayout(self.mark_form)

        self.lbl_mark_example = QLabel("")
        self.lbl_mark_example.setStyleSheet(
            "background:#f0fdfa; color:#0f766e; border:1px solid #ccfbf1; border-radius:6px; padding:8px;"
        )
        self.lbl_mark_example.setWordWrap(True)
        l_mark.addWidget(self.lbl_mark_example)
        self.lbl_mark_hint = hint(t("set.mark_hint"))
        l_mark.addWidget(self.lbl_mark_hint)
        l_mark_pg.addWidget(c_mark)
        l_mark_pg.addStretch(1)

        self.sub_tabs.addTab(pg_gen, t("set.sub_general"))
        self.sub_tabs.addTab(pg_bend, t("set.sub_bend"))
        self.sub_tabs.addTab(pg_dxf, t("set.sub_output"))
        self.sub_tabs.addTab(pg_mark, t("set.sub_mark"))
        pg_tekla, l_tekla = _make_scroll_page()
        self.tekla_page = TeklaPage()
        l_tekla.addWidget(self.tekla_page)
        l_tekla.addStretch(1)
        self.sub_tabs.addTab(pg_tekla, "Tekla")
        wlay.addWidget(self.sub_tabs)

        self.cb_lang_set.currentIndexChanged.connect(self._on_settings_lang_changed)
        for wdg in (
            self.cb_standard, self.cb_unit, self.cb_material, self.cb_bend_mode,
            self.cb_method, self.cb_bendline, self.cb_sec_dim,
            self.cb_dxf_geom, self.cb_dxf_cut_layer,
            self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name,
        ):
            wdg.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            wdg.setMinimumContentsLength(12)
            wdg.currentIndexChanged.connect(self._on_setting_changed)
        for wdg in (
            self.chk_fl, self.chk_l, self.chk_rfile, self.chk_backup,
            self.chk_bend_mark_angle, self.chk_bend_pdf, self.chk_mark, self.chk_mark_piece, self.chk_mark_proj,
            self.chk_dxf_name_mat, self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv, self.chk_dxf_display,
        ):
            wdg.toggled.connect(self._on_setting_changed)
        for wdg in (self.sp_radius, self.sp_k, self.sp_n):
            wdg.setFixedWidth(110)
            wdg.valueChanged.connect(self._on_setting_changed)
        self.sp_mark_h.valueChanged.connect(self._on_setting_changed)
        self.ed_mark_proj.textChanged.connect(self._on_setting_changed)
        self.ed_mark_custom.textChanged.connect(self._on_setting_changed)
        return wrap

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
        self.lbl_ftr_folder = QLabel(f"<b>{t('footer.folder')}</b>")
        row1.addWidget(self.lbl_ftr_folder)
        self.rb_sep = QRadioButton(t("footer.separate"))
        self.rb_over = QRadioButton(t("footer.overwrite"))
        grp = QButtonGroup(self)
        grp.addButton(self.rb_sep)
        grp.addButton(self.rb_over)
        row1.addWidget(self.rb_sep)
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Otomatik: <kaynak>\\Lyta_DXF")
        self.out_edit.setClearButtonEnabled(True)
        self.out_edit.setMinimumWidth(280)
        row1.addWidget(self.out_edit, 1)
        self.btn_out = QPushButton(t("header.browse"))
        self.btn_out.setCursor(Qt.PointingHandCursor)
        self.btn_out.clicked.connect(self.browse_output)
        self.btn_out_open = QPushButton(t("footer.open"))
        self.btn_out_open.setCursor(Qt.PointingHandCursor)
        self.btn_out_open.clicked.connect(lambda: self._open_dir(self._output_dir() or ""))
        row1.addWidget(self.btn_out)
        row1.addWidget(self.btn_out_open)
        row1.addWidget(self.rb_over)
        fl_root.addLayout(row1)

        # Alt satır: Doğrudan çıktı formatı seçimi (DXF / NC1 / DXF+NC1) + Dönüştür
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.lbl_ftr_fmt = QLabel(f"<b>{t('footer.format')}</b>")
        row2.addWidget(self.lbl_ftr_fmt)
        self.btn_fmt_dxf = QPushButton(t("footer.fmt_dxf"))
        self.btn_fmt_nc1 = QPushButton(t("footer.fmt_nc1"))
        self.btn_fmt_both = QPushButton(t("footer.fmt_both"))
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

    # ------------------------------------------------------------- language & i18n
    def _on_header_lang_changed(self):
        if self._loading:
            return
        lang = self.cb_lang_hdr.currentData()
        if lang and lang != self.s.language:
            self._switch_language(lang)

    def _on_settings_lang_changed(self):
        if self._loading:
            return
        lang = self.cb_lang_set.currentData()
        if lang and lang != self.s.language:
            self._switch_language(lang)

    def _switch_language(self, lang: str):
        self._loading = True
        self.s.language = set_language(lang)
        for cb in (self.cb_lang_hdr, self.cb_lang_set):
            i = cb.findData(self.s.language)
            if i >= 0:
                cb.setCurrentIndex(i)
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
        std = core.resolve_standard(self.s.drawing_standard, lang)
        self.setWindowTitle(f"{APP_NAME}  ·  v{APP_VERSION}")
        self.lbl_app_sub.setText(t("app.subtitle", lang))
        self.lbl_src_folder.setText(t("header.source_folder", lang))
        self.src_edit.setPlaceholderText(t("header.source_placeholder", lang))
        self.btn_src_browse.setText(t("header.browse", lang))
        self.btn_src_refresh.setText(t("header.refresh", lang))
        self.btn_src_open.setText(t("header.open_folder", lang))
        self.btn_qty.setText(t("qty.btn", lang))
        self.btn_qty.setToolTip(t("qty.tip", lang))
        self.cb_lang_hdr.setToolTip(t("header.lang_tooltip", lang))
        self.lbl_std_badge.setText(f"{std.short_label} · {std.paper_size}")
        self.lbl_std_badge.setToolTip(t("header.std_tooltip", lang))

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
            t("col.file", lang),
            t("col.piece", lang),
            t("col.profile", lang),
            t("col.thickness", lang),
            t("col.size", lang),
            t("col.material", lang),
            t("col.qty", lang),
            t("col.status", lang),
        ])
        if self.table.horizontalHeaderItem(QTY_COL):
            self.table.horizontalHeaderItem(QTY_COL).setToolTip(t("col.qty_tooltip", lang))

        # Main tabs & Settings sub-tabs
        self.tabs.setTabText(0, t("tab.part", lang))
        self.tabs.setTabText(1, t("tab.settings", lang))
        self.tabs.setTabText(2, t("tab.log", lang))
        self.tabs.setTabText(3, t("tab.about", lang))
        self.tekla_page.retranslate()
        self.about_page.retranslate()
        self.sub_tabs.setTabText(0, t("set.sub_general", lang))
        self.sub_tabs.setTabText(1, t("set.sub_bend", lang))
        self.sub_tabs.setTabText(2, t("set.sub_output", lang))
        self.sub_tabs.setTabText(3, t("set.sub_mark", lang))

        # Part tab
        self.btn_sec_outer.setText(t("part.outer_dim", lang))
        self.btn_sec_inner.setText(t("part.inner_dim", lang))
        for btn in (self.btn_sec_outer, self.btn_sec_inner):
            btn.setToolTip(t("part.sec_dim_tooltip", lang))
        self.pv_warn_badge.setText(t("part.warn_badge", lang))
        self.ov_title.setText(t("part.override_title", lang))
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
        self.lbl_unit.setText(t("set.unit", lang))
        self.lbl_std_hint.setText(t("set.std_hint", lang))
        _relabel_combo(self.cb_standard, (
            ("AUTO", "set.std_auto"), ("ISO_DIN", "set.std_iso"), ("ASME", "set.std_asme"),
        ))
        _relabel_combo(self.cb_unit, (
            ("MM", "set.unit_mm"), ("INCH", "set.unit_inch_soon"),
        ))
        self.t_card_material.setText(t("set.card_material", lang))
        self.lbl_mat_map.setText(t("set.mat_map", lang))
        _relabel_combo(self.cb_material, (
            ("AUTO", "set.mat_auto"), ("MS", "set.mat_ms"), ("SS", "set.mat_ss"),
            ("AL", "set.mat_al"), ("NONE", "set.mat_none"),
        ))
        self.chk_fl.setText(t("set.chk_fl", lang))
        self.chk_l.setText(t("set.chk_l", lang))
        self.chk_l.setToolTip(t("set.chk_l_tip", lang))
        self.lbl_mat_hint.setText(t("set.mat_hint", lang))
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
            ("DIN6935", "set.method_din"), ("KFACTOR", "set.method_k"), ("TFACTOR", "set.method_t"),
        ))
        self.lbl_radius.setText(t("set.inner_radius", lang))
        self.chk_rfile.setText(t("set.radius_file", lang))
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
        self.chk_backup.setText(t("set.chk_backup", lang))
        self.lbl_dxf_hint.setText(t("set.dxf_hint", lang))

        # Settings: 4. Marking
        self.t_card_mark.setText(t("set.card_mark", lang))
        self.chk_mark.setText(t("set.chk_mark", lang))
        self.chk_mark_piece.setText(t("set.chk_mark_piece", lang))
        self.chk_mark_proj.setText(t("set.chk_mark_proj", lang))
        self.lbl_mark_proj.setText(t("set.mark_proj", lang))
        self.lbl_mark_custom.setText(t("set.mark_custom", lang))
        self.ed_mark_custom.setPlaceholderText(t("set.mark_custom_ph", lang))
        self.lbl_mark_h.setText(t("set.mark_height", lang))
        self.lbl_mark_hint.setText(t("set.mark_hint", lang))

        # Footer
        self.lbl_ftr_folder.setText(f"<b>{t('footer.folder', lang)}</b>")
        self.rb_sep.setText(t("footer.separate", lang))
        self.rb_over.setText(t("footer.overwrite", lang))
        self.btn_out.setText(t("header.browse", lang))
        self.btn_out_open.setText(t("footer.open", lang))
        self.lbl_ftr_fmt.setText(f"<b>{t('footer.format', lang)}</b>")
        self.btn_fmt_dxf.setText(t("footer.fmt_dxf", lang))
        self.btn_fmt_nc1.setText(t("footer.fmt_nc1", lang))
        self.btn_fmt_both.setText(t("footer.fmt_both", lang))
        self._update_convert_btn_text()

    # ------------------------------------------------------------- settings sync
    def _apply_settings_to_ui(self):
        s = self.s

        def set_combo(cb: QComboBox, val):
            i = cb.findData(val)
            cb.setCurrentIndex(max(0, i))

        set_combo(self.cb_lang_hdr, s.language)
        set_combo(self.cb_lang_set, s.language)
        set_combo(self.cb_standard, s.drawing_standard)
        set_combo(self.cb_unit, s.unit_system)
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
        s.unit_system = self.cb_unit.currentData() or "MM"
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
        std = core.resolve_standard(self.s.drawing_standard, self.s.language)
        self.lbl_std_badge.setText(f"{std.short_label} · {std.paper_size}")
        self._update_bend_controls()
        self._update_mark_controls()
        self._update_output_controls()
        self._reanalyze_timer.start()

    def _reset_settings(self):
        src = self.s.last_source_dir
        ovs = dict(self.s.overrides)
        lang = self.s.language
        self.s = core.Settings(last_source_dir=src, overrides=ovs, language=lang)
        self._loading = True
        self._apply_settings_to_ui()
        self._retranslate_ui()
        self._loading = False
        self.s.save()
        self._on_setting_changed()

    def _clear_all_overrides(self):
        if not self.s.overrides:
            show_info(self, t("dlg.clear_ov_title"), t("part.override_empty"))
            return
        if not ask_confirm(
            self, t("dlg.clear_ov_title"),
            t("dlg.clear_ov_msg"),
            yes_text=t("dlg.yes"),
        ):
            return
        self.s.overrides.clear()
        self.s.save()
        self.analyze(keep_selection=True)

    def _update_bend_controls(self):
        bm = self.cb_bend_mode.currentData()
        sec_only = bm == "SECTION_ONLY"
        bd_on = bm == "UNFOLD_BD"
        method = self.cb_method.currentData()
        uses_r = method in ("DIN6935", "KFACTOR")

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
            self.lbl_bd_example.setText(f"<b>{t('set.bend_mode_3view')}</b>")
        elif bm == "UNFOLD_NO_BD":
            self.lbl_bd_example.setText(f"<b>{t('set.bend_mode_nobd')}</b>")
        elif bm == "SKIP_MANUAL":
            self.lbl_bd_example.setText(f"<b>{t('set.bend_mode_skip')}</b>")
        else:
            t_mm = 8.0
            bd, label = core.bend_deduction(t_mm, 1.5 * t_mm, self.s)
            self.lbl_bd_example.setText(
                f"8 mm, 110 + 60 L → BD <b>{bd:.1f} mm</b> → <b>{170 - bd:.1f} mm</b>"
                f"<br><span style='font-size:8pt'>{label}</span>"
            )

    def _update_mark_controls(self):
        on = self.chk_mark.isChecked()
        for wdg in (self.chk_mark_piece, self.chk_mark_proj, self.ed_mark_custom, self.sp_mark_h):
            wdg.setEnabled(on)
        self.ed_mark_proj.setEnabled(on and self.chk_mark_proj.isChecked())

        lang = self.s.language
        folder = self.src_edit.text().strip() if hasattr(self, "src_edit") else ""
        auto_proj = core.detect_project_name(folder)
        if auto_proj:
            self.ed_mark_proj.setPlaceholderText(t("set.mark_proj_auto", lang, proj=auto_proj))
        else:
            self.ed_mark_proj.setPlaceholderText(t("set.mark_proj_ph", lang))

        if not on:
            self.lbl_mark_example.setText(t("set.mark_off_msg", lang))
        else:
            use_tr = self._current_fmt() in ("DXF", "BOTH")
            sample = core.build_mark_text(
                "PLK\\1", folder or "PROJE_ADI", self.s, core.PartOverride(), preserve_turkish=use_tr
            )
            self.lbl_mark_example.setText(
                t("set.mark_sample", lang, sample=sample) if sample else t("set.mark_empty_msg", lang)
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
        verb = t("footer.convert", self.s.language)
        self.btn_convert.setText(f"{pref} {verb}  ({n})" if n else f"{pref} {verb}")
        self.btn_convert.setEnabled(n > 0)

    def _update_output_controls(self):
        fmt = self._current_fmt()
        is_dxf_only = fmt == "DXF"
        has_dxf = fmt in ("DXF", "BOTH")
        has_nc1 = fmt in ("NC1", "BOTH")

        self.rb_over.setVisible(not is_dxf_only)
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
        for wdg in (self.cb_dxf_geom, self.cb_dxf_cut_layer, self.lbl_dxf_geom, self.lbl_dxf_cut_layer,
                    self.cb_dxf_layer, self.cb_dxf_text, self.cb_dxf_name,
                    self.lbl_dxf_layer, self.lbl_dxf_text, self.lbl_dxf_name,
                    self.chk_dxf_group_thk, self.chk_dxf_overview, self.chk_dxf_csv):
            wdg.setEnabled(has_dxf)
        self.chk_dxf_name_mat.setEnabled(has_dxf and self.cb_dxf_name.currentData() != "SIMPLE")
        self.chk_dxf_display.setEnabled(has_dxf)

        lang = self.s.language
        if hasattr(self, "lbl_dxf_name_example"):
            if self.cb_dxf_name.currentData() == "SIMPLE":
                ex_name = "PLK_1.dxf"
            elif self.chk_dxf_name_mat.isChecked():
                ex_name = "PLK_1_MS_8mm_x2.dxf"
            else:
                ex_name = "PLK_1_8mm_x2.dxf"
            if self.chk_dxf_group_thk.isChecked():
                self.lbl_dxf_name_example.setText(t("set.dxf_example_group", lang, ex=ex_name))
            else:
                self.lbl_dxf_name_example.setText(t("set.dxf_example_flat", lang, ex=ex_name))
            self.lbl_dxf_name_example.setEnabled(has_dxf)

        sub_dir = default_output_folder(fmt, self.s.language)
        self.out_edit.setPlaceholderText(t("footer.auto_placeholder", lang, sub=sub_dir))
        self.out_edit.setEnabled(sep)
        self.btn_out.setEnabled(sep)
        self.btn_out_open.setEnabled(sep)
        self.chk_backup.setEnabled((not sep) and has_nc1)
        if hasattr(self, "lbl_out_hint"):
            thk_tag = t("footer.hint_thk_tag", lang) if (has_dxf and self.chk_dxf_group_thk.isChecked()) else ""
            if fmt == "DXF":
                self.lbl_out_hint.setText(t("footer.hint_dxf", lang, tag=thk_tag))
            elif fmt == "NC1":
                self.lbl_out_hint.setText(t("footer.hint_nc1", lang))
            else:
                self.lbl_out_hint.setText(
                    t("footer.hint_both_sep", lang, tag=thk_tag) if sep else t("footer.hint_both_over", lang, tag=thk_tag)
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
        folder = self.src_edit.text().strip()
        sel_paths = [r.path for r in self._selected_results()] if keep_selection else []
        self.results = []
        if not keep_selection:
            self.written = {}
        if not os.path.isdir(folder):
            self._fill_table()
            if folder:
                self.log(t("log.bad_folder", self.s.language, path=folder))
            return
        self.s.last_source_dir = folder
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
        self._fill_table(keep_paths=sel_paths)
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

        fmt_names = {
            "DXF": t("dlg.fmt_detail", lang, fmt="DXF R2000", cut=self.s.dxf_cut_layer, mark=self.s.dxf_mark_layer),
            "BOTH": t("dlg.fmt_detail", lang, fmt="NC1 + DXF", cut=self.s.dxf_cut_layer, mark=self.s.dxf_mark_layer),
            "NC1": "NC1 (DSTV)",
        }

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
        out_notes: list[str] = []
        if out_dir and fmt == "BOTH":
            out_notes.append(t("dlg.note_both", lang))
        if fmt in ("DXF", "BOTH") and self.s.dxf_group_by_thickness:
            out_notes.append(t("dlg.note_group", lang, bent=t("out.folder_bent", lang)))
        shown_out = f"{out_dir}  ({', '.join(out_notes)})" if (out_dir and out_notes) else out_dir
        dlg = ConvertSummaryDialog(
            self,
            ok=report.ok,
            err=report.err,
            plate_cnt=counts[core.KIND_PLATE],
            bent_cnt=counts[core.KIND_BENT],
            manual_cnt=counts[core.KIND_MANUAL],
            skip_cnt=counts[core.KIND_SKIP],
            out_dir=shown_out,
            backup=self.s.backup and fmt in ("NC1", "BOTH"),
            fmt_label=fmt_names[fmt],
            csv_path=report.csv_path,
            pdf_path=report.pdf_path,
            pdf_pages=report.pdf_pages,
            paper=core.resolve_standard(self.s.drawing_standard, lang).paper_size,
            overview_path=report.overview_path,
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
            color = KIND_COLORS[r.kind]
            kind_txt = t(f"kind.{r.kind}", self.s.language)
            status = self.written.get(r.path)
            if status == "HATA":
                st_txt, st_col, st_tip = "✗", C["error"], t("tip.write_error", self.s.language)
            elif status:
                st_txt, st_col, st_tip = "✓", C["ok"], t("tip.written", self.s.language)
            elif r.warnings:
                st_txt, st_col, st_tip = "⚠", C["warn"], r.warnings[0]
            elif not r.override.is_default():
                st_txt, st_col, st_tip = "✎", C["accent"], t("tip.override", self.s.language)
            else:
                st_txt, st_col, st_tip = "●", color, t("tip.ready", self.s.language)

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
                    qty_item.setToolTip(t("tip.qty_zero", self.s.language, orig=r.qty_orig or "1"))
                else:
                    qty_item.setForeground(QColor(C["accent"]))
                    qty_item.setToolTip(t("tip.qty_changed", self.s.language, orig=r.qty_orig or "1"))
            else:
                qty_item.setToolTip(t("col.qty_tooltip", self.s.language))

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
        lang = self.s.language
        dim_mode = self.s.section_dim_mode
        vec_pv = self.s.output_format in ("DXF", "BOTH") and self.s.dxf_text_mode == "VECTOR"
        self.sec_dim_bar.setVisible(r.kind == core.KIND_BENT and bool(r.bend_info))
        self.btn_sec_outer.setChecked(dim_mode != "INNER")
        self.btn_sec_inner.setChecked(dim_mode == "INNER")
        self.preview.set_part(r, vector_preview=vec_pv, dim_mode=dim_mode, lang=lang)
        kind_txt = t(f"kind.{r.kind}", lang)
        color = KIND_COLORS[r.kind]
        title = r.piece or r.filename
        if len(sel) > 1:
            title = f"{title}  {t('part.more_parts', lang, n=len(sel) - 1)}"
        self.pv_title.setText(title)
        self.pv_warn_badge.setVisible(bool(r.warnings))
        self.pv_kind.setText(kind_txt)
        self.pv_kind.setStyleSheet(
            f"color:{color}; border:1px solid {color}; border-radius:10px; padding:2px 10px; font-weight:600;"
        )

        rows: list[tuple[str, str]] = []
        for w_txt in r.warnings:
            rows.append((
                f"<span style='color:{C['warn']}; font-weight:600'>{t('part.det_warn', lang)}</span>",
                f"<span style='color:#92400e; font-weight:600'>{w_txt}</span>",
            ))
        mat_txt = f"{r.material_new} ({r.material_old})" if r.material_new and r.material_new != r.material_old else r.material_old
        if r.override.qty is not None:
            orig_note = t("part.det_orig", lang, orig=r.qty_orig or "1")
            if core.parse_qty_int(r.qty, default=0) <= 0:
                qty_disp = f"<b style='color:{C['manual']}'>{t('part.det_qty_zero', lang)}</b> <span style='color:{C['muted']}'>({orig_note})</span>"
            else:
                qty_disp = f"<b style='color:{C['accent']}'>{r.qty}</b> <span style='color:{C['muted']}'>({orig_note})</span>"
        else:
            qty_disp = f"<b>{r.qty or '1'}</b>"
        rows += [
            (t("part.det_file_prof", lang), f"<b>{r.filename}</b>  ·  {r.profile or '—'}"),
            (t("part.det_mat_qty", lang), f"{mat_txt or '—'}  ·  {qty_disp}"),
        ]
        if r.bend_info:
            bi = r.bend_info
            sec_d = core.compute_bend_section_data(r, dim_mode=dim_mode)
            if bi.get("source") == "KA":
                bends_list = bi.get("bends") or []
                ka_src_lbl = (
                    t("part.det_ka_nobd", lang, n=len(bends_list))
                    if bi.get("bd_zero")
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
                legs_txt = t("part.det_legs", lang, v=core.fmt_mm(bi["leg_v"]), u=core.fmt_mm(bi["leg_u"]))
                rows += [
                    (
                        t("part.det_cut_size", lang),
                        f"<b>{core.fmt_mm(bi['length'])} × {core.fmt_mm(bi['w'])} mm</b>, t = {core.fmt_thk(bi['t'])} mm  "
                        f"<span style='color:{C['muted']}'>({legs_txt})</span>",
                    ),
                    (t("part.det_bd", lang), bd_txt),
                    (
                        t("part.det_bend_hole", lang),
                        f"{t('part.det_from_bot', lang, y=core.fmt_mm(bi['y_bend']))}  ·  "
                        f"{t('part.det_hole_flipped', lang) if bi['flipped'] else t('part.det_hole_normal', lang)}",
                    ),
                ]
            if sec_d:
                p_ch = sec_d["primary_chain"]
                s_ch = sec_d["secondary_chain"]
                p_lbl = t(f"part.edge_{p_ch['edge_key']}", lang) if p_ch.get("edge_key") else p_ch["label"]
                ch_txt = " + ".join(core.fmt_mm(v) for v in p_ch["segments"]) + f" mm ({p_lbl})"
                if s_ch:
                    s_lbl = t(f"part.edge_{s_ch['edge_key']}", lang) if s_ch.get("edge_key") else s_ch["label"]
                    ch_txt += "<br>" + " + ".join(core.fmt_mm(v) for v in s_ch["segments"]) + f" mm ({s_lbl})"
                rows.append((t("part.det_backgauge", lang), ch_txt))
                mode_s = t("pdf.sec_foot_inner", lang) if dim_mode == "INNER" else t("pdf.sec_foot_outer", lang)
                leg_str = " / ".join(core.fmt_mm(sg["length"]) for sg in sec_d["section"]["segments"])
                rows.append((t("part.det_sec_legs", lang), f"<b>{leg_str} mm</b> ({mode_s})"))
        elif r.size_text:
            rows.append((t("part.det_cut_size", lang), f"<b>{r.size_text} mm</b>, t = {core.fmt_thk(r.thickness)} mm"))
        if r.mark_info:
            m_disp = (
                r.mark_info.get("dxf_text") or r.mark_info["text"]
                if self.s.output_format in ("DXF", "BOTH")
                else r.mark_info["text"]
            )
            rows.append((t("part.det_mark", lang), f"<b>{m_disp}</b> ({r.mark_info['height']} mm)"))
        if r.note and not r.bend_info:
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
        self._populate_override_card(sel)

    # ------------------------------------------------------------- part overrides
    def _populate_override_card(self, sel: list[core.PartResult]):
        self._loading_part = True
        try:
            lang = self.s.language
            has_sel = bool(sel)
            self.ov_card.setEnabled(has_sel)
            if not has_sel:
                self.ov_title.setText(t("part.override_title", lang))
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
                self.ov_title.setText(t("part.override_title", lang))
            else:
                self.ov_title.setText(t("part.override_multi", lang, n=len(sel)))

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
                self.ov_qty_orig_lbl.setText(t("part.qty_orig_lbl", lang, orig=orig_s))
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
        w = MainWindow()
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
    if report:
        QTimer.singleShot(400, lambda: w.open_external(report))
    sys.exit(app.exec())
