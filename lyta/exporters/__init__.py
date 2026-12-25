"""
Lyta Exporters — Çıktı üreticileri (DXF, Özet DXF, NC1, CSV, A4 PDF).

Not: `pdf_bend_sheet` PySide6 gerektirdiği için başsız (headless) kullanımda
otomatik yüklenmez; ihtiyaç duyulduğunda `from lyta.exporters import pdf_bend_sheet`
şeklinde doğrudan içe aktarılır.
"""
from __future__ import annotations

from importlib import import_module

# ezdxf + numpy yüklemesi yarım saniyeyi aşar; açılışı yavaşlatmasın diye ilk kullanımda yüklenir (PEP 562)
_SOURCES = {
    "build_dxf_filename": "dxf_common",
    "dxf_category_folder": "dxf_common",
    "dxf_thickness_folder": "dxf_common",
    "export_dxf": "dxf_part",
    "export_overview_dxf": "dxf_overview",
    "extract_plate_dxf_geometry": "dxf_common",
    "build_package": "package",
    "summary_table": "csv_report",
    "write_nc1": "nc1",
    "write_summary_csv": "csv_report",
    "write_part_list_csv": "csv_report",
}


def __getattr__(name: str):
    if name not in _SOURCES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(f"{__name__}.{_SOURCES[name]}"), name)


__all__ = [
    "build_package",
    "build_dxf_filename",
    "dxf_category_folder",
    "dxf_thickness_folder",
    "export_dxf",
    "export_overview_dxf",
    "extract_plate_dxf_geometry",
    "write_nc1",
    "summary_table",
    "write_part_list_csv",
    "write_summary_csv",
]
