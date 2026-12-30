"""
Lyta — Temel veri modelleri (Hole, BendLine, PartResult, ConversionReport).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from lyta.core.config import PartOverride
from lyta.core.utils import fmt_mm

KIND_PLATE, KIND_BENT, KIND_MANUAL, KIND_SKIP, KIND_ERROR = "PLATE", "BENT", "MANUAL", "SKIP", "ERROR"


@dataclass
class Hole:
    x: float
    y: float
    d: float
    ex: float = 0.0   # oval delik uzaması (x)
    ey: float = 0.0   # oval delik uzaması (y)


@dataclass
class BendLine:
    x1: float
    y1: float
    x2: float
    y2: float
    angle: float          # Derece (+ yukarı / - aşağı, örn. 90.0, 79.51, -100.49)
    radius: float = 0.0
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)


@dataclass
class PartResult:
    filename: str
    path: str
    kind: str
    piece: str = ""
    profile: str = ""
    material_old: str = ""
    material_new: str = ""
    qty: str = ""
    qty_orig: str = ""
    thickness: float = 0.0
    length: float = 0.0
    width: float = 0.0
    changes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    note: str = ""
    bend_info: dict | None = None
    mark_info: dict | None = None
    override: PartOverride = field(default_factory=PartOverride)
    output_lines: list[str] | None = None
    encoding: str = "utf-8"
    needs_write: bool = False

    @property
    def size_text(self) -> str:
        if self.length and self.width:
            return f"{fmt_mm(self.length)} × {fmt_mm(self.width)}"
        return ""


@dataclass
class ConversionReport:
    """Toplu dönüştürme işleminin özet raporu."""
    ok: int = 0
    err: int = 0
    total: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    written: dict[str, list[str] | str] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    output_dir: str | None = None
    dxf_root_dir: str | None = None
    overview_path: str | None = None
    csv_path: str | None = None
    summary_path: str | None = None
    pdf_path: str | None = None
    pdf_pages: int = 0
    check_path: str | None = None
