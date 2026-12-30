"""
Lyta Engine — Toplu dönüştürme iş akışı (pipeline) ve başsız (headless) Python API.

Hem masaüstü arayüzü (`lyta.ui`) hem de komut satırı / harici otomasyon betikleri
aynı `LytaEngine` sınıfını kullanır.
"""
from __future__ import annotations

import os
from typing import Callable

from lyta import exporters
from lyta.core.compare import CompareItem, compare_revisions
from lyta.core.config import Settings
from lyta.core.models import (
    ConversionReport,
    KIND_BENT,
    KIND_ERROR,
    KIND_MANUAL,
    KIND_PLATE,
    KIND_SKIP,
    PartResult,
)
from lyta.core.standards import resolve_standard
from lyta.core.utils import detect_project_name, fmt_thk, format_bend_label
from lyta.engine.analyzer import analyze_directory, analyze_file, analyze_revision, preview_geometry
from lyta.i18n import t as tr

ProgressCallback = Callable[
    [int, int, PartResult, list[str] | None, Exception | None], None
]
LogCallback = Callable[[str], None]


def default_output_folder(fmt: str, lang: str) -> str:
    """Çıktı klasörü seçilmediğinde kaynak klasörün altında açılan klasörün adı."""
    if fmt == "BOTH":
        return tr("out.folder_both", lang)
    return "Lyta_NC1" if fmt == "NC1" else "Lyta_DXF"


def write_outputs(
    res: PartResult,
    s: Settings,
    out_dir: str | None,
    used_dxf_names: set[str] | None = None,
) -> list[str]:
    """Seçili çıktı formatına göre NC1 ve/veya DXF dosyalarını klasörler karışmadan diske yazar."""
    written: list[str] = []
    fmt = s.output_format if s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
    skip_nc1_for_bent = res.kind == KIND_BENT and s.bend_section_only
    if fmt == "NC1":
        if skip_nc1_for_bent:
            dxf_base = out_dir or os.path.join(os.path.dirname(res.path), "Lyta_DXF")
            sub = exporters.dxf_category_folder(res, s.language) if s.dxf_group_by_thickness else ""
            dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
            dxf_name = exporters.build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
            written.append(exporters.export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
        else:
            written.append(exporters.write_nc1(res, s, out_dir))
    elif fmt == "DXF":
        dxf_base = out_dir or os.path.join(os.path.dirname(res.path), "Lyta_DXF")
        sub = exporters.dxf_category_folder(res, s.language) if s.dxf_group_by_thickness else ""
        dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
        dxf_name = exporters.build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
        written.append(exporters.export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
    else:  # BOTH
        if out_dir:
            nc1_dir = os.path.join(out_dir, "NC1")
            dxf_base = os.path.join(out_dir, "DXF")
            if not skip_nc1_for_bent:
                written.append(exporters.write_nc1(res, s, nc1_dir))
        else:
            if not skip_nc1_for_bent:
                written.append(exporters.write_nc1(res, s, None))
            dxf_base = os.path.join(os.path.dirname(res.path), "Lyta_DXF")
        sub = exporters.dxf_category_folder(res, s.language) if s.dxf_group_by_thickness else ""
        dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
        dxf_name = exporters.build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
        written.append(exporters.export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
    return written


class LytaEngine:
    """Lyta dönüştürme motoru (arayüzden bağımsız yüksek seviye API)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings: Settings = settings if settings is not None else Settings()

    def analyze_file(self, path: str) -> PartResult:
        """Tek bir DSTV (.nc1) dosyasını analiz eder."""
        return analyze_file(path, self.settings)

    def analyze_directory(self, folder: str) -> list[PartResult]:
        """Bir klasördeki tüm DSTV (.nc1) dosyalarını analiz eder."""
        return analyze_directory(folder, self.settings)

    @staticmethod
    def preview_geometry(res: PartResult) -> dict | None:
        """Parça önizlemesi için 2B kontur, delik ve markalama verisini döner."""
        return preview_geometry(res)

    def resolve_output_dir(self, source_dir: str) -> str | None:
        """Ayarlara göre çıktı klasörünü belirler (None => kaynak klasörü üzerine yaz)."""
        s = self.settings
        fmt = s.output_format if s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
        if fmt != "DXF" and not s.separate_output:
            return None
        txt = (s.output_dir or "").strip()
        if txt:
            return txt
        src = (source_dir or "").strip()
        if not src:
            return None
        return os.path.join(src, default_output_folder(fmt, s.language))

    def compare(self, old_dir: str, new_dir: str) -> list[CompareItem]:
        """İki revizyon klasörünü karşılaştırır."""
        s = self.settings
        return compare_revisions(analyze_revision(old_dir, s), analyze_revision(new_dir, s), s.language)

    def build_package(self, report: ConversionReport, results: list[PartResult], source_dir: str) -> str:
        """Son dönüştürmeyi kesimciye gönderilecek ZIP dosyası yapar (PySide6 gerekir)."""
        return exporters.build_package(report, results, self.settings, source_dir)

    @staticmethod
    def count_kinds(results: list[PartResult]) -> dict[str, int]:
        counts = {k: 0 for k in (KIND_PLATE, KIND_BENT, KIND_MANUAL, KIND_SKIP, KIND_ERROR)}
        for r in results:
            counts[r.kind] = counts.get(r.kind, 0) + 1
        return counts

    def convert(
        self,
        results: list[PartResult],
        source_dir: str,
        output_dir: str | None = None,
        *,
        on_progress: ProgressCallback | None = None,
        on_log: LogCallback | None = None,
    ) -> ConversionReport:
        """Analiz edilmiş parçaları seçili formatlara dönüştürür ve özet rapor döner."""
        s = self.settings
        lang = s.language
        fmt = s.output_format if s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
        todo = [r for r in results if r.kind in (KIND_PLATE, KIND_BENT)]
        counts = self.count_kinds(results)
        src_dir = (source_dir or "").strip()

        dxf_root_dir = (
            (os.path.join(output_dir, "DXF") if output_dir else os.path.join(src_dir, "Lyta_DXF"))
            if fmt == "BOTH"
            else (output_dir or os.path.join(src_dir, "Lyta_DXF"))
        )

        report = ConversionReport(
            ok=0,
            err=0,
            total=len(todo),
            counts=counts,
            output_dir=output_dir,
            dxf_root_dir=dxf_root_dir,
        )
        if not todo:
            return report

        def _log(msg: str) -> None:
            if on_log is not None:
                on_log(msg)

        _log(tr("log.started", lang, fmt=fmt, target=output_dir or tr("log.source_folder", lang)))

        used_dxf_names: set[str] = set()
        csv_rows: list[dict] = []

        for idx, r in enumerate(todo, 1):
            try:
                targets = write_outputs(r, s, output_dir, used_dxf_names=used_dxf_names)
                report.written[r.path] = targets
                for tp in targets:
                    if tp.lower().endswith(".dxf"):
                        bends_list = (r.bend_info or {}).get("bends") or []
                        bends_csv = "; ".join(
                            format_bend_label(
                                b.angle,
                                style="dxf",
                                radius=b.radius,
                                up_word=tr("dxf.up", lang),
                                down_word=tr("dxf.down", lang),
                            )
                            for b in bends_list
                        )
                        csv_dosya = (
                            os.path.join(exporters.dxf_category_folder(r, lang), os.path.basename(tp))
                            if s.dxf_group_by_thickness
                            else os.path.basename(tp)
                        )
                        csv_rows.append({
                            "Poz": r.piece or os.path.splitext(r.filename)[0],
                            "Malzeme": r.material_new or r.material_old,
                            "Kalinlik": fmt_thk(r.thickness) if r.thickness else "",
                            "Adet": r.qty or "1",
                            "Bukumler": bends_csv,
                            "Dosya": csv_dosya,
                        })
                report.ok += 1
                out_names = ", ".join(os.path.basename(tp) for tp in targets)
                _log(f"  ✓ {r.filename} → {out_names}  ·  {r.note}")
                if on_progress is not None:
                    on_progress(idx, len(todo), r, targets, None)
            except Exception as ex:
                report.err += 1
                report.written[r.path] = "HATA"
                report.errors[r.path] = str(ex)
                _log(f"  ✗ {r.filename}  ·  {ex}")
                if on_progress is not None:
                    on_progress(idx, len(todo), r, None, ex)

        proj = s.mark_project_name.strip() or detect_project_name(src_dir)

        if fmt in ("DXF", "BOTH") and s.dxf_export_overview and todo:
            try:
                report.overview_path = exporters.export_overview_dxf(
                    todo,
                    s,
                    os.path.join(dxf_root_dir, tr("out.file_overview", lang)),
                    project_name=proj,
                )
                _log(tr("log.written", lang, path=report.overview_path))
            except Exception as ex:
                _log(tr("log.write_failed", lang, name=tr("out.file_overview", lang), err=ex))

        if fmt in ("DXF", "BOTH") and s.dxf_export_csv and csv_rows:
            try:
                report.csv_path = exporters.write_part_list_csv(csv_rows, dxf_root_dir, lang)
                _log(tr("log.written", lang, path=report.csv_path))
            except Exception as ex:
                _log(tr("log.write_failed", lang, name=tr("out.file_csv", lang), err=ex))

        if s.dxf_export_csv:
            sum_dir = dxf_root_dir if fmt != "NC1" else (output_dir or src_dir)
            try:
                report.summary_path = exporters.write_summary_csv(todo, sum_dir, lang)
                _log(tr("log.written", lang, path=report.summary_path))
            except Exception as ex:
                _log(tr("log.write_failed", lang, name=tr("out.file_summary", lang), err=ex))

        bent_todo = [r for r in todo if r.kind == KIND_BENT and r.bend_info]
        pdf_dir = output_dir or (os.path.join(src_dir, "Lyta_DXF") if fmt == "BOTH" else src_dir)
        if s.export_check_pdf:
            try:
                from lyta.exporters.pdf_check_sheet import export_check_pdf

                report.check_path = export_check_pdf(
                    [r for r in todo if isinstance(report.written.get(r.path), list)],
                    os.path.join(pdf_dir, tr("out.file_check_pdf", lang)),
                    project_name=proj,
                    lang=lang,
                    standard=resolve_standard(s.drawing_standard, lang).code,
                )
                _log(tr("log.written", lang, path=report.check_path))
            except Exception as ex:
                _log(tr("log.write_failed", lang, name=tr("out.file_check_pdf", lang), err=ex))

        if s.export_bend_pdf and bent_todo:
            try:
                # PySide6 bağımlılığı yalnızca PDF üretimi istendiğinde yüklenir
                from lyta.exporters.pdf_bend_sheet import export_bend_pdf

                std = resolve_standard(s.drawing_standard, s.language)
                report.pdf_path = export_bend_pdf(
                    bent_todo,
                    os.path.join(pdf_dir, tr("out.file_bend_pdf", lang)),
                    project_name=proj,
                    dim_mode=s.section_dim_mode,
                    lang=s.language,
                    standard=std.code,
                )
                report.pdf_pages = len(bent_todo)
                _log(tr("log.written", lang, path=report.pdf_path))
            except Exception as ex:
                _log(tr("log.write_failed", lang, name=tr("out.file_bend_pdf", lang), err=ex))

        _log(tr("log.done", lang, ok=report.ok, err=report.err))
        return report
