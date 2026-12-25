"""
Lyta Exporters — Kesimciye gönderilecek tek ZIP: kesim dosyaları, büküm föyü ve parça listeleri.
"""
from __future__ import annotations

import os
import tempfile
import zipfile
from datetime import date

from lyta.core.config import Settings
from lyta.core.models import ConversionReport, PartResult
from lyta.core.standards import resolve_standard
from lyta.core.utils import detect_project_name, safe_filename_part
from lyta.i18n import t


def build_package(report: ConversionReport, results: list[PartResult], s: Settings, source_dir: str) -> str:
    """Son dönüştürmenin dosyalarını paketler. Toplu özet DXF bilerek eklenmez: parçalar iki kez kesilebilir."""
    lang = s.language
    done = [r for r in results if isinstance(report.written.get(r.path), list)]
    if not done:
        raise ValueError(t("dlg.no_parts_msg", lang))
    project = s.mark_project_name.strip() or detect_project_name(source_dir)
    target_dir = report.output_dir or source_dir
    stem = f"{safe_filename_part(project) or 'Lyta'}_{date.today():%Y-%m-%d}"
    path, n = os.path.join(target_dir, stem + ".zip"), 2
    while os.path.exists(path):
        path, n = os.path.join(target_dir, f"{stem}_{n}.zip"), n + 1

    files: list[tuple[str, str]] = []
    for r in done:
        for src in report.written[r.path]:
            if src.lower().endswith(".dxf"):
                root = report.dxf_root_dir or os.path.dirname(src)
                rel = os.path.relpath(src, root)
                files.append((src, os.path.join("DXF", os.path.basename(src) if rel.startswith("..") else rel)))
            else:
                files.append((src, os.path.join("NC1", os.path.basename(src))))
    files += [(p, os.path.basename(p)) for p in (report.pdf_path, report.csv_path, report.summary_path) if p]

    from lyta.exporters.pdf_part_list import export_part_list_pdf

    tmp = path + ".tmp"
    try:
        with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            pdf = export_part_list_pdf(
                done, os.path.join(td, t("out.file_list_pdf", lang)), project, lang,
                resolve_standard(s.drawing_standard, lang).code,
            )
            for src, arc in [*files, (pdf, os.path.basename(pdf))]:
                z.write(src, arc)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path
