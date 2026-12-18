"""
Lyta Exporters — DSTV (.nc1) dosya yazıcısı.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime

from lyta.core.config import Settings
from lyta.core.models import PartResult

def write_nc1(res: PartResult, s: Settings, out_dir: str | None) -> str:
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


# Geriye dönük takma ad
write_result = write_nc1
