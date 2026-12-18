"""
Lyta Nest Converter - Çekirdek (arayüzden bağımsız) mantık.

- DSTV (.nc1) dosyalarını okur, sınıflandırır (Düz sac / Bükümlü (L) / Kontrol gerekli / Atlanacak).
- Düz sacları kesime uyumlu hale getirir (profil 'PL', malzeme MS/SS/AL).
- L şeklinde bükülmüş plakaları (Tekla 'BLL...' + kod 'L') abkant için
  düz sac açınımına çevirir, referans kenarını dosyadan okur ve büküm bölgesi uyarısı üretir.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
import sys
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import datetime

import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import bulge_to_arc

ENCODINGS = ("utf-8", "cp1254", "iso-8859-9", "latin-1")
BLOCK_TAGS = {
    "ST", "EN", "AK", "IK", "BO", "SI", "KA", "PU", "KO", "SC", "TO", "UE",
    "PR", "EB", "VB", "GR", "FP", "LP", "RT", "WA",
}
NUM_RE = re.compile(r"([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)")

# Başlık alan numaraları (ST'den sonra, '**' yorum satırları hariç, 1 tabanlı)
F_MATERIAL, F_QTY, F_PROFILE, F_CODE = 5, 6, 7, 8
F_LENGTH, F_HEIGHT, F_WIDTH, F_TF, F_TW, F_RADIUS = 9, 10, 11, 12, 13, 14
F_PIECE = 4

def _resolve_settings_path() -> str:
    """Taşınabilir (USB) modda exe yanındaki settings.json'u, yoksa %APPDATA%\\Lyta\\settings.json'u kullanır."""
    exe_dir = (
        os.path.dirname(sys.executable)
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__))
    )
    portable = os.path.join(exe_dir, "settings.json")
    if os.path.exists(portable):
        return portable
    return os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")), "Lyta", "settings.json"
    )


SETTINGS_PATH = _resolve_settings_path()
LEGACY_SETTINGS_PATH = os.path.join(
    os.environ.get("APPDATA", os.path.expanduser("~")), "ProNestNC1", "settings.json"
)


def _norm_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


# --------------------------------------------------------------------------- #
# Ayarlar ve parça bazlı ayarlar (override)
# --------------------------------------------------------------------------- #
@dataclass
class PartOverride:
    include: bool = True
    flip: bool = False
    bd_mm: float | None = None
    material: str | None = None
    mark_text: str | None = None
    qty: int | None = None

    def is_default(self) -> bool:
        return (
            self.include
            and (not self.flip)
            and (self.bd_mm is None)
            and (self.material is None)
            and (self.mark_text is None)
            and (self.qty is None)
        )


@dataclass
class Settings:
    material_mode: str = "AUTO"        # AUTO | MS | SS | AL | NONE
    convert_fl: bool = False
    unfold_l: bool = True
    apply_bend_deduction: bool = True  # Büküm uzama düşümünü uygula (False => BD = 0)
    bend_section_only: bool = False    # Bükümlülerde açınım yerine sadece 3 görünüş + kesit çıkar
    bend_method: str = "DIN6935"       # DIN6935 | KFACTOR | TFACTOR
    radius_from_file: bool = True
    inner_radius: float = 8.0          # mm (dosyadan alınmıyorsa)
    k_factor: float = 0.33
    t_factor: float = 2.0              # Büküm düşümü = n x t
    bend_line: str = "KO_DASH"         # NONE | KO_DASH | KO | KA
    bend_dash_len: float = 12.0
    bend_gap_len: float = 8.0
    bend_mark_angle: bool = False      # Büküm açısını markalama katmanına yaz (SI / MARK)
    mark_enabled: bool = False
    mark_include_piece: bool = True
    mark_include_project: bool = False
    mark_project_name: str = ""
    mark_custom_text: str = ""
    mark_height: float = 10.0
    output_format: str = "DXF"         # DXF | NC1 | BOTH
    dxf_mark_layer: str = "MARK"       # MARK | SCRIBE | 2
    dxf_text_mode: str = "VECTOR"      # VECTOR | TEXT
    dxf_name_mode: str = "DETAILED"    # DETAILED | SIMPLE
    dxf_name_include_material: bool = False  # Dosya adında MS/SS/AL yazılsın mı
    dxf_group_by_thickness: bool = False     # DXF dosyalarını kalınlığa ve bükümlülere göre alt klasörlere ayır
    dxf_export_overview: bool = True         # Tüm kesimleri tek özet DXF dosyasında topla (tum_kesimler.dxf)
    dxf_export_csv: bool = True
    dxf_include_display: bool = True
    export_bend_pdf: bool = True
    section_dim_mode: str = "OUTER"    # OUTER (Dış yüzey) | INNER (İç yüzey)
    settings_version: int = 100
    separate_output: bool = True
    output_dir: str = ""               # boşsa: <kaynak>\Lyta_DXF / Lyta_NC1 / Lyta_Cikti
    backup: bool = True
    last_source_dir: str = ""
    overrides: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        src_path = SETTINGS_PATH if os.path.exists(SETTINGS_PATH) else LEGACY_SETTINGS_PATH
        try:
            with open(src_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ver = int(data.get("settings_version", 0) or 0)
            known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
            if not isinstance(known.get("overrides"), dict):
                known["overrides"] = {}
            if ver < 36:
                known["dxf_include_display"] = True
                known["export_bend_pdf"] = True
                known["settings_version"] = 36
            if ver < 40:
                known.setdefault("dxf_export_overview", True)
                known["settings_version"] = 40
            return cls(**known)
        except Exception:
            return cls()

    def save(self) -> None:
        try:
            os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def get_override(self, path: str) -> PartOverride:
        raw = self.overrides.get(_norm_key(path))
        if isinstance(raw, dict):
            known = {k: v for k, v in raw.items() if k in PartOverride.__dataclass_fields__}
            return PartOverride(**known)
        return PartOverride()

    def set_override(self, path: str, ov: PartOverride) -> None:
        key = _norm_key(path)
        if ov.is_default():
            self.overrides.pop(key, None)
        else:
            self.overrides[key] = asdict(ov)


# --------------------------------------------------------------------------- #
# Malzeme eşleme
# --------------------------------------------------------------------------- #
def map_material(raw: str, mode: str = "AUTO") -> str:
    clean = raw.strip().upper()
    if mode == "NONE":
        return clean
    if mode in ("MS", "SS", "AL"):
        return mode
    if any(k in clean for k in ("304", "316", "321", "430", "1.4301", "1.4404", "INOX", "PASLANMAZ", "SS")):
        return "SS"
    if any(k in clean for k in ("5083", "6082", "6061", "1050", "5754", "ALU", "AL")):
        return "AL"
    return "MS"


# --------------------------------------------------------------------------- #
# Büküm hesabı
# --------------------------------------------------------------------------- #
def din6935_k(r: float, t: float) -> float:
    """DIN 6935 düzeltme faktörü -> K-faktörü (nötr eksen oranı, 0..0.5)."""
    if t <= 0:
        return 0.5
    ratio = r / t
    if ratio <= 0:
        return 0.3
    if ratio > 5:
        return 0.5
    return max(0.0, min(0.5, (0.65 + 0.5 * math.log10(ratio)) / 2.0))


def bend_params(t: float, r_file: float, s: Settings) -> tuple[float, float, float, str]:
    """
    90° büküm için hesap parametreleri:
    Dönen: (BD mm, kullanılan iç radyüs r, nötr eksen yay boyu ba, açıklama)
    """
    r = r_file if (s.radius_from_file and r_file > 0) else s.inner_radius
    if not s.apply_bend_deduction:
        k_phys = s.k_factor if s.bend_method == "KFACTOR" else din6935_k(r, t)
        ba_phys = (math.pi / 2.0) * (r + k_phys * t)
        return 0.0, r, ba_phys, "Düşüm kapalı (BD = 0)"
    if s.bend_method == "TFACTOR":
        bd = s.t_factor * t
        ba = max(0.0, 2.0 * (r + t) - bd)
        return bd, r, ba, f"{s.t_factor:g}×t"
    if s.bend_method == "KFACTOR":
        k = s.k_factor
        label = f"K={k:g}, r={r:g}"
    else:
        k = din6935_k(r, t)
        label = f"DIN 6935 K={k:.3f}, r={r:g}"
    ba = (math.pi / 2.0) * (r + k * t)
    bd = 2.0 * (r + t) - ba
    return bd, r, ba, label


def bend_deduction(t: float, r_file: float, s: Settings) -> tuple[float, str]:
    """90° büküm için büküm düşümü (BD): Açınım = A + B - BD. Dönen: (BD mm, açıklama)."""
    bd, _, _, label = bend_params(t, r_file, s)
    return bd, label


# --------------------------------------------------------------------------- #
# DSTV okuma
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# Sonuç modeli
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# Biçimlendirme yardımcıları (Tekla DSTV yazımını taklit eder)
# --------------------------------------------------------------------------- #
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


BO_RE = re.compile(
    r"^(\s*)([vuoh])(\s+)([+-]?\d+(?:\.\d*)?)([a-z]?)(\s+)([+-]?\d+(?:\.\d*)?)([a-z]?)(.*)$"
)

_GENERIC_FOLDERS = {
    "dstv_plates", "dstv_profiles", "dstv", "nc1", "nc",
    "plates", "profiles", "lyta_nc1", "lyta_dxf", "lyta_cikti", "pronest_nc1",
}
_TR_ASCII = str.maketrans("ÇĞİÖŞÜçğıöşü\\", "CGIOSUcgiosu-")
_TR_UPPER = str.maketrans("çğıöşü\\", "ÇĞIÖŞÜ-")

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


def detect_project_name(folder: str) -> str:
    """Kaynak klasör yolundan proje adını otomatik çıkarır."""
    if not folder:
        return ""
    norm = os.path.normpath(folder)
    leaf = os.path.basename(norm)
    if leaf.lower() in _GENERIC_FOLDERS:
        parent = os.path.basename(os.path.dirname(norm))
        return parent or leaf
    return leaf


def sanitize_mark_text(text: str) -> str:
    """CNC / ProNest markalama fontları için metni temiz ASCII'ye çevirir."""
    cleaned = text.translate(_TR_ASCII)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:48]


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


def fmt_mm(val: float) -> str:
    """Operatör / föy gösterimi için uzunluğu yarım-yukarı kuralıyla tam mm'ye yuvarlar."""
    n = int(math.floor(val + 0.5)) if val >= 0 else -int(math.floor(-val + 0.5))
    return f"{n}"


def fmt_thk(val: float) -> str:
    """Sac kalınlığını biçimlendirir; 8.02 gibi CAD gürültüsünü 8 yapar, 1.5/2.5 değerlerini korur."""
    if abs(val - round(val)) < 0.08:
        return f"{int(round(val))}"
    return f"{round(val, 1):g}"


def format_angle_val(angle: float) -> str:
    """Açıyı 0.1° hassasiyette gereksiz sıfırlar olmadan biçimlendirir (örn. 79.51 -> 79.5)."""
    s = f"{round(abs(angle), 1):.1f}".rstrip("0").rstrip(".")
    return s or "0"


def format_bend_label(
    angle: float, *, style: str = "ui", radius: float = 0.0, index: int | None = None
) -> str:
    """Büküm açısı ve yönü için arayüz, DXF veya lazer markalama etiketi üretir."""
    up = angle >= 0
    val = format_angle_val(angle)
    prefix = f"B{index}: " if index is not None else ""
    r_val = fmt_mm(radius) if radius > 0 else ""
    r_dxf = f" R={r_val}" if r_val else ""
    if style == "ui_long":
        r_ui = f", r={r_val}" if r_val else ""
        return f"{'↑' if up else '↓'} {val}° ({'yukarı' if up else 'aşağı'}){r_ui}"
    if style == "dxf":
        return f"{prefix}{'YUKARI' if up else 'ASAGI'} {val}°{r_dxf}"
    if style == "mark":
        return f"{'YUKARI' if up else 'ASAGI'} {val}°"
    return f"{prefix}{'↑' if up else '↓'} {val}°"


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
        dxf_txt = format_bend_label(b.angle, style="mark")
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


# --------------------------------------------------------------------------- #
# L-büküm açınımı
# --------------------------------------------------------------------------- #
def unfold_l(nc: Nc1, s: Settings, ov: PartOverride | None = None) -> tuple[list[str] | None, dict | None, str]:
    """
    L bükümlü plakayı tek parça düz sac ('B') açınımına çevirir.
    Dönen: (yeni satırlar | None, büküm bilgisi, hata/uyarı mesajı)

    Açınım düzeni (Y ekseni = sac genişliği):
        y = 0 ............ u kolunun ucu
        y = b - BD/2 ..... büküm ekseni
        y = W ............ v kolunun ucu          (W = a + b - BD)
    Her AK bloğunun ilk satırındaki X bayrağından köşe/topuk referansı otomatik okunur.
    """
    ov = ov or PartOverride()
    a, b = nc.getf(F_HEIGHT), nc.getf(F_WIDTH)   # v kolu, u kolu (dış ölçü)
    t = nc.getf(F_TF) or nc.getf(F_TW)
    r_file = nc.getf(F_RADIUS)
    if a <= 0 or b <= 0 or t <= 0:
        return None, None, "Kol ölçüleri veya kalınlık okunamadı"

    blocks = nc.blocks()
    unsupported = sorted({tag for tag, _ in blocks if tag not in ("AK", "BO", "EN")})
    if unsupported:
        return None, None, f"Desteklenmeyen blok(lar): {', '.join(unsupported)} → kontrol gerekli"

    rects: dict[str, tuple] = {}
    heel_flags: dict[str, str] = {}
    for tag, bl in blocks:
        if tag != "AK":
            continue
        face, first_toks = parse_data_line(bl[0]) if bl else (None, [])
        ext = rect_extents(bl)
        if face is None or ext is None:
            return None, None, "Dış kontur dikdörtgen değil (pah/kertik var) → kontrol gerekli"
        rects[face] = ext
        flag0 = first_toks[0][1].lower() if first_toks else ""
        if flag0 in ("u", "o"):
            heel_flags[face] = flag0
        else:
            heel_flags[face] = "u" if face == "v" else "o"

    if "v" not in rects or "u" not in rects:
        return None, None, "v ve u yüzey konturları bulunamadı"
    xv0, xv1 = rects["v"][0], rects["v"][1]
    xu0, xu1 = rects["u"][0], rects["u"][1]
    if abs(xv0 - xu0) > 0.01 or abs(xv1 - xu1) > 0.01:
        return None, None, "Kollar farklı boyda → kontrol gerekli"

    bd_calc, r_used, ba_calc, bd_label = bend_params(t, r_file, s)
    if ov.bd_mm is not None:
        bd = float(ov.bd_mm)
        if abs(bd) < 1e-6:
            bd = 0.0
            bd_label = "Düşüm kapalı (BD = 0)"
        else:
            bd_label = "Elle girilen"
        bd_source = "Parçaya özel"
    else:
        bd = bd_calc
        bd_source = "Genel"

    w = round(a + b - bd, 2)
    y_bend = round(b - bd / 2.0, 2)

    min_clear = (r_used + 0.75 * t) if s.bend_method == "TFACTOR" else ((ba_calc / 2.0) + t)

    bo_lines: list[str] = []
    holes: list[Hole] = []
    holes_3d: list[dict] = []
    hole_clears: list[tuple[float, float]] = []  # (aktif clear, flip edilmiş karşı clear)

    for tag, bl in blocks:
        if tag != "BO":
            continue
        for l in bl:
            m = BO_RE.match(l)
            if not m:
                return None, None, f"Delik satırı çözümlenemedi: '{l.strip()}'"
            ws0, face, ws1, xs, xflag, ws2, ys, yflag, rest = m.groups()
            if face not in ("v", "u"):
                return None, None, f"'{face}' yüzeyinde delik var → kontrol gerekli"
            x, y = float(xs), float(ys)
            rest_toks = [(float(v), fl) for v, fl in NUM_RE.findall(rest)]
            d = rest_toks[0][0] if rest_toks else 0.0
            ex = ey = 0.0
            if len(rest_toks) >= 5 and rest_toks[1][1] == "l":
                ex, ey = rest_toks[2][0], rest_toks[3][0]

            leg = a if face == "v" else b
            xf = xflag.lower()
            if xf in ("u", "o"):
                from_heel = (xf == heel_flags[face])
            else:
                from_heel = True

            c_heel = (y + ey / 2.0) if from_heel else (leg - y - ey / 2.0)
            c_cur = (leg - c_heel) if ov.flip else c_heel
            c_alt = c_heel if ov.flip else (leg - c_heel)

            if face == "v":
                cy_cur = (b - bd) + c_cur
                cy_alt = (b - bd) + c_alt
            else:
                cy_cur = b - c_cur
                cy_alt = b - c_alt

            ny = round(cy_cur - ey / 2.0, 2)
            clear_cur = abs(cy_cur - y_bend) - d / 2.0 - ey / 2.0
            clear_alt = abs(cy_alt - y_bend) - d / 2.0 - ey / 2.0
            hole_clears.append((clear_cur, clear_alt))

            ytxt = f"{ny:.2f}".rjust(len(ws2) + len(ys))
            bo_lines.append(f"{ws0}v{ws1}{xs}s{ytxt}{yflag}{rest}{nc.eol}")
            holes.append(Hole(x, ny, d, ex, ey))
            holes_3d.append({
                "face": face,
                "z": round(x - xv0, 3),
                "s_heel": round(c_cur, 3),
                "d": d,
                "ez": ex,
                "es": ey,
            })

    warn_indices = [i for i, (cc, _) in enumerate(hole_clears) if cc < min_clear - 1e-6]
    warnings: list[str] = []
    if warn_indices:
        alt_safe = all(ca >= min_clear - 1e-6 for _, ca in hole_clears)
        if alt_safe:
            warnings.append("Delik büküm bölgesinde – büküm tarafı ters olabilir, 'Delik tarafını çevir' deneyin")
        else:
            min_c = min(hole_clears[i][0] for i in warn_indices)
            warnings.append(f"Delik büküm bölgesine çok yakın ({min_c:.1f} mm)")

    # Başlığı düz sac olarak yeniden yaz
    nc.set(F_CODE, "  B")
    nc.set(F_LENGTH, f"{xv1 - xv0:10.2f}")
    nc.set(F_HEIGHT, f"{w:10.2f}")
    nc.set(F_WIDTH, f"{t:10.2f}")
    nc.set(F_TF, f"{t:10.2f}")
    nc.set(F_TW, f"{t:10.2f}")
    nc.set(F_RADIUS, f"{0.0:10.2f}")

    eol = nc.eol
    body = _ak_rect(xv0, xv1, w, eol)
    if bo_lines:
        body += ["BO" + eol] + bo_lines

    bend_segments: list[tuple[float, float]] = []
    if s.bend_line == "KO_DASH":
        bend_segments = build_dashed_segments(xv0, xv1, s.bend_dash_len, s.bend_gap_len)
        for sx, ex in bend_segments:
            body += [
                "KO" + eol,
                f"  v{sx:11.2f}u{y_bend:10.2f}{0.0:11.2f}{eol}",
                f"   {ex:11.2f} {y_bend:10.2f}{0.0:11.2f}{eol}",
            ]
    elif s.bend_line == "KO":
        bend_segments = [(xv0, xv1)]
        body += [
            "KO" + eol,
            f"  v{xv0:11.2f}u{y_bend:10.2f}{0.0:11.2f}{eol}",
            f"   {xv1:11.2f} {y_bend:10.2f}{0.0:11.2f}{eol}",
        ]
    elif s.bend_line == "KA":
        bend_segments = [(xv0, xv1)]
        body += [
            "KA" + eol,
            f"{xv0:11.2f}{y_bend:10.2f}{xv1:11.2f}{y_bend:11.2f}{90.0:11.2f}{r_used:11.2f}{eol}",
        ]
    body.append("EN" + eol)
    new_lines = nc.lines[: nc.body_start] + body

    bends_2d = [
        BendLine(
            x1=round(xv0, 2),
            y1=y_bend,
            x2=round(xv1, 2),
            y2=y_bend,
            angle=90.0,
            radius=r_used,
            segments=[((sx, y_bend), (ex, y_bend)) for sx, ex in bend_segments],
        )
    ]

    info = {
        "source": "L",
        "a": a, "b": b, "leg_v": a, "leg_u": b, "t": t,
        "r": r_used, "bd": round(bd, 2), "bd_label": bd_label, "bd_source": bd_source,
        "w": w, "y_bend": y_bend, "length": xv1 - xv0,
        "holes": holes, "holes_3d": holes_3d, "heel_flags": heel_flags,
        "flipped": bool(ov.flip), "warnings": warnings,
        "warn_hole_indices": warn_indices,
        "bend_segments": bend_segments,
        "bend_line_mode": s.bend_line,
        "bends": bends_2d,
    }
    return new_lines, info, ""


def parse_ka_blocks(nc: Nc1) -> list[BendLine]:
    """Düz/açınımlı NC1 içindeki Tekla KA (büküm çizgisi + açı) bloklarını okur."""
    bends: list[BendLine] = []
    for tag, bl in nc.blocks():
        if tag != "KA":
            continue
        for l in bl:
            _, toks = parse_data_line(l)
            vals = [v for v, _ in toks]
            if len(vals) < 5:
                continue
            x1, y1, x2, y2, ang = vals[0], vals[1], vals[2], vals[3], vals[4]
            rad = vals[5] if len(vals) >= 6 else 0.0
            if math.hypot(x2 - x1, y2 - y1) > 0.1:
                bends.append(BendLine(x1, y1, x2, y2, ang, rad))
    return bends


COORD_LINE_RE = re.compile(
    r"^(\s*[vuoh]|)(\s+)([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)(\s+)([+-]?\d+(?:\.\d*)?)([a-zA-Z]?)(.*)$"
)


def process_ka_plate(
    nc: Nc1, s: Settings, ka_bends: list[BendLine], ov: PartOverride | None = None
) -> tuple[list[str], dict]:
    """Tekla tarafından açınımı yapılmış KA bloklu bükümlü plakayı işler."""
    ov = ov or PartOverride()
    t = nc.getf(F_TF) or nc.getf(F_WIDTH)
    length, width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
    eol = nc.eol

    if ov.bd_mm is not None:
        no_bd = abs(float(ov.bd_mm)) < 1e-6
        bd_source = "Parçaya özel"
    else:
        no_bd = not s.apply_bend_deduction
        bd_source = "Genel"

    b0 = ka_bends[0]
    axis = "X" if abs(b0.y2 - b0.y1) >= abs(b0.x2 - b0.x1) else "Y"
    if axis == "X":
        sorted_raw = sorted(ka_bends, key=lambda b: (b.x1 + b.x2) / 2.0)
        b_coords_raw = [(b.x1 + b.x2) / 2.0 for b in sorted_raw]
    else:
        sorted_raw = sorted(ka_bends, key=lambda b: (b.y1 + b.y2) / 2.0)
        b_coords_raw = [(b.y1 + b.y2) / 2.0 for b in sorted_raw]

    ht = t / 2.0 if t > 0 else 0.0
    sh_list = [ht * math.tan(math.radians(abs(b.angle)) / 2.0) for b in sorted_raw]
    bd_auto = round(sum(2.0 * sh for sh in sh_list), 2)

    can_expand = all(
        (abs(b.x2 - b.x1) <= 1.0 if axis == "X" else abs(b.y2 - b.y1) <= 1.0)
        for b in ka_bends
    )
    do_expand = no_bd and can_expand and ht > 0.0

    def _map_coord(u: float) -> float:
        if not do_expand:
            return u
        for j, (cj, shj) in enumerate(zip(b_coords_raw, sh_list)):
            if abs(u - cj) < 0.25:
                return round(cj + sum(2.0 * sh_list[m] for m in range(j)) + shj, 2)
        shift = sum(2.0 * shj for cj, shj in zip(b_coords_raw, sh_list) if cj < u)
        return round(u + shift, 2)

    def _transform_coord_line(line: str) -> str:
        m = COORD_LINE_RE.match(line)
        if not m:
            return line
        pref, ws1, xs, xflag, ws2, ys, yflag, rest = m.groups()
        if axis == "X":
            nx = _map_coord(float(xs))
            xtxt = f"{nx:.2f}".rjust(len(ws1) + len(xs))
            if pref and not xtxt.startswith(" "):
                xtxt = " " + xtxt
            return f"{pref}{xtxt}{xflag}{ws2}{ys}{yflag}{rest}"
        ny = _map_coord(float(ys))
        ytxt = f"{ny:.2f}".rjust(len(ws2) + len(ys))
        if not ytxt.startswith(" "):
            ytxt = " " + ytxt
        return f"{pref}{ws1}{xs}{xflag}{ytxt}{yflag}{rest}"

    mapped_bends: list[BendLine] = []
    for b in ka_bends:
        if do_expand:
            if axis == "X":
                bx1, by1, bx2, by2 = _map_coord(b.x1), b.y1, _map_coord(b.x2), b.y2
            else:
                bx1, by1, bx2, by2 = b.x1, _map_coord(b.y1), b.x2, _map_coord(b.y2)
        else:
            bx1, by1, bx2, by2 = b.x1, b.y1, b.x2, b.y2
        mapped_bends.append(BendLine(bx1, by1, bx2, by2, b.angle, b.radius))

    bends_out: list[BendLine] = []
    ko_lines: list[str] = []
    for b in mapped_bends:
        if s.bend_line == "KO_DASH":
            segs = build_dashed_segments_2d(b.x1, b.y1, b.x2, b.y2, s.bend_dash_len, s.bend_gap_len)
        elif s.bend_line in ("KO", "KA"):
            segs = [((round(b.x1, 2), round(b.y1, 2)), (round(b.x2, 2), round(b.y2, 2)))]
        else:
            segs = []
        bends_out.append(BendLine(b.x1, b.y1, b.x2, b.y2, b.angle, b.radius, segs))
        if s.bend_line in ("KO_DASH", "KO"):
            for (sx, sy), (ex, ey) in segs:
                ko_lines += [
                    "KO" + eol,
                    f"  v{sx:11.2f}u{sy:10.2f}{0.0:11.2f}{eol}",
                    f"   {ex:11.2f} {ey:10.2f}{0.0:11.2f}{eol}",
                ]

    # NC1 gövdesini oluştur (KA korunur veya NONE ise çıkarılır; KO segmentleri eklenir)
    body_lines: list[str] = []
    skip_ka = (s.bend_line == "NONE")
    inserted_ko = False
    for tag, bl in nc.blocks():
        if tag == "KA" and skip_ka:
            continue
        if tag == "EN":
            if ko_lines and not inserted_ko:
                body_lines += ko_lines
                inserted_ko = True
            body_lines.append("EN" + eol)
            continue
        body_lines.append(tag + eol)
        if do_expand and tag in ("AK", "IK", "BO"):
            for l in bl:
                body_lines.append(_transform_coord_line(l) + eol)
        elif do_expand and tag == "KA":
            for l in bl:
                _, toks = parse_data_line(l)
                vals = [v for v, _ in toks]
                if len(vals) >= 5 and math.hypot(vals[2] - vals[0], vals[3] - vals[1]) > 0.1:
                    rx1, ry1, rx2, ry2, ang = vals[0], vals[1], vals[2], vals[3], vals[4]
                    rad = vals[5] if len(vals) >= 6 else 0.0
                    if axis == "X":
                        rx1, rx2 = _map_coord(rx1), _map_coord(rx2)
                    else:
                        ry1, ry2 = _map_coord(ry1), _map_coord(ry2)
                    body_lines.append(f"{rx1:11.2f}{ry1:10.2f}{rx2:11.2f}{ry2:11.2f}{ang:11.2f}{rad:11.2f}{eol}")
                else:
                    body_lines.append(l + eol)
        else:
            for l in bl:
                body_lines.append(l + eol)
    if ko_lines and not inserted_ko:
        body_lines += ko_lines + ["EN" + eol]

    out_lines: list[str] = list(nc.lines[:nc.body_start]) + body_lines
    outer, _, holes = extract_plate_geometry(out_lines)
    if do_expand and outer:
        xs_o = [pt[0] for pt in outer]
        ys_o = [pt[1] for pt in outer]
        length = round(max(xs_o) - min(xs_o), 2)
        width = round(max(ys_o) - min(ys_o), 2)
        nc.set(F_LENGTH, f"{length:10.2f}")
        nc.set(F_HEIGHT, f"{width:10.2f}")
        out_lines = list(nc.lines[:nc.body_start]) + body_lines

    min_clear = max(1.5 * t, 6.0)
    warn_indices: list[int] = []
    min_c_seen: float | None = None
    for idx, hl in enumerate(holes):
        pts = [(hl.x, hl.y)]
        if abs(hl.ex) > 1e-6 or abs(hl.ey) > 1e-6:
            pts.append((hl.x + hl.ex / 2.0, hl.y + hl.ey / 2.0))
            pts.append((hl.x + hl.ex, hl.y + hl.ey))
        d_min = min(
            _point_to_segment_dist(px, py, b.x1, b.y1, b.x2, b.y2) - hl.d / 2.0
            for px, py in pts
            for b in bends_out
        )
        if d_min < min_clear - 1e-6:
            warn_indices.append(idx)
            min_c_seen = d_min if min_c_seen is None else min(min_c_seen, d_min)

    warnings: list[str] = []
    if warn_indices and min_c_seen is not None:
        warnings.append(f"Delik büküm çizgisine çok yakın ({min_c_seen:.1f} mm)")

    info = {
        "source": "KA",
        "t": t,
        "w": width,
        "length": length,
        "bd": 0.0 if do_expand else bd_auto,
        "bd_auto": bd_auto,
        "bd_zero": do_expand,
        "ka_expanded": do_expand,
        "bd_label": "Düşüm kapalı (BD = 0)" if do_expand else "Tekla açınımı",
        "bd_source": bd_source,
        "holes": holes,
        "flipped": False,
        "warnings": warnings,
        "warn_hole_indices": warn_indices,
        "bend_line_mode": s.bend_line,
        "bends": bends_out,
    }
    return out_lines, info


# --------------------------------------------------------------------------- #
# Ana analiz / dönüştürme
# --------------------------------------------------------------------------- #
def parse_qty_int(raw: str, default: int = 1) -> int:
    """DSTV adet metnini tam sayıya çevirir."""
    try:
        s_val = (raw or "").strip().replace(",", ".")
        if not s_val:
            return default
        return int(round(float(s_val)))
    except ValueError:
        return default


def analyze_file(path: str, s: Settings) -> PartResult:
    fname = os.path.basename(path)
    ov = s.get_override(path)
    try:
        nc = Nc1(path)
    except Exception as ex:
        return PartResult(fname, path, KIND_ERROR, note=f"Okunamadı: {ex}", override=ov)

    res = PartResult(fname, path, KIND_SKIP, encoding=nc.encoding, override=ov)
    if not nc.valid:
        res.note = "Geçerli DSTV başlığı yok"
        return res

    res.piece = nc.get(F_PIECE)
    res.profile = nc.get(F_PROFILE)
    res.qty_orig = nc.get(F_QTY)
    orig_qty = parse_qty_int(res.qty_orig, default=1)
    if ov.qty is not None:
        eff_qty = max(0, int(ov.qty))
        res.qty = str(eff_qty)
    else:
        eff_qty = orig_qty
        res.qty = res.qty_orig
    res.material_old = nc.get(F_MATERIAL)
    code = nc.get(F_CODE).upper()
    prof = res.profile.upper()

    if not ov.include:
        res.kind = KIND_SKIP
        res.thickness = nc.getf(F_TF) or nc.getf(F_WIDTH)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.note = "Kullanıcı tarafından hariç tutuldu"
        return res

    if eff_qty <= 0:
        res.kind = KIND_SKIP
        res.qty = "0"
        res.thickness = nc.getf(F_TF) or nc.getf(F_WIDTH)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.note = "Adet 0 — çıktı alınmayacak"
        return res

    plate_prefix = prof.startswith(("PL", "BL")) or (s.convert_fl and prof.startswith("FL"))
    ka_bends: list[BendLine] = []
    if code == "B" and plate_prefix:
        ka_bends = parse_ka_blocks(nc)
        res.kind = KIND_BENT if ka_bends else KIND_PLATE
    elif code == "L" and prof.startswith(("BL", "PL")):
        if not s.unfold_l:
            res.note = "Bükümlü (L) açınımı kapalı"
            return res
        res.kind = KIND_BENT
    else:
        res.note = f"Düz sac değil (profil '{res.profile}', kod '{code}')"
        return res

    # Profil, malzeme ve adet
    hdr_notes: list[str] = []
    if res.profile != "PL":
        nc.set(F_PROFILE, "  PL")
        res.changes.append(f"Profil {res.profile} → PL")
        hdr_notes.append("PL")

    mat_mode = ov.material if ov.material else s.material_mode
    res.material_new = map_material(res.material_old, mat_mode)
    if res.material_new != res.material_old:
        nc.set(F_MATERIAL, f"  {res.material_new}")
        res.changes.append(f"Malzeme {res.material_old} → {res.material_new}")
        hdr_notes.append(res.material_new)

    if ov.qty is not None and eff_qty != orig_qty:
        nc.set(F_QTY, f"  {eff_qty}")
        res.changes.append(f"Adet {res.qty_orig or orig_qty} → {eff_qty}")
        hdr_notes.append(f"x{eff_qty}")

    part_notes: list[str] = []
    if res.kind == KIND_PLATE:
        res.thickness = nc.getf(F_WIDTH) or nc.getf(F_TF)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.output_lines = nc.lines
    elif ka_bends:
        new_lines, info = process_ka_plate(nc, s, ka_bends, ov)
        res.bend_info = info
        res.warnings = list(info["warnings"])
        res.thickness = info["t"]
        res.length, res.width = info["length"], info["w"]
        res.output_lines = new_lines
        ang_txt = ", ".join(format_bend_label(b.angle, style="ui") for b in info["bends"])
        b_note = f"{len(ka_bends)} büküm ({ang_txt})"
        if s.bend_section_only:
            b_note += " · Sadece 3 görünüş kesit"
        elif info.get("bd_zero"):
            b_note += " · Düşümsüz (BD=0)"
        res.changes.append(b_note)
        part_notes.append(b_note)
    else:
        new_lines, info, err = unfold_l(nc, s, ov)
        if new_lines is None:
            res.kind = KIND_MANUAL
            res.note = err
            res.thickness = nc.getf(F_TF)
            return res
        res.bend_info = info
        res.warnings = list(info["warnings"])
        res.thickness = info["t"]
        res.length, res.width = info["length"], info["w"]
        res.output_lines = new_lines
        if s.bend_section_only:
            u_note = f"Sadece 3 görünüş kesit ({fmt_mm(info['a'])}×{fmt_mm(info['b'])}, 90°)"
        elif abs(info["bd"]) < 1e-6:
            u_note = f"Düşümsüz {fmt_mm(info['a'])}+{fmt_mm(info['b'])} = {fmt_mm(info['w'])} mm (BD=0)"
        else:
            u_note = f"Açınım {fmt_mm(info['a'])}+{fmt_mm(info['b'])} − {info['bd']:.1f} = {fmt_mm(info['w'])} mm"
        res.changes.append(f"{u_note} ({info['bd_label']})")
        part_notes.append(u_note)
        if info["flipped"]:
            res.changes.append("Delik tarafı ters çevrildi")
            part_notes.append("Ters çevrildi")

    # Opsiyonel lazer yazısı (SI / DXF markalama) + opsiyonel büküm açısı kazıma
    mtext_si = build_mark_text(res.piece, os.path.dirname(path), s, ov, preserve_turkish=False)
    mtext_dxf = build_mark_text(res.piece, os.path.dirname(path), s, ov, preserve_turkish=True)
    need_geo = bool(mtext_si or mtext_dxf) or (
        s.bend_mark_angle and res.bend_info and s.bend_line != "NONE"
    )
    if need_geo and res.output_lines:
        outer_pts, _, holes_geo = extract_plate_geometry(res.output_lines)
        bends_geo = (res.bend_info or {}).get("bends")
        by = (res.bend_info or {}).get("y_bend")
        if mtext_si or mtext_dxf:
            mark = place_mark_text(
                outer_pts, holes_geo, mtext_dxf or mtext_si, s.mark_height, bend_y=by, bends=bends_geo
            )
            if mark:
                mark["text"] = mtext_si
                mark["dxf_text"] = mtext_dxf
                res.output_lines = inject_si_block(res.output_lines, mark, nc.eol)
                res.mark_info = mark
                m_note = f"Yazı: {mtext_dxf or mtext_si}"
                res.changes.append(f"Lazer yazısı: {mtext_dxf or mtext_si}")
                part_notes.append(m_note)

        if s.bend_mark_angle and res.bend_info and bends_geo and s.bend_line != "NONE":
            ang_marks = place_bend_angle_marks(outer_pts, holes_geo, bends_geo, s.mark_height)
            if ang_marks:
                res.bend_info["angle_marks"] = ang_marks
                for am in ang_marks:
                    res.output_lines = inject_si_block(res.output_lines, am, nc.eol)
                res.changes.append("Büküm açısı markalandı")
                part_notes.append("Açı markalı")

    res.needs_write = bool(res.changes)
    note_parts = list(part_notes)
    if hdr_notes:
        note_parts.append(" · ".join(hdr_notes) if part_notes else " | ".join(res.changes))
    res.note = "  ·  ".join(note_parts) if note_parts else "Zaten uyumlu"
    if res.warnings:
        res.note = f"{res.warnings[0]}  |  {res.note}"
    return res


def write_result(res: PartResult, s: Settings, out_dir: str | None) -> str:
    """Sonucu diske yazar. out_dir None ise kaynak dosyanın üzerine yazar. Hedef yolu döner."""
    if res.output_lines is None:
        raise ValueError("Yazılacak çıktı yok")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        target = os.path.join(out_dir, res.filename)
        if os.path.abspath(target) == os.path.abspath(res.path):
            raise ValueError("Çıktı klasörü kaynak klasörle aynı olamaz")
    else:
        target = res.path
        if not res.needs_write:
            return target
        if s.backup and not os.path.exists(target + ".bak"):
            shutil.copy2(target, target + ".bak")
    with open(target, "w", encoding=res.encoding, newline="") as f:
        f.writelines(res.output_lines)
    return target


def list_nc1(folder: str) -> list[str]:
    try:
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".nc1"))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names]


def _dstv_points_to_lwpoly(pts_r: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """DSTV kontur noktalarını (x, y, radyüs) kapalı LWPOLYLINE (x, y, bulge) listesine çevirir."""
    cleaned: list[tuple[float, float, float]] = []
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
    out: list[tuple[float, float, float]] = []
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


def _lwpoly_bbox(verts: list[tuple[float, float, float]]) -> tuple[float, float, float, float]:
    """Bulge yaylarını da hesaba katarak kapalı LWPOLYLINE sınır kutusunu döner."""
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    n = len(verts)
    for i in range(n):
        x0, y0, b = verts[i]
        if abs(b) < 1e-9:
            continue
        x1, y1, _ = verts[(i + 1) % n]
        try:
            center, start_ang, end_ang, radius = bulge_to_arc((x0, y0), (x1, y1), b)
            sweep = (end_ang - start_ang) % (2.0 * math.pi)
            if sweep < 1e-9:
                sweep = 2.0 * math.pi
            for k in range(1, 16):
                ang = start_ang + sweep * (k / 16.0)
                xs.append(center[0] + radius * math.cos(ang))
                ys.append(center[1] + radius * math.sin(ang))
        except Exception:
            pass
    return min(xs), min(ys), max(xs), max(ys)


def _slot_to_lwpoly(h: Hole, dx: float, dy: float) -> list[tuple[float, float, float]]:
    """Oval (slot) deliği kapalı stadyum LWPOLYLINE köşe listesine çevirir."""
    c1x, c1y = h.x - dx, h.y - dy
    c2x, c2y = h.x + h.ex - dx, h.y + h.ey - dy
    r = h.d / 2.0
    length = math.hypot(h.ex, h.ey)
    ux, uy = h.ex / length, h.ey / length
    nx, ny = -uy, ux
    return [
        (round(c1x - nx * r, 4), round(c1y - ny * r, 4), 0.0),
        (round(c2x - nx * r, 4), round(c2y - ny * r, 4), 1.0),
        (round(c2x + nx * r, 4), round(c2y + ny * r, 4), 0.0),
        (round(c1x + nx * r, 4), round(c1y + ny * r, 4), 1.0),
    ]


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


def extract_plate_dxf_geometry(
    lines: list[str],
) -> tuple[list[tuple[float, float, float]], list[list[tuple[float, float, float]]], list[Hole]]:
    """DXF ihracı için dış kontur (bulge'lu), iç konturlar ve tekrarları ayıklanmış delikleri döner."""
    outer: list[tuple[float, float, float]] = []
    inner: list[list[tuple[float, float, float]]] = []
    holes: list[Hole] = []
    seen_holes: set[tuple[float, float, float, float, float]] = set()
    for tag, bl in _extract_dstv_blocks(lines):
        if tag == "AK":
            pts_r = parse_contours_with_bulge(bl).get("v")
            if pts_r and not outer:
                outer = _dstv_points_to_lwpoly(pts_r)
        elif tag == "IK":
            pts_r = parse_contours_with_bulge(bl).get("v")
            if pts_r:
                poly = _dstv_points_to_lwpoly(pts_r)
                if len(poly) >= 3:
                    inner.append(poly)
        elif tag == "BO":
            for l in bl:
                face, toks = parse_data_line(l)
                if face not in (None, "v") or len(toks) < 3:
                    continue
                d = toks[2][0]
                if d <= 0:
                    continue
                ex = ey = 0.0
                if len(toks) >= 7 and toks[3][1] == "l":
                    ex, ey = toks[4][0], toks[5][0]
                hl = Hole(toks[0][0], toks[1][0], d, ex, ey)
                key = (round(hl.x, 3), round(hl.y, 3), round(hl.d, 3), round(hl.ex, 3), round(hl.ey, 3))
                if key not in seen_holes:
                    seen_holes.add(key)
                    holes.append(hl)
    return outer, inner, holes


def _safe_filename_part(txt: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", txt.strip())
    return cleaned.strip("_")


def dxf_thickness_folder(thickness: float) -> str:
    """Kalınlık değerine göre DXF alt klasör adını döner (örn. '8mm', '12.5mm')."""
    if thickness and thickness > 0:
        return f"{fmt_thk(thickness)}mm"
    return "Diger"


def dxf_category_folder(res: PartResult) -> str:
    """Parçanın DXF kategori klasörünü döner: bükümlüler ayrı 'Bukumlu', düz saclar '8mm'/'10mm'."""
    if res.kind == KIND_BENT:
        return "Bukumlu"
    return dxf_thickness_folder(res.thickness)


def build_dxf_filename(
    res: PartResult, s: Settings, used_names: set[str] | None = None, folder_key: str = ""
) -> str:
    """DXF çıktı dosya adını oluşturur ve çakışma varsa numaralandırır."""
    poz = _safe_filename_part(res.piece) or _safe_filename_part(os.path.splitext(res.filename)[0]) or "PARCA"
    if s.dxf_name_mode == "SIMPLE":
        stem = poz
    else:
        thk = fmt_thk(res.thickness) if res.thickness > 0 else "0"
        qty = _safe_filename_part(res.qty or "1") or "1"
        if s.dxf_name_include_material:
            mat = _safe_filename_part(res.material_new or res.material_old or "MS") or "MS"
            stem = f"{poz}_{mat}_{thk}mm_x{qty}"
        else:
            stem = f"{poz}_{thk}mm_x{qty}"
    if used_names is not None:
        base_stem = stem
        fk = folder_key.lower()
        n = 2
        while (f"{fk}/{stem.lower()}" if fk else stem.lower()) in used_names:
            stem = f"{base_stem}_{n}"
            n += 1
        used_names.add(f"{fk}/{stem.lower()}" if fk else stem.lower())
    return f"{stem}.dxf"


def _scan_poly_span_x(poly: list[tuple[float, float]], y_q: float, fallback: tuple[float, float]) -> tuple[float, float]:
    """Kapalı dış konturun y = y_q yatay doğrusundaki (min_x, max_x) kesim aralığını döner."""
    hits: list[float] = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ay <= y_q < by) or (by <= y_q < ay):
            t = (y_q - ay) / (by - ay)
            hits.append(ax + t * (bx - ax))
    return (min(hits), max(hits)) if len(hits) >= 2 else fallback


def _scan_poly_span_y(poly: list[tuple[float, float]], x_q: float, fallback: tuple[float, float]) -> tuple[float, float]:
    """Kapalı dış konturun x = x_q düşey doğrusundaki (min_y, max_y) kesim aralığını döner."""
    hits: list[float] = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ax <= x_q < bx) or (bx <= x_q < ax):
            t = (x_q - ax) / (bx - ax)
            hits.append(ay + t * (by - ay))
    return (min(hits), max(hits)) if len(hits) >= 2 else fallback


def _offset_thick_chain(nodes: list[tuple[float, float]], ht: float) -> tuple[list[tuple[float, float]], list[tuple[float, float]], list[tuple[float, float]]]:
    """Merkez çizgi düğümlerinden çift cidarlı (et kalınlıklı) kapalı sac kesit poligonu üretir."""
    m = len(nodes) - 1
    dirs: list[tuple[float, float]] = []
    norms: list[tuple[float, float]] = []
    for k in range(m):
        dx = nodes[k + 1][0] - nodes[k][0]
        dy = nodes[k + 1][1] - nodes[k][1]
        L = max(math.hypot(dx, dy), 1e-6)
        ux, uy = dx / L, dy / L
        dirs.append((ux, uy))
        norms.append((-uy, ux))  # Sol (üst / lazer 'v') normali

    def _side_pts(sign: float) -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = [
            (nodes[0][0] + sign * ht * norms[0][0], nodes[0][1] + sign * ht * norms[0][1])
        ]
        for k in range(m - 1):
            px, py = nodes[k + 1]
            u0x, u0y = dirs[k]
            u1x, u1y = dirs[k + 1]
            p0x, p0y = px + sign * ht * norms[k][0], py + sign * ht * norms[k][1]
            p1x, p1y = px + sign * ht * norms[k + 1][0], py + sign * ht * norms[k + 1][1]
            det = u0x * u1y - u0y * u1x
            if abs(det) > 1e-3:
                dpx, dpy = p1x - p0x, p1y - p0y
                s_val = (dpx * u1y - dpy * u1x) / det
                lim = 2.8 * ht
                s_val = max(-lim, min(lim, s_val))
                pts.append((p0x + s_val * u0x, p0y + s_val * u0y))
            else:
                pts.append((p0x, p0y))
        pts.append((nodes[-1][0] + sign * ht * norms[-1][0], nodes[-1][1] + sign * ht * norms[-1][1]))
        return pts

    top_pts = _side_pts(1.0)
    bot_pts = _side_pts(-1.0)
    return top_pts, bot_pts, top_pts + list(reversed(bot_pts))


def compute_bend_section_data(res: PartResult, dim_mode: str = "OUTER") -> dict | None:
    """Abkant operatörü için büküm dayama ölçü zincirlerini ve 2B kıvrılmış sac kesitini hesaplar."""
    if not res.bend_info or not res.output_lines:
        return None
    bends_raw: list[BendLine] = res.bend_info.get("bends") or []
    if not bends_raw:
        return None
    outer_pts, _, _ = extract_plate_geometry(res.output_lines)
    if len(outer_pts) < 3:
        return None

    mode = "INNER" if dim_mode == "INNER" else "OUTER"
    xs = [pt[0] for pt in outer_pts]
    ys = [pt[1] for pt in outer_pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pw, ph = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    t = max(float(res.thickness or 0.0), 1.0)

    b0 = bends_raw[0]
    if abs(b0.y2 - b0.y1) >= abs(b0.x2 - b0.x1):
        axis = "X"
        bend_len = round(ph, 2)
        sorted_bends = sorted(bends_raw, key=lambda b: (b.x1 + b.x2) / 2.0)
        b_coords = [round((b.x1 + b.x2) / 2.0, 2) for b in sorted_bends]
        eps = min(0.05, ph * 0.01)
        span_a = _scan_poly_span_x(outer_pts, y0 + eps, (x0, x1))  # Alt kenar
        span_b = _scan_poly_span_x(outer_pts, y1 - eps, (x0, x1))  # Üst kenar
        name_a, name_b = "Alt kenar", "Üst kenar"
    else:
        axis = "Y"
        bend_len = round(pw, 2)
        sorted_bends = sorted(bends_raw, key=lambda b: (b.y1 + b.y2) / 2.0)
        b_coords = [round((b.y1 + b.y2) / 2.0, 2) for b in sorted_bends]
        eps = min(0.05, pw * 0.01)
        span_a = _scan_poly_span_y(outer_pts, x0 + eps, (y0, y1))  # Sol kenar
        span_b = _scan_poly_span_y(outer_pts, x1 - eps, (y0, y1))  # Sağ kenar
        name_a, name_b = "Sol kenar", "Sağ kenar"

    is_tapered = (abs(span_a[0] - span_b[0]) > 0.5) or (abs(span_a[1] - span_b[1]) > 0.5)

    def _make_chain(lo: float, hi: float, coords: list[float], lbl: str) -> dict:
        pts = [lo] + coords + [hi]
        segs = [round(max(0.0, pts[i + 1] - pts[i]), 2) for i in range(len(pts) - 1)]
        return {
            "label": lbl,
            "start": round(lo, 2),
            "end": round(hi, 2),
            "total": round(hi - lo, 2),
            "cuts": list(coords),
            "segments": segs,
        }

    chain_a = _make_chain(span_a[0], span_a[1], b_coords, name_a)
    chain_b = _make_chain(span_b[0], span_b[1], b_coords, name_b)
    if chain_b["total"] >= chain_a["total"]:
        primary_chain, secondary_chain = chain_b, (chain_a if is_tapered else None)
    else:
        primary_chain, secondary_chain = chain_a, (chain_b if is_tapered else None)

    schedule: list[dict] = []
    for idx, (b, bc) in enumerate(zip(sorted_bends, b_coords), 1):
        schedule.append({
            "index": idx,
            "coord": bc,
            "from_start": round(bc - primary_chain["start"], 2),
            "from_end": round(primary_chain["end"] - bc, 2),
            "alt_from_start": round(bc - secondary_chain["start"], 2) if secondary_chain else None,
            "alt_from_end": round(secondary_chain["end"] - bc, 2) if secondary_chain else None,
            "dir_up": b.angle >= 0,
            "raw_angle": round(b.angle, 2),
            "bend_angle": round(abs(b.angle), 2),
            "inner_angle": round(max(0.0, 180.0 - abs(b.angle)), 2),
            "radius": round(b.radius, 2),
            "bend_len": bend_len,
        })

    # Kıvrılmış 2B kesit geometrisi (gerçek merkez ekseni -> dış/iç yüzey teğet kaymalı ölçülendirme)
    bi = res.bend_info
    ht_true = t / 2.0
    if bi.get("source") == "L" and bi.get("leg_u") and bi.get("leg_v"):
        sh0 = ht_true * math.tan(math.radians(abs(sorted_bends[0].angle)) / 2.0)
        center_lens = [max(4.0, float(bi["leg_u"]) - sh0), max(4.0, float(bi["leg_v"]) - sh0)]
    elif bi.get("source") == "KA" and bi.get("ka_expanded"):
        m_p = len(primary_chain["segments"])
        center_lens = []
        for k, sv in enumerate(primary_chain["segments"]):
            ang_L = sorted_bends[k - 1].angle if k > 0 else None
            ang_R = sorted_bends[k].angle if k < m_p - 1 else None
            dL = ht_true * math.tan(math.radians(abs(ang_L)) / 2.0) if ang_L is not None else 0.0
            dR = ht_true * math.tan(math.radians(abs(ang_R)) / 2.0) if ang_R is not None else 0.0
            center_lens.append(max(4.0, float(sv) - dL - dR))
    else:
        center_lens = [max(4.0, float(sv)) for sv in primary_chain["segments"]]

    nodes_raw: list[tuple[float, float]] = [(0.0, 0.0)]
    seg_angles: list[float] = []
    cur_ang = 0.0
    for k, sl in enumerate(center_lens):
        seg_angles.append(cur_ang)
        nodes_raw.append((
            nodes_raw[-1][0] + sl * math.cos(cur_ang),
            nodes_raw[-1][1] + sl * math.sin(cur_ang),
        ))
        if k < len(sorted_bends):
            cur_ang += math.radians(sorted_bends[k].angle)

    base_idx = max(range(len(center_lens)), key=lambda i: center_lens[i])
    rot = -seg_angles[base_idx]
    cr, sr = math.cos(rot), math.sin(rot)
    nodes_rot = [(px * cr - py * sr, px * sr + py * cr) for px, py in nodes_raw]

    _, _, true_poly_env = _offset_thick_chain(nodes_rot, ht_true)
    env_w = round(max(pt[0] for pt in true_poly_env) - min(pt[0] for pt in true_poly_env), 2)
    env_h = round(max(pt[1] for pt in true_poly_env) - min(pt[1] for pt in true_poly_env), 2)

    m_seg = len(center_lens)

    def _build_section_geom(ht_use: float) -> dict:
        top_pts, bot_pts, thick_raw = _offset_thick_chain(nodes_rot, ht_use)
        s_min_x = min(pt[0] for pt in thick_raw)
        s_min_y = min(pt[1] for pt in thick_raw)

        nodes = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in nodes_rot]
        top_s = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in top_pts]
        bot_s = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in bot_pts]
        thick_poly = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in thick_raw]

        sec_w = max(pt[0] for pt in thick_poly)
        sec_h = max(pt[1] for pt in thick_poly)

        corners: list[dict] = []
        for k, b in enumerate(sorted_bends):
            p_prev, p_cur, p_next = nodes[k], nodes[k + 1], nodes[k + 2]
            v1x, v1y = p_prev[0] - p_cur[0], p_prev[1] - p_cur[1]
            v2x, v2y = p_next[0] - p_cur[0], p_next[1] - p_cur[1]
            l1 = max(math.hypot(v1x, v1y), 1e-6)
            l2 = max(math.hypot(v2x, v2y), 1e-6)
            bx, by = -(v1x / l1 + v2x / l2), -(v1y / l1 + v2y / l2)
            blen = math.hypot(bx, by)
            if blen < 1e-4:
                bx, by = 0.0, 1.0 if b.angle < 0 else -1.0
            else:
                bx, by = bx / blen, by / blen
            corners.append({
                "index": k + 1,
                "pt": p_cur,
                "out_dir": (round(bx, 4), round(by, 4)),
                "dir_up": b.angle >= 0,
                "bend_angle": round(abs(b.angle), 2),
                "inner_angle": round(max(0.0, 180.0 - abs(b.angle)), 2),
                "radius": round(b.radius, 2),
            })

        segments_info: list[dict] = []
        for k, sl in enumerate(center_lens):
            ax, ay = nodes[k]
            bx, by = nodes[k + 1]
            dx_s, dy_s = bx - ax, by - ay
            L_s = max(math.hypot(dx_s, dy_s), 1e-6)
            ux, uy = dx_s / L_s, dy_s / L_s
            nx_s, ny_s = -uy, ux

            ang_L = sorted_bends[k - 1].angle if k > 0 else None
            ang_R = sorted_bends[k].angle if k < m_seg - 1 else None
            dL = ht_true * math.tan(math.radians(abs(ang_L)) / 2.0) if ang_L is not None else 0.0
            dR = ht_true * math.tan(math.radians(abs(ang_R)) / 2.0) if ang_R is not None else 0.0
            outer_len = round(sl + dL + dR, 2)
            inner_len = round(max(0.0, sl - dL - dR), 2)

            dL_v = ht_use * math.tan(math.radians(abs(ang_L)) / 2.0) if ang_L is not None else 0.0
            dR_v = ht_use * math.tan(math.radians(abs(ang_R)) / 2.0) if ang_R is not None else 0.0
            ref_ang = ang_L if ang_L is not None else (ang_R if ang_R is not None else -90.0)
            outer_face_sign = -1.0 if ref_ang >= 0 else 1.0
            face_sign = outer_face_sign if mode == "OUTER" else -outer_face_sign

            if mode == "OUTER":
                s0_v, s1_v, seg_val = -dL_v, L_s + dR_v, outer_len
            else:
                s0_v = dL_v
                s1_v = max(s0_v + 1.0, L_s - dR_v)
                seg_val = inner_len

            dim_p1 = (
                round(ax + face_sign * ht_use * nx_s + s0_v * ux, 4),
                round(ay + face_sign * ht_use * ny_s + s0_v * uy, 4),
            )
            dim_p2 = (
                round(ax + face_sign * ht_use * nx_s + s1_v * ux, 4),
                round(ay + face_sign * ht_use * ny_s + s1_v * uy, 4),
            )
            segments_info.append({
                "mid": (round((ax + bx) / 2.0, 4), round((ay + by) / 2.0, 4)),
                "top_mid": (round((top_s[k][0] + top_s[k + 1][0]) / 2.0, 4), round((top_s[k][1] + top_s[k + 1][1]) / 2.0, 4)),
                "bot_mid": (round((bot_s[k][0] + bot_s[k + 1][0]) / 2.0, 4), round((bot_s[k][1] + bot_s[k + 1][1]) / 2.0, 4)),
                "normal": (round(nx_s, 4), round(ny_s, 4)),
                "face_sign": face_sign,
                "dim_p1": dim_p1,
                "dim_p2": dim_p2,
                "dim_normal": (round(face_sign * nx_s, 4), round(face_sign * ny_s, 4)),
                "length": seg_val,
                "outer_length": outer_len,
                "inner_length": inner_len,
                "is_base": k == base_idx,
            })

        anchor_frac = 0.72 if segments_info[base_idx]["face_sign"] > 0 else 0.5
        p_t0, p_t1 = top_s[base_idx], top_s[base_idx + 1]
        base_top_mid = (
            round(p_t0[0] + (p_t1[0] - p_t0[0]) * anchor_frac, 4),
            round(p_t0[1] + (p_t1[1] - p_t0[1]) * anchor_frac, 4),
        )
        return {
            "nodes": nodes,
            "top_s": top_s,
            "bot_s": bot_s,
            "thick_poly": thick_poly,
            "ht": ht_use,
            "sec_w": round(sec_w, 4),
            "sec_h": round(sec_h, 4),
            "env_w": env_w,
            "env_h": env_h,
            "base_idx": base_idx,
            "top_face_anchor": base_top_mid,
            "corners": corners,
            "segments": segments_info,
        }

    ht_vis = max(ht_true, max(center_lens) * 0.006)
    section_1to1 = _build_section_geom(ht_true)
    section_vis = _build_section_geom(ht_vis)

    out_sec = {
        "axis": axis,
        "dim_mode": mode,
        "bd_zero": bool(bi.get("bd_zero") or (bi.get("source") == "L" and abs(float(bi.get("bd", 0.0))) < 1e-6)),
        "plate_x0": x0, "plate_y0": y0, "plate_x1": x1, "plate_y1": y1,
        "plate_w": round(pw, 2), "plate_h": round(ph, 2),
        "bend_len": bend_len,
        "t": t,
        "is_tapered": is_tapered,
        "primary_chain": primary_chain,
        "secondary_chain": secondary_chain,
        "schedule": schedule,
        "section": section_vis,
        "section_1to1": section_1to1,
    }
    holes_3d_info = _compute_section_holes_3d(res, out_sec)
    out_sec["holes_3d"] = holes_3d_info["holes"]
    out_sec["cut_z"] = holes_3d_info["cut_z"]
    out_sec["hole_summary"] = holes_3d_info["summary"]
    section_1to1["sec_holes"] = _project_holes_to_section_walls(section_1to1, holes_3d_info["holes"], holes_3d_info["cut_z"])
    section_vis["sec_holes"] = _project_holes_to_section_walls(section_vis, holes_3d_info["holes"], holes_3d_info["cut_z"])
    return out_sec


def _clean_dxf_tr_text(txt: str) -> str:
    """DXF metinleri için Türkçe karakterleri (ÇĞİÖŞÜçğıöşü) koruyarak boşlukları temizler."""
    return re.sub(r"\s+", " ", (txt or "")).strip()[:64]


def _compute_section_holes_3d(res: PartResult, sec: dict) -> dict:
    """Bükümlü parçadaki tüm delik/slotları büküm düşümü bozulması olmadan gerçek 3B kol koordinatlarına çevirir."""
    bi = res.bend_info or {}
    sec1 = sec.get("section_1to1") or sec["section"]
    nodes: list[tuple[float, float]] = sec1["nodes"]
    m_seg = len(nodes) - 1
    L_b = max(float(sec["bend_len"]), 1.0)
    ht_true = max(float(sec["t"]), 1.0) / 2.0
    axis = sec["axis"]
    p_ch = sec["primary_chain"]
    cuts_rel = [c - p_ch["start"] for c in p_ch["cuts"]]
    seg_bounds = [0.0] + cuts_rel + [max(float(p_ch["total"]), 1.0)]
    x0, y0 = sec["plate_x0"], sec["plate_y0"]

    seg_lens = [
        max(math.hypot(nodes[k + 1][0] - nodes[k][0], nodes[k + 1][1] - nodes[k][1]), 1e-6)
        for k in range(m_seg)
    ]

    holes_out: list[dict] = []
    if bi.get("source") == "L" and bi.get("holes_3d"):
        leg_u = float(bi.get("leg_u", 0.0))
        for h3 in bi["holes_3d"]:
            d = float(h3["d"])
            r = d / 2.0
            ez = float(h3.get("ez", 0.0))
            es = float(h3.get("es", 0.0))
            is_slot = (abs(ez) > 1e-4 or abs(es) > 1e-4)
            z1 = float(h3["z"])
            z2 = z1 + ez
            s_heel = float(h3["s_heel"])
            if h3["face"] == "u":
                k = 0
                s_c = max(0.0, min(seg_lens[0], leg_u - s_heel))
            else:
                k = min(1, m_seg - 1)
                s_c = max(0.0, min(seg_lens[k], s_heel - ht_true))
            s1 = s_c - es / 2.0
            s2 = s_c + es / 2.0
            holes_out.append({
                "seg": k,
                "z1": z1, "z2": z2,
                "z_lo": min(z1, z2) - r, "z_hi": max(z1, z2) + r,
                "s1": s1, "s2": s2,
                "s_lo": min(s1, s2) - r, "s_hi": max(s1, s2) + r,
                "d": d, "is_slot": is_slot,
                "slot_len": round(math.hypot(ez, es) + d, 1) if is_slot else 0.0,
            })
    else:
        _, _, raw_holes = extract_plate_geometry(res.output_lines or [])
        ka_exp = bool(bi.get("ka_expanded"))
        bends_raw = sorted(
            (bi.get("bends") or []),
            key=lambda b: ((b.x1 + b.x2) / 2.0 if axis == "X" else (b.y1 + b.y2) / 2.0),
        )
        for hl in raw_holes:
            r = hl.d / 2.0
            is_slot = (abs(hl.ex) > 1e-4 or abs(hl.ey) > 1e-4)
            if axis == "X":
                s_start, z1 = hl.x - p_ch["start"], hl.y - y0
                ds, dz = hl.ex, hl.ey
            else:
                s_start, z1 = hl.y - p_ch["start"], hl.x - x0
                ds, dz = hl.ey, hl.ex
            z2 = z1 + dz
            s_mid = s_start + ds / 2.0
            k = 0
            for j, cut_v in enumerate(cuts_rel):
                if s_mid >= cut_v:
                    k = j + 1
            k = max(0, min(k, m_seg - 1))
            dL = (
                ht_true * math.tan(math.radians(abs(bends_raw[k - 1].angle)) / 2.0)
                if (ka_exp and k > 0 and k - 1 < len(bends_raw))
                else 0.0
            )
            s1 = (s_start - seg_bounds[k]) - dL
            s2 = s1 + ds
            holes_out.append({
                "seg": k,
                "z1": z1, "z2": z2,
                "z_lo": min(z1, z2) - r, "z_hi": max(z1, z2) + r,
                "s1": s1, "s2": s2,
                "s_lo": min(s1, s2) - r, "s_hi": max(s1, s2) + r,
                "d": hl.d, "is_slot": is_slot,
                "slot_len": round(math.hypot(dz, ds) + hl.d, 1) if is_slot else 0.0,
            })

    # A-A kesit düzlemi (cut_z): delik varsa L_b/2'ye en yakın delik merkezinden geçir!
    if holes_out:
        best_h = min(holes_out, key=lambda h: abs(((h["z1"] + h["z2"]) / 2.0) - L_b * 0.5))
        cut_z = round((best_h["z1"] + best_h["z2"]) / 2.0, 3)
    else:
        cut_z = round(L_b * 0.5, 3)

    # Delik özet etiketi (örn. "4× SLOT 14×24", "6× Ø18")
    summary_parts: list[str] = []
    if holes_out:
        groups: dict[str, int] = {}
        for h in holes_out:
            if h["is_slot"]:
                lbl = f"SLOT {fmt_mm(h['d'])}×{fmt_mm(h['slot_len'])}"
            else:
                lbl = f"Ø{fmt_mm(h['d'])}"
            groups[lbl] = groups.get(lbl, 0) + 1
        for lbl, cnt in groups.items():
            summary_parts.append(f"{cnt}× {lbl}")

    return {"holes": holes_out, "cut_z": cut_z, "summary": ", ".join(summary_parts)}


def _project_holes_to_section_walls(sec_g: dict, holes_3d: list[dict], cut_z: float) -> list[dict]:
    """Kesit profilindeki her kol (segment) için et kalınlığı içinden geçen delik duvarlarını hesaplar."""
    if not holes_3d:
        return []
    nodes = sec_g["nodes"]
    ht = float(sec_g.get("ht", 4.0))
    m_seg = len(nodes) - 1

    # Aynı koldaki aynı (s_lo, s_hi) deliklerini tekilleştir; biri bile kesiliyorsa is_cut=True
    merged: dict[tuple[int, float, float], dict] = {}
    for h in holes_3d:
        k = h["seg"]
        if not (0 <= k < m_seg):
            continue
        ax, ay = nodes[k]
        bx, by = nodes[k + 1]
        L_k = max(math.hypot(bx - ax, by - ay), 1e-6)
        s_lo = max(1.0, min(L_k - 1.0, h["s_lo"]))
        s_hi = max(1.0, min(L_k - 1.0, h["s_hi"]))
        if s_hi - s_lo < 1.0:
            continue
        is_cut = (h["z_lo"] - 0.5 <= cut_z <= h["z_hi"] + 0.5)
        key = (k, round(s_lo, 1), round(s_hi, 1))
        if key in merged:
            merged[key]["is_cut"] = merged[key]["is_cut"] or is_cut
        else:
            ux, uy = (bx - ax) / L_k, (by - ay) / L_k
            nx, ny = -uy, ux
            s_mid = (s_lo + s_hi) / 2.0
            ext_c = max(ht * 0.9, 3.5)
            merged[key] = {
                "seg": k,
                "s_lo": s_lo,
                "s_hi": s_hi,
                "is_cut": is_cut,
                "label": f"SLOT {fmt_mm(h['d'])}×{fmt_mm(h['slot_len'])}" if h["is_slot"] else f"Ø{fmt_mm(h['d'])}",
                "lo_top": (round(ax + s_lo * ux + ht * nx, 4), round(ay + s_lo * uy + ht * ny, 4)),
                "lo_bot": (round(ax + s_lo * ux - ht * nx, 4), round(ay + s_lo * uy - ht * ny, 4)),
                "hi_top": (round(ax + s_hi * ux + ht * nx, 4), round(ay + s_hi * uy + ht * ny, 4)),
                "hi_bot": (round(ax + s_hi * ux - ht * nx, 4), round(ay + s_hi * uy - ht * ny, 4)),
                "cl_top": (round(ax + s_mid * ux + (ht + ext_c) * nx, 4), round(ay + s_mid * uy + (ht + ext_c) * ny, 4)),
                "cl_bot": (round(ax + s_mid * ux - (ht + ext_c) * nx, 4), round(ay + s_mid * uy - (ht + ext_c) * ny, 4)),
            }
    return list(merged.values())


def _emit_section_profile_dxf(
    msp,
    sec_g: dict,
    sp_fn,
    *,
    wall_attr: dict,
    gizli_attr: dict,
    center_attr: dict,
) -> None:
    """Kesit profilini çizer; A-A düzleminin kestiği deliklerde duvarı fiziksel olarak kesip açar, diğerlerini kesikli gösterir."""
    sec_holes: list[dict] = sec_g.get("sec_holes") or []
    cut_by_seg: dict[int, list[tuple[float, float]]] = {}
    for sh in sec_holes:
        if sh["is_cut"]:
            cut_by_seg.setdefault(sh["seg"], []).append((sh["s_lo"], sh["s_hi"]))

    if not cut_by_seg or "top_s" not in sec_g or "bot_s" not in sec_g:
        msp.add_lwpolyline([sp_fn(pt) for pt in sec_g["thick_poly"]], close=True, dxfattribs=wall_attr)
    else:
        nodes = sec_g["nodes"]
        top_s = sec_g["top_s"]
        bot_s = sec_g["bot_s"]
        m_seg = len(nodes) - 1
        # Başlangıç ve bitiş uç kapakları
        msp.add_line(sp_fn(bot_s[0]), sp_fn(top_s[0]), dxfattribs=wall_attr)
        msp.add_line(sp_fn(top_s[-1]), sp_fn(bot_s[-1]), dxfattribs=wall_attr)

        for k in range(m_seg):
            ax, ay = nodes[k]
            bx, by = nodes[k + 1]
            L_k = max(math.hypot(bx - ax, by - ay), 1e-6)
            ux, uy = (bx - ax) / L_k, (by - ay) / L_k
            raw_cuts = sorted(cut_by_seg.get(k, []))
            if not raw_cuts:
                msp.add_line(sp_fn(top_s[k]), sp_fn(top_s[k + 1]), dxfattribs=wall_attr)
                msp.add_line(sp_fn(bot_s[k]), sp_fn(bot_s[k + 1]), dxfattribs=wall_attr)
                continue
            # Üst ve alt kenar çizgilerini kesilen delik aralıklarında böl
            merged_iv: list[tuple[float, float]] = []
            for lo, hi in raw_cuts:
                if merged_iv and lo <= merged_iv[-1][1] + 0.5:
                    merged_iv[-1] = (merged_iv[-1][0], max(merged_iv[-1][1], hi))
                else:
                    merged_iv.append((lo, hi))

            for face_pts in (top_s, bot_s):
                p0x, p0y = face_pts[k]
                p1x, p1y = face_pts[k + 1]
                t0 = (p0x - ax) * ux + (p0y - ay) * uy
                t1 = (p1x - ax) * ux + (p1y - ay) * uy
                # Face segmentini t0..t1 ekseninde kes
                cur = t0
                for lo, hi in merged_iv:
                    c_lo = max(cur, min(t1, lo))
                    c_hi = max(c_lo, min(t1, hi))
                    if c_lo > cur + 0.2:
                        f0 = (cur - t0) / max(t1 - t0, 1e-6)
                        f1 = (c_lo - t0) / max(t1 - t0, 1e-6)
                        msp.add_line(
                            sp_fn((p0x + f0 * (p1x - p0x), p0y + f0 * (p1y - p0y))),
                            sp_fn((p0x + f1 * (p1x - p0x), p0y + f1 * (p1y - p0y))),
                            dxfattribs=wall_attr,
                        )
                    cur = max(cur, c_hi)
                if t1 > cur + 0.2:
                    f0 = (cur - t0) / max(t1 - t0, 1e-6)
                    msp.add_line(
                        sp_fn((p0x + f0 * (p1x - p0x), p0y + f0 * (p1y - p0y))),
                        sp_fn((p1x, p1y)),
                        dxfattribs=wall_attr,
                    )

    # Kesit duvarı delik yan kenarları ve eksen çizgileri
    for sh in sec_holes:
        w_attr = wall_attr if sh["is_cut"] else gizli_attr
        msp.add_line(sp_fn(sh["lo_bot"]), sp_fn(sh["lo_top"]), dxfattribs=w_attr)
        msp.add_line(sp_fn(sh["hi_bot"]), sp_fn(sh["hi_top"]), dxfattribs=w_attr)
        msp.add_line(sp_fn(sh["cl_bot"]), sp_fn(sh["cl_top"]), dxfattribs=center_attr)


def _dxf_dim_linear(
    msp,
    p1: tuple[float, float],
    p2: tuple[float, float],
    offset: float,
    text: str,
    attr: dict,
    text_h: float,
    text_rot_override: float | None = None,
) -> None:
    """DISPLAY katmanına basit CAD ölçü çizgisi (uzatma çizgisi + ok/tik + metin) çizer."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux  # offset pozitifse sola / yukarıya çıkar
    if abs(offset) > 1e-4:
        sign = 1.0 if offset >= 0 else -1.0
    else:
        sign = 1.0

    d1x, d1y = x1 + nx * offset, y1 + ny * offset
    d2x, d2y = x2 + nx * offset, y2 + ny * offset
    ext_over = sign * text_h * 0.45
    l_attr = {k: v for k, v in attr.items() if k != "style"}

    msp.add_line((round(x1, 3), round(y1, 3)), (round(d1x + nx * ext_over, 3), round(d1y + ny * ext_over, 3)), dxfattribs=l_attr)
    msp.add_line((round(x2, 3), round(y2, 3)), (round(d2x + nx * ext_over, 3), round(d2y + ny * ext_over, 3)), dxfattribs=l_attr)
    msp.add_line((round(d1x, 3), round(d1y, 3)), (round(d2x, 3), round(d2y, 3)), dxfattribs=l_attr)

    # Uç eğik mimari tikler
    tk = text_h * 0.35
    tx, ty = (ux + nx) * tk, (uy + ny) * tk
    for px, py in ((d1x, d1y), (d2x, d2y)):
        msp.add_line((round(px - tx, 3), round(py - ty, 3)), (round(px + tx, 3), round(py + ty, 3)), dxfattribs=l_attr)

    ang = math.degrees(math.atan2(dy, dx))
    if ang > 90.0:
        ang -= 180.0
    elif ang <= -90.0:
        ang += 180.0
    if text_rot_override is not None:
        ang = text_rot_override

    mx, my = (d1x + d2x) / 2.0, (d1y + d2y) / 2.0
    t_gap = text_h * 0.72
    tx_pos = mx + nx * sign * t_gap
    ty_pos = my + ny * sign * t_gap
    t_ent = msp.add_text(text, height=round(text_h, 2), dxfattribs={**attr, "rotation": round(ang, 2)})
    t_ent.set_placement((round(tx_pos, 3), round(ty_pos, 3)), align=TextEntityAlignment.MIDDLE_CENTER)


def compute_bent_3views_data(res: PartResult, dim_mode: str = "OUTER") -> dict | None:
    """Bükümlü parça için 1:1 ölçekli 3 ortografik görünüş (Üst, Ön, Kesit A-A), gerçek et kalınlığı ve delik verisini hesaplar."""
    sec = compute_bend_section_data(res, dim_mode=dim_mode)
    if not sec or not res.output_lines:
        return None
    sec1 = sec.get("section_1to1") or sec["section"]
    sec_w = max(float(sec1["sec_w"]), 1.0)
    sec_h = max(float(sec1["sec_h"]), 1.0)
    L_b = max(float(sec["bend_len"]), 1.0)
    t = max(float(sec["t"]), 1.0)
    ht_true = t / 2.0
    nodes: list[tuple[float, float]] = sec1["nodes"]
    thick_poly: list[tuple[float, float]] = sec1["thick_poly"]
    m_seg = len(nodes) - 1

    seg_dirs: list[tuple[float, float]] = []
    for k in range(m_seg):
        dx_k = nodes[k + 1][0] - nodes[k][0]
        dy_k = nodes[k + 1][1] - nodes[k][1]
        lk = max(math.hypot(dx_k, dy_k), 1e-6)
        seg_dirs.append((dx_k / lk, dy_k / lk))

    p_ch = sec["primary_chain"]
    cuts_rel = [c - p_ch["start"] for c in p_ch["cuts"]]
    seg_bounds = [0.0] + cuts_rel + [max(float(p_ch["total"]), 1.0)]

    def _map_flat_s_to_u(s_val: float) -> float:
        k = 0
        for j, cut_v in enumerate(cuts_rel):
            if s_val >= cut_v:
                k = j + 1
        k = max(0, min(k, m_seg - 1))
        lo_k, hi_k = seg_bounds[k], seg_bounds[k + 1]
        frac = (s_val - lo_k) / max(hi_k - lo_k, 1e-6)
        u = nodes[k][0] + frac * (nodes[k + 1][0] - nodes[k][0])
        return max(0.0, min(sec_w, u))

    # Üst görünüş (L_b x sec_w) dış konturu
    if sec["is_tapered"] and sec["secondary_chain"]:
        s_ch = sec["secondary_chain"]
        p_is_end = (p_ch["label"] in ("Üst kenar", "Sağ kenar"))
        lo_a = s_ch["start"] - p_ch["start"]
        hi_a = s_ch["end"] - p_ch["start"]
        u_a0, u_a1 = _map_flat_s_to_u(lo_a), _map_flat_s_to_u(hi_a)
        u_lo_s, u_hi_s = min(u_a0, u_a1), max(u_a0, u_a1)
        if p_is_end:
            top_outline = [(0.0, u_lo_s), (L_b, 0.0), (L_b, sec_w), (0.0, u_hi_s)]
        else:
            top_outline = [(0.0, 0.0), (L_b, u_lo_s), (L_b, u_hi_s), (0.0, sec_w)]
    else:
        top_outline = [(0.0, 0.0), (L_b, 0.0), (L_b, sec_w), (0.0, sec_w)]

    front_outline = [(0.0, 0.0), (L_b, 0.0), (L_b, sec_h), (0.0, sec_h)]

    # YALNIZCA gerçek fiziksel thick_poly yüzey köşeleri (ASLA t/2 merkez çizgisi değil!)
    def _classify_proj_edges(axis_idx: int, bound_hi: float) -> tuple[list[float], list[float]]:
        """axis_idx=0 -> Üst Görünüş (u kenarları, v yüksekliği görünürlük); axis_idx=1 -> Ön Görünüş (v kenarları)."""
        other_idx = 1 - axis_idx
        max_other = max(pt[other_idx] for pt in thick_poly)
        # Her fiziksel köşe koordinatını grupla
        groups: list[list[tuple[float, float]]] = []
        for pt in sorted(thick_poly, key=lambda p: p[axis_idx]):
            val = pt[axis_idx]
            if val <= 0.8 or val >= bound_hi - 0.8:
                continue
            if not groups or abs(val - groups[-1][0][axis_idx]) > 0.8:
                groups.append([pt])
            else:
                groups[-1].append(pt)
        vis_edges: list[float] = []
        hid_edges: list[float] = []
        for grp in groups:
            c_val = round(sum(p[axis_idx] for p in grp) / len(grp), 3)
            # Üst yüzeydeki / en yüksek köşe görünür, alttaki gizli
            if max(p[other_idx] for p in grp) >= max_other - 0.8:
                vis_edges.append(c_val)
            else:
                hid_edges.append(c_val)
        return vis_edges, hid_edges

    top_vis_u, top_hid_u = _classify_proj_edges(0, sec_w)
    front_vis_v, front_hid_v = _classify_proj_edges(1, sec_h)

    # Bozulmasız 3B delik/slotları Üst ve Ön görünüşlere projekte et
    top_holes: list[dict] = []       # Üst görünüşte yüzeye dik (gerçek daire/slot)
    top_wall_holes: list[dict] = []  # Üst görünüşte flanş kalınlığından geçen (gizli çizgi)
    front_holes: list[dict] = []     # Ön görünüşte yüzeye dik (gerçek daire/slot)
    front_wall_holes: list[dict] = []  # Ön görünüşte yatay sac kalınlığından geçen (gizli çizgi)

    for h in sec.get("holes_3d") or []:
        k = h["seg"]
        if not (0 <= k < m_seg):
            continue
        ax, ay = nodes[k]
        ux_k, uy_k = seg_dirs[k]
        u1, v1 = ax + h["s1"] * ux_k, ay + h["s1"] * uy_k
        u2, v2 = ax + h["s2"] * ux_k, ay + h["s2"] * uy_k
        z1, z2 = h["z1"], h["z2"]
        r = h["d"] / 2.0

        if abs(ux_k) >= 0.35:
            top_holes.append({
                "x": z1, "y": u1, "d": h["d"],
                "ex": (z2 - z1) if h["is_slot"] else 0.0,
                "ey": (u2 - u1) if h["is_slot"] else 0.0,
            })
            # Aynı delik Ön Görünüşte o kolun et kalınlığı (v - ht .. v + ht) boyunca gizli çizgi olarak görünür!
            v_mid = (v1 + v2) / 2.0
            front_wall_holes.append({
                "z_lo": min(z1, z2) - r,
                "z_hi": max(z1, z2) + r,
                "z_mid": (z1 + z2) / 2.0,
                "w_lo": max(0.0, v_mid - ht_true),
                "w_hi": min(sec_h, v_mid + ht_true),
            })
        else:
            u_mid = (u1 + u2) / 2.0
            top_wall_holes.append({
                "z_lo": min(z1, z2) - r,
                "z_hi": max(z1, z2) + r,
                "z_mid": (z1 + z2) / 2.0,
                "w_lo": max(0.0, u_mid - ht_true),
                "w_hi": min(sec_w, u_mid + ht_true),
            })

        if abs(uy_k) >= 0.35:
            front_holes.append({
                "x": z1, "y": v1, "d": h["d"],
                "ex": (z2 - z1) if h["is_slot"] else 0.0,
                "ey": (v2 - v1) if h["is_slot"] else 0.0,
            })

    # 1:1 görünüş yerleşim ölçüleri
    th = max(6.0, min(26.0, max(L_b, sec_w, sec_h) * 0.022))
    sec_th = max(5.0, min(18.0, max(sec_w, sec_h) * 0.045))
    left_m = th * 4.8 + 14.0
    bot_m = th * 4.6 + 14.0
    v_gap = max(th * 6.5, 45.0)
    h_gap = max(th * 6.0, sec_th * 17.5, 95.0)
    ext_cut = max(th * 2.0, 18.0)
    top_m = ext_cut + th * 3.8 + 14.0
    right_m = max(sec_th * 19.0, 95.0)

    views_h = sec_h + v_gap + sec_w
    sec_block_h = sec_h + max(sec_th * 12.0, 72.0)
    total_w = left_m + L_b + h_gap + sec_w + right_m
    total_h = bot_m + max(views_h, sec_block_h) + top_m

    return {
        "sec": sec,
        "sec1": sec1,
        "bend_len": L_b,
        "sec_w": sec_w,
        "sec_h": sec_h,
        "t": t,
        "dim_mode": sec["dim_mode"],
        "cut_z": sec["cut_z"],
        "hole_summary": sec.get("hole_summary", ""),
        "top_outline": top_outline,
        "front_outline": front_outline,
        "top_vis_u": top_vis_u,
        "top_hid_u": top_hid_u,
        "front_vis_v": front_vis_v,
        "front_hid_v": front_hid_v,
        "top_holes": top_holes,
        "top_wall_holes": top_wall_holes,
        "front_holes": front_holes,
        "front_wall_holes": front_wall_holes,
        "th": th,
        "sec_th": sec_th,
        "left_m": left_m,
        "bot_m": bot_m,
        "v_gap": v_gap,
        "h_gap": h_gap,
        "top_m": top_m,
        "right_m": right_m,
        "total_w": total_w,
        "total_h": total_h,
    }


def _emit_bent_3views_to_msp(
    msp,
    v3: dict,
    ox: float,
    oy: float,
    *,
    kesit_attr: dict,
    isaret_attr: dict,
    isaret_text_attr: dict,
    gizli_attr: dict,
    olcu_attr: dict,
    etiket_attr: dict,
) -> None:
    """Bükümlü parçanın 1:1 3 ortografik görünüşünü (Üst, Ön, Kesit A-A), gerçek et kalınlığı, delikler ve A-A kesit işaretleriyle çizer."""
    L_b = v3["bend_len"]
    sec_w = v3["sec_w"]
    sec_h = v3["sec_h"]
    sec1 = v3["sec1"]
    th = v3["th"]
    sec_th = v3["sec_th"]

    front_x0 = ox + v3["left_m"]
    front_y0 = oy + v3["bot_m"]
    top_x0 = front_x0
    top_y0 = front_y0 + sec_h + v3["v_gap"]

    def _emit_proj_holes(hlist: list[dict], bx: float, by: float) -> None:
        for h in hlist:
            cx_h = bx + h["x"] + h["ex"] / 2.0
            cy_h = by + h["y"] + h["ey"] / 2.0
            r_ext = h["d"] / 2.0 + 3.0
            if abs(h["ex"]) > 1e-3 or abs(h["ey"]) > 1e-3:
                hl_obj = Hole(h["x"], h["y"], h["d"], h["ex"], h["ey"])
                msp.add_lwpolyline(
                    [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(hl_obj, -bx, -by)],
                    format="xyseb",
                    close=True,
                    dxfattribs=kesit_attr,
                )
            else:
                msp.add_circle(
                    (round(bx + h["x"], 4), round(by + h["y"], 4)),
                    round(h["d"] / 2.0, 4),
                    dxfattribs=kesit_attr,
                )
            # Delik artı eksen çizgisi
            msp.add_line((round(cx_h - abs(h["ex"]) / 2.0 - r_ext, 3), round(cy_h, 3)),
                         (round(cx_h + abs(h["ex"]) / 2.0 + r_ext, 3), round(cy_h, 3)), dxfattribs=isaret_attr)
            msp.add_line((round(cx_h, 3), round(cy_h - abs(h["ey"]) / 2.0 - r_ext, 3)),
                         (round(cx_h, 3), round(cy_h + abs(h["ey"]) / 2.0 + r_ext, 3)), dxfattribs=isaret_attr)

    def _emit_wall_holes(wlist: list[dict], bx: float, by: float) -> None:
        """Sac et kalınlığı içinden geçen delikleri kesikli duvar çizgisi + eksen çizgisiyle gösterir."""
        seen: set[tuple[float, float, float, float]] = set()
        for wh in wlist:
            key = (round(wh["z_lo"], 1), round(wh["z_hi"], 1), round(wh["w_lo"], 1), round(wh["w_hi"], 1))
            if key in seen:
                continue
            seen.add(key)
            y_lo, y_hi = by + wh["w_lo"], by + wh["w_hi"]
            for zx in (bx + wh["z_lo"], bx + wh["z_hi"]):
                msp.add_line((round(zx, 3), round(y_lo, 3)), (round(zx, 3), round(y_hi, 3)), dxfattribs=gizli_attr)
            ext_cl = max((y_hi - y_lo) * 0.35, 2.5)
            zm = bx + wh["z_mid"]
            msp.add_line((round(zm, 3), round(y_lo - ext_cl, 3)), (round(zm, 3), round(y_hi + ext_cl, 3)), dxfattribs=isaret_attr)

    # 1. ÖN GÖRÜNÜŞ (Sol Alt: L_b x sec_h)
    msp.add_lwpolyline(
        [(round(front_x0 + px, 4), round(front_y0 + py, 4)) for px, py in v3["front_outline"]],
        close=True,
        dxfattribs=kesit_attr,
    )
    for fv in v3["front_vis_v"]:
        msp.add_line(
            (round(front_x0, 4), round(front_y0 + fv, 4)),
            (round(front_x0 + L_b, 4), round(front_y0 + fv, 4)),
            dxfattribs=kesit_attr,
        )
    for fv in v3["front_hid_v"]:
        for s0, s1 in build_dashed_segments(0.0, L_b, max(th * 1.2, 10.0), max(th * 0.6, 5.0), margin=0.0):
            msp.add_line(
                (round(front_x0 + s0, 4), round(front_y0 + fv, 4)),
                (round(front_x0 + s1, 4), round(front_y0 + fv, 4)),
                dxfattribs=gizli_attr,
            )
    _emit_proj_holes(v3["front_holes"], front_x0, front_y0)
    _emit_wall_holes(v3["front_wall_holes"], front_x0, front_y0)

    msp.add_text("ÖN GÖRÜNÜŞ (1:1)", height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(front_x0, 3), round(front_y0 + sec_h + th * 1.35, 3)), align=TextEntityAlignment.MIDDLE_LEFT
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0 + L_b, front_y0),
        -th * 2.1, f"BOY {fmt_mm(L_b)}", olcu_attr, th * 0.92,
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0, front_y0 + sec_h),
        th * 2.1, fmt_mm(sec_h), olcu_attr, th * 0.92,
    )

    # 2. ÜST GÖRÜNÜŞ (Sol Üst: L_b x sec_w) + A-A KESİT İŞARETLERİ
    msp.add_lwpolyline(
        [(round(top_x0 + px, 4), round(top_y0 + py, 4)) for px, py in v3["top_outline"]],
        close=True,
        dxfattribs=kesit_attr,
    )
    for tu in v3["top_vis_u"]:
        msp.add_line(
            (round(top_x0, 4), round(top_y0 + tu, 4)),
            (round(top_x0 + L_b, 4), round(top_y0 + tu, 4)),
            dxfattribs=kesit_attr,
        )
    for tu in v3["top_hid_u"]:
        for s0, s1 in build_dashed_segments(0.0, L_b, max(th * 1.2, 10.0), max(th * 0.6, 5.0), margin=0.0):
            msp.add_line(
                (round(top_x0 + s0, 4), round(top_y0 + tu, 4)),
                (round(top_x0 + s1, 4), round(top_y0 + tu, 4)),
                dxfattribs=gizli_attr,
            )
    _emit_proj_holes(v3["top_holes"], top_x0, top_y0)
    _emit_wall_holes(v3["top_wall_holes"], top_x0, top_y0)

    ext = max(th * 2.0, 18.0)
    h_sum = v3.get("hole_summary", "")
    top_title = f"ÜST GÖRÜNÜŞ (1:1)  -  {h_sum}" if h_sum else "ÜST GÖRÜNÜŞ (1:1)"
    msp.add_text(top_title, height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(top_x0, 3), round(top_y0 + sec_w + ext + th * 2.1, 3)), align=TextEntityAlignment.MIDDLE_LEFT
    )
    _dxf_dim_linear(
        msp, (top_x0, top_y0), (top_x0, top_y0 + sec_w),
        th * 2.1, fmt_mm(sec_w), olcu_attr, th * 0.92,
    )

    # A-A Kesit kesme çizgisi ve okları (KESIT_ISARET katmanı — delik varsa tam delik merkezinden geçer!)
    cut_x = top_x0 + max(10.0, min(L_b - 10.0, float(v3["cut_z"])))
    cut_y_bot = top_y0 - ext
    cut_y_top = top_y0 + sec_w + ext
    for s0, s1 in build_dashed_segments(cut_y_bot, cut_y_top, max(th * 1.5, 14.0), max(th * 0.65, 6.0), margin=0.0):
        msp.add_line((round(cut_x, 3), round(s0, 3)), (round(cut_x, 3), round(s1, 3)), dxfattribs=isaret_attr)

    tail_len = max(th * 2.4, 22.0)
    arr_l = max(th * 0.95, 8.0)
    arr_w = max(th * 0.45, 4.0)
    for cy_end in (cut_y_top, cut_y_bot):
        tip_x = cut_x + tail_len
        msp.add_line((round(cut_x, 3), round(cy_end, 3)), (round(tip_x, 3), round(cy_end, 3)), dxfattribs=isaret_attr)
        msp.add_lwpolyline(
            [
                (round(tip_x, 3), round(cy_end, 3)),
                (round(tip_x - arr_l, 3), round(cy_end + arr_w, 3)),
                (round(tip_x - arr_l, 3), round(cy_end - arr_w, 3)),
            ],
            close=True,
            dxfattribs=isaret_attr,
        )
        t_a = msp.add_text("A", height=round(th * 1.35, 2), dxfattribs=isaret_text_attr)
        t_a.set_placement(
            (round(tip_x + th * 0.9, 3), round(cy_end, 3)),
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

    # 3. KESİT A-A (Sağ Taraf: 1:1 gerçek kıvrılmış profil + fiziksel delik kesitleri!)
    sec_x0 = front_x0 + L_b + v3["h_gap"]
    sec_y0 = max(oy + sec_th * 5.0, front_y0 + ((top_y0 + sec_w - front_y0) - sec_h) / 2.0)

    def _sp3(pt: tuple[float, float]) -> tuple[float, float]:
        return (round(sec_x0 + pt[0], 4), round(sec_y0 + pt[1], 4))

    dim_lbl = "İÇ ÖLÇÜ" if v3["dim_mode"] == "INNER" else "DIŞ ÖLÇÜ"
    msp.add_text(
        f"KESİT A-A (1:1 - {dim_lbl} - t={fmt_thk(v3['t'])} mm)",
        height=round(sec_th * 0.98, 2),
        dxfattribs=etiket_attr,
    ).set_placement(
        (round(sec_x0 + sec_w / 2.0, 3), round(sec_y0 + sec_h + max(sec_th * 4.5, 26.0), 3)),
        align=TextEntityAlignment.MIDDLE_CENTER,
    )
    _emit_section_profile_dxf(
        msp, sec1, _sp3,
        wall_attr=kesit_attr,
        gizli_attr=gizli_attr,
        center_attr=isaret_attr,
    )

    for sg in sec1["segments"]:
        sp1, sp2 = _sp3(sg["dim_p1"]), _sp3(sg["dim_p2"])
        _dxf_dim_linear(
            msp, sp1, sp2,
            sg["face_sign"] * sec_th * 1.9,
            fmt_mm(sg["length"]),
            olcu_attr,
            sec_th * 0.85,
        )

    for crn in sec1["corners"]:
        cx_c, cy_c = _sp3(crn["pt"])
        ox_c, oy_c = crn["out_dir"]
        tag = f"B{crn['index']}:" if len(sec1["corners"]) > 1 else ""
        c_lbl = f"{tag}{format_angle_val(crn['bend_angle'])}° (İÇ {format_angle_val(crn['inner_angle'])}°)"
        msp.add_line(
            (cx_c, cy_c),
            (round(cx_c + ox_c * sec_th * 2.8, 3), round(cy_c + oy_c * sec_th * 2.8, 3)),
            dxfattribs=kesit_attr,
        )
        if ox_c <= -0.15:
            c_align = TextEntityAlignment.MIDDLE_RIGHT
        elif ox_c >= 0.15:
            c_align = TextEntityAlignment.MIDDLE_LEFT
        else:
            c_align = TextEntityAlignment.MIDDLE_CENTER
        msp.add_text(c_lbl, height=round(sec_th * 0.82, 2), dxfattribs=etiket_attr).set_placement(
            (round(cx_c + ox_c * sec_th * 3.1, 3), round(cy_c + oy_c * sec_th * 3.1, 3)),
            align=c_align,
        )


def export_dxf(res: PartResult, s: Settings, target_path: str) -> str:
    """Parçayı ProNest uyumlu DXF R2000 (mm) dosyasına aktarır."""
    if not res.output_lines:
        raise ValueError("DXF için çıktı verisi yok")

    # Bükümlü parçalarda 'Sadece 3 görünüş + kesit' modu açıksa düz açınım (CUT) yerine 1:1 3 görünüş çizilir
    if res.kind == KIND_BENT and s.bend_section_only:
        v3 = compute_bent_3views_data(res, dim_mode=s.section_dim_mode)
        if v3:
            doc = ezdxf.new("R2000")
            doc.header["$INSUNITS"] = 4
            doc.header["$MEASUREMENT"] = 1
            if "LYTA_ARIAL" not in doc.styles:
                doc.styles.add("LYTA_ARIAL", font="arial.ttf")
            for lname, lcol in (
                ("KESIT", 6),
                ("KESIT_ISARET", 30),
                ("GIZLI", 9),
                ("OLCU", 3),
                ("ETIKET", 4),
                ("CERCEVE", 5),
                ("BASLIK", 7),
            ):
                if lname in doc.layers:
                    lyr = doc.layers.get(lname)
                    lyr.color = lcol
                    lyr.dxf.linetype = "CONTINUOUS"
                else:
                    doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")
            msp = doc.modelspace()
            kesit_attr = {"layer": "KESIT", "color": 6, "linetype": "CONTINUOUS"}
            isaret_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS"}
            isaret_text_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            gizli_attr = {"layer": "GIZLI", "color": 9, "linetype": "CONTINUOUS"}
            olcu_attr = {"layer": "OLCU", "color": 3, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            etiket_attr = {"layer": "ETIKET", "color": 4, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            cerceve_attr = {"layer": "CERCEVE", "color": 5, "linetype": "CONTINUOUS"}
            baslik_attr = {"layer": "BASLIK", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}

            pad = max(v3["th"] * 2.5, 30.0)
            hdr_h = max(v3["th"] * 3.8, 42.0)
            t_main = hdr_h * 0.32
            t_sub = hdr_h * 0.23
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0]) or "PARÇA"
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old or "MS") or "MS"
            hdr_txt1 = f"POZ: {poz_lbl}  |  ADET: {res.qty or '1'}  |  SADECE 3 GÖRÜNÜŞ KESİT (1:1 - AÇINIM YOK)"
            hdr_txt2 = f"Malzeme: {mat_lbl}  |  Kalınlık t={fmt_thk(v3['t'])} mm  |  Boy: {fmt_mm(v3['bend_len'])} mm  |  Kıvrılmış Zarf: {fmt_mm(v3['sec_w'])} × {fmt_mm(v3['sec_h'])} mm"
            min_hdr_w = max(len(hdr_txt1) * t_main * 0.68, len(hdr_txt2) * t_sub * 0.66) + pad * 2.0
            box_w = max(v3["total_w"] + 2.0 * pad, min_hdr_w)
            box_h = v3["total_h"] + 2.0 * pad + hdr_h

            msp.add_lwpolyline(
                [(0.0, 0.0), (round(box_w, 3), 0.0), (round(box_w, 3), round(box_h, 3)), (0.0, round(box_h, 3))],
                close=True,
                dxfattribs=cerceve_attr,
            )
            div_y = box_h - hdr_h
            msp.add_line((0.0, round(div_y, 3)), (round(box_w, 3), round(div_y, 3)), dxfattribs=cerceve_attr)
            msp.add_text(
                hdr_txt1,
                height=round(t_main, 2),
                dxfattribs=baslik_attr,
            ).set_placement((round(pad * 0.7, 2), round(box_h - hdr_h * 0.34, 2)), align=TextEntityAlignment.MIDDLE_LEFT)
            msp.add_text(
                hdr_txt2,
                height=round(t_sub, 2),
                dxfattribs=etiket_attr,
            ).set_placement((round(pad * 0.7, 2), round(div_y + hdr_h * 0.25, 2)), align=TextEntityAlignment.MIDDLE_LEFT)

            _emit_bent_3views_to_msp(
                msp, v3, pad, pad,
                kesit_attr=kesit_attr,
                isaret_attr=isaret_attr,
                isaret_text_attr=isaret_text_attr,
                gizli_attr=gizli_attr,
                olcu_attr=olcu_attr,
                etiket_attr=etiket_attr,
            )
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            doc.saveas(target_path)
            return target_path

    outer, inners, holes = extract_plate_dxf_geometry(res.output_lines)
    if len(outer) < 3:
        raise ValueError("DXF için geçerli dış kontur (AK) bulunamadı")

    min_x, min_y, max_x, max_y = _lwpoly_bbox(outer)
    dx, dy = min_x, min_y

    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4       # Milimetre
    doc.header["$MEASUREMENT"] = 1    # Metrik
    if "LYTA_ARIAL" not in doc.styles:
        doc.styles.add("LYTA_ARIAL", font="arial.ttf")

    mark_layer = s.dxf_mark_layer if s.dxf_mark_layer in ("MARK", "SCRIBE", "2") else "MARK"
    for lname, lcol in (("CUT", 1), (mark_layer, 2), ("DISPLAY", 7)):
        if lname in doc.layers:
            lyr = doc.layers.get(lname)
            lyr.color = lcol
            lyr.dxf.linetype = "CONTINUOUS"
        else:
            doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")

    msp = doc.modelspace()
    cut_attr = {"layer": "CUT", "color": 1, "linetype": "CONTINUOUS"}
    mark_attr = {"layer": mark_layer, "color": 2, "linetype": "CONTINUOUS"}
    disp_attr = {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    disp_line_attr = {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS"}

    msp.add_lwpolyline(
        [(round(x - dx, 4), round(y - dy, 4), 0.0, 0.0, b) for x, y, b in outer],
        format="xyseb",
        close=True,
        dxfattribs=cut_attr,
    )
    for ik in inners:
        msp.add_lwpolyline(
            [(round(x - dx, 4), round(y - dy, 4), 0.0, 0.0, b) for x, y, b in ik],
            format="xyseb",
            close=True,
            dxfattribs=cut_attr,
        )
    for h in holes:
        if abs(h.ex) > 1e-6 or abs(h.ey) > 1e-6:
            msp.add_lwpolyline(
                [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(h, dx, dy)],
                format="xyseb",
                close=True,
                dxfattribs=cut_attr,
            )
        else:
            msp.add_circle(
                (round(h.x - dx, 4), round(h.y - dy, 4)),
                round(h.d / 2.0, 4),
                dxfattribs=cut_attr,
            )

    bends: list[BendLine] = (res.bend_info or {}).get("bends") or []
    if bends and s.bend_line != "NONE":
        seen_segs: set[tuple[float, float, float, float]] = set()
        for b in bends:
            for (sx, sy), (ex, ey) in b.segments:
                p1x, p1y = round(sx - dx, 4), round(sy - dy, 4)
                p2x, p2y = round(ex - dx, 4), round(ey - dy, 4)
                if math.hypot(p2x - p1x, p2y - p1y) <= 1e-4:
                    continue
                key = (p1x, p1y, p2x, p2y) if (p1x, p1y) <= (p2x, p2y) else (p2x, p2y, p1x, p1y)
                if key not in seen_segs:
                    seen_segs.add(key)
                    msp.add_line((p1x, p1y), (p2x, p2y), dxfattribs=mark_attr)

    def _emit_mark_text_ent(mk_dict: dict) -> None:
        dxf_txt = mk_dict.get("dxf_text") or mk_dict["text"]
        mx, my = round(mk_dict["x"] - dx, 4), round(mk_dict["y"] - dy, 4)
        ang = float(mk_dict.get("angle", 0.0))
        mh = float(mk_dict["height"])
        if s.dxf_text_mode == "TEXT":
            t_ent = msp.add_text(dxf_txt, height=mh, dxfattribs={**mark_attr, "rotation": ang})
            t_ent.set_placement((mx, my))
        else:
            bounds = (0.0, 0.0, round(max_x - dx, 4), round(max_y - dy, 4))
            strokes = build_vector_text_strokes(dxf_txt, mx, my, mh, ang, bounds=bounds)
            for stroke in strokes:
                if len(stroke) == 2:
                    msp.add_line(stroke[0], stroke[1], dxfattribs=mark_attr)
                elif len(stroke) > 2:
                    msp.add_lwpolyline(stroke, close=False, dxfattribs=mark_attr)

    if res.mark_info:
        _emit_mark_text_ent(res.mark_info)

    if s.bend_mark_angle and s.bend_line != "NONE":
        for am in (res.bend_info or {}).get("angle_marks") or []:
            _emit_mark_text_ent(am)

    if s.dxf_include_display and bends:
        pw, ph = max_x - dx, max_y - dy
        pcx, pcy = pw / 2.0, ph / 2.0
        dh = max(5.0, min(18.0, max(min(pw, ph) * 0.04, max(pw, ph) * 0.011)))
        sec = compute_bend_section_data(res, dim_mode=s.section_dim_mode)

        # 1. Açınım büküm çizgileri üzerinde bükme + abkant iç açısı notları
        for idx, b in enumerate(bends, 1):
            bmx = (b.x1 + b.x2) / 2.0 - dx
            bmy = (b.y1 + b.y2) / 2.0 - dy
            ang = math.degrees(math.atan2(b.y2 - b.y1, b.x2 - b.x1))
            if ang > 90.0:
                ang -= 180.0
            elif ang <= -90.0:
                ang += 180.0
            rad_a = math.radians(ang)
            nx, ny = -math.sin(rad_a), math.cos(rad_a)
            if (pcx - bmx) * nx + (pcy - bmy) * ny < 0:
                nx, ny = -nx, -ny
            off = dh * 0.8 + 4.0
            b_val = format_angle_val(b.angle)
            i_val = format_angle_val(max(0.0, 180.0 - abs(b.angle)))
            dir_w = "YUKARI" if b.angle >= 0 else "AŞAĞI"
            pref = f"B{idx}: " if len(bends) > 1 else ""
            lbl = f"{pref}{dir_w} {b_val}° (İÇ {i_val}°)"
            t_on = msp.add_text(lbl, height=round(dh, 2), dxfattribs={**disp_attr, "rotation": round(ang, 2)})
            t_on.set_placement((round(bmx + nx * off, 3), round(bmy + ny * off, 3)), align=TextEntityAlignment.MIDDLE_CENTER)

        # 2. Açınım kenar-büküm dayama ölçü zincirleri (tam mm, gereksiz çift sıra yok)
        if sec:
            p_ch = sec["primary_chain"]
            s_ch = sec["secondary_chain"]
            if sec["axis"] == "X":
                pts_top = [v - dx for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_top) - 1):
                    seg_v = pts_top[i + 1] - pts_top[i]
                    if seg_v > 0.5:
                        _dxf_dim_linear(msp, (pts_top[i], ph), (pts_top[i + 1], ph), dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (0.0, ph), (pw, ph), dh * 4.1, f"TOPLAM EN {fmt_mm(pw)}", disp_attr, dh * 0.95)
                    pts_bot = [v - dx for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_bot) - 1):
                        seg_v = pts_bot[i + 1] - pts_bot[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (pts_bot[i], 0.0), (pts_bot[i + 1], 0.0), -dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"TOPLAM EN {fmt_mm(pw)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.2, f"BÜKÜM BOYU {fmt_mm(ph)}", disp_attr, dh * 0.95)
            else:
                pts_r = [v - dy for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_r) - 1):
                    seg_v = pts_r[i + 1] - pts_r[i]
                    if seg_v > 0.5:
                        _dxf_dim_linear(msp, (pw, pts_r[i]), (pw, pts_r[i + 1]), -dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (pw, 0.0), (pw, ph), -dh * 4.1, f"TOPLAM {fmt_mm(ph)}", disp_attr, dh * 0.95)
                    pts_l = [v - dy for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_l) - 1):
                        seg_v = pts_l[i + 1] - pts_l[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (0.0, pts_l[i]), (0.0, pts_l[i + 1]), dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.1, f"TOPLAM {fmt_mm(ph)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"BÜKÜM BOYU {fmt_mm(pw)}", disp_attr, dh * 0.95)

            # 3. Sağ tarafta çerçeveli 1:1 KESİT A-A (Gerçek 1:1 mm Kıvrılmış Görünüm + Abkant Büküm Tablosu)
            sec_g = sec.get("section_1to1") or sec["section"]
            sw = max(float(sec_g["sec_w"]), 1e-3)
            sh = max(float(sec_g["sec_h"]), 1e-3)
            sub_h = max(4.5, min(14.0, max(sw, sh) * 0.032))
            row_h = max(sub_h * 2.15, 13.0)
            title_h = row_h * 0.62
            pad_x = max(sub_h * 22.5, 130.0)
            pad_y_top = max(sub_h * 6.8, 40.0)
            pad_y_bot = max(sub_h * 7.2, 42.0)
            tab_area_h = row_h * (len(sec["schedule"]) + 2.6)
            header_h = row_h * 2.5
            box_w = max(sw + 2.0 * pad_x, row_h * 28.0)
            draw_h = sh + pad_y_top + pad_y_bot
            box_h = tab_area_h + draw_h + header_h
            bx0 = pw + max(dh * 8.0, 90.0)
            by0 = max(0.0, (ph - box_h) / 2.0)

            # Çerçeve
            msp.add_lwpolyline(
                [(round(bx0, 3), round(by0, 3)), (round(bx0 + box_w, 3), round(by0, 3)),
                 (round(bx0 + box_w, 3), round(by0 + box_h, 3)), (round(bx0, 3), round(by0 + box_h, 3))],
                close=True,
                dxfattribs=disp_line_attr,
            )
            mode_lbl = "İÇ YÜZEY ÖLÇÜLERİ" if sec.get("dim_mode") == "INNER" else "DIŞ YÜZEY ÖLÇÜLERİ"
            msp.add_text(
                f"KESİT A-A (1:1 ÖLÇEK - {mode_lbl})",
                height=round(title_h, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(by0 + box_h - row_h * 0.9, 2)))
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0])
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old)
            bd0_tag = "  |  DÜŞÜMSÜZ AÇINIM (BD=0)" if sec.get("bd_zero") else ""
            msp.add_text(
                f"POZ: {poz_lbl}  |  {mat_lbl}  t={fmt_thk(sec['t'])} mm  |  Adet: {res.qty or '1'}  |  Boy: {fmt_mm(sec['bend_len'])} mm{bd0_tag}",
                height=round(sub_h, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(by0 + box_h - row_h * 1.8, 2)))

            # Gerçek 1:1 yerleşim (ölçek faktörü = 1.0 — hiçbir geometri ölçeklenmez)
            sx_off = bx0 + (box_w - sw) / 2.0
            sy_off = by0 + tab_area_h + pad_y_bot

            def _sp(pt: tuple[float, float]) -> tuple[float, float]:
                return (round(sx_off + pt[0], 4), round(sy_off + pt[1], 4))

            _emit_section_profile_dxf(
                msp, sec_g, _sp,
                wall_attr=disp_line_attr,
                gizli_attr={"layer": "DISPLAY", "color": 8, "linetype": "CONTINUOUS"},
                center_attr={"layer": "DISPLAY", "color": 30, "linetype": "CONTINUOUS"},
            )

            # Kol boyları — seçili dış/iç yüzey köşelerinden 1:1 CAD ölçü çizgisi
            for sg in sec_g["segments"]:
                sp1, sp2 = _sp(sg["dim_p1"]), _sp(sg["dim_p2"])
                _dxf_dim_linear(
                    msp, sp1, sp2,
                    sg["face_sign"] * sub_h * 1.9,
                    fmt_mm(sg["length"]),
                    disp_attr,
                    sub_h * 0.85,
                )

            for crn in sec_g["corners"]:
                cx_c, cy_c = _sp(crn["pt"])
                ox_c, oy_c = crn["out_dir"]
                tag = f"B{crn['index']}:" if len(sec_g["corners"]) > 1 else ""
                dw = "YUK" if crn["dir_up"] else "AŞG"
                c_lbl = f"{tag}{dw} {format_angle_val(crn['bend_angle'])}° (İÇ {format_angle_val(crn['inner_angle'])}°)"
                msp.add_line((cx_c, cy_c), (round(cx_c + ox_c * sub_h * 3.0, 3), round(cy_c + oy_c * sub_h * 3.0, 3)), dxfattribs=disp_line_attr)
                if ox_c <= -0.15:
                    c_align = TextEntityAlignment.MIDDLE_RIGHT
                elif ox_c >= 0.15:
                    c_align = TextEntityAlignment.MIDDLE_LEFT
                else:
                    c_align = TextEntityAlignment.MIDDLE_CENTER
                msp.add_text(c_lbl, height=round(sub_h * 0.80, 2), dxfattribs=disp_attr).set_placement(
                    (round(cx_c + ox_c * sub_h * 3.3, 3), round(cy_c + oy_c * sub_h * 3.3, 3)), align=c_align
                )

            # Alt kısımda tablo çizgisi ve satırları
            msp.add_line((bx0, round(by0 + tab_area_h, 2)), (bx0 + box_w, round(by0 + tab_area_h, 2)), dxfattribs=disp_line_attr)
            ty_cur = by0 + tab_area_h - row_h * 0.85
            msp.add_text(
                f"ABKANT BÜKÜM TABLOSU ({sec['primary_chain']['label']})",
                height=round(sub_h * 0.95, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(ty_cur, 2)))
            ty_cur -= row_h
            for row in sec["schedule"]:
                dw_full = "YUKARI" if row["dir_up"] else "AŞAĞI"
                alt_txt = f" | Diğer kenar: {fmt_mm(row['alt_from_start'])} / {fmt_mm(row['alt_from_end'])}" if row["alt_from_start"] is not None else ""
                r_txt = (
                    f"B{row['index']}: Kenardan {fmt_mm(row['from_start'])} / Karşı {fmt_mm(row['from_end'])} mm"
                    f"  |  {dw_full} {format_angle_val(row['bend_angle'])}°"
                    f" (İç: {format_angle_val(row['inner_angle'])}°){alt_txt}"
                )
                msp.add_text(r_txt, height=round(sub_h * 0.88, 2), dxfattribs=disp_attr).set_placement(
                    (round(bx0 + 12.0, 2), round(ty_cur, 2))
                )
                ty_cur -= row_h

    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    doc.saveas(target_path)
    return target_path


def _natural_sort_key(txt: str) -> list:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", txt or "")]


def export_overview_dxf(
    results: list[PartResult],
    s: Settings,
    target_path: str,
    project_name: str = "",
) -> str:
    """Tüm kesimleri (düz sac kalınlıkları + ayrı Bükümlü kategorisi) tek 1:1 DXF dosyasında toplar."""
    active = [r for r in results if r.kind in (KIND_PLATE, KIND_BENT) and r.output_lines]
    if not active:
        raise ValueError("Özet DXF için geçerli parça bulunamadı")

    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4       # Milimetre
    doc.header["$MEASUREMENT"] = 1    # Metrik
    if "LYTA_ARIAL" not in doc.styles:
        doc.styles.add("LYTA_ARIAL", font="arial.ttf")

    mark_layer = s.dxf_mark_layer if s.dxf_mark_layer in ("MARK", "SCRIBE", "2") else "MARK"
    layers_spec = (
        ("CUT", 1),            # Kırmızı: 1:1 kesim konturları ve delikler
        (mark_layer, 2),       # Sarı: büküm çizgileri ve markalama yazısı
        ("OLCU", 3),           # Yeşil: 1:1 dış en/boy ölçülendirmeleri
        ("ETIKET", 4),         # Camgöbeği (Cyan): parça üst başlığı (Poz + Adet + Kalınlık) ve kesit açıları
        ("CERCEVE", 5),        # Mavi: kategori dış çerçeveleri (border)
        ("KESIT", 6),          # Magenta (Mor): bükümlü parçaların 1:1 kıvrılmış yandan kesiti ve 3 görünüş
        ("BASLIK", 7),         # Beyaz/Siyah: kategori ve proje başlıkları
        ("PARCA_CERCEVE", 8),  # Gri: parça hücre ayırıcı çerçeveleri
        ("GIZLI", 9),          # Açık Gri: görünüş içi et kalınlığı / gizli kenar çizgileri
        ("KESIT_ISARET", 30),  # Turuncu: A-A kesit kesme çizgisi ve okları
    )
    for lname, lcol in layers_spec:
        if lname in doc.layers:
            lyr = doc.layers.get(lname)
            lyr.color = lcol
            lyr.dxf.linetype = "CONTINUOUS"
        else:
            doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")

    msp = doc.modelspace()
    cut_attr = {"layer": "CUT", "color": 1, "linetype": "CONTINUOUS"}
    mark_attr = {"layer": mark_layer, "color": 2, "linetype": "CONTINUOUS"}
    olcu_attr = {"layer": "OLCU", "color": 3, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    etiket_attr = {"layer": "ETIKET", "color": 4, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    cerceve_attr = {"layer": "CERCEVE", "color": 5, "linetype": "CONTINUOUS"}
    kesit_attr = {"layer": "KESIT", "color": 6, "linetype": "CONTINUOUS"}
    baslik_attr = {"layer": "BASLIK", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    pcerceve_attr = {"layer": "PARCA_CERCEVE", "color": 8, "linetype": "CONTINUOUS"}
    gizli_attr = {"layer": "GIZLI", "color": 9, "linetype": "CONTINUOUS"}
    isaret_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS"}
    isaret_text_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}

    # Kategorilendirme (klasörleme ile birebir aynı: düz saclar kalınlığa göre, bükümlüler ayrı 'BUKUMLU')
    plate_groups: dict[float, list[PartResult]] = {}
    bent_list: list[PartResult] = []
    for r in active:
        if r.kind == KIND_BENT:
            bent_list.append(r)
        else:
            thk_key = round(float(r.thickness or 0.0), 3)
            plate_groups.setdefault(thk_key, []).append(r)

    categories: list[tuple[str, list[PartResult]]] = []
    for thk_val in sorted(plate_groups.keys()):
        grp = sorted(plate_groups[thk_val], key=lambda r: _natural_sort_key(r.piece or r.filename))
        title = f"{fmt_thk(thk_val)} mm DÜZ SAC" if thk_val > 0 else "DİĞER DÜZ SAC"
        categories.append((title, grp))
    if bent_list:
        bent_sorted = sorted(
            bent_list,
            key=lambda r: (round(float(r.thickness or 0.0), 3), _natural_sort_key(r.piece or r.filename)),
        )
        categories.append(("BÜKÜMLÜ PLAKALAR", bent_sorted))

    # Her kategori için hücreleri ve satır yerleşimini hesapla (1:1 ölçek!)
    built_cats: list[dict] = []
    total_poz = 0
    total_qty = 0
    for cat_title, items in categories:
        cells: list[dict] = []
        cat_qty = 0
        for r in items:
            outer, inners, holes = extract_plate_dxf_geometry(r.output_lines)
            if len(outer) < 3:
                continue
            min_x, min_y, max_x, max_y = _lwpoly_bbox(outer)
            pw = max(max_x - min_x, 1.0)
            ph = max(max_y - min_y, 1.0)
            ref_dim = max(pw, ph)
            dim_h = max(6.0, min(28.0, ref_dim * 0.042))
            hdr_h = max(9.0, min(36.0, ref_dim * 0.055))
            sub_h = hdr_h * 0.72

            poz = _clean_dxf_tr_text(r.piece or os.path.splitext(r.filename)[0]) or "PARÇA"
            qty_i = max(1, parse_qty_int(r.qty, default=1))
            mat = _clean_dxf_tr_text(r.material_new or r.material_old or "MS") or "MS"
            thk_s = fmt_thk(r.thickness) if r.thickness else "?"
            line1 = f"POZ: {poz}  |  ADET: {qty_i}"
            if r.kind == KIND_BENT:
                bends_r = (r.bend_info or {}).get("bends") or []
                b_sum = ", ".join(
                    f"{'YUK' if b.angle >= 0 else 'AŞG'} {format_angle_val(b.angle)}°"
                    for b in bends_r
                )
                b_part = f"  |  {b_sum}" if b_sum else ""
                line2 = f"BÜKÜMLÜ t={thk_s}mm  |  {mat}  |  {fmt_mm(pw)} × {fmt_mm(ph)} mm{b_part}"
            else:
                line2 = f"t={thk_s}mm  |  {mat}  |  {fmt_mm(pw)} × {fmt_mm(ph)} mm"

            est_hdr_w = max(len(line1) * hdr_h * 0.72, len(line2) * sub_h * 0.66)
            left_pad = dim_h * 4.8 + 12.0
            bot_pad = dim_h * 4.6 + 12.0
            right_pad = max(20.0, dim_h * 1.8)
            top_gap = max(dim_h * 1.6, 16.0)
            hdr_band_h = hdr_h * 1.55 + sub_h * 1.60 + 16.0

            sec1: dict | None = None
            v3_data: dict | None = None
            sec_txt_h = 6.0
            sec_gap = 0.0
            sec_pad_bot = 0.0
            if r.kind == KIND_BENT and s.bend_section_only:
                v3_data = compute_bent_3views_data(r, dim_mode=s.section_dim_mode)
                if v3_data:
                    line2 = f"BÜKÜMLÜ SADECE KESİT (3 GÖRÜNÜŞ)  |  t={thk_s}mm  |  {mat}  |  Boy: {fmt_mm(v3_data['bend_len'])} mm"
                    est_hdr_w = max(len(line1) * hdr_h * 0.72, len(line2) * sub_h * 0.66)
                    cell_w = max(v3_data["total_w"] + 40.0, est_hdr_w + 36.0)
                    cell_h = v3_data["total_h"] + 30.0 + hdr_band_h
                else:
                    cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                    cell_h = bot_pad + ph + top_gap + hdr_band_h
            elif r.kind == KIND_BENT:
                sec_data = compute_bend_section_data(r, dim_mode=s.section_dim_mode)
                if sec_data:
                    sec1 = sec_data.get("section_1to1") or sec_data["section"]
                    sec_w = max(float(sec1["sec_w"]), 1.0)
                    sec_h = max(float(sec1["sec_h"]), 1.0)
                    sec_txt_h = max(5.0, min(16.0, max(sec_w, sec_h) * 0.045))
                    sec_pad_x = max(sec_txt_h * 19.0, 95.0)
                    sec_pad_top = max(sec_txt_h * 5.8, 34.0)
                    sec_pad_bot = max(sec_txt_h * 5.2, 30.0)
                    sec_panel_w = sec_w + 2.0 * sec_pad_x
                    sec_panel_h = sec_h + sec_pad_top + sec_pad_bot
                    sec_gap = max(28.0, dim_h * 2.2)
                    content_w = left_pad + pw + sec_gap + sec_panel_w + right_pad
                    content_h = max(bot_pad + ph + top_gap, sec_panel_h + 24.0)
                    cell_w = max(content_w, est_hdr_w + 36.0)
                    cell_h = content_h + hdr_band_h
                else:
                    cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                    cell_h = bot_pad + ph + top_gap + hdr_band_h
            else:
                cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                cell_h = bot_pad + ph + top_gap + hdr_band_h

            cells.append({
                "res": r,
                "outer": outer,
                "inners": inners,
                "holes": holes,
                "min_x": min_x,
                "min_y": min_y,
                "pw": pw,
                "ph": ph,
                "dim_h": dim_h,
                "hdr_h": hdr_h,
                "sub_h": sub_h,
                "line1": line1,
                "line2": line2,
                "left_pad": left_pad,
                "bot_pad": bot_pad,
                "hdr_band_h": hdr_band_h,
                "cell_w": cell_w,
                "cell_h": cell_h,
                "sec1": sec1,
                "v3": v3_data,
                "sec_txt_h": sec_txt_h,
                "sec_gap": sec_gap,
                "sec_pad_bot": sec_pad_bot,
            })
            cat_qty += qty_i
            total_poz += 1
            total_qty += qty_i

        if not cells:
            continue

        refs_sorted = sorted(max(c["pw"], c["ph"]) for c in cells)
        median_ref = refs_sorted[len(refs_sorted) // 2]
        cell_gap = max(45.0, min(120.0, median_ref * 0.14))
        total_area = sum(c["cell_w"] * c["cell_h"] for c in cells)
        target_w = max(max(c["cell_w"] for c in cells), math.sqrt(total_area) * 1.55)

        rows: list[list[dict]] = []
        cur_row: list[dict] = []
        cur_w = 0.0
        for c in cells:
            add_w = c["cell_w"] if not cur_row else (cell_gap + c["cell_w"])
            if cur_row and (cur_w + add_w > target_w):
                rows.append(cur_row)
                cur_row = [c]
                cur_w = c["cell_w"]
            else:
                cur_row.append(c)
                cur_w += add_w
        if cur_row:
            rows.append(cur_row)

        row_widths = [sum(c["cell_w"] for c in rw) + cell_gap * max(0, len(rw) - 1) for rw in rows]
        row_heights = [max(c["cell_h"] for c in rw) for rw in rows]
        inner_w = max(row_widths)
        inner_h = sum(row_heights) + cell_gap * max(0, len(rows) - 1)

        cat_pad = 70.0
        cat_hdr_h = max(65.0, min(140.0, inner_w * 0.028))
        cat_txt_h = cat_hdr_h * 0.50
        cat_header_txt = f"{cat_title}   |   {len(cells)} POZ   |   TOPLAM {cat_qty} ADET"
        min_hdr_w = len(cat_header_txt) * cat_txt_h * 0.72 + 80.0
        cat_w = max(inner_w + 2.0 * cat_pad, min_hdr_w)
        cat_h = cat_hdr_h + inner_h + 2.0 * cat_pad

        built_cats.append({
            "header_txt": cat_header_txt,
            "rows": rows,
            "row_heights": row_heights,
            "cell_gap": cell_gap,
            "cat_pad": cat_pad,
            "cat_hdr_h": cat_hdr_h,
            "cat_txt_h": cat_txt_h,
            "cat_w": cat_w,
            "cat_h": cat_h,
        })

    if not built_cats:
        raise ValueError("Özet DXF için çizilebilir geometri bulunamadı")

    # Kategorileri yukarıdan aşağıya istifle (en alttaki kategori y = 0'da başlar)
    cat_gap = 220.0
    total_stack_h = sum(bc["cat_h"] for bc in built_cats) + cat_gap * max(0, len(built_cats) - 1)
    max_cat_w = max(bc["cat_w"] for bc in built_cats)

    # En üstte Genel Proje Özeti Başlığı (BASLIK katmanı)
    main_title_h = max(48.0, min(130.0, max_cat_w * 0.024))
    main_sub_h = main_title_h * 0.62
    proj_s = _clean_dxf_tr_text(project_name) if project_name else "LYTA NEST"
    date_s = datetime.now().strftime("%d.%m.%Y")
    top_y = total_stack_h + max(100.0, main_title_h * 1.6)
    msp.add_text(
        "TÜM KESİMLER ÖZETİ (1:1 ÖLÇEK)",
        height=round(main_title_h, 2),
        dxfattribs=baslik_attr,
    ).set_placement((0.0, round(top_y + main_sub_h * 1.8, 2)))
    msp.add_text(
        f"PROJE: {proj_s}  |  TARİH: {date_s}  |  KATEGORİ: {len(built_cats)}  |  POZ: {total_poz}  |  TOPLAM ADET: {total_qty}",
        height=round(main_sub_h, 2),
        dxfattribs=baslik_attr,
    ).set_placement((0.0, round(top_y, 2)))

    # Kategorileri üstten alta yerleştir
    cur_top_y = total_stack_h
    for bc in built_cats:
        cat_y0 = cur_top_y - bc["cat_h"]
        cat_w = bc["cat_w"]
        cat_h = bc["cat_h"]
        cat_hdr_h = bc["cat_hdr_h"]
        cat_pad = bc["cat_pad"]

        # Kategori dış çerçevesi (CERCEVE - Mavi) + başlık ayırıcı çizgi
        msp.add_lwpolyline(
            [
                (0.0, round(cat_y0, 3)),
                (round(cat_w, 3), round(cat_y0, 3)),
                (round(cat_w, 3), round(cat_y0 + cat_h, 3)),
                (0.0, round(cat_y0 + cat_h, 3)),
            ],
            close=True,
            dxfattribs=cerceve_attr,
        )
        hdr_div_y = cat_y0 + cat_h - cat_hdr_h
        msp.add_line((0.0, round(hdr_div_y, 3)), (round(cat_w, 3), round(hdr_div_y, 3)), dxfattribs=cerceve_attr)

        # Kategori başlık metni (BASLIK - Beyaz/Siyah)
        t_cat = msp.add_text(
            bc["header_txt"],
            height=round(bc["cat_txt_h"], 2),
            dxfattribs=baslik_attr,
        )
        t_cat.set_placement(
            (round(cat_pad * 0.5, 2), round(hdr_div_y + cat_hdr_h * 0.5, 2)),
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

        # Satırlar ve parça hücreleri
        row_top_y = hdr_div_y - cat_pad
        for rw, rh in zip(bc["rows"], bc["row_heights"]):
            cx = cat_pad
            for c in rw:
                cw = c["cell_w"]
                ch = c["cell_h"]
                cy = row_top_y - ch
                r = c["res"]

                # Parça hücre çerçevesi (PARCA_CERCEVE - Gri) + üst başlık çizgisi
                msp.add_lwpolyline(
                    [
                        (round(cx, 3), round(cy, 3)),
                        (round(cx + cw, 3), round(cy, 3)),
                        (round(cx + cw, 3), round(cy + ch, 3)),
                        (round(cx, 3), round(cy + ch, 3)),
                    ],
                    close=True,
                    dxfattribs=pcerceve_attr,
                )
                p_hdr_y = cy + ch - c["hdr_band_h"]
                msp.add_line(
                    (round(cx, 3), round(p_hdr_y, 3)),
                    (round(cx + cw, 3), round(p_hdr_y, 3)),
                    dxfattribs=pcerceve_attr,
                )

                # Parça başlık metinleri (ETIKET - Cyan)
                t1 = msp.add_text(c["line1"], height=round(c["hdr_h"], 2), dxfattribs=etiket_attr)
                t1.set_placement(
                    (round(cx + 16.0, 3), round(cy + ch - c["hdr_h"] * 0.85 - 6.0, 3)),
                    align=TextEntityAlignment.MIDDLE_LEFT,
                )
                t2 = msp.add_text(c["line2"], height=round(c["sub_h"], 2), dxfattribs=etiket_attr)
                t2.set_placement(
                    (round(cx + 16.0, 3), round(p_hdr_y + c["sub_h"] * 0.85 + 4.0, 3)),
                    align=TextEntityAlignment.MIDDLE_LEFT,
                )

                # Sadece 3 görünüş + kesit modu açıksa bükümlü parça için düz açınım yerine 3 görünüş çizilir
                v3_cell = c.get("v3")
                if v3_cell:
                    _emit_bent_3views_to_msp(
                        msp, v3_cell, cx + 20.0, cy + 15.0,
                        kesit_attr=kesit_attr,
                        isaret_attr=isaret_attr,
                        isaret_text_attr=isaret_text_attr,
                        gizli_attr=gizli_attr,
                        olcu_attr=olcu_attr,
                        etiket_attr=etiket_attr,
                    )
                    cx += cw + bc["cell_gap"]
                    continue

                # 1:1 Parça kesim geometrisi (CUT - Kırmızı)
                part_x0 = cx + c["left_pad"]
                part_y0 = cy + c["bot_pad"]
                dx_o = c["min_x"] - part_x0
                dy_o = c["min_y"] - part_y0

                msp.add_lwpolyline(
                    [(round(x - dx_o, 4), round(y - dy_o, 4), 0.0, 0.0, b) for x, y, b in c["outer"]],
                    format="xyseb",
                    close=True,
                    dxfattribs=cut_attr,
                )
                for ik in c["inners"]:
                    msp.add_lwpolyline(
                        [(round(x - dx_o, 4), round(y - dy_o, 4), 0.0, 0.0, b) for x, y, b in ik],
                        format="xyseb",
                        close=True,
                        dxfattribs=cut_attr,
                    )
                for h in c["holes"]:
                    if abs(h.ex) > 1e-6 or abs(h.ey) > 1e-6:
                        msp.add_lwpolyline(
                            [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(h, dx_o, dy_o)],
                            format="xyseb",
                            close=True,
                            dxfattribs=cut_attr,
                        )
                    else:
                        msp.add_circle(
                            (round(h.x - dx_o, 4), round(h.y - dy_o, 4)),
                            round(h.d / 2.0, 4),
                            dxfattribs=cut_attr,
                        )

                # Büküm çizgileri ve markalama (MARK - Sarı)
                bends_r: list[BendLine] = (r.bend_info or {}).get("bends") or []
                if bends_r and s.bend_line != "NONE":
                    seen_segs: set[tuple[float, float, float, float]] = set()
                    for b in bends_r:
                        for (sx, sy), (ex, ey) in b.segments:
                            p1x, p1y = round(sx - dx_o, 4), round(sy - dy_o, 4)
                            p2x, p2y = round(ex - dx_o, 4), round(ey - dy_o, 4)
                            if math.hypot(p2x - p1x, p2y - p1y) <= 1e-4:
                                continue
                            key = (p1x, p1y, p2x, p2y) if (p1x, p1y) <= (p2x, p2y) else (p2x, p2y, p1x, p1y)
                            if key not in seen_segs:
                                seen_segs.add(key)
                                msp.add_line((p1x, p1y), (p2x, p2y), dxfattribs=mark_attr)

                if r.mark_info:
                    mk = r.mark_info
                    dxf_txt = mk.get("dxf_text") or mk["text"]
                    mx, my = round(mk["x"] - dx_o, 4), round(mk["y"] - dy_o, 4)
                    ang = float(mk.get("angle", 0.0))
                    mh = float(mk["height"])
                    if s.dxf_text_mode == "TEXT":
                        t_mk = msp.add_text(dxf_txt, height=mh, dxfattribs={**mark_attr, "rotation": ang})
                        t_mk.set_placement((mx, my))
                    else:
                        bounds = (round(part_x0, 4), round(part_y0, 4), round(part_x0 + c["pw"], 4), round(part_y0 + c["ph"], 4))
                        strokes = build_vector_text_strokes(dxf_txt, mx, my, mh, ang, bounds=bounds)
                        for stroke in strokes:
                            if len(stroke) == 2:
                                msp.add_line(stroke[0], stroke[1], dxfattribs=mark_attr)
                            elif len(stroke) > 2:
                                msp.add_lwpolyline(stroke, close=False, dxfattribs=mark_attr)

                # 1:1 Dış ölçüler (OLCU - Yeşil)
                _dxf_dim_linear(
                    msp,
                    (part_x0, part_y0),
                    (part_x0 + c["pw"], part_y0),
                    -c["dim_h"] * 2.2,
                    fmt_mm(c["pw"]),
                    olcu_attr,
                    c["dim_h"],
                )
                _dxf_dim_linear(
                    msp,
                    (part_x0, part_y0),
                    (part_x0, part_y0 + c["ph"]),
                    c["dim_h"] * 2.2,
                    fmt_mm(c["ph"]),
                    olcu_attr,
                    c["dim_h"],
                )

                # Bükümlü parça için sağ tarafta 1:1 yandan kesit (KESIT - Magenta, OLCU - Yeşil, ETIKET - Cyan)
                sec1 = c.get("sec1")
                if sec1:
                    div_x = part_x0 + c["pw"] + c["sec_gap"] * 0.5
                    msp.add_line(
                        (round(div_x, 3), round(cy, 3)),
                        (round(div_x, 3), round(p_hdr_y, 3)),
                        dxfattribs=pcerceve_attr,
                    )
                    sec_w = max(float(sec1["sec_w"]), 1.0)
                    sec_h = max(float(sec1["sec_h"]), 1.0)
                    sec_th = c["sec_txt_h"]
                    sec_avail_w = (cx + cw) - div_x
                    sec_avail_h = p_hdr_y - cy
                    sx_off = div_x + (sec_avail_w - sec_w) / 2.0
                    sy_off = max(cy + c["sec_pad_bot"], cy + (sec_avail_h - sec_h) / 2.0)

                    def _sp_ov(pt: tuple[float, float]) -> tuple[float, float]:
                        return (round(sx_off + pt[0], 4), round(sy_off + pt[1], 4))

                    dim_lbl = "İÇ ÖLÇÜ" if s.section_dim_mode == "INNER" else "DIŞ ÖLÇÜ"
                    t_sec = msp.add_text(
                        f"KESİT A-A (1:1 - {dim_lbl})",
                        height=round(sec_th * 0.92, 2),
                        dxfattribs=etiket_attr,
                    )
                    t_sec.set_placement(
                        (round(div_x + sec_avail_w / 2.0, 3), round(p_hdr_y - sec_th * 1.4, 3)),
                        align=TextEntityAlignment.MIDDLE_CENTER,
                    )

                    _emit_section_profile_dxf(
                        msp, sec1, _sp_ov,
                        wall_attr=kesit_attr,
                        gizli_attr=gizli_attr,
                        center_attr=isaret_attr,
                    )

                    for sg in sec1["segments"]:
                        sp1, sp2 = _sp_ov(sg["dim_p1"]), _sp_ov(sg["dim_p2"])
                        _dxf_dim_linear(
                            msp,
                            sp1,
                            sp2,
                            sg["face_sign"] * sec_th * 1.9,
                            fmt_mm(sg["length"]),
                            olcu_attr,
                            sec_th * 0.85,
                        )

                    for crn in sec1["corners"]:
                        cx_c, cy_c = _sp_ov(crn["pt"])
                        ox_c, oy_c = crn["out_dir"]
                        tag = f"B{crn['index']}:" if len(sec1["corners"]) > 1 else ""
                        c_lbl = f"{tag}{format_angle_val(crn['bend_angle'])}° (İÇ {format_angle_val(crn['inner_angle'])}°)"
                        msp.add_line(
                            (cx_c, cy_c),
                            (round(cx_c + ox_c * sec_th * 2.8, 3), round(cy_c + oy_c * sec_th * 2.8, 3)),
                            dxfattribs=kesit_attr,
                        )
                        if ox_c <= -0.15:
                            c_align = TextEntityAlignment.MIDDLE_RIGHT
                        elif ox_c >= 0.15:
                            c_align = TextEntityAlignment.MIDDLE_LEFT
                        else:
                            c_align = TextEntityAlignment.MIDDLE_CENTER
                        msp.add_text(
                            c_lbl,
                            height=round(sec_th * 0.80, 2),
                            dxfattribs=etiket_attr,
                        ).set_placement(
                            (round(cx_c + ox_c * sec_th * 3.1, 3), round(cy_c + oy_c * sec_th * 3.1, 3)),
                            align=c_align,
                        )

                cx += cw + bc["cell_gap"]
            row_top_y -= rh + bc["cell_gap"]

        cur_top_y = cat_y0 - cat_gap

    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    doc.saveas(target_path)
    return target_path


def write_part_list_csv(rows: list[dict], folder: str) -> str:
    """ProNest kontrol / takip için parca_listesi.csv dosyasını yazar."""
    os.makedirs(folder, exist_ok=True)
    csv_path = os.path.join(folder, "parca_listesi.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Poz", "Malzeme", "Kalinlik (mm)", "Adet", "Bukumler", "Dosya Adi"])
        for row in rows:
            w.writerow([
                row["Poz"],
                row["Malzeme"],
                row["Kalinlik"],
                row["Adet"],
                row.get("Bukumler", ""),
                row["Dosya"],
            ])
    return csv_path


def write_outputs(
    res: PartResult, s: Settings, out_dir: str | None, used_dxf_names: set[str] | None = None
) -> list[str]:
    """Seçili çıktı formatına göre NC1 ve/veya DXF dosyalarını klasörler karışmadan diske yazar."""
    written: list[str] = []
    fmt = s.output_format if s.output_format in ("DXF", "NC1", "BOTH") else "DXF"
    skip_nc1_for_bent = (res.kind == KIND_BENT and s.bend_section_only)
    if fmt == "NC1":
        if skip_nc1_for_bent:
            dxf_base = out_dir or os.path.join(os.path.dirname(res.path), "Lyta_DXF")
            sub = dxf_category_folder(res) if s.dxf_group_by_thickness else ""
            dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
            dxf_name = build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
            written.append(export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
        else:
            written.append(write_result(res, s, out_dir))
    elif fmt == "DXF":
        dxf_base = out_dir or os.path.join(os.path.dirname(res.path), "Lyta_DXF")
        sub = dxf_category_folder(res) if s.dxf_group_by_thickness else ""
        dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
        dxf_name = build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
        written.append(export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
    else:  # BOTH
        if out_dir:
            nc1_dir = os.path.join(out_dir, "NC1")
            dxf_base = os.path.join(out_dir, "DXF")
            if not skip_nc1_for_bent:
                written.append(write_result(res, s, nc1_dir))
        else:
            if not skip_nc1_for_bent:
                written.append(write_result(res, s, None))
            dxf_base = os.path.join(os.path.dirname(res.path), "Lyta_DXF")
        sub = dxf_category_folder(res) if s.dxf_group_by_thickness else ""
        dxf_dir = os.path.join(dxf_base, sub) if sub else dxf_base
        dxf_name = build_dxf_filename(res, s, used_dxf_names, folder_key=sub)
        written.append(export_dxf(res, s, os.path.join(dxf_dir, dxf_name)))
    return written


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


def preview_geometry(res: PartResult) -> dict | None:
    """Önizleme için çıktı dosyasındaki dış kontur, iç konturlar, delikler ve markalamayı çıkarır."""
    if not res.output_lines:
        return None
    outer, inner, holes = extract_plate_geometry(res.output_lines)
    if not outer:
        return None
    bi = res.bend_info or {}
    return {
        "outer": outer,
        "inner": inner,
        "holes": holes,
        "bend_y": bi.get("y_bend"),
        "leg_v": bi.get("leg_v"),
        "leg_u": bi.get("leg_u"),
        "warn_hole_indices": set(bi.get("warn_hole_indices", [])),
        "bend_segments": bi.get("bend_segments"),
        "bend_line_mode": bi.get("bend_line_mode"),
        "bends": bi.get("bends", []),
        "angle_marks": bi.get("angle_marks", []),
        "bend_source": bi.get("source"),
        "mark": res.mark_info,
    }
