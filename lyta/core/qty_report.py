"""
Lyta — Tekla rapor çıktısından (.xsr / .txt) poz bazında adet okuyucu.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from lyta.core.dstv import read_text

QTY_HEAD_RE = re.compile(r"(?<!\w)(ADET|QTY|QUANTITY|NO|STK|STÜCK|ANZAHL|MİKTAR)(?!\w)\.?(?!\s*:)")
MARK_HEAD_RE = re.compile(r"(?<!\w)(KESİM|POZ|PARTPOS|PART|PARÇA|MARK|POS)(?!\w)")
ASSEMBLY_HEAD_RE = re.compile(r"(?<!\w)(ASSEMBLY|MONTAJ)(?!\w)")


@dataclass
class QtyReport:
    quantities: dict[str, int] = field(default_factory=dict)   # poz -> toplam adet
    rows: dict[str, list[str]] = field(default_factory=dict)   # poz -> rapor satırları
    stale: set[str] = field(default_factory=set)               # numarası güncel olmayan pozlar
    error: str = ""                                            # "" | "assembly" | "no_header"


def norm_mark(txt: str) -> str:
    return txt.strip().upper()


def _upper(line: str) -> str:
    # Sütun konumları bozulmasın diye uzunluğu koruyan Türkçe büyük harf dönüşümü
    return "".join(c if len(c.upper()) != 1 else c.upper() for c in line.replace("i", "İ"))


def _read_lyta(lines: list[str], marks: set[str]) -> QtyReport:
    """Lyta şablonu çıktısı: her fiziksel parça bir satırdır (P|poz|profil|END); adet = satır sayısı."""
    rep = QtyReport()
    for line in lines:
        f = [x.strip() for x in line.split("|")]
        if len(f) < 4 or f[0] != "P":
            continue
        mark = norm_mark(f[1])
        if mark.endswith("(?)"):       # Tekla: numaralama güncel değil
            mark = mark[:-3].strip()
            if mark in marks:
                rep.stale.add(mark)
        if mark in marks:
            rep.quantities[mark] = rep.quantities.get(mark, 0) + 1
            row = f"{mark} {f[2]}"
            if row not in rep.rows.setdefault(mark, []):
                rep.rows[mark].append(row)
    return rep


def read_qty_report(path: str, marks: set[str]) -> QtyReport:
    """`marks` içindeki pozların adetlerini okur; aynı poz birden çok satırdaysa toplar."""
    lines = read_text(path)[0].splitlines()
    if any(ln.strip().startswith("LYTA|") for ln in lines[:3]):
        return _read_lyta(lines, marks)
    rep = QtyReport()
    col: float | None = None
    for line in lines:
        line = line.expandtabs(8)
        toks = [(m.group(), m.start(), m.end()) for m in re.finditer(r"\S+", line)]
        if not toks:
            continue
        mark = norm_mark(toks[0][0])
        if mark not in marks:
            for up in (line.upper(), _upper(line)):
                if len(up) != len(line):
                    continue
                q, h = QTY_HEAD_RE.search(up), MARK_HEAD_RE.search(up)
                if q and h and h.start() < q.start():
                    if ASSEMBLY_HEAD_RE.search(up):
                        return QtyReport(error="assembly")
                    col = (q.start() + q.end()) / 2.0
                    break
            continue
        if col is None:
            return QtyReport(error="no_header")
        nums = [(abs((a + b) / 2.0 - col), int(tok)) for tok, a, b in toks[1:] if tok.isdigit()]
        if not nums or min(nums)[0] > 6:
            continue
        rep.quantities[mark] = rep.quantities.get(mark, 0) + min(nums)[1]
        rep.rows.setdefault(mark, []).append(line.strip())
    return rep


def profile_matches(row: str, profile: str) -> bool:
    """Rapor satırındaki profil NC1 profiliyle uyuşuyor mu (PL10 ~ PL10*120)."""
    prof = profile.strip().upper()
    if not prof or "***" in row:
        return True
    return any(
        t.startswith(prof) and not re.match(r"[\d.,]", t[len(prof):] or " ")
        for t in row.upper().split()[1:]
    )


def is_folder_link(path: str) -> bool:
    """Tekla makrosunun yazdığı, bulunduğu klasörü Lyta'da açtıran .lyta dosyası mı?"""
    try:
        with open(path, "rb") as f:
            return f.read(64).startswith(b"LYTA|FOLDER|")
    except OSError:
        return False
