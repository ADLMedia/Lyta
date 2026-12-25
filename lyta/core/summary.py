"""
Lyta — Malzeme özeti (kalınlık ve malzemeye göre ağırlık, alan, kesim boyu) ve aynı şekilli parçalar.
"""
from __future__ import annotations

from dataclasses import dataclass

from lyta.core.dstv import map_material
from lyta.core.models import KIND_BENT, KIND_PLATE, PartResult
from lyta.core.shape import Shape, can_flip, same_shape
from lyta.core.utils import parse_qty_int

DENSITY = {"MS": 7.85, "SS": 7.93, "AL": 2.70}      # g/cm³


@dataclass
class SummaryRow:
    material: str
    thickness: float
    kinds: int = 0          # farklı parça sayısı
    qty: int = 0
    area: float = 0.0       # m², delikler düşülmüş
    weight: float = 0.0     # kg
    cut: float = 0.0        # m
    pierces: int = 0


def part_weight(res: PartResult, shape: Shape) -> float:
    """Bir adedin net ağırlığı (kg)."""
    return shape.area * res.thickness * DENSITY[map_material(res.material_old or res.material_new)] / 1e6


def _cuttable(results: list[PartResult]):
    for r in results:
        if r.kind in (KIND_PLATE, KIND_BENT):
            shape = Shape.from_part(r)
            if shape:
                yield r, shape


def material_summary(results: list[PartResult]) -> list[SummaryRow]:
    rows: dict[tuple[str, float], SummaryRow] = {}
    for r, shape in _cuttable(results):
        n = max(0, parse_qty_int(r.qty, default=1))
        key = (r.material_new or r.material_old, round(r.thickness, 2))
        row = rows.setdefault(key, SummaryRow(*key))
        row.kinds += 1
        row.qty += n
        row.area += shape.area * n / 1e6
        row.weight += part_weight(r, shape) * n
        row.cut += shape.cut_length * n / 1e3
        row.pierces += shape.pierces * n
    return [rows[k] for k in sorted(rows)]


def total_row(rows: list[SummaryRow]) -> SummaryRow:
    return SummaryRow("", 0.0, *(sum(getattr(r, f) for r in rows) for f in ("kinds", "qty", "area", "weight", "cut", "pierces")))


def duplicate_groups(results: list[PartResult]) -> list[list[PartResult]]:
    """Pozu farklı olup şekli, kalınlığı ve malzemesi aynı olan parçalar."""
    groups: list[tuple[PartResult, Shape, list[PartResult]]] = []
    for r, shape in _cuttable(results):
        for first, sh, members in groups:
            if (
                first.kind == r.kind and abs(first.thickness - r.thickness) < 0.05
                and first.material_old.upper() == r.material_old.upper() and same_shape(shape, sh, can_flip(r))
            ):
                members.append(r)
                break
        else:
            groups.append((r, shape, [r]))
    return [m for _, _, m in groups if len({x.piece for x in m}) > 1]
