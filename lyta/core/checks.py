"""
Lyta — Kesim öncesi kontrol: kalınlığa göre küçük delik, kenara veya birbirine çok yakın delikler.
"""
from __future__ import annotations

import math

from lyta.core.config import Settings
from lyta.core.marking import _point_to_segment_dist
from lyta.core.models import Hole
from lyta.core.shape import extract_shape, flatten
from lyta.core.utils import fmt_thk
from lyta.i18n import t


def _seg_gap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    """Kesişmeyen iki doğru parçası arasındaki en kısa uzaklık; kesişiyorsa 0."""
    def side(px, py, s):
        return (s[2] - s[0]) * (py - s[1]) - (s[3] - s[1]) * (px - s[0])

    if side(a[0], a[1], b) * side(a[2], a[3], b) < 0 and side(b[0], b[1], a) * side(b[2], b[3], a) < 0:
        return 0.0
    return min(
        _point_to_segment_dist(a[0], a[1], *b), _point_to_segment_dist(a[2], a[3], *b),
        _point_to_segment_dist(b[0], b[1], *a), _point_to_segment_dist(b[2], b[3], *a),
    )


def _axis(h: Hole) -> tuple[float, float, float, float]:
    return h.x, h.y, h.x + h.ex, h.y + h.ey


def cut_warnings(lines: list[str], thickness: float, s: Settings) -> list[str]:
    """Kesimde sorun çıkarabilecek yerleri kısa uyarılar olarak verir."""
    if thickness <= 0:
        return []
    lang = s.language
    outer, inner, holes = extract_shape(lines)
    out: list[str] = []
    small = sorted({h.d for h in holes if h.d < s.check_hole_ratio * thickness - 0.01})
    if small:
        out.append(t("chk.small_hole", lang, d=", ".join(f"Ø{d:g}" for d in small), t=fmt_thk(thickness)))
    segs = [
        (*p, *q) for ring in (outer, *inner) if len(ring) >= 2
        for pts in (flatten(ring),) for p, q in zip(pts, pts[1:] + pts[:1])
    ]
    limit = s.check_edge_ratio * thickness
    edge = min((_seg_gap(_axis(h), sg) - h.d / 2.0 for h in holes for sg in segs), default=math.inf)
    if edge < 0.05:
        out.append(t("chk.edge_open", lang))
    elif edge < limit - 0.01:
        out.append(t("chk.edge", lang, mm=f"{edge:.1f}", t=fmt_thk(thickness)))
    pair = min(
        (_seg_gap(_axis(a), _axis(b)) - (a.d + b.d) / 2.0 for i, a in enumerate(holes) for b in holes[i + 1:]),
        default=math.inf,
    )
    if pair < 0.05:
        out.append(t("chk.holes_overlap", lang))
    elif pair < limit - 0.01:
        out.append(t("chk.holes", lang, mm=f"{pair:.1f}", t=fmt_thk(thickness)))
    return out
