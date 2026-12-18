"""
Lyta Nest Converter — Tekla DSTV (.nc1) analiz, büküm açınım ve 1:1 DXF/NC1/PDF motoru.
"""
from __future__ import annotations

__version__ = "1.1.0"
APP_SHORT = "Lyta"
APP_NAME = "Lyta Nest Converter"
APP_VERSION = __version__

from lyta.core.config import PartOverride, SETTINGS_PATH, Settings
from lyta.core.models import (
    BendLine,
    ConversionReport,
    Hole,
    KIND_BENT,
    KIND_ERROR,
    KIND_MANUAL,
    KIND_PLATE,
    KIND_SKIP,
    PartResult,
)
from lyta.engine import (
    LytaEngine,
    analyze_directory,
    analyze_file,
    preview_geometry,
    write_outputs,
)

__all__ = [
    "APP_NAME",
    "APP_SHORT",
    "APP_VERSION",
    "BendLine",
    "ConversionReport",
    "Hole",
    "KIND_BENT",
    "KIND_ERROR",
    "KIND_MANUAL",
    "KIND_PLATE",
    "KIND_SKIP",
    "LytaEngine",
    "PartOverride",
    "PartResult",
    "SETTINGS_PATH",
    "Settings",
    "__version__",
    "analyze_directory",
    "analyze_file",
    "preview_geometry",
    "write_outputs",
]
