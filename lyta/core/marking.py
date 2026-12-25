"""
Lyta — Lazer markalama vektör fontu (STICK_FONT), metin yerleşimi ve DSTV SI bloğu.
"""
from __future__ import annotations

import math
import re
import unicodedata

from lyta.core.config import PartOverride, Settings
from lyta.core.models import BendLine, Hole
from lyta.core.utils import (
    _TR_UPPER,
    detect_project_name,
    format_bend_label,
    sanitize_mark_text,
)
from lyta.i18n import t as tr

# Tek çizgili vektör font (x in [0, 0.50], y in [0, 1.00], advance = 0.62)
STICK_FONT: dict[str, list[list[tuple[float, float]]]] = {
    " ": [],
    "A": [[(0.0, 0.0), (0.25, 1.0), (0.50, 0.0)], [(0.09, 0.36), (0.41, 0.36)]],
    "B": [[(0.0, 0.0), (0.0, 1.0), (0.34, 1.0), (0.48, 0.88), (0.48, 0.64), (0.34, 0.52), (0.0, 0.52)],
          [(0.34, 0.52), (0.50, 0.38), (0.50, 0.14), (0.34, 0.0), (0.0, 0.0)]],
    "C": [[(0.50, 0.82), (0.36, 1.0), (0.14, 1.0), (0.0, 0.82), (0.0, 0.18), (0.14, 0.0), (0.36, 0.0), (0.50, 0.18)]],
    "Ç": [[(0.50, 0.84), (0.36, 1.0), (0.14, 1.0), (0.0, 0.84), (0.0, 0.30), (0.14, 0.14), (0.36, 0.14), (0.50, 0.30)],
          [(0.25, 0.14), (0.25, 0.02), (0.14, 0.0)]],
    "D": [[(0.0, 0.0), (0.0, 1.0), (0.32, 1.0), (0.50, 0.80), (0.50, 0.20), (0.32, 0.0), (0.0, 0.0)]],
    "E": [[(0.50, 1.0), (0.0, 1.0), (0.0, 0.0), (0.50, 0.0)], [(0.0, 0.52), (0.38, 0.52)]],
    "F": [[(0.50, 1.0), (0.0, 1.0), (0.0, 0.0)], [(0.0, 0.52), (0.38, 0.52)]],
    "G": [[(0.50, 0.82), (0.36, 1.0), (0.14, 1.0), (0.0, 0.82), (0.0, 0.18), (0.14, 0.0), (0.38, 0.0), (0.50, 0.16), (0.50, 0.46), (0.28, 0.46)]],
    "Ğ": [[(0.50, 0.64), (0.36, 0.78), (0.14, 0.78), (0.0, 0.64), (0.0, 0.14), (0.14, 0.0), (0.38, 0.0), (0.50, 0.14), (0.50, 0.38), (0.28, 0.38)],
          [(0.12, 0.96), (0.20, 0.86), (0.30, 0.86), (0.38, 0.96)]],
    "H": [[(0.0, 0.0), (0.0, 1.0)], [(0.50, 0.0), (0.50, 1.0)], [(0.0, 0.52), (0.50, 0.52)]],
    "I": [[(0.14, 1.0), (0.36, 1.0)], [(0.25, 1.0), (0.25, 0.0)], [(0.14, 0.0), (0.36, 0.0)]],
    "İ": [[(0.14, 0.78), (0.36, 0.78)], [(0.25, 0.78), (0.25, 0.0)], [(0.14, 0.0), (0.36, 0.0)],
          [(0.25, 0.88), (0.25, 1.0)]],
    "J": [[(0.45, 1.0), (0.45, 0.18), (0.32, 0.0), (0.12, 0.0), (0.0, 0.18)]],
    "K": [[(0.0, 0.0), (0.0, 1.0)], [(0.50, 1.0), (0.0, 0.42)], [(0.14, 0.58), (0.50, 0.0)]],
    "L": [[(0.0, 1.0), (0.0, 0.0), (0.50, 0.0)]],
    "M": [[(0.0, 0.0), (0.0, 1.0), (0.25, 0.42), (0.50, 1.0), (0.50, 0.0)]],
    "N": [[(0.0, 0.0), (0.0, 1.0), (0.50, 0.0), (0.50, 1.0)]],
    "O": [[(0.14, 0.0), (0.36, 0.0), (0.50, 0.18), (0.50, 0.82), (0.36, 1.0), (0.14, 1.0), (0.0, 0.82), (0.0, 0.18), (0.14, 0.0)]],
    "Ö": [[(0.14, 0.0), (0.36, 0.0), (0.50, 0.14), (0.50, 0.64), (0.36, 0.78), (0.14, 0.78), (0.0, 0.64), (0.0, 0.14), (0.14, 0.0)],
          [(0.14, 0.88), (0.14, 1.0)], [(0.36, 0.88), (0.36, 1.0)]],
    "P": [[(0.0, 0.0), (0.0, 1.0), (0.36, 1.0), (0.50, 0.86), (0.50, 0.62), (0.36, 0.48), (0.0, 0.48)]],
    "Q": [[(0.14, 0.0), (0.36, 0.0), (0.50, 0.18), (0.50, 0.82), (0.36, 1.0), (0.14, 1.0), (0.0, 0.82), (0.0, 0.18), (0.14, 0.0)],
          [(0.28, 0.24), (0.50, 0.0)]],
    "R": [[(0.0, 0.0), (0.0, 1.0), (0.36, 1.0), (0.50, 0.86), (0.50, 0.62), (0.36, 0.48), (0.0, 0.48)],
          [(0.24, 0.48), (0.50, 0.0)]],
    "S": [[(0.50, 0.84), (0.36, 1.0), (0.14, 1.0), (0.0, 0.84), (0.0, 0.66), (0.14, 0.54), (0.36, 0.48), (0.50, 0.34), (0.50, 0.16), (0.36, 0.0), (0.14, 0.0), (0.0, 0.16)]],
    "Ş": [[(0.50, 0.86), (0.36, 1.0), (0.14, 1.0), (0.0, 0.86), (0.0, 0.70), (0.14, 0.60), (0.36, 0.54), (0.50, 0.42), (0.50, 0.28), (0.36, 0.14), (0.14, 0.14), (0.0, 0.28)],
          [(0.25, 0.14), (0.25, 0.02), (0.14, 0.0)]],
    "T": [[(0.0, 1.0), (0.50, 1.0)], [(0.25, 1.0), (0.25, 0.0)]],
    "U": [[(0.0, 1.0), (0.0, 0.18), (0.14, 0.0), (0.36, 0.0), (0.50, 0.18), (0.50, 1.0)]],
    "Ü": [[(0.0, 0.78), (0.0, 0.14), (0.14, 0.0), (0.36, 0.0), (0.50, 0.14), (0.50, 0.78)],
          [(0.14, 0.88), (0.14, 1.0)], [(0.36, 0.88), (0.36, 1.0)]],
    "V": [[(0.0, 1.0), (0.25, 0.0), (0.50, 1.0)]],
    "W": [[(0.0, 1.0), (0.12, 0.0), (0.25, 0.56), (0.38, 0.0), (0.50, 1.0)]],
    "X": [[(0.0, 1.0), (0.50, 0.0)], [(0.50, 1.0), (0.0, 0.0)]],
    "Y": [[(0.0, 1.0), (0.25, 0.50), (0.50, 1.0)], [(0.25, 0.50), (0.25, 0.0)]],
    "Z": [[(0.0, 1.0), (0.50, 1.0), (0.0, 0.0), (0.50, 0.0)]],
    "0": [[(0.14, 0.0), (0.36, 0.0), (0.50, 0.18), (0.50, 0.82), (0.36, 1.0), (0.14, 1.0), (0.0, 0.82), (0.0, 0.18), (0.14, 0.0)],
          [(0.04, 0.18), (0.46, 0.82)]],
    "1": [[(0.10, 0.80), (0.26, 1.0), (0.26, 0.0)], [(0.10, 0.0), (0.42, 0.0)]],
    "2": [[(0.0, 0.80), (0.14, 1.0), (0.36, 1.0), (0.50, 0.80), (0.50, 0.62), (0.0, 0.0), (0.50, 0.0)]],
    "3": [[(0.0, 0.84), (0.14, 1.0), (0.36, 1.0), (0.50, 0.84), (0.50, 0.64), (0.36, 0.52), (0.18, 0.52)],
          [(0.36, 0.52), (0.50, 0.38), (0.50, 0.16), (0.36, 0.0), (0.14, 0.0), (0.0, 0.16)]],
    "4": [[(0.38, 0.0), (0.38, 1.0), (0.0, 0.34), (0.50, 0.34)]],
    "5": [[(0.50, 1.0), (0.04, 1.0), (0.02, 0.56), (0.36, 0.56), (0.50, 0.42), (0.50, 0.16), (0.36, 0.0), (0.12, 0.0), (0.0, 0.14)]],
    "6": [[(0.46, 0.86), (0.34, 1.0), (0.14, 1.0), (0.0, 0.80), (0.0, 0.18), (0.14, 0.0), (0.36, 0.0), (0.50, 0.18), (0.50, 0.38), (0.36, 0.52), (0.0, 0.52)]],
    "7": [[(0.0, 1.0), (0.50, 1.0), (0.16, 0.0)]],
    "8": [[(0.14, 0.52), (0.0, 0.66), (0.0, 0.84), (0.14, 1.0), (0.36, 1.0), (0.50, 0.84), (0.50, 0.66), (0.36, 0.52), (0.14, 0.52), (0.0, 0.36), (0.0, 0.16), (0.14, 0.0), (0.36, 0.0), (0.50, 0.16), (0.50, 0.36), (0.36, 0.52)]],
    "9": [[(0.50, 0.48), (0.14, 0.48), (0.0, 0.62), (0.0, 0.84), (0.14, 1.0), (0.36, 1.0), (0.50, 0.84), (0.50, 0.18), (0.36, 0.0), (0.14, 0.0), (0.02, 0.14)]],
    "-": [[(0.06, 0.48), (0.44, 0.48)]],
    "_": [[(0.0, 0.04), (0.50, 0.04)]],
    "/": [[(0.04, 0.0), (0.46, 1.0)]],
    ".": [[(0.22, 0.0), (0.28, 0.0), (0.28, 0.08), (0.22, 0.08), (0.22, 0.0)]],
    ":": [[(0.22, 0.08), (0.28, 0.08), (0.28, 0.16), (0.22, 0.16), (0.22, 0.08)],
          [(0.22, 0.56), (0.28, 0.56), (0.28, 0.64), (0.22, 0.64), (0.22, 0.56)]],
    "(": [[(0.38, 1.0), (0.18, 0.72), (0.18, 0.28), (0.38, 0.0)]],
    ")": [[(0.12, 1.0), (0.32, 0.72), (0.32, 0.28), (0.12, 0.0)]],
    "+": [[(0.25, 0.20), (0.25, 0.80)], [(0.02, 0.50), (0.48, 0.50)]],
    "*": [[(0.25, 0.26), (0.25, 0.74)], [(0.04, 0.38), (0.46, 0.62)], [(0.04, 0.62), (0.46, 0.38)]],
    "°": [[(0.16, 0.84), (0.25, 0.96), (0.36, 0.84), (0.25, 0.72), (0.16, 0.84)]],
}

def sanitize_dxf_text(text: str) -> str:
    """DXF vektör yazısı için Türkçe karakterleri (ÇĞİÖŞÜ) koruyarak metni normalize eder."""
    up = text.translate(_TR_UPPER).upper()
    out_chars: list[str] = []
    for ch in up:
        if ch in STICK_FONT:
            out_chars.append(ch)
        else:
            norm = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode("ascii").upper()
            if norm:
                for nc_ch in norm:
                    out_chars.append(nc_ch if nc_ch in STICK_FONT else " ")
            else:
                out_chars.append(" ")
    cleaned = re.sub(r"\s+", " ", "".join(out_chars)).strip()
    return cleaned[:48]


def build_mark_text(
    piece: str, folder: str, s: Settings, ov: PartOverride, *, preserve_turkish: bool = False
) -> str:
    """Parça için yazılacak markalama metnini oluşturur. Boş ise markalama yapılmaz."""
    clean_fn = sanitize_dxf_text if preserve_turkish else sanitize_mark_text
    if ov.mark_text is not None:
        return clean_fn(ov.mark_text)
    if not s.mark_enabled:
        return ""
    parts: list[str] = []
    if s.mark_include_project:
        proj = s.mark_project_name.strip() or detect_project_name(folder)
        if proj:
            parts.append(proj)
    if s.mark_custom_text.strip():
        parts.append(s.mark_custom_text.strip())
    if s.mark_include_piece and piece.strip():
        parts.append(piece.strip())
    return clean_fn(" - ".join(parts))


def build_vector_text_strokes(
    text: str,
    x: float,
    y: float,
    height: float,
    angle_deg: float = 0.0,
    bounds: tuple[float, float, float, float] | None = None,
) -> list[list[tuple[float, float]]]:
    """Tek çizgili stick-font stroke koordinatlarını (DXF ve önizleme için) üretir."""
    cleaned = sanitize_dxf_text(text)
    if not cleaned or height <= 0:
        return []

    def _render(h_val: float, ox: float, oy: float) -> list[list[tuple[float, float]]]:
        rad = math.radians(angle_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        out: list[list[tuple[float, float]]] = []
        for idx, ch in enumerate(cleaned):
            glyph = STICK_FONT.get(ch, [])
            x_off = idx * 0.62
            for poly in glyph:
                if len(poly) < 2:
                    continue
                pts: list[tuple[float, float]] = []
                for gx, gy in poly:
                    lx = (x_off + gx) * h_val
                    ly = gy * h_val
                    wx = ox + lx * ca - ly * sa
                    wy = oy + lx * sa + ly * ca
                    pts.append((round(wx, 3), round(wy, 3)))
                out.append(pts)
        return out

    strokes = _render(height, x, y)
    if bounds and strokes:
        bx0, by0, bx1, by1 = bounds
        xs = [pt[0] for s_pts in strokes for pt in s_pts]
        ys = [pt[1] for s_pts in strokes for pt in s_pts]
        pad = 0.4
        overflow = (min(xs) < bx0 + pad or max(xs) > bx1 - pad or min(ys) < by0 + pad or max(ys) > by1 - pad)
        if overflow:
            avail_x = max(1.0, (bx1 - bx0) - 2.0 * pad)
            avail_y = max(1.0, (by1 - by0) - 2.0 * pad)
            span_x = max(max(xs) - min(xs), 1e-3)
            span_y = max(max(ys) - min(ys), 1e-3)
            scale = min(1.0, avail_x / span_x, avail_y / span_y) * 0.96
            strokes = _render(max(2.0, height * scale), x, y)
            xs = [pt[0] for s_pts in strokes for pt in s_pts]
            ys = [pt[1] for s_pts in strokes for pt in s_pts]
            dx = 0.0
            dy = 0.0
            if min(xs) < bx0 + pad:
                dx = (bx0 + pad) - min(xs)
            elif max(xs) > bx1 - pad:
                dx = (bx1 - pad) - max(xs)
            if min(ys) < by0 + pad:
                dy = (by0 + pad) - min(ys)
            elif max(ys) > by1 - pad:
                dy = (by1 - pad) - max(ys)
            if dx or dy:
                strokes = [[(round(px + dx, 3), round(py + dy, 3)) for px, py in s_pts] for s_pts in strokes]
    return strokes


def build_dashed_segments(
    x0: float, x1: float, dash: float = 12.0, gap: float = 8.0, margin: float = 4.0
) -> list[tuple[float, float]]:
    """[x0, x1] aralığına ortalanmış simetrik kesik çizgi segmentleri üretir."""
    span = x1 - x0
    usable = span - 2.0 * margin
    if usable <= 2.0:
        return [(round(x0, 2), round(x1, 2))]
    if usable <= dash:
        return [(round(x0 + margin, 2), round(x1 - margin, 2))]
    step = dash + gap
    count = max(1, int((usable + gap) // step))
    total = count * dash + (count - 1) * gap
    sx0 = x0 + (span - total) / 2.0
    return [(round(sx0 + i * step, 2), round(sx0 + i * step + dash, 2)) for i in range(count)]


def build_dashed_segments_2d(
    x1: float, y1: float, x2: float, y2: float,
    dash: float = 12.0, gap: float = 8.0, margin: float = 4.0,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Herhangi bir 2B büküm çizgisi boyunca simetrik kesik çizgi segmentleri üretir."""
    length = math.hypot(x2 - x1, y2 - y1)
    if length < 1e-3:
        return []
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    out: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for s0, s1 in build_dashed_segments(0.0, length, dash, gap, margin):
        out.append((
            (round(x1 + ux * s0, 2), round(y1 + uy * s0, 2)),
            (round(x1 + ux * s1, 2), round(y1 + uy * s1, 2)),
        ))
    return out

def _point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    len2 = dx * dx + dy * dy
    if len2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


CHAR_W = 0.62        # karakter ilerlemesi / yazı yüksekliği
MIN_MARK_H = 4       # mm; bundan küçük yazı okunmaz
_Seg = tuple[float, float, float, float, float]   # x1, y1, x2, y2, bırakılacak boşluk


class _FreeSpace:
    """Yazının kesim konturuna, boşluklara, deliklere ve bükümlere değmeden sığacağı yerleri bulur.

    Geometri yazı yatay olacak şekilde -angle kadar döndürülür. Her engel, çevresinde boşluk bırakılacak bir
    doğru parçasıdır; belli bir satırda yazı merkezinin giremeyeceği aralıklar bunlardan doğrudan çıkar.
    """

    def __init__(self, rings, holes: list[Hole], bends: list[BendLine], angle: float,
                 clear: float, bend_clear: float, boxes=()):
        self.ca, self.sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        self.rings = [[self.to_local(*pt) for pt in ring] for ring in rings if len(ring) >= 3]
        self.segs: list[_Seg] = []
        for ring in self.rings:
            for (xa, ya), (xb, yb) in zip(ring, ring[1:] + ring[:1]):
                self.segs.append((xa, ya, xb, yb, clear))
        for h in holes:
            self._add(h.x, h.y, h.x + h.ex, h.y + h.ey, h.d / 2.0 + clear)
        for bl in bends:
            self._add(bl.x1, bl.y1, bl.x2, bl.y2, bend_clear)
        for x0, y0, x1, y1 in boxes:
            self._add(x0, y0, x1, y1, clear)
            self._add(x0, y1, x1, y0, clear)

    def _add(self, x1: float, y1: float, x2: float, y2: float, pad: float) -> None:
        self.segs.append((*self.to_local(x1, y1), *self.to_local(x2, y2), pad))

    def to_local(self, x: float, y: float) -> tuple[float, float]:
        return x * self.ca + y * self.sa, -x * self.sa + y * self.ca

    def to_plate(self, x: float, y: float) -> tuple[float, float]:
        return x * self.ca - y * self.sa, x * self.sa + y * self.ca

    def _inside(self, x: float, y: float) -> bool:
        odd = False
        for ring in self.rings:
            for (xa, ya), (xb, yb) in zip(ring, ring[1:] + ring[:1]):
                if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
                    odd = not odd
        return odd

    def row(self, cy: float, w: float, h: float) -> list[tuple[float, float]]:
        """Merkezi cy yüksekliğinde olan w × h kutu için serbest merkez x aralıkları."""
        blocked: list[tuple[float, float]] = []
        for x1, y1, x2, y2, pad in self.segs:
            lo, hi = cy - h / 2.0 - pad, cy + h / 2.0 + pad
            if max(y1, y2) <= lo or min(y1, y2) >= hi:
                continue
            if abs(y2 - y1) > 1e-9:
                f1, f2 = sorted(((lo - y1) / (y2 - y1), (hi - y1) / (y2 - y1)))
                f1, f2 = max(0.0, f1), min(1.0, f2)
                x1, x2 = x1 + (x2 - x1) * f1, x1 + (x2 - x1) * f2
            blocked.append((min(x1, x2) - w / 2.0 - pad, max(x1, x2) + w / 2.0 + pad))
        blocked.sort()
        free: list[tuple[float, float]] = []
        for i, (x_lo, x_hi) in enumerate(blocked):
            if i == 0:
                end = x_hi
                continue
            if x_lo > end + 1e-6 and self._inside((end + x_lo) / 2.0, cy):
                free.append((end, x_lo))
            end = max(end, x_hi)
        return free

    def mark(self, cx: float, cy: float, w: float, h: float, angle: float) -> dict:
        """Yerel merkezden DXF/SI başlangıç noktası ve plaka üzerindeki kapsayan kutu."""
        corners = [self.to_plate(cx + sx * w / 2.0, cy + sy * h / 2.0) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        return {
            "x": round(corners[0][0], 2),
            "y": round(corners[0][1], 2),
            "angle": round(angle, 2),
            "height": int(round(h)),
            "rect": (round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)),
        }


def _heights(pref: float) -> list[int]:
    top = max(MIN_MARK_H, int(round(pref)))
    return list(range(top, MIN_MARK_H - 1, -1))


def place_mark_text(
    outer_pts: list[tuple[float, float]],
    holes: list[Hole],
    text: str,
    pref_height: float,
    bend_y: float | None = None,
    bends: list[BendLine] | None = None,
    inner: list[list[tuple[float, float]]] | None = None,
) -> dict | None:
    """Yazıyı parçanın dolu yerine koyar: kenar, iç boşluk, delik ve bükümlere değmez.

    İstenen yükseklikte yer yoksa yazı küçültülür; en küçük boyda da sığmıyorsa None döner.
    """
    if len(outer_pts) < 3 or not text:
        return None
    xs = [pt[0] for pt in outer_pts]
    ys = [pt[1] for pt in outer_pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bend_list = list(bends or [])
    if bend_y is not None and not bend_list:
        bend_list = [BendLine(x0, bend_y, x1, bend_y, 90.0)]

    # Hedef: bükümlerin ayırdığı en geniş kolun ortası
    def _widest_mid(lo: float, hi: float, cuts: list[float]) -> float:
        pts = sorted([lo, hi, *cuts])
        a, b = max(zip(pts, pts[1:]), key=lambda q: q[1] - q[0])
        return (a + b) / 2.0

    target = (
        _widest_mid(x0, x1, [b.x1 for b in bend_list if abs(b.x1 - b.x2) <= 1.0]),
        _widest_mid(y0, y1, [b.y1 for b in bend_list if abs(b.y1 - b.y2) <= 1.0]),
    )
    rings = [outer_pts, *(inner or [])]
    long_side = max(x1 - x0, y1 - y0)
    spaces: dict[float, list[tuple[float, _FreeSpace]]] = {}

    def _best(th: int, clear: float, bend_clear: float) -> dict | None:
        if clear not in spaces:
            spaces[clear] = [
                (ang, _FreeSpace(rings, holes, bend_list, ang, clear, bend_clear)) for ang in (0.0, 90.0)
            ]
        tw = len(text) * th * CHAR_W
        best: tuple[float, dict] | None = None
        for ang, space in spaces[clear]:
            tx, ty = space.to_local(*target)
            loc_y = [pt[1] for pt in space.rings[0]]
            lo, hi = min(loc_y) + th / 2.0 + clear, max(loc_y) - th / 2.0 - clear
            if hi < lo:
                continue
            n = max(2, min(48, int((hi - lo) / max(1.0, th / 3.0)) + 1))
            rows = {lo + (hi - lo) * i / n for i in range(n + 1)}
            rows.add(max(lo, min(hi, ty)))
            for cy in sorted(rows):
                for f_lo, f_hi in space.row(cy, tw, th):
                    cx = max(f_lo, min(f_hi, tx))
                    score = math.hypot(cx - tx, cy - ty) + (0.15 * long_side if ang else 0.0)
                    if best is None or score < best[0] - 1e-6:
                        best = (score, {"text": text, **space.mark(cx, cy, tw, th, ang)})
        return best[1] if best else None

    # Boy korunur; yer varsa kenardan ve delikten uzak durulur, yoksa boşluk daralır, sonra yazı küçülür
    for levels in (((14.0, 14.0), (8.0, 10.0), (4.0, 8.0)), ((2.0, 5.0),)):
        for th in _heights(pref_height):
            for clear, bend_clear in levels:
                mark = _best(th, clear, bend_clear)
                if mark:
                    return mark
    return None


def place_bend_angle_marks(
    outer_pts: list[tuple[float, float]],
    holes: list[Hole],
    bends: list[BendLine],
    pref_height: float,
    lang: str | None = None,
    inner: list[list[tuple[float, float]]] | None = None,
    boxes: list[tuple[float, float, float, float]] | None = None,
) -> list[dict]:
    """Her büküm çizgisinin yanına büküm açısını yazar; yer yoksa o bükümü atlar. boxes: dolu yazı alanları."""
    if len(outer_pts) < 3 or not bends:
        return []
    out: list[dict] = []
    taken = list(boxes or [])
    for idx, b in enumerate(bends, 1):
        dxf_txt = format_bend_label(
            b.angle, style="mark", up_word=tr("mark.up", lang), down_word=tr("mark.down", lang)
        )
        ang = math.degrees(math.atan2(b.y2 - b.y1, b.x2 - b.x1))
        if ang > 90.0 + 1e-6:
            ang -= 180.0
        elif ang <= -90.0 + 1e-6:
            ang += 180.0
        found = None
        for clear in (2.5, 1.5):
            space = _FreeSpace([outer_pts, *(inner or [])], holes, bends, ang, clear, 2.0, taken)
            (xa, yb), (xb, _) = space.to_local(b.x1, b.y1), space.to_local(b.x2, b.y2)
            mid = (xa + xb) / 2.0
            for th in _heights(min(pref_height, 8.0)):
                tw = len(dxf_txt) * th * CHAR_W
                spots = [
                    (abs(cx - mid), -side, cx, yb + side * off)
                    for side in (1.0, -1.0)
                    for off in (th / 2.0 + 4.5,)
                    for f_lo, f_hi in space.row(yb + side * off, tw, th)
                    for cx in (max(f_lo, min(f_hi, mid)),)
                    if min(xa, xb) <= cx <= max(xa, xb)
                ]
                if spots:
                    _, _, cx, cy = min(spots)
                    found = space.mark(cx, cy, tw, th, ang)
                    break
            if found:
                break
        if found:
            taken.append(found["rect"])
            out.append({"text": dxf_txt.replace("°", ""), "dxf_text": dxf_txt, **found, "index": idx})
    return out


def inject_si_block(lines: list[str], mark: dict, eol: str) -> list[str]:
    """EN bloğundan hemen önce DSTV SI (lazer yazı) bloğunu ekler."""
    si_block = [
        "SI" + eol,
        f"  v{mark['x']:11.2f}u{mark['y']:10.2f}{mark['angle']:11.2f}{mark['height']:10d}r{mark['text']}{eol}",
    ]
    out = list(lines)
    for i in range(len(out) - 1, -1, -1):
        if out[i].strip().upper() == "EN":
            return out[:i] + si_block + out[i:]
    return out + si_block
