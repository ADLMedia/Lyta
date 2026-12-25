"""
Lyta Exporters — Parça listesi CSV raporu (parca_listesi.csv).
"""
from __future__ import annotations

import csv
import os

from lyta.core.models import PartResult
from lyta.core.summary import material_summary, total_row
from lyta.core.utils import fmt_thk
from lyta.i18n import t

def write_part_list_csv(rows: list[dict], folder: str, lang: str | None = None) -> str:
    """Kesim kontrol / takip için parca_listesi.csv dosyasını yazar."""
    os.makedirs(folder, exist_ok=True)
    csv_path = os.path.join(folder, t("out.file_csv", lang))
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([t(f"csv.{k}", lang) for k in ("pos", "material", "thickness", "qty", "bends", "file")])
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


def summary_table(results: list[PartResult], lang: str | None = None) -> list[list[str]]:
    """Malzeme özetinin başlık, satır ve toplam hücreleri."""
    rows = material_summary(results)
    head = [t(f"sum.{k}", lang) for k in ("material", "thickness", "kinds", "qty", "area", "weight", "cut", "pierces")]
    body = [[r.material, fmt_thk(r.thickness)] for r in rows] + [[t("sum.total", lang), ""]]
    for cells, r in zip(body, [*rows, total_row(rows)]):
        cells += [str(r.kinds), str(r.qty), f"{r.area:.2f}", f"{r.weight:.1f}", f"{r.cut:.1f}", str(r.pierces)]
    return [head, *body]


def write_summary_csv(results: list[PartResult], folder: str, lang: str | None = None) -> str:
    """Teklif ve sac siparişi için malzeme_ozeti.csv dosyasını yazar."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, t("out.file_summary", lang))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(summary_table(results, lang))
    return path
