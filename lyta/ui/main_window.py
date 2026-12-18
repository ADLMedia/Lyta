"""
Lyta UI — Ana pencere (PySide6) ve uygulama başlatıcısı.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import traceback
from datetime import datetime

from PySide6.QtCore import Qt, QItemSelectionModel, QTimer
from PySide6.QtGui import QAction, QColor, QFont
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
from lyta.ui.dialogs import ConvertSummaryDialog, ask_confirm, show_info, show_warn
from lyta.ui.theme import C, KIND_META, app_icon, apply_light_palette, build_qss
from lyta.ui.widgets import COLS, QTY_COL, NumItem, PartPreview, QtyDelegate, StatChip, card, hint

DEFAULT_DIRS: list[str] = []


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = core.Settings.load()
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
        sub = QLabel("Tekla DSTV (.nc1)  ·  1:1 CNC Kesim DXF / NC1, Büküm Açınımı ve Abkant Föyü")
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
                    self.results.append(self.engine.analyze_file(p))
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
        src_dir = self.src_edit.text().strip()
        if out_dir is None and fmt in ("NC1", "BOTH"):
            changed = sum(1 for r in todo if r.needs_write)
            if not ask_confirm(
                self, "Kaynak dosyaların üzerine yaz",
                f"{changed} kaynak NC1 dosyasının üzerine yazılacak"
                f"{' (.bak yedeği alınarak)' if self.s.backup else ' (yedeksiz)'}.\nDevam edilsin mi?",
                yes_text="Üzerine yaz",
            ):
                return
        elif out_dir is not None and fmt in ("NC1", "BOTH") and os.path.abspath(out_dir) == os.path.abspath(src_dir):
            show_warn(self, "Geçersiz çıktı klasörü", "Çıktı klasörü kaynak klasörle aynı olamaz.")
            return

        self.s.save()
        self.engine.settings = self.s
        self.btn_convert.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setMaximum(len(todo))

        fmt_names = {
            "DXF": f"DXF (R2000 · Kesim: CUT · Markalama: {self.s.dxf_mark_layer})",
            "BOTH": f"NC1 + DXF (Kesim: CUT · Markalama: {self.s.dxf_mark_layer})",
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
            out_notes.append("DXF\\ ve NC1\\")
        if fmt in ("DXF", "BOTH") and self.s.dxf_group_by_thickness:
            out_notes.append("kalınlık ve Bukumlu\\ alt klasörlerinde")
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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ADLMedia.Lyta.App")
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
