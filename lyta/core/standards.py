"""
Lyta Core — Teknik resim ve imalat standartları (ISO 128 / DIN ve ASME Y14.3 / ANSI).

Saf Python stdlib; harici bağımlılık yoktur.
"""
from __future__ import annotations

from dataclasses import dataclass

STD_AUTO = "AUTO"
STD_ISO_DIN = "ISO_DIN"
STD_ASME = "ASME"

PROJ_FIRST_ANGLE = "FIRST_ANGLE"   # ISO 128-30 / DIN (Avrupa: Ön üstte, Üst altta)
PROJ_THIRD_ANGLE = "THIRD_ANGLE"   # ASME Y14.3 / ANSI (Amerikan: Üst üstte, Ön altta)


@dataclass(frozen=True)
class DrawingStandardSpec:
    code: str                 # "ISO_DIN" | "ASME"
    label: str                # "ISO 128 / DIN" | "ASME Y14.3 / ANSI"
    short_label: str          # "ISO/DIN" | "ASME"
    projection: str           # "FIRST_ANGLE" | "THIRD_ANGLE"
    paper_size: str           # "A4" | "LETTER"
    default_bend_method: str  # "DIN6935" | "KFACTOR"
    hatch_pattern: str        # "ANSI31"
    hatch_angle: float        # 45.0
    decimal_sep: str          # "," | "."
    date_fmt: str             # "%d.%m.%Y" | "%m/%d/%Y"
    default_unit: str         # "MM"


STANDARDS: dict[str, DrawingStandardSpec] = {
    STD_ISO_DIN: DrawingStandardSpec(
        code=STD_ISO_DIN,
        label="ISO 128 / DIN",
        short_label="ISO/DIN",
        projection=PROJ_FIRST_ANGLE,
        paper_size="A4",
        default_bend_method="DIN6935",
        hatch_pattern="ANSI31",
        hatch_angle=45.0,
        decimal_sep=",",
        date_fmt="%d.%m.%Y",
        default_unit="MM",
    ),
    STD_ASME: DrawingStandardSpec(
        code=STD_ASME,
        label="ASME Y14.3 / ANSI",
        short_label="ASME",
        projection=PROJ_THIRD_ANGLE,
        paper_size="LETTER",
        default_bend_method="KFACTOR",
        hatch_pattern="ANSI31",
        hatch_angle=45.0,
        decimal_sep=".",
        date_fmt="%m/%d/%Y",
        default_unit="MM",
    ),
}


def resolve_standard(std_setting: str | None = STD_AUTO, language: str | None = "tr") -> DrawingStandardSpec:
    """Ayar ve aktif dile göre geçerli teknik resim standardını döner."""
    code = (std_setting or STD_AUTO).strip().upper()
    if code in STANDARDS:
        return STANDARDS[code]
    lang = (language or "tr").strip().lower()
    if lang == "en":
        return STANDARDS[STD_ASME]
    return STANDARDS[STD_ISO_DIN]
