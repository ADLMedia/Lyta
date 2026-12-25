"""
Lyta UI — Revizyon karşılaştırma ve malzeme özeti pencereleri.
"""
from __future__ import annotations

import csv
import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lyta import core
from lyta.core.compare import (
    CHANGED, NEW, QTY, REMOVED, RENAMED, SAME, STATUSES, CompareItem, compare_revisions, suggest_previous,
)
from lyta.core.shape import Shape, apply_transform, best_overlay, can_flip, flatten
from lyta.core.summary import duplicate_groups
from lyta.engine import analyze_revision
from lyta.exporters import summary_table
from lyta.i18n import t
from lyta.ui.dialogs import show_info, show_warn
from lyta.ui.theme import C, app_icon
from lyta.ui.widgets import NumItem, PieceItem, StatChip

STATUS_COLOR = {
    NEW: C["ok"], CHANGED: C["warn"], QTY: C["accent"], RENAMED: C["bent"], REMOVED: C["manual"], SAME: C["skip"],
}
OLD_COLOR, NEW_COLOR = "#dc2626", "#1d4ed8"


def _table(headers: list[str]) -> QTableWidget:
    tb = QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels(headers)
    tb.verticalHeader().setVisible(False)
    tb.verticalHeader().setDefaultSectionSize(32)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SingleSelection)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setWordWrap(False)
    tb.horizontalHeader().setHighlightSections(False)
    tb.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return tb


def _button(text: str, slot, primary: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    b.clicked.connect(slot)
    if primary:
        b.setObjectName("Primary")
    return b


class OverlayView(QWidget):
    """Eski (kırmızı) ve yeni (mavi) şekli üst üste çizer."""

    def __init__(self, lang: str):
        super().__init__()
        self._lang = lang
        self._item: CompareItem | None = None
        self._tr = None
        self.setMinimumSize(300, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_item(self, item: CompareItem | None):
        self._item, self._tr = item, None
        if item and item.old_shape and item.new_shape:
            self._tr = best_overlay(item.old_shape, item.new_shape, can_flip(item.new))
        self.update()

    @staticmethod
    def _lines(shape: Shape, tr) -> tuple[list[list[tuple[float, float]]], list[tuple], list[tuple]]:
        def f(x, y):
            return apply_transform(tr, x, y) if tr else (x, y)

        rings = [[f(*q) for q in flatten(r)] for r in (shape.outer, *shape.inner)]
        holes = [(f(h.x, h.y), f(h.x + h.ex, h.y + h.ey), h.d) for h in shape.holes]
        bends = [(f(b.x1, b.y1), f(b.x2, b.y2)) for b in shape.bends]
        return rings, holes, bends

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#ffffff"))
        if not self._item:
            return
        layers = []
        if self._item.old_shape:
            layers.append((OLD_COLOR, 3.0, self._lines(self._item.old_shape, self._tr)))
        if self._item.new_shape:
            layers.append((NEW_COLOR, 1.6, self._lines(self._item.new_shape, None)))
        pts = [q for _, _, (rings, _, _) in layers for r in rings for q in r]
        if not pts:
            return
        x0, x1 = min(q[0] for q in pts), max(q[0] for q in pts)
        y0, y1 = min(q[1] for q in pts), max(q[1] for q in pts)
        box = QRectF(self.rect()).adjusted(22, 34, -22, -22)
        sc = min(box.width() / max(x1 - x0, 1e-3), box.height() / max(y1 - y0, 1e-3))
        ox, oy = box.center().x() - (x1 - x0) * sc / 2, box.center().y() + (y1 - y0) * sc / 2

        def m(q):
            return QPointF(ox + (q[0] - x0) * sc, oy - (q[1] - y0) * sc)

        x = 12.0
        for col, width, (rings, holes, bends) in layers:
            path = QPainterPath()
            path.setFillRule(Qt.OddEvenFill)
            for ring in rings:
                path.moveTo(m(ring[0]))
                for q in ring[1:]:
                    path.lineTo(m(q))
                path.closeSubpath()
            fill = QColor(col)
            fill.setAlpha(18)
            p.setBrush(fill)
            p.setPen(QPen(QColor(col), width))
            p.drawPath(path)
            p.setBrush(Qt.NoBrush)
            for a, b, d in holes:
                a, b, r = m(a), m(b), max(1.0, d / 2 * sc)
                v = b - a
                ln = (v.x() ** 2 + v.y() ** 2) ** 0.5
                p.save()
                p.translate((a + b) / 2)
                if ln > 1e-6:
                    p.rotate(math.degrees(math.atan2(v.y(), v.x())))
                p.drawRoundedRect(QRectF(-ln / 2 - r, -r, ln + 2 * r, 2 * r), r, r)
                p.restore()
            p.setPen(QPen(QColor(col), width, Qt.DashLine))
            for a, b in bends:
                p.drawLine(m(a), m(b))
            text = t("cmp.lg_old" if col == OLD_COLOR else "cmp.lg_new", self._lang)
            p.setPen(QPen(QColor(col), 3))
            p.drawLine(QPointF(x, 16), QPointF(x + 18, 16))
            p.setPen(QColor(C["text"]))
            p.drawText(QPointF(x + 24, 20), text)
            x += 40 + p.fontMetrics().horizontalAdvance(text)


class CompareDialog(QDialog):
    """Eski revizyonla farkları gösterir; onaylanırsa ana pencere yalnız farkları çevirir."""

    def __init__(self, parent: QWidget, settings: core.Settings, folder: str):
        super().__init__(parent)
        self.s, self.folder, self.lang = settings, folder, settings.language
        self.items: list[CompareItem] = []
        self.base = ""
        self._filter: str | None = None
        self.setWindowTitle(t("cmp.title", self.lang))
        self.setWindowIcon(app_icon())
        self.resize(1120, 680)
        self.setMinimumSize(860, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 12)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.ed_old = QLineEdit()
        self.ed_old.setReadOnly(True)
        top.addWidget(QLabel(t("cmp.old", self.lang)))
        top.addWidget(self.ed_old, 1)
        self.btn_pick = _button(t("cmp.pick", self.lang), self._pick)
        top.addWidget(self.btn_pick)
        lay.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.chips: dict[str | None, StatChip] = {None: StatChip("", C["accent"], lambda: self._set_filter(None))}
        for st in STATUSES:
            self.chips[st] = StatChip("", STATUS_COLOR[st], lambda k=st: self._set_filter(k))
        for st, chip in self.chips.items():
            chip.set_label(t(f"cmp.s_{st}" if st else "cmp.all", self.lang))
            row.addWidget(chip)
        row.addStretch(1)
        lay.addLayout(row)

        self.split = QSplitter(Qt.Horizontal)
        self.split.setHandleWidth(10)
        self.split.setChildrenCollapsible(False)
        self.table = _table([t(k, self.lang) for k in (
            "cmp.c_status", "col.piece", "cmp.c_old_qty", "cmp.c_new_qty", "cmp.c_cut", "cmp.c_what")])
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((118, 100, 82, 82, 82)):
            self.table.setColumnWidth(i, w)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.split.addWidget(self.table)
        side = QFrame()
        side.setObjectName("Card")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 10, 12, 12)
        self.lbl_item = QLabel()
        self.lbl_item.setObjectName("PartTitle")
        self.lbl_item.setWordWrap(True)
        self.lbl_why = QLabel()
        self.lbl_why.setWordWrap(True)
        self.lbl_why.setTextFormat(Qt.PlainText)
        self.view = OverlayView(self.lang)
        sl.addWidget(self.lbl_item)
        sl.addWidget(self.view, 1)
        sl.addWidget(self.lbl_why)
        self.split.addWidget(side)
        self.split.setSizes([680, 420])
        lay.addWidget(self.split, 1)
        self.lbl_msg = QLabel()
        self.lbl_msg.setObjectName("EmptyText")
        self.lbl_msg.setAlignment(Qt.AlignCenter)
        self.lbl_msg.setWordWrap(True)
        lay.addWidget(self.lbl_msg, 1)

        self.lbl_note = QLabel(t("cmp.note", self.lang))
        self.lbl_note.setObjectName("Muted")
        self.lbl_note.setWordWrap(True)
        lay.addWidget(self.lbl_note)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_csv = _button(t("cmp.csv", self.lang), self._save_csv)
        self.btn_apply = _button("", self.accept, primary=True)
        foot.addWidget(self.btn_csv)
        foot.addStretch(1)
        foot.addWidget(_button(t("dlg.close", self.lang), self.reject))
        foot.addWidget(self.btn_apply)
        lay.addLayout(foot)

        prev = suggest_previous(folder)
        if prev:
            self.load(prev)
        else:
            self._show_message(t("cmp.need_old", self.lang))

    def _show_message(self, text: str):
        """Karşılaştırma yokken tablo yerine açıklama gösterir."""
        self.lbl_msg.setText(text)
        self.lbl_msg.setVisible(bool(text))
        for w in (self.split, self.btn_csv, self.btn_apply, self.lbl_note):
            w.setVisible(not text)
        for st, chip in self.chips.items():
            chip.setVisible(not text and (st is None or chip.count() > 0))

    def _pick(self):
        start = self.base or os.path.dirname(os.path.dirname(os.path.normpath(self.folder)))
        d = QFileDialog.getExistingDirectory(self, t("cmp.pick_title", self.lang), start)
        if d:
            self.load(os.path.normpath(d))

    def load(self, old_dir: str):
        self.base, self.items = old_dir, []
        self.ed_old.setText(old_dir)
        if os.path.normcase(os.path.abspath(old_dir)) == os.path.normcase(os.path.abspath(self.folder)):
            self._show_message(t("cmp.same_dir", self.lang))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            old = analyze_revision(old_dir, self.s)
            # Eski klasörde hiç parça yoksa her şey "yeni" görünürdü; bu yanıltıcıdır
            usable = any(r.kind in (core.KIND_PLATE, core.KIND_BENT) for r in old)
            if usable:
                self.items = compare_revisions(old, analyze_revision(self.folder, self.s), self.lang)
        finally:
            QApplication.restoreOverrideCursor()
        if not usable:
            self._show_message(t("cmp.no_files", self.lang))
            return
        self._fill()

    def _fill(self):
        for st, chip in self.chips.items():
            chip.set(len(self.items) if st is None else sum(i.status == st for i in self.items))
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.items))
        for row, it in enumerate(self.items):
            status = NumItem(t(f"cmp.s_{it.status}", self.lang), STATUSES.index(it.status) * 1e6 + row)
            status.setForeground(QColor(STATUS_COLOR[it.status]))
            status.setData(Qt.UserRole, row)
            why = QTableWidgetItem("  ·  ".join(it.reasons))
            why.setToolTip("\n".join(it.reasons))
            cells = [status, PieceItem(it.piece), NumItem(str(it.qty_old) if it.old else "–", it.qty_old),
                     NumItem(str(it.qty_new) if it.new else "–", it.qty_new),
                     NumItem(str(it.to_cut) if it.to_cut else "–", it.to_cut), why]
            if it.to_cut:
                f = cells[4].font()
                f.setBold(True)
                cells[4].setFont(f)
            for col, cell in enumerate(cells):
                if col in (2, 3, 4):
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, cell)
        self.table.sortByColumn(0, Qt.AscendingOrder)
        self.table.setSortingEnabled(True)
        self._show_message("")
        cut = [i for i in self.items if i.to_cut]
        self.btn_apply.setText(t("cmp.apply", self.lang, n=len(cut), qty=sum(i.to_cut for i in cut)))
        self.btn_apply.setEnabled(bool(cut))
        if not cut:
            self.lbl_note.setText(t("cmp.nothing", self.lang) if all(i.status == SAME for i in self.items) else t("cmp.note", self.lang))
        else:
            self.lbl_note.setText(t("cmp.note", self.lang))
        self._set_filter(None)

    def _set_filter(self, status: str | None):
        self._filter = status
        for k, chip in self.chips.items():
            chip.set_active(k == status)
        first = -1
        for row in range(self.table.rowCount()):
            hide = status is not None and self.items[self.table.item(row, 0).data(Qt.UserRole)].status != status
            self.table.setRowHidden(row, hide)
            if first < 0 and not hide:
                first = row
        if first >= 0:
            self.table.selectRow(first)

    def _on_select(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        it = self.items[self.table.item(rows[0].row(), 0).data(Qt.UserRole)]
        self.lbl_item.setText(f"{it.piece}  ·  {t(f'cmp.s_{it.status}', self.lang)}")
        lines = list(it.reasons)
        if it.old and it.new and it.qty_old != it.qty_new:
            lines.append(f"{t('col.qty', self.lang)}: {it.qty_old} → {it.qty_new}")
        self.lbl_why.setText("\n".join(lines))
        self.lbl_why.setVisible(bool(lines))
        self.view.set_item(it)

    def _save_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, t("cmp.csv", self.lang), os.path.join(self.folder, t("cmp.csv_name", self.lang)), "CSV (*.csv)"
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow([t(k, self.lang) for k in (
                    "cmp.c_status", "col.piece", "cmp.c_old_qty", "cmp.c_new_qty", "cmp.c_cut", "cmp.c_what")])
                for i in self.items:
                    w.writerow([t(f"cmp.s_{i.status}", self.lang), i.piece, i.qty_old, i.qty_new, i.to_cut, "; ".join(i.reasons)])
        except OSError as ex:
            show_warn(self, t("cmp.title", self.lang), str(ex))
            return
        show_info(self, t("cmp.csv", self.lang), path, kind="ok")


class SummaryDialog(QDialog):
    """Kalınlık ve malzemeye göre ağırlık, alan, kesim boyu; altta aynı şekilli parçalar."""

    def __init__(self, parent: QWidget, results: list[core.PartResult], settings: core.Settings):
        super().__init__(parent)
        lang = settings.language
        self.setWindowTitle(t("sum.title", lang))
        self.setWindowIcon(app_icon())
        self.resize(860, 480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 12)
        lay.setSpacing(10)
        self.rows = summary_table(results, lang)
        self.table = _table(self.rows[0])
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setRowCount(len(self.rows) - 1)
        for r, cells in enumerate(self.rows[1:]):
            for c, text in enumerate(cells):
                it = QTableWidgetItem(self._local(text, lang) if c else text)
                it.setTextAlignment((Qt.AlignRight if c else Qt.AlignLeft) | Qt.AlignVCenter)
                if r == len(self.rows) - 2:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.table.setItem(r, c, it)
        for c in range(1, len(self.rows[0])):
            self.table.horizontalHeaderItem(c).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.table, 1)

        notes = [t("sum.note", lang)]
        if settings.bend_section_only and any(r.kind == core.KIND_BENT for r in results):
            notes.append(t("sum.note_sec", lang))
        twins = duplicate_groups(results)
        if twins:
            notes.append(f"{t('sum.twins', lang)}: " + "  ·  ".join(" = ".join(r.piece for r in g) for g in twins))
        lbl = QLabel("\n".join(notes))
        lbl.setObjectName("Muted")
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(lbl)
        foot = QHBoxLayout()
        self.btn_copy = _button(t("sum.copy", lang), lambda: self._copy(lang))
        foot.addWidget(self.btn_copy)
        foot.addStretch(1)
        foot.addWidget(_button(t("dlg.close", lang), self.accept, primary=True))
        lay.addLayout(foot)

    @staticmethod
    def _local(text: str, lang: str) -> str:
        return text if lang == "en" else text.replace(".", ",")

    def _copy(self, lang: str):
        QApplication.clipboard().setText(
            "\n".join("\t".join(self._local(c, lang) if i and c[:1].isdigit() else c for i, c in enumerate(r)) for r in self.rows)
        )
        self.btn_copy.setText(t("sum.copied", lang))
