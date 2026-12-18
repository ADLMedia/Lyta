"""
Lyta — DSTV (.nc1) dosya okuyucu, ayrıştırıcı ve geometri çıkarıcı (saf Python).
"""
from __future__ import annotations

import os
import re

from lyta.core.models import Hole

ENCODINGS = ("utf-8", "cp1254", "iso-8859-9", "latin-1")
BLOCK_TAGS = {
    "ST", "EN", "AK", "IK", "BO", "SI", "KA", "PU", "KO", "SC", "TO", "UE",
    "PR", "EB", "VB", "GR", "FP", "LP", "RT", "WA",
}
NUM_RE = re.compile(r"([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)")
BO_RE = re.compile(
    r"^(\s*)([vuoh])(\s+)([+-]?\d+(?:\.\d*)?)([a-z]?)(\s+)([+-]?\d+(?:\.\d*)?)([a-z]?)(.*)$"
)
COORD_LINE_RE = re.compile(
    r"^(\s*[vuoh]|)(\s+)([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)(\s+)([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)(.*)$"
)

# Başlık alan numaraları (ST'den sonra, '**' yorum satırları hariç, 1 tabanlı)
F_PIECE = 4
F_MATERIAL, F_QTY, F_PROFILE, F_CODE = 5, 6, 7, 8
F_LENGTH, F_HEIGHT, F_WIDTH, F_TF, F_TW, F_RADIUS = 9, 10, 11, 12, 13, 14

def map_material(raw: str, mode: str = "AUTO") -> str:
    clean = raw.strip().upper()
    if mode == "NONE":
        return clean
    if mode in ("MS", "SS", "AL"):
        return mode
    if any(k in clean for k in (
        "304", "304L", "316", "316L", "321", "430",
        "1.4301", "1.4404", "1.4571", "INOX", "PASLANMAZ", "EDELSTAHL", "A240", "SS",
    )):
        return "SS"
    if any(k in clean for k in (
        "5083", "5052", "6082", "6061", "1050", "5754", "ALMG", "ALU", "AL",
    )):
        return "AL"
    return "MS"

def read_text(path: str) -> tuple[str, str]:
    for enc in ENCODINGS:
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                return f.read(), enc
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="latin-1", errors="replace", newline="") as f:
        return f.read(), "latin-1"


class Nc1:
    def __init__(self, path: str):
        self.path = path
        text, self.encoding = read_text(path)
        self.lines = text.splitlines(keepends=True)
        self.eol = "\r\n" if (self.lines and self.lines[0].endswith("\r\n")) else "\n"
        self.header_idx: list[int] = []
        self.body_start = len(self.lines)
        st = next((i for i, l in enumerate(self.lines) if l.strip().upper() == "ST"), None)
        if st is None:
            return
        for i in range(st + 1, len(self.lines)):
            s = self.lines[i].strip()
            if s.startswith("**"):
                continue
            if s.upper() in BLOCK_TAGS and len(self.header_idx) >= 8:
                self.body_start = i
                break
            self.header_idx.append(i)

    @property
    def valid(self) -> bool:
        return len(self.header_idx) >= 14

    def get(self, n: int) -> str:
        return self.lines[self.header_idx[n - 1]].strip() if n <= len(self.header_idx) else ""

    def getf(self, n: int) -> float:
        try:
            return float(self.get(n))
        except ValueError:
            return 0.0

    def set(self, n: int, text: str) -> None:
        self.lines[self.header_idx[n - 1]] = text + self.eol

    def blocks(self) -> list[tuple[str, list[str]]]:
        out: list[tuple[str, list[str]]] = []
        for l in self.lines[self.body_start:]:
            s = l.strip()
            if s.upper() in BLOCK_TAGS:
                out.append((s.upper(), []))
            elif out and s:
                out[-1][1].append(l.rstrip("\r\n"))
        return out


def parse_data_line(line: str) -> tuple[str | None, list[tuple[float, str]]]:
    m = re.match(r"^\s*([vuoh])\s", line)
    face = m.group(1) if m else None
    rest = line[m.end():] if m else line
    return face, [(float(v), fl) for v, fl in NUM_RE.findall(rest)]


def parse_contours_with_bulge(block_lines: list[str]) -> dict[str, list[tuple[float, float, float]]]:
    """AK/IK blok satırlarını yüzeylere göre (x, y, radyüs) listesine çevirir."""
    faces: dict[str, list[tuple[float, float, float]]] = {}
    cur = None
    for l in block_lines:
        face, toks = parse_data_line(l)
        if face:
            cur = face
        if cur is None or len(toks) < 2:
            continue
        r = toks[2][0] if len(toks) >= 3 else 0.0
        faces.setdefault(cur, []).append((toks[0][0], toks[1][0], r))
    return faces


def parse_contours(block_lines: list[str]) -> dict[str, list[tuple[float, float]]]:
    """AK/IK blok satırlarını yüzeylere göre nokta listesine çevirir."""
    return {
        face: [(x, y) for x, y, _ in pts]
        for face, pts in parse_contours_with_bulge(block_lines).items()
    }


def rect_extents(block_lines: list[str]) -> tuple[float, float, float, float] | None:
    """Kontur basit eksen-hizalı dikdörtgen ise (x0, x1, y0, y1), değilse None."""
    xs, ys = set(), set()
    n = 0
    for l in block_lines:
        _, toks = parse_data_line(l)
        if len(toks) < 2:
            return None
        if any(abs(v) > 1e-6 for v, _ in toks[2:]):   # köşe radyüsü / pah vb.
            return None
        xs.add(round(toks[0][0], 3))
        ys.add(round(toks[1][0], 3))
        n += 1
    if len(xs) != 2 or len(ys) != 2 or n > 5:
        return None
    return min(xs), max(xs), min(ys), max(ys)

def _ak_rect(x0: float, x1: float, w: float, eol: str) -> list[str]:
    z = "".join(f"{0.0:11.2f}" for _ in range(5))
    pts = [(x0, 0.0), (x1, 0.0), (x1, w), (x0, w), (x0, 0.0)]
    out = ["AK" + eol]
    for i, (x, y) in enumerate(pts):
        if i == 0:
            out.append(f"  v{x:11.2f}u{y:10.2f}{z}{eol}")
        else:
            out.append(f"   {x:11.2f} {y:10.2f}{z}{eol}")
    return out

def list_nc1(folder: str) -> list[str]:
    try:
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".nc1"))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names]

def _extract_dstv_blocks(lines: list[str]) -> list[tuple[str, list[str]]]:
    tmp = Nc1.__new__(Nc1)
    tmp.lines = lines
    tmp.eol = "\n"
    tmp.header_idx = []
    tmp.body_start = len(tmp.lines)
    st = next((i for i, l in enumerate(tmp.lines) if l.strip().upper() == "ST"), None)
    if st is None:
        return []
    for i in range(st + 1, len(tmp.lines)):
        sl = tmp.lines[i].strip()
        if sl.startswith("**"):
            continue
        if sl.upper() in BLOCK_TAGS and len(tmp.header_idx) >= 8:
            tmp.body_start = i
            break
        tmp.header_idx.append(i)
    return tmp.blocks()

def extract_plate_geometry(
    lines: list[str],
) -> tuple[list[tuple[float, float]], list[list[tuple[float, float]]], list[Hole]]:
    """Verilen DSTV satırlarından dış kontur, iç konturlar ve delikleri çıkarır."""
    outer: list[tuple[float, float]] = []
    inner: list[list[tuple[float, float]]] = []
    holes: list[Hole] = []
    for tag, bl in _extract_dstv_blocks(lines):
        if tag == "AK":
            pts = parse_contours(bl).get("v")
            if pts and not outer:
                outer = pts
        elif tag == "IK":
            pts = parse_contours(bl).get("v")
            if pts:
                inner.append(pts)
        elif tag == "BO":
            for l in bl:
                face, toks = parse_data_line(l)
                if face not in (None, "v") or len(toks) < 3:
                    continue
                ex = ey = 0.0
                if len(toks) >= 7 and toks[3][1] == "l":
                    ex, ey = toks[4][0], toks[5][0]
                holes.append(Hole(toks[0][0], toks[1][0], toks[2][0], ex, ey))
    return outer, inner, holes


# Public aliases
ak_rect = _ak_rect
extract_dstv_blocks = _extract_dstv_blocks
