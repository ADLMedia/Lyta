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


def _box_hits_bend(rx0: float, ry0: float, rx1: float, ry1: float, b: BendLine, pad: float = 5.0) -> bool:
    """Kutu büküm çizgisine pad mesafesi içindeyse True döner."""
    bx0, bx1 = min(b.x1, b.x2) - pad, max(b.x1, b.x2) + pad
    by0, by1 = min(b.y1, b.y2) - pad, max(b.y1, b.y2) + pad
    if rx1 < bx0 or rx0 > bx1 or ry1 < by0 or ry0 > by1:
        return False
    cx, cy = (rx0 + rx1) / 2.0, (ry0 + ry1) / 2.0
    pts = [(cx, cy), (rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)]
    return any(_point_to_segment_dist(px, py, b.x1, b.y1, b.x2, b.y2) < pad for px, py in pts)


def place_mark_text(
    outer_pts: list[tuple[float, float]],
    holes: list[Hole],
    text: str,
    pref_height: float,
    bend_y: float | None = None,
    bends: list[BendLine] | None = None,
) -> dict | None:
    """Deliklerden ve tüm büküm çizgilerinden kaçınarak en uygun yazı konumunu hesaplar."""
    if not outer_pts or not text:
        return None
    xs = [pt[0] for pt in outer_pts]
    ys = [pt[1] for pt in outer_pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h_plate = x1 - x0, y1 - y0
    if w < 15.0 or h_plate < 12.0:
        return None

    margin = 4.0
    bend_list = list(bends or [])
    if bend_y is not None and not bend_list:
        bend_list = [BendLine(x0, bend_y, x1, bend_y, 90.0)]

    # X ve Y bölgelerini yatay/dikey büküm çizgilerine göre böl
    x_cuts = [x0 + margin, x1 - margin]
    y_cuts = [y0 + margin, y1 - margin]
    for b in bend_list:
        if abs(b.y1 - b.y2) <= 1.0:
            y_cuts.append(b.y1)
        if abs(b.x1 - b.x2) <= 1.0:
            x_cuts.append(b.x1)

    def _split_regions(cuts: list[float], lo: float, hi: float) -> list[tuple[float, float]]:
        pts = sorted(cuts)
        regs: list[tuple[float, float]] = []
        for i in range(len(pts) - 1):
            a_c, b_c = pts[i], pts[i + 1]
            ra = max(lo, a_c + (6.0 if a_c > lo + 1e-3 else 0.0))
            rb = min(hi, b_c - (6.0 if b_c < hi - 1e-3 else 0.0))
            if rb - ra >= 6.0:
                regs.append((ra, rb))
        return regs or [(lo, hi)]

    x_regions = _split_regions(x_cuts, x0 + margin, x1 - margin)
    y_regions = _split_regions(y_cuts, y0 + margin, y1 - margin)

    hole_boxes = []
    for hl in holes:
        r = hl.d / 2.0 + 3.0
        hx0 = min(hl.x, hl.x + hl.ex) - r
        hx1 = max(hl.x, hl.x + hl.ex) + r
        hy0 = min(hl.y, hl.y + hl.ey) - r
        hy1 = max(hl.y, hl.y + hl.ey) + r
        hole_boxes.append((hx0, hy0, hx1, hy1))

    best: tuple[float, dict] | None = None
    for angle in (0.0, 90.0):
        for rx_min, rx_max in x_regions:
            reg_w = max(4.0, rx_max - rx_min)
            for ry_min, ry_max in y_regions:
                reg_h = max(4.0, ry_max - ry_min)
                if angle == 0.0:
                    max_h = min(pref_height, (0.86 * reg_w) / max(len(text) * 0.62, 1.0), 0.72 * reg_h)
                else:
                    max_h = min(pref_height, (0.86 * reg_h) / max(len(text) * 0.62, 1.0), 0.72 * reg_w)
                th_val = max(4.0, float(int(max(4.0, max_h))))
                tw_val = max(th_val, len(text) * th_val * 0.62)

                bw = tw_val if angle == 0.0 else th_val
                bh = th_val if angle == 0.0 else tw_val

                mx_reg = (rx_min + rx_max) / 2.0
                my_reg = (ry_min + ry_max) / 2.0
                cand_centers = [
                    (mx_reg, my_reg),
                    (mx_reg, ry_min + bh / 2.0 + 2.0),
                    (mx_reg, ry_max - bh / 2.0 - 2.0),
                    (mx_reg, ry_min + 0.25 * reg_h),
                    (mx_reg, ry_min + 0.75 * reg_h),
                    (rx_min + 0.25 * reg_w, my_reg),
                    (rx_min + 0.75 * reg_w, my_reg),
                ]
                for cx, cy in cand_centers:
                    rx0 = max(rx_min, min(cx - bw / 2.0, rx_max - bw))
                    ry0 = max(ry_min, min(cy - bh / 2.0, ry_max - bh))
                    rx1 = rx0 + bw
                    ry1 = ry0 + bh

                    score = -th_val * 2.0 + (15.0 if angle == 90.0 else 0.0)
                    if rx0 < x0 + 2.0 or rx1 > x1 - 2.0 or ry0 < y0 + 2.0 or ry1 > y1 - 2.0:
                        score += 2000.0
                    if any(_box_hits_bend(rx0, ry0, rx1, ry1, b, pad=5.0) for b in bend_list):
                        score += 800.0
                    for hx0, hy0, hx1, hy1 in hole_boxes:
                        if rx0 < hx1 and rx1 > hx0 and ry0 < hy1 and ry1 > hy0:
                            score += 1000.0

                    ox = rx0 if angle == 0.0 else rx1
                    oy = ry0
                    cand = {
                        "text": text,
                        "x": round(ox, 2),
                        "y": round(oy, 2),
                        "angle": angle,
                        "height": int(round(th_val)),
                        "rect": (round(rx0, 2), round(ry0, 2), round(rx1, 2), round(ry1, 2)),
                    }
                    if best is None or score < best[0]:
                        best = (score, cand)
    return best[1] if best else None


def place_bend_angle_marks(
    outer_pts: list[tuple[float, float]],
    holes: list[Hole],
    bends: list[BendLine],
    pref_height: float,
    lang: str | None = None,
) -> list[dict]:
    """Her büküm çizgisinin yanına markalama katmanı için büküm açısı yazısı konumu hesaplar."""
    if not outer_pts or not bends:
        return []
    xs = [pt[0] for pt in outer_pts]
    ys = [pt[1] for pt in outer_pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    hole_boxes = [
        (
            min(hl.x, hl.x + hl.ex) - hl.d / 2.0 - 2.5,
            min(hl.y, hl.y + hl.ey) - hl.d / 2.0 - 2.5,
            max(hl.x, hl.x + hl.ex) + hl.d / 2.0 + 2.5,
            max(hl.y, hl.y + hl.ey) + hl.d / 2.0 + 2.5,
        )
        for hl in holes
    ]
    out: list[dict] = []
    for idx, b in enumerate(bends, 1):
        dxf_txt = format_bend_label(
            b.angle, style="mark", up_word=tr("mark.up", lang), down_word=tr("mark.down", lang)
        )
        si_txt = dxf_txt.replace("°", "")
        b_len = math.hypot(b.x2 - b.x1, b.y2 - b.y1)
        if b_len < 20.0:
            continue
        ang_raw = math.degrees(math.atan2(b.y2 - b.y1, b.x2 - b.x1))
        if abs(abs(ang_raw) - 90.0) < 10.0:
            text_ang = 90.0
        elif ang_raw > 90.0:
            text_ang = ang_raw - 180.0
        elif ang_raw <= -90.0:
            text_ang = ang_raw + 180.0
        else:
            text_ang = ang_raw

        th_val = float(max(4, min(int(round(min(pref_height, 8.0))), int(max(4.0, (b_len * 0.7) / max(len(dxf_txt) * 0.62, 1.0))))))
        tw_val = len(dxf_txt) * th_val * 0.62
        bw = tw_val if abs(text_ang) < 45.0 else th_val
        bh = th_val if abs(text_ang) < 45.0 else tw_val

        rad_a = math.radians(text_ang)
        nx, ny = -math.sin(rad_a), math.cos(rad_a)
        best_c: tuple[float, dict] | None = None
        for frac in (0.5, 0.25, 0.75, 0.15, 0.85):
            bx = b.x1 + (b.x2 - b.x1) * frac
            by = b.y1 + (b.y2 - b.y1) * frac
            for side in (1.0, -1.0):
                off = side * (th_val / 2.0 + 4.5)
                cx = bx + nx * off
                cy = by + ny * off
                rx0 = max(x0 + 2.5, min(cx - bw / 2.0, x1 - 2.5 - bw))
                ry0 = max(y0 + 2.5, min(cy - bh / 2.0, y1 - 2.5 - bh))
                rx1 = rx0 + bw
                ry1 = ry0 + bh
                sc = 0.0 if frac == 0.5 else 20.0
                if rx0 < x0 + 2.0 or rx1 > x1 - 2.0 or ry0 < y0 + 2.0 or ry1 > y1 - 2.0:
                    sc += 2000.0
                if _box_hits_bend(rx0, ry0, rx1, ry1, b, pad=2.0):
                    sc += 900.0
                for other_b in bends:
                    if other_b is not b and _box_hits_bend(rx0, ry0, rx1, ry1, other_b, pad=4.0):
                        sc += 800.0
                for hx0, hy0, hx1, hy1 in hole_boxes:
                    if rx0 < hx1 and rx1 > hx0 and ry0 < hy1 and ry1 > hy0:
                        sc += 1000.0
                ox = rx0 if abs(text_ang) < 45.0 else rx1
                oy = ry0
                cand = {
                    "text": si_txt,
                    "dxf_text": dxf_txt,
                    "x": round(ox, 2),
                    "y": round(oy, 2),
                    "angle": round(text_ang, 2),
                    "height": int(round(th_val)),
                    "rect": (round(rx0, 2), round(ry0, 2), round(rx1, 2), round(ry1, 2)),
                    "index": idx,
                }
                if best_c is None or sc < best_c[0]:
                    best_c = (sc, cand)
        if best_c:
            out.append(best_c[1])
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
