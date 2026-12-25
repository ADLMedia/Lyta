"""
Lyta — Parça şekli: yaylar dahil alan, kesim boyu ve iki parçanın aynı olup olmadığı (saf Python).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from lyta.core.dstv import _extract_dstv_blocks, parse_contours_with_bulge, parse_data_line
from lyta.core.models import KIND_BENT, BendLine, Hole, PartResult

Vertex = tuple[float, float, float]     # x, y, bulge (sonraki köşeye giden yay)
Point = tuple[float, float]
TOL = 0.15                              # mm; bundan küçük fark NC1 yuvarlamasıdır


def dstv_points_to_lwpoly(pts_r: list[Vertex]) -> list[Vertex]:
    """DSTV kontur noktalarını (x, y, radyüs) kapalı LWPOLYLINE (x, y, bulge) listesine çevirir."""
    cleaned: list[Vertex] = []
    for x, y, r in pts_r:
        if cleaned and math.hypot(x - cleaned[-1][0], y - cleaned[-1][1]) < 1e-4:
            if abs(r) > 1e-6:
                cleaned[-1] = (cleaned[-1][0], cleaned[-1][1], r)
            continue
        cleaned.append((x, y, r))
    if len(cleaned) >= 3 and math.hypot(cleaned[-1][0] - cleaned[0][0], cleaned[-1][1] - cleaned[0][1]) < 0.01:
        cleaned.pop()
    if len(cleaned) < 2:
        return []

    n = len(cleaned)
    out: list[Vertex] = []
    for i in range(n):
        x0, y0, r0 = cleaned[i]
        x1, y1, _ = cleaned[(i + 1) % n]
        bulge = 0.0
        if abs(r0) > 1e-6:
            chord = math.hypot(x1 - x0, y1 - y0)
            if chord > 1e-6 and abs(r0) >= chord / 2.0 - 1e-3:
                rad = max(abs(r0), chord / 2.0)
                half_angle = math.asin(min(1.0, chord / (2.0 * rad)))
                bulge = math.copysign(math.tan(half_angle / 2.0), r0)
        out.append((round(x0, 4), round(y0, 4), bulge))
    return out


def extract_shape(lines: list[str]) -> tuple[list[Vertex], list[list[Vertex]], list[Hole]]:
    """Dış kontur (bulge'lu), iç konturlar ve tekrarları ayıklanmış delikler."""
    outer: list[Vertex] = []
    inner: list[list[Vertex]] = []
    holes: list[Hole] = []
    seen: set[tuple[float, ...]] = set()
    for tag, bl in _extract_dstv_blocks(lines):
        if tag in ("AK", "IK"):
            pts_r = parse_contours_with_bulge(bl).get("v")
            if not pts_r:
                continue
            poly = dstv_points_to_lwpoly(pts_r)
            if tag == "AK":
                outer = outer or poly
            elif len(poly) >= 3:
                inner.append(poly)
        elif tag == "BO":
            for ln in bl:
                face, toks = parse_data_line(ln)
                if face not in (None, "v") or len(toks) < 3 or toks[2][0] <= 0:
                    continue
                ex = ey = 0.0
                if len(toks) >= 7 and toks[3][1] == "l":
                    ex, ey = toks[4][0], toks[5][0]
                hl = Hole(toks[0][0], toks[1][0], toks[2][0], ex, ey)
                key = tuple(round(v, 3) for v in (hl.x, hl.y, hl.d, hl.ex, hl.ey))
                if key not in seen:
                    seen.add(key)
                    holes.append(hl)
    return outer, inner, holes


def _arc(a: Vertex, b: Vertex) -> tuple[float, float, float, float, float]:
    """Bulge'lu kenarın merkezi, yarıçapı, başlangıç açısı ve işaretli taraması."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    chord = math.hypot(dx, dy)
    sweep = 4.0 * math.atan(a[2])
    rad = chord / (2.0 * math.sin(abs(sweep) / 2.0))
    off = rad * math.cos(abs(sweep) / 2.0) * math.copysign(1.0, sweep)
    cx = (a[0] + b[0]) / 2.0 - dy / chord * off
    cy = (a[1] + b[1]) / 2.0 + dx / chord * off
    return cx, cy, rad, math.atan2(a[1] - cy, a[0] - cx), sweep


def _edges(ring: list[Vertex]):
    return zip(ring, ring[1:] + ring[:1])


def flatten(ring: list[Vertex], step_deg: float = 7.5) -> list[Point]:
    """Yayları kısa doğrulara bölerek nokta listesi verir."""
    out: list[Point] = []
    for a, b in _edges(ring):
        out.append((a[0], a[1]))
        if abs(a[2]) > 1e-9:
            cx, cy, rad, st, sweep = _arc(a, b)
            n = max(2, math.ceil(abs(math.degrees(sweep)) / step_deg))
            out += [
                (cx + rad * math.cos(st + sweep * k / n), cy + rad * math.sin(st + sweep * k / n)) for k in range(1, n)
            ]
    return out


def ring_area(ring: list[Vertex]) -> float:
    total = 0.0
    for a, b in _edges(ring):
        total += (a[0] * b[1] - b[0] * a[1]) / 2.0
        if abs(a[2]) > 1e-9:
            _, _, rad, _, sweep = _arc(a, b)
            total += rad * rad * (sweep - math.sin(sweep)) / 2.0
    return abs(total)


def ring_length(ring: list[Vertex]) -> float:
    total = 0.0
    for a, b in _edges(ring):
        if abs(a[2]) > 1e-9:
            _, _, rad, _, sweep = _arc(a, b)
            total += rad * abs(sweep)
        else:
            total += math.hypot(b[0] - a[0], b[1] - a[1])
    return total


def _corners(ring: list[Vertex]) -> list[Vertex]:
    """Düz kenarın ortasındaki gereksiz noktaları atar."""
    out: list[Vertex] = []
    n = len(ring)
    for i, (x, y, b) in enumerate(ring):
        px, py, pb = ring[i - 1]
        nx, ny, _ = ring[(i + 1) % n]
        if abs(b) < 1e-9 and abs(pb) < 1e-9:
            base = math.hypot(nx - px, ny - py)
            if base > 1e-6 and abs((nx - px) * (y - py) - (ny - py) * (x - px)) / base < 0.02:
                continue
        out.append((x, y, b))
    return out


@dataclass
class Shape:
    """Parçanın kesilen şekli; `marks` konumuyla birlikte karşılaştırılan bütün özellikleridir."""
    outer: list[Vertex]
    inner: list[list[Vertex]]
    holes: list[Hole]
    bends: list[BendLine] = field(default_factory=list)

    def __post_init__(self):
        flat = flatten(self.outer) or [(0.0, 0.0)]
        xs, ys = [p[0] for p in flat], [p[1] for p in flat]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        self.area = max(0.0, ring_area(self.outer) - sum(map(ring_area, self.inner)) - sum(
            math.pi * h.d ** 2 / 4.0 + math.hypot(h.ex, h.ey) * h.d for h in self.holes
        ))
        self.cut_length = ring_length(self.outer) + sum(map(ring_length, self.inner)) + sum(
            math.pi * h.d + 2.0 * math.hypot(h.ex, h.ey) for h in self.holes
        )
        self.pierces = (1 if self.outer else 0) + len(self.inner) + len(self.holes)
        marks: list[tuple[str, float, float, float]] = []
        for ring in (self.outer, *self.inner):
            for x, y, _ in _corners(ring):
                marks.append(("p", 0.0, x, y))
            for a, b in _edges(ring):
                if abs(a[2]) > 1e-9:
                    cx, cy, rad, st, sweep = _arc(a, b)
                    marks.append(("a", 0.0, cx + rad * math.cos(st + sweep / 2), cy + rad * math.sin(st + sweep / 2)))
        for h in self.holes:
            if math.hypot(h.ex, h.ey) > 1e-6:
                marks += [("s", h.d, h.x, h.y), ("s", h.d, h.x + h.ex, h.y + h.ey)]
            else:
                marks.append(("h", h.d, h.x, h.y))
        for b in self.bends:
            marks += [("b", b.angle, b.x1, b.y1), ("b", b.angle, b.x2, b.y2)]
        self.marks = marks

    @classmethod
    def from_part(cls, res: PartResult) -> "Shape | None":
        if not res.output_lines:
            return None
        outer, inner, holes = extract_shape(res.output_lines)
        if len(outer) < 2:
            return None
        return cls(outer, inner, holes, list((res.bend_info or {}).get("bends") or []))


Transform = tuple[bool, int, float, float]      # ayna, 90° dönüş sayısı, dx, dy


def apply_transform(tr: Transform, x: float, y: float) -> Point:
    mirror, rot, dx, dy = tr
    if mirror:
        x = -x
    for _ in range(rot):
        x, y = -y, x
    return x + dx, y + dy


def _moved_box(tr: Transform, box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    ax, ay = apply_transform(tr, box[0], box[1])
    bx, by = apply_transform(tr, box[2], box[3])
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def _matched(a: Shape, b: Shape, tr: Transform) -> int:
    """tr ile taşınan a'nın b'de yeri ve değeri tutan özellik sayısı."""
    free = list(b.marks)
    n = 0
    for kind, val, x, y in a.marks:
        x, y = apply_transform(tr, x, y)
        for i, (k2, v2, x2, y2) in enumerate(free):
            if kind == k2 and abs(val - v2) <= 0.11 and abs(x - x2) <= TOL and abs(y - y2) <= TOL:
                free.pop(i)
                n += 1
                break
    return n


def _turns(a: Shape, b: Shape, mirror: bool):
    for mir in (False, True) if mirror else (False,):
        for rot in range(4):
            bx = _moved_box((mir, rot, 0.0, 0.0), a.box)
            yield mir, rot, bx


def same_shape(a: Shape | None, b: Shape | None, mirror: bool = False) -> bool:
    """Döndürülmüş hali de aynı sayılır; mirror: ters çevrilebilen düz sacda aynalısı da aynıdır."""
    if a is None or b is None:
        return a is b
    if (
        len(a.marks) != len(b.marks)
        or abs(a.area - b.area) > max(2.0, 0.0005 * b.area)
        or abs(a.cut_length - b.cut_length) > max(1.0, 0.001 * b.cut_length)
    ):
        return False
    w, h = b.box[2] - b.box[0], b.box[3] - b.box[1]
    return any(
        abs(bx[2] - bx[0] - w) <= TOL and abs(bx[3] - bx[1] - h) <= TOL
        and _matched(a, b, (mir, rot, b.box[0] - bx[0], b.box[1] - bx[1])) == len(b.marks)
        for mir, rot, bx in _turns(a, b, mirror)
    )


def best_overlay(a: Shape, b: Shape, mirror: bool = False) -> Transform:
    """Eski şekli yeninin üstüne en çok ortak nokta tutacak biçimde oturtur."""
    best: tuple[int, Transform] | None = None
    for mir, rot, bx in _turns(a, b, mirror):
        for sx, sy in ((0, 1), (2, 1), (0, 3), (2, 3)):
            tr = (mir, rot, b.box[sx] - bx[sx], b.box[sy] - bx[sy])
            n = _matched(a, b, tr)
            if best is None or n > best[0]:
                best = (n, tr)
    return best[1]


def can_flip(res: PartResult) -> bool:
    return res.kind != KIND_BENT
