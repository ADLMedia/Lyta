"""
Lyta Nest Converter — Tekla DSTV (.nc1) analiz, büküm açınım ve 1:1 DXF/NC1/PDF motoru.
"""
from __future__ import annotations

__version__ = "2.1.0"
APP_SHORT = "Lyta"
APP_NAME = "Lyta Nest Converter"
APP_VERSION = __version__

from lyta.core.config import PartOverride, SETTINGS_PATH, Settings
from lyta.core.standards import DrawingStandardSpec, STANDARDS, resolve_standard
from lyta.core.units import UNIT_INCH, UNIT_MM, fmt_length, fmt_thickness
from lyta.i18n import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, get_language, set_language, t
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
    "DrawingStandardSpec",
    "Hole",
    "KIND_BENT",
    "KIND_ERROR",
    "KIND_MANUAL",
    "KIND_PLATE",
    "KIND_SKIP",
    "LANGUAGE_NAMES",
    "LytaEngine",
    "PartOverride",
    "PartResult",
    "SETTINGS_PATH",
    "STANDARDS",
    "SUPPORTED_LANGUAGES",
    "Settings",
    "UNIT_INCH",
    "UNIT_MM",
    "__version__",
    "analyze_directory",
    "analyze_file",
    "fmt_length",
    "fmt_thickness",
    "get_language",
    "preview_geometry",
    "resolve_standard",
    "set_language",
    "t",
    "write_outputs",
]
