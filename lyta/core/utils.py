"""
Lyta — Temel biçimlendirme, metin temizleme ve dosya adı yardımcıları (sıfır iç bağımlılık).
"""
from __future__ import annotations

import math
import os
import re

_GENERIC_FOLDERS = {
    "dstv_plates", "dstv_profiles", "dstv", "nc1", "nc",
    "plates", "profiles", "lyta_nc1", "lyta_dxf", "lyta_cikti",
}
_TR_ASCII = str.maketrans("ÇĞİÖŞÜçğıöşü\\", "CGIOSUcgiosu-")
_TR_UPPER = str.maketrans("çğıöşü\\", "ÇĞIÖŞÜ-")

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
    """CNC lazer / plazma markalama fontları için metni temiz ASCII'ye çevirir."""
    cleaned = text.translate(_TR_ASCII)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:48]


def fmt_mm(val: float) -> str:
    """Uzunluğu 0,1 mm hassasiyetle yazar; tam sayıysa ondalıksız (74.84 -> 74.8, 190.0 -> 190)."""
    n = math.floor(abs(val) * 10.0 + 0.5 + 1e-9)
    txt = f"{n // 10}" if n % 10 == 0 else f"{n // 10}.{n % 10}"
    return f"-{txt}" if val < 0 and n else txt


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
    angle: float,
    *,
    style: str = "ui",
    radius: float = 0.0,
    index: int | None = None,
    up_word: str = "yukarı",
    down_word: str = "aşağı",
) -> str:
    """Büküm açısı ve yönü için arayüz, DXF veya lazer markalama etiketi üretir."""
    up = angle >= 0
    val = format_angle_val(angle)
    prefix = f"B{index}: " if index is not None else ""
    r_val = fmt_mm(radius) if radius > 0 else ""
    r_dxf = f" R={r_val}" if r_val else ""
    if style == "ui_long":
        r_ui = f", r={r_val}" if r_val else ""
        return f"{'↑' if up else '↓'} {val}° ({up_word if up else down_word}){r_ui}"
    if style == "dxf":
        return f"{prefix}{up_word if up else down_word} {val}°{r_dxf}"
    if style == "mark":
        return f"{up_word if up else down_word} {val}°"
    return f"{prefix}{'↑' if up else '↓'} {val}°"

def parse_qty_int(raw: str, default: int = 1) -> int:
    """DSTV adet metnini tam sayıya çevirir."""
    try:
        s_val = (raw or "").strip().replace(",", ".")
        if not s_val:
            return default
        return int(round(float(s_val)))
    except ValueError:
        return default

def _safe_filename_part(txt: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", txt.strip())
    return cleaned.strip("_")

def _clean_dxf_tr_text(txt: str) -> str:
    """DXF metinleri için Türkçe karakterleri (ÇĞİÖŞÜçğıöşü) koruyarak boşlukları temizler."""
    return re.sub(r"\s+", " ", (txt or "")).strip()[:64]

def _natural_sort_key(txt: str) -> list:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", txt or "")]


# Public aliases (eski özel adlarla tam uyum için)
safe_filename_part = _safe_filename_part
clean_dxf_tr_text = _clean_dxf_tr_text
natural_sort_key = _natural_sort_key
