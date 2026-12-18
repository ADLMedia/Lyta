"""
Lyta Core — Ölçü birimi altyapısı (Metrik mm + 3. aşama Imperial inç hazır).

Saf Python stdlib; harici bağımlılık yoktur.
"""
from __future__ import annotations

import math

from lyta.core.utils import fmt_mm, fmt_thk

UNIT_MM = "MM"
UNIT_INCH = "INCH"
UNIT_SYSTEMS = (UNIT_MM, UNIT_INCH)
MM_PER_INCH = 25.4


def normalize_unit(unit: str | None) -> str:
    u = (unit or UNIT_MM).strip().upper()
    return u if u in UNIT_SYSTEMS else UNIT_MM


def to_display(mm: float, unit: str = UNIT_MM) -> float:
    """Milimetre değerini seçili birim sistemine çevirir."""
    if normalize_unit(unit) == UNIT_INCH:
        return mm / MM_PER_INCH
    return mm


def from_display(val: float, unit: str = UNIT_MM) -> float:
    """Seçili birim sistemindeki değeri milimetreye çevirir."""
    if normalize_unit(unit) == UNIT_INCH:
        return val * MM_PER_INCH
    return val


def unit_suffix(unit: str = UNIT_MM) -> str:
    """Kısa birim etiketi ('mm' veya 'in')."""
    return "in" if normalize_unit(unit) == UNIT_INCH else "mm"


def fmt_inch_fraction(mm: float, max_denom: int = 16) -> str:
    """3. aşama Imperial desteği: mm değerini en yakın 1/16 inç kesrine biçimlendirir."""
    inches = mm / MM_PER_INCH
    sign = "-" if inches < 0 else ""
    inches = abs(inches)
    whole = int(math.floor(inches))
    rem = inches - whole
    num = int(round(rem * max_denom))
    if num >= max_denom:
        whole += 1
        num = 0
    if num == 0:
        return f'{sign}{whole}"'
    g = math.gcd(num, max_denom)
    num //= g
    den = max_denom // g
    if whole == 0:
        return f'{sign}{num}/{den}"'
    return f'{sign}{whole}-{num}/{den}"'


def fmt_length(mm: float, unit: str = UNIT_MM, *, fractional: bool = False) -> str:
    """Uzunluğu seçili birimde okunaklı biçimlendirir."""
    if normalize_unit(unit) == UNIT_INCH:
        if fractional:
            return fmt_inch_fraction(mm)
        return f'{mm / MM_PER_INCH:.3f}"'
    return fmt_mm(mm)


def fmt_thickness(mm: float, unit: str = UNIT_MM) -> str:
    """Sac et kalınlığını seçili birimde biçimlendirir."""
    if normalize_unit(unit) == UNIT_INCH:
        return f'{mm / MM_PER_INCH:.3f}"'
    return fmt_thk(mm)
