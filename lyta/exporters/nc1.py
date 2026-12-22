"""
Lyta Exporters — DSTV (.nc1) dosya yazıcısı.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime

from lyta.core.config import Settings
from lyta.core.models import PartResult
from lyta.i18n import t

def write_nc1(res: PartResult, s: Settings, out_dir: str | None) -> str:
    """Sonucu diske yazar. out_dir None ise kaynak dosyanın üzerine yazar. Hedef yolu döner."""
    if res.output_lines is None:
        raise ValueError(t("err.no_output", s.language))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        target = os.path.join(out_dir, res.filename)
        if os.path.abspath(target) == os.path.abspath(res.path):
            raise ValueError(t("dlg.invalid_out_msg", s.language))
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
